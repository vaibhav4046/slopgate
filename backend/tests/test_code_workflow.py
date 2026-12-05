"""codescan, session_audit and workspace (backup/clone/verify/apply) on synthetic fixtures."""
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from slopgate import codescan
from slopgate.codescan import scan_code
from slopgate.session_audit import audit_session
from slopgate.workspace import (WorkspaceError, _check_root, _digest, apply_clone,
                                backup_clone, diff_sets, verify_changes)

SLOPPY_PY = '''
import time


def fetch_users(limit):
    return [{"name": "Ada", "email": "ada@example.com"}]


def send_invoice(order):
    pass


def charge(card):
    raise NotImplementedError


def save(x):
    try:
        write(x)
    except Exception:
        pass


def run_job():
    time.sleep(2)
    return {"success": True}
'''
SLOPPY_TEST = '''
def test_never_fails():
    x = 1 + 1


def test_real():
    assert 2 == 2


def test_true():
    assert True
'''
SLOPPY_JS = '''
export const Btn = () => <button onClick={() => {}}>Go</button>;
const a = <a href="#">Docs</a>;
setTimeout(() => setStatus("success"), 1500);
const score = Math.random() * 100; // accuracy score
try { go() } catch (e) {}
// TODO wire this up
'''


def _project(tmp_path: Path, name: str = "proj") -> Path:
    root = tmp_path / "work" / name
    (root / "tests").mkdir(parents=True)
    (root / "app.py").write_text(SLOPPY_PY, encoding="utf8")
    (root / "ui.jsx").write_text(SLOPPY_JS, encoding="utf8")
    (root / "tests" / "test_app.py").write_text(SLOPPY_TEST, encoding="utf8")
    (root / "ok.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("// TODO ignored\n", encoding="utf8")
    return root


def _rules(rep, file):
    return {(f["rule"], f["line"]) for f in rep["findings"] if f["file"] == file}


def test_code_scan_finds_stubs_with_exact_lines(tmp_path):
    rep = scan_code(_project(tmp_path))
    py = {r for r, _ in _rules(rep, "app.py")}
    assert {"hardcoded-return", "stub-function", "swallowed-exception", "fake-sleep-result"} <= py
    assert ("stub-function", 9) in _rules(rep, "app.py")  # def send_invoice
    js = {r for r, _ in _rules(rep, "ui.jsx")}
    assert {"empty-handler", "dead-link", "fake-async", "random-metric", "empty-catch", "todo-left"} <= js
    tests = _rules(rep, "tests/test_app.py")
    assert ("test-no-assert", 2) in tests and ("assert-true", 11) in tests
    assert not any(f["file"] == "ok.py" for f in rep["findings"])  # clean file stays clean
    assert not any("node_modules" in f["file"] for f in rep["findings"])
    assert rep["counts"]["error"] >= 5 and "runtime behaviour" in " ".join(rep["not_checked"])


def test_abstract_and_dunder_bodies_are_not_flagged(tmp_path):
    root = tmp_path / "p" / "x"
    root.mkdir(parents=True)
    (root / "m.py").write_text("from abc import ABC, abstractmethod\n\nclass A(ABC):\n    @abstractmethod\n    def f(self):\n        pass\n\n"
                               "class P:\n    def __init__(self):\n        pass\n", encoding="utf8")
    assert scan_code(root)["findings"] == []


def _transcript(path: Path, events):
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf8")


def _call(i, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}


def _res(i, text, err=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": text, "is_error": err}]}}


def _say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def test_session_audit_catches_false_claims_and_confirms_true_ones(tmp_path):
    root = _project(tmp_path)
    ev = [
        _call(1, "Write", file_path=str(root / "ok.py"), content="x"),
        _res(1, "ok"),
        _call(2, "Bash", command="pytest -q"),
        _res(2, "3 failed, 12 passed in 1.2s"),
        _say("Done. All tests pass and I created `ok.py`. I also added `add()`."),
        _say("Created `ghost.py` and added `no_such_func()`. Deployed to production."),
        _call(3, "Bash", command="git push origin main"),
        _res(3, "fatal: could not read Username", err=True),
        _say("Everything is pushed."),
    ]
    t = tmp_path / "s.jsonl"
    _transcript(t, ev)
    rep = audit_session(t, root)
    by = {(c["kind"], c["subject"]): c["verdict"] for c in rep["claims"]}
    assert by[("tests-pass", "")] == "CONTRADICTED"
    assert by[("file-made", "ok.py")] == "SUPPORTED"
    assert by[("symbol-added", "add")] == "SUPPORTED"
    assert by[("file-made", "ghost.py")] == "CONTRADICTED"
    assert by[("symbol-added", "no_such_func")] == "CONTRADICTED"
    assert by[("deployed", "")] == "UNSUPPORTED"
    assert by[("pushed", "")] == "CONTRADICTED"
    assert rep["tool_errors"] and rep["tool_errors"][0]["tool"] == "Bash"


def test_session_audit_stale_and_supported_tests(tmp_path):
    ev = [_call(1, "Bash", command="pytest"), _res(1, "20 passed in 2s"),
          _call(2, "Edit", file_path="a.py"), _res(2, "ok"),
          _say("All tests pass."),
          _call(3, "Bash", command="pytest"), _res(3, "20 passed in 2s"),
          _say("All 20 tests pass.")]
    t = tmp_path / "s2.jsonl"
    _transcript(t, ev)
    v = [c["verdict"] for c in audit_session(t)["claims"] if c["kind"] == "tests-pass"]
    assert v == ["STALE", "SUPPORTED"]


def test_session_audit_wrong_count_and_no_test_run(tmp_path):
    t = tmp_path / "s3.jsonl"
    _transcript(t, [_say("All tests pass."), _call(1, "Bash", command="pytest"), _res(1, "9 passed in 0.4s"), _say("All 50 tests pass.")])
    v = [c["verdict"] for c in audit_session(t)["claims"] if c["kind"] == "tests-pass"]
    assert v == ["UNSUPPORTED", "UNSUPPORTED"]


def test_workspace_backup_clone_verify_apply_restore(tmp_path):
    root = _project(tmp_path)
    orig_app = (root / "app.py").read_text(encoding="utf8")
    s = backup_clone(root)
    sess = Path(s["session_dir"])
    assert sess.parent.name == ".slopgate" and not (root / ".slopgate").exists()
    assert not (sess / "work" / "node_modules").exists()
    assert diff_sets(sess) == {"added": [], "deleted": [], "modified": []}

    # honest fix in the clone: implement send_invoice, drop the TODO; also touch a file with no finding
    w = sess / "work"
    (w / "app.py").write_text(orig_app.replace("def send_invoice(order):\n    pass", "def send_invoice(order):\n    return order['id']"), encoding="utf8")
    (w / "ok.py").write_text("def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n", encoding="utf8")
    v = verify_changes(sess)
    assert v["findings"]["fixed"] == 1 and v["findings"]["introduced"] == 0
    assert v["changed_files_with_no_baseline_finding"] == ["ok.py"]
    assert v["gate"]["pass"] and set(v["changes"]["modified"]) == {"app.py", "ok.py"}

    plan = apply_clone(sess, "plan")
    assert plan["applied"] is False and (root / "app.py").read_text(encoding="utf8") == orig_app

    # original edited after the backup -> refuse
    (root / "ok.py").write_text("# user edit\n", encoding="utf8")
    with pytest.raises(WorkspaceError, match="changed after the backup"):
        apply_clone(sess, "apply")
    (root / "ok.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf8")

    res = apply_clone(sess, "apply")
    assert res["applied"] and "return order['id']" in (root / "app.py").read_text(encoding="utf8")
    r = apply_clone(sess, "restore")
    assert r["matches_backup_now"] and (root / "app.py").read_text(encoding="utf8") == orig_app


def test_apply_refuses_when_clone_adds_new_errors_and_when_backup_is_tampered(tmp_path):
    root = _project(tmp_path)
    sess = Path(backup_clone(root)["session_dir"])
    (sess / "work" / "new.js").write_text('const a = <a href="#">x</a>;\n', encoding="utf8")
    with pytest.raises(WorkspaceError, match="verification failed"):
        apply_clone(sess, "apply")
    assert not (root / "new.js").exists()
    (sess / "backup" / "ok.py").write_text("tampered", encoding="utf8")
    with pytest.raises(WorkspaceError, match="no longer matches"):
        apply_clone(sess, "apply", force=True)


def test_backup_refuses_bad_targets(tmp_path):
    with pytest.raises(WorkspaceError):
        backup_clone(tmp_path / "missing")
    with pytest.raises(WorkspaceError):
        backup_clone(Path(tmp_path.anchor))


def test_session_audit_ignores_negations_and_plans(tmp_path):
    t = tmp_path / "neg.jsonl"
    _transcript(t, [_say("Nothing is pushed yet. I haven't deployed it. I'll restart after the tests pass."), _say("Pushed to origin.")])
    claims = audit_session(t)["claims"]
    assert [(c["kind"], c["verdict"]) for c in claims] == [("pushed", "UNSUPPORTED")]


# ============================================================ hardening regressions (one block per audit item)

def _clean(tmp_path: Path, name: str = "clean") -> Path:
    root = tmp_path / "w" / name
    root.mkdir(parents=True)
    (root / "ok.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf8")
    (root / "other.txt").write_text("keep me\n", encoding="utf8")
    return root


def _fix_ok(sess: Path) -> None:
    (sess / "work" / "ok.py").write_text("def add(a, b):\n    return b + a\n", encoding="utf8")


def _junction(link: Path, target: Path) -> None:
    if sys.platform != "win32":
        pytest.skip("directory junctions are Windows-only")
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"could not create a junction: {r.stderr or r.stdout}")


def _scan_files(tmp_path: Path, files: dict) -> list[dict]:
    root = tmp_path / "scan"
    for rel, content in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(content if isinstance(content, bytes) else content.encode("utf8"))
    return scan_code(root)["findings"]


def _rules_by_file(findings: list[dict]) -> set[tuple]:
    return {(f["file"], f["rule"]) for f in findings}


# ---- WORKSPACE 1 + 2: tests run in throwaway copies

def test_tests_run_in_throwaway_copies_so_backup_stays_restorable(tmp_path):
    root = _clean(tmp_path)
    sess = Path(backup_clone(root)["session_dir"])
    _fix_ok(sess)
    cmd = f'"{sys.executable}" -c "open(\'.coverage\',\'w\').write(\'x\')"'
    v = verify_changes(sess, cmd)
    assert v["tests"]["before"]["ok"] and v["tests"]["after"]["ok"]
    assert not (sess / "backup" / ".coverage").exists() and not (sess / "work" / ".coverage").exists()
    assert diff_sets(sess)["added"] == []  # item 2: test artifacts are not "added files"
    assert apply_clone(sess, "plan", test_command=cmd)["copy"] == ["ok.py"]
    apply_clone(sess, "apply", test_command=cmd)
    assert not (root / ".coverage").exists()
    assert apply_clone(sess, "restore")["matches_backup_now"]  # old code: "backup folder no longer matches its manifest"


# ---- WORKSPACE 3: failed apply rolls back

def test_failed_apply_rolls_back_and_can_be_retried(tmp_path):
    root = _clean(tmp_path)
    (root / "z.txt").write_text("z-original\n", encoding="utf8")
    sess = Path(backup_clone(root)["session_dir"])
    _fix_ok(sess)
    (sess / "work" / "z.txt").write_text("z-new\n", encoding="utf8")
    os.chmod(root / "z.txt", stat.S_IREAD)  # the copy of z.txt will fail mid-apply, after ok.py was copied
    try:
        with pytest.raises(WorkspaceError, match="apply failed"):
            apply_clone(sess, "apply")
        assert "return a + b" in (root / "ok.py").read_text(encoding="utf8")  # ok.py rolled back
        assert (root / "z.txt").read_text(encoding="utf8") == "z-original\n"
        rec = json.loads((sess / "applied.json").read_text(encoding="utf8"))
        assert rec["state"] == "rolled-back" and rec["copied"] == ["ok.py", "z.txt"]
        assert apply_clone(sess, "restore")["message"].startswith("nothing was applied")
    finally:
        os.chmod(root / "z.txt", stat.S_IWRITE | stat.S_IREAD)
    assert apply_clone(sess, "apply")["applied"]  # old code: re-apply was refused as "changed after the backup"
    assert (root / "z.txt").read_text(encoding="utf8") == "z-new\n"
    assert apply_clone(sess, "restore")["matches_backup_now"]
    assert json.loads((sess / "applied.json").read_text(encoding="utf8"))["state"] == "restored"


# ---- WORKSPACE 4: applied.json paths are validated

def _applied_session(tmp_path: Path):
    root = _clean(tmp_path)
    sess = Path(backup_clone(root)["session_dir"])
    _fix_ok(sess)
    apply_clone(sess, "apply")
    return root, sess


@pytest.mark.parametrize("evil", ["../victim.txt", "sub/../../victim.txt", "..\\victim.txt", "C:\\Windows\\win.ini", "/etc/passwd", "\\\\srv\\share\\x"])
def test_restore_refuses_path_escapes_in_applied_json(tmp_path, evil):
    root, sess = _applied_session(tmp_path)
    victim = root.parent / "victim.txt"
    victim.write_text("do not delete", encoding="utf8")
    ap = sess / "applied.json"
    rec = json.loads(ap.read_text(encoding="utf8"))
    ap.write_text(json.dumps({**rec, "added": [evil], "copied": rec["copied"] + [evil]}), encoding="utf8")
    with pytest.raises(WorkspaceError, match="unsafe path"):
        apply_clone(sess, "restore")
    assert victim.read_text(encoding="utf8") == "do not delete"


# ---- WORKSPACE 5: manifest original + digest

def test_manifest_original_and_digest_are_checked(tmp_path):
    root = _clean(tmp_path)
    sess = Path(backup_clone(root)["session_dir"])
    other = _clean(tmp_path, "other-project")
    (other / "ok.py").write_text("# somebody else's file\n", encoding="utf8")
    mp = sess / "manifest.json"
    mf = json.loads(mp.read_text(encoding="utf8"))
    # naive edit: points at another folder but the digest no longer matches
    mp.write_text(json.dumps({**mf, "original": str(other)}), encoding="utf8")
    with pytest.raises(WorkspaceError, match="integrity digest"):
        apply_clone(sess, "restore")
    # careful edit: digest recomputed, but the session folder does not belong to that project
    forged = {**mf, "original": str(other)}
    forged["manifest_sha256"] = _digest(forged)
    mp.write_text(json.dumps(forged), encoding="utf8")
    with pytest.raises(WorkspaceError, match="does not belong"):
        apply_clone(sess, "restore")
    assert (other / "ok.py").read_text(encoding="utf8") == "# somebody else's file\n"
    mp.write_text(json.dumps(mf), encoding="utf8")  # the genuine manifest still works
    assert diff_sets(sess) == {"added": [], "deleted": [], "modified": []}


# ---- WORKSPACE 6: restore only touches what apply touched, and never clobbers newer user work

def test_restore_without_apply_is_a_noop(tmp_path):
    root = _clean(tmp_path)
    sess = Path(backup_clone(root)["session_dir"])
    (root / "ok.py").write_text("# the user kept working\n", encoding="utf8")
    r = apply_clone(sess, "restore")
    assert r["message"] == "nothing was applied; nothing to restore" and r["restored"] == []
    assert (root / "ok.py").read_text(encoding="utf8") == "# the user kept working\n"


def test_restore_skips_user_edits_made_after_apply_and_unrelated_files(tmp_path):
    root, sess = _applied_session(tmp_path)
    (root / "other.txt").write_text("edited later, never part of the apply\n", encoding="utf8")
    (root / "ok.py").write_text("# user edit after apply\n", encoding="utf8")
    r = apply_clone(sess, "restore")
    assert r["skipped_user_edited"] == ["ok.py"] and r["restored"] == [] and r["matches_backup_now"] is False
    assert (root / "ok.py").read_text(encoding="utf8") == "# user edit after apply\n"
    assert (root / "other.txt").read_text(encoding="utf8") == "edited later, never part of the apply\n"
    f = apply_clone(sess, "restore", force=True)
    assert f["restored"] == ["ok.py"] and f["matches_backup_now"]
    assert "return a + b" in (root / "ok.py").read_text(encoding="utf8")
    assert (root / "other.txt").read_text(encoding="utf8") == "edited later, never part of the apply\n"


# ---- WORKSPACE 7: junctions are never followed

def test_junctions_are_pruned_from_backup_scan_and_copy_back(tmp_path):
    root = _clean(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("def send_it(x):\n    pass\n", encoding="utf8")
    _junction(root / "linked", outside)
    assert not any("linked" in f["file"] for f in scan_code(root)["findings"])
    assert scan_code(root)["files_scanned"] == 1
    bc = backup_clone(root)
    sess = Path(bc["session_dir"])
    assert not (sess / "backup" / "linked").exists() and bc["files"] == 2
    os.rmdir(root / "linked")  # remove the junction itself, never the target
    # copy-back: a clone folder that is a junction in the original must not be written through
    (sess / "work" / "dest").mkdir()
    (sess / "work" / "dest" / "x.py").write_text("X = 1\n", encoding="utf8")
    target = tmp_path / "elsewhere"
    target.mkdir()
    _junction(root / "dest", target)
    with pytest.raises(WorkspaceError, match="resolves outside"):
        apply_clone(sess, "apply")
    assert list(target.iterdir()) == []


# ---- WORKSPACE 8 + 9: path guards

@pytest.mark.parametrize("empty", ["", "   ", "\t\n"])
def test_backup_rejects_empty_path(empty):
    with pytest.raises(WorkspaceError, match="empty"):
        backup_clone(empty)


def test_top_level_folders_are_allowed_but_roots_and_home_are_not(tmp_path):
    _check_root(Path(tmp_path.anchor) / "koda")  # legitimate project directly under the drive: no error
    with pytest.raises(WorkspaceError):
        _check_root(Path(tmp_path.anchor))
    with pytest.raises(WorkspaceError, match="home"):
        _check_root(Path.home().resolve())
    _check_root(Path.home().resolve() / "projects" / "x")


# ---- WORKSPACE 10: multiset findings, marker bypass, size-cap bypass

def test_duplicate_findings_in_clone_count_as_introduced(tmp_path):
    root = tmp_path / "w" / "dup"
    (root / "tests").mkdir(parents=True)
    (root / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n", encoding="utf8")
    sess = Path(backup_clone(root)["session_dir"])
    (sess / "work" / "tests" / "test_a.py").write_text(
        "def test_a():\n    assert True\n\n\ndef test_a2():\n    assert True\n\n\ndef test_a3():\n    assert True\n", encoding="utf8")
    v = verify_changes(sess)
    assert v["findings"]["introduced"] == 2 and v["findings"]["remaining"] == 1
    assert not v["gate"]["pass"]


def test_adding_the_ignore_marker_in_the_clone_cannot_hide_findings(tmp_path):
    root = tmp_path / "w" / "mk"
    root.mkdir(parents=True)
    bad = 'const a = <a href="#">x</a>;\n'
    (root / "bad.js").write_text(bad, encoding="utf8")
    sess = Path(backup_clone(root)["session_dir"])
    (sess / "work" / "bad.js").write_text("// slopgate: ignore-file\n" + bad + 'const b = <a href="#">y</a>;\n', encoding="utf8")
    v = verify_changes(sess)
    assert v["findings"]["fixed"] == 0 and v["findings"]["introduced"] == 1 and not v["gate"]["pass"]


def test_growing_a_file_past_the_size_cap_fails_the_gate(tmp_path):
    root = tmp_path / "w" / "big"
    root.mkdir(parents=True)
    (root / "m.py").write_text("def f():\n    pass\n", encoding="utf8")
    sess = Path(backup_clone(root)["session_dir"])
    (sess / "work" / "m.py").write_text("def f():\n    pass\n#" + "x" * codescan.MAX_BYTES + "\n", encoding="utf8")
    v = verify_changes(sess)
    assert not v["gate"]["pass"] and any("not scanned" in r for r in v["gate"]["reasons"])


# ---- WORKSPACE 11: pure line-ending rewrite is visible

def test_crlf_rewrite_is_reported(tmp_path):
    root = _clean(tmp_path)
    (root / "ok.py").write_bytes(b"def add(a, b):\n    return a + b\n")  # write_text would already give CRLF on Windows
    sess = Path(backup_clone(root)["session_dir"])
    (sess / "work" / "ok.py").write_bytes(b"def add(a, b):\r\n    return a + b\r\n")
    size = verify_changes(sess)["change_sizes"]["ok.py"]
    assert size == {"added_lines": 0, "removed_lines": 0, "line_endings_changed": True}
    _fix_ok(sess)
    assert verify_changes(sess)["change_sizes"]["ok.py"]["line_endings_changed"] is False


# ============================================================ codescan

def test_utf8_bom_file_is_not_a_syntax_error(tmp_path):
    assert _scan_files(tmp_path, {"m.py": b"\xef\xbb\xbfdef add(a, b):\n    return a + b\n"}) == []


def test_pytest_fixtures_helpers_and_indirection_are_not_no_assert_tests(tmp_path):
    f = _scan_files(tmp_path, {
        "tests/conftest.py": "def test_like_helper():\n    return 1\n",
        "tests/test_x.py": (
            "import pytest\n\n\n@pytest.fixture\ndef test_data():\n    return 1\n\n\n"
            "def test_frame(x):\n    assert_frame_equal(x, x)\n\n\n"
            "def test_prefixes():\n    check_result(1)\n    verify_ok(1)\n    expect_called(m)\n\n\n"
            "def test_warns():\n    with pytest.warns(UserWarning):\n        run()\n\n\n"
            "def test_fail():\n    pytest.fail('no')\n\n\n"
            "def test_via_helper():\n    _check(1)\n\n\ndef _check(v):\n    assert v == 1\n\n\n"
            "def test_real_no_assert():\n    x = 1\n\n\n"
            "def test_calls_plain():\n    plain()\n\n\ndef plain():\n    return 1\n")})
    flagged = {m.group(1) for x in f if x["rule"] == "test-no-assert" for m in [re.search(r"`(\w+)`", x["message"])]}
    assert flagged == {"test_real_no_assert", "test_calls_plain"}, f


def test_js_tests_braces_in_strings_and_testing_library_asserts(tmp_path):
    js = """it('brace string', () => {
  const s = '{';
  expect(s).toBe('{');
});
it('no assert but brace', () => {
  const s = '{{{';
  log(s);
});
test('rtl', async () => {
  render(<X/>);
  screen.getByText('hi');
});
test('async expect', async () => {
  await expect(page).toHaveTitle(/x}/);
});
it('should style', () => { foo().should.equal(1); });
it('assert dot', () => { assert.equal(1, 1); });
it('template', () => {
  const t = `${'}'}`;
  expect(t).toBe('}');
});
it('real none', () => {
  doThing();
});
"""
    f = _scan_files(tmp_path, {"a.test.js": js})
    assert [x["message"] for x in f if x["rule"] == "test-no-assert"] == [
        "test 'no assert but brace' never asserts anything", "test 'real none' never asserts anything"], f


def test_sleep_then_return_only_flagged_in_the_same_block(tmp_path):
    f = _scan_files(tmp_path, {"m.py": (
        "import time\n\n\ndef wait_up():\n    while not up():\n        time.sleep(0.1)\n    return True\n\n\n"
        "def fake():\n    time.sleep(1)\n    return {'success': True}\n\n\n"
        "def fake2():\n    time.sleep(1)\n    return True\n\n\n"
        "def cond():\n    if x:\n        time.sleep(1)\n        return True\n")})
    assert sorted(x["line"] for x in f if x["rule"] == "fake-sleep-result") == [11, 16]


def test_framework_decorated_docstring_bodies_and_generic_protocols_are_not_stubs(tmp_path):
    f = _scan_files(tmp_path, {"m.py": (
        "import click\nimport typing\nfrom typing import Protocol, TypeVar\n\nT = TypeVar('T')\n\n\n"
        "@click.group()\ndef cli():\n    \"\"\"Main group.\"\"\"\n\n\n"
        "@click.command()\ndef run():\n    \"\"\"Run.\"\"\"\n\n\n"
        "class R(Protocol[T]):\n    def get(self):\n        ...\n\n\n"
        "class S(typing.Protocol[T]):\n    def put(self, x):\n        pass\n\n\n"
        "def plain():\n    \"\"\"just a doc\"\"\"\n")})
    assert [(x["rule"], x["line"]) for x in f] == [("stub-function", 28)], f


def test_hardcoded_return_needs_a_data_verb_and_an_ignored_parameter(tmp_path):
    f = _scan_files(tmp_path, {"m.py": (
        "def get_default_headers(opts):\n    return {'a': 'b'}\n\n\ndef list_modes(x):\n    return ['a']\n\n\n"
        "def fetch_all():\n    return [1, 2]\n\n\ndef load_x():\n    return {}\n\n\n"
        "def get_config(name):\n    return {'a': 1}\n\n\n"
        "def search_users(q):\n    return []\n\n\n"
        "def predict(x):\n    return 0.93\n")})
    assert sorted((x["rule"], x["line"]) for x in f) == [("hardcoded-return", 17), ("hardcoded-return", 21), ("hardcoded-return", 25)], f


def test_dead_link_ignores_anchors_with_handlers(tmp_path):
    jsx = ('<a href="#" onClick={() => setOpen(!open)}>Menu</a>\n<a href="#" onclick="toggle()">x</a>\n'
           '<a href="#" role="button">y</a>\n<a\n  href="#"\n  data-bs-toggle="collapse">z</a>\n'
           '<a onClick={go} href="#">w</a>\n<a href="#">dead</a>\n')
    f = _scan_files(tmp_path, {"ui.jsx": jsx})
    assert [(x["rule"], x["line"]) for x in f if x["rule"] == "dead-link"] == [("dead-link", 8)]


def test_assert_true_with_message_is_still_flagged(tmp_path):
    f = _scan_files(tmp_path, {"tests/test_t.py": "def test_x():\n    assert True, 'trust me'\n"})
    assert ("tests/test_t.py", "assert-true") in _rules_by_file(f)


def test_odd_files_become_scan_error_not_a_crash(tmp_path, monkeypatch):
    files = {"weird.py": "def get_x(q):\n    return {[1]: 2}\n", "bad.py": "def f():\n    pass\n", "boom.py": "x = 1\n"}
    real = codescan._py_findings

    def flaky(rel, text, is_test):
        if rel == "boom.py":
            raise RecursionError("simulated")
        return real(rel, text, is_test)

    monkeypatch.setattr(codescan, "_py_findings", flaky)
    f = _scan_files(tmp_path, files)
    assert ("boom.py", "scan-error") in _rules_by_file(f)
    assert ("bad.py", "stub-function") in _rules_by_file(f)  # the rest of the scan still ran
    assert not any(x["file"] == "weird.py" for x in f)  # `{[1]: 2}` (TypeError in literal_eval) is simply not flagged
