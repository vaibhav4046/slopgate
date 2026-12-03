"""Slop Diagnosis tests — markers, distillation, signature scoring."""
from slopgate.slop import (
    MARKERS, detect_markers, diagnose_html, distill_signatures,
    labeled_corpus_summary, labeled_examples_for_marker,
    load_labeled_corpus, load_patterns,
)

SLOPPY_HTML = """
<html><head><style>
.hero { background: linear-gradient(135deg, #7c3aed, #a855f7); font-family: Inter, sans-serif; }
</style></head><body>
<section class="hero">
<span>✨ Introducing SlopAI 2.0</span>
<h1>Unlock the power of AI</h1>
<p>Delve into the future — our cutting-edge platform will revolutionize your workflow — seamlessly.</p>
<button>Get Started</button><button>Learn More</button>
</section>
<p>Trusted by the world's best teams</p>
<ul>
<li>✅ Fast</li><li>🚀 Powerful</li><li>✨ Magical</li>
</ul>
<section><h2>What users say</h2><p>★★★★★ "Game changer!" — Sarah</p></section>
<p>Powered by AI</p>
<p>Comment 'GUIDE' and I'll send you the full list. Save this post — 7 free videos, hidden gem tools, instantly better.</p>
<div class="pricing"><span>Most Popular</span><p>$29/mo</p><p>$99/mo</p></div>
<p>Join 10,000+ happy teams. 10x faster!</p>
</body></html>
"""

HUMAN_HTML = """
<html><head><style>body { font-family: "General Sans", sans-serif; }</style></head>
<body>
<h1>SlopGate verifies bug reports against your code</h1>
<p>Median 4.2 seconds per report, measured on 312 runs in December 2026.</p>
<img src="/screenshot-evidence.png" alt="Evidence checklist for a killed report">
<button>Try the demo repo</button>
</body></html>
"""


def test_seed_markers_cover_required_list():
    ids = {m["id"] for m in MARKERS}
    for required in ("purple-gradient", "overused-fonts", "emoji-bullets",
                     "delve-emdash-copy", "identical-hero",
                     "fake-testimonials", "ai-subtext-boxes"):
        assert required in ids


def test_every_marker_has_why_and_alternative():
    for m in MARKERS:
        assert m["what"] and m["why_slop"] and m["human_alternative"]
        assert m["weight"] >= 1


def test_detect_purple_gradient():
    hits = detect_markers(SLOPPY_HTML)
    assert "purple-gradient" in hits


def test_detect_overused_fonts():
    assert "overused-fonts" in detect_markers(SLOPPY_HTML)


def test_detect_emoji_bullets():
    assert "emoji-bullets" in detect_markers(SLOPPY_HTML)


def test_detect_delve_emdash():
    assert "delve-emdash-copy" in detect_markers(SLOPPY_HTML)


def test_detect_identical_hero():
    assert "identical-hero" in detect_markers(SLOPPY_HTML)


def test_detect_testimonials_and_pricing_and_stats():
    hits = detect_markers(SLOPPY_HTML)
    assert "fake-testimonials" in hits
    assert "cookie-pricing" in hits
    assert "vague-stats" in hits


def test_detect_ai_subtext():
    assert "ai-subtext-boxes" in detect_markers(SLOPPY_HTML)


def test_detect_mined_copy_markers():
    hits = detect_markers(SLOPPY_HTML)
    for marker in ("comment-bait-cta", "engagement-bait-closer",
                   "listicle-hook", "hype-superlative", "emoji-opener"):
        assert marker in hits, f"{marker} not detected in sloppy fixture"


def test_detect_mined_design_markers():
    hits = detect_markers(SLOPPY_HTML)
    # centred-template needs hero + testimonial + cards; the fixture has
    # hero + testimonial but no bento grid, so it must NOT fire here.
    assert "centred-template" not in hits
    html = SLOPPY_HTML.replace(
        "</body>",
        "<div class='grid grid-cols-3'>"
        "<div class='rounded-2xl'>✓ a</div><div class='rounded-2xl'>✓ b</div>"
        "<div class='rounded-2xl'>✓ c</div><div class='rounded-2xl'>✓ d</div>"
        "<div class='rounded-2xl'>✓ e</div><div class='rounded-2xl'>✓ f</div>"
        "</div><p>✓ one ✓ two ✓ three ✓ four ✓ five ✓ six</p></body>")
    hits2 = detect_markers(html)
    assert "bento-grid" in hits2
    assert "three-col-checkmarks" in hits2
    assert "identical-card-grids" in hits2
    assert "centred-template" in hits2


def test_sparkle_logo_and_ai_headline():
    html = ("<header>✨ SlopAI</header>"
            "<h1>AI-powered everything for modern teams</h1>")
    hits = detect_markers(html)
    assert "sparkle-logo" in hits
    assert "ai-powered-headline" in hits


def test_merged_patterns_carry_mined_counts():
    patterns = load_patterns()
    by_id = {s["marker_id"]: s for s in patterns["signatures"]}
    assert by_id["comment-bait-cta"]["examples_seen_in"] >= 13
    assert by_id["engagement-bait-closer"]["examples_seen_in"] >= 12
    meta = patterns["metadata"]
    assert meta["examples_analysed"] >= 95
    assert meta["k_floor"] >= 2


def test_diagnose_corpus_summary_has_k_floor():
    result = diagnose_html(SLOPPY_HTML)
    corpus = result["corpus"]
    assert corpus["examples_analysed"] >= 95
    assert corpus["signatures_distilled"] >= 20
    assert corpus["k_floor"] >= 2
    assert "at least 2 independent examples" in corpus["summary"]


def test_human_page_has_few_markers():
    hits = detect_markers(HUMAN_HTML)
    assert "purple-gradient" not in hits
    assert "emoji-bullets" not in hits
    assert "delve-emdash-copy" not in hits
    assert len(hits) <= 2


def test_distill_keeps_only_recurring():
    per_example = [
        {"purple-gradient": ["x"], "overused-fonts": ["y"]},
        {"purple-gradient": ["x"]},
        {"purple-gradient": ["x"], "emoji-bullets": ["z"]},
        {"purple-gradient": ["x"]},
        {"purple-gradient": ["x"]},
        {"overused-fonts": ["y"]},
    ]
    sigs = distill_signatures(per_example, [None] * len(per_example))
    ids = {s["marker_id"] for s in sigs}
    assert "purple-gradient" in ids  # 5/6
    assert "emoji-bullets" not in ids  # 1/6, one-off dropped
    sig = next(s for s in sigs if s["marker_id"] == "purple-gradient")
    assert sig["examples_seen_in"] == 5


def test_distill_empty_corpus():
    assert distill_signatures([], []) == []


def test_diagnose_sloppy_scores_high():
    result = diagnose_html(SLOPPY_HTML)
    assert result["slop_score"] >= 50
    assert result["band"] in ("reads as slop", "heavy slop")
    assert result["markers_found"] >= 5


def test_diagnose_human_scores_low():
    result = diagnose_html(HUMAN_HTML)
    assert result["slop_score"] < 25
    assert result["band"] == "mostly human"


# Judge C6: an empty page must not read "mostly human", and a page
# stuffed with a handful of strong markers must read as slop. The
# D1 fixture below is reconstructed from the judge's test-report
# description (purple gradient, rocket opener, "Comment 'LINKS'",
# "Save this now! Follow for more", "instantly", "10,000+ happy
# customers") — the exact probe HTML was not saved in the raw JSON,
# so the test asserts the band and the finding count, not the exact
# score the judge measured (34, pre-v2-merge denominator).
D1_RECONSTRUCTED_HTML = """
<html><head><title>Acme — AI-powered productivity</title></head>
<body style="background:linear-gradient(135deg,#7c3aed,#a855f7)">
<h1>🚀 The AI-powered platform for modern teams</h1>
<p>Comment 'LINKS' below and we'll DM you the list instantly.</p>
<p>Save this now! Follow for more.</p>
<p>Trusted by 10,000+ happy customers.</p>
</body></html>
"""


def test_diagnose_empty_html_is_nothing_to_diagnose():
    for html in ("", "   ", "<html><head></head><body></body></html>",
                 "<html><body><!-- only a comment --></body></html>"):
        result = diagnose_html(html)
        assert result["diagnosable"] is False
        assert result["band"] == "nothing to diagnose"
        assert result["slop_score"] == 0
        assert result["findings"] == []
        assert "Nothing to diagnose" in result["corpus"]["summary"]


def test_diagnose_judge_d1_fixture_reads_as_slop():
    result = diagnose_html(D1_RECONSTRUCTED_HTML)
    assert result["diagnosable"] is True
    assert result["markers_found"] >= 5
    assert result["band"] == "reads as slop"


def test_diagnose_single_tell_is_not_slop():
    # One tell on its own is fine (antislop: slop is tells in a
    # cluster). A lone purple gradient must not read as slop.
    html = ('<html><body style="background:linear-gradient(135deg,'
            '#7c3aed,#a855f7)"><h1>Our pricing</h1><p>Plans start at '
            "£9 a month. Cancel anytime.</p></body></html>")
    result = diagnose_html(html)
    assert result["band"] in ("mostly human", "some slop markers")
    assert result["band"] != "reads as slop"


def test_diagnose_finding_cites_recurrence():
    result = diagnose_html(SLOPPY_HTML)
    for finding in result["findings"]:
        assert "recurrence" in finding
        assert "why_slop" in finding and "fix" in finding
        assert finding["evidence"]


def test_diagnose_includes_corpus_summary():
    result = diagnose_html(SLOPPY_HTML)
    summary = result["corpus"]["summary"]
    assert "examples analysed" in summary
    assert "recurring patterns distilled" in summary
    assert isinstance(result["corpus"]["examples_analysed"], int)


def test_load_patterns_seed_shape():
    patterns = load_patterns()
    assert "metadata" in patterns and "signatures" in patterns
    assert len(patterns["signatures"]) >= 10


V2_SLOPPY_HTML = """
<html><body>
<article>
<h1>Can lemon cure skin allergy?</h1>
<p>As an AI language model, I cannot predict whether lemon cures
skin allergy. Sorry, I am an AI language model and I cannot rewrite
the given title.</p>
</article>
<section>
<h2>Join 18M+ users</h2>
<p>Trusted by 1M+ users. Save -$4,109 today.</p>
<p>180+</p>
<p>"Amazing tool!" — John Doe. "Changed my life!" — Tali Tester.</p>
<h2>Smarter. Simpler. Stronger.</h2>
<h3>Faster. Better. Bolder.</h3>
<h2>Line Graph Maker</h2><h2>Pie Chart Maker</h2><h2>Donut Chart Maker</h2>
<p>Built for Freelancers, Agencies, Your Platform.</p>
<h3>Built for teams that ship with</h3>
</section>
</body></html>
"""


def test_v2_patterns_merged_not_blended():
    """v2 (29 sites / 9 patterns) merges into the diagnosis path, but
    the two same-day samples are never silently added: each signature
    keeps its own corpus_n, and the metadata states both samples."""
    patterns = load_patterns()
    by_id = {s["marker_id"]: s for s in patterns["signatures"]}
    assert len(patterns["signatures"]) == 32
    assert by_id["chatbot-leftover"]["corpus_n"] == 29
    assert by_id["chatbot-leftover"]["corpus"] == "v2"
    assert by_id["comment-bait-cta"]["corpus_n"] == 117
    assert by_id["comment-bait-cta"]["corpus"] == "v1"
    meta = patterns["metadata"]
    assert meta["signatures_distilled"] == 32
    assert meta["examples_analysed"] == 146
    assert [s["label"] for s in meta["samples"]] == ["v1", "v2"]
    assert [s["examples_analysed"] for s in meta["samples"]] == [117, 29]
    # No marker counted twice.
    ids = [s["marker_id"] for s in patterns["signatures"]]
    assert len(ids) == len(set(ids))


def test_v2_detectors_fire():
    hits = detect_markers(V2_SLOPPY_HTML)
    for marker in ("chatbot-leftover", "self-contradicting-copy",
                   "unitless-stats", "no-product-shown",
                   "placeholder-testimonial", "unresolved-sentence",
                   "catch-all-persona", "triple-slogan-headings",
                   "seo-scaffolded-page"):
        assert marker in hits, f"v2 marker {marker} not detected"


def test_v2_detectors_do_not_fire_on_human_page():
    hits = detect_markers(HUMAN_HTML)
    for marker in ("chatbot-leftover", "self-contradicting-copy",
                   "unitless-stats", "no-product-shown",
                   "placeholder-testimonial", "unresolved-sentence",
                   "catch-all-persona", "triple-slogan-headings",
                   "seo-scaffolded-page"):
        assert marker not in hits, f"v2 marker {marker} false positive"


def test_diagnose_cites_each_patterns_own_sample():
    result = diagnose_html(V2_SLOPPY_HTML)
    by_id = {f["marker_id"]: f for f in result["findings"]}
    v2_finding = by_id["chatbot-leftover"]
    assert v2_finding["recurrence"]["examples_seen_in"] == 4
    assert v2_finding["recurrence"]["examples_analysed"] == 29
    assert v2_finding["recurrence"]["statement"] == \
        "seen in 4 of 29 analysed examples"
    assert result["markers_checked"] == 32
    assert "two same-day samples" in result["corpus"]["summary"]
    assert "117 (v1) + 29 (v2)" in result["corpus"]["summary"]


def test_diagnose_v1_finding_still_cites_117():
    result = diagnose_html(SLOPPY_HTML)
    by_id = {f["marker_id"]: f for f in result["findings"]}
    assert by_id["comment-bait-cta"]["recurrence"]["examples_analysed"] == 117
    assert by_id["comment-bait-cta"]["recurrence"]["statement"] == \
        "seen in 13 of 117 analysed examples"


# --- Labeled corpus wiring (backend/data/slop-corpus-labeled.json) --------
# 47 items (31 slop / 16 real), every item with verbatim quoted evidence,
# checked 2 Dec 2026. The corpus re-labels sources that overlap v1/v2
# by design — its counts are never added to the 146 analysed examples.

def test_labeled_corpus_loads_true_counts():
    labeled = load_labeled_corpus()
    assert labeled is not None, "labeled corpus file has not landed"
    items = labeled["items"]
    assert len(items) == 47
    assert sum(1 for i in items if i["label"] == "slop") == 31
    assert sum(1 for i in items if i["label"] == "real") == 16
    counts = labeled["metadata"]["counts"]
    assert counts["items_labeled"] == 47
    assert counts["candidates_examined"] == 70
    assert counts["excluded"] == 23
    # Every item carries at least one verbatim quote with a check date.
    for item in items:
        assert item["evidence"], item["id"]
        assert all(e.get("quote") and e.get("checked") for e in item["evidence"]), item["id"]


def test_labeled_examples_for_marker_are_dated():
    labeled = load_labeled_corpus()
    examples = labeled_examples_for_marker(labeled, "chatbot-leftover")
    assert len(examples) >= 1
    assert all(e["checked"] == "2026-12-02" for e in examples)
    assert all(e["url"] for e in examples)
    # A marker no labeled item exhibits returns an empty list, not an error.
    assert labeled_examples_for_marker(labeled, "purple-gradient") == []


def test_diagnose_carries_labeled_corpus_block():
    result = diagnose_html(V2_SLOPPY_HTML)
    block = result["labeled_corpus"]
    assert block is not None
    assert block["items"] == 47 and block["slop"] == 31 and block["real"] == 16
    assert "do NOT add 47 to 146" in block["note"]
    by_id = {f["marker_id"]: f for f in result["findings"]}
    leftover = by_id["chatbot-leftover"]
    assert len(leftover["labeled_examples"]) >= 1
    assert leftover["labeled_examples"][0]["checked"] == "2026-12-02"
    assert "Labeled corpus: 47 items" in result["corpus"]["summary"]


def test_labeled_corpus_absent_is_not_an_error(tmp_path):
    assert load_labeled_corpus(tmp_path / "does-not-exist.json") is None
    assert labeled_corpus_summary(None) is None
    assert labeled_examples_for_marker(None, "chatbot-leftover") == []
    result = diagnose_html(V2_SLOPPY_HTML, labeled=None, _load_labeled=False)
    assert result["labeled_corpus"] is None
    assert result["markers_found"] >= 1  # diagnosis still works without it


# --- Remediation (docs/REMEDIATION.md) ------------------------------------
REMEDIATE_HTML = """
<html><head><style>.hero{background:linear-gradient(135deg,#7c3aed,#a855f7);}</style></head><body>
<h1>🚀 Unlock the secret AI tool instantly!</h1>
<p>As an AI language model, I cannot predict whether this works. Sorry, I am an AI language model.</p>
<p>"Amazing tool!" — John Doe. "Changed my life!" — Tali Tester.</p>
<p>Comment 'LINKS' and I'll send you the list. Save this now! Follow for more.</p>
<p>10,000+ happy customers. Delve into effortless productivity.</p>
</body></html>
"""


def test_remediate_removes_automated_markers_only():
    from slopgate.slop import remediate_html
    r = remediate_html(REMEDIATE_HTML)
    assert r["before"]["slop_score"] == 34
    assert r["before"]["band"] == "reads as slop"
    assert r["after"]["slop_score"] == 15
    assert r["after"]["band"] == "some slop markers"
    assert r["after"]["markers_found"] == 4
    assert r["skipped"] == []
    changed = {c["marker_id"] for c in r["changes"]}
    assert changed == {"chatbot-leftover", "placeholder-testimonial",
                       "comment-bait-cta", "engagement-bait-closer",
                       "emoji-opener"}
    assert "John Doe" not in r["html"] and "Tali Tester" not in r["html"]
    assert "As an AI language model" not in r["html"]
    assert "Comment 'LINKS'" not in r["html"]
    # The guidance markers are reported as still needing a human.
    still = {s["marker_id"] for s in r["still_needs_human"]}
    assert still == {"hype-superlative", "purple-gradient",
                     "delve-emdash-copy", "no-product-shown"}
    assert all(s["remediation"] == "guidance" for s in r["still_needs_human"])


def test_remediate_keeps_real_content_sharing_a_line():
    from slopgate.slop import remediate_html
    html = ("<html><body><p>Our tool exports CSV reports daily. "
            "Comment 'LINKS' and I'll send you the list.</p></body></html>")
    r = remediate_html(html)
    assert "Our tool exports CSV reports daily." in r["html"]
    assert "Comment 'LINKS'" not in r["html"]


def test_remediate_human_page_and_empty_are_noops():
    from slopgate.slop import remediate_html
    r = remediate_html(HUMAN_HTML)
    assert r["changes"] == [] and r["html"] == HUMAN_HTML
    assert r["before"]["slop_score"] == 0
    r2 = remediate_html("")
    assert r2["changes"] == [] and r2["html"] == ""


def test_diagnose_finding_carries_root_cause_and_remediation():
    result = diagnose_html(REMEDIATE_HTML)
    by_id = {f["marker_id"]: f for f in result["findings"]}
    leftover = by_id["chatbot-leftover"]
    assert "human read" in leftover["root_cause"]
    assert leftover["remediation"]["kind"] == "automated"
    gradient = by_id["purple-gradient"]
    assert "brand colour" in gradient["root_cause"]
    assert gradient["remediation"]["kind"] == "guidance"
