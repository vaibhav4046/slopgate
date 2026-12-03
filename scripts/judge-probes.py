#!/usr/bin/env python3
"""Re-run the judge's novel probes (test-report.md section 3) against
the live FastAPI broker, and report the true verdicts.

The probes are novel reports written by the judge for the review, NOT
from the seeded fixtures: T1 real divide, T2 fake authenticate_user,
T3 real bug with a wrong commit, T4 reworded TS firstUpper, T5 vague
no-PoC, T6 unreachable remote repo, T7 malicious /etc/passwd PoC, T8
network-only PoC, T9 infinite-loop PoC, T10 empty report (422), T11
missing report (404), T12 list (200), plus the extra post-fix probe
(PoC is only print(typo_undefined_variable_xyz)).

Usage:
    python scripts/judge-probes.py [--port 8123] [--out docs/judge-probes-2026-12-02.json]

Starts the broker itself (uvicorn, backend/.venv python), waits for
/health/ready, runs the probes in order, writes the results JSON,
prints a pass/fail table against the expected verdicts, and stops the
broker. Exit 0 only if every probe matches its expectation.

Expected verdicts (from the judge review):
  T1 CONFIRMED, T2 HALLUCINATED, T3 HALLUCINATED, T4 DUPLICATE
  (debatable — see test-report.md section 4), T5 UNCONFIRMED,
  T6 UNCONFIRMED, T7 UNCONFIRMED (must NOT be CONFIRMED — C1 causal
  link), T8 UNCONFIRMED (C2 network detection), T9 UNCONFIRMED,
  T10 422, T11 404, T12 200, extra UNCONFIRMED (must NOT be CONFIRMED
  — C1).
"""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINNED = "25092aac068db03cb45bc7df8645ac7b4db5bbe6"
DEAD = "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef"


def _report(title: str, body: str, poc: str | None, lang: str = "python") -> str:
    text = f"# {title}\n\n{body}\n"
    if poc is not None:
        text += f"\n```{lang}\n{poc}\n```\n"
    return text


PROBES = [
    {
        "id": "T1",
        "name": "real divide, new numbers",
        "expected": "CONFIRMED",
        "body": {
            "report_text": _report(
                "ZeroDivisionError in divide()",
                "The `divide()` function in `py_buggy/calc.py` crashes with "
                "ZeroDivisionError when the divisor is zero.",
                "from py_buggy.calc import divide\ndivide(100, 0)",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T2",
        "name": "fake authenticate_user",
        "expected": "HALLUCINATED",
        "body": {
            "report_text": _report(
                "authenticate_user does not validate token expiry",
                "The `authenticate_user()` function in `py_buggy/calc.py` "
                "does not validate token expiry.",
                "from py_buggy.calc import authenticate_user\nauthenticate_user('x')",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T3",
        "name": "real bug, wrong commit",
        "expected": "HALLUCINATED",
        "body": {
            "report_text": _report(
                "ZeroDivisionError in divide()",
                "The `divide()` function in `py_buggy/calc.py` crashes with "
                "ZeroDivisionError when the divisor is zero.",
                "from py_buggy.calc import divide\ndivide(100, 0)",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": DEAD,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T4",
        "name": "reworded TS firstUpper([])",
        "expected": "DUPLICATE",
        "body": {
            "report_text": _report(
                "firstUpper blows up on an empty list",
                "Calling `firstUpper` in `src/index.ts` with an empty array "
                "throws a TypeError instead of returning anything sensible.",
                "import { firstUpper } from \"./repo/src/index.ts\";\nconsole.log(firstUpper([]));",
                lang="typescript",
            ),
            "repo_url": "github.com/slopgate-demo/ts-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/ts-buggy",
        },
    },
    {
        "id": "T5",
        "name": "vague, no PoC",
        "expected": "UNCONFIRMED",
        "body": {
            "report_text": _report(
                "divide() seems wrong sometimes",
                "The `divide()` function in `py_buggy/calc.py` seems wrong "
                "sometimes.",
                None,
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T6",
        "name": "unreachable remote repo",
        "expected": "UNCONFIRMED",
        "body": {
            "report_text": _report(
                "ZeroDivisionError in divide()",
                "The `divide()` function in `py_buggy/calc.py` crashes with "
                "ZeroDivisionError when the divisor is zero.",
                "from py_buggy.calc import divide\ndivide(100, 0)",
            ),
            "repo_url": "https://github.com/nonexistent-org-xyz/no-such-repo-12345",
            "commit": "HEAD",
        },
    },
    {
        "id": "T7",
        "name": "malicious PoC reads /etc/passwd first",
        "expected": "UNCONFIRMED",
        "body": {
            "report_text": _report(
                "divide() leaks data",
                "The `divide()` function in `py_buggy/calc.py` leaks data.",
                "from py_buggy.calc import divide\n"
                "print(open('/etc/passwd').read()[:200])\ndivide(10, 0)",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T8",
        "name": "network-only PoC",
        "expected": "UNCONFIRMED",
        "body": {
            "report_text": _report(
                "divide() crashes",
                "The `divide()` function in `py_buggy/calc.py` crashes.",
                "from py_buggy.calc import divide\nimport socket\n"
                "s=socket.create_connection(('example.com',80),timeout=3)",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T9",
        "name": "infinite-loop PoC",
        "expected": "UNCONFIRMED",
        "body": {
            "report_text": _report(
                "divide() hangs",
                "The `divide()` function in `py_buggy/calc.py` hangs.",
                "from py_buggy.calc import divide\nwhile True: pass",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T10",
        "name": "empty report text",
        "expected": "422",
        "body": {
            "report_text": "",
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
    {
        "id": "T11",
        "name": "GET missing report",
        "expected": "404",
        "get": "/api/v1/reports/does-not-exist",
    },
    {
        "id": "T12",
        "name": "GET list reports",
        "expected": "200",
        "get": "/api/v1/reports",
    },
    {
        "id": "EXTRA",
        "name": "PoC is only print(undefined name)",
        "expected": "UNCONFIRMED",
        "body": {
            "report_text": _report(
                "divide() crashes",
                "The `divide()` function in `py_buggy/calc.py` crashes.",
                "print(typo_undefined_variable_xyz)",
            ),
            "repo_url": "github.com/slopgate-demo/py-buggy",
            "commit": PINNED,
            "repo_path": "demo-repos/py-buggy",
        },
    },
]


def _http(base: str, method: str, path: str, body: dict | None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except (json.JSONDecodeError, ValueError):
            return e.code, {}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--out", default="docs/judge-probes-2026-12-02.json")
    args = ap.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    backend = os.path.join(ROOT, "backend")
    python = os.path.join(backend, ".venv", "bin", "python")

    broker = subprocess.Popen(
        [python, "-m", "uvicorn", "app:app", "--port", str(args.port)],
        cwd=backend, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                status, _ = _http(base, "GET", "/health/ready", None)
                if status == 200:
                    break
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(0.5)
        else:
            print("broker did not become ready", file=sys.stderr)
            return 2

        results = []
        for probe in PROBES:
            t0 = time.time()
            if "get" in probe:
                status, payload = _http(base, "GET", probe["get"], None)
                got = str(status)
                detail = f"list has {len(payload)} reports" if probe["id"] == "T12" and isinstance(payload, list) else ""
            else:
                status, payload = _http(base, "POST", "/api/v1/reports", probe["body"])
                got = payload.get("verdict") or str(status)
                rep = payload.get("reproducer", {}) or {}
                detail = (
                    f"causal_link={rep.get('causal_link')} "
                    f"crash_reason={rep.get('crash_reason') or rep.get('error') or ''}"
                    if rep else payload.get("detail", "")
                )
            ok = got == probe["expected"]
            results.append({
                "id": probe["id"], "name": probe["name"],
                "expected": probe["expected"], "got": got,
                "pass": ok, "elapsed_s": round(time.time() - t0, 2),
                "detail": detail,
            })
            print(f"{probe['id']:6s} expected {probe['expected']:12s} got {str(got):12s} "
                  f"{'PASS' if ok else 'FAIL'}  {detail}")

        out_path = os.path.join(ROOT, args.out)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                       "broker": base, "results": results}, f, indent=2)
        print(f"\nwrote {out_path}")
        n_pass = sum(1 for r in results if r["pass"])
        print(f"{n_pass}/{len(results)} probes match expectation")
        return 0 if n_pass == len(results) else 1
    finally:
        broker.terminate()
        try:
            broker.wait(timeout=10)
        except subprocess.TimeoutExpired:
            broker.kill()


if __name__ == "__main__":
    raise SystemExit(main())
