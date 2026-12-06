"""Contact sheet of one variant's desktop shots: 6 x 4 grid. Usage: sheet.py <variant> [d|m]"""
import os, sys
from PIL import Image, ImageDraw, ImageFont
AB = os.environ.get("AB_DIR", os.path.dirname(os.path.abspath(__file__))).rstrip("/\\") + "/"
v = sys.argv[1]; tag = sys.argv[2] if len(sys.argv) > 2 else "d"
ids = [l.split("\t")[0] for l in open(AB + "prompts.tsv", encoding="utf8").read().splitlines() if l.strip()]
W, H = (480, 300) if tag == "d" else (195, 422)
cols = 6
rows = (len(ids) + cols - 1) // cols
sheet = Image.new("RGB", (cols * W, rows * (H + 24)), (20, 20, 20))
d = ImageDraw.Draw(sheet)
font = ImageFont.truetype("arial.ttf", 16)
for i, rid in enumerate(ids):
    p = f"{AB}shots/{rid}-{v}-{tag}.png"
    x, y = (i % cols) * W, (i // cols) * (H + 24)
    d.text((x + 6, y + 3), rid, fill=(255, 214, 10), font=font)
    if os.path.exists(p):
        sheet.paste(Image.open(p).convert("RGB").resize((W, H)), (x, y + 24))
sheet.save(f"{AB}sheet-{v}-{tag}.jpg", quality=82)
print("ok")
