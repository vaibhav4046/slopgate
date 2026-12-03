"""Run the rendered gate on a seeded sample of the crawl and report what it flags per set.

Not a win-prediction test (winner AUC ~0.53 says there is none). It answers:
does the render-based gate separate roast-list templates from hackathon demos,
and what does it flag on real winners? Output: docs/GATE-EVAL.json
Usage: python scripts/gate_eval.py [per_set=20]
"""
import csv
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from slopgate.gate import gate_page  # noqa: E402

n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
rows = [r for r in csv.DictReader(open(ROOT / "backend/data/crawl-545-sites.csv", encoding="utf8")) if r["rendered"] == "True" and r["http_status"] == "200"]
rnd = random.Random(11)
out = {"seed": 11, "per_set": n, "sets": {}, "sites": []}
for s in ("shitfa-roasted", "devpost-winner", "devpost-other"):
    pool = [r for r in rows if r["set"] == s]
    rnd.shuffle(pool)
    c, ran = Counter(), 0
    for r in pool[:n]:
        t = time.time()
        try:
            rep = gate_page(url=r["url"], with_legacy=False)
        except Exception as e:
            out["sites"].append({"set": s, "url": r["url"], "error": f"{type(e).__name__}: {str(e)[:80]}"})
            continue
        ran += 1
        rules = {f["rule"] for f in rep["findings"] if f["severity"] == "error"}
        c["fail"] += rep["verdict"] == "FAIL"
        c["template_error"] += "layout-template-fingerprint" in rules
        c["has_stub_link"] += "stub-link" in rules
        c["mobile_overflow"] += "mobile-overflow" in rules
        c["no_og"] += any(f["rule"] == "missing-og-image" for f in rep["findings"])
        c["tells_ge3"] += any(f["rule"] == "layout-template-fingerprint" for f in rep["findings"])
        out["sites"].append({"set": s, "url": r["url"], "verdict": rep["verdict"], "errors": sorted(rules), "secs": round(time.time() - t, 1)})
        print(s, ran, rep["verdict"], sorted(rules), flush=True)
    out["sets"][s] = {"ran": ran, **{k: v for k, v in c.items()}, **{f"{k}_pct": round(100 * v / max(ran, 1)) for k, v in c.items()}}
(ROOT / "docs/GATE-EVAL.json").write_text(json.dumps(out, indent=1), encoding="utf8")
print(json.dumps(out["sets"], indent=1))
