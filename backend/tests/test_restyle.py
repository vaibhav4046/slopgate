"""Restyle in place: keep the page and its words, drop unsourced claims, re-theme, fix what lint flags."""
import functools
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from slopgate.design.lint import Doc, _opacity, lint
from slopgate.design.restyle import CHROME_TEXT, restyle_html
from slopgate.rebuild import rebuild_html

BEFORE = sorted((Path(__file__).resolve().parents[2] / "examples/slop-to-premium/before").glob("*.html"))

BAKERY = """<!doctype html><html><head><title>Northside Bakery</title>
<style>body{font-family:Inter,sans-serif;color:#333;background:#fff;font-size:14px}
.reveal{opacity:0;transform:translateY(24px);transition:opacity .6s,transform .6s}.reveal.is-visible{opacity:1;transform:none}
.card{padding:20px;border-radius:16px;box-shadow:0 0 30px #7c3aed55}
@keyframes fade{from{opacity:0}to{opacity:1}}.hero h1{animation:fade 1s both}
.btn{background:#7c3aed;color:#fff;padding:6px 10px;border-radius:999px}
</style></head><body>
<nav><a href="/menu">Menu</a><a href="/visit">Visit</a></nav>
<section class="hero"><h1>Northside Bakery bakes sourdough every morning in Leeds</h1>
<p>Trusted by 10,000+ happy customers.</p>
<p>The best bakery in the world.</p>
<a class="btn" href="/order">Order a loaf</a></section>
<section class="reveal"><h2>Prices</h2><ul><li>🍞 Sourdough loaf £4.50</li><li>🥐 Croissant £2.20</li></ul>
<p>Open Tuesday to Sunday, 7am to 3pm, at 12 Market Street, Leeds.</p></section>
<section><h2>How ordering works</h2><ol><li>Pick your bread by 8pm.</li><li>Collect it the next morning.</li></ol>
<p>Pre-orders are limited to 10 loaves per person.</p></section>
<blockquote>"Best bread I have ever had!" — Sam K.</blockquote>
<form action="/subscribe"><label for="email">Email address</label><input id="email" type="email" name="email">
<button type="submit">Join the list</button></form>
<footer><p>Northside Bakery</p></footer>
<script>document.querySelectorAll('.reveal').forEach(e=>new IntersectionObserver(([x])=>x.isIntersecting&&e.classList.add('is-visible')).observe(e))</script>
</body></html>"""

PAGES = [pytest.param(p.read_text(encoding="utf8"), id=p.stem) for p in BEFORE] + [pytest.param(BAKERY, id="bakery")]
VARIATIONS = [pytest.param(0, id="own"), pytest.param(1, id="v1")]

# a warm, light, serif bakery page like the Haiku "crumbly" sample: cream ground, terracotta accent, Fraunces + DM Sans
WARM = """<!doctype html><html lang="en"><head><title>Crumbly</title><style>
:root{--crust:#8a4f24;--ember:#c24e26;--cream:#f6efe4}
body{margin:0;background:var(--cream);color:#2b1d12;font-family:"DM Sans",system-ui,sans-serif;font-size:17px;line-height:1.6}
h1,h2{font-family:"Fraunces",Georgia,serif;font-weight:700;color:var(--crust)}
h1{font-size:clamp(2.7rem,7vw,5.4rem);line-height:.96}
.wrap{width:min(1120px,100% - 32px);margin:0 auto}
.hero{display:grid;grid-template-columns:1.15fr .85fr;gap:48px;padding:64px 0}
.btn{display:inline-block;background:var(--ember);color:#fff;padding:14px 22px;border-radius:999px}
</style></head><body><header><nav><a href="/menu">Menu</a></nav></header>
<main><div class="wrap hero"><div><h1>Slow sourdough, baked for one morning a week, in the oldest oven on our street</h1>
<p>We bake on Saturdays only. Pre-order by Thursday and collect from the shop.</p>
<a class="btn" href="/order">Pre-order a loaf</a> <a href="/menu">See the menu</a></div><figure><p>Oven photo</p></figure></div>
<section><h2>What we bake</h2><p>Country loaf, rye, and a seeded sourdough.</p></section></main></body></html>"""


class _Words(HTMLParser):
    """Words a reader or a screen reader meets: text outside script/style, plus alt, aria-label, title, placeholder
    and the meta description."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "meta" and (a.get("name") or "").lower() == "description":
            self.out.append(a.get("content") or "")
        self.out += [a[k] or "" for k in ("alt", "aria-label", "title", "placeholder") if k in a]

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def words(html: str) -> set[str]:
    return set(re.findall(r"[a-z]+", " ".join(_Words(html).out).lower()))


def visible_text(html: str) -> str:
    return re.sub(r"\s+", " ", " ".join(_Words(html).out))


def controls(html: str) -> dict:
    return {t: len(re.findall(rf"<{t}\b", html, re.I)) for t in ("a", "button", "form", "input", "select", "textarea", "label")}


@pytest.fixture(scope="module")
def bakery():
    return restyle_html(BAKERY)


def test_returns_the_rebuild_keys_plus_mode(bakery):
    assert set(bakery) == set(rebuild_html(BAKERY)) | {"mode"}
    assert bakery["mode"] == "restyle" and bakery["layout"] == "original"
    assert set(bakery["style_params"]) == {"direction_key", "variation", "art_seed", "hue", "type_pair"}
    assert set(bakery["assets"]) == {"logo.svg", "mark.svg", "og.svg"}


@functools.lru_cache(maxsize=64)
def _run(html: str, variation: int) -> dict:
    return restyle_html(html, variation=variation)


@pytest.mark.parametrize("variation", VARIATIONS)
@pytest.mark.parametrize("html", PAGES)
def test_every_word_comes_from_the_source(html, variation):
    out = _run(html, variation)["html"]
    extra = words(out) - words(html) - words(" ".join(CHROME_TEXT))
    assert not extra, extra


@pytest.mark.parametrize("variation", VARIATIONS)
@pytest.mark.parametrize("html", PAGES)
def test_no_button_link_form_or_field_is_lost(html, variation):
    before, after = controls(html), controls(_run(html, variation)["html"])
    assert all(after[k] >= before[k] for k in before), (before, after)


def test_claims_go_and_facts_stay(bakery):
    text = visible_text(bakery["html"])
    for gone in ("10,000+", "Trusted by", "The best bakery in the world", "Best bread I have ever had", "Sam K."):
        assert gone not in text, gone
    for kept in ("Northside Bakery", "£4.50", "£2.20", "Tuesday to Sunday, 7am to 3pm", "12 Market Street, Leeds",
                 "10 loaves per person", "Pick your bread by 8pm.", "Collect it the next morning.", "Email address",
                 "Join the list", "Order a loaf"):
        assert kept in text, kept
    reasons = {r["reason"] for r in bakery["removed"]}
    assert {"unsourced stat or social proof", "unproven superlative", "unattributed testimonial"} <= reasons
    assert any("claims with no source" in q for q in bakery["needs_human"])


def test_nothing_starts_hidden_and_scripts_stay(bakery):
    out = bakery["html"]
    d = Doc(out)
    faded = [n.full_text()[:40] for n in d.text_nodes() if not d.hidden(n) and _opacity(d, n) < 0.5]
    assert not faded, faded
    for frames in re.findall(r"@keyframes[^{]+\{((?:[^{}]|\{[^{}]*\})*)\}", out):
        for start in re.findall(r"(?:from|(?<![\d.])0%)[^{]*\{([^}]*)\}", frames):
            for op in re.findall(r"opacity\s*:\s*([\d.]+)", start):
                assert float(op) >= 0.5, frames
    assert out.count("<script") == BAKERY.count("<script") and "IntersectionObserver" in out


def test_emoji_icons_become_drawn_icons(bakery):
    out = bakery["html"]
    assert "🍞" not in out and "🥐" not in out
    assert out.count('class="sg-ico"') == 2


def test_theme_and_accessibility_basics(bakery):
    out = bakery["html"]
    assert re.search(r"<html[^>]*\slang=\"en\"", out)
    assert 'name="viewport"' in out and ":focus-visible" in out and "prefers-reduced-motion:reduce" in out
    assert "Inter" not in re.sub(r"<script.*?</script>", "", out, flags=re.S)
    assert bakery["direction"]["fonts"]["display"] in out and "fonts.googleapis.com" in out
    assert 'id="main"' in out and "Skip to content" in out


@pytest.mark.parametrize("variation", VARIATIONS)
@pytest.mark.parametrize("html", PAGES)
def test_design_score_goes_up_and_contrast_passes(html, variation):
    r = _run(html, variation)
    assert r["design"]["after"]["score"] > r["design"]["before"]["score"]
    failed = {f["id"] for f in r["design"]["after"]["failed"]}
    assert not failed & {"contrast-aa", "focus-visible", "reduced-motion", "body-size", "tap-targets", "lang"}, failed
    assert lint(r["html"])["score"] == r["design"]["after"]["score"]


def test_same_input_same_output():
    assert restyle_html(BAKERY)["html"] == restyle_html(BAKERY)["html"]


def test_direction_can_be_pinned():
    assert restyle_html(BAKERY, direction_key="folio")["direction"]["key"] == "folio"
    r = restyle_html(BAKERY, style_params={"direction_key": "grid", "variation": 2})
    assert r["direction"]["key"] == "grid" and r["variation"] == 2 and r["style_params"]["direction_key"] == "grid"
    assert restyle_html(BAKERY, variation=3, direction_key="own")["direction"]["key"] == "own"
    assert restyle_html(BAKERY, direction_key="no-such-direction")["direction"]["key"] == "own"  # variation 0


def test_variation_zero_keeps_the_page_colours_and_ground():
    r = restyle_html(WARM)
    out, css = r["html"], r["html"].split('<style id="slopgate-restyle">')[0]
    assert r["direction"]["key"] == "own" and r["direction"]["label"] == "Your colours" and r["direction"]["mood"]
    assert r["direction"]["palette"]["bg"] == "#f6efe4"
    for colour in ("#8a4f24", "#c24e26", "#f6efe4", "#2b1d12"):
        assert colour in css, colour  # the page's own colour declarations are untouched
    assert "color-scheme:light" in out
    assert not {f["id"] for f in r["design"]["after"]["failed"]} & {"contrast-aa", "overused-font"}


def test_variation_zero_swaps_overused_fonts_for_the_same_kind():
    from slopgate.design.restyle_own import FACES
    r = restyle_html(WARM)
    out = re.sub(r"<script.*?</script>", "", r["html"], flags=re.S)
    assert "Fraunces" not in out and "DM Sans" not in out
    display, body = r["direction"]["fonts"]["display"], r["direction"]["fonts"]["body"]
    assert FACES[display][0] == "serif" and FACES[body][0] == "sans"
    assert f'"{display}",Georgia,serif' in out  # the page's own fallbacks stay behind the new face
    assert "family=" + display.replace(" ", "+") in out and "display=swap" in out
    kept = WARM.replace('"Fraunces"', '"Newsreader"').replace('"DM Sans"', '"Public Sans"')
    k = restyle_html(kept)
    assert k["direction"]["fonts"] == {"display": "Newsreader", "body": "Public Sans"}
    assert any(x.startswith("Kept your fonts") for x in k["fixed"])


def test_variations_follow_closeness_then_the_bandit():
    from slopgate.design.directions import DIRECTIONS
    from slopgate.design.restyle_own import pick_key, rank, source_look
    look = source_look(Doc(WARM))
    assert (look["dark"], look["kind"]) == (False, "serif") and 20 <= look["hue"] <= 70
    order = rank(look, None)
    assert order[0] == "folio"  # light, warm accent, serif display: the closest match
    assert all(not DIRECTIONS[k]["dark"] for k in order[:5]) and all(DIRECTIONS[k]["dark"] for k in order[5:])
    cycle = [pick_key(look, None, v) for v in range(9)]
    assert cycle[0] == "own" and cycle[1:8] == order and cycle[8] == "own"
    rated = rank(look, {"folio": {"n": 20, "sum": 20}, "bento": {"n": 20, "sum": 100}})
    assert rated[0] == "bento" and rated.index("folio") > 0
    assert restyle_html(WARM, variation=1)["direction"]["key"] == "folio"
    dark = source_look(Doc(WARM.replace("background:var(--cream);color:#2b1d12", "background:#101418;color:#e8e4dc")))
    assert DIRECTIONS[rank(dark, None)[0]]["dark"]


@pytest.mark.parametrize("variation", [0, 1, 2])
def test_hero_headline_fits_four_lines(variation):
    from slopgate.design.restyle_fit import box_px, glyph_em, lines
    r = restyle_html(WARM, variation=variation)
    d = Doc(r["html"])
    h1 = d.find("h1")[0]
    assert "sg-h1f" in h1.classes and any("headline" in x and "four lines" in x for x in r["fixed"])
    w390, w1440 = box_px(d, h1)
    assert 300 < w390 < 390 and 500 < w1440 < 700  # one grid column of a 1120px wrap
    lo, hi = d.font_px(h1)
    assert lines(h1.full_text(), hi, w1440, glyph_em(d, h1)) <= 4
    assert lines(h1.full_text(), lo + (hi - lo) * 70 / 1120, w390, glyph_em(d, h1)) <= 4


def test_report_is_plain_lines(bakery):
    assert bakery["fixed"] and all(isinstance(x, str) and x[0].isupper() for x in bakery["fixed"])
    assert any(x.startswith("Replaced 2 emoji icons") for x in bakery["fixed"])
    assert any("opacity 0" in x for x in bakery["fixed"])
    assert all(isinstance(x, str) and x.strip() for x in bakery["needs_human"])


def test_empty_and_broken_input_does_not_crash():
    for html in ("", "<p>just a line", "<html><body><h1>Only a heading</h1></body></html>"):
        r = restyle_html(html)
        assert r["mode"] == "restyle" and isinstance(r["html"], str)
