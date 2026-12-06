"""Live screen recording of the Polira site with a human-like cursor, about five minutes, no editing tricks.

Everything on screen happens for real on the live site: the pointer travels along curved, eased paths with a small
overshoot, clicks ripple, text is typed key by key, the page is scrolled with the wheel. Captions are plain text laid
over the page; they state only what the repo's docs state. Audio is not played (the page's Listen button is not clicked).

Run:  python video/live-demo/record.py [--fast]     (--fast shortens every wait ~10x, to debug the script)
Out:  video/live-demo/out/polira-live.webm  (convert: ffmpeg -i polira-live.webm -c:v libx264 -crf 18 -pix_fmt yuv420p polira-live.mp4)
"""
import math
import random
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = "https://slopgate-ten.vercel.app"
OUT = Path(__file__).resolve().parent / "out"
FAST = "--fast" in sys.argv
K = 0.1 if FAST else float(next((a.split("=")[1] for a in sys.argv if a.startswith("--k=")), 0.6))
random.seed(7)

INIT = """
(() => {
  const mk = () => {
    if (document.getElementById('__cur')) return;
    const c = document.createElement('div'); c.id = '__cur';
    c.style.cssText = 'position:fixed;left:0;top:0;width:28px;height:28px;z-index:2147483647;pointer-events:none;transform:translate(-100px,-100px);will-change:transform;filter:drop-shadow(0 2px 3px rgba(0,0,0,.55))';
    c.innerHTML = '<svg width="28" height="28" viewBox="0 0 24 24"><path d="M3 2l7.5 19 2.7-7.8L21 10.5z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.documentElement.appendChild(c);
    const r = document.createElement('div'); r.id = '__rip';
    r.style.cssText = 'position:fixed;left:0;top:0;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #ffd60a;z-index:2147483646;pointer-events:none;opacity:0';
    document.documentElement.appendChild(r);
    const cap = document.createElement('div'); cap.id = '__cap';
    cap.style.cssText = 'position:fixed;left:50%;bottom:34px;transform:translateX(-50%);max-width:1280px;padding:16px 28px;border-radius:14px;background:rgba(10,10,10,.88);color:#fff;font:600 28px/1.35 system-ui,Segoe UI,sans-serif;z-index:2147483645;pointer-events:none;opacity:0;transition:opacity .35s;text-align:center;border:1px solid rgba(255,214,10,.45)';
    document.documentElement.appendChild(cap);
    addEventListener('mousemove', e => { c.style.transform = `translate(${e.clientX - 3}px,${e.clientY - 2}px)`; r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'; }, true);
    addEventListener('mousedown', () => { r.animate([{opacity: .95, transform: 'scale(.4)'}, {opacity: 0, transform: 'scale(1.5)'}], {duration: 520}); }, true);
  };
  if (document.readyState !== 'loading') mk(); else addEventListener('DOMContentLoaded', mk);
  new MutationObserver(mk).observe(document, {childList: true});
})();
"""

T0 = time.time()
pos = [960.0, 540.0]


def wait(pg, s):
    pg.wait_for_timeout(int(s * 1000 * K))


def caption(pg, text):
    pg.evaluate("t => { const c = document.getElementById('__cap'); if (!c) return; if (!t) { c.style.opacity = 0; return; } c.textContent = t; c.style.opacity = 1; }", text)


def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return (u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1])


def ease(t):
    return t * t * (3 - 2 * t)


def glide(pg, x, y, dur=None):
    """Move the pointer to (x, y) along a curved path with ease-in-out, a slight overshoot and a settle."""
    x0, y0 = pos
    dist = math.hypot(x - x0, y - y0)
    if dist < 2:
        return
    dur = (dur or min(1.6, 0.35 + dist / 1400)) * K
    ang = math.atan2(y - y0, x - x0) + math.pi / 2
    bow = random.uniform(-0.18, 0.18) * dist
    c1 = (x0 + (x - x0) * .3 + math.cos(ang) * bow, y0 + (y - y0) * .3 + math.sin(ang) * bow)
    c2 = (x0 + (x - x0) * .7 + math.cos(ang) * bow * .6, y0 + (y - y0) * .7 + math.sin(ang) * bow * .6)
    over = (x + (x - x0) / dist * min(14, dist * .03), y + (y - y0) / dist * min(14, dist * .03)) if dist > 120 else (x, y)
    steps = max(8, int(dur * 60))
    for i in range(1, steps + 1):
        bx, by = bez((x0, y0), c1, c2, over, ease(i / steps))
        pg.mouse.move(bx + random.uniform(-.4, .4), by + random.uniform(-.4, .4))
        pg.wait_for_timeout(max(1, int(dur / steps * 1000)))
    if over != (x, y):
        for i in range(1, 7):
            pg.mouse.move(over[0] + (x - over[0]) * i / 6, over[1] + (y - over[1]) * i / 6)
            pg.wait_for_timeout(max(1, int(14 * K)))
    pos[0], pos[1] = x, y


def box(pg, sel):
    h = pg.locator(sel).first
    h.wait_for(state="visible", timeout=15000)
    return h.bounding_box()


def scroll_to(pg, sel, top=260):
    """Wheel-scroll until the element's top sits about `top` px from the viewport top, in eased bursts."""
    for _ in range(40):
        b = box(pg, sel)
        d = b["y"] - top
        if abs(d) < 40:
            return
        step = max(-420, min(420, d * 0.45))
        pg.mouse.wheel(0, step)
        pg.wait_for_timeout(int(120 * K))
    wait(pg, .3)


def drift(pg, dy, total=3.0, pieces=24):
    """Slow reading scroll by dy px over `total` seconds."""
    for i in range(pieces):
        pg.mouse.wheel(0, dy / pieces)
        pg.wait_for_timeout(int(total * 1000 / pieces * K))


def click(pg, sel, pause=.5):
    b = box(pg, sel)
    glide(pg, b["x"] + b["width"] * random.uniform(.35, .65), b["y"] + b["height"] * random.uniform(.4, .6))
    wait(pg, .18)
    pg.mouse.down()
    pg.wait_for_timeout(int(random.randint(70, 130) * K))
    pg.mouse.up()
    wait(pg, pause)


def type_in(pg, sel, text):
    click(pg, sel, .25)
    for ch in text:
        pg.keyboard.type(ch)
        pg.wait_for_timeout(int(random.randint(55, 150) * K))
    wait(pg, .4)


def hover(pg, sel, hold=1.2):
    b = box(pg, sel)
    glide(pg, b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    wait(pg, hold)


def stamp(label):
    print(f"[{time.time() - T0:6.1f}s] {label}", flush=True)


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--mute-audio", "--force-color-profile=srgb"])
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(OUT / "raw"),
                            record_video_size={"width": 1920, "height": 1080}, device_scale_factor=1)
        ctx.add_init_script(INIT)
        pg = ctx.new_page()
        pg.goto(SITE, wait_until="networkidle")
        wait(pg, 1.5)
        glide(pg, 1000, 560, .01)

        stamp("hero")
        caption(pg, "Polira: an accessibility harness for AI coding agents.")
        glide(pg, 700, 430)
        wait(pg, 5)
        caption(pg, "Your agent builds the page. Polira checks it for accessibility barriers and tells it what to fix.")
        glide(pg, 560, 520)
        wait(pg, 6)
        caption(pg, "Everything in this recording is the live site. Nothing is edited or sped up.")
        wait(pg, 4)

        stamp("hear")
        caption(pg, "First: hear a page the way a screen-reader user would. This is an approximation, not a real screen reader.")
        click(pg, "a[href='#hear']", 1.2)
        wait(pg, 3)
        caption(pg, "Pick how you see: the same page can be viewed through colour-vision types.")
        sel = pg.locator("select").first
        sb = sel.bounding_box()
        glide(pg, sb["x"] + sb["width"] / 2, sb["y"] + sb["height"] / 2)
        wait(pg, 1.2)
        for opt in ("deuteranopia", "protanopia"):
            try:
                sel.select_option(label=None, index=1 if opt == "deuteranopia" else 2)
            except Exception:
                pass
            wait(pg, 3.5)
        caption(pg, "Switch between two pages Haiku built from the same request: alone, and with Polira.")
        click(pg, "text=With Polira", 3.5)
        caption(pg, "Paste any address and Polira reads it back as text, marking what a listener would trip on.")
        type_in(pg, "input[type=url]", "https://example.com")
        click(pg, "button:has-text('Hear it')", 1)
        wait(pg, 9)
        caption(pg, None)
        drift(pg, 380, 5)
        wait(pg, 4)

        stamp("proof")
        caption(pg, "Measured, not claimed. The numbers below are from benchmarks in the repo, including the one Polira lost.")
        scroll_to(pg, "#proof-title", 150)
        wait(pg, 6)
        drift(pg, 420, 9)
        caption(pg, "Round 6: Haiku alone 4 of 24 pages clean, asked 16, with Polira 23.")
        wait(pg, 7)
        drift(pg, 420, 9)
        caption(pg, "Round 7, new requests: a plain axe-core loop got 24 clean pages and Polira 22. We say so.")
        wait(pg, 8)
        drift(pg, 380, 8)
        caption(pg, "Asking for accessibility does most of the work. Polira costs more. Automated checks cover only part of WCAG.")
        wait(pg, 8)
        caption(pg, None)
        drift(pg, 400, 7)

        stamp("how")
        caption(pg, "The loop: Brief, Build, Check, Listen.")
        scroll_to(pg, "#loop-title", 150)
        wait(pg, 7)
        drift(pg, 500, 10)
        caption(pg, "design_brief gives a direction. check_site returns exact edits. hear_page reads the result back.")
        wait(pg, 8)
        caption(pg, None)

        stamp("connect")
        scroll_to(pg, "#connect-section-title", 160)
        caption(pg, "One URL connects it to your agent over MCP. Nothing to install.")
        wait(pg, 3)
        click(pg, "button:has-text('Connect your agent')", 1)
        wait(pg, 8)
        pg.keyboard.press("Escape")
        wait(pg, 1.2)
        caption(pg, None)
        drift(pg, 300, 5)

        stamp("brief")
        scroll_to(pg, "#try-title", 150)
        caption(pg, "Try a brief: tell it what the page is for and get a design direction with a checked palette.")
        wait(pg, 3)
        type_in(pg, "input[placeholder^='A sourdough']", "A sourdough bakery in Leeds")
        click(pg, "button:has-text('Get a brief')", 1)
        wait(pg, 9)
        drift(pg, 420, 8)
        wait(pg, 4)
        caption(pg, None)

        stamp("about")
        glide(pg, 960, 40)
        click(pg, "a[href='/about']", 1)
        wait(pg, 1.5)
        wait(pg, 3)
        caption(pg, "How it works, and what it does not do.")
        drift(pg, 900, 12)
        wait(pg, 4)
        caption(pg, None)

        stamp("end")
        click(pg, "a[href='/']", 1)
        wait(pg, 1.5)
        wait(pg, 3)
        caption(pg, "Polira. Code and every benchmark are in the repository.")
        glide(pg, 900, 500)
        wait(pg, 7)
        caption(pg, None)
        wait(pg, 1.5)
        stamp("done")
        ctx.close()
        b.close()
    raws = sorted((OUT / "raw").glob("*.webm"), key=lambda f: f.stat().st_mtime)
    if raws:
        raws[-1].replace(OUT / "polira-live.webm")
        print("wrote", OUT / "polira-live.webm")


main()
