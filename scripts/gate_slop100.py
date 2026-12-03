"""BEFORE run: gate >=100 real slop sites (read-only render, robots-respecting crawl list).

Sample = every rendered roast-list site (shitfa-roasted) + the highest legacy slop_score
hackathon entries (devpost-other) until 110. Output: docs/SLOP100-BEFORE.json
Usage: python scripts/gate_slop100.py [workers=4]
"""
import csv
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
TARGET = 110


def pick() -> list[dict]:
    rows = [r for r in csv.DictReader(open(ROOT / "backend/data/crawl-545-sites.csv", encoding="utf8"))
            if r["rendered"] == "True" and r["http_status"] == "200"]
    roast = [r for r in rows if r["set"] == "shitfa-roasted"]
    other = sorted((r for r in rows if r["set"] == "devpost-other" and r["slop_score"]),
                   key=lambda r: -float(r["slop_score"]))
    return (roast + other)[:TARGET]


def run_one(r: dict) -> dict:
    from slopgate.gate import gate_page
    t = time.time()
    try:
        rep = gate_page(url=r["url"], with_legacy=False)
    except Exception as e:  # noqa: BLE001 - record and continue
        return {"set": r["set"], "name": r["name"], "url": r["url"], "error": f"{type(e).__name__}: {str(e)[:100]}"}
    fs = rep["findings"] + rep.get("blocking", [])
    seen, uniq = set(), []
    for f in fs:
        k = (f["severity"], f["rule"])
        if k not in seen:
            seen.add(k)
            uniq.append({"severity": f["severity"], "rule": f["rule"]})
    return {"set": r["set"], "name": r["name"], "url": r["url"], "verdict": rep["verdict"],
            "errors": sum(f["severity"] == "error" for f in uniq), "warns": sum(f["severity"] == "warn" for f in uniq),
            "advisories": sum(f["severity"] == "advisory" for f in uniq), "rules": uniq, "secs": round(time.time() - t, 1)}


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    sample = pick()
    out = ROOT / "docs/SLOP100-BEFORE.json"
    res = []
    with Pool(workers) as p:
        for i, x in enumerate(p.imap_unordered(run_one, sample), 1):
            res.append(x)
            print(i, len(sample), x.get("verdict", "ERR"), x["url"][:60], flush=True)
            out.write_text(json.dumps({"n_sampled": len(sample), "results": res}, indent=1), encoding="utf8")
