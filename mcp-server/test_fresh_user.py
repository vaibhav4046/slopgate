"""Fresh-user regression over real MCP stdio: dedup, URL guard, demo paths, output size.

Run: python test_fresh_user.py  (ends with ALL PASS). Appends to the local verdict ledger."""
import asyncio
import json
import re
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent
PARAMS = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")])

REPORT = """# Crash in divide() on zero divisor

The `divide()` function in `py_buggy/calc.py` crashes with ZeroDivisionError when the divisor is zero.

```python
from py_buggy.calc import divide
divide(1, 0)
```
"""
REWORD = """# ZeroDivisionError in divide function

Calling `divide` from `py_buggy/calc.py` with a zero second argument raises an unhandled ZeroDivisionError.

```python
from py_buggy.calc import divide
divide(1, 0)
```
"""


async def call(s, name, args):
    res = await asyncio.wait_for(s.call_tool(name, args), 180)
    text = "".join(getattr(c, "text", "") for c in res.content)
    return res.is_error, text


async def main():
    async with stdio_client(PARAMS) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            print("tools", len(tools))
            ok = True

            def check(label, cond, extra=""):
                nonlocal ok
                ok &= bool(cond)
                print("PASS" if cond else "FAIL", label, extra)

            base = {"repo_url": "github.com/slopgate-demo/py-buggy", "repo_path": "demo-repos/py-buggy"}
            _, t = await call(s, "audit_report", {"report_text": REPORT, **base})
            v1 = json.loads(t)
            keys = set(re.findall(r'"public_key_hex": "([0-9a-f]+)"', t))
            lab1 = v1.get("verdict", {}).get("verdict") if isinstance(v1.get("verdict"), dict) else v1.get("verdict")
            check("audit original", lab1 == "CONFIRMED", str(lab1))
            print("  confidence", v1.get("verdict", {}).get("confidence"), "breakdown", str(v1.get("verdict", {}).get("confidence_breakdown"))[:200])
            _, t = await call(s, "audit_report", {"report_text": REWORD, **base})
            v2 = json.loads(t)
            keys |= set(re.findall(r'"public_key_hex": "([0-9a-f]+)"', t))
            check("every receipt is signed with the same key", len(keys) == 1, str(len(keys)))
            lab2 = v2.get("verdict", {}).get("verdict") if isinstance(v2.get("verdict"), dict) else v2.get("verdict")
            check("reworded resubmission is DUPLICATE", lab2 == "DUPLICATE", str(lab2))

            _, t = await call(s, "audit_report", {"report_text": REPORT, "repo_path": "demo-repos/py-buggy"})
            lab3 = json.loads(t).get("verdict", {}).get("verdict")
            check("audit_report with only repo_path works", lab3 in ("CONFIRMED", "DUPLICATE"), str(lab3))
            _, t = await call(s, "audit_report", {"report_text": REPORT})
            check("audit_report with no repo says what to pass", "repo_path" in t and "error" in t, t[:80])
            _, t = await call(s, "remediate_slop", {"url": "file:///C:/Windows/win.ini"})
            check("file:// refused", "http://" in t and "for 16-bit" not in t, t[:120].replace("\n", " "))
            err, t = await call(s, "diagnose_slop", {"url": "example.com"})
            check("schemeless url gives a clear error", "http://" in t and not err, t[:120].replace("\n", " "))

            _, t = await call(s, "verify_claims", {"repo_url": "demo-repos/py-buggy",
                                                   "claims": [{"kind": "function", "name": "divide", "path": "py_buggy/calc.py"}]})
            check("verify_claims on demo-repos path", "EXISTS" in t.upper() and "clone failed" not in t, t[:160].replace("\n", " "))
            _, t = await call(s, "reproduce_poc", {"repo_url": "demo-repos/py-buggy",
                                                   "poc_code": "from py_buggy.calc import divide\ndivide(1, 0)"})
            check("reproduce_poc on demo-repos path", "ZeroDivisionError" in t, t[:160].replace("\n", " "))
            _, t = await call(s, "verify_claims", {"repo_url": "", "claims": []})
            check("empty repo_url refused", "empty" in t, t[:100].replace("\n", " "))
            _, t = await call(s, "gate_repo", {"path": ""})
            check("gate_repo empty path refused", "empty" in t, t[:100].replace("\n", " "))

            _, t = await call(s, "list_rules", {})
            check("list_rules fits (<25k chars)", len(t) < 25000 and '"total": 253' in t, f"{len(t)} chars")
            _, t = await call(s, "list_verdicts", {"limit": 10})
            check("list_verdicts fits (<8k chars)", len(t) < 8000, f"{len(t)} chars")
            vid = json.loads(t)["verdicts"][-1]["id"]
            _, t = await call(s, "list_verdicts", {"verdict_id": vid})
            check("one full verdict by id", '"receipt"' in t, f"{len(t)} chars")
            _, t = await call(s, "list_verdicts", {"verdict_id": v1["verdict"]["id"]})
            check("the verdict's own id works too", '"receipt"' in t, f"{len(t)} chars")
            print("ALL PASS" if ok else "SOME FAILED")
            return ok


sys.exit(0 if asyncio.run(main()) else 1)

