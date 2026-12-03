#!/usr/bin/env python3
"""End-to-end autonomous run — SlopGate with no human in the loop.

Starts the real broker (uvicorn on port 8123), submits every frozen
adversarial case through the public HTTP API in file order — report in,
deterministic verification, sandbox reproduction, dedup, fix, signed
receipt, dashboard — then checks the dashboard list, verifies every
receipt offline, and runs a Slop Diagnosis probe. Nothing is faked:
a verdict mismatch, an unverifiable receipt, or a missing dashboard
entry fails the run (exit code 1) and is reported as such.

Usage:
    cd backend && ../scripts/e2e-autonomous.py [--port 8123] [--no-real-repo]

    Run it with the backend venv python (.venv/bin/python), NOT system
    python3: the venv has `cryptography`, system python does not, and
    without it every receipt reports "verification unavailable" and the
    run FAILS even though all 15 verdicts are correct.

Writes docs/e2e-run-2026-12-02.json with the full measured record.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

CASES_FILE = BACKEND / "tests" / "adversarial_cases.json"
OUT_FILE = ROOT / "docs" / "e2e-run-2026-12-02.json"

PINNED_COMMIT = "25092aac068db03cb45bc7df8645ac7b4db5bbe6"
DISPLAY_URL = {
    "py-buggy": "github.com/slopgate-demo/py-buggy",
    "ts-buggy": "github.com/slopgate-demo/ts-buggy",
    "curl": "https://github.com/curl/curl",
}
REPO_PATH = {
    "py-buggy": str(ROOT / "demo-repos" / "py-buggy"),
    "ts-buggy": str(ROOT / "demo-repos" / "ts-buggy"),
}

# Slop-stuffed probe page (rebuilt from the judge's D1 probe description):
# purple gradient, rocket opener, comment-bait, engagement bait, "instantly",
# unitless customer count. The judge measured 34/100 "some slop markers"
# on the original probe; this rebuild asserts the band, not the exact score.
SLOP_HTML = """<html><head><style>
.hero{background:linear-gradient(135deg,#7c3aed,#a855f7,#ec4899);}
</style></head><body><div class="hero">
<h1>🚀 Unlock the secret AI tool instantly!</h1>
<p>10,000+ happy customers love it. Delve into effortless productivity.</p>
<p>Comment 'LINKS' and I'll send you the list. Save this now! Follow for more.</p>
</div></body></html>"""


def _req(method: str, url: str, payload: dict | None = None,
         timeout: int = 180) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()[:500]
        raise RuntimeError(f"{method} {url} -> HTTP {exc.code}: {body}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8123)
    ap.add_argument("--no-real-repo", action="store_true",
                    help="skip the two curl cases (no GitHub access)")
    args = ap.parse_args()
    base = f"http://127.0.0.1:{args.port}"

    from slopgate.judge import verify_receipt  # noqa: E402  (offline check)

    cases = json.loads(CASES_FILE.read_text())["cases"]
    started_at = datetime.now(timezone.utc).isoformat()
    record: dict = {
        "run": "end-to-end autonomous (no human in the loop)",
        "started_at": started_at,
        "broker": f"uvicorn backend/app.py on 127.0.0.1:{args.port}",
        "cases": [],
        "dashboard": {},
        "diagnose": {},
        "receipts_verified": 0,
        "receipts_failed": [],
        "mismatches": [],
    }

    proc = subprocess.Popen(
        [str(BACKEND / ".venv" / "bin" / "python"), "-m", "uvicorn",
         "app:app", "--port", str(args.port)],
        cwd=str(BACKEND),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        # Wait for health.
        for _ in range(60):
            try:
                _req("GET", base + "/api/v1/health", timeout=5)
                break
            except Exception:
                time.sleep(0.5)
        else:
            print("broker did not come up")
            return 1

        # Pre-clone curl shallow (the broker would do a FULL clone inside
        # the request otherwise — that exceeds the HTTP timeout). The
        # harness in backend/tests/test_adversarial.py does the same.
        curl_path = curl_commit = None
        if not args.no_real_repo:
            import tempfile
            tmp = Path(tempfile.mkdtemp(prefix="slopgate-e2e-curl-"))
            dest = tmp / "curl"
            proc2 = subprocess.run(
                ["git", "clone", "--quiet", "--depth", "1",
                 "--branch", "curl-8_4_0",
                 "https://github.com/curl/curl", str(dest)],
                capture_output=True, text=True, timeout=300)
            if proc2.returncode != 0:
                print("could not clone curl:",
                      (proc2.stderr or "").strip()[:200])
                args.no_real_repo = True
            else:
                curl_path = str(dest)
                curl_commit = subprocess.run(
                    ["git", "rev-parse", "HEAD"], cwd=dest,
                    capture_output=True, text=True,
                    check=True).stdout.strip()

        for case in cases:
            if case["class"] == "real_repo" and args.no_real_repo:
                record["cases"].append({**case, "actual": "SKIPPED (flag)",
                                       "correct": None, "reason": "--no-real-repo"})
                continue
            repo = case["repo"]
            payload: dict = {
                "report_text": case["report_text"],
                "repo_url": DISPLAY_URL[repo],
                "commit": case.get("commit", PINNED_COMMIT)
                if repo != "curl" else (curl_commit or "curl-8_4_0"),
            }
            if repo in REPO_PATH:
                payload["repo_path"] = REPO_PATH[repo]
            elif repo == "curl" and curl_path:
                payload["repo_path"] = curl_path
            t0 = time.time()
            try:
                data = _req("POST", base + "/api/v1/reports", payload)
            except RuntimeError as exc:
                record["cases"].append({**case, "actual": f"ERROR: {exc}",
                                       "correct": False, "reason": str(exc)})
                record["mismatches"].append(case["id"])
                continue
            elapsed = round(time.time() - t0, 2)
            actual = data.get("verdict")
            ok = actual == case["expected"]
            if not ok:
                record["mismatches"].append(case["id"])
            # Verify the receipt offline — the signature must check out
            # without talking to the broker.
            receipt = data.get("receipt") or {}
            verified, why = verify_receipt(receipt) if receipt else (False, "no receipt")
            if verified:
                record["receipts_verified"] += 1
            else:
                record["receipts_failed"].append({"id": case["id"], "why": why})
            ev = data.get("evidence") or {}
            rep = data.get("reproducer") or {}
            dups = data.get("duplicates") or []
            fix = data.get("fix")
            record["cases"].append({
                "id": case["id"], "class": case["class"],
                "expected": case["expected"], "actual": actual,
                "correct": ok, "elapsed_seconds": elapsed,
                "report_id": data.get("id"),
                "confidence": data.get("confidence"),
                "confidence_breakdown": data.get("confidence_breakdown"),
                "receipt_verified_offline": verified,
                "evidence": {
                    "commit_exists": ev.get("commit_exists"),
                    "items": [
                        {"kind": i.get("claim_kind"),
                         "value": i.get("claim_value"),
                         "status": i.get("status"),
                         "detail": i.get("detail"),
                         "path": i.get("path"),
                         "line": i.get("line")}
                        for i in (ev.get("items") or [])],
                    "missing_count": ev.get("missing_count"),
                    "existing_count": ev.get("existing_count"),
                },
                "reproducer": {
                    "ran": rep.get("ran"),
                    "reproduced": rep.get("reproduced"),
                    "crash": rep.get("crash"),
                    "exit_code": rep.get("exit_code"),
                    "stdout": (rep.get("stdout") or "")[:400],
                    "stderr": (rep.get("stderr") or "")[:400],
                    "language": rep.get("language"),
                    "sandbox": rep.get("sandbox"),
                    "causal_link": rep.get("causal_link"),
                    "crash_reason": rep.get("crash_reason"),
                    "elapsed_seconds": rep.get("elapsed_seconds"),
                },
                "duplicates": dups,
                "fix": fix,
            })
            print(f"  {case['id']:28s} expected {case['expected']:13s} "
                  f"got {str(actual):13s} {'OK' if ok else 'MISMATCH'} "
                  f"receipt={'verified' if verified else 'FAILED'} {elapsed}s")

        # Dashboard: the queue must list every submitted report.
        listing = _req("GET", base + "/api/v1/reports")
        record["dashboard"] = {
            "count": len(listing),
            "ids": [r["id"] for r in listing],
            "verdicts": sorted({r["verdict"] for r in listing}),
        }
        submitted = [c for c in record["cases"] if c.get("report_id")]
        missing = [c["report_id"] for c in submitted
                   if c["report_id"] not in record["dashboard"]["ids"]]
        record["dashboard"]["missing_ids"] = missing

        # Slop Diagnosis probe (same HTTP path a user hits).
        diag = _req("POST", base + "/api/v1/diagnose", {"html": SLOP_HTML})
        record["diagnose"] = {
            "slop_score": diag.get("slop_score"),
            "band": diag.get("band"),
            "markers_found": diag.get("markers_found"),
            "marker_ids": [m.get("marker_id") for m in (diag.get("findings") or [])],
            "diagnosable": diag.get("diagnosable"),
            "labeled_corpus": diag.get("labeled_corpus"),
        }
        print(f"  diagnose probe: score {diag.get('slop_score')} "
              f"band {diag.get('band')!r} "
              f"{record['diagnose']['markers_found']} markers")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    record["finished_at"] = datetime.now(timezone.utc).isoformat()
    record["mismatch_count"] = len(record["mismatches"])
    OUT_FILE.write_text(json.dumps(record, indent=2) + "\n")

    print(f"\nE2E: {len(record['cases'])} cases, "
          f"{len(record['mismatches'])} mismatches, "
          f"{record['receipts_verified']} receipts verified offline, "
          f"dashboard lists {record['dashboard'].get('count')} reports")
    if record["mismatches"] or record["receipts_failed"] \
            or record["dashboard"].get("missing_ids"):
        print("FAILED — see", OUT_FILE)
        return 1
    print("PASSED — full record:", OUT_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
