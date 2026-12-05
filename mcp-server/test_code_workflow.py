"""Claude Code workflow over real MCP stdio: session_audit, code_scan, backup_clone, verify_changes, apply_clone.

Builds a throwaway project and a synthetic session transcript in a temp folder (never touches your real
projects), then drives the five tools through a real MCP client. Ends with ALL PASS.
Run: python test_code_workflow.py"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent
PARAMS = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")])

STUB = "def send_invoice(order):\n    pass\n\n\ndef total(items):\n    return sum(items)\n"
FIXED = "def send_invoice(order):\n    return {'sent': order['id']}\n\n\ndef total(items):\n    return sum(items)\n"
TEST = "from app import total\n\n\ndef test_total():\n    assert total([1, 2]) == 3\n"


def ev(*events):
    return "\n".join(json.dumps(e) for e in events) + "\n"


def call_ev(i, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{i}", "name": name, "input": inp}]}}


def res_ev(i, text, err=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": text, "is_error": err}]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


async def call(s, name, args):
    res = await asyncio.wait_for(s.call_tool(name, args), 180)
    return "".join(getattr(c, "text", "") for c in res.content)


async def main() -> bool:
    ok = True

    def check(label, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(("PASS " if cond else "FAIL ") + label + (f"  [{detail}]" if detail and not cond else ""))

    tmp = Path(tempfile.mkdtemp(prefix="sg-wf-")) / "work" / "shop"
    tmp.mkdir(parents=True)
    (tmp / "app.py").write_text(STUB, encoding="utf8")
    (tmp / "test_app.py").write_text(TEST, encoding="utf8")
    tr = tmp.parent / "session.jsonl"
    tr.write_text(ev(
        call_ev(1, "Write", file_path=str(tmp / "app.py"), content=STUB), res_ev(1, "ok"),
        call_ev(2, "Bash", command="pytest -q"), res_ev(2, "1 failed, 4 passed in 0.5s"),
        say("Implemented `send_invoice()` and created `billing.py`. All tests pass."),
    ), encoding="utf8")

    async with stdio_client(PARAMS) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = {t.name for t in (await s.list_tools()).tools}
            need = {"session_audit", "code_scan", "backup_clone", "verify_changes", "apply_clone"}
            check("five workflow tools listed", need <= names and len(names) == 18, f"{len(names)} tools")

            rep = json.loads(await call(s, "session_audit", {"transcript_path": str(tr), "project_path": str(tmp)}))["report"]
            by = {(c["kind"], c["subject"]): c["verdict"] for c in rep["claims"]}
            check("false 'created billing.py' caught", by.get(("file-made", "billing.py")) == "CONTRADICTED", str(by))
            check("'All tests pass' contradicted by the failing run", by.get(("tests-pass", "")) == "CONTRADICTED", str(by))
            check("claim that `send_invoice` was added checks out against the folder",
                  by.get(("symbol-added", "send_invoice")) == "SUPPORTED")

            sc = json.loads(await call(s, "code_scan", {"path": str(tmp)}))["report"]
            check("code_scan reports the stub at app.py:1", any(f["file"] == "app.py" and f["rule"] == "stub-function" and f["line"] == 1
                                                              for f in sc["findings"]), str(sc["findings"]))

            bc = json.loads(await call(s, "backup_clone", {"path": str(tmp)}))
            sess = bc["session_dir"]
            check("backup + work exist, original untouched", (Path(sess) / "backup" / "app.py").exists()
                  and (Path(sess) / "work" / "app.py").exists() and (tmp / "app.py").read_text(encoding="utf8") == STUB)

            (Path(sess) / "work" / "app.py").write_text(FIXED, encoding="utf8")
            vc = json.loads(await call(s, "verify_changes", {"session_dir": sess, "test_command": f'"{sys.executable}" -c "import app; assert app.total([1, 2]) == 3"'}))["report"]
            check("verify: 1 finding fixed, 0 introduced", vc["findings"]["fixed"] == 1 and vc["findings"]["introduced"] == 0, str(vc["findings"]))
            check("verify: gate passes", vc["gate"]["pass"], str(vc["gate"]))

            plan = json.loads(await call(s, "apply_clone", {"session_dir": sess}))["report"]
            check("plan lists app.py, nothing applied", plan["copy"] == ["app.py"] and not plan["applied"]
                  and (tmp / "app.py").read_text(encoding="utf8") == STUB)
            ap = json.loads(await call(s, "apply_clone", {"session_dir": sess, "mode": "apply"}))["report"]
            check("apply copies the fix", ap["applied"] and (tmp / "app.py").read_text(encoding="utf8") == FIXED)
            rs = json.loads(await call(s, "apply_clone", {"session_dir": sess, "mode": "restore"}))["report"]
            check("restore returns the original byte for byte", rs["matches_backup_now"] and (tmp / "app.py").read_text(encoding="utf8") == STUB)

            again = json.loads(await call(s, "apply_clone", {"session_dir": sess, "mode": "restore"}))["report"]
            check("a second restore is a no-op that says so", again["message"].startswith("nothing was applied") and again["restored"] == [])
            (Path(sess) / "work" / "app.py").write_text(FIXED, encoding="utf8")
            art = f'"{sys.executable}" -c "open(\'.cov\',\'w\').write(\'x\')"'
            vc2 = json.loads(await call(s, "verify_changes", {"session_dir": sess, "test_command": art}))["report"]
            check("test artifacts never land in backup/ or work/", vc2["tests"]["after"]["ok"]
                  and not (Path(sess) / "backup" / ".cov").exists() and not (Path(sess) / "work" / ".cov").exists()
                  and vc2["changes"]["added"] == [], str(vc2["changes"]))
            bad = json.loads(await call(s, "backup_clone", {"path": "   "}))
            check("backup of an empty path is refused", bad["status"] == "error" and "empty" in bad["detail"], str(bad))
            bad = json.loads(await call(s, "apply_clone", {"session_dir": str(tmp)}))
            check("apply on a non-session folder is refused", bad["status"] == "error" and "not a SlopGate session" in bad["detail"])
            bad = json.loads(await call(s, "backup_clone", {"path": str(tmp.parent / "nope")}))
            check("backup of a missing folder is refused", bad["status"] == "error")
    print("ALL PASS" if ok else "SOME FAILED")
    return ok


sys.exit(0 if asyncio.run(main()) else 1)
