"""CLI: python -m slopgate.gate URL [URL ...] [--sarif f] [--md f] [--json f] [--baseline f] [--fail-on error|warn|never]

Exit code 1 when the policy blocks, 0 otherwise, 2 on usage or run errors.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import gate_page
from .report import exit_code, to_markdown, to_sarif


def _load_baseline(path: str | None) -> list[dict] | None:
    if not path or not Path(path).is_file():
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # tolerate a BOM from Windows tools
    except (OSError, ValueError) as e:  # a bad baseline loses the delta line, never the gate result
        print(f"slopgate: ignoring unreadable baseline {path}: {e}", file=sys.stderr)
        return None
    return data if isinstance(data, list) else data.get("reports")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="slopgate.gate", description="Gate rendered pages; emit SARIF and a PR comment.")
    ap.add_argument("urls", nargs="+", help="Page URLs to render (use localhost URLs for a built preview).")
    ap.add_argument("--facts", help="facts.json: sources for numbers, quotes and logos on the page.")
    ap.add_argument("--sarif", help="Write SARIF 2.1.0 here.")
    ap.add_argument("--md", help="Write the PR comment markdown here.")
    ap.add_argument("--json", dest="json_out", help="Write the raw reports here (use as the next run's --baseline).")
    ap.add_argument("--baseline", help="Reports JSON from the base branch, for the before/after line.")
    ap.add_argument("--anchor", help="Repo-relative source file that SARIF results attach to.")
    ap.add_argument("--shots", help="Directory for screenshots.")
    ap.add_argument("--fail-on", choices=["error", "warn", "never"], default="error")
    args = ap.parse_args(argv)

    reports = []
    for i, url in enumerate(args.urls):
        shots = str(Path(args.shots) / f"page{i}") if args.shots else None
        try:
            reports.append(gate_page(url=url, facts_path=args.facts, shots_dir=shots, with_legacy=False))
        except Exception as e:  # a page that cannot render must not look like a pass
            print(f"slopgate: could not render {url}: {type(e).__name__}: {e}", file=sys.stderr)
            return 2
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(reports, indent=1, default=str), encoding="utf8")
    if args.sarif:
        Path(args.sarif).write_text(json.dumps(to_sarif(reports, anchor=args.anchor), indent=1), encoding="utf8")
    md = to_markdown(reports, baseline=_load_baseline(args.baseline), fail_on=args.fail_on)
    if args.md:
        Path(args.md).write_text(md, encoding="utf8")
    for r in reports:
        print(f"{r['verdict']}  {r['target']}  errors={r['errors']} warnings={r['warnings']} advisories={r['advisories']}")
    return exit_code(reports, args.fail_on)


if __name__ == "__main__":
    sys.exit(main())
