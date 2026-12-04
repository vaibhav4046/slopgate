"""CLI: python -m slopgate.audit URL [URL ...] [--out DIR] [--max-clicks N] [--repo PATH] [--read-only]

Prints one line per finding and the claim table; writes audit.json and audit.md to --out.
Exit 1 when any error-level finding exists, 2 when the site cannot be audited.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..gate.report import to_sarif
from . import audit_site


def to_markdown(rep: dict) -> str:
    lines = [f"## SlopGate audit: {rep['verdict']}", f"{rep['errors']} errors · {rep['warnings']} warnings · {rep['advisories']} advisories", "",
             "### What the site promises, and what happened", "", "| Status | Kind | Claim | Page |", "|---|---|---|---|"]
    order = {"CONTRADICTED": 0, "UNBACKED": 1, "HELD": 2, "SOURCED": 3, "UNTESTED": 4}
    for c in sorted(rep["claims"], key=lambda c: order[c["status"]]):
        lines.append(f"| {c['status']} | {c['kind']} | {c['text'][:160].replace('|', '/')} | {c['source']} |")
    lines += ["", "### Findings", ""]
    for f in rep["findings"]:
        lines += [f"**{f['severity']} · {f['rule']}** ({f['url']})  ", f"{f['message']}  "]
        lines += [f"- {e}" for e in f["evidence"][:5]]
        if f.get("fix"):
            lines.append(f"- Fix: {f['fix']}")
        lines.append("")
    lines += ["### Not checked", ""] + [f"- {n}" for n in rep["not_checked"]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="slopgate.audit")
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--out", help="Directory for audit.json, audit.md and screenshots.")
    ap.add_argument("--max-clicks", type=int, default=16)
    ap.add_argument("--repo", help="Source checkout; numbers on the page are looked up in its tests, benchmarks and docs.")
    ap.add_argument("--sarif", help="Write SARIF 2.1.0 here.")
    ap.add_argument("--read-only", action="store_true",
                    help="For sites you do not own: load pages only; never type, submit or click.")
    ap.add_argument("--anchor", help="Repo-relative file SARIF results attach to (for inline PR annotations).")
    a = ap.parse_args(argv)
    try:
        rep = audit_site(a.urls, shots_dir=str(Path(a.out) / "shots") if a.out else None, max_clicks=a.max_clicks, repo=a.repo,
                         read_only=a.read_only)
    except Exception as e:  # an audit that could not run must not read as a pass
        print(f"slopgate: audit could not run: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if a.out:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        (Path(a.out) / "audit.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf8")
        (Path(a.out) / "audit.md").write_text(to_markdown(rep), encoding="utf8")
    if a.sarif:
        by_url: dict[str, list] = {}
        for f in rep["findings"]:
            by_url.setdefault(f["url"], []).append(f)
        sarif = to_sarif([{"target": u, "findings": fs} for u, fs in by_url.items()], anchor=a.anchor,
                         version="audit-v1", tool="SlopGate audit")
        Path(a.sarif).parent.mkdir(parents=True, exist_ok=True)
        Path(a.sarif).write_text(json.dumps(sarif, indent=1), encoding="utf8")
    print(f"{rep['verdict']}  errors={rep['errors']} warnings={rep['warnings']} advisories={rep['advisories']}")
    for f in rep["findings"]:
        print(f"  {f['severity']:8} {f['rule']:26} {f['message'][:120]}")
    for c in rep["claims"]:
        print(f"  claim {c['status']:12} {c['kind']:11} {c['text'][:100]}")
    return 1 if rep["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
