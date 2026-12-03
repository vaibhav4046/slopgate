#!/usr/bin/env python3
"""Remediate a slop HTML page: remove what can be removed safely, report
what still needs a human. Removal only — no invented copy, numbers or
imagery.

Usage:
    backend/.venv/bin/python scripts/remediate.py page.html [--out fixed.html]

Prints the before/after diagnose summary (score, band, markers) and the
change list. Exit code 0 even when markers remain: the remaining ones
need a human, and the script says so instead of pretending they are fixed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from slopgate.slop import load_patterns, remediate_html  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="HTML file to remediate")
    ap.add_argument("--out", help="write the remediated HTML here "
                    "(default: print it to stdout after the summary)")
    args = ap.parse_args()
    html = Path(args.input).read_text(encoding="utf-8")
    result = remediate_html(html, patterns=load_patterns())
    b, a = result["before"], result["after"]
    print(f"before: score {b['slop_score']} band {b['band']!r} "
          f"{b['markers_found']} markers: {', '.join(b['marker_ids'])}")
    print(f"after:  score {a['slop_score']} band {a['band']!r} "
          f"{a['markers_found']} markers: {', '.join(a['marker_ids'])}")
    for c in result["changes"]:
        print(f"  - [{c['marker_id']}] {c['action']}: {c['line'][:100]}")
    for s in result["skipped"]:
        print(f"  ! [{s['marker_id']}] skipped: {s['reason']}")
    if result["still_needs_human"]:
        print("still needs a human:")
        for s in result["still_needs_human"]:
            print(f"  - [{s['marker_id']}] {s['action']}")
    if args.out:
        Path(args.out).write_text(result["html"], encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print("--- remediated html ---")
        print(result["html"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
