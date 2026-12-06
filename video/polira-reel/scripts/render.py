"""Render reel.html frame by frame (seek(t) -> screenshot) into an H.264 MP4 via ffmpeg.

Usage: render.py full            -> out/polira-reel.mp4
       render.py stills t1 t2 .. -> out/still-<t>.jpg
"""
import functools, http.server, subprocess, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
FPS = 30
ARGS = ["--mute-audio", "--allow-file-access-from-files", "--force-color-profile=srgb"]

ROOT = HERE.parent.parent  # the slopgate-v2 repo root
PORT = 8765

def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    h = functools.partial(Quiet, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

def open_page(p):
    serve()
    b = p.chromium.launch(args=ARGS)
    pg = b.new_page(viewport={"width": 1920, "height": 1080})
    pg.goto(f"http://127.0.0.1:{PORT}/video/polira-reel/reel.html")
    pg.wait_for_function("window.ready === true", timeout=60000)
    return b, pg

def main():
    mode = sys.argv[1]
    with sync_playwright() as p:
        b, pg = open_page(p)
        if mode == "stills":
            for t in sys.argv[2:]:
                pg.evaluate(f"seek({float(t)})")
                pg.screenshot(path=str(HERE / "out" / f"still-{t}.jpg"), type="jpeg", quality=85)
            return
        dur = pg.evaluate("window.DUR")
        n = int(round(dur * FPS))
        out = HERE / "out" / "polira-reel.mp4"
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS),
                               "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                               "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-r", str(FPS), str(out)],
                              stdin=subprocess.PIPE)
        for i in range(n):
            pg.evaluate(f"seek({i / FPS})")
            ff.stdin.write(pg.screenshot(type="jpeg", quality=92))
            if i % 300 == 0:
                print(f"frame {i}/{n}", flush=True)
        ff.stdin.close()
        ff.wait()
        b.close()
        print("wrote", out, "frames", n)

main()
