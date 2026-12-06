"""Measure every run page: screenshots (1440x900 and 390x844), fonts, accent colour, console errors,
mobile overflow, Polira design lint and taste score. Writes ab/metrics.json. Usage: measure.py [variants, e.g. A,C,B]"""
import io, json, os, sys, colorsys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf8")
AB = os.environ.get("AB_DIR", os.path.dirname(os.path.abspath(__file__))).rstrip("/\\") + "/"
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backend"))
sys.path.insert(0, ".")
os.environ.pop("SLOPGATE_DATABASE_URL", None)
from slopgate.design.lint import lint_html
from slopgate import builds
from playwright.sync_api import sync_playwright

variants = (sys.argv[1] if len(sys.argv) > 1 else "A,C,B").split(",")
ids = [l.split("\t")[0] for l in open(AB + "prompts.tsv", encoding="utf8").read().splitlines() if l.strip()]
os.makedirs(AB + "shots", exist_ok=True)
out_path = AB + "metrics.json"
metrics = json.load(open(out_path, encoding="utf8")) if os.path.exists(out_path) else {}

PROBE = """() => {
  const fam = el => el ? getComputedStyle(el).fontFamily.split(',')[0].replace(/["']/g,'').trim() : null;
  const h = document.querySelector('h1') || document.querySelector('h2');
  const btn = [...document.querySelectorAll('a,button')].find(e => {
    const bg = getComputedStyle(e).backgroundColor; return bg && bg !== 'rgba(0, 0, 0, 0)' && bg !== 'transparent'; });
  return {heading_font: fam(h), body_font: fam(document.body),
          body_bg: getComputedStyle(document.body).backgroundColor,
          button_bg: btn ? getComputedStyle(btn).backgroundColor : null,
          imgs: document.images.length, svgs: document.querySelectorAll('svg').length,
          anims: document.getAnimations().length,
          overflow: document.documentElement.scrollWidth > window.innerWidth + 1};
}"""


def hue_name(rgb):
    if not rgb or "rgb" not in rgb:
        return None
    parts = [float(x) for x in rgb[rgb.index("(") + 1:rgb.index(")")].split(",")[:3]]
    h, l, s = colorsys.rgb_to_hls(*(p / 255 for p in parts))
    if s < 0.18 or l < 0.08 or l > 0.92:
        return "neutral"
    deg = h * 360
    for name, top in (("red", 15), ("orange", 45), ("yellow", 70), ("green", 160), ("teal", 195), ("blue", 225), ("indigo", 255), ("violet", 290), ("pink", 340), ("red", 361)):
        if deg < top:
            return name


with sync_playwright() as p:
    browser = p.chromium.launch()
    for rid in ids:
        for v in variants:
            f = f"{AB}runs/{rid}/{v}/index.html"
            if not os.path.exists(f):
                continue
            html = open(f, encoding="utf8", errors="replace").read()
            m = {"bytes": len(html)}
            try:
                lint = lint_html(html)
                m["design"] = lint.get("score")
                m["failed"] = [x.get("id") for x in lint.get("failed", [])]
            except Exception as e:  # a page the lint cannot read still gets its screenshots
                m["design_error"] = repr(e)[:200]
            try:
                m["taste"] = (builds.taste_of(html) or {}).get("score")
            except Exception as e:
                m["taste_error"] = repr(e)[:200]
            errors = []
            for vw, vh, tag in ((1440, 900, "d"), (390, 844, "m")):
                page = browser.new_page(viewport={"width": vw, "height": vh})
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto("file:///" + f, wait_until="networkidle", timeout=30000)
                page.wait_for_timeout(1800)
                page.screenshot(path=f"{AB}shots/{rid}-{v}-{tag}.png")
                probe = page.evaluate(PROBE)
                if tag == "d":
                    m.update({k: probe[k] for k in ("heading_font", "body_font", "body_bg", "button_bg", "imgs", "svgs", "anims")})
                    m["accent_hue"] = hue_name(probe["button_bg"])
                else:
                    m["mobile_overflow"] = probe["overflow"]
                page.close()
            m["console_errors"] = len(errors)
            metrics.setdefault(rid, {})[v] = m
            print(rid, v, m.get("design"), m.get("taste"), m.get("heading_font"), m.get("accent_hue"), "overflow" if m.get("mobile_overflow") else "", f"err={len(errors)}")
            json.dump(metrics, open(out_path, "w", encoding="utf8"), indent=1)
    browser.close()
print("done")
