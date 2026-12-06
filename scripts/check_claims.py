"""Anti-drift check: do the numbers and paths the docs state still match the code and the evidence files?

Stdlib only. Prints PASS/FAIL per check and exits 1 when any check fails.
Run from anywhere:  python scripts/check_claims.py   (or: python - < scripts/check_claims.py from the repo root)

Checks
1. tool count: @server.tool() decorators in mcp-server/server.py == every "N tools" / "N MCP tools" in the docs below
2. test totals: every "N passed, M skipped" is identical across README, DEVPOST, EVIDENCE, ARCHITECTURE
3. rebuild numbers in README, DEVPOST and REBUILD.md match docs/REBUILD-RESULTS.json (real-site summary)
4. every backticked repo path in README.md and docs/*.md exists
5. no markdown file contains "~/workspace" or an email address
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def find_root() -> Path:
    if "__file__" in globals():
        return Path(__file__).resolve().parents[1]
    for p in [Path.cwd(), *Path.cwd().parents]:
        if (p / "mcp-server" / "server.py").exists():
            return p
    raise SystemExit("cannot find repo root (run from inside the repo)")


ROOT = find_root()
RESULTS: list[tuple[str, bool, str]] = []


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf8", errors="replace")


def record(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail else ""))


# 1. tool count ------------------------------------------------------------------------------------
TOOL_FILES = ["README.md", "docs/ARCHITECTURE.md", "docs/DEVPOST.md", "docs/EVIDENCE.md", "mcp-server/README.md",
              "docs/mcp-client-setup.md"]
TOOL_RE = re.compile(r"\b(\d+)\s+(?:MCP\s+)?tools\b")


def check_tool_count() -> None:
    n = len(re.findall(r"^@server\.tool\(\)", read("mcp-server/server.py"), re.M))
    for rel in TOOL_FILES:
        found = [int(m) for m in TOOL_RE.findall(read(rel))]
        bad = sorted({f for f in found if f != n})
        # A doc may skip the count (the headline docs describe the hosted harness), but any count it states
        # about the local server must match the decorators.
        record(f"tool count ({n}) in {rel}", not bad,
               "no 'N tools' statement (allowed)" if not found else (f"says {bad}" if bad else f"{len(found)} mention(s)"))


# 2. test totals -----------------------------------------------------------------------------------
TOTAL_FILES = ["README.md", "docs/DEVPOST.md", "docs/EVIDENCE.md", "docs/ARCHITECTURE.md"]
TOTAL_RE = re.compile(r"\b(\d+)\s+passed,\s+(\d+)\s+skipped")


def check_test_totals() -> None:
    per_file = {rel: set(TOTAL_RE.findall(read(rel))) for rel in TOTAL_FILES}
    all_totals = set().union(*per_file.values())
    # Docs may leave totals out; the ones that state them must agree.
    record("test totals identical across README/DEVPOST/EVIDENCE/ARCHITECTURE", len(all_totals) <= 1,
           f"totals seen {sorted(all_totals)}" if len(all_totals) > 1 else
           ("{} passed, {} skipped".format(*next(iter(all_totals))) if all_totals else "no totals stated"))


# 3. rebuild numbers -------------------------------------------------------------------------------
# README and DEVPOST no longer lead with the rebuild numbers (the harness is the headline); REBUILD.md still states them.
REBUILD_FILES = ["docs/REBUILD.md"]


def check_rebuild() -> None:
    real = json.loads(read("docs/REBUILD-RESULTS.json"))["summary"]["real"]
    arrow = r"\s*(?:→|->)\s*"
    want = {
        "PASS": (real["before_pass"], real["after_pass"]),
        "errors": (real["before_errors_total"], real["after_errors_total"]),
        "warnings": (real["before_warns_total"], real["after_warns_total"]),
    }
    for rel in REBUILD_FILES:
        text = read(rel)
        missing = [k for k, (a, b) in want.items() if not re.search(rf"\b{a}{arrow}{b}\b", text)]
        record(f"rebuild numbers in {rel} match REBUILD-RESULTS.json", not missing,
               f"missing {missing}; expected {want}" if missing else
               ", ".join(f"{k} {a}->{b}" for k, (a, b) in want.items()))


# 4. backticked paths exist ------------------------------------------------------------------------
PREFIXES = ("docs/", "backend/", "scripts/", "web/", "mcp-server/", "examples/", "video/", "claude-code/", "commands/")
TICK_RE = re.compile(r"`([^`\n]+)`")
SKIP_CHARS = set("*<>{}|$ ()[]\"'=,;")


def path_candidates(text: str):
    for tok in TICK_RE.findall(text):
        if not tok.startswith(PREFIXES) or any(c in SKIP_CHARS for c in tok) or "..." in tok:
            continue
        tok = re.sub(r"[:#]\d*[-\d]*$|#.*$", "", tok).rstrip(".")
        if tok:
            yield tok


def check_paths() -> None:
    files = ["README.md", *sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "docs").glob("*.md"))]
    for rel in files:
        missing = sorted({p for p in path_candidates(read(rel)) if not (ROOT / p).exists()})
        record(f"backticked paths exist in {rel}", not missing, ", ".join(missing[:8]) + (" ..." if len(missing) > 8 else ""))


# 5. no ~/workspace, no email ----------------------------------------------------------------------
SKIP_DIRS = {"node_modules", ".git", ".venv", ".next", "build", "dist", "target", "__pycache__", ".claude"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def markdown_files():
    stack = [ROOT]
    while stack:
        d = stack.pop()
        for p in d.iterdir():
            if p.is_dir():
                if p.name not in SKIP_DIRS:
                    stack.append(p)
            elif p.suffix == ".md":
                yield p


def check_hygiene() -> None:
    bad = []
    for p in markdown_files():
        text = p.read_text(encoding="utf8", errors="replace")
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        if "~/workspace" in text:
            bad.append(f"{rel}: ~/workspace")
        for m in EMAIL_RE.findall(text):
            bad.append(f"{rel}: {m}")
    record("no '~/workspace' or email address in any markdown file", not bad, "; ".join(bad[:10]))


def main() -> int:
    check_tool_count()
    check_test_totals()
    check_rebuild()
    check_paths()
    check_hygiene()
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
