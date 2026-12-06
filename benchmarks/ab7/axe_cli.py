"""axe-core in a real browser, as a command: the "Haiku + free axe tool" arm of the round-7 benchmark.

Usage: python axe_cli.py index.html
Prints the serious and critical WCAG 2.x A/AA violations at 1440 px and 390 px wide. It stands in for an axe MCP
server: same engine (Deque's axe-core), same kind of output (rule, impact, help, elements with selector and html).
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

AXE = Path(__file__).resolve().parents[2].joinpath("web/node_modules/axe-core/axe.min.js").read_text(encoding="utf-8")
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
JS = """async (tags) => { const r = await axe.run(document, {runOnly: {type: 'tag', values: tags}});
 return r.violations.filter(v => ['serious','critical'].includes(v.impact)).map(v => ({id: v.id, impact: v.impact, help: v.help,
  nodes: v.nodes.slice(0, 5).map(n => ({selector: n.target.join(' '), html: n.html.slice(0, 160), why: (n.failureSummary || '').slice(0, 300)}))})); }"""

path = Path(sys.argv[1]).resolve()
out = {}
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    for name, (w, h) in {"desktop 1440px": (1440, 900), "phone 390px": (390, 844)}.items():
        pg = b.new_page(viewport={"width": w, "height": h})
        pg.goto(path.as_uri(), wait_until="load", timeout=30000)
        pg.wait_for_timeout(600)
        pg.add_script_tag(content=AXE)
        out[name] = pg.evaluate(JS, TAGS)
        pg.close()
    b.close()
total = sum(len(v) for v in out.values())
print(f"axe-core: {total} serious/critical violations" if total else "axe-core: no serious or critical violations at either width")
print(json.dumps(out, indent=1))
