"""Record the live Polira site as timestamped JPEG frames (no audio)."""
import base64, json, shutil, subprocess, time
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "cap" / "site"
OUT.mkdir(parents=True, exist_ok=True)
VID = OUT.parent / "site-vid"
frames, t0 = [], time.monotonic()

def snap(pg, tag=""):
    n = len(frames)
    f = OUT / f"s{n:04d}.jpg"
    pg.screenshot(path=str(f), type="jpeg", quality=82)
    frames.append({"f": f"site/{f.name}", "t": round(time.monotonic() - t0, 3), "tag": tag})

def hold(pg, secs, tag=""):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        snap(pg, tag)

def screencast(pg, secs, tag):
    """Grab real-rate frames with CDP screencast (screenshots are too slow for animation)."""
    cdp = pg.context.new_cdp_session(pg)
    got = []
    def on_frame(ev):
        got.append((time.monotonic(), ev["data"]))
        cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
    cdp.on("Page.screencastFrame", on_frame)
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 85, "maxWidth": 1440, "maxHeight": 900})
    pg.wait_for_timeout(int(secs * 1000))
    cdp.send("Page.stopScreencast")
    cdp.detach()
    for ts, data in got:
        f = OUT / f"s{len(frames):04d}.jpg"
        f.write_bytes(base64.b64decode(data))
        frames.append({"f": f"site/{f.name}", "t": round(ts - t0, 3), "tag": tag})

def scroll_to(pg, y, steps=24, tag="scroll"):
    y0 = pg.evaluate("scrollY")
    for i in range(1, steps + 1):
        k = i / steps
        e = k * k * (3 - 2 * k)
        pg.evaluate(f"scrollTo(0,{y0 + (y - y0) * e})")
        snap(pg, tag)

with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio","--use-angle=swiftshader","--enable-unsafe-swiftshader","--ignore-gpu-blocklist"])
    # One session: the hero clip is cut from this page's own video, so it ends exactly where the scroll starts.
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, record_video_dir=str(VID),
                        record_video_size={"width": 1440, "height": 900})
    pg = ctx.new_page()
    t_page = time.monotonic()
    pg.goto("https://slopgate-ten.vercel.app", wait_until="networkidle")
    pg.wait_for_timeout(2500)
    # Catch a genome as it builds, let it finish, then stop the card's rAF loop so the scroll shows that same card.
    pg.wait_for_function("() => [...document.querySelectorAll('.axis-row')].some(r => r.dataset.on === '0')", timeout=15000, polling=50)
    pg.wait_for_function("() => [...document.querySelectorAll('.axis-row')].every(r => r.dataset.on === '1')", timeout=15000, polling=50)
    pg.wait_for_timeout(800)
    pg.evaluate("() => { window.requestAnimationFrame = () => 0; }")
    pg.wait_for_timeout(100)
    t_scroll = time.monotonic() - t_page
    t0 = time.monotonic()
    box = pg.locator("#try-title")
    y = pg.evaluate("document.getElementById('try-title').getBoundingClientRect().top+scrollY") - 80
    scroll_to(pg, y)
    inp = pg.locator("input[placeholder]").first
    inp.click()
    for ch in "A beekeeper selling raw honey in Devon":
        inp.type(ch)
        snap(pg, "type")
    hold(pg, 0.5, "typed")
    pg.get_by_role("button", name="Get a brief").click()
    hold(pg, 0.4, "wait")
    # wait for result: page height grows or a result region appears
    end = time.monotonic() + 30
    h0 = pg.evaluate("document.body.scrollHeight")
    while time.monotonic() < end:
        snap(pg, "wait")
        if pg.evaluate("document.body.scrollHeight") > h0 + 200:
            break
    hold(pg, 2.5, "result")
    y2 = pg.evaluate("document.getElementById('try-title').getBoundingClientRect().top+scrollY")
    for dy in (500, 1000):
        scroll_to(pg, y2 + dy - 80, 30, "result-scroll")
        hold(pg, 1.2, "result")
    print("height", h0, pg.evaluate("document.body.scrollHeight"))
    ctx.close()
    src = pg.video.path()
    b.close()

for f in OUT.glob("h*.jpg"):
    f.unlink()
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(max(0, t_scroll - 2.6)), "-i", src, "-t", "2.5",
                "-vf", "fps=30", "-q:v", "3", str(OUT / "h%04d.jpg")], check=True)
frames = [{"f": f"site/{f.name}", "t": 0, "tag": "hero"} for f in sorted(OUT.glob("h*.jpg"))] + frames
shutil.copy(src, OUT.parent / "hero-raw.webm"); shutil.rmtree(VID)

(OUT.parent / "site.json").write_text(json.dumps(frames, indent=0))
print(len(frames), "frames", frames[-1]["t"], "s")
