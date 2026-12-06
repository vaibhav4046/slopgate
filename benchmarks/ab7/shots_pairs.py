"""Round 7 design judging material. Step 1: first-screen screenshots of every page (1440x900). Step 2: blind side-by-side
pairs, each comparison made in BOTH orders so screen side cannot decide the result.

Usage: python shots_pairs.py shots | pairs
Writes shots/<id>-<arm>-d.png, then pairs/<SET>-<id>-<a|b>.png (SET = PY for Polira vs axe loop, PX for Polira vs asking)
and key.json (which arm is on which side). Judges see only the pair images and prompts.tsv.
"""
import json
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]

if sys.argv[1] == "shots":
    from playwright.sync_api import sync_playwright
    (D / "shots").mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--mute-audio"])
        for rid in ids:
            for arm in "XYP":
                pg = b.new_page(viewport={"width": 1440, "height": 900})
                pg.goto((D / "runs" / rid / arm / "index.html").as_uri(), wait_until="load", timeout=30000)
                pg.wait_for_timeout(1500)
                pg.screenshot(path=str(D / "shots" / f"{rid}-{arm}-d.png"))
                pg.close()
        b.close()
else:
    from PIL import Image, ImageDraw, ImageFont
    (D / "pairs").mkdir(exist_ok=True)
    font = ImageFont.truetype("arial.ttf", 28)
    key = {}
    for name, (first, second) in {"PY": ("P", "Y"), "PX": ("P", "X")}.items():
        for rid in ids:
            for suffix, (l, r) in {"a": (first, second), "b": (second, first)}.items():
                L, R = (Image.open(D / "shots" / f"{rid}-{arm}-d.png").convert("RGB").resize((960, 600)) for arm in (l, r))
                canvas = Image.new("RGB", (960 * 2 + 30, 660), (40, 40, 40))
                canvas.paste(L, (0, 60))
                canvas.paste(R, (990, 60))
                d = ImageDraw.Draw(canvas)
                d.text((10, 14), "LEFT", fill=(255, 255, 255), font=font)
                d.text((1000, 14), "RIGHT", fill=(255, 255, 255), font=font)
                canvas.save(D / "pairs" / f"{name}-{rid}-{suffix}.png")
                key[f"{name}-{rid}-{suffix}"] = {"left": l, "right": r}
    (D / "key.json").write_text(json.dumps(key, indent=1))
    print(len(key), "pairs")
