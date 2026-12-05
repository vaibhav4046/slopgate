"""Fresh batch: gate 60 never-gated slop sites, rebuild each, gate the rebuild.

Pick rule (no hand-picking): rendered, HTTP 200 rows of backend/data/crawl-545-sites.csv that are
NOT in docs/SLOP100-BEFORE.json, set 'devpost-other', highest legacy slop_score first, top 60.
Every site's before/after verdict is logged live (one JSON line per finished site) so a recording
of this run is real time. Rebuilt HTML stays local (build/rebuild/): it is their copy.

Usage: python scripts/slop60.py [workers=3] [n=60]
Output: docs/SLOP60-RESULTS.json, docs/SLOP60-LIVE.jsonl
"""
import csv
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
RESULT = ROOT / "docs" / "SLOP60-RESULTS.json"
LIVE = ROOT / "docs" / "SLOP60-LIVE.jsonl"


def pick(n: int) -> list[dict]:
    used = {x["url"] for x in json.loads((ROOT / "docs/SLOP100-BEFORE.json").read_text(encoding="utf8"))["results"]}
    rows = [r for r in csv.DictReader(open(ROOT / "backend/data/crawl-545-sites.csv", encoding="utf8"))
            if r["rendered"] == "True" and r["http_status"] == "200" and r["set"] == "devpost-other"
            and r["url"] not in used and r["slop_score"]]
    rows.sort(key=lambda r: -float(r["slop_score"]))
    return [{"kind": "real60", "slug": f"new-{i:03d}", "name": r["name"], "url": r["url"]}
            for i, r in enumerate(rows[:n])]


def run(item: dict) -> dict:
    import rebuild_bench
    return rebuild_bench.run_one(item)


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    todo = pick(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
    import rebuild_bench
    res, t0 = [], time.time()
    LIVE.write_text("", encoding="utf8")
    with Pool(workers) as p:
        for i, r in enumerate(p.imap_unordered(run, todo), 1):
            res.append(r)
            line = {"i": i, "of": len(todo), "t": round(time.time() - t0, 1), **r}
            with LIVE.open("a", encoding="utf8") as f:
                f.write(json.dumps(line) + "\n")
            tag = r.get("error") or f"{r['before']['verdict']}->{r['after']['verdict']} e{r['before']['errors']}->{r['after']['errors']}"
            print(i, len(todo), r["name"][:30].encode("ascii", "replace").decode(), tag, flush=True)
            RESULT.write_text(json.dumps({"generated_by": "python scripts/slop60.py",
                                          "summary": rebuild_bench.summary(res),
                                          "results": sorted(res, key=lambda x: x["name"])}, indent=1), encoding="utf8")
    print(json.dumps(rebuild_bench.summary(res), indent=1))
