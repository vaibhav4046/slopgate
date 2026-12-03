"""SlopGate Chaos Monkey — command line.

Usage (from the SlopGate repo root, with the backend venv):

    backend/.venv/bin/python -m chaos.cli list
    backend/.venv/bin/python -m chaos.cli run
    backend/.venv/bin/python -m chaos.cli run --scenarios kill-server,kill-redis
    backend/.venv/bin/python -m chaos.cli run --out chaos/last-run.json

Exit code is 0 when the run completed — a service breaking under a
fault is a finding, not a tool failure. Exit code is 1 only when the
tool itself fails (broker would not start, scenario crashed).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from chaos.monkey import NETFLIX_POST_URL, SCENARIOS, run_scenarios

DESCRIPTIONS = {
    "kill-server": "Chaos Monkey — SIGKILL the broker, measure recovery",
    "latency": "Latency Monkey — +2s on every response, 1s vs 5s timeout",
    "drop-requests": "Partial outage — proxy drops every 2nd request",
    "kill-redis": "Dependency failure — kill the cache (RESP stub), watch fallback",
}


def _print_scenario(result: dict) -> None:
    name = result["scenario"]
    print(f"\n[{name}] {result['fault']}")
    baseline = result["baseline"]
    ok = sum(1 for p in baseline if p["ok"])
    print(f"  baseline: {ok}/{len(baseline)} probes ok")
    after = result["after_fault"]
    ok = sum(1 for p in after if p["ok"])
    print(f"  after fault: {ok}/{len(after)} probes ok")
    broke = result["broke_first"]
    if broke is None:
        print("  broke first: NOTHING — no endpoint failed")
    else:
        detail = (f"status {broke['status']}" if broke["status"] is not None
                  else broke["error"])
        print(f"  broke first: {broke['endpoint']} ({detail}, "
              f"{broke['latency_ms']}ms)")
    recovery = result.get("recovery") or {}
    if "recovered_in_s" in recovery:
        print(f"  recovered in: {recovery['recovered_in_s']}s "
              f"(fully recovered: {recovery['fully_recovered']})")
    if "success_rate" in recovery:
        print(f"  success rate under fault: {recovery['success_rate']:.0%} "
              f"({recovery['probes_ok']}/{recovery['probes_total']} probes)")
    if "median_latency_ms_with_timeout_5s" in recovery:
        med = recovery["median_latency_ms_with_timeout_5s"]
        print(f"  with a 5s timeout: nothing broke, median latency {med}ms")
    if "ready_redis_after" in recovery:
        before = recovery["ready_redis_before"]
        after_r = recovery["ready_redis_after"]
        print(f"  redis status: {before.get('status')} "
              f"({before.get('backend')}) -> {after_r.get('status')} "
              f"({after_r.get('backend')})")


def cmd_list() -> int:
    print("SlopGate Chaos Monkey — scenarios (after Netflix's Simian Army)")
    print(f"Source post: {NETFLIX_POST_URL}\n")
    for name, desc in DESCRIPTIONS.items():
        print(f"  {name:<14} {desc}")
    return 0


def cmd_run(args) -> int:
    names = [n.strip() for n in args.scenarios.split(",") if n.strip()]
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print(f"unknown scenario(s): {', '.join(unknown)}", file=sys.stderr)
        print(f"known: {', '.join(SCENARIOS)}", file=sys.stderr)
        return 1
    print("SlopGate Chaos Monkey — breaking a LOCAL broker on purpose")
    print(f"Source post: {NETFLIX_POST_URL}")
    print(f"Scenarios: {', '.join(names)}\n")
    try:
        record = run_scenarios(names)
    except Exception as exc:
        print(f"TOOL FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    for result in record["scenarios"]:
        _print_scenario(result)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2))
    print(f"\nFull evidence written to {out}")
    print("\nWhat broke first, per scenario:")
    for result in record["scenarios"]:
        broke = result["broke_first"]
        if broke is None:
            print(f"  {result['scenario']}: nothing broke")
        else:
            print(f"  {result['scenario']}: {broke['endpoint']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chaos",
        description="Tiny Chaos Monkey for the local SlopGate broker.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list scenarios")
    run = sub.add_parser("run", help="run fault-injection scenarios")
    run.add_argument("--scenarios", default=",".join(SCENARIOS),
                     help="comma list (default: all)")
    run.add_argument("--out", default="chaos/last-run.json",
                     help="where to write the full JSON evidence")
    args = parser.parse_args(argv)
    if args.command == "list":
        return cmd_list()
    return cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
