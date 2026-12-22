#!/usr/bin/env python3
"""SSE transport smoke test for the Polira MCP server.

Starts server.py with --transport sse on 127.0.0.1:8123, GETs /sse and
checks it answers as an MCP SSE endpoint (HTTP 200, content-type
text/event-stream, first event is `endpoint` with a /messages/ URL),
then stops the server.

Usage: .venv/bin/python test_sse.py
Exit code 0 means the SSE transport answers.
"""

from __future__ import annotations

import http.client
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER = HERE / "server.py"
PYTHON = HERE / ".venv" / "bin" / "python"
if not PYTHON.exists():  # Windows, or deps supplied by `uv run`: use the interpreter running us
    PYTHON = Path(sys.executable)
HOST = "127.0.0.1"
PORT = 8123


def wait_for_port(timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((HOST, PORT), timeout=1):
                return True
        except OSError:
            time.sleep(0.25)
    return False


def main() -> int:
    proc = subprocess.Popen(
        [str(PYTHON), str(SERVER), "--transport", "sse", "--host", HOST, "--port", str(PORT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        if not wait_for_port():
            print("SSE TEST: FAIL — server did not listen on port", PORT)
            return 1
        conn = http.client.HTTPConnection(HOST, PORT, timeout=5)
        conn.request("GET", "/sse")
        resp = conn.getresponse()
        print("GET /sse ->", resp.status, resp.getheader("Content-Type"))
        conn.sock.settimeout(5)
        try:
            # read1() returns whatever bytes have arrived; read() would
            # block until 4096 bytes or EOF on this never-ending stream.
            chunk = resp.read1(4096)
        except Exception as exc:  # a read timeout still leaves headers checked
            chunk = b""
            print("read note:", type(exc).__name__)
        print("first chunk:", chunk[:500])
        ok = (
            resp.status == 200
            and "text/event-stream" in (resp.getheader("Content-Type") or "")
            and b"event: endpoint" in chunk
            and b"/messages/" in chunk
        )
        print("SSE TEST:", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
