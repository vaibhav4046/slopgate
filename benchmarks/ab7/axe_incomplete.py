"""axe-core 'incomplete' (needs review) results per page: elements axe could not decide, mostly colour contrast over
images, gradients or overlays. A page with none is one whose contrast axe could fully verify; the rest need a person.
Writes axe-incomplete.json beside each page. Run: python benchmarks/ab7/axe_incomplete.py [arms]
Needs AXE_JS (path to axe.min.js; default web/node_modules/axe-core/axe.min.js).
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

D = Path(__file__).resolve().parent
AXE = Path(os.environ.get("AXE_JS", D.parent.parent / "web" / "node_modules" / "axe-core" / "axe.min.js")).read_text(encoding="utf8")
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]

arms = sys.argv[1] if len(sys.argv) > 1 else "XYPQ"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    for arm in arms:
        pages_any, contrast_nodes, all_nodes = 0, 0, 0
        for rid in ids:
            pg = b.new_page(viewport={"width": 1440, "height": 900})
            pg.goto((D / "runs" / rid / arm / "index.html").as_uri(), wait_until="load", timeout=30000)
            pg.wait_for_timeout(3000)
            pg.evaluate(AXE)
            res = pg.evaluate("(tags) => axe.run(document, {runOnly: {type: 'tag', values: tags}, resultTypes: ['incomplete']})", TAGS)
            pg.close()
            by_rule = Counter({r["id"]: len(r["nodes"]) for r in res["incomplete"]})
            out = {"incomplete_nodes": sum(by_rule.values()), "contrast_incomplete_nodes": by_rule.get("color-contrast", 0), "by_rule": dict(by_rule)}
            (D / "runs" / rid / arm / "axe-incomplete.json").write_text(json.dumps(out, indent=1), encoding="utf8")
            pages_any += out["contrast_incomplete_nodes"] > 0
            contrast_nodes += out["contrast_incomplete_nodes"]
            all_nodes += out["incomplete_nodes"]
        print(f"{arm}: {pages_any}/24 pages with contrast axe could not verify; {contrast_nodes} such elements "
              f"({contrast_nodes / 24:.1f} a page); {all_nodes} needs-review elements of every kind", flush=True)
    b.close()
