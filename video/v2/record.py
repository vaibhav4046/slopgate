"""Record the live site, one clip per narration segment.

Real runs only: every verdict on screen is computed by the hosted broker
at recording time. Audio is muted; the voice track is added later.
Usage: python record.py [segment ...]
"""
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

SITE = "https://slopgate-ten.vercel.app"
API = "https://slopgate-api.vercel.app"
HERE = Path(__file__).parent
CLIPS = HERE / "clips"
AUDIO = HERE / "audio"

CURSOR_JS = """
(() => {
  if (document.getElementById('__cur')) return;
  const c = document.createElement('div');
  c.id = '__cur';
  c.style.cssText = 'position:fixed;z-index:2147483647;width:22px;height:22px;margin:-11px 0 0 -11px;'
    + 'border-radius:50%;background:rgba(20,20,20,.35);border:2px solid #fff;'
    + 'box-shadow:0 1px 6px rgba(0,0,0,.4);pointer-events:none;transition:transform .12s;left:-50px;top:-50px';
  document.documentElement.appendChild(c);
  addEventListener('mousemove', e => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
  addEventListener('mousedown', () => c.style.transform = 'scale(.7)', true);
  addEventListener('mouseup', () => c.style.transform = 'scale(1)', true);
})();
"""


def audio_len(name: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(AUDIO / f"{name}.mp3")],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def glide_click(page, locator):
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, steps=25)
    time.sleep(0.25)
    locator.click()


def smooth_to(page, selector: str, block: str = "start"):
    page.evaluate(f"document.querySelector({selector!r}).scrollIntoView({{behavior:'smooth',block:{block!r}}})")
    time.sleep(1.2)


def run_preset(page, label: str, hold_after_click: float):
    page.goto(SITE + "/", wait_until="networkidle")
    page.evaluate(CURSOR_JS)
    page.mouse.move(720, 400)
    page.evaluate("document.querySelector('#demo').scrollIntoView({block:'start'})")
    time.sleep(2.0)  # let the section's reveal animation finish
    mark(page)
    time.sleep(0.8)
    glide_click(page, page.get_by_role("button", name=label, exact=True))
    time.sleep(hold_after_click)
    with page.expect_response(lambda r: "/api/v1/reports" in r.url and r.request.method == "POST",
                              timeout=90_000):
        glide_click(page, page.locator("#demo").get_by_role("button", name="Run the gate").first)
    verdict = page.locator("#demo").get_by_text("Evidence checklist", exact=False).first
    verdict.wait_for(timeout=30_000)
    _MARK["verdict"] = time.time()
    time.sleep(0.6)
    page.evaluate("el => el.scrollIntoView({behavior:'smooth',block:'center'})", verdict.element_handle())


def seg_intro(page):
    page.goto(SITE + "/", wait_until="networkidle")
    page.evaluate(CURSOR_JS)
    time.sleep(0.5)
    mark(page)
    time.sleep(6)
    page.mouse.wheel(0, 420)
    time.sleep(5)
    smooth_to(page, "#demo")


def seg_hallucinated(page):
    run_preset(page, "Hallucinated report", 4.5)


def seg_real(page):
    run_preset(page, "Real bug", 3.0)


def seg_duplicate(page):
    run_preset(page, "Duplicate", 1.5)


def seg_injection(page):
    run_preset(page, "Injection attempt", 4.0)


def seg_dashboard(page):
    page.goto(SITE + "/dashboard", wait_until="networkidle")
    page.evaluate(CURSOR_JS)
    page.get_by_text("live backend", exact=False).first.wait_for(timeout=30_000)
    mark(page)
    time.sleep(4)
    receipt = page.get_by_text("Receipt", exact=False).last
    page.evaluate("el => el.scrollIntoView({behavior:'smooth',block:'center'})", receipt.element_handle())


def seg_rebuild(page):
    page.goto(SITE + "/rebuild", wait_until="networkidle")
    page.evaluate(CURSOR_JS)
    page.mouse.move(720, 300)
    time.sleep(1.0)
    mark(page)
    time.sleep(6.0)  # "a fictional page with real facts buried in it" over the sample
    with page.expect_response(lambda r: "/api/v1/rebuild" in r.url and r.request.method == "POST", timeout=60_000):
        glide_click(page, page.get_by_role("button", name="Rebuild this page"))
    page.locator("section[aria-label='Rebuild result']").wait_for(timeout=30_000)
    _MARK["verdict"] = time.time()
    time.sleep(0.4)
    # keep the score row clear of the sticky nav
    page.evaluate("const r=document.querySelector(\"section[aria-label='Rebuild result']\").getBoundingClientRect();"
                  "scrollBy({top:r.top-96,behavior:'smooth'})")
    time.sleep(1.2)
    time.sleep(9)
    page.mouse.wheel(0, 380)


def seg_close(page):
    page.goto(SITE + "/", wait_until="networkidle")
    page.evaluate(CURSOR_JS)
    page.evaluate("document.querySelector('#mcp').scrollIntoView({block:'start'})")
    time.sleep(2.0)
    mark(page)
    time.sleep(7)
    smooth_to(page, "#eval")


SEGMENTS = {"intro": seg_intro, "hallucinated": seg_hallucinated, "real": seg_real,
            "duplicate": seg_duplicate, "injection": seg_injection,
            "dashboard": seg_dashboard, "rebuild": seg_rebuild, "close": seg_close}


_MARK: dict = {}


def mark(page):
    """Content is on screen: narration starts here (the load before it is trimmed)."""
    _MARK["t"] = time.time()


def warm_up():
    """One unrecorded real run so the sandbox and function are warm."""
    r = httpx.get(API + "/api/v1/health", timeout=60)
    r.raise_for_status()


def record(names):
    CLIPS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--mute-audio", "--hide-scrollbars"])
        for name in names:
            target = audio_len(name) + 0.8
            ctx = browser.new_context(viewport={"width": 1440, "height": 810},
                                      record_video_dir=str(CLIPS / "raw"),
                                      record_video_size={"width": 1440, "height": 810})
            page = ctx.new_page()
            start = time.time()
            SEGMENTS[name](page)
            lead = _MARK["t"] - start
            left = max(target - (time.time() - _MARK["t"]),
                       _MARK.pop("verdict", 0) + 2.5 - time.time())
            if left > 0:
                time.sleep(left)
            raw = Path(page.video.path())
            ctx.close()
            dest = CLIPS / f"{name}.webm"
            dest.unlink(missing_ok=True)
            raw.rename(dest)
            (CLIPS / f"{name}.lead").write_text(f"{lead:.2f}")
            print(f"{name}: lead {lead:.1f}s, content {time.time() - start - lead:.1f}s, narration {target - 0.8:.1f}s")
        browser.close()


if __name__ == "__main__":
    warm_up()
    record(sys.argv[1:] or list(SEGMENTS))
