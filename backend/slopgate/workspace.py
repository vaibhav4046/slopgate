"""Safe fix workflow for a real project: backup -> work on a clone -> verify -> apply (or restore).

Layout (outside the project, so nothing pollutes it):
    <project parent>/.slopgate/<name>-<stamp>/
        backup/          untouched copy, never edited by any tool here
        work/            the clone: this is where fixes are made
        manifest.json    sha256 of every backed-up file + the original path
        applied.json     written by apply: exactly which files were copied back

Rules enforced in code, not in prose:
  - apply refuses if the backup no longer matches its manifest (corrupt backup)
  - apply refuses if the ORIGINAL changed since the backup (would overwrite the user's newer work)
  - apply refuses if the clone introduced new error-level findings (override: force=True)
  - deletions are only applied with allow_delete=True
  - restore puts every backed-up file back and removes only the files apply added
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path

from .codescan import SKIP_DIRS, scan_code

MAX_FILES = 20_000
MAX_BYTES = 500 * 1024 * 1024
STORE = ".slopgate"
TEST_TIMEOUT = 300
_DIFF_CAP = 40


class WorkspaceError(Exception):
    """A refusal the caller should show to the user as is."""


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _project_files(root: Path):
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink() and not (set(p.relative_to(root).parts) & (SKIP_DIRS | {STORE})):
            yield p


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): _sha(p) for p in _project_files(root)}


def _session(session_dir: str | Path) -> tuple[Path, dict]:
    d = Path(session_dir).resolve()
    mf = d / "manifest.json"
    if d.parent.name != STORE or not mf.is_file():
        raise WorkspaceError(f"{d} is not a SlopGate session folder (expected <project parent>/{STORE}/<name>-<stamp> with manifest.json)")
    return d, json.loads(mf.read_text(encoding="utf8"))


def backup_clone(project: str | Path) -> dict:
    root = Path(project).resolve()
    if not root.is_dir():
        raise WorkspaceError(f"not a folder: {root}")
    if root.parent == root or len(root.parts) < 3:
        raise WorkspaceError(f"refusing to copy a drive root or top-level folder: {root}")
    files = list(_project_files(root))
    if not files:
        raise WorkspaceError("no files to back up (every file is in an excluded folder such as node_modules or .git)")
    total = sum(p.stat().st_size for p in files)
    if len(files) > MAX_FILES or total > MAX_BYTES:
        raise WorkspaceError(f"project too large to clone safely: {len(files)} files, {total // 1_000_000} MB "
                             f"(limits {MAX_FILES} files, {MAX_BYTES // 1_000_000} MB, excluding {sorted(SKIP_DIRS)})")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    sess = root.parent / STORE / f"{root.name}-{stamp}"
    n = 1
    while sess.exists():
        n += 1
        sess = root.parent / STORE / f"{root.name}-{stamp}-{n}"
    for sub in ("backup", "work"):
        for p in files:
            dest = sess / sub / p.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)
    hashes = _hashes(sess / "backup")
    src_hashes = {p.relative_to(root).as_posix(): _sha(p) for p in files}
    if hashes != src_hashes:  # the folder changed while it was being copied
        shutil.rmtree(sess, ignore_errors=True)
        raise WorkspaceError("the project changed while it was being copied; nothing was kept. Try again when it is idle.")
    (sess / "manifest.json").write_text(json.dumps({"original": str(root), "created": stamp, "files": hashes, "excluded": sorted(SKIP_DIRS)}, indent=1), encoding="utf8")
    return {"session_dir": str(sess), "backup": str(sess / "backup"), "work": str(sess / "work"), "original": str(root),
            "files": len(hashes), "megabytes": round(total / 1_000_000, 2),
            "excluded_folders": sorted(SKIP_DIRS),
            "note": "Edit files ONLY under `work`. The original is not touched until apply_clone(mode='apply')."}


def diff_sets(session_dir: str | Path) -> dict:
    d, mf = _session(session_dir)
    base, work = mf["files"], _hashes(d / "work")
    return {"added": sorted(set(work) - set(base)), "deleted": sorted(set(base) - set(work)),
            "modified": sorted(k for k in set(base) & set(work) if base[k] != work[k])}


def _key(f: dict) -> tuple:
    return (f["file"], f["rule"], f["source"])  # line numbers shift when code moves; text does not


def _line_diff(a: Path, b: Path) -> dict:
    x = a.read_text(encoding="utf8", errors="ignore").splitlines() if a.exists() else []
    y = b.read_text(encoding="utf8", errors="ignore").splitlines() if b.exists() else []
    plus = minus = 0
    for ln in difflib.unified_diff(x, y, lineterm="", n=0):
        if ln.startswith("+") and not ln.startswith("+++"):
            plus += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            minus += 1
    return {"added_lines": plus, "removed_lines": minus}


def _run_tests(cwd: Path, cmd: str) -> dict:
    try:
        # posix=False keeps Windows paths intact; drop the quote characters it leaves around tokens
        args = [t[1:-1] if len(t) > 1 and t[0] == t[-1] and t[0] in "\"'" else t for t in shlex.split(cmd, posix=False)]
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=TEST_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"ran": True, "ok": False, "detail": f"timed out after {TEST_TIMEOUT}s"}
    except OSError as exc:
        return {"ran": False, "ok": False, "detail": f"could not start `{cmd}`: {exc}"}
    out = (r.stdout + "\n" + r.stderr)
    m = re.findall(r"(\d+)\s+passed", out)
    return {"ran": True, "ok": r.returncode == 0, "exit_code": r.returncode, "passed": max(map(int, m)) if m else None,
            "tail": out.strip()[-600:]}


def verify_changes(session_dir: str | Path, test_command: str = "") -> dict:
    """Compare the clone against the backup. Findings are matched by (file, rule, source text), not line number."""
    d, mf = _session(session_dir)
    ch = diff_sets(d)
    before, after = scan_code(d / "backup"), scan_code(d / "work")
    kb, ka = {_key(f): f for f in before["findings"]}, {_key(f): f for f in after["findings"]}
    fixed = [kb[k] for k in kb if k not in ka]
    introduced = [ka[k] for k in ka if k not in kb]
    remaining = [ka[k] for k in ka if k in kb]
    touched = set(ch["modified"]) | set(ch["added"]) | set(ch["deleted"])
    flagged_files = {f["file"] for f in before["findings"]}
    # a changed file that had no finding is not wrong, but the user asked for it to be justified
    unrelated = [p for p in ch["modified"] if p not in flagged_files]
    details = {p: _line_diff(d / "backup" / p, d / "work" / p) for p in sorted(touched)[:_DIFF_CAP]}
    tests = {"before": None, "after": None}
    if test_command.strip():
        tests = {"before": _run_tests(d / "backup", test_command), "after": _run_tests(d / "work", test_command)}
    new_errors = [f for f in introduced if f["severity"] == "error"]
    reasons = []
    if new_errors:
        reasons.append(f"{len(new_errors)} new error-level finding(s) introduced by the changes")
    if tests["after"] and not tests["after"]["ok"]:
        reasons.append("the test command fails on the clone")
    if tests["before"] and tests["after"] and tests["before"].get("passed") and tests["after"].get("passed") is not None \
            and tests["after"]["passed"] < tests["before"]["passed"]:
        reasons.append(f"fewer tests pass than before ({tests['before']['passed']} -> {tests['after']['passed']})")
    return {"session_dir": str(d), "original": mf["original"], "changes": ch, "change_sizes": details,
            "findings": {"before": before["counts"], "after": after["counts"], "fixed": len(fixed), "introduced": len(introduced),
                         "remaining": len(remaining)},
            "fixed": fixed[:50], "introduced": introduced[:50], "remaining": remaining[:50],
            "changed_files_with_no_baseline_finding": unrelated, "tests": tests,
            "gate": {"pass": not reasons, "reasons": reasons},
            "not_checked": ["behaviour not covered by the test command", "languages the scanner does not read",
                            "whether each unrelated change was intended: review the list above"]}


def apply_clone(session_dir: str | Path, mode: str = "plan", force: bool = False, allow_delete: bool = False,
                test_command: str = "") -> dict:
    d, mf = _session(session_dir)
    orig = Path(mf["original"])
    if mode not in {"plan", "apply", "restore"}:
        raise WorkspaceError("mode must be plan, apply or restore")
    # the backup must still be what was recorded: it is the only way back
    if _hashes(d / "backup") != mf["files"]:
        raise WorkspaceError("the backup folder no longer matches its manifest; refusing to continue. Do not apply from this session.")
    if mode == "restore":
        return _restore(d, mf, orig)
    ch = diff_sets(d)
    drift = [p for p in ch["modified"] + ch["deleted"] if (orig / p).exists() and _sha(orig / p) != mf["files"][p]]
    drift += [p for p in ch["added"] if (orig / p).exists()]
    v = verify_changes(d, test_command)
    plan = {"copy": ch["added"] + ch["modified"], "delete": ch["deleted"] if allow_delete else [],
            "deletions_skipped": [] if allow_delete else ch["deleted"], "original_changed_since_backup": drift, "verify_gate": v["gate"]}
    if mode == "plan":
        return {"mode": "plan", "applied": False, **plan}
    if drift:
        raise WorkspaceError("the original changed after the backup was taken, applying would overwrite newer work in: "
                             + ", ".join(drift[:8]) + ". Take a new backup_clone and redo the changes.")
    if not v["gate"]["pass"] and not force:
        raise WorkspaceError("verification failed: " + "; ".join(v["gate"]["reasons"]) + ". Fix it in `work`, or pass force=true if you accept that.")
    for p in plan["copy"]:
        (orig / p).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(d / "work" / p, orig / p)
    for p in plan["delete"]:
        (orig / p).unlink(missing_ok=True)
    (d / "applied.json").write_text(json.dumps({"copied": plan["copy"], "added": ch["added"], "deleted": plan["delete"]}, indent=1), encoding="utf8")
    return {"mode": "apply", "applied": True, **plan, "restore": f"apply_clone(session_dir, mode='restore') puts the original back from {d / 'backup'}"}


def _restore(d: Path, mf: dict, orig: Path) -> dict:
    ap = d / "applied.json"
    done = json.loads(ap.read_text(encoding="utf8")) if ap.is_file() else {"copied": [], "added": [], "deleted": []}
    restored = []
    for p, h in mf["files"].items():
        dest = orig / p
        if not dest.exists() or _sha(dest) != h:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / "backup" / p, dest)
            restored.append(p)
    removed = []
    for p in done["added"]:
        if (orig / p).exists():
            (orig / p).unlink()
            removed.append(p)
    return {"mode": "restore", "applied": False, "restored": restored, "removed_added_files": removed,
            "matches_backup_now": all(_sha(orig / p) == h for p, h in mf["files"].items())}
