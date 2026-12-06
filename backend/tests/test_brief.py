"""design_brief, the taste genome, the anti-collapse sampler, the inner loop (surgical delta) and the outer loop
(taste ledger), plus the house-style check, find_images, rate_design and their REST/MCP routes. No network."""
import itertools
import math
import random
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as broker
from slopgate.design import brief as B
from slopgate.design import delta as D
from slopgate.design import genome as G
from slopgate.design import learn as L
from slopgate.design import photos
from slopgate.design.canon import CANON, DEFAULT_HERO, allowed_rules, canon
from slopgate.design.frames import frame_findings
from slopgate.design.house import house_tells, is_warm_offwhite
from slopgate.design.lint import lint
from slopgate.design.recipes import PAGES, RECIPES
from slopgate.design.styles import FONTS, STYLES
from slopgate.gate.checks import OVERUSED_FONTS
from slopgate.guard import RateLimiter
from slopgate.store import TasteFileStore

client = TestClient(broker.app)
PROMPTS = Path(__file__).resolve().parents[2] / "benchmarks" / "ab" / "prompts.tsv"
SPACE_SIZE = 28_094_155  # compute_taste_space_size() inside the style canons; pinned so any change is deliberate
SYSTEM_FONTS = {"inter", "roboto", "arial", "helvetica", "system-ui", "open sans", "segoe ui", "georgia", "times new roman"}


@pytest.fixture(autouse=True)
def no_photo_network(monkeypatch):
    """The server's brief route searches Openverse for real photos; these tests never touch the network."""
    monkeypatch.setattr(photos, "search_photos", lambda *a, **k: [])


def faithful_page(b: dict, hero: str | None = None) -> str:
    """A page that uses the brief exactly as told: its link, tokens, base, grid, motion and art."""
    hero = hero or ('<h1 class="rv" style="--i:0">Bread from Mill Street, baked at four</h1>'
                    '<p class="rv" style="--i:1">Sourdough and rye, sold until it runs out.</p>'
                    '<p class="rv" style="--i:2"><a class="btn" href="/order">Order a loaf</a> <a href="/story">Our story</a></p>')
    motion = "".join(RECIPES[m]["css"] for m in b["motion"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Crumb</title><meta name="description" content="A sourdough bakery on Mill Street in Leeds, open seven till three.">
{b['fonts']['link']}<style>{b['tokens_css']}{b['base_css']}{b['grid_css']}{motion}</style></head>
<body><a class="skip" href="#main">Skip to content</a>
<header><nav aria-label="Main"><a href="/">Crumb</a> <a href="/bread">Bread</a> <a href="/visit">Visit</a></nav></header>
<main id="main"><section class="hero"><div class="g"><div>{hero}</div><div>{b['svg']}</div></div></section>
<section><h2>What we bake</h2><p>Three loaves a day, baked from four in the morning. Rye on Fridays, spelt on Saturdays.</p></section>
<section><h2>Visit</h2><p>12 Mill Street, Leeds. Open seven till three, Tuesday to Sunday.</p></section></main>
<footer><p>12 Mill Street, Leeds.</p></footer></body></html>"""


# ---------------------------------------------------------------- (1) the space: exact, cross-checked

def test_space_size_is_exact():
    n = G.compute_taste_space_size()
    assert n == SPACE_SIZE
    assert L.space_size() == n


def _reduced(lineage: str) -> dict:
    full = G.allowed(lineage)
    return {a: tuple(v[:4] if a == "type" else v[:3]) for a, v in full.items()}


def test_space_formula_matches_brute_force_on_a_reduced_spec():
    lineages = ["pixel", "neon", "calm-medical"]
    brute = 0
    for lineage in lineages:
        ok = _reduced(lineage)
        axes = [a for a in G.AXES if a != "lineage"]
        for combo in itertools.product(*(ok[a] for a in axes)):
            g = {"lineage": lineage, **dict(zip(axes, combo))}
            # independent check: every allowed value, and no banned pair
            brute += all(not G._banned(a, g[a], b, g[b]) for a, b in itertools.combinations(G.AXES, 2))
    assert brute == G.compute_taste_space_size(lineages, allowed_fn=_reduced) > 0
    assert brute == sum(1 for _ in G.enumerate_valid(lineages, allowed_fn=_reduced))


def test_every_counted_value_changes_the_output():
    # Honesty rule: only named values that change output are counted. Each axis value maps to its own CSS, tokens,
    # motion spec, art or palette rule, so no two values of an axis are the same thing under two names.
    def distinct(rows):
        rows = list(rows)
        return len(set(rows)) == len(rows)
    assert distinct(v["css"] for v in G.GRIDS.values())
    assert distinct(v["css"] for v in G.COMPONENTS.values())
    assert distinct(tuple(v["tokens"].items()) for v in G.DENSITIES.values())
    assert distinct((v["d"], v["out"], v["inout"], v["entrance"], v["scroll"], v["hover"]) for v in G.MOTIONS.values())
    assert distinct(repr(G.motif_args(m)) for m in G.VALUES["motif"])
    assert distinct(G.RATIOS.values()) and distinct(G.LAWS.values())
    pal = {"ink": "#111111", "line": "#cccccc", "dark": False}
    assert distinct(B._texture_css(t, pal) for t in G.TEXTURES)
    assert set(G.ACCENT_RULES) == {"single-accent", "duotone", "tinted-ink", "signal-only", "complement"}
    g = G.random_genome(random.Random(3), "neon")
    pals = {rule: B.palette({**g, "colour": f"dark/{rule}/none"}, 5) for rule in G.ACCENT_RULES}
    assert pals["duotone"]["heading"] != pals["duotone"]["ink"] and pals["signal-only"]["link"] == pals["signal-only"]["ink"]
    assert len({tuple(sorted(p.items())) for p in pals.values()}) == len(pals)


def test_genome_id_round_trips():
    rng = random.Random(11)
    for _ in range(200):
        g = G.random_genome(rng, rng.choice(list(STYLES)))
        page, salt = rng.randrange(2 * len(PAGES)), rng.randrange(G.SALT_RANGE)
        gid = G.encode_id(g, page, salt)
        assert re.fullmatch(r"[0-9a-z]+-[0-9a-z]{3}", gid)
        assert B.decode(gid) == (g, page % len(PAGES), salt, page >= len(PAGES))
    for bad in ("", "nope", "zzzzzzzzzzzz-000", "abc-zzz", None, 42):
        with pytest.raises(ValueError):
            B.decode(bad)


# ---------------------------------------------------------------- (2) 24 benchmark briefs

def _prompts():
    rows = []
    for line in PROMPTS.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        text = parts[1]
        page = next((p for k, p in (("store", "store"), ("web app", "app"), ("app", "app"), ("dashboard", "dashboard"),
                                    ("portfolio", "portfolio"), ("docs", "docs")) if k in text.lower()), "landing")
        rows.append((parts[0], text, parts[2] if len(parts) > 2 and parts[2].strip() else None, page))
    return rows


def test_24_benchmark_briefs_are_distinct_and_free_of_house_tells_and_overused_fonts():
    rows = _prompts()
    assert len(rows) == 24
    ledger = L.TasteLedger()
    combos, triples = set(), set()
    for i, (_, text, style, page) in enumerate(rows):
        b = B.design_brief(text[:300], style, page, None, ledger=ledger, salt=i)
        f, p = b["fonts"], b["palette"]
        combo = (f["display"], f["body"], p["bg"], b["genome"]["grid"])
        assert combo not in combos
        combos.add(combo)
        triples.add((f["display"], f["body"], b["genome"]["grid"]))
        assert {f["display"].lower(), f["body"].lower()}.isdisjoint(set(OVERUSED_FONTS) | SYSTEM_FONTS)
        assert not is_warm_offwhite(p["bg"]) or B.CREAM_ASK.search(f"{style} {text}")
        page_html = faithful_page(b)
        assert house_tells(page_html, allow_bg=p["bg"]) == [], (b["genome_id"], house_tells(page_html, allow_bg=p["bg"]))
        assert "font-style:italic" not in b["base_css"] + b["tokens_css"]
        assert len(b["text"]) <= B.MAX_CHARS
    assert len(triples) == 24  # stronger than asked: no font pair + grid repeats either


def _in_ranges(h: float, ranges, slack: float = 12) -> bool:
    return any((h - lo + slack) % 360 <= (hi - lo) + 2 * slack for lo, hi in ranges)


BENCH_STYLES = sorted({r[2] for r in _prompts() if r[2]})


@pytest.mark.parametrize("style", BENCH_STYLES)
def test_twenty_briefs_per_named_benchmark_style_keep_the_style_canon(style):
    from slopgate.design.canon import SAFE_GRIDS, canon, is_muddy
    from slopgate.design.house import oklch_of
    from slopgate.design.color import hex_to_rgb
    lineage = B.match_styles(style)[0][0]
    cn, st = canon(lineage), STYLES[lineage]
    ledger = L.TasteLedger()
    for salt in range(20):
        b = B.design_brief(f"A site for {style} fans", style, "landing", None, ledger=ledger, salt=salt)
        g, p, f = b["genome"], b["palette"], b["fonts"]
        assert g["lineage"] == lineage
        assert (f["display"], f["body"]) in st["fonts"]  # own fonts only, no other style's type mixed in
        assert g["motif"] == G.motif_of(lineage)  # own ornament only
        assert g["grid"] in cn.get("grids", SAFE_GRIDS) and g["grid"] in SAFE_GRIDS
        pol, _, tex = g["colour"].split("/")
        assert pol in cn.get("pol", (pol,)) and tex in cn.get("tex", (tex,))
        if cn.get("pol") == ("dark",):
            assert b["dark"]
        if cn.get("pol") == ("light",):
            assert not b["dark"]
        if cn.get("display"):
            assert FONTS[f["display"]][0] == cn["display"]
        bg_l, bg_c, _ = oklch_of(hex_to_rgb(p["bg"]))
        assert not is_muddy(bg_l, bg_c), (b["genome_id"], p["bg"])
        if cn.get("acc") and pol != "drenched":
            _, fc, fh = oklch_of(hex_to_rgb(p["fill"]))
            assert fc < 0.03 or _in_ranges(fh, cn["acc"]), (b["genome_id"], p["fill"], fh)
        if cn.get("must"):
            assert cn["must"] in b["text"]
        glow_banned = any(x.startswith("glow blobs") for x in b["banned"])
        assert glow_banned != bool(cn.get("glow"))


@pytest.mark.parametrize("page", ["app", "dashboard", "store"])
def test_app_dashboard_and_store_briefs_keep_the_brand_small_and_the_product_in_the_first_800px(page):
    product = {"dashboard": "SunLedger, home solar monitoring", "app": "Side B cassette player",
               "store": "Tiny Castle Games, an indie game studio"}[page]
    for style in ("retro cassette", "swiss", "pixel", None):
        b = B.design_brief(product, style, page, salt=5)
        text, css = b["hero"]
        assert f"## Hero (one large signature piece): {B.APP_FIRST[page]}." in b["text"]
        assert "no big title" in text and "brand small" in text and "first 800px" in text
        assert css == B.APP_CSS and ":root body h1{font-size:clamp(1.25rem,1rem + .8vw,1.75rem)" in css and f"```css\n{css}\n```" in b["text"]
        assert {"dashboard": "stat tiles", "app": "play/pause", "store": "product grid"}[page] in text
        assert any("the product UI itself" in note for _, note in b["layout"]["sections"])
        assert "Never a headline alone in empty space" in b["text"]


@pytest.mark.parametrize("lineage", [k for k in CANON if CANON[k].get("hero")])
def test_each_canon_style_demands_one_large_signature_hero_with_finished_css(lineage):
    text, css = CANON[lineage]["hero"]
    b = B.design_brief("Static Bloom, a weekend music festival", lineage, "landing", salt=2)
    assert b["genome"]["lineage"] == lineage and f"## Hero (one large signature piece): {text}." in b["text"]
    if css:
        assert f"```css\n{css}\n```" in b["text"]
        motion = "".join(RECIPES[m]["css"] for m in b["motion"])
        page = faithful_page(b).replace("</style>", css + "</style>", 1).replace(motion, motion)
        bad = {f["id"] for f in lint(page)["failed"]} - allowed_rules(lineage)
        assert not bad, (lineage, bad)  # the hero CSS breaks only what the canon allows on purpose
    if CANON[lineage].get("art") == "":
        assert b["svg"] == "" and "## Art" not in b["text"]
    else:
        assert b["svg"] and "## Art" in b["text"]
    if lineage == "dark-academia":
        assert "radialGradient" in b["svg"]  # the candlelit window, not the generic laurel
    if lineage in ("art-deco", "neon", "vaporwave"):
        assert "never behind" in text and ".hero .art{display:block" in css  # the art in its own row, not a backdrop
    if lineage == "swiss":
        assert "15rem" in css and "var(--fill)" in css  # poster scale with a red numeral
        assert "grid-column:1/-1" in css and "max-inline-size:none" in css  # no narrow cell caps the clamp
    if lineage == "brutalist":
        assert "17rem" in css and "grid-column:1/-1" in css and "6px solid" in css and b["svg"] == ""


BEHIND = re.compile(r"z-index:\s*-|position:\s*absolute|inset:\s*0|\.hero\s*>\s*\.art\{position")


def test_no_hero_recipe_puts_art_behind_the_text():
    heroes = [CANON[k]["hero"] for k in CANON if CANON[k].get("hero")] + [DEFAULT_HERO, (B.PHOTO_HERO, "")]
    for text, css in heroes:
        assert not BEHIND.search(css), (text[:40], css)
        assert "backdrop" not in text and "over the" not in text and "over it" not in text, text
    for key in STYLES:
        t = B.design_brief("Sunset Tapes, a synthwave record label", key, salt=4)["text"]
        assert "Art sits beside or below the text block, never behind it." in t
        assert not re.search(r"backdrop(?!-filter)", t.split("## Layout", 1)[1].split("## Motion", 1)[0]), key


EMPTY_FRAMES = {
    "dashed box": '<style>.hero-art{border:2px dashed #999;aspect-ratio:4/3}</style><div class="hero-art"></div>',
    "img no src": '<img alt="Our bakery">',
    "img hash src": '<img src="#" alt="Our bakery">',
    "placeholder host": '<img src="https://via.placeholder.com/600x400" alt="x">',
    "figure without media": '<figure class="shot"><figcaption>Our oven</figcaption></figure>',
    "empty panel": '<div class="panel"></div>',
    "empty terminal": '<div class="terminal-window">  <!-- output --> </div>',
    "empty pre": "<pre><code></code></pre>",
    "placeholder words": "<div class=card><p>Image placeholder</p></div>",
    "inline dashed": '<div style="border:1px dashed #ccc;height:300px">Photo</div>',
}


@pytest.mark.parametrize("case", list(EMPTY_FRAMES))
def test_empty_or_placeholder_frames_are_flagged(case):
    page = f"<main><section class=hero><h1>Crumbly</h1>{EMPTY_FRAMES[case]}</section></main>"
    assert "empty-frame" in {f["rule"] for f in frame_findings(page)}, case


def test_real_frames_and_ordinary_dashes_are_not_flagged():
    ok = ('<style>hr{border-top:1px dashed #ccc}.drop-zone{border:2px dashed}.cart{border:1px solid}'
          '.sun{background:radial-gradient(#f90,#c30)}</style>'
          '<header><a class="cart" href="/cart"><span class="cart-count"></span></a></header>'
          '<main><section class="hero"><h1>Crumbly</h1><figure class="art"><img src="https://live.staticflickr.com/1/2.jpg"'
          ' width="1200" height="800" alt="A loaf"><figcaption>Photo: A, CC0</figcaption></figure></section>'
          '<section><div class="chart"></div><pre><code>npx shipit deploy</code></pre>'
          '<span class="art sun"></span>'  # CSS-drawn art: painted by a background, not empty
          '<div class="panel" role="tabpanel" id="day"></div><pre class="terminal" id="out"></pre>'  # filled by script
          '<figure class="quote"><blockquote>Best loaf in Leeds.</blockquote><figcaption>Sam</figcaption></figure>'
          '</section></main><script>document.getElementById("out").textContent = "ok"</script>')
    assert frame_findings(ok) == []
    for key in STYLES:  # a page built faithfully from any brief has no empty frame
        assert frame_findings(faithful_page(B.design_brief("Sourdough bakery in Leeds", key, salt=1))) == [], key


def test_hero_art_below_the_first_screen_is_flagged():
    below = ('<main><section class="hero"><h1>Fern &amp; Fig</h1><p>Plants for dark flats.</p></section>'
             '<section><h2>Shop</h2><img src="https://live.staticflickr.com/1/2.jpg" alt="A fern"></section></main>')
    assert [f["rule"] for f in frame_findings(below)] == ["hero-art-below-fold"]
    beside = below.replace("<p>Plants", '<svg class="art" viewBox="0 0 10 10"></svg><p>Plants')
    assert frame_findings(beside) == []


def test_check_site_reports_empty_frames_with_and_without_a_genome(fresh):
    page = sloppy_page().replace("</main>", '<section><div class="photo-frame"></div></section></main>')
    gid = B.design_brief("Sourdough bakery", "editorial", salt=1)["genome_id"]
    delta = D.check_genome(page, gid)["delta"]
    item = next(i for i in delta if i["rule"] == "empty-frame")
    assert "photo-frame" in item["where"] and "find_images" in item["do"]
    text = mcp("check_site", html=page)["content"][0]["text"]
    assert "Empty or placeholder image frame" in text and "Nothing to fix." not in text


def fake_search(seen):
    def search(q, count=6, **k):
        seen.append(q)
        return [{"url": f"https://live.staticflickr.com/65535/{i}_{q.split()[0]}.jpg", "width": 1024, "height": 683,
                 "credit_html": f'"{q} {i}" by A, CC0', "title": q} for i in range(count)]
    return search


@pytest.mark.parametrize("product,page", [("Pawtrail, a dog-walking service in Leeds", "landing"),
                                          ("Crumbly, a small sourdough bakery", "landing"),
                                          ("a portfolio site for a wedding photographer named Maya Okafor", "portfolio")])
def test_photographable_subjects_get_a_photo_hero_with_real_urls(product, page):
    seen = []
    b = B.design_brief(product, None, page, salt=3, photo_search=fake_search(seen))
    assert seen and b["hero"][0] in B.PHOTO_HEROES and len(b["photos"]["found"]) == 2
    url = b["photos"]["found"][0]["url"]
    assert url in b["text"] and "USE the first as the hero image" in b["text"] and "1024x683" in b["text"]
    assert b["photos"]["found"][0]["credit_html"] in b["text"]
    if "photographer" in product or "bakery" in product:
        assert b["svg"] == "" and "## Art" not in b["text"]  # a photo hero, no geometric ornament
    if "photographer" in product:
        assert b["genome"]["lineage"] in B.PHOTO_LINEAGES
    for nothing in (lambda *a, **k: [], lambda *a, **k: 1 / 0):  # none found or a network error: the SVG art, never a box
        b = B.design_brief(product, None, page, salt=3, photo_search=nothing)
        assert b["photos"]["found"] == [] and "never an empty box" in b["text"]
        assert b["svg"] or canon(b["genome"]["lineage"]).get("art") == ""


def test_brief_route_puts_found_photo_urls_into_the_brief(fresh, monkeypatch):
    monkeypatch.setattr(photos, "search_photos", fake_search([]))
    text = mcp("design_brief", product="Ember & Oak, a specialty coffee roaster")["content"][0]["text"]
    assert "https://live.staticflickr.com/65535/0_" in text and "USE the first as the hero image" in text
    dash = client.post("/api/v1/brief", json={"product": "SunLedger solar monitoring", "page": "dashboard"}).json()
    assert dash["photos"]["found"] == []  # app and dashboard pages show the product UI, not a photo


def test_terminal_output_wraps_inside_its_panel():
    for key in STYLES:
        b = B.design_brief("shipit, a developer CLI tool", key, salt=2)
        assert "pre{white-space:pre-wrap;overflow-wrap:anywhere;max-inline-size:100%}" in b["base_css"]
        assert "overflow-x:auto" not in b["base_css"]
    text, css = CANON["terminal"]["hero"]
    assert "white-space:pre-wrap" in css and "white-space:pre}" not in css and "overflow-x" not in css
    assert "wraps inside the panel" in text and "never clipped" in text


def test_style_fixes_from_round_three_judging():
    kids = G.allowed("playful-kids")["component"]
    assert set(kids) <= {"soft-block", "tactile-switch", "gel-capsule"} and kids
    for salt in range(10):
        b = B.design_brief("Byte Size, a kids coding club", "playful kids", salt=salt)
        assert b["genome"]["component"] in kids and "rounded" in b["text"] and "border-radius:999px" in b["text"]
        assert b["genome"]["colour"].endswith("/none")
    b = B.design_brief("Still Point yoga studio", "calm minimal", salt=1)
    assert "header nav{display:flex;flex-wrap:wrap;align-items:center" in b["base_css"]
    assert ".menu-toggle{display:none}@media (max-width:48rem){.menu-toggle{display:inline-flex}}" in b["base_css"]


def test_canon_hero_rules_are_not_reported_back_as_findings():
    gid = B.design_brief("Grid 26 design conference", "swiss", salt=1)["genome_id"]
    t = B.tokens(*B.decode(gid)[:3], B.decode(gid)[3])
    big = sloppy_page().replace("font-size:4rem", "font-size:15rem")
    rules = {i["rule"] for i in D.check_genome(big, gid)["delta"]}
    assert "hero-size" not in rules and t["hero"][1]
    gid = B.design_brief("Grid 26 design conference", "editorial", salt=1)["genome_id"]
    assert "hero-size" in {i["rule"] for i in D.check_genome(big, gid)["delta"]}  # still flagged off-canon


def test_buttons_and_links_use_only_the_palette_accent():
    from slopgate.design.house import oklch_of
    from slopgate.design.color import hex_to_rgb
    for key in STYLES:
        for salt in range(8):
            b = B.design_brief("Marginalia bookshop", key, salt=salt)
            p, pol = b["palette"], b["genome"]["colour"].split("/")[0]
            assert "no other hue for actions" in b["text"]
            assert p["link"] in (p["accent"], p["ink"])
            if pol == "drenched":
                assert p["fill"] == p["ink"]  # drenched: the button is ink on the ground, no new hue
                continue
            _, fc, fh = oklch_of(hex_to_rgb(p["fill"]))
            _, ac, ah = oklch_of(hex_to_rgb(p["accent"]))
            if fc > 0.04 and ac > 0.04:
                assert min(abs(fh - ah), 360 - abs(fh - ah)) <= 25, (key, salt, p["fill"], p["accent"])


def test_no_style_gets_a_muddy_ground():
    from slopgate.design.canon import is_muddy
    from slopgate.design.house import oklch_of
    from slopgate.design.color import hex_to_rgb
    for key in STYLES:
        for salt in range(10):
            bg = B.design_brief("Coffee roaster", key, salt=salt)["palette"]["bg"]
            l_, c, _ = oklch_of(hex_to_rgb(bg))
            assert not is_muddy(l_, c), (key, salt, bg)


def test_a_page_built_faithfully_from_any_brief_passes_every_check():
    for key in STYLES:
        b = B.design_brief("Sourdough bakery in Leeds", key, "landing", None, salt=1)
        r = lint(faithful_page(b))
        assert r["failed"] == [], (key, b["genome_id"], [(f["id"], f.get("evidence")) for f in r["failed"]])


# ---------------------------------------------------------------- (3) inner loop: the surgical delta

SLOP_CSS = ("body{margin:0;background:#f6f3ee;color:#8a8580;font-family:Inter,system-ui,sans-serif;line-height:1.2}"
            "h1{font-family:'Playfair Display',Georgia,serif;font-size:4rem;line-height:1.1}"
            ".eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.2em}"
            ".btn{display:inline-block;border-radius:999px;padding:.8em 1.6em;background:#c2410c;color:#fff;text-decoration:none}"
            ".btn:hover{background:#9a3412}.btn:active{transform:translateY(1px)}"
            ".btn-ghost{border-radius:999px;padding:.8em 1.6em;border:1px solid #333;color:#333}:focus{outline:none}"
            ".rv{animation:rise 600ms ease-out both;animation-delay:calc(var(--i,0)*80ms)}"
            "@keyframes rise{from{opacity:0;transform:translateY(1rem)}}")
SLOP_HERO = ('<p class="eyebrow">Est. 2019, Leeds</p><h1 class="rv" style="--i:0">Bread baked <em>slowly</em></h1>'
             '<p class="rv" style="--i:1">Sourdough and rye, sold until it runs out.</p>'
             '<div class="ctas rv" style="--i:2"><a class="btn" href="/order">Order a loaf</a>'
             '<a class="btn btn-ghost" href="/story">Our story</a></div>')


def sloppy_page() -> str:
    b = {"fonts": {"link": ""}, "tokens_css": SLOP_CSS, "base_css": "", "grid_css": "", "motion": [], "svg": ""}
    return faithful_page(b, SLOP_HERO).replace('<div class="g"><div>', "<div><div>")


@pytest.mark.parametrize("style", ["swiss", "pixel", "neon y2k", "retro cassette", "calm minimal", "brutalist"])
def test_delta_tokens_take_a_sloppy_page_to_zero_findings_without_breaking_passing_checks(style):
    gid = B.design_brief("Sourdough bakery in Leeds", style, "landing", None, salt=3)["genome_id"]
    slop = sloppy_page()
    ledger = L.TasteLedger()
    r1 = D.check_genome(slop, gid, ledger)
    rules = {i["rule"] for i in r1["delta"]}
    assert {"kicker-above-h1", "italic-accent-headline", "warm-offwhite-bg", "pill-pair-hero", "default-font"} <= rules
    assert r1["pass"] == 0 and r1["findings"] >= 10 and not r1["done"]
    assert all(i["css"] or i["replace"] or i["remove"] for i in r1["delta"])  # every item is a concrete edit
    text = D.check_text(r1)
    assert "make it better" not in text.lower() and "pass 1 of 3" in text and "house-style tells: 5" in text
    fixed = D.apply_delta(slop, r1["delta"])
    r2 = D.check_genome(fixed, gid, ledger)
    assert r2["findings"] == 0 and r2["done"] and r2["pass"] == 1 and r2["previous"] == [r1["findings"]]
    before = {f["id"] for f in lint(slop)["failed"]}
    assert {f["id"] for f in lint(fixed)["failed"]} <= before  # nothing that passed now fails
    assert ledger.passes[gid] == [r1["findings"], 0]


def test_loop_stops_at_max_passes():
    gid = B.design_brief("Sourdough bakery", "swiss", salt=2)["genome_id"]
    ledger = L.TasteLedger()
    results = [D.check_genome(sloppy_page(), gid, ledger) for _ in range(3)]
    assert [r["pass"] for r in results] == [0, 1, 2] and [r["done"] for r in results] == [False, False, True]
    assert "Stop: 3 passes reached" in D.check_text(results[-1]) and "rate_design" in D.check_text(results[-1])


# ---------------------------------------------------------------- (4) outer loop: 50 simulated rated runs

def _entropy(counts: Counter) -> float:
    n = sum(counts.values())
    return -sum(c / n * math.log(c / n) for c in counts.values())


def test_fifty_rated_runs_move_weight_from_slop_to_craft_and_keep_exploring():
    ledger = L.TasteLedger()
    sloppy, craft = ("component", "hairline-outline"), (("grid", "swiss-12"), ("component", "sharp-architectural"))
    for i in range(50):
        b = B.design_brief("Ledger app for accountants", "swiss", "landing", None, ledger=ledger, salt=i)
        g = b["genome"]
        if g[sloppy[0]] == sloppy[1]:
            stars = 1
        elif all(g[a] == v for a, v in craft):
            stars = 5
        else:
            stars = 3
        ledger.rate(b["genome_id"], g, stars)
    slop_stat = ledger.value_stat(*sloppy)
    assert slop_stat and slop_stat["sum"] / slop_stat["n"] < 2.0  # lost weight (neutral is 3)
    pair = ledger.stat("g2:grid=swiss-12|component=sharp-architectural")
    assert pair and pair["sum"] / pair["n"] > 4.0  # gained weight
    # keep exploring: draw 400 genomes from the learned ledger; entropy per axis stays above the floor's bound
    rng = random.Random(9)
    comps = Counter(L.sample_genome(rng, ["swiss"], ledger)["component"] for _ in range(400))
    k = len(G.allowed("swiss")["component"])
    assert _entropy(comps) >= 0.9 * L.EXPLORE_FLOOR * math.log(k)
    assert comps[sloppy[1]] > 0  # the floor keeps even the demoted value alive
    assert L.EXPLORE_FLOOR >= 0.20


def test_anti_collapse_rejects_near_duplicates_of_recent_history():
    ledger = L.TasteLedger()
    seen = []
    for i in range(24):
        b = B.design_brief("Ledger app for accountants", "swiss", ledger=ledger, salt=i)
        seen.append(b["genome"])
    close = sum(1 for a, c in itertools.combinations(seen, 2) if G.hamming(a, c) < L.MIN_HAMMING)
    assert close <= 2  # falls back only when every candidate is close


# ---------------------------------------------------------------- the brief itself

def test_brief_is_deterministic_for_a_genome_id_and_complete():
    b = B.design_brief("Retro game store", "pixel", "store", "teenagers", salt=4)
    again = B.design_brief("Retro game store", None, "store", "teenagers", genome_id=b["genome_id"])
    assert again["text"] == b["text"] and again["genome"] == b["genome"]
    for heading in ("## Concept", "## Palette", "## Fonts", "## Tokens", "## Base CSS", "## Grid", "## Layout for the store",
                    "## Motion", "## Art", "## Photos", "## Banned patterns", "## Guardrails", "## Watch out", "## Loop"):
        assert heading in b["text"]
    assert "Emil Kowalski" in b["text"] and "rate_design" in b["text"] and b["genome_id"] in b["text"]
    assert "fonts.googleapis.com/css2?family=" in b["text"]


def test_every_brief_fits_and_its_parts_are_valid():
    long_product = ("Build a page for a product with a long and winding description, " * 5)[:300]
    for i, key in enumerate(STYLES):
        for j, page in enumerate(PAGES):
            product, audience = (long_product, "people who read long sentences after work") if j % 2 else (key, None)
            b = B.design_brief(product, key, page, audience, salt=i * 7 + j)
            assert len(b["text"]) <= B.MAX_CHARS, (key, page, len(b["text"]))
            assert all(v >= m for _, v, m in b["contrast"]), (b["genome_id"], b["contrast"])
            if b["svg"] or canon(key).get("art") != "":  # calm styles carry no ornament on purpose
                ET.fromstring(b["svg"])
                assert len(b["svg"]) < 6000 and 'aria-hidden="true"' in b["svg"]
            assert len(b["motion"]) >= 2 and any("animation-timeline:view" in RECIPES[m]["css"] for m in b["motion"])
            for m in b["motion"]:
                css = RECIPES[m]["css"]
                if re.search(r"animation:|@keyframes", css):
                    assert "prefers-reduced-motion:no-preference" in css, m
            assert b["fonts"]["display"] in FONTS and b["fonts"]["display"].lower() not in B.BANNED_DISPLAY


def test_unknown_and_fuzzy_styles_are_explained_and_cream_needs_asking():
    b = B.design_brief("Dog walking in Leeds", "zzqx")
    assert any("not a style in the library" in n for n in b["notes"])
    fuzzy = B.design_brief("Indie game studio", "pixl")
    assert fuzzy["genome"]["lineage"] == "pixel" and any('Read "pixl"' in n for n in fuzzy["notes"])
    for salt in range(12):
        assert not is_warm_offwhite(B.design_brief("Bakery", "editorial", salt=salt)["palette"]["bg"])
    assert B.design_brief("Bakery", "cream paper editorial", salt=1)["genome_id"].split("-")[1][0] >= "6"


@pytest.mark.parametrize("bad", [{"product": "x"}, {"product": "ok product", "page": "blog"}, {"product": "ok", "style": "s" * 81}])
def test_brief_validation(bad):
    with pytest.raises(ValueError):
        B.design_brief(**bad)


# ---------------------------------------------------------------- house style

HOUSE = """<!doctype html><html lang="en"><head><title>Hearth</title><style>
:root{--bg:#f6f3ee;--ink:#2b2420;--accent:#b4532a}
body{background:var(--bg);color:var(--ink);font-family:Inter,system-ui,sans-serif;margin:0}
h1{font-family:"Fraunces",Georgia,serif;font-size:4rem}h1 em{color:var(--accent)}
.eyebrow{font-size:.8rem;text-transform:uppercase;letter-spacing:.14em}
.btn{display:inline-block;padding:.8rem 1.4rem;border-radius:999px}.btn-primary{background:var(--accent);color:#fff}
.btn-ghost{border:1px solid var(--ink)}</style></head><body><main><section class="hero"><div>
<p class="eyebrow">Small-batch bakery</p><h1>Bread with a <em>slow</em>, honest crust</h1><p>Baked every morning.</p>
<div><a class="btn btn-primary" href="#o">Order a loaf</a><a class="btn btn-ghost" href="#s">Our story</a></div>
</div></section></main></body></html>"""
CLEAN = """<!doctype html><html lang="en"><head><title>Hearth</title><style>body{background:#f4f6f8;color:#111;
font-family:"Bricolage Grotesque",sans-serif}h1{font-family:"Bodoni Moda",serif;font-size:5rem}
.btn{padding:1rem 2rem;border-radius:0;background:#b4532a;color:#fff}</style></head><body><main><section>
<h1>Bread baked at four every morning</h1><p>Naturally leavened.</p><a class="btn" href="#o">Order a loaf</a>
<a href="#s">Read how we bake</a></section></main></body></html>"""


def test_house_style_tells_on_fixtures():
    tells = {t["id"]: t for t in house_tells(HOUSE)}
    assert set(tells) == {"italic-accent-headline", "kicker-above-h1", "warm-offwhite-bg", "pill-pair-hero", "default-font"}
    assert all(t["fix"] and t["evidence"] for t in tells.values())
    assert house_tells(CLEAN) == []
    assert "warm-offwhite-bg" not in {t["id"] for t in house_tells(HOUSE, allow_bg="#f6f3ee")}
    assert is_warm_offwhite("#f6f3ee") and not is_warm_offwhite("#f4f6f8") and not is_warm_offwhite("#ffffff")


@pytest.fixture()
def fresh(monkeypatch):
    ledger = L.TasteLedger()
    monkeypatch.setattr(broker, "_ledger", ledger)
    return ledger


def mcp(name, **arguments):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    return client.post("/mcp", json=body).json()["result"]


def test_check_site_reports_house_tells_without_a_genome(fresh):
    text = mcp("check_site", html=HOUSE)["content"][0]["text"]
    assert "house-style tells: 5" in text and "Delete the kicker" in text


# ---------------------------------------------------------------- tools and routes

FAKE_PHOTOS = [{"url": f"https://img.example/{i}.jpg", "width": 1200, "height": 800, "title": f"Loaf {i}", "creator": "A",
                "license": "cc0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "source_url": f"https://example.org/{i}", "credit_html": f'"Loaf {i}" by A, CC0'} for i in range(8)]


def test_find_images_returns_credits_and_says_when_nothing_is_found(monkeypatch):
    seen = []
    monkeypatch.setattr(photos, "search_photos", lambda q, count=6, **k: seen.append((q, count)) or FAKE_PHOTOS[:count])
    out = B.find_images("bread loaf", 3)
    assert seen == [("bread loaf", 3)] and len(out["photos"]) == 3 and "credit_html" in out["text"]
    monkeypatch.setattr(photos, "search_photos", lambda *a, **k: [])
    assert "No CC0 or public-domain photos found" in B.find_images("bread loaf")["text"]
    for q, c in (("x", 2), ("bread", 0), ("bread", 9), ("bread", True)):
        with pytest.raises(ValueError):
            B.find_images(q, c)


def test_rest_brief_images_rate_and_learning(fresh, monkeypatch):
    monkeypatch.setattr(photos, "search_photos", lambda q, count=6, **k: FAKE_PHOTOS[:count])
    r = client.post("/api/v1/brief", json={"product": "Retro game store", "style": "pixel", "page": "store"})
    assert r.status_code == 200 and r.json()["genome_id"] in r.json()["text"]
    gid = r.json()["genome_id"]
    assert client.post("/api/v1/brief", json={"product": "x"}).status_code == 422
    assert client.post("/api/v1/brief", json={"product": "ok shop", "genome_id": "zz"}).status_code == 422
    assert len(client.get("/api/v1/images", params={"query": "game console", "count": 2}).json()["photos"]) == 2
    assert client.post("/api/v1/images", json={"query": "game console", "count": 9}).status_code == 422
    ok = client.post("/api/v1/rate", json={"genome_id": gid, "stars": 5, "note": "lovely"})
    assert ok.status_code == 201 and ok.json()["note_stored"] is False
    for bad in ({"genome_id": gid, "stars": 6}, {"genome_id": gid, "stars": "4"}, {"genome_id": gid, "stars": True},
                {"genome_id": gid, "stars": 4, "note": "n" * 281}):
        assert client.post("/api/v1/rate", json=bad).status_code == 422
    assert client.post("/api/v1/rate", json={"genome_id": "zzzzzzzzzzzz-000", "stars": 4}).status_code == 400
    taste = client.get("/api/v1/learning").json()["taste"]
    assert taste["space_size"] == SPACE_SIZE and taste["builds"] == 1 and taste["rated"] == 1
    value = next(k for k in fresh.agg if k.startswith("g:grid="))
    assert fresh.agg[value][0] == L.STAR_WEIGHT  # a rating counts three times a check


def test_learning_endpoint_hides_ledger_rows_from_directions(monkeypatch):
    from slopgate.store import FeedbackStore
    store = FeedbackStore()
    store.add_many("t", "b", [("swiss", 4), ("g:grid=swiss-12", 5), ("gpass:abc-000:0:3", 1)])
    monkeypatch.setattr(broker, "_feedback", store)
    body = client.get("/api/v1/learning").json()
    assert body["directions"] == {"swiss": {"n": 1, "mean": 4.0}} and body["total"] == 1


def test_mcp_brief_check_rate_round_trip(fresh):
    text = mcp("design_brief", product="Music festival", style="neon y2k")["content"][0]["text"]
    gid = re.search(r"genome_id ([0-9a-z]+-[0-9a-z]{3})", text).group(1)
    first = mcp("check_site", html=sloppy_page(), genome_id=gid)["content"][0]["text"]
    assert f"Genome {gid}, pass 1 of 3" in first and "Surgical delta" in first
    second = mcp("check_site", html=sloppy_page(), genome_id=gid)["content"][0]["text"]
    assert "pass 2 of 3" in second and "earlier passes:" in second
    bad = mcp("check_site", html=sloppy_page(), genome_id="zzzzzzzzzzzz-000")
    assert bad["isError"] is True and "genome_id" in bad["content"][0]["text"]
    rated = mcp("rate_design", genome_id=gid, stars=4, note="nice")
    assert rated["isError"] is False and "not stored" in rated["content"][0]["text"]
    assert mcp("rate_design", genome_id=gid, stars=9)["isError"] is True
    summary = fresh.summary()
    assert summary["checks_total"] == 2 and summary["findings_first_pass_mean"] is not None


def test_light_endpoints_are_rate_limited_on_a_public_host(fresh, monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(broker, "_light_limiter", RateLimiter(1))
    monkeypatch.setattr(broker, "_rating_limiter", RateLimiter(1))
    assert client.post("/api/v1/brief", json={"product": "Bakery"}).status_code == 200
    assert client.post("/api/v1/brief", json={"product": "Bakery"}).status_code == 429
    stranger = B.design_brief("Bakery", salt=1)["genome_id"]  # decodes, but this server never issued it
    assert client.post("/api/v1/rate", json={"genome_id": stranger, "stars": 3}).status_code == 400
    gid = B.design_brief("Bakery", salt=2, ledger=broker._ledger)["genome_id"]
    assert client.post("/api/v1/rate", json={"genome_id": gid, "stars": 3}).status_code == 201
    assert client.post("/api/v1/rate", json={"genome_id": gid, "stars": 3}).status_code == 429


def test_css_rule_scan_is_linear_on_hostile_style_blocks():
    import time
    from slopgate.design.delta import _rules
    assert list(_rules("<style>@media (min-width:1px){.a{color:red}} .b,.c{x:1}</style>")) == [(".a", "color:red"), (".b,.c", "x:1")]
    start = time.perf_counter()
    list(_rules("<style>" + "a" * 300_000 + "</style>"))
    assert time.perf_counter() - start < 0.5


def test_unissued_or_overlooped_genomes_earn_no_reward():
    ledger = L.TasteLedger()
    stranger = B.design_brief("Bakery", salt=3)["genome_id"]
    D.check_genome("<html><body><h1>Hi</h1></body></html>", stranger, ledger=ledger)
    assert ledger.agg == {}
    mine = B.design_brief("Bakery", salt=4, ledger=ledger)["genome_id"]
    for _ in range(B.MAX_PASSES + 3):
        D.check_genome("<html><body><h1>Hi</h1></body></html>", mine, ledger=ledger)
    rewarded = {k: v[0] for k, v in ledger.agg.items() if k.startswith("g:")}
    assert rewarded and max(rewarded.values()) == B.MAX_PASSES


def test_taste_file_store_persists_and_reloads(tmp_path):
    path = str(tmp_path / "taste.json")
    ledger = L.TasteLedger(TasteFileStore(path))
    b = B.design_brief("Bakery", "swiss", ledger=ledger, salt=1)
    ledger.rate(b["genome_id"], b["genome"], 5)
    again = L.TasteLedger(TasteFileStore(path))
    assert again.agg == ledger.agg and again.rated == {b["genome_id"]: 1} and b["genome_id"] in again.emitted


MENU_SHOWN = ('<style>.menu-btn{display:none}@media (max-width:48rem){.menu-btn{display:inline-flex}}'
              'a.btn,button,nav a,[class*=btn]{display:inline-flex;min-height:44px}</style>'
              '<header><nav><a href="#a">A</a><a href="#b">B</a><a href="#c">C</a></nav>'
              '<button class="menu-btn" aria-expanded="false" aria-controls="n">Menu</button></header>')


def test_menu_button_left_visible_beside_the_desktop_nav_is_flagged():
    # round 4: a later [class*=btn]{display:inline-flex} undid .menu-btn{display:none} on six pages
    assert [f["rule"] for f in frame_findings(MENU_SHOWN)] == ["menu-beside-nav"]
    hidden = MENU_SHOWN.replace("</style>", "@media (min-width:48rem){.menu-btn{display:none!important}}</style>")
    assert not frame_findings(hidden)
    later_hide = MENU_SHOWN.replace("</style>", ".menu-btn{display:none}</style>")
    assert not frame_findings(later_hide)
    no_nav = MENU_SHOWN.replace('<a href="#c">C</a>', "")
    assert not frame_findings(no_nav)  # no row of desktop links, so the toggle is the only navigation
    b = B.design_brief("Ghostline, a VPN", "cyberpunk", salt=1)
    assert "@media (min-width:48rem){.menu-btn{display:none!important}}" in b["base_css"]


def test_tap_target_fix_never_sets_display_on_buttons():
    src = Path(D.__file__).read_text(encoding="utf-8")
    assert "button,nav a,[class*=btn]{min-height:44px}" in src and "[class*=btn]{display" not in src


def test_landing_page_for_an_app_shows_the_app_with_a_small_title():
    for product in ("Streakly, a habit-tracking app", "SunLedger, a solar monitoring dashboard"):
        b = B.design_brief(product, None, "landing", salt=3)
        assert b["hero"] == B.APP_LANDING and "at most 3rem" in b["hero"][0] and "3rem" in b["hero"][1]
    assert B.design_brief("Sourdough bakery in Leeds", None, "landing", salt=3)["hero"] != B.APP_LANDING
    assert B.design_brief("Static Bloom app", "neon", "landing", salt=3)["hero"] == CANON["neon"]["hero"]


def test_named_styles_put_the_style_in_the_headline_itself():
    assert "text-shadow:0 1px 0 #fff" in CANON["neon"]["hero"][1] and "@keyframes tick" in CANON["neon"]["hero"][1]
    assert "prefers-reduced-motion:reduce" in CANON["neon"]["hero"][1] and ".btn{box-shadow" in CANON["neon"]["hero"][1]
    assert "4px 4px 0" in CANON["pixel"]["hero"][1] and "price" in CANON["pixel"]["hero"][0]
    assert ".arch{" in CANON["art-deco"]["hero"][1] and "font-weight:700" in CANON["art-deco"]["hero"][1]
    assert "7rem" in CANON["dark-academia"]["hero"][1] and "oxblood" in CANON["dark-academia"]["hero"][0]
    assert "box-shadow:0 6px 0" in CANON["playful-kids"]["hero"][1] and "chunky" in CANON["playful-kids"]["hero"][0]
    assert "pre-wrap" in CANON["cyberpunk"]["hero"][1] and "terminal" in CANON["cyberpunk"]["hero"][0]


def test_a_second_server_instance_sees_briefs_and_passes_the_first_one_wrote():
    """Serverless hosting runs several instances on one database: a brief issued by one must be rateable and
    countable on another, which re-reads the store instead of trusting what it loaded at start."""
    from slopgate.store import FeedbackStore
    shared = FeedbackStore()  # stands in for the shared Postgres table
    first, second = L.TasteLedger(shared), L.TasteLedger(shared)
    gid = "gfgpvm37-35j"
    first.emit(gid, {}, None)
    first.log_pass(gid, 3)
    assert gid not in second.emitted and second.passes.get(gid) is None
    assert second.sync(min_gap=0) is True
    assert gid in second.emitted and second.passes[gid] == [3]
    assert second.log_pass(gid, 1) == 1  # the next pass is number 1, not a fresh "pass 0"


def test_parallel_checks_of_one_genome_get_distinct_pass_numbers():
    from concurrent.futures import ThreadPoolExecutor
    gid = B.design_brief("Sourdough bakery in Leeds", "swiss", "landing", None, salt=3)["genome_id"]
    ledger, page = L.TasteLedger(), sloppy_page()
    with ThreadPoolExecutor(8) as pool:
        passes = sorted(pool.map(lambda _: D.check_genome(page, gid, ledger)["pass"], range(8)))
    assert passes == list(range(8))
    assert "pass 3 of 3" in D.check_text({**D.check_genome(page, gid, ledger), "pass": 9})  # display never exceeds the cap
