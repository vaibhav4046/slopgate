"""Measure every built page with axe-core (Deque's open-source WCAG engine), an outside tool we did not write.

Usage: AB_DIR=<ab folder> AXE_JS=<path to axe.min.js> python axe_measure.py SIDE [SIDE ...]
For each runs/<id>/<SIDE>/index.html: loads it in Chromium at 1440x900 and 390x844, runs axe with the
WCAG 2.0/2.1/2.2 A + AA rule tags, and writes runs/<id>/<SIDE>/axe.json. Prints a per-side summary.
"""
import json, os, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

AB = Path(os.environ["AB_DIR"])
AXE = Path(os.environ["AXE_JS"]).read_text(encoding="utf-8")
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
SIZES = {"desktop": (1440, 900), "mobile": (390, 844)}
BAD = ("serious", "critical")


def audit(pg, html: Path):
    pg.goto(html.as_uri(), wait_until="load", timeout=30000)
    pg.wait_for_timeout(int(os.environ.get("AXE_WAIT_MS", "600")))  # 600 ms was the round 1-6 default; entrance animations may still be running
    if os.environ.get("AXE_SCROLL"):  # reveal-on-scroll content: scroll the whole page once so it reaches its final state
        pg.evaluate("async () => { for (let y = 0; y < document.body.scrollHeight; y += 400) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 80)); } window.scrollTo(0, 0); }")
        pg.wait_for_timeout(1500)
    pg.add_script_tag(content=AXE)
    return pg.evaluate("async (tags) => { const r = await axe.run(document, {runOnly: {type: 'tag', values: tags}}); "
                       "return r.violations.map(v => ({id: v.id, impact: v.impact, nodes: v.nodes.length, help: v.help})); }", TAGS)


def main(sides):
    out = {}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--mute-audio"])
        for side in sides:
            rows = []
            for run in sorted((AB / "runs").iterdir()):
                html = run / side / "index.html"
                if not html.exists():
                    continue
                res = {}
                for name, (w, h) in SIZES.items():
                    pg = b.new_page(viewport={"width": w, "height": h})
                    try:
                        res[name] = audit(pg, html)
                    finally:
                        pg.close()
                (run / side / f"axe{os.environ.get('AXE_SUFFIX', '')}.json").write_text(json.dumps(res, indent=1))
                # a rule counts once per page even if it fails at both sizes
                ids = {v["id"]: v for vs in res.values() for v in vs}
                bad = [v for v in ids.values() if v["impact"] in BAD]
                rows.append({"id": run.name, "rules": len(ids), "bad": len(bad),
                             "nodes": sum(v["nodes"] for v in bad), "ids": sorted(ids)})
            out[side] = rows
            n = len(rows)
            clean = sum(r["bad"] == 0 for r in rows)
            print(f"{side}: {n} pages | serious/critical rules per page {sum(r['bad'] for r in rows)/n:.2f} | "
                  f"failing elements {sum(r['nodes'] for r in rows)/n:.1f} | pages with zero serious/critical {clean}/{n}")
        b.close()
    (AB / f"axe-summary{os.environ.get('AXE_SUFFIX', '')}.json").write_text(json.dumps(out, indent=1))
    from collections import Counter
    for side, rows in out.items():
        print(side, Counter(i for r in rows for i in r["ids"]).most_common(8))


if __name__ == "__main__":
    main(sys.argv[1:])
