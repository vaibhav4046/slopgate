"""Turn gate reports into things a pull request can use: SARIF 2.1.0 for GitHub
code scanning, and one markdown comment with a before/after delta.

A gate report is the dict returned by gate_page(). Nothing here re-runs the gate
or invents a finding: it only reformats what was measured.
"""
from __future__ import annotations

import hashlib

MARKER = "<!-- slopgate-pr -->"
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
LEVEL = {"error": "error", "warn": "warning", "advisory": "note"}
SEVERITY_RANK = {"error": 0, "warn": 1, "advisory": 2}
MAX_ROWS_PER_PAGE = 40  # keeps the comment under GitHub's 65,536-character limit
MAX_COMMENT_CHARS = 60000


def _fingerprint(target: str, finding: dict) -> str:
    raw = f"{target}|{finding['rule']}|{finding.get('message', '')}"
    return hashlib.sha256(raw.encode("utf8")).hexdigest()[:32]


def to_sarif(reports: list[dict], anchor: str | None = None, version: str = "gate-v2", tool: str = "SlopGate") -> dict:
    """SARIF log. `anchor` is a repo-relative file (e.g. the page's source) that results attach to.

    GitHub code scanning only shows results whose location is a file in the repo,
    so without an anchor the result points at the rendered URL (valid SARIF, but
    GitHub will list it without an inline annotation).
    """
    rules: list[dict] = []
    rule_index: dict[str, int] = {}
    results: list[dict] = []
    for rep in reports:
        target = rep.get("target", "<unknown>")
        uri = anchor or target
        for f in rep.get("findings", []):
            rid = f["rule"]
            if rid not in rule_index:
                rule_index[rid] = len(rules)
                rules.append({"id": rid, "name": rid,
                              "shortDescription": {"text": f.get("message", rid)[:200]},
                              "defaultConfiguration": {"level": LEVEL.get(f["severity"], "note")},
                              "properties": {"category": f.get("category", ""), "source": f.get("source", "")}})
            text = f.get("message", rid)
            evidence = f.get("evidence") or []
            if evidence:
                text += " Evidence: " + "; ".join(str(e)[:120] for e in evidence[:3])
            results.append({
                "ruleId": rid, "ruleIndex": rule_index[rid], "level": LEVEL.get(f["severity"], "note"),
                "message": {"text": f"[{target}] {text}"},
                "locations": [{"physicalLocation": {"artifactLocation": {"uri": uri}, "region": {"startLine": 1}}}],
                "partialFingerprints": {"slopgate/v1": _fingerprint(target, f)},
                "properties": {"target": target, "category": f.get("category", ""), "source": f.get("source", "")},
            })
    return {"$schema": SARIF_SCHEMA, "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": tool, "version": version, "rules": rules}}, "results": results}]}


def _rule_set(rep: dict | None, severities=("error", "warn")) -> set[str]:
    return {f["rule"] for f in (rep or {}).get("findings", []) if f["severity"] in severities}


def _delta(now: dict, before: dict | None) -> str:
    if before is None:
        return ""
    fixed = sorted(_rule_set(before) - _rule_set(now))
    new = sorted(_rule_set(now) - _rule_set(before))
    parts = [f"was {before['verdict']} ({before['errors']} errors, {before['warnings']} warnings)"]
    if fixed:
        parts.append("fixed: " + ", ".join(f"`{r}`" for r in fixed))
    if new:
        parts.append("**new: " + ", ".join(f"`{r}`" for r in new) + "**")
    return " · ".join(parts)


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _page_section(rep: dict, before: dict | None) -> list[str]:
    out = [f"### {rep['verdict']} · {rep.get('target', '')}",
           f"{rep['errors']} errors · {rep['warnings']} warnings · {rep['advisories']} advisories"]
    d = _delta(rep, before)
    if d:
        out.append(f"Change since base: {d}")
    over = [w for w, bad in (rep.get("overflow") or {}).items() if bad]
    if over:
        out.append(f"Scrolls sideways at width(s): {', '.join(str(w) for w in over)}px")
    rows = sorted(rep.get("findings", []), key=lambda f: SEVERITY_RANK.get(f["severity"], 3))
    if rows:
        out += ["", "| Severity | Rule | What was measured |", "|---|---|---|"]
        for f in rows[:MAX_ROWS_PER_PAGE]:
            out.append(f"| {f['severity']} | `{f['rule']}` | {_cell(f.get('message', ''))[:220]} |")
        if len(rows) > MAX_ROWS_PER_PAGE:
            out.append(f"\n{len(rows) - MAX_ROWS_PER_PAGE} more finding(s) are in the SARIF and JSON artifacts.")
    return out


def to_markdown(reports: list[dict], baseline: list[dict] | None = None, fail_on: str = "error") -> str:
    base = {b.get("target"): b for b in (baseline or [])}
    failing = [r for r in reports if _fails(r, fail_on)]
    head = "SlopGate: **blocking**" if failing else "SlopGate: **clear**"
    lines = [MARKER, f"## {head}", f"Checked {len(reports)} page(s) in a real browser at 1440, 768 and 390 px. "
             f"Merge is blocked on: {_policy(fail_on)}.", ""]
    for rep in reports:
        lines += _page_section(rep, base.get(rep.get("target"))) + [""]
    not_checked = (reports[0].get("not_checked") if reports else None) or []
    if not_checked:
        lines += ["<details><summary>What this check does not cover</summary>", ""] + [f"- {n}" for n in not_checked] + ["", "</details>"]
    text = "\n".join(lines)
    if len(text) > MAX_COMMENT_CHARS:
        text = text[:MAX_COMMENT_CHARS] + "\n\n_Comment truncated. Full results are in the artifacts._"
    return text


def _policy(fail_on: str) -> str:
    return {"error": "errors", "warn": "errors or warnings", "never": "nothing (report only)"}[fail_on]


def _fails(rep: dict, fail_on: str) -> bool:
    if fail_on == "never":
        return False
    if rep["errors"]:
        return True
    return fail_on == "warn" and bool(rep["warnings"])


def exit_code(reports: list[dict], fail_on: str = "error") -> int:
    return 1 if any(_fails(r, fail_on) for r in reports) else 0
