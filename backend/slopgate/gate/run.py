"""Gate runner: one call, one report. Pass/fail with nothing hidden."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from . import checks, judge_qa, ledger, repo_claims
from .rendered import render

NOT_CHECKED = [
    "Flows behind login, payment or multi-step state (the gate renders one URL; script those with Playwright).",
    "Whether the copy is true: only that numbers/quotes/logos have a source in the ledger.",
    "Taste. The gate checks properties (works, consistent, sourced), not style.",
    "Video/demo recordings.",
]


def _summarise(findings: list[dict]) -> dict:
    by_sev = Counter(f["severity"] for f in findings)
    by_cat = Counter(f["category"] for f in findings)
    blocking = [f for f in findings if f["severity"] == "error"]
    blocked = any(f["rule"] == "site-blocked" for f in findings)
    verdict = "INCONCLUSIVE" if blocked else ("FAIL" if blocking else "PASS")
    return {"verdict": verdict, "errors": by_sev["error"], "warnings": by_sev["warn"],
            "advisories": by_sev["advisory"], "by_category": dict(by_cat), "blocking": blocking}


def gate_page(url: str | None = None, html: str | None = None, facts_path: str | None = None,
              shots_dir: str | None = None, strict_tells: int = 5, with_legacy: bool = True,
              template_blocks: bool = False) -> dict:
    """template_blocks=True makes the layout-template fingerprint an error (use it for your own pages in a
    ship gate); by default it is a warning, because respected sites also trip it."""
    r = render(url=url, html=html, shots_dir=shots_dir)
    findings = checks.check_rendered(r, strict_tells=strict_tells, template_blocks=template_blocks)
    led = ledger.check(r["facts"].get("text", ""), ledger.load(facts_path))
    if led["unsourced"]:
        sev = "error" if led["ledger_supplied"] else "warn"
        findings.append({"rule": "unsourced-claim", "source": "slopgate", "category": "claims", "severity": sev,
                         "message": f"{len(led['unsourced'])} number/quote/logo claim(s) have no source in the facts ledger"
                                    + ("" if led["ledger_supplied"] else " (no facts.json supplied, so all are unchecked)") + ".",
                         "evidence": [c["text"] for c in led["unsourced"][:8]]})
    out = _summarise(findings)
    out.update({"target": url or "<html>", "findings": findings, "ledger": {"claims": led["claims"], "unsourced": len(led["unsourced"]),
                "supplied": led["ledger_supplied"]}, "measured": {k: r["facts"].get(k) for k in
                ("fonts", "h1Count", "identicalCardGrids", "iconTileStacks", "hasProductVisual", "fontSizeSteps", "lowContrastShare")},
                "overflow": r["overflow"], "screenshots": r["shots"], "not_checked": NOT_CHECKED})
    if with_legacy:
        try:
            from slopgate.slop import diagnose_html
            h = html or ""
            out["legacy_marker_score"] = diagnose_html(h)["slop_score"] if h else None
        except Exception as e:  # legacy engine is a supporting signal only
            out["legacy_marker_score"] = f"unavailable: {type(e).__name__}"
    return out


def gate_repo(root: str, facts_path: str | None = None) -> dict:
    scan = repo_claims.scan(root)
    qa = judge_qa.build(root, scan)
    out = _summarise(scan["findings"])
    out.update({"target": str(Path(root)), "findings": scan["findings"], "stats": scan["stats"], "judge_qa": qa,
                "real_vs_mocked": {"mocked_ui": scan["mocked_evidence"], "model_calls": scan["model_call_evidence"]},
                "not_checked": NOT_CHECKED})
    return out
