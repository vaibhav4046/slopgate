"""Backtick-less reports — the parser gap (2 Dec 2026).

A report that never puts file/symbol names in backticks used to yield
no claims at all — worse, "the divide function crashes" was misread as
a function called "crashes" (the word after "function"), so a REAL bug
report came back HALLUCINATED on a phantom claim. The repo-aware pass
(parse_report(..., repo_path=...), wired through run_pipeline)
validates bare mentions against the real checkout instead.

The safe direction is absolute in every test here: a real bug found
without backticks is CONFIRMED, a hallucinated claim without backticks
is HALLUCINATED (disproved, not guessed), and an ambiguous symbol is
UNCONFIRMED, never CONFIRMED on a guess.
"""
from pathlib import Path

import pytest

from slopgate.judge import JudgeAgent, ReceiptLog
from slopgate.parser import parse_report
from slopgate.pipeline import run_pipeline

from conftest import PY_BUGGY, PY_BUGGY_COMMIT

# No backticks anywhere in the prose names (the only backticks in the
# file are the PoC fence markers, which are not names).
REAL_NOBT = """Crash in the calculator

In py_buggy/calc.py the divide function crashes on a zero divisor when the divisor is zero.

```python
from py_buggy.calc import divide
print(divide(10, 0))
```

Severity: high
"""

HALL_FUNC_NOBT = """Crash in verify_token_v2

In py_buggy/calc.py the function verify_token_v2 crashes on any input.

```python
from py_buggy.calc import verify_token_v2
print(verify_token_v2("x"))
```

Severity: critical
"""

HALL_FILE_NOBT = """Auth bypass in authenticate

In src/auth.py the authenticate function accepts any password.

```python
from src.auth import authenticate
print(authenticate("admin", "wrong"))
```

Severity: critical
"""


def _judge(tmp_path):
    return JudgeAgent(receipt_log=ReceiptLog(tmp_path / "receipts.jsonl"))


# --- Parser level: backtick-less extraction ---------------------------

def test_no_backtick_real_bug_extracts_file_and_function():
    parsed = parse_report(REAL_NOBT, repo_path=PY_BUGGY)
    assert "py_buggy/calc.py" in parsed.files
    assert "divide" in parsed.functions
    assert "crashes" not in parsed.functions
    assert ("file", "py_buggy/calc.py") in [
        (c.kind, c.value) for c in parsed.claims()]
    assert ("function", "divide") in [
        (c.kind, c.value) for c in parsed.claims()]


def test_no_backtick_name_before_function_word_is_not_a_verb_claim():
    # The regression: "the divide function crashes" used to claim a
    # function called "crashes" (the word after "function").
    parsed = parse_report(
        "In py_buggy/calc.py the divide function crashes on zero.\n",
        repo_path=PY_BUGGY)
    assert parsed.functions == ["divide"]
    assert "crashes" not in parsed.functions


def test_no_backtick_path_with_line_number():
    parsed = parse_report(
        "In py_buggy/calc.py:21 the divide function crashes.\n",
        repo_path=PY_BUGGY)
    assert parsed.files == ["py_buggy/calc.py"]
    assert "divide" in parsed.functions


def test_no_backtick_quoted_and_preposition_names():
    parsed = parse_report(
        'The "divide" method crashes - the fault is at divide when the '
        "divisor is zero.\n",
        repo_path=PY_BUGGY)
    assert "divide" in parsed.functions


def test_no_backtick_bare_basename_resolves_when_unique():
    parsed = parse_report(
        "The bug is in calc.py, in the divide function.\n",
        repo_path=PY_BUGGY)
    assert parsed.files == ["py_buggy/calc.py"]
    assert "divide" in parsed.functions


def test_no_backtick_hallucinated_function_is_claimed_for_disproof():
    # Claimed literally (strong "function NAME" shape) so the evidence
    # agent can disprove it — a fake name must die as HALLUCINATED,
    # not slip through as UNCONFIRMED.
    parsed = parse_report(HALL_FUNC_NOBT, repo_path=PY_BUGGY)
    assert "verify_token_v2" in parsed.functions
    assert "py_buggy/calc.py" in parsed.files


def test_no_backtick_hallucinated_file_is_claimed_for_disproof():
    parsed = parse_report(HALL_FILE_NOBT, repo_path=PY_BUGGY)
    assert "src/auth.py" in parsed.files


def test_weak_english_shapes_never_become_claims():
    # "the server crashes", "in production", "the system fails" are
    # ordinary English, not code references. None of these words is a
    # symbol in py-buggy, so nothing may be claimed — a real report
    # written this way must never be killed as hallucinated.
    parsed = parse_report(
        "The server crashes in production every day. The system fails "
        "on startup.\n",
        repo_path=PY_BUGGY)
    assert parsed.files == []
    assert parsed.functions == []
    assert parsed.claims() == []


def test_no_repo_parse_never_claims_the_verb():
    # Without a repo the regex pass alone must still not claim a
    # function called "crashes" from "the divide function crashes".
    parsed = parse_report(
        "In py_buggy/calc.py the divide function crashes on zero.\n")
    assert "crashes" not in parsed.functions
    assert "crashes" not in [c.value for c in parsed.claims()]


# --- Ambiguity: never guess ------------------------------------------

@pytest.fixture()
def two_file_repo(tmp_path):
    """Two files defining the same symbol: 'helper' is ambiguous."""
    repo = tmp_path / "ambig"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "a.py").write_text(
        "def helper(x):\n    return x + 1\n")
    (repo / "pkg" / "b.py").write_text(
        "def helper(x):\n    return x - 1\n")
    return repo


@pytest.fixture()
def dup_path_repo(tmp_path):
    """Two files sharing the same path suffix: 'utils/calc.py' is
    ambiguous."""
    repo = tmp_path / "duppath"
    (repo / "src" / "utils").mkdir(parents=True)
    (repo / "lib" / "utils").mkdir(parents=True)
    (repo / "src" / "utils" / "calc.py").write_text(
        "def compute(x):\n    return x * 2\n")
    (repo / "lib" / "utils" / "calc.py").write_text(
        "def other(x):\n    return x\n")
    return repo


def test_ambiguous_symbol_is_not_a_claim(two_file_repo):
    parsed = parse_report(
        "The helper function returns the wrong value for negative "
        "inputs.\n\nSeverity: medium\n",
        repo_path=two_file_repo)
    assert "helper" not in parsed.functions
    assert "helper" not in [c.value for c in parsed.claims()]
    assert "helper" in parsed.ambiguous_symbols


def test_ambiguous_path_is_not_a_claim(dup_path_repo):
    parsed = parse_report(
        "In utils/calc.py the compute function returns the wrong "
        "result.\n",
        repo_path=dup_path_repo)
    assert "utils/calc.py" not in parsed.files
    assert "src/utils/calc.py" not in parsed.files
    assert "lib/utils/calc.py" not in parsed.files
    # The unambiguous symbol in the same sentence still resolves.
    assert "compute" in parsed.functions


# --- Pipeline level: end-to-end verdicts -----------------------------

def test_no_backtick_real_bug_confirmed(tmp_path):
    verdict = run_pipeline(REAL_NOBT, str(PY_BUGGY), PY_BUGGY_COMMIT,
                           judge=_judge(tmp_path))
    assert verdict.label.value == "CONFIRMED"
    assert verdict.evidence is not None
    assert {i.claim_value for i in verdict.evidence.existing} >= {
        "py_buggy/calc.py", "divide"}


def test_no_backtick_hallucinated_function(tmp_path):
    verdict = run_pipeline(HALL_FUNC_NOBT, str(PY_BUGGY), PY_BUGGY_COMMIT,
                           judge=_judge(tmp_path))
    assert verdict.label.value == "HALLUCINATED"
    assert any(i.claim_value == "verify_token_v2"
               for i in verdict.evidence.missing)


def test_no_backtick_hallucinated_file(tmp_path):
    verdict = run_pipeline(HALL_FILE_NOBT, str(PY_BUGGY), PY_BUGGY_COMMIT,
                           judge=_judge(tmp_path))
    assert verdict.label.value == "HALLUCINATED"
    assert any(i.claim_value == "src/auth.py"
               for i in verdict.evidence.missing)


def test_ambiguous_symbol_stays_unconfirmed(tmp_path, two_file_repo):
    # No PoC, and the only named symbol is ambiguous: nothing is
    # disproved (so not HALLUCINATED) and nothing is proved (so not
    # CONFIRMED) — it stays in the human queue.
    verdict = run_pipeline(
        "The helper function returns the wrong value for negative "
        "inputs.\n\nSeverity: medium\n",
        str(two_file_repo), judge=_judge(tmp_path))
    assert verdict.label.value == "UNCONFIRMED"
