"""S3 (git clone redirects), S13 (NAT64, /health/ready), S7 (client IP), S11 (public notice)."""
import http.server
import shutil
import subprocess
import threading

import pytest
from fastapi.testclient import TestClient

import app as appmod
from slopgate import evidence, guard
from slopgate.guard import GuardError, RateLimiter, _is_public_addr, check_public_host

client = TestClient(appmod.app)


# ---- S3 ---------------------------------------------------------------------------

def test_clone_config_public_is_https_only_without_redirects():
    cfg = evidence._clone_config(public=True)
    pairs = [cfg[i + 1] for i in range(0, len(cfg), 2) if cfg[i] == "-c"]
    assert {"http.followRedirects=false", "protocol.allow=never", "protocol.https.allow=always",
            "protocol.file.allow=never"} <= set(pairs)


def test_clone_config_local_keeps_other_protocols_but_never_file():
    pairs = evidence._clone_config(public=False)[1::2]
    assert "protocol.file.allow=never" in pairs and "protocol.allow=never" not in pairs


def test_fetch_remote_passes_hardening_flags_to_git_clone(monkeypatch, tmp_path):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(evidence, "_CACHE_ROOT", tmp_path)
    monkeypatch.setattr(evidence.shutil, "which", lambda name: "/usr/bin/git")
    seen = []

    def fake_run(cmd, cwd=None, timeout=60):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, "", "stop here")

    monkeypatch.setattr(evidence, "_run", fake_run)
    evidence._fetch_remote("https://example.com/a/b", None)
    cmd = seen[0]
    assert "http.followRedirects=false" in cmd and "protocol.https.allow=always" in cmd
    assert cmd.index("--") < cmd.index("https://example.com/a/b")  # a URL can never be an option


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")
def test_git_clone_does_not_follow_a_redirect_to_an_internal_url(tmp_path):
    internal_hits = []

    class Internal(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            internal_hits.append(self.path)
            self.send_response(404)
            self.end_headers()

        log_message = lambda *a: None

    internal = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Internal)

    class Redirector(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{internal.server_port}/internal-secret")
            self.end_headers()

        log_message = lambda *a: None

    outer = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirector)
    for srv in (internal, outer):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    env = {"PATH": __import__("os").environ["PATH"], "NO_PROXY": "*", "GIT_TERMINAL_PROMPT": "0",
           "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")}
    url = f"http://127.0.0.1:{outer.server_port}/repo.git"

    def clone(*extra):
        return subprocess.run(["git", *evidence._clone_config(public=True), *extra, "clone", "--quiet",
                               "--", url, str(tmp_path / "dest")],
                              capture_output=True, text=True, timeout=60, env=env)

    try:
        # Public config + http re-allowed only so the redirect itself can be observed.
        clone("-c", "protocol.http.allow=always")
        assert internal_hits == []
        # Control: the same clone WITHOUT followRedirects=false does reach the internal URL.
        clone("-c", "protocol.http.allow=always", "-c", "http.followRedirects=true")
        assert internal_hits, "test setup is wrong: git did not follow the redirect in the control run"
    finally:
        internal.shutdown()
        outer.shutdown()


# ---- S13 ---------------------------------------------------------------------------

@pytest.mark.parametrize("addr,public", [
    ("64:ff9b::7f00:1", False),      # NAT64 -> 127.0.0.1
    ("64:ff9b::a00:1", False),       # NAT64 -> 10.0.0.1
    ("64:ff9b::a9fe:a9fe", False),   # NAT64 -> 169.254.169.254
    ("64:ff9b:1::1", False),         # local-use NAT64 prefix
    ("::ffff:127.0.0.1", False),
    ("2002:7f00:1::", False),        # 6to4 -> 127.0.0.1
    ("64:ff9b::808:808", True),      # NAT64 -> 8.8.8.8
    ("8.8.8.8", True),
    ("2606:4700:4700::1111", True),
    ("::1", False),
])
def test_embedded_ipv4_in_ipv6_is_checked(addr, public):
    import ipaddress
    assert _is_public_addr(ipaddress.ip_address(addr)) is public


def test_check_public_host_refuses_a_nat64_mapped_private_address(monkeypatch):
    monkeypatch.setattr(guard.socket, "getaddrinfo",
                        lambda *a, **k: [(10, 1, 6, "", ("64:ff9b::7f00:1", 0, 0, 0))])
    with pytest.raises(GuardError):
        check_public_host("nat64.example")


def test_health_ready_public_mode_leaks_no_internals(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    body = client.get("/health/ready").json()
    assert set(body) == {"status", "ready", "cache_ok", "database_ok"}
    assert body["status"] in ("ok", "degraded")
    assert "localhost" not in str(body) and "6379" not in str(body)


def test_health_ready_local_mode_keeps_the_detail(monkeypatch):
    monkeypatch.delenv("SLOPGATE_PUBLIC", raising=False)
    assert "dependencies" in client.get("/health/ready").json()


# ---- S7 ---------------------------------------------------------------------------

def test_rotating_the_first_forwarded_for_entry_does_not_evade_the_limit(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(appmod, "_limiter", RateLimiter(2))
    codes = [client.post("/api/v1/rebuild", json={"html": f"<p>page {i}</p>"},
                         headers={"x-forwarded-for": f"198.51.100.{i}, 203.0.113.9"}).status_code
             for i in range(4)]
    assert codes == [200, 200, 429, 429]


def test_platform_headers_win_over_forwarded_for(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(appmod, "_limiter", RateLimiter(1))
    post = lambda **h: client.post("/api/v1/rebuild", json={"html": "<p>hi there</p>"}, headers=h).status_code
    assert post(**{"x-vercel-forwarded-for": "192.0.2.1", "x-forwarded-for": "spoof-a"}) == 200
    assert post(**{"x-vercel-forwarded-for": "192.0.2.1", "x-forwarded-for": "spoof-b"}) == 429
    assert post(**{"x-vercel-forwarded-for": "192.0.2.2"}) == 200


# ---- S11 ---------------------------------------------------------------------------

_REPORT = ("The `divide()` function in `py_buggy/calc.py` crashes on zero.\n\n"
           "```python\nfrom py_buggy.calc import divide\ndivide(1, 0)\n```\n")
_BODY = {"report_text": _REPORT, "repo_path": "demo-repos/py-buggy",
         "repo_url": "github.com/slopgate-demo/py-buggy"}


def test_public_report_response_carries_a_visibility_notice_but_stored_row_does_not(monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(appmod, "_limiter", RateLimiter(1000))
    r = client.post("/api/v1/reports", json=_BODY)
    assert r.status_code == 201
    assert "publicly" in r.json()["public_demo_notice"] or "anyone" in r.json()["public_demo_notice"]
    stored = client.get(f"/api/v1/reports/{r.json()['id']}").json()
    assert stored["report_text"] == _REPORT and "public_demo_notice" not in stored


def test_local_report_response_has_no_notice(monkeypatch):
    monkeypatch.delenv("SLOPGATE_PUBLIC", raising=False)
    r = client.post("/api/v1/reports", json=_BODY)
    assert r.status_code == 201 and "public_demo_notice" not in r.json()
