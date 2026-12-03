"""Fixer Agent tests — the guard must preserve the error contract.

Regression tests for the demo-video finding: the old guard returned
float('inf') for a zero divisor, silently changing divide()'s behaviour
instead of raising. Guards now RAISE ValueError("division by zero") and
the regression test asserts the raise (pytest.raises), not a clean exit.
"""
from pathlib import Path

import pytest

from slopgate.fixer import FixerAgent, _attempt_repair, _build_regression_test

REPO_FILES = {
    "py_buggy/__init__.py": "",
    "py_buggy/calc.py": (
        '"""Calc."""\n\n\n'
        "def divide(a, b):\n    return a / b\n\n\n"
        "def first(items):\n    return items[0]\n\n\n"
        "def lookup(mapping, key):\n    return mapping[key]\n"),
    "tests/__init__.py": "",
    "tests/test_calc.py": (
        "from py_buggy.calc import divide\n\n\n"
        "def test_divide_normal():\n    assert divide(10, 2) == 5\n"),
}


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "repo"
    for rel, content in REPO_FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    return root


DIVIDE_POC = "from py_buggy.calc import divide\nprint(divide(10, 0))\n"
DIVIDE_STDERR = ("Traceback (most recent call last):\n"
                 '  File "poc.py", line 2, in <module>\n'
                 "    print(divide(10, 0))\n"
                 '  File "repo/py_buggy/calc.py", line 5, in divide\n'
                 "    return a / b\n"
                 "ZeroDivisionError: division by zero\n")


def test_zero_division_guard_raises_value_error():
    src = "def divide(a, b):\n    return a / b\n"
    patched = _attempt_repair(src, "ZeroDivisionError", 2)
    assert patched is not None
    assert "raise ValueError" in patched
    # Never a silent sentinel: the behaviour change is the bug.
    assert "float('inf')" not in patched
    assert "float(\"inf\")" not in patched
    ns: dict = {}
    exec(patched, ns)
    with pytest.raises(ValueError):
        ns["divide"](10, 0)
    with pytest.raises(ValueError):
        ns["divide"](-3, 0)
    assert ns["divide"](10, 2) == 5


def test_index_guard_returns_none():
    src = "def first(items):\n    return items[0]\n"
    patched = _attempt_repair(src, "IndexError", 2)
    assert patched is not None and "return None" in patched
    ns: dict = {}
    exec(patched, ns)
    assert ns["first"]([]) is None
    assert ns["first"](["a"]) == "a"


def test_key_guard_returns_none():
    src = "def lookup(mapping, key):\n    return mapping[key]\n"
    patched = _attempt_repair(src, "KeyError", 2)
    assert patched is not None and "return None" in patched


def test_unrepairable_exception_returns_none():
    src = "def boom():\n    raise RuntimeError('x')\n"
    assert _attempt_repair(src, "RuntimeError", 2) is None


def test_fixer_guard_raises_value_error(repo):
    fix = FixerAgent().propose_fix(repo, DIVIDE_POC, "", DIVIDE_STDERR,
                                   function_name="divide",
                                   file_hint="py_buggy/calc.py")
    assert fix.attempted
    assert fix.patch is not None, f"note: {fix.note}"
    assert fix.patch_applied
    assert fix.tests_passed is True
    assert "raise ValueError" in fix.patch
    assert "float('inf')" not in fix.patch


def test_zero_division_patch_never_returns_sentinel(repo):
    """The patch must raise rather than return a sentinel value."""
    fix = FixerAgent().propose_fix(repo, DIVIDE_POC, "", DIVIDE_STDERR,
                                   function_name="divide",
                                   file_hint="py_buggy/calc.py")
    assert fix.patch is not None
    assert "float('inf')" not in fix.patch
    assert "float('-inf')" not in fix.patch
    assert "return float" not in fix.patch


def test_regression_test_asserts_the_raise(repo):
    """For a zero divisor the regression test asserts pytest.raises,
    using the PoC's own call — never a clean-exit assertion."""
    fix = FixerAgent().propose_fix(repo, DIVIDE_POC, "", DIVIDE_STDERR,
                                   function_name="divide",
                                   file_hint="py_buggy/calc.py")
    assert fix.regression_test is not None
    assert "pytest.raises(ValueError)" in fix.regression_test
    assert "divide(10, 0)" in fix.regression_test


def test_regression_test_fallback_sets_pythonpath():
    """When the PoC's call cannot be extracted (attribute call), the
    fallback test runs the PoC and asserts it fails with ValueError —
    with PYTHONPATH set to the repo root, so PoCs importing repo
    modules work."""
    poc = "import py_buggy.calc as calc\nprint(calc.divide(10, 0))\n"
    test, _note = _build_regression_test(poc, "divide", "ZeroDivisionError")
    assert "PYTHONPATH" in test
    assert "ValueError" in test
    assert "returncode != 0" in test


def test_fixer_refuses_non_repairable_crash(repo):
    stderr = ("Traceback (most recent call last):\n"
              "RuntimeError: something else broke\n")
    fix = FixerAgent().propose_fix(repo, "raise RuntimeError('x')", "",
                                   stderr, function_name="divide")
    assert fix.patch is None
    assert "no safe mechanical repair" in fix.note


def test_fixer_needs_repo_path(tmp_path):
    fix = FixerAgent().propose_fix(tmp_path / "missing", DIVIDE_POC, "",
                                   DIVIDE_STDERR)
    assert fix.patch is None


def test_fixer_infers_crash_when_poc_swallows_traceback(repo):
    """MCP-style PoC: try/except ZeroDivisionError -> SystemExit(1).
    SystemExit with an int code exits silently — no traceback, no
    exception name in stderr. The fixer must infer the crash class from
    the crashing function's source and still produce a patch whose
    regression test asserts the raise (the PoC's except clause no
    longer catches it, so the test fails pre-fix and passes post-fix)."""
    poc = ("from py_buggy.calc import divide\n"
           "try:\n"
           "    print(divide(10, 0))\n"
           "except ZeroDivisionError:\n"
           "    raise SystemExit(1)\n")
    fix = FixerAgent().propose_fix(repo, poc, "", "",
                                   function_name="divide",
                                   file_hint="py_buggy/calc.py")
    assert fix.patch is not None, fix.note
    assert "raise ValueError" in fix.patch
    assert "float('inf')" not in fix.patch
    assert fix.patch_applied is True
    assert fix.tests_passed is True
    assert "inferred" in fix.note
