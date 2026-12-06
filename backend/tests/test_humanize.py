"""Tests for slopgate.humanize: the writing fixer that may only delete or swap from a fixed table."""
from __future__ import annotations

import csv
import html as _html
import json
import random
import re
import statistics
import time
from pathlib import Path

import pytest

from slopgate.humanize import (TABLE_PATH, WORD_RE, humanize, humanize_html_text_nodes, load_table, readability,
                               table_to_words, words_of)

ROOT = Path(__file__).resolve().parents[2]
FICTIONAL = ROOT / "examples" / "slop-to-premium" / "before"
CRAWL = ROOT / "backend" / "data" / "crawl-545-sites.csv"

# Ten deliberately sloppy, Claude-style paragraphs about made-up products. All
# names, numbers and URLs are fictional and exist to test that they survive.
OWN_PARAGRAPHS = [
    "In today's fast-paced world, small bakeries are struggling to keep up with online orders. That's where "
    "CrumbCloud comes in. It's not just an ordering tool, it's a complete partner for your business. Our "
    "cutting-edge platform seamlessly integrates with Square and Shopify, empowering bakers to effortlessly "
    "streamline their workflow, and it frees up roughly 6 hours every week so you can focus on what truly "
    "matters: baking incredible bread!!!",

    "Whether you're a solo freelancer or a growing agency, Ledgerline helps you take your invoicing to the next "
    "level. Leverage our robust, intuitive, and powerful dashboard to track payments, send reminders, and more. "
    "Ready to get paid faster? Simply connect your bank in under 2 minutes and let our AI-powered engine do the "
    "heavy lifting — no spreadsheets required.",

    "Unlock the power of your data with Northstar Analytics. In order to facilitate better decision-making, our "
    "innovative solution utilizes a holistic approach that delves into every metric, identifies trends prior to "
    "them becoming problems, and gives teams across your organization actionable insights so they can make a "
    "decision with confidence; it is important to note that all reports are generated automatically at 9 a.m. "
    "each day.",

    "Tired of juggling five different apps? Meet Tandem — the all-in-one workspace that brings your notes, "
    "tasks, and calendar together in one beautiful place. Tandem isn't just a to-do list, it's a second brain for "
    "your team. Built with state-of-the-art encryption and a frictionless interface, it's truly a game-changing "
    "experience. Try it free at https://tandem.example.com/start.",

    "Our mission is simple: to revolutionize the way clinics manage appointments. With MedSlot, patients can "
    "book, reschedule, and cancel visits 24/7, and staff are able to see the whole day at a glance. It's no secret "
    "that missed appointments cost the NHS millions each year, which is why we built a robust reminder system "
    "that sends texts 48 hours prior to every visit. The best part? It's completely free for clinics with fewer "
    "than 3 doctors.",

    "At Brightpath, we believe that learning should be a journey, not a destination. Our platform empowers "
    "learners of all ages to embark on a personalized adventure through math, reading, and science. Leveraging "
    "cutting-edge adaptive technology, Brightpath meticulously tailors every lesson to each student's unique "
    "needs, ensuring that no child is left behind. Join over 12,000 families who have already discovered the "
    "Brightpath difference!",

    "Say goodbye to messy spreadsheets. Stackwise is a next-generation inventory platform designed to help "
    "warehouses of all sizes run better. It's not only fast, but also incredibly reliable. With real-time "
    "syncing, smart alerts, and seamless integrations with tools like NetSuite and `stackwise-cli`, Stackwise "
    "makes it effortless to know exactly what you have, where it is, and when you'll run out. Experience the "
    "difference.",

    "Navigating tax season can be overwhelming. That's why TaxTide offers a comprehensive, user-friendly "
    "solution that guides you every step of the way. Our team of certified experts is available around the "
    "clock to assist you with any questions regarding deductions, credits, or filing deadlines, and our software "
    "automatically checks your return for over 350 common errors before you submit it to the IRS.",

    "Imagine a world where your plants water themselves. With Verdant, that world is here. Our smart sensors "
    "check soil moisture in real time and automatically trigger watering when needed, so your garden thrives "
    "even when you're away. It's simple, elegant, and incredibly effective — and that's just the beginning. "
    "Whether you're a seasoned gardener or a total beginner, Verdant has you covered.",

    "We are thrilled to announce that Harbor 3.0 is finally here! This release is a significant milestone in "
    "our journey to change how remote teams work together. Harbor now supports threaded video replies, a "
    "redesigned inbox, and dozens of performance improvements that make the app up to 40% faster. It is worth "
    "noting that existing workspaces will be migrated automatically, and no action is required on your part. "
    "We can't wait to see what you build!",
]

ADVERSARIAL = [
    "", "   ", "!!!", "\U0001F680\U0001F680\U0001F680", "Very.", "Really?", "Seamlessly.", "And more.",
    "Join the revolution.", "Unlock the power of", "not just not just not just but but but",
    "It's not just X, it's", "Whether you're A or B,", "— — —", "a, b, and more",
    "Fast, powerful, and beautiful.", "Powerful, stunning, and beautiful.", "Leverage Capital raised $40M.",
    "Robust Intelligence hired 12 people.", "Use `leverage()` to utilize the API at https://x.dev/utilize.",
    "\"We utilize robust, seamless tools,\" said Ana Ruiz.", "Email ops@leverage.io in order to commence.",
    "The very first thing: it's not very good.", "Yours truly, the team.", "Frequently Asked Questions",
    "frequently asked questions about leverage", "A an the a an.", "an innovative tool and a innovative tool",
    "e.g. utilize this; i.e. that. Dr. Smith said so.", "4.9★ average rating, 99.9% uptime — ✓ SOC 2",
    "In today's fast-paced world,", "In today’s fast-paced world, teams need tools.",
    "WE LEVERAGE ROBUST AI", "Revolutionary Sleep That Just Works", "© 2026 ZenFlow. All rights reserved.",
    "Fast Secure Scalable Fast Secure Scalable Fast Secure Scalable", "Ready to start? Ready to start? Go.",
    "x" * 500, "word " * 300, ", , , ; ; :", "(seamlessly)", "—seamlessly—", "Hello — world",
    "It isn't just fast. It's free.", "We're not just a team, we're family.", "Tired of 3 apps? Use one.",
]


def _crawl_titles() -> list[str]:
    rows = list(csv.DictReader(CRAWL.open(encoding="utf8")))
    return sorted({r["title"].strip() for r in rows if len(r["title"].split()) >= 4})


def _fictional_texts() -> list[str]:
    out = []
    for f in sorted(FICTIONAL.glob("*.html")):
        s = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", f.read_text(encoding="utf8"), flags=re.S)
        out += [_html.unescape(p.strip()) for p in re.split(r"<[^>]+>", s) if len(p.split()) >= 2]
    return out


def _random_texts(n: int = 300) -> list[str]:
    rnd = random.Random(1234)
    table = load_table()
    froms = [e["from"] for e in table["entries"]]
    bits = froms + table["intensifiers"] + table["empty_adjectives"] + [
        "In today's fast-paced world,", "It's not just a tool, it's", "Whether you're a nurse or a pilot,",
        "and more.", "—", ";", ",", ".", "!!!", "?", "\U0001F680", "Ana", "ZenFlow", "42", "3.5%",
        "https://a.b/c", "`code()`", "\"quoted robust words\"", "the", "a", "an", "team", "we", "you", "and",
        "but", "it", "ships", "fast", "secure", "take your sleep to the next level", "Ready to win?",
        "not only fast but also secure", "Join the revolution.", "like never before", "every step of the way"]
    out = []
    for _ in range(n):
        k = rnd.randint(3, 60)
        words = [rnd.choice(bits) for _ in range(k)]
        if rnd.random() < 0.5 and words[0][:1].isalpha():
            words[0] = words[0][:1].upper() + words[0][1:]
        out.append(" ".join(words))
    return out


CORPUS = OWN_PARAGRAPHS + ADVERSARIAL + _fictional_texts() + _crawl_titles() + _random_texts()


# ---------------------------------------------------------------- the table

def test_table_is_large_sourced_and_well_formed():
    data = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    entries = data["entries"]
    assert len(entries) >= 300
    for e in entries:
        assert set(e) == {"from", "to", "source"}
        assert e["from"] and e["from"] == e["from"].lower()
        assert e["source"] in data["sources"]
    assert len({e["from"] for e in entries}) == len(entries)


# ------------------------------------------------------------- the contract

@pytest.mark.parametrize("text", CORPUS)
def test_output_words_are_a_subset_of_input_and_table_words(text):
    out = humanize(text)["text"]
    allowed = set(words_of(text)) | table_to_words()
    extra = set(words_of(out)) - allowed
    assert not extra, (text, out, extra)


@pytest.mark.parametrize("text", CORPUS)
def test_idempotent(text):
    once = humanize(text)["text"]
    assert humanize(once)["text"] == once, (text, once)


def _meaning_tokens(text: str) -> list[str]:
    toks = re.findall(r"https?://\S+|`[^`]+`|[\w.+-]+@[\w.-]+|\d[\d.,%/]*", text)
    # names: capitalised words that follow a lower-case word (so not a sentence start)
    toks += [m.group(1) for m in re.finditer(r"(?<=[a-z,] )([A-Z][\w-]+)", text)]
    return toks


@pytest.mark.parametrize("text", OWN_PARAGRAPHS + ADVERSARIAL + _fictional_texts() + _crawl_titles())
def test_numbers_names_urls_and_code_survive_verbatim(text):
    out = humanize(text)["text"]
    for tok in _meaning_tokens(text):
        assert tok.rstrip(".,") in out, (tok, text, out)


def test_quotes_are_never_edited():
    text = "“We leverage robust, seamless tools — truly a game-changer,” said Ana. We leverage AI."
    r = humanize(text)
    assert "“We leverage robust, seamless tools — truly a game-changer,”" in r["text"]
    assert r["text"].endswith("We use AI.")
    assert any(f["type"] == "quote_untouched" for f in r["flags"])


def test_every_change_is_logged_with_rule_and_reason():
    r = humanize(OWN_PARAGRAPHS[0])
    assert r["changes"]
    for c in r["changes"]:
        assert set(c) >= {"before", "after", "reason", "rule_id"}
        assert c["rule_id"] and c["reason"]


def test_unchanged_text_is_returned_byte_for_byte():
    text = "Ship  invoices on Friday.  We check them twice ."
    r = humanize(text)
    assert r["text"] == text and r["changes"] == []


# ---------------------------------------------------------- specific rules

@pytest.mark.parametrize("before,after", [
    ("In order to utilize the app, commence setup prior to login.", "To use the app, start setup before login."),
    ("We leverage AI to facilitate onboarding.", "We use AI to help onboarding."),
    ("In today's fast-paced world, nurses need sleep.", "Nurses need sleep."),
    ("It's not just a calendar, it's a coach.", "It's a coach."),
    ("Tandem isn't just a list, it's a second brain.", "Tandem is a second brain."),
    ("Whether you're a student or a teacher, Notely keeps notes tidy.", "Notely keeps notes tidy."),
    ("Unlock the power of your data.", "Use your data."),
    ("It's fast, powerful, and secure.", "It's fast and secure."),
    ("Track hours, invoices, and more.", "Track hours and invoices."),
    ("Plan shifts and more.", "Plan shifts."),
    ("Notes sync, and it's not only fast, but also secure.", "Notes sync, and it's fast and secure."),
    # without an "and" in the input the rewrite would add a word, so it is left and flagged
    ("It's not only fast, but also secure.", "It's not only fast, but also secure."),
    ("Take your sleep to the next level.", "Improve your sleep."),
    ("This is really very simple!!!", "This is simple!"),
    ("\U0001F680 Lightning fast", "Lightning fast"),
    ("Ready to sleep better? Try ZenFlow tonight.", "Try ZenFlow tonight."),
    ("Revolutionary sleep that just works — seamlessly.", "Sleep that works."),
    ("An innovative tool.", "A new tool."),
    ("It is not very good.", "It is not very good."),
    ("Pick a, b, and more.", "Pick a and b."),
    ("Questions about leverage go to finance.", "Questions about leverage go to finance."),
    ("We support foster care teams.", "We support foster care teams."),
    ("It's truly a game-changing experience.", "It's a game-changing experience."),
    ("Our robust, intuitive, and powerful dashboard tracks invoices.", "Our dashboard tracks invoices."),
    # no plain verb fits "unlock the power of brewing" without adding words: leave it (and flag it)
    ("Unlock the power of brewing with AI.", "Unlock the power of brewing with AI."),
    ("Second Look — is this the right pill?", "Second Look — is this the right pill?"),
    ("We built it for nurses — the people who work nights.", "We built it for nurses: the people who work nights."),
])
def test_rule_examples(before, after):
    assert humanize(before)["text"] == after


def test_long_sentence_is_split_at_a_clause_boundary_without_new_words():
    text = ("Our team reviewed every single support ticket from the last quarter in detail, and we found that most "
            "customers asked the same three questions about billing, exports and account access.")
    r = humanize(text)
    assert r["text"].count(".") == 2
    assert "detail. We found" in r["text"]
    assert any(c["rule_id"] == "split.long-sentence" for c in r["changes"])


def test_passive_voice_and_acronyms_are_flagged_not_rewritten():
    text = "Reports are generated by the system. The QBR deck is sent to the CFO."
    r = humanize(text)
    assert r["text"] == text
    kinds = [f["type"] for f in r["flags"]]
    assert kinds.count("passive_voice") == 2
    assert any(f["type"] == "unexplained_acronym" and f["text"] == "QBR" for f in r["flags"])
    assert not any(f.get("text") == "CFO" for f in r["flags"])


def test_explained_acronym_is_not_flagged():
    r = humanize("A quarterly business review (QBR) is due. Send the QBR on time.")
    assert not any(f["type"] == "unexplained_acronym" for f in r["flags"])


def test_whole_text_of_stock_phrasing_is_kept_and_flagged():
    r = humanize("Join the revolution.")
    assert r["text"] == "Join the revolution."
    assert any(f["type"] == "all_slop" for f in r["flags"])


def test_non_english_is_unchanged_with_note():
    text = "Nuestra plataforma revolucionaria te ayuda a gestionar tus finanzas de forma sencilla y segura."
    r = humanize(text, lang="es")
    assert r["text"] == text and r["changes"] == [] and "note" in r
    r2 = humanize("Quand la mer dit non, Ndox paie toujours les pêcheurs de la côte et leurs familles.")
    assert "note" in r2


def test_readability_shape_and_flesch_improves_on_own_paragraphs():
    deltas = []
    for p in OWN_PARAGRAPHS:
        r = humanize(p)
        for side in ("before", "after"):
            assert set(r["readability"][side]) >= {"flesch", "avg_sentence_words", "long_sentences"}
        deltas.append(r["readability"]["after"]["flesch"] - r["readability"]["before"]["flesch"])
    assert statistics.mean(deltas) > 5, deltas
    # deleting short filler phrases can raise syllables per word a little; it must never fall far
    assert min(deltas) > -3, deltas


def test_flesch_reference_values():
    # simple text scores high, dense text low (Flesch 1948 formula)
    assert readability("The cat sat on the mat.")["flesch"] > 100
    assert readability("Comprehensive organizational infrastructure necessitates multidimensional "
                       "institutional coordination.")["flesch"] < 0


# ------------------------------------------- regressions: real-user check

TALLYUP = ("In today's fast-paced world, TallyUp empowers housemates to seamlessly split rent and bills. "
           "Leveraging cutting-edge technology, our innovative platform ensures that everyone pays their fair share — "
           "no more awkward conversations! Unlock the power of stress-free living and elevate your shared home "
           "experience today.")
CRUMBLY = ("Crumbly is more than just a bakery; it's a celebration of craft, community, and the timeless art of "
           "sourdough. Whether you're a seasoned foodie or simply looking for the perfect Saturday treat, we've got "
           "you covered. Preorder online and pick up between 7 and 1 on Saturdays.")


def test_unlock_sentence_keeps_its_verb_or_is_left_alone():
    r = humanize(TALLYUP)
    assert "Unlock the power of stress-free living and elevate your shared home experience today." in r["text"] \
        or "Unlock the power of stress-free living and improve your shared home experience today." in r["text"]
    assert "Stress-free living and" not in r["text"]
    assert any(f["type"] == "cadence" and "Unlock the power of" in f["text"] for f in r["flags"])


def test_two_swaps_never_produce_the_same_word_twice_in_a_sentence():
    r = humanize(TALLYUP)
    second = r["text"].split(". ")[1]
    assert second.lower().count("new") == 1, r["text"]
    assert "our platform" in second
    assert humanize("A cutting-edge, innovative tool.")["text"] == "A new tool."


def test_crumbly_cadences_are_flagged():
    r = humanize(CRUMBLY)
    notes = " ".join(f.get("note", "") for f in r["flags"])
    kinds = {f["type"] for f in r["flags"]}
    assert "got you covered" in notes
    assert "Whether you're" in notes
    assert "abstract_tricolon" in kinds
    # nothing the reader needs (names, numbers, times) is lost
    for keep in ("Crumbly", "Saturday", "7 and 1", "Saturdays", "sourdough"):
        assert keep in r["text"]


@pytest.mark.parametrize("before,after", [
    ("Whether you're a nurse or a pilot, we've got you covered.", "Whether you're a nurse or a pilot, we've got you covered."),
    ("Plans start at $5. We've got you covered.", "Plans start at $5."),
    ("Sign up today. We have got your back!", "Sign up today."),
])
def test_got_you_covered(before, after):
    assert humanize(before)["text"] == after


# crude finite-verb evidence: an auxiliary or copula, a contraction, or a present-tense verb after a name or pronoun
_AUX_ANCHOR = re.compile(r"(?i:\b(?:is|are|was|were|be|been|am|has|have|had|do|does|did|will|can|could|would|"
                         r"should|may|might|must)\b|['’](?:s|re|ve|ll|m|d)\b|n['’]t\b)"
                         r"|\b(?:[A-Z][\w-]+|it|he|she|that|which|who|everyone)\s+[a-z]+s\b")


@pytest.mark.parametrize("sentence", [s for p in OWN_PARAGRAPHS + [TALLYUP, CRUMBLY] + _fictional_texts()
                                      for s in re.split(r"(?<=[.!?])\s+", p) if len(s.split()) >= 3])
def test_no_rewrite_removes_the_last_finite_verb(sentence):
    """A sentence with an auxiliary or copula keeps one, unless the whole sentence was deleted."""
    out = humanize(sentence)["text"]
    if out != sentence and _AUX_ANCHOR.search(sentence) and WORD_RE.search(out):
        assert _AUX_ANCHOR.search(out), (sentence, out)


@pytest.mark.parametrize("before", [
    "Unlock the power of stress-free living today.", "Harness the power of calm mornings.",
    "Elevate your mornings.", "Unlock your full potential with Tandem.", "Embark on a new adventure.",
])
def test_sentence_initial_verb_is_kept_or_swapped_for_a_verb(before):
    out = humanize(before)["text"]
    first_in, first_out = before.split()[0].lower(), out.split()[0].lower()
    swaps = {e["from"].split()[0]: e["to"].split()[0] for e in load_table()["entries"] if e["to"]}
    assert first_out in (first_in, swaps.get(first_in)) or out == before, (before, out)


# --------------------------------------- regressions: adversarial review

@pytest.mark.parametrize("text", [
    "She said 'we leverage robust tools' last year.",
    "She said ‘we leverage robust tools’ last year.",
    "“We leverage\nrobust tools,” she said.",
    "Tap the ? icon to open help.",
    "Call setup() to begin and utilize() to finish.",
    "```\nutilize robust tools\n```",
    "Tap ☰ to open the menu.",
    "1 0 1 0",
    "Pivotal was acquired by VMware.",
    "It is not just for anyone but for teams.",
    "Not only that, but it's fast.",
    "Orders of $50 and more ship free.",
    "We store data provided that you agree.",
    "The service is world-class.",
    "Ship in 3 – 5 days.",
    "Open Monday – Friday, 9am – 5pm.",
    "Open 9 — 5 daily.",
    "Want to learn more? Read the docs.",
    "Do not elevate privileges without review.",
    "Dynamic pricing changes hourly.",
    "We ship to France; Spain; and Italy, and our team packs every order by hand within two working days.",
])
def test_adversarial_inputs_are_left_alone(text):
    assert humanize(text)["text"] == text


@pytest.mark.parametrize("before,after", [
    ("The majority of the board agreed.", "Most of the board agreed."),
    ("We are in the process of moving.", "We are moving."),
    ("We take security seriously and encrypt data.", "We take security seriously and encrypt data."),
    ("Really iPhone owners love it.", "iPhone owners love it."),
    ("Get a world-class SSO login.", "Get an SSO login."),
    ("Using new technology, revolutionary teams ship.", "Using new technology, teams ship."),
    ("It is fast — really fast.", "It is fast: really fast."),
    ("✅ Utilize sync.", "✅ Use sync."),
    ("Great news \U0001F680", "Great news"),
    ("And, simply put, it works.", "And, simply put, it works."),
    ("You pay not just once but every month.", "You pay not just once but every month."),
    ("In short, the reality is, at the end of the day, needless to say, simply put, the truth is, we ship weekly.",
     "We ship weekly."),
])
def test_adversarial_rewrites(before, after):
    assert humanize(before)["text"] == after


def test_stacked_openers_are_removed_in_one_call():
    text = "In today's fast-paced world, let's face it, simply put, teams need sleep."
    once = humanize(text)["text"]
    assert once == "Teams need sleep."
    assert humanize(once)["text"] == once


def test_private_use_characters_survive_and_do_not_crash():
    text = "We utilize  tools ."
    out = humanize(text)["text"]
    assert out == "We use  tools ."


def test_html_inline_names_and_attributes_are_safe():
    for page in ("<p>We use <a href=x>Pivotal</a> daily.</p>", "<p>Set in <b>Myriad</b> Pro.</p>",
                 "<img alt=Don't src=x.png><p>Hi there.</p>", "<p>We built an <b>innovative</b> tool.</p>"):
        assert humanize_html_text_nodes(page)[0] == page, page


def test_html_entities_in_an_edited_node_are_kept():
    out, _ = humanize_html_text_nodes("<p>Price: 5&nbsp;USD &amp; tax. We utilize it.</p>")
    assert out == "<p>Price: 5&nbsp;USD &amp; tax. We use it.</p>"


def test_many_distinct_acronyms_stay_fast():
    acr = [a + b + c for a in "BCDFGHJKLMNPQRSTVWXZ" for b in "BCDFGHJKLMNPQRSTVWXZ" for c in "BCDFGHJK"]
    text = " ".join(f"The {x} team ships." for x in acr) * 3
    assert len(text) > 150_000
    assert _timed(humanize, text) < 8.0


@pytest.mark.parametrize("make", [lambda: "<a " * 67000, lambda: "x<y'" * 50000,
                                  lambda: "it is robust, intuitive and powerful. " * 5300],
                         ids=["open-tags", "lt-quote", "tricolon-prose"])
def test_slow_inputs_found_in_review_are_fast(make):
    text = make()
    fn = humanize if text.startswith("it is") else humanize_html_text_nodes
    assert _timed(fn, text) < 8.0


# -------------------------------------------------------------------- HTML

PAGE ="""<!doctype html><html lang="en"><head><title>Leverage robust tools</title>
<style>.hero::after{content:"seamlessly leverage"}</style>
<script>const s = "utilize robust <b>stuff</b>"; if (a < b) {}</script></head>
<body><h1 class="seamless leverage" data-x="robust &amp; seamless">✨ Seamlessly leverage AI</h1>
<p>We <strong>utilize</strong> robust tools in order to help you &amp; your team.</p>
<pre>utilize   robust
  seamlessly</pre><code>leverage()</code><p><!-- seamlessly -->Very simple.</p>
<img alt="robust seamless photo" src="x.png"></body></html>"""


def test_html_only_visible_text_nodes_change():
    out, changes = humanize_html_text_nodes(PAGE)
    assert changes
    tags_before = re.findall(r"<[^>]*>", re.sub(r"<script.*?</script>|<style.*?</style>", "", PAGE, flags=re.S))
    tags_after = re.findall(r"<[^>]*>", re.sub(r"<script.*?</script>|<style.*?</style>", "", out, flags=re.S))
    assert tags_before == tags_after  # attributes and comments byte-identical
    for keep in ('<style>.hero::after{content:"seamlessly leverage"}</style>',
                 '<script>const s = "utilize robust <b>stuff</b>"; if (a < b) {}</script>',
                 "<pre>utilize   robust\n  seamlessly</pre>", "<code>leverage()</code>", "<!-- seamlessly -->"):
        assert keep in out
    assert ">Use AI</h1>" in out
    assert "We <strong>use</strong> strong tools to help you &amp; your team." in out
    assert "<title>Use strong tools</title>" in out
    assert ">Simple.</p>" in out


def test_html_non_english_page_unchanged():
    page = PAGE.replace('lang="en"', 'lang="fr"')
    assert humanize_html_text_nodes(page) == (page, [])


@pytest.mark.parametrize("path", sorted(FICTIONAL.glob("*.html")), ids=lambda p: p.name)
def test_html_fictional_pages_keep_structure(path):
    src = path.read_text(encoding="utf8")
    out, changes = humanize_html_text_nodes(src)
    assert changes
    assert re.findall(r"<[^>]*>", src) == re.findall(r"<[^>]*>", out)
    visible_in = " ".join(re.split(r"<[^>]+>", src))
    visible_out = " ".join(re.split(r"<[^>]+>", out))
    allowed = set(words_of(_html.unescape(visible_in))) | table_to_words()
    assert set(words_of(_html.unescape(visible_out))) <= allowed


# ------------------------------------------------------------- performance

def test_two_kilobytes_under_50ms():
    text = (" ".join(OWN_PARAGRAPHS))[:2048]
    humanize(text)  # warm the table cache
    best = min(_timed(humanize, text) for _ in range(5))
    assert best < 0.050, best


def _timed(fn, *args) -> float:
    t = time.perf_counter()
    fn(*args)
    return time.perf_counter() - t


@pytest.mark.parametrize("make", [
    lambda: " ".join(OWN_PARAGRAPHS) * 45,
    lambda: "a, " * 70000,
    lambda: "not just " * 25000,
    lambda: "Whether you're " * 14000,
    lambda: "— " * 100000,
    lambda: "!?" * 100000,
    lambda: "x" * 200000,
    lambda: ("“" + "seamless " * 50) * 400,
    lambda: "word, " * 33000 + "and more",
    lambda: "In today's fast-paced " * 9000,
], ids=["prose", "commas", "notjust", "whether", "dashes", "bangs", "oneword", "openquotes", "andmore", "opener"])
def test_no_catastrophic_regex_on_200kb(make):
    text = make()
    assert len(text) >= 150_000
    assert _timed(humanize, text) < 8.0


def test_html_200kb_is_fast_and_safe():
    page = "<div>" + "<p class='a>b'>We utilize <b>robust</b> tools &amp; more.</p><!-- x -->" * 2800
    assert len(page) >= 150_000
    t = time.perf_counter()
    out, changes = humanize_html_text_nodes(page)
    assert time.perf_counter() - t < 8.0
    assert out.count("<p class='a>b'>We use <b>strong</b> tools &amp; more.</p><!-- x -->") == 2800
    assert len(changes) == 2 * 2800


def test_html_unclosed_comment_hides_the_rest_like_a_browser():
    page = "<p>We utilize it.</p><!-- todo <p>We utilize " + "<" * 50000
    out, _ = humanize_html_text_nodes(page)
    assert out == page.replace("We utilize it.", "We use it.", 1)
