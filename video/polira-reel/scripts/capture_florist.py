from pathlib import Path
from playwright.sync_api import sync_playwright
HERE = Path(__file__).resolve().parent.parent
src = Path(r"D:\project\slopgate-v2\benchmarks\live-session\index.html").as_uri()
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio"])
    pg = b.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    pg.goto(src, wait_until="networkidle")
    pg.evaluate("document.querySelectorAll('img').forEach(i=>i.loading='eager')")
    h = pg.evaluate("document.body.scrollHeight")
    for y in range(0, h, 600):
        pg.evaluate(f"scrollTo(0,{y})"); pg.wait_for_timeout(250)
    pg.evaluate("scrollTo(0,0)"); pg.wait_for_timeout(1500)
    pg.screenshot(path=str(HERE / "cap" / "florist-full.jpg"), full_page=True, type="jpeg", quality=88)
    print("height", h)
    b.close()
