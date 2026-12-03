#!/usr/bin/env python3
"""SlopGate verify-on-ship hook (PreToolUse on Bash, advisory only).

Claude Code calls this hook before a Bash tool call, passing the hook
payload as JSON on stdin. When the command is a `git commit` or
`git push`, the hook finds the changed HTML files and diagnoses each
one through the real SlopGate MCP server (stdio JSON-RPC), printing a
short advisory to stderr. It NEVER blocks the command: every path
exits 0, including when the server cannot start or the check times
out. If there are no HTML files in the change, it stays silent.

Usage (from Claude Code settings, see claude-code/settings.json):
    claude-code/hooks/verify-on-ship.sh

The wrapper resolves the MCP server and its venv python from the repo
layout; this script takes the same paths as flags for testing:
    verify-on-ship.py [--server PATH] [--python PATH] [--timeout SECS]
"""

import argparse
import json
import os
import subprocess
import sys

# A page at or above this score is called out as "reads as slop" and
# the hook points at remediate_slop. The band comes from the engine
# (backend/slopgate/slop.py); the hook only repeats it.
SLOP_BAND = "reads as slop"


def _repo_root() -> str:
    return os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )


def _changed_html_files(cwd: str) -> list[str]:
    """HTML files in the staged + unstaged change, de-duplicated."""
    files: set[str] = set()
    for args in (
        ["git", "-C", cwd, "diff", "--cached", "--name-only", "-z"],
        ["git", "-C", cwd, "diff", "--name-only", "-z"],
    ):
        try:
            out = subprocess.run(
                args, capture_output=True, text=True, timeout=15
            )
        except (subprocess.SubprocessError, OSError):
            continue
        if out.returncode != 0:
            continue
        for name in out.stdout.split("\0"):
            if name.endswith((".html", ".htm")):
                path = os.path.join(cwd, name)
                if os.path.isfile(path):
                    files.add(path)
    return sorted(files)


class _McpClient:
    """Minimal stdio JSON-RPC client: initialize, then tools/call."""

    def __init__(self, server: str, python: str, timeout: int):
        self.proc = subprocess.Popen(
            [python, server],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        self.timeout = timeout
        self._next_id = 0

    def _send(self, method: str, params: dict) -> dict:
        self._next_id += 1
        req = {
            "jsonrpc": "2.0",
            "id": self._next_id,
            "method": method,
            "params": params,
        }
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("MCP server closed stdout")
        return json.loads(line)

    def _notify(self, method: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": method}) + "\n"
        )
        self.proc.stdin.flush()

    def __enter__(self) -> "_McpClient":
        self._send(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "slopgate-verify-on-ship", "version": "1.0"},
            },
        )
        self._notify("notifications/initialized")
        return self

    def __exit__(self, *exc: object) -> None:
        try:
            if self.proc.stdin is not None:
                self.proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def diagnose(self, html: str) -> dict:
        res = self._send(
            "tools/call",
            {"name": "diagnose_slop", "arguments": {"html": html}},
        )
        try:
            text = res["result"]["content"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise RuntimeError(f"unexpected MCP response: {res!r}")
        return json.loads(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=None)
    parser.add_argument("--python", default=None)
    parser.add_argument("--timeout", type=int, default=60)
    args = parser.parse_args()

    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    if payload.get("tool_name") != "Bash":
        return 0
    command = (payload.get("tool_input") or {}).get("command", "")
    if "git commit" not in command and "git push" not in command:
        return 0
    cwd = payload.get("cwd") or os.getcwd()

    html_files = _changed_html_files(cwd)
    if not html_files:
        return 0

    root = _repo_root()
    server = args.server or os.path.join(root, "mcp-server", "server.py")
    python = args.python or os.path.join(
        root, "mcp-server", ".venv", "bin", "python"
    )
    if not os.path.isfile(python):
        python = sys.executable

    try:
        with _McpClient(server, python, args.timeout) as client:
            for path in html_files:
                with open(path, encoding="utf-8", errors="replace") as f:
                    html = f.read()
                result = client.diagnose(html)
                if result.get("status") != "ok":
                    print(
                        f"SlopGate verify-on-ship: {os.path.relpath(path, cwd)} — "
                        f"diagnosis unavailable "
                        f"({result.get('detail', 'unknown error')})",
                        file=sys.stderr,
                    )
                    continue
                d = result["diagnosis"]
                markers = [m["pattern_id"] for m in d.get("markers", [])]
                line = (
                    f"SlopGate verify-on-ship: {os.path.relpath(path, cwd)} — "
                    f"slop {d.get('slop_score')}/100 "
                    f"({d.get('band')}), {len(markers)} marker(s)"
                )
                if markers:
                    line += ": " + ", ".join(markers)
                if d.get("band") == SLOP_BAND:
                    line += (
                        " — reads as slop; run remediate_slop (or fix the "
                        "human steps) before shipping."
                    )
                print(line, file=sys.stderr)
    except Exception as exc:  # never block the ship
        print(
            f"SlopGate verify-on-ship: check skipped ({type(exc).__name__}: {exc})",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
