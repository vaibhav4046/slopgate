"""Round 7: a keyboard check no axe rule runs. Tabs through each page and counts focusable stops whose styling does not
change at all when they take focus (no outline, ring, colour or background change), i.e. where a keyboard user cannot see
where they are (WCAG 2.4.7 Focus Visible). Also counts how many stops a page has.

Independent of Polira's checker and of axe-core. Writes keyboard.json next to each page and prints per-arm totals.
Run: python benchmarks/ab7/keyboard_check.py [arms]   (default XYPQ)
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

D = Path(__file__).resolve().parent
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]
PROPS = ["outlineStyle", "outlineWidth", "outlineColor", "boxShadow", "borderColor", "backgroundColor", "color", "textDecorationLine"]
MAX_STOPS = 80


def run_page(pg, url):
    pg.goto(url, wait_until="load", timeout=30000)
    pg.wait_for_timeout(800)
    # Tag every focusable element, record its unfocused style, then tab and compare per element.
    pg.evaluate("""() => { const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[tabindex]:not([tabindex="-1"]),[contenteditable="true"]';
      window.__els = [...document.querySelectorAll(sel)].filter(e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && !e.disabled; });
      window.__els.forEach((e, i) => { e.setAttribute('data-kb', i); const s = getComputedStyle(e); e.__base = %s.map(p => s[p]); }); }""" % json.dumps(PROPS))
    stops, no_ring = 0, []
    seen = set()
    for _ in range(MAX_STOPS):
        pg.keyboard.press("Tab")
        res = pg.evaluate("""() => { const e = document.activeElement; if (!e || e === document.body) return null;
          const k = e.getAttribute('data-kb'); const s = getComputedStyle(e); const now = %s.map(p => s[p]);
          const changed = e.__base ? now.some((v, i) => v !== e.__base[i]) : null;
          return {k, changed, tag: e.tagName.toLowerCase(), text: (e.innerText || e.getAttribute('aria-label') || '').trim().slice(0, 30)}; }""" % json.dumps(PROPS))
        if res is None or res["k"] in seen:
            break
        seen.add(res["k"])
        stops += 1
        if res["changed"] is False:
            no_ring.append(f"{res['tag']}:{res['text']}")
    return {"stops": stops, "no_visible_focus": len(no_ring), "examples": no_ring[:5]}


arms = sys.argv[1] if len(sys.argv) > 1 else "XYPQ"
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    for arm in arms:
        pages_bad, stops_total, bad_total = 0, 0, 0
        for rid in ids:
            pg = b.new_page(viewport={"width": 1440, "height": 900})
            r = run_page(pg, (D / "runs" / rid / arm / "index.html").as_uri())
            pg.close()
            (D / "runs" / rid / arm / "keyboard.json").write_text(json.dumps(r, indent=1), encoding="utf8")
            stops_total += r["stops"]
            bad_total += r["no_visible_focus"]
            pages_bad += r["no_visible_focus"] > 0
        print(f"{arm}: {pages_bad}/{len(ids)} pages with a focusable stop that shows no focus change; "
              f"{bad_total} of {stops_total} stops ({bad_total / max(stops_total, 1):.1%})")
    b.close()
