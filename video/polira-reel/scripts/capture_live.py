"""Viewport stills of the live site for the reel's closing scene (full-page shots leave iframes blank).

Writes cap/live-<n>.jpg: hero, Hear panel (Haiku alone), Hear panel (with Polira), a colour-vision simulation,
and the measurements. Reduced motion so nothing is caught mid-animation.
"""
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "cap"


def shot(pg, n):
    pg.wait_for_timeout(1800)
    pg.screenshot(path=str(OUT / f"live-{n}.jpg"), type="jpeg", quality=90)


def to(pg, selector, offset=-90):
    pg.evaluate(f"scrollTo(0, document.querySelector({selector!r}).getBoundingClientRect().top + scrollY + {offset})")


with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    pg = b.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    pg.goto("https://slopgate-ten.vercel.app", wait_until="networkidle")
    shot(pg, 1)
    to(pg, "#hear", -10)
    pg.wait_for_timeout(3000)  # transcript fetch
    shot(pg, 2)
    pg.get_by_role("radio", name="With Polira").first.check(force=True)
    pg.wait_for_timeout(4000)
    shot(pg, 3)
    pg.get_by_role("radio", name="Haiku alone").first.check(force=True)
    pg.wait_for_timeout(3000)
    sel = pg.locator("#hear select").first
    opts = sel.locator("option").all_inner_texts()
    print("vision options:", opts)
    sel.select_option(label=next(o for o in opts if "deuter" in o.lower() or "green" in o.lower()))
    shot(pg, 4)
    pg.get_by_role("heading", name="Measured").first.evaluate("e => scrollTo(0, e.getBoundingClientRect().top + scrollY - 90)")
    shot(pg, 5)
    b.close()
