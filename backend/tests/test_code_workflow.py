"""codescan, session_audit and workspace (backup/clone/verify/apply) on synthetic fixtures."""
import json
from pathlib import Path

import pytest

from slopgate.codescan import scan_code
from slopgate.session_audit import audit_session
from slopgate.workspace import (WorkspaceError, apply_clone, backup_clone,
                                diff_sets, verify_changes)

SLOPPY_PY = '''
import time


def fetch_users():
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
