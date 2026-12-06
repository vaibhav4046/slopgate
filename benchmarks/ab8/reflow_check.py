"""Round 7, criteria axe-core barely tests (independent of every checker the arms used):
  1.4.10 Reflow       - at a 320 CSS px wide viewport (= 400% zoom of 1280) the page must not scroll sideways.
  1.4.12 Text spacing - with the WCAG override (line-height 1.5, letter 0.12em, word 0.16em, paragraph 2em) no text may be
                        clipped (overflow hidden/clip with content taller than the box) and the page must not gain sideways scroll.
  2.3.3-ish Motion    - with prefers-reduced-motion: reduce, elements that move must stop (count animated elements still running).
Writes reflow.json beside each page. Run: python benchmarks/ab7/reflow_check.py [arms]
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

D = Path(__file__).resolve().parent
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]
SPACING = ("*{line-height:1.5 !important;letter-spacing:.12em !important;word-spacing:.16em !important}"
           "p{margin-bottom:2em !important}")
OVERFLOW_JS = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
CLIP_JS = """() => { let n = 0; const out = [];
  for (const e of document.body.querySelectorAll('*')) {
    const s = getComputedStyle(e);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    if (!(e.innerText || '').trim()) continue;
    const clipY = (s.overflowY === 'hidden' || s.overflowY === 'clip') && e.scrollHeight > e.clientHeight + 2 && e.clientHeight > 0;
    const clipX = (s.overflowX === 'hidden' || s.overflowX === 'clip') && e.scrollWidth > e.clientWidth + 2 && e.clientWidth > 0;
    if ((clipY || clipX) && !['HTML', 'BODY'].includes(e.tagName)) { n++; if (out.length < 3) out.push(e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0]); }
  } return {n, out}; }"""
MOTION_JS = "() => document.getAnimations().filter(a => a.playState === 'running' && a.effect && a.effect.getTiming().iterations === Infinity).length"


def measure(b, url):
    pg = b.new_page(viewport={"width": 320, "height": 640})
    pg.goto(url, wait_until="load", timeout=30000)
    pg.wait_for_timeout(700)
    reflow = pg.evaluate(OVERFLOW_JS)
    pg.close()
    pg = b.new_page(viewport={"width": 1280, "height": 800})
    pg.goto(url, wait_until="load", timeout=30000)
    pg.wait_for_timeout(500)
    pg.add_style_tag(content=SPACING)
    pg.wait_for_timeout(300)
    clip = pg.evaluate(CLIP_JS)
    pg.close()
    pg = b.new_page(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
    pg.goto(url, wait_until="load", timeout=30000)
    pg.wait_for_timeout(700)
    motion = pg.evaluate(MOTION_JS)
    pg.close()
    return {"reflow_overflow_px": reflow, "reflow_fail": reflow > 1, "spacing_clipped": clip["n"], "spacing_fail": clip["n"] > 0,
            "spacing_examples": clip["out"], "infinite_motion_under_reduce": motion, "motion_fail": motion > 0}


arms = sys.argv[1] if len(sys.argv) > 1 else "XYPQ"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    for arm in arms:
        tot = {"reflow_fail": 0, "spacing_fail": 0, "motion_fail": 0, "any": 0}
        for rid in ids:
            r = measure(b, (D / "runs" / rid / arm / "index.html").as_uri())
            (D / "runs" / rid / arm / "reflow.json").write_text(json.dumps(r, indent=1), encoding="utf8")
            for k in ("reflow_fail", "spacing_fail", "motion_fail"):
                tot[k] += r[k]
            tot["any"] += r["reflow_fail"] or r["spacing_fail"] or r["motion_fail"]
        print(f"{arm}: reflow fails {tot['reflow_fail']}/24, text-spacing fails {tot['spacing_fail']}/24, "
              f"infinite motion under reduce {tot['motion_fail']}/24, any {tot['any']}/24", flush=True)
    b.close()
