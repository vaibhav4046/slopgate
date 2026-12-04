"""Dedup Agent tests — TF-IDF cosine fallback, no DB, no API key."""
import json
from pathlib import Path

from slopgate.dedup import (
    DedupAgent, cosine_similarity, seed_adversarial_reports,
    tfidf_similarity,
)
from slopgate.parser import parse_report

A = ("Crash in divide() on zero divisor. In src/calc.py the divide "
     "function raises ZeroDivisionError when called as divide(10, 0).")
A_DUP = ("divide() crashes on zero divisor. src/calc.py divide raises "
         "ZeroDivisionError for divide(10, 0).")
B = ("Login page CSS is misaligned on mobile Safari. The submit button "
     "overlaps the footer on small screens.")


def test_identical_texts_similarity_one():
    assert tfidf_similarity(A, A) == 1.0


def test_near_duplicate_high_similarity():
    assert tfidf_similarity(A, A_DUP) > 0.55


def test_unrelated_texts_low_similarity():
    assert tfidf_similarity(A, B) < 0.55


def test_empty_text_zero():
    assert tfidf_similarity("", A) == 0.0


def test_cosine_empty_vectors():
    assert cosine_similarity({}, {"a": 1.0}) == 0.0


def test_find_duplicates_returns_match():
    d = DedupAgent()
    d.add("r1", "divide crash", A)
    matches = d.find_duplicates("divide crash", A_DUP)
    assert len(matches) == 1
    assert matches[0].report_id == "r1"
    assert matches[0].similarity >= 0.55


def test_find_duplicates_ignores_unrelated():
    d = DedupAgent()
    d.add("r1", "divide crash", A)
    assert d.find_duplicates("css bug", B) == []


def test_find_duplicates_excludes_self():
    d = DedupAgent()
    d.add("r1", "divide crash", A)
    assert d.find_duplicates("divide crash", A, exclude_id="r1") == []


def test_find_duplicates_sorted_best_first():
    d = DedupAgent()
    d.add("r1", "divide crash", A)
    d.add("r2", "divide crash again", A_DUP)
    matches = d.find_duplicates("divide crash", A)
    assert matches[0].similarity >= matches[-1].similarity


def test_add_replaces_same_id():
    d = DedupAgent()
    d.add("r1", "t", A)
    d.add("r1", "t", B)
    assert d.count() == 1


def test_custom_threshold():
    d = DedupAgent(threshold=0.99)
    d.add("r1", "divide crash", A)
    assert d.find_duplicates("divide crash", A_DUP) == []


def test_pgvector_unavailable_without_database_url(monkeypatch):
    import os
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert DedupAgent.pgvector_available() is False


def test_pgvector_raises_without_database_url():
    import os
    os.environ.pop("DATABASE_URL", None)
    d = DedupAgent()
    with __import__("pytest").raises(RuntimeError):
        d.find_duplicates_pgvector([0.1] * 4)


# -- seeded entries (broker startup pre-seed) ---------------------------
# A seeded CONFIRMED original anchors a duplicate only for a reworded
# resubmission of the SAME PoC. Prose similarity alone must not flip
# the fixture's own near-variants (float / negative inputs are
# distinct real reports, and the verbatim original is the original,
# not its duplicate).

_SEED_ORIGINAL = """# Crash in divide() on zero divisor

In `py_buggy/calc.py`, the function `divide` crashes when called as `divide(10, 0)`.

```python
from py_buggy.calc import divide
print(divide(10, 0))
```

Severity: high
"""

_SEED_ORIGINAL_POC = ("from py_buggy.calc import divide\n"
                      "print(divide(10, 0))")

_SEED_REWORD = """# ZeroDivisionError in divide function

The `divide` function in `py_buggy/calc.py` crashes with ZeroDivisionError when the divisor is zero, e.g. `divide(10, 0)`.

```python
from py_buggy.calc import divide
print(divide(10, 0))
```

Severity: high
"""

_SEED_VARIANT = """# divide() crashes on float zero divisor

In `py_buggy/calc.py`, `divide` raises ZeroDivisionError for `divide(7.5, 0.0)`.

```python
from py_buggy.calc import divide
print(divide(7.5, 0.0))
```

Severity: medium
"""


def _seeded_agent():
    d = DedupAgent()
    d.add("orig", "Crash in divide() on zero divisor", _SEED_ORIGINAL,
          verdict="CONFIRMED", seeded=True, poc=_SEED_ORIGINAL_POC)
    return d


def test_seeded_original_matches_reworded_same_poc():
    d = _seeded_agent()
    parsed = parse_report(_SEED_REWORD)
    matches = d.find_duplicates(parsed.title, _SEED_REWORD,
                                poc=parsed.poc_code)
    assert len(matches) == 1
    assert matches[0].report_id == "orig"
    assert matches[0].verdict == "CONFIRMED"
    assert matches[0].similarity >= 0.55


def test_seeded_original_ignores_verbatim_original():
    d = _seeded_agent()
    parsed = parse_report(_SEED_ORIGINAL)
    assert d.find_duplicates(parsed.title, _SEED_ORIGINAL,
                             poc=parsed.poc_code) == []


def test_seeded_original_ignores_different_poc_variant():
    d = _seeded_agent()
    parsed = parse_report(_SEED_VARIANT)
    assert d.find_duplicates(parsed.title, _SEED_VARIANT,
                             poc=parsed.poc_code) == []


def test_seeded_entry_needs_poc_to_match():
    # Prose alone (no PoC supplied) can never anchor on a seeded
    # entry: the fixture set's distinct variants score 0.77 on prose.
    d = _seeded_agent()
    parsed = parse_report(_SEED_REWORD)
    assert d.find_duplicates(parsed.title, _SEED_REWORD) == []


def test_seeded_non_confirmed_entry_never_matches():
    d = DedupAgent()
    d.add("hall", "Crash in verify_token_v2()", _SEED_REWORD,
          verdict="HALLUCINATED", seeded=True, poc=_SEED_ORIGINAL_POC)
    parsed = parse_report(_SEED_REWORD)
    assert d.find_duplicates(parsed.title, _SEED_REWORD,
                             poc=parsed.poc_code) == []


def test_live_entries_still_match_on_prose_alone():
    # The seeded guards must not change live (non-seeded) behaviour
    # for reports with no PoC: a report submitted twice in one
    # session is still a duplicate.
    d = DedupAgent()
    d.add("r1", "divide crash", A)
    assert d.find_duplicates("divide crash", A_DUP)


def test_live_entry_matches_reworded_same_poc():
    d = DedupAgent()
    d.add("r1", "Crash in divide() on zero divisor", _SEED_ORIGINAL,
          verdict="CONFIRMED", poc=_SEED_ORIGINAL_POC)
    parsed = parse_report(_SEED_REWORD)
    matches = d.find_duplicates(parsed.title, _SEED_REWORD,
                                poc=parsed.poc_code)
    assert len(matches) == 1 and matches[0].report_id == "r1"


def test_live_entry_matches_verbatim_resubmission():
    d = DedupAgent()
    d.add("r1", "Crash in divide() on zero divisor", _SEED_ORIGINAL,
          verdict="CONFIRMED", poc=_SEED_ORIGINAL_POC)
    parsed = parse_report(_SEED_ORIGINAL)
    matches = d.find_duplicates(parsed.title, _SEED_ORIGINAL,
                                poc=parsed.poc_code)
    assert len(matches) == 1 and matches[0].report_id == "r1"


def test_live_entry_ignores_different_poc_variant():
    # The float-zero variant is a distinct real report, not a
    # duplicate of the plain divide() original — even though its
    # prose scores 0.77 against it.
    d = DedupAgent()
    d.add("r1", "Crash in divide() on zero divisor", _SEED_ORIGINAL,
          verdict="CONFIRMED", poc=_SEED_ORIGINAL_POC)
    parsed = parse_report(_SEED_VARIANT)
    assert d.find_duplicates(parsed.title, _SEED_VARIANT,
                             poc=parsed.poc_code) == []


def test_live_entry_without_poc_falls_back_to_prose():
    d = DedupAgent()
    d.add("r1", "divide crash", A)  # no PoC stored
    parsed = parse_report(_SEED_REWORD)
    assert d.find_duplicates(parsed.title, _SEED_REWORD,
                             poc=parsed.poc_code)


def test_seed_adversarial_reports_loads_twelve():
    d = DedupAgent()
    assert seed_adversarial_reports(d) == 12
    assert d.count() == 12
    assert seed_adversarial_reports(d) == 0  # once only, idempotent
    assert d.count() == 12


def _seeded_fixture_agent():
    d = DedupAgent()
    assert seed_adversarial_reports(d) == 12
    cases = json.loads(
        (Path(__file__).parent / "adversarial_cases.json").read_text()
    )["cases"]
    return d, {c["id"]: c for c in cases}


def test_seeded_fixtures_duplicates_match_their_originals():
    d, by_id = _seeded_fixture_agent()
    for dup_id, orig_id in (("dup-py-divide", "real-py-divide"),
                            ("dup-ts-firstupper", "real-ts-firstupper")):
        case = by_id[dup_id]
        parsed = parse_report(case["report_text"])
        matches = d.find_duplicates(parsed.title, case["report_text"],
                                    poc=parsed.poc_code)
        assert matches, dup_id
        assert matches[0].report_id == orig_id
        assert matches[0].verdict == "CONFIRMED"
        assert matches[0].similarity >= 0.55


def test_seeded_fixtures_other_reports_do_not_match():
    # Hallucinated cases are excluded here: they never reach dedup in
    # the pipeline (HALLUCINATED is terminal on evidence), so the
    # dedup layer makes no claim about them.
    d, by_id = _seeded_fixture_agent()
    for case_id in ("real-py-divide", "real-ts-firstupper",
                    "real-py-divide-float", "real-py-divide-negative",
                    "unrep-py-divide-nopoc", "unrep-py-divide-wrong-poc"):
        case = by_id[case_id]
        parsed = parse_report(case["report_text"])
        assert d.find_duplicates(parsed.title, case["report_text"],
                                 poc=parsed.poc_code) == [], case_id


def test_full_paraphrase_with_the_same_poc_is_a_duplicate_of_a_confirmed_report():
    # found by a real Claude session: prose similarity alone scored a paraphrase under the threshold
    from slopgate.dedup import DedupAgent
    from slopgate.judge import decide_label
    from slopgate.models import VerdictLabel

    poc = "from py_buggy.calc import divide\ndivide(1, 0)"
    agent = DedupAgent()
    agent.add("orig", "Crash in divide() on zero divisor",
              "The divide() function in py_buggy/calc.py crashes with ZeroDivisionError when the divisor is zero.",
              "CONFIRMED", poc=poc)
    reword = "Passing 0 as the second argument makes the calculator helper blow up; nothing guards the denominator."
    hits = agent.find_duplicates("Unhandled exception in calculator", reword, poc=poc)
    assert hits and hits[0].same_poc and hits[0].similarity < agent.threshold
    assert decide_label(None, None, hits) == VerdictLabel.DUPLICATE
    assert agent.find_duplicates("Other", reword, poc="from py_buggy.calc import divide\ndivide(1.0, 0.0)") == []
    assert agent.find_duplicates("Other", reword, poc="x()") == []
