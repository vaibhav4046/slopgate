"""Marker-engine slop score on the control sites vs the human-labelled roast-list sites.

The page gate's PASS/FAIL does not separate respected sites from the "slop" sample (see docs/CONTROL-RESULTS.json), so this
checks the other signal: the marker engine (slopgate.slop.diagnose_html, scored 0-100) on the rendered HTML.
Groups: CONTROL = the 30 sites in scripts/gate_control.py; ROAST = rows of set "shitfa-roasted" in
backend/data/crawl-545-sites.csv (sites humans nominated to a roast list; membership, not score, picked them) that have a score.
Caveat printed in the output: the roast sites' scores came from the crawl run, the control scores from this run, same engine.

Usage: python scripts/control_marker_score.py   (writes docs/CONTROL-MARKER-SCORES.json)
"""
import csv
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))


def main() -> dict:
    from gate_control import SITES
    from playwright.sync_api import sync_playwright
    from slopgate.slop import diagnose_html

    rows = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name, url in SITES:
            try:
                pg = b.new_page(viewport={"width": 1440, "height": 900})
                pg.goto(url, wait_until="load", timeout=45000)
                pg.wait_for_timeout(800)
                d = diagnose_html(pg.content(), url=url)
                rows.append({"name": name, "url": url, "slop_score": d["slop_score"],
                             "markers": sorted({f["marker_id"] for f in d.get("findings", [])})})
                pg.close()
            except Exception as e:  # noqa: BLE001 - record and continue
                rows.append({"name": name, "url": url, "error": f"{type(e).__name__}: {str(e)[:100]}"})
        b.close()
    ok = [r["slop_score"] for r in rows if "slop_score" in r]
    roast = [float(r["slop_score"]) for r in csv.DictReader(open(ROOT / "backend/data/crawl-545-sites.csv", encoding="utf8"))
             if r["set"] == "shitfa-roasted" and r["slop_score"]]

    def q(xs, f):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(f * len(xs)))]

    out = {"control": {"n": len(ok), "median": statistics.median(ok), "p75": q(ok, .75), "max": max(ok), "scores": sorted(ok)},
           "roast_list": {"n": len(roast), "median": statistics.median(roast), "p25": q(roast, .25), "p75": q(roast, .75), "min": min(roast)},
           "share_of_control_scoring_at_or_above_roast_median": round(sum(x >= statistics.median(roast) for x in ok) / len(ok), 3),
           "share_of_roast_scoring_at_or_below_control_max": round(sum(x <= max(ok) for x in roast) / len(roast), 3),
           "caveats": ["roast-list membership is a human nomination, not proof a site is AI-made or bad",
                       "marker patterns were partly mined from roast-list sites, so this separation is optimistic (backend/data/slop-calibration.json says so)",
                       "30 control sites is a small, hand-picked sample"],
           "sites": rows, "run_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (ROOT / "docs" / "CONTROL-MARKER-SCORES.json").write_text(json.dumps(out, indent=1), encoding="utf8")
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: o[k] for k in ("control", "roast_list", "share_of_control_scoring_at_or_above_roast_median",
                                        "share_of_roast_scoring_at_or_below_control_max")}))
