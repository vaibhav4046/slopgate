"""Record scripts/slop60.py live: one unbroken, real-time take of the board while the pipeline runs.

Starts the board in a recording browser, then launches slop60.py, waits for it to finish, holds on
the final table for a few seconds and writes video/slop60/live-run.webm. Not sped up, not cut.
Usage: python scripts/record_live.py   (board must be serving on :8765)
"""
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "video" / "slop60"
HOLD_SECONDS = 10

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--mute-audio"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 720},
                                  record_video_dir=str(OUT / "raw"), record_video_size={"width": 1280, "height": 720})
        page = ctx.new_page()
        page.goto("http://127.0.0.1:8765/")
        time.sleep(3)
        t0 = time.time()
        proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "slop60.py"), "3", "60"], cwd=ROOT)
        print(f"pipeline exit={proc.returncode} wall={time.time() - t0:.0f}s", flush=True)
        time.sleep(HOLD_SECONDS)
        video = page.video
        ctx.close()
        dest = OUT / "live-run.webm"
        video.save_as(str(dest))
        browser.close()
    print("saved", dest)
