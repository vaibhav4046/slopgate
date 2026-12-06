"""Design engine: palettes, no-invented-copy, lint, bandit, escaping, brands, diagrams, art, style params, motion."""
from __future__ import annotations

import html as htmlmod
import re
from html.parser import HTMLParser

import pytest

from slopgate.design import DIRECTIONS, KEYS, build_palette, contrast_pairs, pick_direction
from slopgate.design import art, brands
from slopgate.design.lint import RULES, _blocks, _walk_blocks, lint, lint_html
from slopgate.design.content import NEEDS_HEADING, NEEDS_TEXT
from slopgate.design.render import ARIA_LABELS, CHROME_TEXT, FACT_LABELS, PLACEHOLDER_NAME
from slopgate.rebuild import extract, rebuild_html
from slopgate.slop import diagnose_html

from test_design_fixtures import FIXTURES, SLOPPY

NAMES = sorted(FIXTURES)
PAIRS = [(n, k) for n in NAMES for k in KEYS]


class _Visible(HTMLParser):
    """Visible text of a rebuilt page (skips <style>, <script>, <title>, <svg>)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.labels, self._skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "title", "svg", "head"):
            self._skip += 1
        self.labels += [v for k, v in attrs if k in ("aria-label", "alt") and v]

    def handle_endtag(self, tag):
        if tag in ("style", "script", "title", "svg", "head"):
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def _words(s: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]+", s.lower()))


def _visible(html: str) -> _Visible:
    v = _Visible()
    v.feed(html)
    return v


# ---------------------------------------------------------------- palettes

@pytest.mark.parametrize("key", KEYS)
@pytest.mark.parametrize("hue", [None, 20, 90, 160, 230, 320])
def test_every_palette_pair_is_wcag_aa(key, hue):
    for label, fg, bg, minimum in contrast_pairs(key, hue):
        from slopgate.design.color import contrast
        assert contrast(fg, bg) >= minimum, f"{key} hue={hue}: {label} {fg} on {bg} = {contrast(fg, bg):.2f}"


def test_at_least_six_clearly_different_directions():
    assert len(KEYS) >= 6
    assert len({DIRECTIONS[k]["fonts"]["display"][0] for k in KEYS}) >= 6
    assert len({build_palette(k)["accent"] for k in KEYS}) == len(KEYS)


# ---------------------------------------------------------------- no invented copy

@pytest.mark.parametrize("name,key", PAIRS)
def test_no_invented_words(name, key):
    html, url = FIXTURES[name]
    out = rebuild_html(html, url, direction_key=key)["html"]
    source = _words(html) | _words(url or "") | _words(PLACEHOLDER_NAME) | _words(" ".join(CHROME_TEXT))
    vis = _visible(out)
    text = " ".join(vis.text)
    if NEEDS_HEADING in text:  # a thin source gets the honest "what we still need" block: fixed, listed sentences only
        source |= _words(NEEDS_HEADING) | _words(" ".join(NEEDS_TEXT))
    if FACT_LABELS[0] in text:
        source |= _words(FACT_LABELS[0])
    invented = _words(text) - source
    assert not invented, f"{name}/{key}: words not in the source page: {sorted(invented)}"
    allowed_labels = {s.lower() for s in ARIA_LABELS}
    for label in vis.labels:
        assert _words(label) <= source or label.lower() in allowed_labels, f"{name}/{key}: aria-label/alt {label!r}"


@pytest.mark.parametrize("name", NAMES)
def test_every_brand_mark_is_named_by_the_page(name):
    html, url = FIXTURES[name]
    out = rebuild_html(html, url, direction_key="folio")["html"]
    source = " ".join(extract(html, url)["headline"] or "") + " " + html
    for title in re.findall(r'<svg class="bm__i"[^>]*aria-label="([^"]+)"', out):
        assert htmlmod.unescape(title) in html, f"{name}: logo {title!r} is not named in the source"


def test_only_chrome_strings_are_fixed():
    html, url = FIXTURES["ledgerly"]
    out = rebuild_html(html, url, direction_key="grid")["html"]
    assert CHROME_TEXT == ("Skip to content",) and set(ARIA_LABELS) == {"Primary", "Footer"}
    assert "Skip to content" in out


# ---------------------------------------------------------------- lint

def test_rule_catalogue_is_big_and_every_rule_has_a_concrete_fix():
    ids = [r["id"] for r in RULES]
    assert len(ids) == len(set(ids)) >= 60
    for r in RULES:
        assert r["message"] and r["source"] and re.search(r"[<{`:]", r["fix"]), r["id"]


def test_lint_is_deterministic_and_total():
    html, url = FIXTURES["zenflow"]
    assert lint(html) == lint(html)
    out = rebuild_html(html, url, direction_key="bento")["html"]
    assert lint(out) == lint(out)
    for junk in ("", "<", "<<<>>>", "<style>{{{{</style>", "<html><body>" + "<div>" * 500):
        assert 0 <= lint(junk)["score"] <= 100


@pytest.mark.parametrize("name,key", PAIRS)
def test_rebuilt_page_scores_at_least_90(name, key):
    html, url = FIXTURES[name]
    after = rebuild_html(html, url, direction_key=key)["design"]["after"]
    assert after["score"] >= 90, (name, key, after["score"], [f["id"] for f in after["failed"]])


@pytest.mark.parametrize("name", SLOPPY)
def test_sloppy_input_scores_far_below_its_rebuild(name):
    html, url = FIXTURES[name]
    r = rebuild_html(html, url)
    assert r["design"]["before"]["score"] <= r["design"]["after"]["score"] - 25
    assert r["design"]["before"]["failed"] and all(f["fix"] for f in r["design"]["before"]["failed"])
    assert r["design"]["rules_total"] == len(RULES)


def test_lint_html_entry_point():
    r = lint_html(FIXTURES["zenflow"][0])
    assert set(r) == {"score", "failed", "rules_total"} and r["rules_total"] == len(RULES)
    assert all(set(f) == {"id", "message", "fix"} for f in r["failed"])


def _fails(rule_id: str, html: str) -> bool:
    return any(f["id"] == rule_id for f in lint(html)["failed"])


def _passes(rule_id: str, html: str) -> bool:
    return rule_id in lint(html)["passed"]


PAGE = "<!doctype html><html lang=en><head><title>t</title><style>{css}</style></head><body><main><section><h1>Head</h1><p>{p}</p>{extra}</section></main></body></html>"
LONG = "word " * 40


@pytest.mark.parametrize("rule_id,css,extra", [
    ("fallback-supports", ".a{animation-timeline:view()}", ""),
    ("fallback-color", ".a{background:color-mix(in oklch,red 10%,white)}", ""),
    ("fallback-container", "@container (min-width:20rem){.x p{font-size:2rem}}", ""),
    ("logical-props", ".a{margin-left:1rem}", ""),
    ("motion-duration", ".a{transition:transform 2s ease}", ""),
    ("keyframes-compositor", "@keyframes k{from{width:0}to{width:10px}}", ""),
    ("infinite-motion", ".a{animation:p 2s infinite}.b{animation:q 2s infinite}@keyframes p{to{transform:none}}@keyframes q{to{transform:none}}", ""),
    ("text-wrap-pretty", "p{margin:0}", ""),
    ("measure-range", "p{max-width:30ch;font-size:1rem}", ""),
    ("fluency-leading", "body{line-height:1.2}h1{font-size:3rem;line-height:1.8}", ""),
    ("von-restorff", ".b{background:#c00}.c{background:#06c}", '<a class="btn b" href="/a">One</a><a class="btn c" href="/b">Two</a>'),
    ("hicks-law", "p{margin:0}", '<a href="/1">A</a><a href="/2">B</a><a href="/3">C</a>'),
    ("contrast-forced-colors", "p{margin:0}", ""),
    ("interaction-states", ".btn{padding:1rem}", '<a class="btn" href="/go">Go</a>'),
    ("hero-stagger", "p{margin:0}", ""),
])
def test_new_rules_fire_on_a_bad_page_with_a_pasteable_fix(rule_id, css, extra):
    assert _fails(rule_id, PAGE.format(css=css, p=LONG, extra=extra))
    fix = next(r["fix"] for r in RULES if r["id"] == rule_id)
    assert re.search(r"[{:;`]", fix), f"{rule_id}: the fix must carry a property, value or snippet"


def test_fallback_rules_pass_when_the_fallback_exists():
    ok = PAGE.format(css="@supports (animation-timeline: view()){.a{animation-timeline:view()}}"
                         ".b{background:#eee;background:color-mix(in oklch,red 10%,white)}"
                         ".x p{font-size:1rem}@container (min-width:20rem){.x p{font-size:2rem}}", p=LONG, extra="")
    assert _passes("fallback-supports", ok) and _passes("fallback-color", ok) and _passes("fallback-container", ok)


# ---------------------------------------------------------------- bandit

def test_bandit_is_deterministic_and_total():
    w = {"folio": {"n": 4, "sum": 18}, "grid": {"n": 3, "sum": 6}}
    for v in range(8):
        assert pick_direction("acme", w, v, 7) == pick_direction("acme", w, v, 7) in KEYS
    assert pick_direction("acme", None, 0, 1) in KEYS


def test_bandit_exploits_a_clearly_better_direction_but_still_explores():
    w = {"folio": {"n": 40, "sum": 190}, **{k: {"n": 40, "sum": 60} for k in KEYS if k != "folio"}}
    picks = [pick_direction("acme", w, 0, seed) for seed in range(600)]
    share = picks.count("folio") / len(picks)
    assert share > 0.75, share  # exploits
    assert len(set(picks)) > 1, "never explores"  # epsilon keeps the others alive


def test_bandit_spreads_evenly_when_there_is_no_feedback():
    picks = [pick_direction("acme", {}, 0, seed) for seed in range(700)]
    assert set(picks) == set(KEYS)
    assert max(picks.count(k) for k in KEYS) < 0.3 * len(picks)


def test_variation_always_changes_the_direction():
    w = {"folio": {"n": 40, "sum": 190}}
    for seed in range(40):
        path = [pick_direction("acme", w, v, seed) for v in range(10)]
        assert all(a != b for a, b in zip(path, path[1:])), path


# ---------------------------------------------------------------- hostile input

HOSTILE = """<!doctype html><html lang="en"><head><title>Acme &lt;script&gt;alert(1)&lt;/script&gt; Cloud</title>
<meta name="description" content='"><img src=x onerror=alert(1)> Acme keeps your files in sync across laptops.'></head><body>
<h1>Acme syncs files <img src=x onerror="alert(2)"> across laptops</h1>
<p>Acme keeps a copy of every file on each of your machines so you never carry a drive.</p>
<a href="javascript:alert(3)">Sneaky</a><a href="https://acme.example/start?a=1&b=2&quot; onmouseover=&quot;alert(4)">Start syncing</a>
<a href="data:text/html,<script>alert(5)</script>">Data link</a>
<img src="https://acme.example/shot.png" alt='x" onerror="alert(6)' width="1200" height="800">
</body></html>"""


def _handlers(html: str) -> list[str]:
    found = []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            found.extend(f"{tag}[{k}]" for k, _ in attrs if k.lower().startswith("on"))

    P().feed(html)
    return found


@pytest.mark.parametrize("key", KEYS)
def test_hostile_input_is_escaped_and_inert(key):
    out = rebuild_html(HOSTILE, "https://acme.example/", direction_key=key)["html"]
    assert "<script" not in out.lower() and "javascript:" not in out.lower() and "data:text/html" not in out.lower()
    assert not _handlers(out), "inline event handler"
    assert "&lt;script&gt;" not in out or "<script" not in out
    assert 'onmouseover="alert' not in out


# ---------------------------------------------------------------- gate cleanliness

@pytest.mark.parametrize("key", KEYS)
def test_output_passes_slopgates_own_gate_markers(key):
    out = rebuild_html(FIXTURES["zenflow"][0], FIXTURES["zenflow"][1], direction_key=key)["html"]
    markers = {f["marker_id"] for f in diagnose_html(out).get("findings", [])}
    assert not markers & {"overused-fonts", "purple-gradient", "gradient-text", "glow-shadow"}, markers


# ---------------------------------------------------------------- brands

def test_a_named_brand_gets_its_real_mark_and_an_unnamed_one_never_does():
    got = [b["title"] for b in brands.find(["We deploy on Vercel and keep the code on GitHub."])]
    assert got == ["Vercel", "GitHub"]
    assert brands.find(["We keep every file safe."]) == []
    assert brands.find(["we use github and vercel"]) == []  # exact, case-sensitive title


def test_negated_and_embedded_mentions_are_skipped():
    assert brands.find(["Unlike Notion, it works offline.", "A rival alternative to Notion", "vs Stripe", "instead of Figma"]) == []
    assert [b["title"] for b in brands.find(["Open it in Google Chrome."])] == ["Google Chrome"]  # not also "Google"
    assert brands.find(["Reactive and rusty."]) == []  # word boundary
    assert brands.find(["React is lovely."]) == []  # sentence-initial ordinary word
    assert [b["title"] for b in brands.find(["Built with React and Rust."])] == ["React", "Rust"]


def test_brand_row_in_the_rebuilt_page_is_monochrome_and_accessible():
    html = ("<html lang=en><head><title>Dockside</title></head><body><h1>Dockside ships builds to Vercel</h1>"
            "<p>Every merge on GitHub starts a build, and the result is live on Netlify in a minute.</p>"
            "<h2>Why teams stay</h2><p>It never touches your Notion pages or your Slack threads.</p>"
            "<p>The logs stay in your own bucket for a year.</p></body></html>")
    out = rebuild_html(html, None, direction_key="folio")["html"]
    marks = re.findall(r'<svg class="bm__i"[^>]*aria-label="([^"]+)"[^>]*><title>([^<]+)</title><path fill="currentColor"', out)
    names = [m[0] for m in marks]
    assert "Vercel" in names and "GitHub" in names and "Netlify" in names and "Notion" in names
    assert all(a == b for a, b in marks) and len(names) == len(set(names))
    assert "Slack" not in out.replace("Slack threads", "")  # no logo for a brand missing from the data set
    assert "stroke=" not in "".join(re.findall(r'<svg class="bm__i".*?</svg>', out))


# ---------------------------------------------------------------- flow diagram

STEPS = """<html lang=en><head><title>Pipekit</title></head><body><h1>Pipekit moves invoices from inbox to ledger</h1>
<h2>How it works</h2><ol><li>Forward the invoice to your Pipekit address.</li><li>Pipekit reads the lines and totals.</li>
<li>You approve the match with one key.</li></ol>
<h2>Details</h2><ul><li>Reads PDF and photo invoices from any sender.</li><li>Keeps the original next to every ledger line.</li></ul></body></html>"""


@pytest.mark.parametrize("key", KEYS)
def test_ordered_steps_become_a_flow_diagram_with_only_real_text(key):
    c = extract(STEPS, None)
    assert c["sections"][0].get("ordered") is True and "ordered" not in c["sections"][1]
    r = rebuild_html(STEPS, None, direction_key=key)
    assert "flow" in r["sections"]
    out = r["html"]
    block = re.search(r'<ol class="flow[^"]*"[^>]*>(.*?)</ol>', out, re.S).group(1)
    items = re.findall(r"<li><p>(.*?)</p></li>", block)
    assert items == ["Forward the invoice to your Pipekit address.", "Pipekit reads the lines and totals.",
                     "You approve the match with one key."]
    assert re.search(r"counter\(step\)", out) and not re.search(r">\s*[123]\s*<", block)  # numbers come from CSS counters
    assert ".flow>li:not(:last-child)::after" in out


def test_extract_sections_keep_the_plain_shape_without_lists():
    c = extract("<html><head><title>Pipekit</title></head><body><h1>Pipekit moves invoices into the ledger</h1><h2>Features</h2>"
                "<p>It reads invoices and matches them to the ledger.</p></body></html>")
    assert c["sections"] == [{"title": "Features", "items": ["It reads invoices and matches them to the ledger."]}]


# ---------------------------------------------------------------- generative art

def test_art_is_seeded_and_different_per_seed_and_variation():
    pal = build_palette("folio")
    a1, a2 = art.art_svg("arcs", 5, pal), art.art_svg("arcs", 6, pal)
    assert art.art_svg("arcs", 5, pal) == a1 != a2
    html, url = FIXTURES["marlow"]
    h0 = rebuild_html(html, url, direction_key="folio")["html"]
    h1 = rebuild_html(html, url, direction_key="folio", variation=1)["html"]
    assert h0 != h1 and re.findall(r"<svg class=\"art\".*?</svg>", h0, re.S) != re.findall(r"<svg class=\"art\".*?</svg>", h1, re.S)


@pytest.mark.parametrize("kind", ["arcs", "tiles", "contours", "dots", "blocks", "plates", "topo"])
def test_art_has_no_text_and_hides_itself_from_assistive_tech(kind):
    svg = art.art_svg(kind, 3, build_palette("grid"), wide=True, live=True)
    assert "<text" not in svg and "<title" not in svg and 'aria-hidden="true"' in svg


def test_two_different_sites_do_not_look_alike():
    outs = {n: rebuild_html(*FIXTURES[n], direction_key="folio")["html"] for n in ("marlow", "ovenco", "handbook")}
    heroes = {n: re.search(r'<svg class="art".*?</svg>', h, re.S) for n, h in outs.items()}
    arts = {m.group(0) for m in heroes.values() if m}
    hues = {re.search(r"--accent:(#\w+)", h).group(1) for h in outs.values()}
    assert len(arts) + len(hues) >= 4


# ---------------------------------------------------------------- style params

def test_style_params_round_trip_keeps_the_look_on_another_site():
    a = rebuild_html(*FIXTURES["ledgerly"], direction_key="atlas", variation=2)
    sp = a["style_params"]
    assert set(sp) == {"direction_key", "variation", "art_seed", "hue", "type_pair"} and sp["direction_key"] == "atlas"
    b = rebuild_html(*FIXTURES["marlow"], style_params=sp)
    assert b["style_params"] == sp
    assert b["direction"]["key"] == "atlas" and b["direction"]["palette"]["accent"] == a["direction"]["palette"]["accent"]
    assert re.search(r"--accent:(#\w+)", a["html"]).group(1) == re.search(r"--accent:(#\w+)", b["html"]).group(1)
    assert b["direction"]["fonts"] == a["direction"]["fonts"]
    assert rebuild_html(*FIXTURES["marlow"], style_params=sp)["html"] == b["html"]  # deterministic


def test_explicit_arguments_beat_style_params_and_bad_params_are_ignored():
    sp = rebuild_html(*FIXTURES["ledgerly"], direction_key="atlas")["style_params"]
    assert rebuild_html(*FIXTURES["marlow"], direction_key="grid", style_params=sp)["direction"]["key"] == "grid"
    for bad in ({"direction_key": "nope", "hue": "x", "art_seed": -5, "variation": "a", "type_pair": 3},
                {"hue": 9999, "art_seed": 10**9, "type_pair": {"display": "Comic Sans"}}, "junk", []):
        r = rebuild_html(*FIXTURES["marlow"], style_params=bad)
        assert r["direction"]["key"] in KEYS and r["design"]["after"]["score"] >= 90


def test_a_pinned_hue_still_meets_contrast_and_the_lint_floor():
    r = rebuild_html(*FIXTURES["ledgerly"], direction_key="folio", style_params={"hue": 140})
    assert r["style_params"]["hue"] == 140 and r["design"]["after"]["score"] >= 90


# ---------------------------------------------------------------- modern platform + motion contract

def _decl_chains(css: str, prop: str):
    for chain, sel, body in _walk_blocks(css):
        if sel and not sel.startswith("@") and re.search(rf"(?:^|[;{{\s]){prop}\s*:", body):
            yield chain, sel


@pytest.mark.parametrize("key", KEYS)
def test_all_motion_is_declared_inside_no_preference_and_modern_features_have_fallbacks(key):
    out = rebuild_html(*FIXTURES["ledgerly"], direction_key=key)["html"]
    css = re.search(r"<style>(.*?)</style>", out, re.S).group(1)
    assert "@media (prefers-reduced-motion:reduce)" in css
    for prop in ("animation", "animation-timeline"):
        for chain, sel in _decl_chains(css, prop):
            if "reduce" in " ".join(chain) and "no-preference" not in " ".join(chain):
                continue  # the reduce override that switches animation off
            assert any("no-preference" in c for c in chain), f"{sel}: {prop} outside prefers-reduced-motion: no-preference"
    for chain, sel in _decl_chains(css, "animation-timeline"):
        assert any(c.startswith("@supports") for c in chain), sel
    assert "color-mix(" in css and "@supports (color:color-mix" in css  # tokens fall back to plain hex
    assert "@container tile" in css and "@supports selector(:has(a))" in css and "@supports (grid-template-rows:subgrid)" in css
    assert "text-wrap:pretty" in css and "inset-inline-start" in css
    assert "content-visibility" not in css  # skipped sections render blank in full-page screenshots


@pytest.mark.parametrize("key", KEYS)
def test_motion_durations_are_in_range_and_only_one_ambient_loop(key):
    out = rebuild_html(*FIXTURES["ledgerly"], direction_key=key)["html"]
    css = re.search(r"<style>(.*?)</style>", out, re.S).group(1)
    assert css.count("infinite") == 1
    assert 150 <= float(DIRECTIONS[key]["motion"]["dur"].rstrip("s")) * 1000 <= 700
    kinds = {DIRECTIONS[k]["motion"]["kind"] for k in KEYS}
    assert len(kinds) == len(KEYS), "each direction has its own motion personality"


def _chromium():
    pw = pytest.importorskip("playwright.sync_api")
    ctx = pw.sync_playwright().start()
    try:
        return ctx, ctx.chromium.launch()
    except Exception as e:  # browsers not installed in this environment
        ctx.stop()
        pytest.skip(f"chromium unavailable: {e}")


def test_in_a_real_browser_motion_is_off_under_reduce_and_nothing_overflows(tmp_path):
    ctx, browser = _chromium()
    try:
        for name, key in (("ledgerly", "folio"), ("marlow", "grid"), ("quillcli", "bento")):
            f = tmp_path / f"{name}.html"
            f.write_text(rebuild_html(*FIXTURES[name], direction_key=key)["html"], encoding="utf8")
            for scheme, expect_anim in (("reduce", False), ("no-preference", True)):
                page = browser.new_context(reduced_motion=scheme, viewport={"width": 390, "height": 800}).new_page()
                page.route("**/*", lambda r: r.abort() if r.request.url.startswith("http") else r.continue_())
                page.goto(f.as_uri())
                anim = page.evaluate("getComputedStyle(document.querySelector('h1')).animationName")
                assert (anim == "m-in") == expect_anim, (name, scheme, anim)
                assert page.evaluate("document.documentElement.scrollWidth - innerWidth") <= 0, (name, key, scheme)
                page.close()
    finally:
        browser.close()
        ctx.stop()
