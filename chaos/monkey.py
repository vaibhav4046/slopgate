"""SlopGate Chaos Monkey — tiny fault-injection CLI for the local broker.

Built after Netflix's Chaos Monkey, from the original post:
  Yury Izrailevsky & Ariel Tseitlin, "The Netflix Simian Army",
  Netflix Technology Blog, 19 July 2011.
  https://netflixtechblog.com/the-netflix-simian-army-16e57fbab116

Netflix's idea, in one line: "the best way to avoid failure is to fail
constantly" — break the system on purpose, in a controlled environment,
and record what breaks first. This tool does the small local version of
that for SlopGate's FastAPI broker. It never touches production, the
Vercel frontend, Postgres, or the MCP server. It only ever runs a local
broker on 127.0.0.1 and breaks that.

Scenarios (each maps to a simian from the post, except kill-redis):
  kill-server    Chaos Monkey  — SIGKILL the broker process, see what
                                 breaks first, measure time to recover.
  latency        Latency Monkey — a proxy adds a fixed delay to every
                                 response; probes run with a short client
                                 timeout (1s) and then a generous one (5s).
  drop-requests  Latency Monkey, big-delay variant — a proxy drops every
                                 Nth request without answering, simulating
                                 a node/service going dark.
  kill-redis     Not a Netflix simian. Tests SlopGate's own design goal
                 from the same post — "graceful degradation on dependency
                 failures": the broker's cache falls back to memory when
                 Redis dies. Because no real Redis exists in this VM, the
                 "Redis" here is a minimal in-process RESP stub (PING /
                 GET / SETEX / DEL only), labelled as such everywhere.
                 It exists only to give the broker a live cache
                 connection to lose.

Every scenario records the same shape of evidence: the probes before the
fault, the probes after it, and the FIRST probe that failed — "what broke
first" — with its status code or error and latency. When nothing breaks,
broke_first is null and the report says so. Nothing here is invented.
"""

from __future__ import annotations

import json
import os
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

SLOP_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = SLOP_ROOT / "backend"
VENV_PY = BACKEND_DIR / ".venv" / "bin" / "python"
if not VENV_PY.exists():  # Windows, or deps supplied by `uv run`: use the interpreter running us
    VENV_PY = Path(sys.executable)


def _client(**kwargs) -> httpx.Client:
    """An httpx client that never reads proxy env vars.

    This VM sets NO_PROXY entries like "[::1]" that httpx cannot parse
    as URL patterns, so a plain httpx.Client() raises InvalidURL at
    construction time. The tool only ever talks to 127.0.0.1, so no
    proxy is ever needed. (SlopGate's own broker does the same:
    trust_env=False in app.py.)
    """
    return httpx.Client(trust_env=False, **kwargs)

NETFLIX_POST_URL = "https://netflixtechblog.com/the-netflix-simian-army-16e57fbab116"

# A small real diagnose payload: exercises the diagnose path and the
# cache write (setex) without touching a repo or the network.
DIAGNOSE_HTML = (
    "<html><body><h1>Revolutionary AI Tool</h1>"
    "<p>As an AI language model, this tool will 10x your workflow.</p>"
    "</body></html>"
)

# Probes run in this fixed order. The first failing probe is "what
# broke first", so the order is the claim: liveness, then API health,
# then readiness/dependencies, then real reads, then a real write path.
PROBE_ENDPOINTS: list[tuple[str, str, dict | None]] = [
    ("GET", "/health/live", None),
    ("GET", "/api/v1/health", None),
    ("GET", "/health/ready", None),
    ("GET", "/api/v1/diagnose/patterns", None),
    ("GET", "/api/v1/corpus", None),
    ("POST", "/api/v1/diagnose", {"html": DIAGNOSE_HTML}),
]


def free_port() -> int:
    """A currently-free localhost port (bind port 0, read it back)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# ---------------------------------------------------------------- probes


def probe(client: httpx.Client, method: str, path: str,
          json_body: dict | None) -> dict:
    """One probe: method + path, returning status/latency/error."""
    started = time.monotonic()
    try:
        resp = client.request(method, path, json=json_body)
        return {"endpoint": f"{method} {path}", "status": resp.status_code,
                "latency_ms": round((time.monotonic() - started) * 1000, 1),
                "ok": 200 <= resp.status_code < 300, "error": None}
    except Exception as exc:  # connection refused, timeout, disconnect...
        return {"endpoint": f"{method} {path}", "status": None,
                "latency_ms": round((time.monotonic() - started) * 1000, 1),
                "ok": False, "error": f"{type(exc).__name__}: {exc}"}


def probe_all(base_url: str, timeout: float = 5.0) -> list[dict]:
    """All probes, in order, against base_url."""
    with _client(base_url=base_url, timeout=timeout) as client:
        return [probe(client, m, p, b) for m, p, b in PROBE_ENDPOINTS]


def first_failure(probes: list[dict]) -> dict | None:
    """The first probe that did not return 2xx, or None if all passed."""
    for item in probes:
        if not item["ok"]:
            return item
    return None


def summarize(probes: list[dict]) -> str:
    ok = sum(1 for p in probes if p["ok"])
    return f"{ok}/{len(probes)} ok"


# ---------------------------------------------------------------- server


class Server:
    """A local SlopGate broker subprocess (uvicorn), managed by the tool.

    Only ever binds 127.0.0.1. `kill()` is SIGKILL — the Chaos Monkey
    way. `stop()` is a clean SIGTERM.
    """

    def __init__(self, port: int | None = None,
                 env_extra: dict[str, str] | None = None):
        self.port = port or free_port()
        self.env_extra = env_extra or {}
        self.proc: subprocess.Popen | None = None
        self._err = tempfile.NamedTemporaryFile(
            mode="w+", suffix=".log", delete=False)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self, timeout: float = 30.0) -> None:
        env = dict(os.environ)
        env.update(self.env_extra)
        cmd = [str(VENV_PY), "-m", "uvicorn", "app:app",
               "--host", "127.0.0.1", "--port", str(self.port)]
        self.proc = subprocess.Popen(
            cmd, cwd=str(BACKEND_DIR), env=env,
            stdout=subprocess.DEVNULL, stderr=self._err)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(
                    "broker exited during start; stderr tail:\n"
                    + self._stderr_tail())
            try:
                with _client(timeout=1.0) as client:
                    resp = client.get(self.base_url + "/health/live")
                if resp.status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(0.25)
        raise RuntimeError(
            f"broker did not become healthy in {timeout}s; stderr tail:\n"
            + self._stderr_tail())

    def _stderr_tail(self, lines: int = 20) -> str:
        try:
            self._err.flush()
            with open(self._err.name) as handle:
                return "".join(handle.readlines()[-lines:])
        except Exception:
            return "(stderr unreadable)"

    def wait_healthy(self, timeout: float = 30.0) -> float:
        """Poll /health/live until 200. Returns seconds waited."""
        started = time.monotonic()
        while time.monotonic() - started < timeout:
            try:
                with _client(timeout=1.0) as client:
                    if client.get(self.base_url + "/health/live").status_code == 200:
                        return round(time.monotonic() - started, 2)
            except Exception:
                pass
            time.sleep(0.25)
        raise RuntimeError("broker did not recover within "
                           f"{timeout}s; stderr tail:\n" + self._stderr_tail())

    def kill(self) -> None:
        """SIGKILL, no cleanup — the Chaos Monkey fault."""
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()

    def stop(self) -> None:
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc = None


# ------------------------------------------------------- fault proxy


def _forward(target: str, method: str, path: str,
             headers: dict, body: bytes | None) -> tuple[int, list, bytes]:
    """Forward one request to the real broker, return status/headers/body."""
    req = urllib.request.Request(
        target + path, data=body, method=method,
        headers={k: v for k, v in headers.items()
                 if k.lower() not in ("host", "connection", "content-length")})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, list(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, list(exc.headers.items()), exc.read()


class _DaemonHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that never blocks server_close() on handlers.

    The stdlib default (daemon_threads=False, block_on_close=True) makes
    server_close() join every handler thread. A handler blocked on a
    pooled keep-alive connection never returns, so close() hangs
    forever. Daemon handler threads are the fix; the process owns the
    server's lifetime, not the other way round.
    """

    daemon_threads = True
    allow_reuse_address = True


class FaultProxy:
    """A tiny localhost reverse proxy that injects one fault.

    mode "latency": sleeps delay_s before forwarding every request.
    mode "drop": closes the connection without answering every
    drop_every-th request (the client sees a disconnect, as with a
    node going dark). Anything else is passed through untouched.
    """

    def __init__(self, target_base: str, mode: str,
                 delay_s: float = 2.0, drop_every: int = 2):
        self.target = target_base
        self.mode = mode
        self.delay_s = delay_s
        self.drop_every = drop_every
        self.port = free_port()
        self._count = 0
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else None
                with proxy._lock:
                    proxy._count += 1
                    count = proxy._count
                if proxy.mode == "drop" and count % proxy.drop_every == 0:
                    # Drop: close without a response.
                    self.close_connection = True
                    return
                if proxy.mode == "latency":
                    time.sleep(proxy.delay_s)
                status, headers, resp_body = _forward(
                    proxy.target, self.command, self.path,
                    dict(self.headers), body)
                self.send_response(status)
                for key, value in headers:
                    if key.lower() not in ("connection", "transfer-encoding",
                                           "content-length"):
                        self.send_header(key, value)
                self.send_header("Content-Length", str(len(resp_body)))
                self.end_headers()
                try:
                    self.wfile.write(resp_body)
                except (BrokenPipeError, ConnectionResetError):
                    # The client gave up (e.g. its timeout fired while the
                    # latency fault was still delaying the response) and
                    # closed the socket. That is the fault working, not a
                    # proxy bug — stay quiet about it.
                    pass

            do_GET = _handle
            do_POST = _handle

            def log_message(self, *args):  # keep the console quiet
                pass

        self._server = _DaemonHTTPServer(("127.0.0.1", self.port), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


# ------------------------------------------------------- RESP stub
# A minimal in-process Redis stand-in (RESP2, PING/GET/SET/SETEX/DEL).
# It is NOT Redis. It exists only because no real Redis exists in this
# VM, so the broker can have a live cache connection to lose. The
# broker's cache client (redis-py) only ever issues those four
# commands, plus HELLO/CLIENT SETINFO at connect time, which it
# tolerates failing (it falls back to RESP2).


class _DaemonTCPServer(socketserver.ThreadingTCPServer):
    """ThreadingTCPServer that never blocks server_close() on handlers.

    Same reason as _DaemonHTTPServer: the stdlib default joins every
    non-daemon handler thread on close, and a RESP handler blocked in
    readline() on a pooled redis-py connection never returns.
    """

    daemon_threads = True
    allow_reuse_address = True


class RespStub:
    """Minimal RESP2 stub: PING, GET, SET, SETEX, DEL. Labelled a stub."""

    def __init__(self, port: int | None = None):
        self.port = port or free_port()
        self._store: dict[str, bytes] = {}
        self._lock = threading.Lock()
        self._conns: set[socket.socket] = set()
        self._server: socketserver.ThreadingTCPServer | None = None
        self._thread: threading.Thread | None = None

    def keys(self) -> list[str]:
        with self._lock:
            return sorted(self._store)

    def start(self) -> None:
        stub = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                # Track the live connection: stop() must close it, or the
                # broker's pooled redis-py connection keeps answering
                # PINGs on it and the cache never notices the stub died.
                with stub._lock:
                    stub._conns.add(self.request)
                try:
                    reader = self.request.makefile("rb")
                    while True:
                        args = self._read_command(reader)
                        if args is None:
                            return
                        cmd = args[0].decode(errors="replace").upper() if args else ""
                        if cmd == "PING":
                            self.request.sendall(b"+PONG\r\n")
                        elif cmd == "GET" and len(args) == 2:
                            with stub._lock:
                                value = stub._store.get(args[1].decode())
                            if value is None:
                                self.request.sendall(b"$-1\r\n")
                            else:
                                self.request.sendall(
                                    b"$%d\r\n%s\r\n" % (len(value), value))
                        elif cmd == "SETEX" and len(args) == 4:
                            with stub._lock:
                                stub._store[args[1].decode()] = args[3]
                            self.request.sendall(b"+OK\r\n")
                        elif cmd == "SET" and len(args) >= 3:
                            with stub._lock:
                                stub._store[args[1].decode()] = args[2]
                            self.request.sendall(b"+OK\r\n")
                        elif cmd == "DEL":
                            removed = 0
                            with stub._lock:
                                for key in args[1:]:
                                    if stub._store.pop(key.decode(), None) is not None:
                                        removed += 1
                            self.request.sendall(b":%d\r\n" % removed)
                        else:
                            self.request.sendall(b"-ERR unknown command\r\n")
                finally:
                    with stub._lock:
                        stub._conns.discard(self.request)

            @staticmethod
            def _read_command(reader):
                line = reader.readline()
                if not line:
                    return None
                line = line.strip()
                if line.startswith(b"*"):
                    try:
                        count = int(line[1:])
                    except ValueError:
                        return None
                    args = []
                    for _ in range(count):
                        header = reader.readline().strip()
                        if not header.startswith(b"$"):
                            return None
                        try:
                            size = int(header[1:])
                        except ValueError:
                            return None
                        if size < 0:
                            args.append(None)
                            continue
                        data = reader.read(size)
                        reader.read(2)  # trailing CRLF
                        args.append(data)
                    return args
                return [line] if line else None

        self._server = _DaemonTCPServer(("127.0.0.1", self.port), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Kill the stub: this is the fault — the cache connection dies.

        Closing the listener is not enough: the broker holds a pooled
        redis-py connection, and the handler thread for it would keep
        answering PINGs on the open socket. So every live connection
        is shut down too — that is what "the cache died" means.
        """
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        with self._lock:
            conns = list(self._conns)
        for conn in conns:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                conn.close()
            except OSError:
                pass


# ------------------------------------------------------- scenarios


def _ready_redis(base_url: str) -> dict:
    """The /health/ready redis block, or {} if unreadable."""
    try:
        with _client(base_url=base_url, timeout=5.0) as client:
            resp = client.get("/health/ready")
        return resp.json().get("dependencies", {}).get("redis", {})
    except Exception:
        return {}


def scenario_kill_server() -> dict:
    """Chaos Monkey: SIGKILL the broker, probe, restart, measure recovery."""
    server = Server()
    server.start()
    try:
        baseline = probe_all(server.base_url)
        server.kill()
        after = probe_all(server.base_url)
        broke = first_failure(after)
        started = time.monotonic()
        server.start()
        recovered_in = round(time.monotonic() - started, 2)
        after_restart = probe_all(server.base_url)
        return {
            "scenario": "kill-server",
            "netflix_ref": "Chaos Monkey — randomly disables production instances",
            "fault": "SIGKILL to the uvicorn broker process",
            "baseline": baseline,
            "after_fault": after,
            "broke_first": broke,
            "recovery": {"recovered_in_s": recovered_in,
                         "after_restart": after_restart,
                         "fully_recovered": first_failure(after_restart) is None},
            "notes": ["Every endpoint fails at once once the process is "
                      "dead; the liveness probe is simply the first in line.",
                      "Recovery is a cold restart: uvicorn + module import "
                      "+ dedup seeding."],
        }
    finally:
        server.stop()


def scenario_latency(delay_s: float = 2.0) -> dict:
    """Latency Monkey: every response delayed; short vs generous timeout."""
    server = Server()
    server.start()
    proxy = FaultProxy(server.base_url, mode="latency", delay_s=delay_s)
    proxy.start()
    try:
        baseline = probe_all(server.base_url)
        short = probe_all(proxy.base_url, timeout=1.0)
        broke_short = first_failure(short)
        generous = probe_all(proxy.base_url, timeout=5.0)
        broke_generous = first_failure(generous)
        latencies = [p["latency_ms"] for p in generous if p["ok"]]
        return {
            "scenario": "latency",
            "netflix_ref": "Latency Monkey — induces artificial delays and "
                           "measures if upstream services respond appropriately",
            "fault": f"proxy adds {delay_s}s to every response",
            "baseline": baseline,
            "after_fault": short,
            "broke_first": broke_short,
            "recovery": {"with_timeout_5s": generous,
                         "broke_first_with_timeout_5s": broke_generous,
                         "median_latency_ms_with_timeout_5s": (
                             sorted(latencies)[len(latencies) // 2]
                             if latencies else None)},
            "notes": [f"With a 1s client timeout every probe times out; "
                      f"with a 5s timeout nothing breaks, it just takes "
                      f"~{delay_s}s per call. The breakage is a client-"
                      f"timeout property, not a server failure."],
        }
    finally:
        proxy.stop()
        server.stop()


def scenario_drop_requests(drop_every: int = 2) -> dict:
    """Partial outage: the proxy drops every Nth request without answering."""
    server = Server()
    server.start()
    proxy = FaultProxy(server.base_url, mode="drop", drop_every=drop_every)
    proxy.start()
    try:
        baseline = probe_all(server.base_url)
        rounds = [probe_all(proxy.base_url) for _ in range(4)]
        flat = [p for round_probes in rounds for p in round_probes]
        broke = first_failure(flat)
        ok = sum(1 for p in flat if p["ok"])
        return {
            "scenario": "drop-requests",
            "netflix_ref": "Latency Monkey, big-delay variant — simulate a "
                           "node/service downtime without bringing instances down",
            "fault": f"proxy drops every {drop_every}nd request (connection "
                     "closed, no response)",
            "baseline": baseline,
            "after_fault": flat,
            "broke_first": broke,
            "recovery": {"probes_total": len(flat), "probes_ok": ok,
                         "success_rate": round(ok / len(flat), 2) if flat else None},
            "notes": ["Drops are deterministic (every Nth request), so the "
                      "first failure is the 2nd probe and the success rate "
                      "is exact, not sampled."],
        }
    finally:
        proxy.stop()
        server.stop()


def scenario_kill_redis() -> dict:
    """Dependency failure: kill the cache while the broker is serving.

    The broker starts against a live RESP stub (its cache backend reads
    "redis"), one diagnose call populates the cache, then the stub is
    killed and the broker is probed again. What changes first is the
    /health/ready redis status; the question is whether any endpoint
    actually breaks.
    """
    stub = RespStub()
    stub.start()
    server = Server(env_extra={
        "REDIS_URL": f"redis://127.0.0.1:{stub.port}/0"})
    server.start()
    try:
        ready_before = _ready_redis(server.base_url)
        baseline = probe_all(server.base_url)
        cached_before = len(stub.keys())
        stub.stop()
        after = probe_all(server.base_url)
        ready_after = _ready_redis(server.base_url)
        broke = first_failure(after)
        return {
            "scenario": "kill-redis",
            "netflix_ref": "Graceful degradation on dependency failure — "
                           "a design goal stated in the same Netflix post, "
                           "not a named simian",
            "fault": "the cache connection dies mid-run (RESP stub killed; "
                     "the stub is NOT real Redis — no real Redis exists in "
                     "this VM, and the README says so)",
            "baseline": baseline,
            "after_fault": after,
            "broke_first": broke,
            "recovery": {"ready_redis_before": ready_before,
                         "ready_redis_after": ready_after,
                         "cache_keys_in_stub_before_kill": cached_before},
            "notes": ["If broke_first is null, nothing user-visible broke: "
                      "the cache fell back to memory and the broker kept "
                      "serving. That is the design working, not a gap.",
                      "The cache keys the stub held are gone with it; the "
                      "broker recomputes verdicts instead of serving stale "
                      "ones — a verdict is always recomputable, per the "
                      "broker's own docs."],
        }
    finally:
        server.stop()


SCENARIOS = {
    "kill-server": scenario_kill_server,
    "latency": scenario_latency,
    "drop-requests": scenario_drop_requests,
    "kill-redis": scenario_kill_redis,
}


def run_scenarios(names: list[str]) -> dict:
    """Run scenarios in order; returns the full run record."""
    results = []
    for name in names:
        results.append(SCENARIOS[name]())
    return {"tool": "slopgate-chaos",
            "netflix_post": NETFLIX_POST_URL,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "scenarios": results}
