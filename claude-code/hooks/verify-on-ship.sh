#!/bin/sh
# SlopGate verify-on-ship hook wrapper (PreToolUse on Bash).
# Resolves the hook's venv python; the .py does the work and always
# exits 0 (advisory only — it never blocks a commit or push).
set -eu
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="$ROOT/mcp-server/.venv/bin/python"
[ -x "$PY" ] || PY="$(command -v python3)"
exec "$PY" "$ROOT/claude-code/hooks/verify-on-ship.py" "$@"
