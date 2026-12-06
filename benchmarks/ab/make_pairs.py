"""Blind pairs for an outside judge: for each site, put two variants side by side in random order.
Writes ab/pairs/<set>-<id>.png and ab/pairs/key-<set>.json (which side is which). Usage: make_pairs.py X,Y [seed]"""
import json, os, random, sys
from PIL import Image, ImageDraw, ImageFont

import os
AB = os.environ.get("AB_DIR", os.path.dirname(os.path.abspath(__file__))).rstrip("/\\") + "/"
x, y = sys.argv[1].split(",")
rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
LABEL = sys.argv[3] if len(sys.argv) > 3 else "set"
ids = [l.split("\t")[0] for l in open(AB + "prompts.tsv", encoding="utf8").read().splitlines() if l.strip()]
os.makedirs(AB + "pairs", exist_ok=True)
key = {}
font = ImageFont.truetype("arial.ttf", 28)
for rid in ids:
    a, b = f"{AB}shots/{rid}-{x}-d.png", f"{AB}shots/{rid}-{y}-d.png"
    if not (os.path.exists(a) and os.path.exists(b)):
        continue
    left, right = (a, b) if rng.random() < 0.5 else (b, a)
    key[rid] = {"left": x if left == a else y, "right": y if left == a else x}
    L, R = (Image.open(p).convert("RGB").resize((960, 600)) for p in (left, right))
    canvas = Image.new("RGB", (960 * 2 + 30, 600 + 60), (40, 40, 40))
    canvas.paste(L, (0, 60)); canvas.paste(R, (990, 60))
    d = ImageDraw.Draw(canvas)
    d.text((10, 14), "LEFT", fill=(255, 255, 255), font=font)
    d.text((1000, 14), "RIGHT", fill=(255, 255, 255), font=font)
    canvas.save(f"{AB}pairs/{LABEL}-{rid}.png")
json.dump(key, open(f"{AB}pairs/key-{LABEL}.json", "w"), indent=1)
print(len(key), "pairs")
