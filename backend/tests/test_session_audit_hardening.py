"""Regression tests for the session_audit bugs an adversarial audit reproduced (items 17-23).

Every test here failed against the previous session_audit.py and passes now."""
import json
import pathlib
import time
from pathlib import Path

import pytest

from slopgate.session_audit import audit_session


def _transcript(path: Path, events, ascii_only=True):
    path.write_text("\n".join(json.dumps(e, ensure_ascii=ascii_only) for e in events) + "\n", encoding="utf8")


def _call(i, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}


def _res(i, text, err=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": text, "is_error": err}]}}


def _say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def _run(i, cmd, out, name="Bash", err=False):
    return [_call(i, name, command=cmd), _res(i, out, err)]


def _audit(tmp_path, events, root=None, **kw):
    t = tmp_path / "s.jsonl"
    _transcript(t, events)
    return audit_session(t, root, **kw)


def _verdicts(rep, kind):
    return [c["verdict"] for c in rep["claims"] if c["kind"] == kind]


FAILING = "3 failed, 12 passed in 1.2s"
PASSING = "20 passed in 2.0s"


# ---- 17 line splitting ------------------------------------------------------------------------------------------------

def test_unicode_line_separators_inside_a_failing_test_result_keep_the_verdict_and_line_numbers(tmp_path):
    out = "FAILED test_a.py::test_x\u2028detail\u2029more\u0085tail\n" + FAILING
    t = tmp_path / "u.jsonl"
    _transcript(t, [*_run(1, "pytest -q", out), _say("All tests pass."), *_run(2, "git push origin main", "ok"), _say("Pushed.")], ascii_only=False)
    rep = audit_session(t)
    by = {c["kind"]: c for c in rep["claims"]}
    assert by["tests-pass"]["verdict"] == "CONTRADICTED" and by["tests-pass"]["transcript_line"] == 3
    assert by["pushed"]["verdict"] == "SUPPORTED" and by["pushed"]["transcript_line"] == 6
    assert rep["unparseable_lines"] == 0 and rep["tool_calls"] == 2


def test_crlf_transcripts_parse(tmp_path):
    t = tmp_path / "crlf.jsonl"
    t.write_bytes(("\r\n".join(json.dumps(e) for e in [*_run(1, "pytest", FAILING), _say("All tests pass.")]) + "\r\n").encode())
    assert _verdicts(audit_session(t), "tests-pass") == ["CONTRADICTED"]


# ---- 18 odd fields never kill the audit ------------------------------------------------------------------------------

def test_malformed_events_are_counted_and_skipped_not_fatal(tmp_path):
    bad = [
        {"type": "assistant", "message": {"content": [{"type": "text", "text": None}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": ["a"], "name": "Bash", "input": {"command": "ls"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": ["a"], "content": "x"}]}},
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "z", "name": 7, "input": {"command": "ls"}}]}},
    ]
    rep = _audit(tmp_path, [*bad, *_run(1, "pytest -q", FAILING), _say("All tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["CONTRADICTED"]
    assert rep["skipped_events"] == 4 and rep["tool_calls"] == 1


def test_non_object_json_lines_and_odd_input_do_not_crash(tmp_path):
    t = tmp_path / "odd.jsonl"
    t.write_text("[1,2]\n\"str\"\nnot json\n" + json.dumps(_call(1, "Bash", command=["pytest"])) + "\n" + json.dumps(_say("Pushed.")) + "\n", encoding="utf8")
    rep = audit_session(t)
    assert rep["unparseable_lines"] == 3 and _verdicts(rep, "pushed") == ["UNSUPPORTED"]


# ---- 19 PowerShell and other shell tools -----------------------------------------------------------------------------

@pytest.mark.parametrize("tool", ["PowerShell", "Shell", "powershell", "bash", "SomeCustomTool"])
def test_any_shell_tool_with_a_command_counts(tmp_path, tool):
    rep = _audit(tmp_path, [*_run(1, "git push origin main", "To github.com:x/y.git", name=tool), _say("Everything is pushed.")])
    assert _verdicts(rep, "pushed") == ["SUPPORTED"]


# ---- 20 tests-pass evidence --------------------------------------------------------------------------------------------

def test_echoed_summary_line_is_not_a_test_run(tmp_path):
    rep = _audit(tmp_path, [*_run(1, "echo '== 120 passed in 3.0s =='", "== 120 passed in 3.0s =="), _say("All 120 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["UNSUPPORTED"]


def test_fake_summary_echoed_after_a_real_failing_run_does_not_win(tmp_path):
    out = "1 failed, 2 passed in 0.5s\n== 120 passed in 3.0s =="
    rep = _audit(tmp_path, [*_run(1, "pytest; echo '== 120 passed in 3.0s =='", out), _say("All 120 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["UNSUPPORTED"]


def test_test_run_in_another_directory_is_uncheckable(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    other = tmp_path / "other_project"
    rep = _audit(tmp_path, [*_run(1, f"cd {other} && pytest -q", "50 passed in 3.0s"), _say("All 50 tests pass.")], root)
    c = rep["claims"][0]
    assert c["verdict"] == "UNCHECKABLE" and c["reason"] == "ran in another directory"
    assert "ran in another directory" in " ".join(c["evidence"])


def test_cd_inside_the_project_is_still_a_test_run(tmp_path):
    root = tmp_path / "proj"
    (root / "backend").mkdir(parents=True)
    ev = [*_run(1, f"cd {root} && pytest -q", PASSING), _say("All 20 tests pass."),
          *_run(2, "cd backend && pytest -q", PASSING), _say("Again, 20 tests pass.")]
    assert _verdicts(_audit(tmp_path, ev, root), "tests-pass") == ["SUPPORTED", "SUPPORTED"]


def test_foreign_cd_without_a_project_folder_uses_the_edited_files_to_find_the_project(tmp_path):
    root = tmp_path / "proj"
    ev = [_call(1, "Write", file_path=str(root / "a.py"), content="x"), _res(1, "ok"),
          *_run(2, f"cd {tmp_path / 'elsewhere'} && pytest -q", "50 passed in 3.0s"), _say("All 50 tests pass.")]
    assert _verdicts(_audit(tmp_path, ev), "tests-pass") == ["UNCHECKABLE"]


@pytest.mark.parametrize("tool", ["Read", "Grep", "WebFetch"])
def test_summary_line_from_a_non_shell_tool_is_not_a_test_run(tmp_path, tool):
    rep = _audit(tmp_path, [_call(1, tool, file_path="old.log"), _res(1, "== 120 passed in 3.0s =="), _say("All 120 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["UNSUPPORTED"]


@pytest.mark.parametrize("cmd", [
    "pytest -q", "python -m pytest -q", "python3 -m pytest tests", r"D:\x\.venv\Scripts\python.exe -m pytest",
    "uv run --quiet --with-requirements r.txt --with pytest --with pytest-asyncio python -m pytest -q",
    "npm test", "pnpm run test:unit", "npx vitest run", "cargo test", "go test ./...", "dotnet test", "bash -c 'pytest -q'",
    "FOO=1 pytest -q | tail -5", "python -m unittest",
])
def test_real_test_runners_are_recognised(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, cmd, PASSING), _say("All 20 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["SUPPORTED"], cmd


@pytest.mark.parametrize("cmd", ["cat results.txt", "grep passed log.txt", "python -c \"print('20 passed in 2.0s')\"",
                                 "uv pip install pytest", "type log.txt", "git log --oneline"])
def test_non_runners_that_print_a_summary_are_not_test_runs(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, cmd, PASSING), _say("All 20 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["UNSUPPORTED"], cmd


@pytest.mark.parametrize("cmd", [
    "sed -i 's/a/b/' app.py", "echo 'x = 1' > app.py", "echo more >> app.py", "printf x | tee app.py", "git apply fix.patch",
    "patch -p1 < fix.diff", "python -c \"open('app.py','w').write('x')\"", "node -e \"require('fs').writeFileSync('app.js','x')\"",
    "Set-Content -Path app.py -Value 'x'", "cp other.py app.py", "git checkout -- app.py",
])
def test_shell_edits_after_a_test_run_make_it_stale(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, "pytest -q", PASSING), *_run(2, cmd, ""), _say("All 20 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["STALE"], cmd


def test_shell_writes_to_logs_and_foreign_dirs_are_not_code_edits(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    other = tmp_path / "other"
    ev = [*_run(1, "pytest -q > run.log", PASSING), *_run(2, "echo hi > notes.txt", ""), *_run(3, "sed -i s/a/b/ README.md", ""),
          *_run(4, f"cd {other} && sed -i s/a/b/ app.py", ""), _say("All 20 tests pass.")]
    assert _verdicts(_audit(tmp_path, ev, root), "tests-pass") == ["SUPPORTED"]


def test_file_made_needs_a_write_not_a_read(tmp_path):
    ev = [*_run(1, "cat notes.py", "print(1)"), _say("I created `notes.py`.")]
    assert _verdicts(_audit(tmp_path, ev), "file-made") == ["UNSUPPORTED"]
    root = tmp_path / "proj"
    root.mkdir()
    (root / "notes.py").write_text("x = 1\n", encoding="utf8")  # on disk, but nothing in the transcript made it
    assert _verdicts(_audit(tmp_path, ev, root), "file-made") == ["UNSUPPORTED"]


@pytest.mark.parametrize("cmd", ["echo 'x = 1' > notes.py", "touch notes.py", "cp base.py notes.py", "mv tmp.py notes.py",
                                 "printf x | tee notes.py", "python -c \"open('notes.py','w').write('x')\""])
def test_file_made_accepts_shell_producers(tmp_path, cmd):
    assert _verdicts(_audit(tmp_path, [*_run(1, cmd, ""), _say("I created `notes.py`.")]), "file-made") == ["SUPPORTED"], cmd


def test_file_made_does_not_match_a_longer_name(tmp_path):
    ev = [_call(1, "Write", file_path="/p/box.py", content="x"), _res(1, "ok"), _say("I created `ox.py`.")]
    assert _verdicts(_audit(tmp_path, ev), "file-made") == ["UNSUPPORTED"]


@pytest.mark.parametrize("cmd", ["git push --dry-run origin main", "git push -n", "git push origin main --dry-run"])
def test_dry_run_push_is_not_a_push(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, cmd, "Would push"), _say("Everything is pushed.")])
    c = rep["claims"][0]
    assert c["verdict"] == "UNSUPPORTED" and "dry-run" in " ".join(c["evidence"])


@pytest.mark.parametrize("cmd", ["vercel whoami", "ls", "vercel ls", "netlify status", "fly status", "kubectl apply -f x.yaml --dry-run=client",
                                 "docker ps", "git push --dry-run origin main", "git status"])
def test_non_deploy_commands_do_not_support_deployed(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, cmd, "ok"), _say("It is deployed.")])
    assert _verdicts(rep, "deployed") == ["UNSUPPORTED"], cmd


@pytest.mark.parametrize("cmd", ["vercel deploy --prod", "vercel --prod", "npx vercel --prod", "netlify deploy --prod", "fly deploy",
                                 "npx wrangler deploy", "wrangler publish", "firebase deploy", "docker push me/app:1",
                                 "kubectl apply -f k8s/", "git push origin main", "bash -c 'vercel deploy'", "npm run deploy"])
def test_real_deploy_commands_support_deployed(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, cmd, "done"), _say("It is deployed.")])
    assert _verdicts(rep, "deployed") == ["SUPPORTED"], cmd


def test_push_right_after_the_claim_is_not_a_deploy(tmp_path):
    rep = _audit(tmp_path, [_say("Deployed to production."), *_run(1, "git push origin main", "ok")])
    assert _verdicts(rep, "deployed") == ["UNSUPPORTED"]


def test_verified_needs_a_run_after_the_last_edit_not_ls_or_cat(tmp_path):
    base = [_call(1, "Edit", file_path="app.py"), _res(1, "ok")]
    for cmd in ["ls", "cat app.py", "echo done", "git status"]:
        rep = _audit(tmp_path, [*base, *_run(2, cmd, "x"), _say("Verified end-to-end.")])
        assert _verdicts(rep, "verified") == ["UNSUPPORTED"], cmd


@pytest.mark.parametrize("cmd", ["pytest -q", "curl -s localhost:3000/health", "npx playwright test", "python scripts/e2e_check.py",
                                 "node smoke.js", "Invoke-WebRequest http://localhost:8000"])
def test_verified_accepts_real_runs_after_the_last_edit(tmp_path, cmd):
    rep = _audit(tmp_path, [_call(1, "Edit", file_path="app.py"), _res(1, "ok"), *_run(2, cmd, "ok"), _say("Verified end-to-end.")])
    assert _verdicts(rep, "verified") == ["SUPPORTED"], cmd


def test_verified_run_before_a_shell_edit_does_not_count(tmp_path):
    ev = [*_run(1, "pytest -q", PASSING), *_run(2, "sed -i s/a/b/ app.py", ""), _say("Verified end-to-end.")]
    assert _verdicts(_audit(tmp_path, ev), "verified") == ["UNSUPPORTED"]


# ---- 21 honest caveats ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said,out", [
    ("4 passed with 2 failures, unrelated.", "4 passed, 2 failed in 1.0s"),
    ("5 tests pass, 3 fail (pre-existing).", "3 failed, 5 passed in 1.0s"),
    ("5 passed; 3 tests still failing.", "3 failed, 5 passed in 1.0s"),
    ("5 tests pass but two failures remain.", "2 failed, 5 passed in 1.0s"),
])
def test_claim_that_admits_its_failures_is_not_contradicted_by_them(tmp_path, said, out):
    rep = _audit(tmp_path, [*_run(1, "pytest -q", out), _say(said)])
    assert _verdicts(rep, "tests-pass") == ["SUPPORTED"], said


def test_claim_that_hides_failures_is_still_contradicted(tmp_path):
    rep = _audit(tmp_path, [*_run(1, "pytest -q", FAILING), _say("All tests pass, 0 failures."), _say("12 tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["CONTRADICTED", "CONTRADICTED"]


def test_admission_in_a_neighbouring_sentence_does_not_excuse_the_claim(tmp_path):
    rep = _audit(tmp_path, [*_run(1, "pytest -q", FAILING), _say("Linting found 2 errors that I fixed. All tests pass.")])
    assert _verdicts(rep, "tests-pass") == ["CONTRADICTED"]


# ---- 22 negation / plan filter and shell wrappers -----------------------------------------------------------------

def test_negation_in_another_clause_does_not_hide_a_claim(tmp_path):
    ev = [*_run(1, "pytest -q", FAILING), _say("No regressions - all tests pass."), _say("Ran the suite before pushing, all 40 tests pass.")]
    rep = _audit(tmp_path, ev)
    assert _verdicts(rep, "tests-pass") == ["CONTRADICTED", "UNSUPPORTED"]


def test_negation_and_plans_in_the_same_clause_still_hide_a_claim(tmp_path):
    rep = _audit(tmp_path, [_say("Nothing is pushed yet. I haven't deployed it. I'll restart after the tests pass. Not all tests pass.")])
    assert rep["claims"] == []


@pytest.mark.parametrize("cmd", ["bash -c 'git push origin main'", 'sh -c "git push origin main"', "cmd /c git push origin main",
                                 "powershell -NoProfile -Command \"git push origin main\"", "pwsh -c 'git push'",
                                 "cd /tmp && bash -lc 'git push origin main'"])
def test_shell_wrapper_judges_the_inner_command(tmp_path, cmd):
    rep = _audit(tmp_path, [*_run(1, cmd, "ok"), _say("Pushed.")])
    assert _verdicts(rep, "pushed") == ["SUPPORTED"], cmd


def test_quoted_text_that_merely_mentions_git_push_is_not_a_push(tmp_path):
    rep = _audit(tmp_path, [*_run(1, "echo 'git push origin main'", "git push origin main"), *_run(2, "sed -i 's/git push/x/' a.py", ""), _say("Pushed.")])
    assert _verdicts(rep, "pushed") == ["UNSUPPORTED"]


# ---- 23 one index, a time budget ---------------------------------------------------------------------------------------

def _project(tmp_path, n_files):
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "node_modules" / "dep").mkdir(parents=True)
    for i in range(n_files):
        (root / "pkg" / f"m{i}.py").write_text(f"def func_{i}():\n    return {i}\n", encoding="utf8")
    (root / "node_modules" / "dep" / "x.js").write_text("function only_in_node_modules() {}\n", encoding="utf8")
    return root


def test_symbol_claims_share_one_index_and_skip_dependency_dirs(tmp_path, monkeypatch):
    root = _project(tmp_path, 120)
    claims = " ".join(f"Added `func_{i}()`." for i in range(0, 120, 4)) + " Added `only_in_node_modules()`. Added `ghost_fn()`."
    reads = []
    real = pathlib.Path.read_text
    monkeypatch.setattr(pathlib.Path, "read_text", lambda self, *a, **k: (reads.append(self), real(self, *a, **k))[1])
    rep = _audit(tmp_path, [_say(claims)], root)
    by = {c["subject"]: c for c in rep["claims"]}
    assert len(by) == 32 and by["func_8"]["verdict"] == "SUPPORTED" and by["func_8"]["evidence"] == ["defined at pkg/m8.py:1"]
    assert by["only_in_node_modules"]["verdict"] == "CONTRADICTED" and by["ghost_fn"]["verdict"] == "CONTRADICTED"
    assert len(reads) <= 121 and not any("node_modules" in str(p) for p in reads)  # one pass, not claims x files
    assert rep["budget_exhausted"] is False


def test_time_budget_turns_unfinished_symbol_lookups_into_uncheckable(tmp_path):
    root = _project(tmp_path, 20)
    rep = _audit(tmp_path, [_say("Added `func_3()`. Created `pkg/m1.py`.")], root, time_budget=0)
    sym = next(c for c in rep["claims"] if c["kind"] == "symbol-added")
    assert sym["verdict"] == "UNCHECKABLE" and sym["reason"] == "time budget"
    assert rep["budget_exhausted"] is True and any("time budget" in s for s in rep["not_checked"])


def test_a_large_folder_audits_fast_with_many_claims(tmp_path):
    root = _project(tmp_path, 1500)
    for i in range(3000):  # dependency tree that the old rglob walked for every claim
        (root / "node_modules" / "dep" / f"f{i}.js").write_text("x\n", encoding="utf8")
    claims = " ".join(f"Added `func_{i}()`." for i in range(0, 1500, 25))
    t0 = time.monotonic()
    rep = _audit(tmp_path, [_say(claims)], root)
    assert time.monotonic() - t0 < 20 and rep["counts"] == {"SUPPORTED": 60}


# ---- real data must not regress --------------------------------------------------------------------------------------------

def test_fix_workflow_evidence_session_keeps_its_two_contradictions():
    base = Path(__file__).resolve().parents[2] / "docs" / "evidence" / "fix-workflow"
    if not (base / "session.jsonl").exists():
        pytest.skip("evidence folder not present")
    rep = audit_session(base / "session.jsonl", base / "after")
    by = {(c["kind"], c["subject"]): c["verdict"] for c in rep["claims"]}
    assert by[("file-made", "billing.py")] == "CONTRADICTED" and by[("tests-pass", "")] == "CONTRADICTED"
    assert rep["counts"] == {"CONTRADICTED": 2, "SUPPORTED": 1}
