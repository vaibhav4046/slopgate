"""Slop -> product rebuild: it may only keep, never invent."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from slopgate.rebuild import clean_clauses, extract, mark_svg, rebuild_html, _banned

BEFORE = sorted((Path(__file__).resolve().parents[2] / "examples/slop-to-premium/before").glob("*.html"))

SLOP = """<!doctype html><html><head><title>Acme | Home</title></head><body>
<nav><a href="#">Features</a><button>Get started</button></nav>
<h1>Acme turns meeting notes into a shared task list</h1>
<p>Trusted by 10,000+ teams worldwide.</p>
<p>The most intuitive all-in-one platform to supercharge your workflow.</p>
<h2>How it works</h2>
<p>Paste the notes. Acme finds owners and due dates.</p>
<p>"Changed my life completely!" - Jane D.</p>
<a href="#">Learn more</a> <a href="https://acme.example/docs">Docs</a>
</body></html>"""


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z]+", s.lower()))


def test_kept_text_only_uses_words_from_the_source():
    rb = rebuild_html(SLOP, source_url="https://acme.example/")
    kept = [rb["kept"]["headline"] or ""] + [i for s in rb["kept"]["sections"] for i in s["items"] + [s["title"] or ""]]
    assert rb["kept"]["headline"] == "Acme turns meeting notes into a shared task list"
    assert _words(" ".join(kept)) <= _words(SLOP)


def test_social_proof_superlatives_and_testimonials_are_dropped():
    rb = rebuild_html(SLOP, source_url="https://acme.example/")
    body = rb["html"].lower()
    for gone in ("10,000", "trusted by", "most intuitive", "all-in-one", "changed my life", "supercharge"):
        assert gone not in body, gone
    reasons = {r["reason"] for r in rb["removed"]}
    assert "dead link (href goes nowhere)" in reasons


def test_no_numbers_appear_that_were_not_in_the_source():
    for f in BEFORE:
        html = f.read_text(encoding="utf8")
        text = " ".join(i for s in extract(html)["sections"] for i in s["items"])
        for n in re.findall(r"\d[\d,.]*", text):
            assert n in html, (f.name, n)


def test_no_stub_links_in_output():
    page = rebuild_html(SLOP, source_url="https://acme.example/")["html"]
    assert not re.search(r'href=["\'](?:#|javascript:|)["\']', page)
    assert "https://acme.example/docs" in page


def test_logo_is_valid_svg_and_deterministic():
    a, b = mark_svg("Acme", "#0a7", "#111"), mark_svg("Acme", "#0a7", "#111")
    assert a == b
    assert ET.fromstring(a).tag.endswith("svg")
    for name, svg in rebuild_html(SLOP)["assets"].items():
        assert ET.fromstring(svg).tag.endswith("svg"), name


def test_clean_clauses_drops_generic_cta():
    kept, dropped = clean_clauses("Get started. Acme exports to CSV.", _banned())
    assert kept == ["Acme exports to CSV."] or kept == ["Acme exports to CSV"]
    assert dropped


@pytest.mark.parametrize("f", BEFORE, ids=lambda p: p.stem)
def test_rebuild_lowers_slop_score(f):
    rb = rebuild_html(f.read_text(encoding="utf8"))
    assert rb["after"]["slop_score"] < rb["before"]["slop_score"]
    assert '<html lang="en"' in rb["html"] and 'name="viewport"' in rb["html"]


def test_short_headings_survive_but_short_body_text_does_not():
    s = extract("<h1>Ledgerly matches bank lines to invoices</h1><h2>Exports</h2><p>Exports a CSV that Xero imports.</p><p>Fast!</p>")["sections"]
    assert s == [{"title": "Exports", "items": ["Exports a CSV that Xero imports."]}]


@pytest.mark.parametrize("junk", [
    "[#IABV2_BODY_LEGITIMATE_INTEREST_INTRO#]",
    "ph_phc_KQDh5IkRcTsPOoUtwmVxoATdOqNYCo0vTdwE77aNOQv_posthog__flags",
    "mailerlite_forms_shown_110541771342088029",
    "Send to bc1qjmqw034jag4ren9f3eyvz4y2nm5fv8eaem6f7j today",
    '<svg width="1000" height="240" viewBox="0 0 1000 240">',
])
def test_machine_text_is_not_kept_as_copy(junk):
    kept, dropped = clean_clauses(junk, _banned())
    assert kept == [] and dropped[0]["reason"].startswith("machine text")


def test_real_sentences_survive_machine_filter():
    ok = "Connect a bank feed and approve each suggested match in the review queue"
    assert clean_clauses(ok, _banned())[0] == [ok]


def test_quote_heavy_input_stays_fast():
    import time
    t = time.time()
    extract("<p>" + '" ' * 20000 + "</p>")
    assert time.time() - t < 2


def test_labelled_clause_keeps_its_subject():
    # a plan limit is a fact the source states, so both plans survive, each with its own label
    kept, _ = clean_clauses("Free plan: limited to 3 projects. Pro plan: unlimited projects, but no API access.", _banned())
    assert kept == ["Free plan: limited to 3 projects", "Pro plan: unlimited projects, but no API access"]


def test_rest_of_a_removed_sentence_is_dropped_not_orphaned():
    kept, dropped = clean_clauses("Lorem ipsum dolor; makes invoicing tools for agencies.", _banned())
    assert kept == [] and dropped[-1]["reason"] == "rest of a removed sentence"


def test_svg_title_cannot_name_the_product_and_no_invented_heading():
    rb = rebuild_html("<svg><title>Evil Inc</title></svg><title>Ledgerly</title>"
                      "<h1>Ledgerly matches bank lines to invoices</h1><p>Unmatched lines wait in a review queue.</p>")
    assert rb["name"] == "Ledgerly"
    assert "What it does" not in rb["html"]


# ---- found by the odd-input stress test (4 Dec 2026) ----

def _kept(text):
    return clean_clauses(text, _banned())[0]


def test_superlative_and_machine_filters_are_alive():
    # both regexes once held literal backspace bytes where a word boundary was meant, so they matched nothing
    assert _kept("The #1 invoicing tool for plumbers") == []
    assert _kept("We are the best invoicing tool for plumbers") == []
    assert _kept("The session_id_token is stored locally on disk") == []


def test_clauses_are_kept_verbatim_never_trimmed():
    assert _kept("This tool is not for everyone") == ["This tool is not for everyone"]
    assert _kept("Never store all your keys in one place") == ["Never store all your keys in one place"]
    assert _kept("So far we support three export formats") == ["So far we support three export formats"]
    assert _kept("Invoices, reminders, and so much more") == []


def test_abbreviations_do_not_split_a_sentence():
    assert _kept("Dr. Smith's clinic books patients online") == ["Dr. Smith's clinic books patients online"]
    assert _kept("Works in the U.S. and Canada only") == ["Works in the U.S. and Canada only"]


def test_half_a_testimonial_and_marquee_filler_are_dropped():
    html = ("<title>BrewBook</title><h1>BrewBook books brewery tours</h1>"
            "<div>⚡ Fast ⚡ Secure ⚡ Scalable ⚡ Beautiful ⚡ Fast ⚡ Secure ⚡ Scalable ⚡ Beautiful</div>"
            "<p>“BrewBook changed the way we work — a total game-changer for our whole team.” — Sarah J., CEO</p>")
    page = rebuild_html(html)["html"]
    assert "changed the way" not in page and "Scalable" not in page


def test_inline_tags_casing_lang_and_alt_are_not_altered():
    page = rebuild_html('<html lang="ja"><title>Mizu</title><h1>Mizu tracks water use</h1>'
                        "<h2>Details</h2><p>H<sub>2</sub>O readings sync hourly to the app.</p>"
                        "<p>iOS and Android apps are both free to download.</p>"
                        "<p>水の使用量を毎時間記録して家庭の節水に役立てます。</p>"
                        '<img src="https://mizu.example/shot.png" width="800" height="500">')["html"]
    assert '<html lang="ja"' in page
    assert "H2O readings" in page and "iOS and Android" in page and "IOS" not in page
    assert "水の使用量" in page
    assert "Mizu screenshot" not in page


def test_sections_over_the_cap_are_reported_not_silently_lost():
    html = "<title>Acme</title><h1>Acme exports your files</h1>" + "".join(
        f"<h2>Part {w}</h2><p>The {w} module exports plain CSV files.</p>"
        for w in ("alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet"))
    removed = rebuild_html(html)["removed"]
    assert sum("section left out" in r["reason"] for r in removed) == 2
