"""Content retention: the rebuild keeps every real statement of the source and strips only the claims.

Covers the bugs seen on real model-written pages (brand name lost, prices dropped as "too short", buttons merged
into a paragraph, nav labels turned into cards, mock-UI lines kept as copy) and the 12 slop-to-premium fixtures.
"""
from __future__ import annotations

import html as htmlmod
import re
from pathlib import Path

import pytest

from slopgate.design.content import NEEDS_HEADING, NEEDS_TEXT, clean_clauses, extract
from slopgate.design.render import CHROME_TEXT, FACT_LABELS
from slopgate.design.safe_html import defuse
from slopgate.rebuild import _banned, rebuild_html

from test_design_engine import _visible, _words

EXAMPLES = sorted((Path(__file__).resolve().parents[2] / "examples/slop-to-premium/before").glob("*.html"))

# ---------------------------------------------------------------- a realistic model-written landing page

LEDGERLINE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Ledgerline: invoices that chase themselves</title>
<meta name="description" content="Ledgerline matches bank lines to invoices and sends a polite reminder when one is late.">
<style>body{font-family:Inter,sans-serif;background:#0b0b1a;color:#fff}h1{background:linear-gradient(90deg,#a78bfa,#22d3ee);-webkit-background-clip:text;color:transparent}</style></head><body>
<header><a class="logo" href="#top">Ledgerline</a>
<nav aria-label="Main"><a href="#features">Features</a><a href="#pricing">Pricing</a><a href="#faq">FAQ</a><a class="btn btn-primary" href="#pricing">Start free</a></nav></header>
<main id="top"><section class="hero"><p class="eyebrow">For freelancers</p>
<h1>Send an invoice. Ledgerline chases it.</h1>
<p class="lede">Ledgerline matches bank lines to invoices and sends a polite reminder when one is late.</p>
<div class="hero-actions"><a class="btn btn-primary" href="#pricing">Start free</a><a class="btn btn-ghost" href="#how">See how it works</a></div>
<p>Trusted by 12,000+ teams worldwide.</p>
<div class="logos"><span>Acme</span><span>Globex</span><span>Initech</span></div>
<div class="stats"><div>99.9%<small>uptime</small></div><div>4.9★<small>average rating</small></div></div></section>
<section id="features"><h2>Features</h2><div class="cards">
<div class="card"><h3>Bank matching</h3><p>Ledgerline reads your bank feed and matches each line to an open invoice.</p></div>
<div class="card"><h3>Late reminders</h3><p>A reminder goes out three days after the due date, and again after ten.</p></div>
<div class="card"><h3>CSV export</h3><p>Export a CSV that Xero and QuickBooks import.</p></div>
<div class="card"><h3>Multi-currency</h3><p>Invoice in euros, pounds or dollars and see totals in your base currency.</p></div></div></section>
<section id="how"><h2>How it works</h2><ol>
<li><strong>Connect your bank</strong> Read-only access through your bank's own consent screen.</li>
<li><strong>Send an invoice</strong> Pick a client, add the lines, and send.</li>
<li><strong>Get paid</strong> Ledgerline marks the invoice paid when the money lands.</li></ol></section>
<section id="pricing"><h2>Pricing</h2><div class="plans">
<div class="plan"><h3>Free</h3><p class="price">$0</p><ul><li>Up to 5 invoices a month</li><li>Bank matching for one account</li></ul></div>
<div class="plan"><h3>Pro</h3><p class="price">$12 per month</p><ul><li>Unlimited invoices</li><li>Late reminders</li><li>CSV export</li></ul></div>
<div class="plan"><h3>Studio</h3><p class="price">$29 per month</p><ul><li>Everything in Pro</li><li>Five team seats</li></ul></div></div></section>
<section id="faq"><h2>FAQ</h2>
<details><summary>Does Ledgerline touch my money?</summary><p>No. It only reads your bank feed, and payments go straight to your own account.</p></details>
<details><summary>Which banks work?</summary><p>Any bank that supports open banking in the UK and EU.</p></details>
<details><summary>Can I cancel any time?</summary><p>Yes. Cancel from the billing page and keep access until the month ends.</p></details></section>
<blockquote>“Ledgerline changed how we work.” — Sam P., Founder</blockquote></main>
<footer><span>&copy; <span id="y"></span> Ledgerline</span><a href="/privacy">Privacy</a><a href="/terms">Terms</a><a href="mailto:hello@ledgerline.example">hello@ledgerline.example</a></footer>
</body></html>"""

REAL = [  # every one of these is a statement the page makes: all must survive
    "Ledgerline matches bank lines to invoices and sends a polite reminder when one is late",
    "Ledgerline reads your bank feed and matches each line to an open invoice",
    "A reminder goes out three days after the due date, and again after ten",
    "Export a CSV that Xero and QuickBooks import",
    "Invoice in euros, pounds or dollars and see totals in your base currency",
    "Connect your bank", "Read-only access through your bank's own consent screen",
    "Pick a client, add the lines, and send", "Ledgerline marks the invoice paid when the money lands",
    "Up to 5 invoices a month", "Bank matching for one account", "$12 per month", "$29 per month", "$0",
    "Unlimited invoices", "Late reminders", "Everything in Pro", "Five team seats",
    "Does Ledgerline touch my money?", "No. It only reads your bank feed, and payments go straight to your own account",
    "Which banks work?", "Any bank that supports open banking in the UK and EU",
    "Can I cancel any time?", "Cancel from the billing page and keep access until the month ends",
]
SLOP = ["12,000", "Trusted by", "99.9", "4.9", "uptime", "changed how we work", "Acme", "Globex"]


def _text(page: str) -> str:
    return re.sub(r"\s+", " ", htmlmod.unescape(" ".join(_visible(page).text)))


def test_claude_style_landing_page_keeps_every_real_statement_and_no_slop():
    rb = rebuild_html(LEDGERLINE, direction_key="folio")
    text = _text(rb["html"])
    missing = [r for r in REAL if r.lower() not in text.lower()]
    assert not missing, missing
    assert [s for s in SLOP if s.lower() in text.lower()] == []
    assert rb["name"] == "Ledgerline" and "Who it is for" in text and "freelancers" in text.lower()
    assert NEEDS_HEADING not in text  # a rich page does not get the "what we still need" block
    assert rb["design"]["after"]["score"] >= 90
    reasons = {r["reason"] for r in rb["removed"]}
    assert {"unsourced stat or social proof", "unattributed testimonial"} <= reasons


@pytest.mark.parametrize("key", ["folio", "grid", "bento", "plate"])
def test_claude_style_page_invents_no_words_and_no_numbers(key):
    out = rebuild_html(LEDGERLINE, direction_key=key)["html"]
    source = _words(LEDGERLINE) | _words(" ".join(CHROME_TEXT + FACT_LABELS))
    text = _text(out)
    assert not (_words(text) - source), sorted(_words(text) - source)
    for n in re.findall(r"\d[\d,.]*", text):
        n = n.rstrip(".,")  # a sentence-final full stop is punctuation, not part of the number
        assert n in LEDGERLINE, n


def test_sections_titles_kickers_and_item_headings_come_from_the_source():
    secs = {s["title"]: s for s in extract(LEDGERLINE)["sections"]}
    assert {"Features", "How it works", "Pricing", "FAQ"} <= set(secs)
    assert secs["Features"]["heads"] == ["Bank matching", "Late reminders", "CSV export", "Multi-currency"]
    assert secs["Pricing"]["heads"] == ["Free", "Pro", "Studio"]
    assert secs["Pricing"]["items"][1].startswith("$12 per month.") and "Unlimited invoices" in secs["Pricing"]["items"][1]
    assert secs["How it works"].get("ordered") and len(secs["How it works"]["items"]) == 3
    assert len(secs["FAQ"]["items"]) == 3 and secs["FAQ"]["heads"][1] == "Which banks work?"


def test_buttons_stay_buttons_and_in_page_links_point_at_real_sections():
    out = rebuild_html(LEDGERLINE, direction_key="grid")["html"]
    assert re.search(r'<a class="btn btn--primary" href="#sec-(\d)">Start free</a>', out)
    target = re.search(r'<a class="btn btn--primary" href="#(sec-\d)">', out).group(1)
    assert f'id="{target}"' in out
    assert not re.search(r"<p[^>]*>[^<]*Start free[^<]*See how it works", out)  # not merged into one paragraph


# ---------------------------------------------------------------- the bugs seen on a model-written dog-walking page

PAW = """<!doctype html><html lang="en"><head><title>Pawtrail: Walks, tracked live</title>
<meta name="description" content="Book a dog walker for $9 a walk. Follow the walk live on a map and get photos when it's done."></head><body>
<header><a href="#top" class="logo" aria-label="Pawtrail home"><svg width="28" height="28"><circle r="4"/></svg>Pawtrail</a>
<nav class="nav-links"><a href="#how">How it works</a><a href="#book" class="btn btn-primary">Book a walk</a></nav></header>
<main id="top"><section class="hero"><p class="eyebrow">Dog walks, tracked live</p>
<h1>Your dog's walk, <em>on the map.</em></h1>
<p class="lede">Book a walker in under a minute. Watch the route as it happens, then get photos of your dog having the best time of their day.</p>
<div class="hero-actions"><a href="#book" class="btn btn-primary">Book a walk</a><a href="#live" class="btn btn-ghost">See a live walk</a></div>
<div class="price-tag"><strong>$9</strong> per walk. No subscription.</div>
<div class="map-card" aria-label="Example live walk map"><span class="live-chip">Live now</span><span><b>0.0</b> km</span><span><b>0</b> min</span>
<div class="map-caption"><span class="walker-avatar" aria-hidden="true">MR</span><span><strong>Maya R.</strong> is walking Biscuit. Route updates every few seconds.</span></div></div></section>
<section id="how"><p class="eyebrow">How it works</p><h2>Three steps. <em>Zero</em> waiting by the window.</h2>
<article class="step"><div class="step-num">01</div><h3>Book a walker</h3><p>Choose a time and a walker near you.</p></article>
<article class="step"><div class="step-num">02</div><h3>Follow the walk live</h3><p>The route draws on your map in real time.</p></article>
<article class="step"><div class="step-num">03</div><h3>Get the photos</h3><p>When the walk ends, you get a set of photos from the trail.</p></article></section>
<section id="live"><p class="eyebrow">Live tracking</p><h2>Not just a text saying "all good."</h2>
<ul><li><span class="tick" aria-hidden="true">&#10003;</span><div><strong>Route on a map</strong><span>The path draws as your dog moves.</span></div></li>
<li><span class="tick" aria-hidden="true">&#10003;</span><div><strong>Walk log</strong><span>Each stop is logged with a timestamp.</span></div></li></ul>
<aside class="timeline" aria-label="Example walk log"><h3>Biscuit's walk, today</h3><div class="tl"><time>10:02</time><span>Walker arrived, leash on</span></div></aside></section>
<section id="book"><div class="price-card"><p class="eyebrow">Simple pricing</p><div class="big"><sup>$</sup>9</div>
<p class="per">per walk, billed when you book</p><ul><li>Walker matched to your area</li><li>No subscription, no hidden fees</li></ul></div>
<form id="f"><h3>Book your walk</h3><label>Dog's name<input name="d"></label><button type="submit">Book for $9</button></form></section></main>
<footer><span>&copy; <span id="year"></span> Pawtrail. Walks for good dogs.</span></footer></body></html>"""


def test_brand_name_is_never_lost():
    c = extract(PAW)
    assert c["name"] == "Pawtrail"
    assert not [r for r in c["removed"] if r["text"].strip(" .").lower() == "pawtrail"]
    assert "No product name found" not in " ".join(rebuild_html(PAW)["needs_human"])
    flipped = PAW.replace("<title>Pawtrail: Walks, tracked live</title>", "<title>Walks, tracked live | Pawtrail</title>")
    assert extract(flipped)["name"] == "Pawtrail"  # the logo text decides which side of the title is the name


def test_prices_hours_limits_and_policies_survive_however_short():
    items = " | ".join(i for s in extract(PAW)["sections"] for i in s["items"])
    for fact in ("$9 per walk. No subscription.", "per walk, billed when you book", "No subscription, no hidden fees"):
        assert fact in items, fact
    got = extract(PAW)["sections"]
    assert any(s["title"] == "Simple pricing" for s in got)  # the eyebrow names the pricing group
    kept = clean_clauses("$9. Free. No subscription. Up to 5 users. 10:00 AM. Included in Pro.", _banned())[0]
    assert kept == ["$9", "Free", "No subscription", "Up to 5 users", "10:00 AM", "Included in Pro"]


@pytest.mark.parametrize("claim", ["10,000+ happy users", "99.9% uptime", "4.9 average rating", "Trusted by 5,000 teams",
                                   "Loved by 2k developers", "5,000 customers"])
def test_social_proof_is_still_dropped(claim):
    kept, dropped = clean_clauses(claim, _banned())
    assert kept == [] and dropped[0]["reason"] == "unsourced stat or social proof"


@pytest.mark.parametrize("junk,why", [("01", "counter"), ("0.0 km 0 min", "read-out"), ("Fast!", "too short")])
def test_counters_demo_readouts_and_stubs_are_dropped(junk, why):
    kept, dropped = clean_clauses(junk, _banned())
    assert kept == [] and why in dropped[0]["reason"]


def test_mock_ui_nav_labels_and_cta_text_do_not_become_cards():
    rb = rebuild_html(PAW, direction_key="plate")
    text = _text(rb["html"])
    assert "Maya R" not in text and "walking Biscuit" not in text and "Walker arrived" not in text
    # two real CTA buttons sit side by side in the text stream; they must never share one element
    assert re.search(r'<a class="btn btn--primary" href="#sec-\d+">Book a walk</a>', rb["html"])
    assert re.search(r'<a class="btn btn--ghost" href="#sec-\d+">See a live walk</a>', rb["html"])
    assert not [li for li in re.findall(r"<li\b.*?</li>", rb["html"], re.S) if re.search(r"Book a walk\b|See a live walk\b", li)]
    assert "01" not in text.split()
    assert not re.search(r"<li[^>]*><p>(?:<strong[^>]*>[^<]*</strong>)?How it works", rb["html"])
    assert "example UI" in " ".join(r["reason"] for r in rb["removed"])
    kept = rb["kept"]["sections"]
    assert any(s.get("kicker") == "Live tracking" for s in kept) or any(s["title"] == "Live tracking" for s in kept)


def test_hype_is_deleted_from_a_sentence_instead_of_dropping_the_sentence():
    rw: list = []
    kept, _ = clean_clauses("Watch the route as it happens, then get photos of your dog having the best time of their day.",
                            _banned(), rewrites=rw)
    assert kept == ["Watch the route as it happens, then get photos of your dog"] and rw[0]["from"].endswith("their day")
    assert clean_clauses("Seamlessly sync your notes to the cloud", _banned())[0] == ["Sync your notes to the cloud"]
    assert clean_clauses("Log a batch and compare it to the last and more.", _banned())[0] == ["Log a batch and compare it to the last"]
    assert clean_clauses("We are the best invoicing tool for plumbers", _banned())[0] == []  # nothing left to keep


# ---------------------------------------------------------------- the 12 slop-to-premium fixtures

@pytest.mark.parametrize("f", EXAMPLES, ids=lambda p: p.stem)
def test_slop_fixture_keeps_what_it_says_and_does_not_collapse(f):
    html = f.read_text(encoding="utf8")
    c = extract(html)
    assert c["headline"] and c["audience"], (f.stem, c["headline"], c["audience"])
    assert c["headline"].lower() in html.lower() and c["audience"].lower() in html.lower()  # verbatim, only cut down
    rb = rebuild_html(html, direction_key="folio")
    text = _text(rb["html"])
    assert FACT_LABELS[0] in text and NEEDS_HEADING in text  # thin source: honest structure, not a blank page
    assert c["audience"][:1].upper() + c["audience"][1:] in text and c["headline"].rstrip(".") in text
    allowed = _words(html) | _words(" ".join(CHROME_TEXT + FACT_LABELS + NEEDS_TEXT)) | _words(NEEDS_HEADING)
    assert not (_words(text) - allowed), sorted(_words(text) - allowed)
    for gone in ("10,000", "99.9", "Sarah", "Acme", "Lightning", "unlock", "streamline"):
        assert gone.lower() not in text.lower(), gone


def test_hostile_unclosed_tags_are_fast_and_a_normal_page_is_never_rewritten():
    import time

    start = time.perf_counter()
    out = rebuild_html("<a " * 100_000)["html"]  # html.parser is quadratic on this input without the guard
    assert time.perf_counter() - start < 5 and out.startswith("<!doctype html>")
    normal = '<p title="a<b" data-x="1">Real sentence about syncing invoices.</p>' + "<p>x</p>" * 300
    assert defuse(normal) == normal  # a "<" inside an attribute value is untouched below the hostile threshold
    assert defuse("<a " * 500).count("<") == 0


def test_a_short_list_item_before_a_heading_is_a_plan_limit_not_an_eyebrow():
    secs = {s["title"]: s for s in extract(LEDGERLINE)["sections"]}
    studio = dict(zip(secs["Pricing"]["heads"], secs["Pricing"]["items"]))["Studio"]
    assert studio == "$29 per month. Everything in Pro. Five team seats."
    assert all(s.get("kicker") != "Five team seats" for s in secs.values())
