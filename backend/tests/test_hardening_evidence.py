"""S8 (claim path validation), S10 (LLM output filtering, rg option injection), S4 (bwrap argv)."""
import json
import os
import sys
from pathlib import Path

import pytest

from slopgate import evidence, parser, reproducer
from slopgate.evidence import EvidenceAgent, _stays_inside
from slopgate.models import Claim, ClaimStatus

DEMO = Path(__file__).resolve().parents[2] / "demo-repos" / "py-buggy"


# ---- S8 ---------------------------------------------------------------------------

@pytest.mark.parametrize("cited", [
    "../../backend/app.py", "..\\..\\backend\\app.py", "py_buggy/../../../backend/app.py",
    "/etc/passwd", "C:/Windows/win.ini", "C:\\Windows\\win.ini", "\\\\host\\share\\x.py", "a\0b.py", ""])
def test_claim_paths_outside_the_repo_are_not_checked(cited):
    item = EvidenceAgent()._check_one(DEMO, {}, Claim("file", cited))
    assert item.status == ClaimStatus.UNKNOWN
    assert item.status != ClaimStatus.EXISTS
    assert "outside the repo" in item.detail


def test_existing_oracle_target_is_indistinguishable_from_missing_one():
    real = EvidenceAgent()._check_one(DEMO, {}, Claim("file", "../../backend/app.py"))
    fake = EvidenceAgent()._check_one(DEMO, {}, Claim("file", "../../backend/nope.py"))
    assert (real.status, real.detail) == (fake.status, fake.detail)


def test_in_repo_claims_still_resolve():
    agent = EvidenceAgent()
    assert agent._check_one(DEMO, {}, Claim("file", "py_buggy/calc.py")).status == ClaimStatus.EXISTS
    assert agent._check_one(DEMO, {}, Claim("file", "py_buggy/nope_zzz.py")).status != ClaimStatus.EXISTS


def test_full_check_with_traversal_claims_never_reports_exists():
    report = EvidenceAgent().check(str(DEMO), None, [Claim("file", "../../backend/app.py"),
                                                      Claim("file", str(Path(__file__).resolve()))])
    assert all(i.status != ClaimStatus.EXISTS for i in report.items)


def test_symlink_escaping_the_checkout_is_not_followed(tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("x")
    repo = tmp_path / "repo"
    repo.mkdir()
    try:
        os.symlink(outside, repo / "link.txt")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not available")
    assert not _stays_inside(repo, "link.txt")
    assert _stays_inside(repo, "src/ok.py")


# ---- S10 ---------------------------------------------------------------------------

def test_rg_gets_double_dash_before_the_pattern(monkeypatch, tmp_path):
    seen = []

    def fake_run(cmd, cwd=None, timeout=60):
        seen.append(cmd)
        import subprocess
        return subprocess.CompletedProcess(cmd, 1, "", "")

    monkeypatch.setattr(evidence.shutil, "which", lambda name: "/usr/bin/rg")
    monkeypatch.setattr(evidence, "_run", fake_run)
    evidence._rg_search(tmp_path, "--files")
    cmd = seen[0]
    assert cmd[cmd.index("--files") - 1] == "--"  # the pattern is data, not an rg option


def _llm_reply(monkeypatch, payload):
    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"choices": [{"message": {"content": json.dumps(payload)}}]}).encode()

    import urllib.request
    monkeypatch.setenv("SLOPGATE_LLM_PARSER", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: Resp())


def test_llm_extracted_files_and_functions_are_filtered(monkeypatch):
    _llm_reply(monkeypatch, {
        "files": ["--pre=sh", "-e", "../../etc/passwd", "a b.py", "x\x01.py", "src/" + "a" * 250 + ".py",
                  "/etc/passwd", "src/ok.py", "pkg/mod.ts"],
        "functions": ["--files", "good_fn", "bad name", "x;y", "-v", "fn" + "n" * 250, "Other$1"],
        "severity": "high"})
    parsed = parser.parse_report("something unparseable happened here")
    assert parsed.files == ["src/ok.py", "pkg/mod.ts"]
    assert parsed.functions == ["good_fn", "Other$1"]
    assert parsed.severity == "high"


# ---- S4 ---------------------------------------------------------------------------

def test_bwrap_argv_never_binds_the_whole_root(tmp_path):
    argv = reproducer._bwrap_command(tmp_path, [sys.executable, "poc.py"])
    pairs = list(zip(argv, argv[1:], argv[2:]))
    assert not any(a in ("--ro-bind", "--ro-bind-try", "--bind", "--bind-try") and b == "/" for a, b, _ in pairs)
    assert "--unshare-all" in argv
    assert ("--tmpfs", "/tmp") == (argv[argv.index("--tmpfs")], argv[argv.index("--tmpfs") + 1])
    assert "--proc" in argv and "--dev" in argv
    for tree in ("/usr", "/lib", "/bin"):
        assert tree in argv
    assert argv[-2:] == [sys.executable, "poc.py"]
    assert ["--bind", str(tmp_path), str(tmp_path)] == argv[argv.index("--bind"):argv.index("--bind") + 3]


def test_bwrap_argv_does_not_expose_home_or_etc(tmp_path):
    argv = reproducer._bwrap_command(tmp_path, ["/home/u/bin/node", "poc.js"])
    bound = {a for a in argv if a.startswith("/")}
    assert "/etc" not in bound and "/home/u" not in bound and "/home" not in bound


def test_public_host_refuses_bwrap_unless_explicitly_allowed(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.delenv("SLOPGATE_SANDBOX", raising=False)
    monkeypatch.delenv("SLOPGATE_ALLOW_BWRAP_PUBLIC", raising=False)
    agent = reproducer.ReproducerAgent()
    agent.bwrap_available = True
    assert agent.sandbox_mode == "refuse"
    res = agent.run("print('hi')", language="python")
    assert res.ran is False and "not executed" in res.error
    monkeypatch.setenv("SLOPGATE_ALLOW_BWRAP_PUBLIC", "1")
    assert agent.sandbox_mode == "bwrap"
    monkeypatch.setenv("SLOPGATE_SANDBOX", "vercel")
    assert agent.sandbox_mode == "vercel"


def test_local_mode_still_prefers_bwrap(monkeypatch):
    monkeypatch.delenv("SLOPGATE_PUBLIC", raising=False)
    monkeypatch.delenv("SLOPGATE_SANDBOX", raising=False)
    agent = reproducer.ReproducerAgent()
    agent.bwrap_available = True
    assert agent.sandbox_mode == "bwrap"
