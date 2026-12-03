"""Turn the raw gate runs into web/src/data/gate-evidence.json + facts.json entries.
Every number on the landing page's evidence section comes from here, and each has a source file.
Usage: python scripts/export_evidence.py
"""
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs"


def load(n):
    return json.loads((D / n).read_text(encoding="utf8"))


s100 = load("SLOP100-BEFORE.json")
ok = [r for r in s100["results"] if "verdict" in r]
fails = sum(r["verdict"] == "FAIL" for r in ok)
errs = collections.Counter(x["rule"] for r in ok for x in r["rules"] if x["severity"] == "error")
clean = sum(r["errors"] == 0 and r["warns"] == 0 for r in ok)
pairs = load("SLOP-TO-PREMIUM.json")
flows = load("FLOW-BROKEN-VS-FIXED.json")
repos = load("REPO-CLAIMS-RUN.json")["runs"]
b_err = sorted({r["before"]["errors"] for r in pairs["rows"]})
b_warn = sorted({r["before"]["warnings"] for r in pairs["rows"]})

ev = {
    "sites": {"sampled": s100["n_sampled"], "gated": len(ok), "fail": fails, "pass": len(ok) - fails,
              "fail_pct": round(100 * fails / len(ok)), "clean": clean,
              "top_errors": [{"rule": k, "sites": v} for k, v in errs.most_common(5)]},
    "pairs": {"n": pairs["pairs"], "before_pass": pairs["before_pass"], "after_premium": pairs["after_premium"],
              "before_errors_each": b_err, "before_warnings_each": b_warn},
    "flows": {k: {"verdict": v["verdict"], "passed": v["passed"], "total": v["total"],
                  "rules": [f["rule"] for f in v["findings"] if f["rule"] == "dead-click"]} for k, v in flows.items()},
    "repos": [{"verdict": r["verdict"], "errors": r["errors"], "warnings": r["warnings"]} for r in repos],
}
(ROOT / "web/src/data").mkdir(parents=True, exist_ok=True)
(ROOT / "web/src/data/gate-evidence.json").write_text(json.dumps(ev, indent=1), encoding="utf8")

fp = ROOT / "web/facts.json"
facts = [f for f in json.loads(fp.read_text(encoding="utf8")) if not str(f.get("source", "")).startswith("docs/GATE-EVIDENCE")]
S = "docs/GATE-EVIDENCE: "
top = ", ".join(f"{x['rule']} {x['sites']}" for x in ev["sites"]["top_errors"])
facts += [
    {"value": f"{len(ok)} sites gated of {s100['n_sampled']} sampled; {fails} FAIL ({ev['sites']['fail_pct']}%); {len(ok) - fails} PASS; {clean} with no errors and no warnings",
     "kind": "number", "source": S + "docs/SLOP100-BEFORE.json via scripts/export_evidence.py"},
    {"value": f"top blocking rules across sites: {top}", "kind": "number", "source": S + "docs/SLOP100-BEFORE.json"},
    {"value": f"{pairs['pairs']} fictional pairs; before PASS {pairs['before_pass']}; after premium {pairs['after_premium']}; before errors {b_err} warnings {b_warn} each",
     "kind": "number", "source": S + "docs/SLOP-TO-PREMIUM.json via scripts/gate_pairs.py"},
    {"value": "login flow broken page 3 of 5 steps FAIL dead-click; fixed page 5 of 5 steps PASS", "kind": "number",
     "source": S + "docs/FLOW-BROKEN-VS-FIXED.json via examples/flows/run.py"},
    {"value": f"{len(repos)} repositories audited for claims; {sum(r['verdict'] == 'FAIL' for r in repos)} FAIL", "kind": "number",
     "source": S + "docs/REPO-CLAIMS-RUN.json"},
]
fp.write_text(json.dumps(facts, indent=1), encoding="utf8")
print(json.dumps(ev)[:400])
