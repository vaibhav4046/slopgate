"""Parser Agent tests — regex extraction, no network, no API key."""
from slopgate.parser import parse_report

REAL = """# Crash in divide() on zero divisor

In `src/calc.py`, the function `divide` crashes when called as
`divide(10, 0)`.

Steps:
1. Call divide(10, 0)
2. Observe ZeroDivisionError

Version 1.2.3, commit 25092aac068db03cb45bc7df8645ac7b4db5bbe6.

```python
from py_buggy.calc import divide
print(divide(10, 0))
```

Severity: high
"""


def test_title_first_nonempty_line():
    assert parse_report(REAL).title.startswith("Crash in divide")


def test_files_extracted():
    assert "src/calc.py" in parse_report(REAL).files


def test_functions_extracted():
    parsed = parse_report(REAL)
    assert "divide" in parsed.functions


def test_commit_extracted():
    assert parse_report(REAL).commit == "25092aac068db03cb45bc7df8645ac7b4db5bbe6"


def test_version_extracted():
    assert parse_report(REAL).version == "1.2.3"


def test_severity_extracted():
    assert parse_report(REAL).severity == "high"


def test_steps_extracted():
    parsed = parse_report(REAL)
    assert len(parsed.steps) == 2
    assert "divide(10, 0)" in parsed.steps[0]


def test_poc_code_and_language():
    parsed = parse_report(REAL)
    assert parsed.poc_code is not None
    assert "divide(10, 0)" in parsed.poc_code
    assert parsed.poc_language == "python"


def test_empty_report_parses_to_empty():
    parsed = parse_report("")
    assert parsed.files == [] and parsed.functions == []
    assert parsed.poc_code is None and parsed.commit is None


def test_typescript_function_extracted():
    text = "In src/index.ts, `firstUpper` throws on empty arrays. function firstUpper(items) {}"
    parsed = parse_report(text)
    assert "firstUpper" in parsed.functions
    assert "src/index.ts" in parsed.files


def test_severity_variants():
    assert parse_report("Severity: CRITICAL").severity == "critical"
    assert parse_report("this is a moderate issue").severity == "medium"
    assert parse_report("no severity here").severity is None


def test_claims_built_from_parsed():
    parsed = parse_report(REAL)
    claims = parsed.claims()
    kinds = [c.kind for c in claims]
    assert "file" in kinds and "function" in kinds and "commit" in kinds


def test_javascript_poc_language():
    text = "```javascript\nconsole.log('hi');\n```"
    parsed = parse_report(text)
    assert parsed.poc_language == "javascript"
    assert "console.log" in parsed.poc_code


def test_backticked_names_not_files():
    parsed = parse_report("The `divide` function in `src/calc.py` is broken.")
    assert "divide" in parsed.functions
    assert "src/calc.py" in parsed.files


# --- Regression tests for the MCP integration finding (parser
# over-extraction): PoC-internal names must never become claims. --------

MCP_STYLE_REPORT = """# Crash in divide() on zero divisor

In `py_buggy/calc.py`, the function `divide` crashes when called as
`divide(10, 0)`.

```python
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from py_buggy.calc import divide
try:
    print(divide(10, 0))
except ZeroDivisionError:
    raise SystemExit(1)
```

Severity: high
"""


def test_poc_internals_never_become_claims():
    parsed = parse_report(MCP_STYLE_REPORT)
    for helper in ("Path", "resolve", "SystemExit", "read_text",
                   "insert", "parent"):
        assert helper not in parsed.functions, helper
        assert helper not in [c.value for c in parsed.claims()], helper


def test_title_word_in_not_a_function():
    parsed = parse_report("# Crash in divide() on zero divisor\n\nBody text.")
    assert "in" not in parsed.functions
    assert "in" not in [c.value for c in parsed.claims()]


def test_mentioned_only_call_sites_are_not_claims():
    text = ("In `py_buggy/calc.py`, the function `divide` is broken.\n"
            "Somewhere else, frobnicate(1) was also seen in logs.\n")
    parsed = parse_report(text)
    assert "divide" in parsed.functions
    assert "frobnicate" in parsed.mentioned_functions
    assert "frobnicate" not in [c.value for c in parsed.claims()]


def test_real_divide_report_still_yields_divide_claim():
    parsed = parse_report(MCP_STYLE_REPORT)
    assert "divide" in parsed.functions
    assert "py_buggy/calc.py" in parsed.files
    claim_values = [(c.kind, c.value) for c in parsed.claims()]
    assert ("function", "divide") in claim_values
    assert ("file", "py_buggy/calc.py") in claim_values


def test_file_paths_inside_poc_are_not_claims():
    text = ("The bug is real.\n\n```python\n"
            "import json\n"
            "open('src/secret.py').read()\n```\n")
    parsed = parse_report(text)
    assert "src/secret.py" not in parsed.files


def test_claimed_exception_extracted():
    assert parse_report(REAL).claimed_exception == "ZeroDivisionError"


def test_claimed_exception_none_when_not_named():
    assert parse_report("# divide is slow\n\nIn `src/calc.py`, divide is slow.\n").claimed_exception is None


def test_blank_lines_and_repeated_defs_parse_in_linear_time():
    import time
    start = time.monotonic()
    parse_report("\n" * 50_000)
    parse_report("def " * 12_500)
    assert time.monotonic() - start < 3  # was 26 s and 7 s
