"""Record the live site's hero animation as a real-time video (no audio), then cut it into JPEG frames.

Screenshots and CDP screencast are too slow under SwiftShader to show the animation at full rate.
Replaces the 'hero' frames in cap/site.json with 2.5 s of frames at 30 fps.
"""
import json, shutil, subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

CAP = Path(__file__).resolve().parent.parent / "cap"
VID = CAP / "hero-vid"
VID.mkdir(exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(args=["--mute-audio", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, record_video_dir=str(VID),
                        record_video_size={"width": 1440, "height": 900})
    pg = ctx.new_page()
    pg.goto("https://slopgate-ten.vercel.app", wait_until="networkidle")
    pg.wait_for_timeout(5000)
    ctx.close()
    src = pg.video.path()
    b.close()

out = CAP / "site"
for f in out.glob("h*.jpg"):
    f.unlink()
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                           capture_output=True, text=True).stdout.strip() or 0)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(max(0, dur - 2.8)), "-i", src, "-t", "2.5",
                "-vf", "fps=30", "-q:v", "3", str(out / "h%04d.jpg")], check=True)
hero = [{"f": f"site/{f.name}", "t": 0, "tag": "hero"} for f in sorted(out.glob("h*.jpg"))]
frames = json.loads((CAP / "site.json").read_text())
frames = hero + [f for f in frames if f["tag"] != "hero"]
(CAP / "site.json").write_text(json.dumps(frames, indent=0))
shutil.copy(src, CAP / "hero-raw.webm"); shutil.rmtree(VID)
print(len(hero), "hero frames from", round(dur, 2), "s video")
