"""Tests for the SlopGate Chaos Monkey.

Unit tests use stdlib fake servers; the two integration tests start the
real broker (a few seconds each). Run from the SlopGate repo root:

    backend/.venv/bin/python -m pytest chaos/tests -v
"""

from __future__ import annotations

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from chaos import monkey
from chaos.cli import main as cli_main
from chaos.monkey import (
    FaultProxy,
    RespStub,
    Server,
    first_failure,
    free_port,
    probe,
    probe_all,
    scenario_kill_redis,
    scenario_kill_server,
)


# ------------------------------------------------------- helpers


def _fake_upstream(status_map: dict | None = None) -> ThreadingHTTPServer:
    """A stdlib server that answers 200 JSON, or a mapped status per path."""
    status_map = status_map or {}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _answer(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            status = status_map.get(self.path, 200)
            body = json.dumps({"path": self.path, "ok": status == 200}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = _answer
        do_POST = _answer

        def log_message(self, *args):
            pass

    ThreadingHTTPServer.daemon_threads = True
    server = ThreadingHTTPServer(("127.0.0.1", free_port()), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# ------------------------------------------------------- unit tests


def test_free_port_is_bindable():
    port = free_port()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))  # would raise if not free


def test_first_failure_picks_first_non_ok():
    probes = [
        {"endpoint": "GET /a", "ok": True},
        {"endpoint": "GET /b", "ok": False, "status": 500},
        {"endpoint": "GET /c", "ok": False, "status": None},
    ]
    assert first_failure(probes)["endpoint"] == "GET /b"
    assert first_failure([{"endpoint": "GET /a", "ok": True}]) is None


def test_probe_records_status_and_latency():
    upstream = _fake_upstream({"/boom": 500})
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{upstream.server_port}",
                          timeout=5.0, trust_env=False) as client:
            good = probe(client, "GET", "/fine", None)
            bad = probe(client, "GET", "/boom", None)
            down = probe(client, "GET", "/fine", None)  # still up
        assert good["ok"] is True and good["status"] == 200
        assert good["latency_ms"] >= 0
        assert bad["ok"] is False and bad["status"] == 500
        assert down["ok"] is True
    finally:
        upstream.shutdown()


def test_probe_reports_connection_error_not_crash():
    with httpx.Client(base_url="http://127.0.0.1:1", timeout=1.0, trust_env=False) as client:
        result = probe(client, "GET", "/health/live", None)
    assert result["ok"] is False
    assert result["status"] is None
    assert "ConnectError" in result["error"]


def test_latency_proxy_delays_and_passes_through():
    upstream = _fake_upstream()
    proxy = FaultProxy(f"http://127.0.0.1:{upstream.server_port}",
                       mode="latency", delay_s=0.5)
    proxy.start()
    try:
        started = time.monotonic()
        with httpx.Client(base_url=proxy.base_url, timeout=5.0, trust_env=False) as client:
            resp = client.get("/fine")
        elapsed = time.monotonic() - started
        assert resp.status_code == 200
        assert resp.json()["path"] == "/fine"
        assert elapsed >= 0.5
    finally:
        proxy.stop()
        upstream.shutdown()


def test_drop_proxy_drops_every_nth_request():
    upstream = _fake_upstream()
    proxy = FaultProxy(f"http://127.0.0.1:{upstream.server_port}",
                       mode="drop", drop_every=2)
    proxy.start()
    try:
        outcomes = []
        with httpx.Client(base_url=proxy.base_url, timeout=5.0, trust_env=False) as client:
            for _ in range(4):
                try:
                    outcomes.append(client.get("/fine").status_code == 200)
                except Exception:
                    outcomes.append(False)
        # Deterministic: requests 1 and 3 pass, 2 and 4 are dropped.
        assert outcomes == [True, False, True, False]
    finally:
        proxy.stop()
        upstream.shutdown()


def test_resp_stub_speaks_redis_py():
    import redis

    stub = RespStub()
    stub.start()
    try:
        client = redis.Redis.from_url(
            f"redis://127.0.0.1:{stub.port}/0",
            socket_connect_timeout=2, socket_timeout=2, decode_responses=True)
        assert client.ping() is True
        assert client.setex("k1", 60, '{"a": 1}') is True
        assert client.get("k1") == '{"a": 1}'
        assert "k1" in stub.keys()
        assert client.delete("k1") == 1
        assert client.get("k1") is None
    finally:
        stub.stop()


def test_cli_list_and_unknown_scenario():
    assert cli_main(["list"]) == 0
    assert cli_main(["run", "--scenarios", "no-such-scenario"]) == 1


# ------------------------------------------------------- integration tests
# These start the real broker. Slow (seconds each) but they are the point:
# the tool must actually kill and recover a real SlopGate instance.


def test_scenario_kill_server_end_to_end():
    result = scenario_kill_server()
    baseline = result["baseline"]
    assert all(p["ok"] for p in baseline), baseline
    after = result["after_fault"]
    assert all(not p["ok"] for p in after), after
    assert result["broke_first"]["endpoint"] == "GET /health/live"
    assert result["recovery"]["fully_recovered"] is True
    assert result["recovery"]["recovered_in_s"] > 0
    assert all(p["ok"] for p in result["recovery"]["after_restart"])


def test_scenario_kill_redis_end_to_end():
    result = scenario_kill_redis()
    before = result["recovery"]["ready_redis_before"]
    assert before.get("status") == "ok", before
    assert before.get("backend") == "redis", before
    # The diagnose probe in the baseline populated the stub cache.
    assert result["recovery"]["cache_keys_in_stub_before_kill"] >= 1
    after = result["recovery"]["ready_redis_after"]
    assert after.get("status") == "degraded", after
    assert after.get("backend") == "memory", after
    # Nothing user-visible broke: the fallback held.
    assert result["broke_first"] is None, result["after_fault"]
    assert all(p["ok"] for p in result["after_fault"])


def test_server_start_stop_roundtrip():
    server = Server()
    server.start()
    try:
        assert probe_all(server.base_url)[0]["ok"] is True
    finally:
        server.stop()
