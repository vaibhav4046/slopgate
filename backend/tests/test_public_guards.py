"""Public-host guards: what an internet-facing broker must refuse."""
import threading

import pytest
from fastapi.testclient import TestClient

from app import app
from slopgate.guard import (GuardError, RateLimiter, check_public_host,
                            check_repo_path, check_repo_url)
from slopgate.judge import JudgeAgent, ReceiptLog
from slopgate.models import Verdict, VerdictLabel
from slopgate.reproducer import ReproducerAgent

client = TestClient(app)


def test_demo_repo_paths_allowed_everything_else_refused():
    check_repo_path("demo-repos/py-buggy")
    for bad in ("/", "..", "demo-repos/../backend", "C:/Windows"):
        with pytest.raises(GuardError):
            check_repo_path(bad)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "169.254.169.254", "10.0.0.1"])
def test_private_and_metadata_hosts_refused(host):
    with pytest.raises(GuardError):
        check_public_host(host)


def test_repo_url_must_be_https_git_url():
    for bad in ("/etc", "file:///etc", "http://github.com/a/b", "https://127.0.0.1/a/b"):
        with pytest.raises(GuardError):
            check_repo_url(bad)


def test_rate_limiter_blocks_after_limit():
    lim = RateLimiter(limit=2)
    assert lim.allow("ip") and lim.allow("ip")
    assert not lim.allow("ip")
    assert lim.allow("other-ip")


def test_public_api_refuses_server_paths_and_private_urls(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    r = client.post("/api/v1/reports", json={
        "report_text": "x", "repo_url": "x", "repo_path": "/"})
    assert r.status_code == 400 and "demo repos" in r.json()["detail"]
    r = client.post("/api/v1/reports", json={"report_text": "x", "repo_url": "/etc"})
    assert r.status_code == 400
    r = client.post("/api/v1/diagnose", json={"url": "http://127.0.0.1:8000/"})
    assert r.status_code == 400 and "non-public" in r.json()["detail"]


def test_oversized_report_rejected():
    r = client.post("/api/v1/reports", json={
        "report_text": "a" * 50_001, "repo_url": "https://github.com/a/b"})
    assert r.status_code == 422


def test_public_host_without_sandbox_never_runs_poc(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.delenv("SLOPGATE_SANDBOX", raising=False)
    agent = ReproducerAgent()
    agent.bwrap_available = False
    res = agent.run("print('hi')", language="python")
    assert agent.sandbox_mode == "refuse"
    assert res.ran is False and "not executed" in res.error


def test_receipt_chain_survives_concurrent_signing(tmp_path):
    judge = JudgeAgent(receipt_log=ReceiptLog(tmp_path / "r.jsonl"))

    def sign(i):
        v = Verdict(id=f"SG-{i}", title="t", report_text=f"r{i}",
                    repo_url="u", commit=None, label=VerdictLabel.UNCONFIRMED,
                    confidence=0.0, confidence_breakdown={})
        judge.sign(v)

    threads = [threading.Thread(target=sign, args=(i,)) for i in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    lines = judge.receipt_log.path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 16
    ok, why = judge.receipt_log.verify_chain()
    assert ok, why


def test_no_git_host_verifies_seeded_commit_from_shipped_history(monkeypatch):
    """Hosted broker has no git: a seeded demo repo's pinned commit is
    checked against backend/data/repo_commits.txt; unknown stays unknown."""
    import shutil
    from pathlib import Path

    from slopgate import evidence

    monkeypatch.setattr(evidence.shutil, "which",
                        lambda name, *a, **k: None if name == "git" else shutil.which(name, *a, **k))
    demo = Path(__file__).resolve().parents[2] / "demo-repos" / "py-buggy"
    shipped = evidence._HISTORY_FILE.read_text().split()
    assert evidence.repo_has_commit(demo, shipped[-1]) is True
    assert evidence.repo_has_commit(demo, "deadbeef" * 5) is None
    assert evidence.repo_has_commit(Path("/tmp"), shipped[-1]) is None


def test_concurrent_acquire_of_same_repo_clones_once(monkeypatch, tmp_path):
    """Two requests for the same repo used to rmtree each other's clone."""
    import threading
    import time

    from slopgate import evidence

    calls = []

    def fake_fetch(repo_url, commit):
        calls.append(commit)
        dest = tmp_path / "clone"
        time.sleep(0.2)  # widen the race window
        dest.mkdir()
        return dest, None

    monkeypatch.setattr(evidence, "_fetch_remote", fake_fetch)
    evidence._CACHE.clear()
    results = []
    threads = [threading.Thread(target=lambda: results.append(
        evidence.acquire_repo("https://github.com/example/repo", "abc1234")))
        for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1
    assert len({str(p) for p, _ in results}) == 1 and all(e is None for _, e in results)


def test_rebuild_endpoint_guards_and_returns_brand(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    r = client.post("/api/v1/rebuild", json={"url": "http://127.0.0.1:8000/"})
    assert r.status_code == 400 and "non-public" in r.json()["detail"]
    assert client.post("/api/v1/rebuild", json={}).status_code == 400
    r = client.post("/api/v1/rebuild", json={"html": "<h1>Acme turns meeting notes into tasks</h1>"
                                                     "<p>Trusted by 10,000+ teams.</p>"})
    assert r.status_code == 200
    body = r.json()
    assert body["kept"]["headline"] == "Acme turns meeting notes into tasks"
    assert "10,000" not in body["html"] and body["assets"]["mark.svg"].startswith("<svg")
