"""Evidence Agent tests — 40+ cases, no network, no API key.

The Evidence Agent is the deterministic centrepiece: it must kill a
hallucinated report (fake function name) in under 5 seconds, and must
never kill a real symbol on a regex gap (UNKNOWN, not MISSING, when a
definition cannot be confirmed).
"""
import time
from pathlib import Path

import pytest

from slopgate.evidence import (
    EvidenceAgent, _c_symbols, _python_symbols, _rg_search, _ts_symbols,
    acquire_repo, build_symbol_index, repo_has_commit,
)
from slopgate.models import Claim, ClaimStatus

AGENT = EvidenceAgent()


def _claims(*specs):
    return [Claim(kind=k, value=v) for k, v in specs]


# ---------------------------------------------------------------------------
# repo acquisition
# ---------------------------------------------------------------------------

def test_acquire_local_path_returns_same_dir(sample_repo):
    repo, _ = sample_repo
    path, err = acquire_repo(str(repo), None)
    assert err is None
    assert path == repo


def test_acquire_file_url(sample_repo):
    repo, _ = sample_repo
    path, err = acquire_repo(f"file://{repo}", None)
    assert err is None
    assert path == repo


def test_acquire_missing_path_errors():
    path, err = acquire_repo("/nonexistent/repo/xyz", None)
    assert err is not None


def test_acquire_plain_tree_usable(plain_tree):
    path, err = acquire_repo(str(plain_tree), None)
    assert err is None
    assert path == plain_tree


# ---------------------------------------------------------------------------
# commit existence
# ---------------------------------------------------------------------------

def test_repo_has_commit_true(sample_repo):
    repo, commit = sample_repo
    assert repo_has_commit(repo, commit) is True


def test_repo_has_commit_short_hash(sample_repo):
    repo, commit = sample_repo
    assert repo_has_commit(repo, commit[:7]) is True


def test_repo_has_commit_false(sample_repo):
    repo, _ = sample_repo
    assert repo_has_commit(repo, "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef") is False


def test_repo_has_commit_non_git_is_none(plain_tree):
    assert repo_has_commit(plain_tree, "abc1234") is None


def test_repo_has_commit_plain_tree_inside_enclosing_repo():
    """Regression (2 Dec 2026): the seeded demo repos are plain trees
    tracked in this repo, not standalone git repos. After they were
    converted from empty gitlinks to real files, repo_has_commit
    returned None (UNKNOWN) for them and a report pinned to a fake
    commit slipped through as CONFIRMED/DUPLICATE instead of
    HALLUCINATED. A plain tree inside a git repo must be checked
    against the enclosing repo."""
    from conftest import PY_BUGGY, PY_BUGGY_COMMIT

    assert (PY_BUGGY / ".git").exists() is False  # plain tree, by design
    assert repo_has_commit(PY_BUGGY, PY_BUGGY_COMMIT) is True
    assert repo_has_commit(
        PY_BUGGY, "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef") is False


# ---------------------------------------------------------------------------
# symbol extraction
# ---------------------------------------------------------------------------

def test_python_symbols_functions(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("def foo():\n    pass\n\nasync def bar():\n    pass\n")
    syms = _python_symbols(p)
    assert syms["foo"] == 1
    assert syms["bar"] == 4


def test_python_symbols_class_and_assignment(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("class Widget:\n    pass\n\nVALUE = 42\n")
    syms = _python_symbols(p)
    assert "Widget" in syms and "VALUE" in syms


def test_python_symbols_nested_function(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("def outer():\n    def inner():\n        pass\n")
    assert "inner" in _python_symbols(p)


def test_python_symbols_syntax_error_returns_empty(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("def broken(:\n")
    assert _python_symbols(p) == {}


def test_python_symbols_missing_file_returns_empty(tmp_path):
    assert _python_symbols(tmp_path / "nope.py") == {}


def test_ts_symbols_function_and_arrow(tmp_path):
    p = tmp_path / "a.ts"
    p.write_text("export function fetchUser(id: string) {}\n"
                 "export const handler = async (req) => req;\n")
    syms = _ts_symbols(p)
    assert "fetchUser" in syms
    assert "handler" in syms


def test_ts_symbols_class_interface(tmp_path):
    p = tmp_path / "a.ts"
    p.write_text("export class Service {}\nexport interface Config {}\n")
    syms = _ts_symbols(p)
    assert "Service" in syms and "Config" in syms


def test_ts_symbols_line_numbers(tmp_path):
    p = tmp_path / "a.ts"
    p.write_text("// hi\nexport function second() {}\n")
    assert _ts_symbols(p)["second"] == 2


def test_c_symbols_function_defs(tmp_path):
    p = tmp_path / "n.c"
    p.write_text("int compute_total(int a, int b) {\n    return a + b;\n}\n")
    assert "compute_total" in _c_symbols(p)


def test_c_symbols_ignores_control_flow(tmp_path):
    p = tmp_path / "n.c"
    p.write_text("int f(int x) {\n    if (x) { return 1; }\n    return 0;\n}\n")
    syms = _c_symbols(p)
    assert "f" in syms
    assert "if" not in syms


def test_build_symbol_index_covers_all_languages(sample_repo):
    repo, _ = sample_repo
    index = build_symbol_index(repo)
    for name in ("add", "divide", "Calculator", "fetchUser", "handler",
                 "Service", "compute_total"):
        assert name in index, f"{name} missing from index"


def test_build_symbol_index_line_numbers(sample_repo):
    repo, _ = sample_repo
    index = build_symbol_index(repo)
    path, line = index["divide"]
    assert path.name == "calc.py" and line > 0


def test_build_symbol_index_skips_node_modules(tmp_path):
    (tmp_path / "node_modules" / "x").mkdir(parents=True)
    (tmp_path / "node_modules" / "x" / "y.py").write_text("def hidden():\n    pass\n")
    (tmp_path / "real.py").write_text("def visible():\n    pass\n")
    index = build_symbol_index(tmp_path)
    assert "visible" in index
    assert "hidden" not in index


def test_rg_search_finds_literal(tmp_path):
    (tmp_path / "a.py").write_text("hello world\nsecond line\n")
    hits = _rg_search(tmp_path, "second")
    assert len(hits) == 1 and hits[0][1] == 2


def test_rg_search_no_match(tmp_path):
    (tmp_path / "a.py").write_text("hello\n")
    assert _rg_search(tmp_path, "zzz-no-such-string") == []


# ---------------------------------------------------------------------------
# check(): files
# ---------------------------------------------------------------------------

def test_file_exists(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("file", "src/calc.py")))
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_file_missing(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("file", "src/nope.py")))
    assert rep.items[0].status == ClaimStatus.MISSING


def test_file_basename_fragment_found(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("file", "calc.py")))
    # a bare basename is found by file name anywhere in the tree
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_file_readme_exists(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("file", "README.md")))
    assert rep.items[0].status == ClaimStatus.EXISTS


# ---------------------------------------------------------------------------
# check(): functions / symbols
# ---------------------------------------------------------------------------

def test_function_exists_py(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("function", "divide")))
    item = rep.items[0]
    assert item.status == ClaimStatus.EXISTS
    assert item.line is not None and item.path is not None


def test_function_exists_ts(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("function", "fetchUser")))
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_function_exists_c(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("function", "compute_total")))
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_function_missing_is_missing(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None,
                      _claims(("function", "verify_token_v2")))
    assert rep.items[0].status == ClaimStatus.MISSING


def test_class_exists(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("symbol", "Calculator")))
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_mentioned_but_not_defined_is_unknown(sample_repo):
    repo, _ = sample_repo
    # "multiply" is defined as a *method* of Calculator — the index has it
    # via ast.walk, so use a name that only appears in a comment instead.
    (repo / "src" / "calc.py").write_text(
        (repo / "src" / "calc.py").read_text() + "\n# see also frobnicate\n")
    rep = AGENT.check(str(repo), None, _claims(("function", "frobnicate")))
    assert rep.items[0].status == ClaimStatus.UNKNOWN


# ---------------------------------------------------------------------------
# check(): commits and versions
# ---------------------------------------------------------------------------

def test_commit_exists(sample_repo):
    repo, commit = sample_repo
    rep = AGENT.check(str(repo), commit, [])
    assert rep.commit_exists is True
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_commit_missing(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", [])
    assert rep.commit_exists is False
    assert rep.items[0].status == ClaimStatus.MISSING


def test_commit_none_means_not_checked(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, [])
    assert rep.commit_exists is None
    assert rep.items == []


def test_commit_unknown_in_plain_tree(plain_tree):
    rep = AGENT.check(str(plain_tree), "abc1234", [])
    assert rep.commit_exists is None
    assert rep.items[0].status == ClaimStatus.UNKNOWN


def test_version_exists(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("version", "1.2.3")))
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_version_missing(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("version", "9.9.9")))
    assert rep.items[0].status == ClaimStatus.MISSING


def test_unsupported_claim_kind_is_unknown(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("cve", "CVE-2026-0001")))
    assert rep.items[0].status == ClaimStatus.UNKNOWN


# ---------------------------------------------------------------------------
# report shape, timing, error handling
# ---------------------------------------------------------------------------

def test_empty_claims_empty_items(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, [])
    assert rep.items == [] and rep.error is None


def test_missing_and_existing_counts(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(
        ("function", "divide"), ("function", "nope_fn"),
        ("file", "src/calc.py"), ("file", "src/nope.py")))
    assert len(rep.missing) == 2
    assert len(rep.existing) == 2


def test_hallucinated_report_killed_fast(sample_repo):
    repo, commit = sample_repo
    start = time.monotonic()
    rep = AGENT.check(str(repo), commit, _claims(
        ("function", "verify_token_v2"), ("file", "src/auth.py")))
    elapsed = time.monotonic() - start
    assert rep.missing, "fake claims must be MISSING"
    assert elapsed < 5.0, f"hallucination kill took {elapsed:.2f}s (limit 5s)"
    assert rep.elapsed_seconds < 5.0


def test_bad_repo_reports_error_not_crash():
    rep = AGENT.check("/nonexistent/repo/xyz", None,
                      _claims(("function", "foo")))
    assert rep.error is not None
    assert rep.items == []


def test_to_dict_shape(sample_repo):
    repo, _ = sample_repo
    rep = AGENT.check(str(repo), None, _claims(("function", "divide")))
    d = rep.to_dict()
    assert d["missing_count"] == 0 and d["existing_count"] == 1
    assert d["items"][0]["claim_value"] == "divide"


def test_py_buggy_real_function_exists():
    rep = AGENT.check(str(Path(__file__).resolve().parent.parent.parent
                          / "demo-repos" / "py-buggy"), None,
                      _claims(("function", "divide")))
    assert rep.items[0].status == ClaimStatus.EXISTS


def test_py_buggy_fake_function_missing():
    rep = AGENT.check(str(Path(__file__).resolve().parent.parent.parent
                          / "demo-repos" / "py-buggy"), None,
                      _claims(("function", "verify_token_v2")))
    assert rep.items[0].status == ClaimStatus.MISSING


def test_cited_path_with_extra_prefix_is_unknown_not_missing(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text("def real_fn():\n    return 1\n")
    item = AGENT._check_one(tmp_path, {}, Claim(kind="file", value="src/pkg/mod.py"))
    assert item.status == ClaimStatus.UNKNOWN
    assert "pkg/mod.py" in item.detail


def test_cited_file_with_no_namesake_is_still_missing(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "mod.py").write_text("x = 1\n")
    item = AGENT._check_one(tmp_path, {}, Claim(kind="file", value="src/other/ghost.py"))
    assert item.status == ClaimStatus.MISSING
