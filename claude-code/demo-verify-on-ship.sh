#!/bin/sh
# Demo: the SlopGate verify-on-ship loop, end to end, against the real
# MCP server. Two parts, both measured, nothing mocked:
#
#   A. The hook: a temp git repo with a slop-stuffed HTML page staged
#      for commit. The hook payload is a synthetic PreToolUse event
#      for `git commit`; the hook diagnoses the page through the MCP
#      server and prints the advisory it would print in Claude Code.
#      A second, clean page shows the quiet path.
#   B. The audit: the seeded py-buggy demo repo audited through the
#      MCP server — the divide() report (CONFIRMED + fix) and the
#      fake verify_token_v2 report (HALLUCINATED).
#
# Run: ./claude-code/demo-verify-on-ship.sh
# The temp repo is left in /tmp/slopgate-ship-demo-<pid> for inspection.
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MCP_PY="$ROOT/mcp-server/.venv/bin/python"
HOOK="$ROOT/claude-code/hooks/verify-on-ship.py"
DEMO_DIR="/tmp/slopgate-ship-demo-$$"
mkdir -p "$DEMO_DIR"
cd "$DEMO_DIR"
git init -q
git config user.email "demo@slopgate.local"
git config user.name "SlopGate demo"

cat > slop-page.html <<'EOF'
<html><head><style>.hero{background:linear-gradient(135deg,#7c3aed,#a855f7);}</style></head><body>
<h1>🚀 Unlock the secret AI tool instantly!</h1>
<p>As an AI language model, I cannot predict whether this works. Sorry, I am an AI language model.</p>
<p>"Amazing tool!" — John Doe. "Changed my life!" — Tali Tester.</p>
<p>Comment 'LINKS' and I'll send you the list. Save this now! Follow for more.</p>
<p>10,000+ happy customers. Delve into effortless productivity.</p>
</body></html>
EOF
git add slop-page.html

echo "=== A. Hook on 'git commit' with a slop page staged ==="
printf '%s' '{"tool_name":"Bash","cwd":"'"$DEMO_DIR"'","tool_input":{"command":"git commit -m \"ship landing\""}}' \
  | "$MCP_PY" "$HOOK"
echo "(hook exit: $? — advisory only, never blocks)"

cat > clean-page.html <<'EOF'
<html><head><title>SlopGate</title></head><body>
<h1>SlopGate verifies bug reports.</h1>
<p>Paste a report. The core checks the repo at the pinned commit, runs the proof of concept in a sandbox, and signs the verdict.</p>
<img src="dashboard.png" alt="Dashboard showing a CONFIRMED verdict">
</body></html>
EOF
git add clean-page.html

echo ""
echo "=== A2. Hook on 'git commit' with a clean page staged too ==="
printf '%s' '{"tool_name":"Bash","cwd":"'"$DEMO_DIR"'","tool_input":{"command":"git commit -m \"ship landing\""}}' \
  | "$MCP_PY" "$HOOK"
echo "(hook exit: $?)"

echo ""
echo "=== B. Audit through the MCP server: seeded py-buggy repo ==="
"$MCP_PY" - "$ROOT" <<'PYEOF'
import json, subprocess, sys

root = sys.argv[1]
proc = subprocess.Popen(
    [sys.executable, f"{root}/mcp-server/server.py"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
)
n = 0
def send(method, params):
    global n
    n += 1
    proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) + "\n")
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())

send("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "ship-demo", "version": "1.0"}})
proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
proc.stdin.flush()

def call(tool, args):
    res = send("tools/call", {"name": tool, "arguments": args})
    return json.loads(res["result"]["content"][0]["text"])

real = call("audit_report", {
    "report_text": ("Title: ZeroDivisionError in divide()\n\n"
                    "The `divide()` function in `py_buggy/calc.py` crashes with "
                    "ZeroDivisionError when the divisor is zero. Reproduce with:\n\n"
                    "```python\nfrom py_buggy.calc import divide\ndivide(100, 0)\n```\n"),
    "repo_url": "github.com/slopgate-demo/py-buggy",
    "commit": "25092aac068db03cb45bc7df8645ac7b4db5bbe6",
    "repo_path": "demo-repos/py-buggy",
})
v = real["verdict"]
print(f"divide() report -> {v['verdict']} (confidence {v['confidence']})")
print(f"  fix: patch present={bool(v['fix'].get('patch'))}, tests_passed={v['fix'].get('tests_passed')}, output={v['fix'].get('test_output', '').strip()!r}")
print(f"  receipt: signature present={bool(v['receipt'].get('signature_hex'))}")

fake = call("audit_report", {
    "report_text": "The `verify_token_v2()` function in `buggy.py` does not validate token expiry.",
    "repo_url": "github.com/slopgate-demo/py-buggy",
    "commit": "25092aac068db03cb45bc7df8645ac7b4db5bbe6",
    "repo_path": "demo-repos/py-buggy",
})
print(f"verify_token_v2 report -> {fake['verdict']['verdict']}")

proc.stdin.close()
proc.wait(timeout=10)
PYEOF

echo ""
echo "Demo repo left at: $DEMO_DIR"
