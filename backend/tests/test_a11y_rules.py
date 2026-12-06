"""label-in-name, scrollable-focusable, aria-naming-prohibited and contrast-aa against small pages, including trimmed
copies of round-5 benchmark pages that axe-core 4.14.1 failed."""
from slopgate.design.delta import _fix, apply_delta
from slopgate.design.lint import Doc, RULES, a11y_edits, lint

BY_ID = {r["id"]: r["fn"] for r in RULES}


def run(rule_id: str, body: str, css: str = ""):
    return BY_ID[rule_id](Doc(f"<html lang=en><head><style>{css}</style></head><body>{body}</body></html>"))


# ---- label-in-name (WCAG 2.5.3)

def test_label_in_name_flags_rewritten_brand_name():
    ev = run("label-in-name", '<a class="brand" href="#top" aria-label="Spoke and Chain home"><svg aria-hidden="true">'
                              '<circle r="1"/></svg>Spoke &amp; Chain</a>')
    assert len(ev) == 1 and 'delete aria-label="Spoke and Chain home"' in ev[0] and '<a class="brand"' in ev[0]


def test_label_in_name_counts_aria_hidden_text_like_axe():
    ev = run("label-in-name", '<a class="brand" href="#top" aria-label="Streakly home"><span aria-hidden="true">S</span>'
                              ' Streakly</a>')
    assert ev and "Streakly home" in ev[0]


def test_label_in_name_flags_abbreviated_button():
    ev = run("label-in-name", '<button id="ff" aria-label="Fast forward 10 seconds">FF &#9654;&#9654;</button>')
    assert ev and "ff" in ev[0]


def test_label_in_name_passes_when_label_contains_visible_text():
    assert run("label-in-name", '<button aria-label="Play or pause">&#9654; PLAY</button>'
                                '<a href="/p" aria-label="Pricing plans">Pricing</a>'
                                '<button aria-label="Open menu">&#9776;</button>'  # icon only: nothing to compare
                                '<button aria-label="Close">X</button>') == []


def test_label_in_name_matches_whole_words_like_axe():
    ev = run("label-in-name", '<button id="rew" aria-label="Rewind 10 seconds">&#9664;&#9664; REW</button>')
    assert ev and 'delete aria-label="Rewind 10 seconds"' in ev[0]


def test_label_in_name_ignores_non_widgets_and_unlabelled():
    assert run("label-in-name", '<nav aria-label="Primary"><a href="/a">About</a></nav>') is None
    assert run("label-in-name", '<a href="/a">About us</a>') is None


# ---- scrollable-focusable (WCAG 2.1.1)

def test_scrollable_flags_table_wrapper_from_style_block():
    ev = run("scrollable-focusable", '<div class="table-wrap"><table><tr><td>1</td></tr></table></div>',
             ".table-wrap{overflow-x:auto}")
    assert ev == ['<div class="table-wrap"> scrolls with nothing focusable: change it to <div class="table-wrap" '
                  'tabindex="0" role="region" aria-label="Scrollable table">']


def test_scrollable_flags_inline_style_and_media_query_rule():
    assert run("scrollable-focusable", '<pre id="c" style="overflow:auto">npm i x</pre>')
    assert run("scrollable-focusable", '<div class="rail"><p>a</p></div>',
               "@media (max-width:40rem){.rail{overflow-x:scroll}}")


def test_scrollable_keeps_existing_role_and_label():
    ev = run("scrollable-focusable", '<div class="r" role="group" aria-label="Picks"><p>a</p></div>', ".r{overflow:auto}")
    assert ev and 'role="group" aria-label="Picks" tabindex="0">' in ev[0] and ev[0].count("role=") == 2  # old + new tag


def test_scrollable_keeps_list_semantics():
    # round 5 sideb: role="region" on <ol> made axe fail listitem; a list only gets tabindex and a name
    ev = run("scrollable-focusable", '<ol class="q"><li>One</li></ol>', ".q{overflow-y:auto}")
    assert ev and ev[0].endswith('<ol class="q" tabindex="0" aria-label="Scrollable list">')


def test_scrollable_passes_with_focusable_content_or_tabindex():
    assert run("scrollable-focusable", '<div class="r"><a href="/x">x</a></div>', ".r{overflow-x:auto}") == []
    assert run("scrollable-focusable", '<div class="r" tabindex="0">x</div>', ".r{overflow-x:auto}") == []
    assert run("scrollable-focusable", '<div class="r">x</div>', ".r{overflow:hidden}") is None


def test_scrollable_checks_empty_box_a_script_fills():
    # round 5: shipit's code panel was empty in the source, filled with text by JS, and axe failed it
    html = ('<pre class="r" id="cfg"></pre><script>document.getElementById("cfg").textContent = x</script>')
    ev = run("scrollable-focusable", html, ".r{overflow-x:auto}")
    assert ev and 'aria-label="Code sample"' in ev[0]


# ---- aria-naming-prohibited (WCAG 4.1.2)

def test_aria_prohibited_flags_empty_div_with_label():
    ev = run("aria-naming-prohibited", '<div class="roast-dots" aria-label="Roast level: dark"><i></i><i></i></div>')
    assert ev == ['<div class="roast-dots" aria-label="Roast level: dark"> has aria-label but no role that allows a name: '
                  'change it to <div class="roast-dots" aria-label="Roast level: dark" role="img">']


def test_aria_prohibited_flags_generic_role():
    ev = run("aria-naming-prohibited", '<span class="x" role="presentation" aria-label="Rating"></span>')
    assert ev and '<span class="x" aria-label="Rating" role="img">' in ev[0]


def test_aria_prohibited_passes_allowed_roles_and_text():
    assert run("aria-naming-prohibited", '<div role="img" aria-label="Map"></div><div role="group" aria-label="Days">'
                                         '</div><section aria-label="Plans"></section>') == []
    # text inside is still read out: axe reports "needs review", not a failure
    assert run("aria-naming-prohibited", '<div class="c" aria-label="Demo">Morning walk</div>') == []


# ---- contrast-aa

def test_contrast_gives_exact_colour():
    ev = run("contrast-aa", '<p class="m">Quiet text</p>', "body{background:#ffffff}.m{color:#aaaaaa}")
    assert ev and "#aaaaaa on #ffffff" in ev[0] and "set color:#" in ev[0]


def test_contrast_judges_reveal_text_at_full_opacity():
    css = "body{background:#111}.rv{opacity:0}.rv.in{opacity:1}"
    assert run("contrast-aa", '<p class="rv">Readable once shown</p>', css + "p{color:#eeeeee}") == []
    assert run("contrast-aa", '<p class="rv">Too dim once shown</p>', css + "p{color:#333333}")


def test_contrast_reads_ground_under_pattern_gradient():
    css = ("body{background-color:#1d1500;background-image:linear-gradient(rgb(97 76 0 / .55) 1px,transparent 1px);"
           "background-size:32px 32px}p{color:#fef1cc}")
    assert run("contrast-aa", "<p>Small worlds</p>", css) == []


def test_contrast_ignores_underline_gradient_on_link():
    css = ("body{background:#ffffff}.l{color:#11161e;background:linear-gradient(#ad4b3c,#ad4b3c) 0 100%/100% 2px no-repeat}")
    assert run("contrast-aa", '<a class="l" href="/go">Get started</a>', css) == []


def test_contrast_still_fails_light_text_on_light_ground():
    assert run("contrast-aa", "<p>Hand-pixeled games</p>", "body{background:#fffbf3}p{color:#a79fc7}")


# ---- delta: the replace pairs fix the page

SAMPLE = """<!doctype html><html lang="en"><head><title>Ember and Oak</title><style>
.roast-dots{display:flex;gap:4px}.table-wrap{overflow-x:auto}</style></head><body>
<header><a class="brand" href="#top" aria-label="Ember and Oak home">
  <svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="19"/></svg>
  Ember &amp; Oak</a></header>
<main id="top"><div class="roast-dots" aria-label="Roast level: light"><span></span><span></span></div>
<div class="roast-dots" aria-label="Roast level: dark"><span></span><span></span></div>
<div class="table-wrap"><table><tr><th>Bean</th><td>Light</td></tr></table></div></main></body></html>"""
NEW = ("label-in-name", "scrollable-focusable", "aria-naming-prohibited")


def test_real_sample_fires_all_three_rules_then_clean_after_delta():
    before = {f["id"] for f in lint(SAMPLE)["failed"]}
    assert set(NEW) <= before
    delta = [{"rule": r, **_fix(r, {}, SAMPLE)} for r in NEW]
    assert all(i["replace"] for i in delta), delta
    after = apply_delta(SAMPLE, delta)
    assert not set(NEW) & {f["id"] for f in lint(after)["failed"]}
    assert 'aria-label="Ember and Oak home"' not in after and after.count('role="img"') == 2
    assert 'tabindex="0" role="region" aria-label="Scrollable table"' in after


def test_edits_skip_tags_that_cannot_be_located():
    d = Doc('<html><body><div aria-label="x"></div><div aria-label="x"></div></body></html>')
    assert a11y_edits(d, "aria-naming-prohibited") == [['<div aria-label="x">', '<div aria-label="x" role="img">']]
    assert a11y_edits(Doc('<html><body><div style="overflow:auto">x</div></body></html>'), "scrollable-focusable") == [
        ['<div style="overflow:auto">', '<div style="overflow:auto" tabindex="0" role="region" aria-label="Scrollable content">']]
    assert a11y_edits(d, "contrast-aa") == []


# ---- real-links: in-page anchors

def test_real_links_flags_anchor_with_no_target():
    ev = run("real-links", '<a href="#pricing">Pricing</a><section id="plans"></section>')
    assert ev and "#pricing" in ev[0]


def test_real_links_accepts_existing_id_name_and_top():
    body = '<a href="#plans">Plans</a><a href="#old">Old</a><a href="#top">Top</a><section id="plans"></section><a name="old"></a>'
    assert not run("real-links", body)


def test_real_links_decodes_percent_ignores_text_fragment_and_needs_a_for_name():
    ok = '<a href="#caf%C3%A9">c</a><a href="#:~:text=hello">t</a><h2 id="café">c</h2>'
    assert not run("real-links", ok)
    ev = run("real-links", '<a href="#email">e</a><input name="email">')
    assert ev and "#email" in ev[0]
