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
    kept, _ = clean_clauses("Free plan: limited to 3 projects. Pro plan: unlimited projects, but no API access.", _banned())
    assert kept == ["Pro plan: unlimited projects, but no API access"]


def test_rest_of_a_removed_sentence_is_dropped_not_orphaned():
    kept, dropped = clean_clauses("Lorem ipsum dolor. makes invoicing tools for agencies.", _banned())
    assert kept == [] and dropped[-1]["reason"] == "rest of a removed sentence"


def test_svg_title_cannot_name_the_product_and_no_invented_heading():
    rb = rebuild_html("<svg><title>Evil Inc</title></svg><title>Ledgerly</title>"
                      "<h1>Ledgerly matches bank lines to invoices</h1><p>Unmatched lines wait in a review queue.</p>")
    assert rb["name"] == "Ledgerly"
    assert "What it does" not in rb["html"]
