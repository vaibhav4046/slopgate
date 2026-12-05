"""Safe fix workflow for a real project: backup -> work on a clone -> verify -> apply (or restore).

Layout (outside the project, so nothing pollutes it):
    <project parent>/.slopgate/<name>-<stamp>/
        backup/          untouched copy, never edited by any tool here
        work/            the clone: this is where fixes are made
        manifest.json    sha256 of every backed-up file + the original path + a digest of those fields
        applied.json     written by apply BEFORE it copies: the intended file lists and their state

Rules enforced in code, not in prose:
  - tests run only in throwaway temp copies of backup/ and work/, never inside them
  - apply refuses if the backup no longer matches its manifest (corrupt backup)
  - apply refuses if the ORIGINAL changed since the backup (would overwrite the user's newer work)
  - apply refuses if the clone introduced new error-level findings (override: force=True)
  - deletions are only applied with allow_delete=True
  - a failed apply rolls itself back from the backup; applied.json records "in-progress" until it finished
  - restore touches ONLY the files apply touched, and skips any the user edited after apply (override: force=True)
  - every path read from manifest.json / applied.json must be relative and resolve inside the project

manifest.json carries a sha256 of its core fields (original, created, files, excluded). That is tamper-EVIDENCE
against accidents and naive hand edits only: someone with write access to the session folder can recompute it.
The real defences are the path checks above and the requirement that the session folder sits next to the
project it names (<project parent>/.slopgate/<project name>-<stamp>).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath, PureWindowsPath

from .codescan import SKIP_DIRS, scan_code, walk_files

MAX_FILES = 20_000
MAX_BYTES = 500 * 1024 * 1024
STORE = ".slopgate"
TEST_TIMEOUT = 300
_DIFF_CAP = 40
_CORE = ("original", "created", "files", "excluded")
_NOTHING = "nothing was applied; nothing to restore"


class WorkspaceError(Exception):
    """A refusal the caller should show to the user as is."""


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _project_files(root: Path):
    """Regular files under root; skipped folders, symlinks and junctions are never entered."""
    yield from walk_files(root, SKIP_DIRS)


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): _sha(p) for p in _project_files(root)}


def _save(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, indent=1), encoding="utf8")


def _digest(mf: dict) -> str:
    core = json.dumps({k: mf[k] for k in _CORE}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(core.encode("utf8")).hexdigest()


def _check_rel(p: object) -> str:
    """A path taken from session data must be a plain relative path: no drive, UNC, root or '..'."""
    if not isinstance(p, str) or not p or "\x00" in p:
        raise WorkspaceError(f"unsafe path in session data: {p!r}")
    for pure in (PurePosixPath(p), PureWindowsPath(p)):
        if pure.is_absolute() or pure.anchor or pure.drive or ".." in pure.parts:
            raise WorkspaceError(f"unsafe path in session data: {p!r}")
    return p


def _inside(root: Path, p: str) -> Path:
    """root/p, refused unless it resolves (through any symlink or junction) to somewhere under root."""
    dest = root / _check_rel(p)
    if not dest.resolve().is_relative_to(root.resolve()):
        raise WorkspaceError(f"refusing {p!r}: it resolves outside {root}")
    return dest


def _check_root(root: Path) -> None:
    if root.parent == root:  # C:\ or a UNC share root
        raise WorkspaceError(f"refusing to copy a drive or share root: {root}")
    try:
        home = Path.home().resolve()
    except (RuntimeError, OSError):
        home = None
    if home is not None and root == home:
        raise WorkspaceError(f"refusing to copy your whole home folder: {root}. Pick a project inside it.")


def _session(session_dir: str | Path) -> tuple[Path, dict]:
    d = Path(session_dir).resolve()
    mf_path = d / "manifest.json"
    if d.parent.name != STORE or not mf_path.is_file():
        raise WorkspaceError(f"{d} is not a SlopGate session folder (expected <project parent>/{STORE}/<name>-<stamp> with manifest.json)")
    try:
        mf = json.loads(mf_path.read_text(encoding="utf8"))
    except (OSError, ValueError) as exc:
        raise WorkspaceError(f"manifest.json is unreadable: {exc}") from exc
    if not isinstance(mf, dict) or any(k not in mf for k in _CORE) or not isinstance(mf["files"], dict) or not isinstance(mf["original"], str):
        raise WorkspaceError("manifest.json is malformed; refusing to continue.")
    if mf.get("manifest_sha256") != _digest(mf):
        raise WorkspaceError("manifest.json does not match its integrity digest (edited by hand or damaged); refusing to continue.")
    for p in mf["files"]:
        _check_rel(p)
    orig = Path(mf["original"]).resolve()
    if orig.parent != d.parent.parent or not d.name.startswith(orig.name + "-"):
        raise WorkspaceError(f"manifest names {orig} as the original, but this session folder does not belong to it "
                             f"(expected {orig.parent / STORE / (orig.name + '-<stamp>')}); refusing to continue.")
    return d, mf


def backup_clone(project: str | Path) -> dict:
    raw = str(project).strip()
    if not raw:
        raise WorkspaceError("path is empty: pass the project folder to back up")
    root = Path(raw).resolve()
    if not root.is_dir():
        raise WorkspaceError(f"not a folder: {root}")
    _check_root(root)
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
    mf = {"original": str(root), "created": stamp, "files": hashes, "excluded": sorted(SKIP_DIRS)}
    _save(sess / "manifest.json", {**mf, "manifest_sha256": _digest(mf)})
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


def _compare_findings(before: list[dict], after: list[dict]) -> tuple[list, list, list]:
    """(fixed, introduced, remaining) as a multiset difference: a second identical `assert True` is a new finding."""
    gb: dict[tuple, list] = {}
    ga: dict[tuple, list] = {}
    for store, items in ((gb, before), (ga, after)):
        for f in items:
            store.setdefault(_key(f), []).append(f)
    fixed, introduced, remaining = [], [], []
    for k in gb.keys() | ga.keys():
        b, a = gb.get(k, []), ga.get(k, [])
        n = min(len(a), len(b))
        remaining += a[:n]
        introduced += a[n:]
        fixed += b[n:]
    order = lambda f: (f["file"], f["line"], f["rule"])  # noqa: E731
    return sorted(fixed, key=order), sorted(introduced, key=order), sorted(remaining, key=order)


def _newlines(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _line_diff(a: Path, b: Path) -> dict:
    xb = a.read_bytes() if a.exists() else b""
    yb = b.read_bytes() if b.exists() else b""
    x = xb.decode("utf8", errors="ignore").splitlines()
    y = yb.decode("utf8", errors="ignore").splitlines()
    plus = minus = 0
    for ln in difflib.unified_diff(x, y, lineterm="", n=0):
        if ln.startswith("+") and not ln.startswith("+++"):
            plus += 1
        elif ln.startswith("-") and not ln.startswith("---"):
            minus += 1
    # splitlines() hides CRLF <-> LF: say so when that is the only difference
    return {"added_lines": plus, "removed_lines": minus,
            "line_endings_changed": bool(xb and yb and xb != yb and _newlines(xb) == _newlines(yb))}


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


def _run_tests_in_copy(src: Path, name: str, cmd: str) -> dict:
    """Run the test command in a throwaway copy so .coverage files, caches and logs never land in backup/ or work/."""
    with tempfile.TemporaryDirectory(prefix="slopgate-test-", ignore_cleanup_errors=True) as tmp:
        dst = Path(tmp) / name
        shutil.copytree(src, dst)
        return _run_tests(dst, cmd)


def _coverage_reasons(before: dict, after: dict) -> list[str]:
    """Findings can vanish if the clone's files stop being scanned (size cap, unreadable, file cap)."""
    seen = {s["file"] for s in before["skipped_files"]}
    lost = sorted(s["file"] for s in after["skipped_files"] if s["file"] not in seen)
    reasons = []
    if lost:
        reasons.append(f"{len(lost)} file(s) in the clone were not scanned (over the size cap or unreadable) although the "
                       f"backup's were: {', '.join(lost[:5])}")
    if after["file_cap_hit"] and not before["file_cap_hit"]:
        reasons.append("the clone has so many scannable files that the scan hit its file cap; some files were not scanned")
    return reasons


def verify_changes(session_dir: str | Path, test_command: str = "") -> dict:
    """Compare the clone against the backup. Findings are matched by (file, rule, source text), not line number,
    and counted as a multiset. Both sides are scanned with the ignore-file marker disabled, so a clone cannot
    hide findings by adding the marker. Tests run in temp copies of backup and work."""
    d, mf = _session(session_dir)
    ch = diff_sets(d)
    before, after = scan_code(d / "backup", honor_marker=False), scan_code(d / "work", honor_marker=False)
    fixed, introduced, remaining = _compare_findings(before["findings"], after["findings"])
    touched = set(ch["modified"]) | set(ch["added"]) | set(ch["deleted"])
    flagged_files = {f["file"] for f in before["findings"]}
    # a changed file that had no finding is not wrong, but the user asked for it to be justified
    unrelated = [p for p in ch["modified"] if p not in flagged_files]
    details = {p: _line_diff(d / "backup" / p, d / "work" / p) for p in sorted(touched)[:_DIFF_CAP]}
    tests = {"before": None, "after": None}
    if test_command.strip():
        name = Path(mf["original"]).name
        tests = {"before": _run_tests_in_copy(d / "backup", name, test_command), "after": _run_tests_in_copy(d / "work", name, test_command)}
    new_errors = [f for f in introduced if f["severity"] == "error"]
    reasons = []
    if new_errors:
        reasons.append(f"{len(new_errors)} new error-level finding(s) introduced by the changes")
    reasons += _coverage_reasons(before, after)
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
        return _restore(d, mf, orig, force)
    ch = diff_sets(d)
    dests = {p: _inside(orig, p) for p in ch["added"] + ch["modified"] + ch["deleted"]}
    drift = [p for p in ch["modified"] + ch["deleted"] if dests[p].exists() and _sha(dests[p]) != mf["files"][p]]
    drift += [p for p in ch["added"] if dests[p].exists()]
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
    record = {"state": "in-progress", "copied": plan["copy"], "added": ch["added"], "deleted": plan["delete"],
              "applied_sha": {p: _sha(d / "work" / p) for p in plan["copy"]}}
    _save(d / "applied.json", record)  # before touching the original, so a crash still leaves a trail restore can use
    try:
        for p in plan["copy"]:
            dests[p].parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / "work" / p, dests[p])
        for p in plan["delete"]:
            dests[p].unlink(missing_ok=True)
    except Exception as exc:
        stuck = _rollback(d, mf, dests, record)
        _save(d / "applied.json", {**record, "state": "in-progress" if stuck else "rolled-back"})
        tail = (f" Rollback could not undo: {', '.join(stuck[:8])}; fix the cause, then run mode='restore'." if stuck
                else " Everything it had copied was rolled back from the backup; the original is as it was.")
        raise WorkspaceError(f"apply failed ({type(exc).__name__}: {exc}).{tail}") from exc
    _save(d / "applied.json", {**record, "state": "complete"})
    return {"mode": "apply", "applied": True, **plan, "restore": f"apply_clone(session_dir, mode='restore') puts the original back from {d / 'backup'}"}


def _rollback(d: Path, mf: dict, dests: dict[str, Path], record: dict) -> list[str]:
    """Undo a half-finished apply from the backup. Returns the paths it could not undo."""
    stuck = []
    for p in record["copied"] + record["deleted"]:
        try:
            dest = dests[p]
            if p in mf["files"]:
                if not (dest.is_file() and _sha(dest) == mf["files"][p]):
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(d / "backup" / p, dest)
            elif dest.exists():
                dest.unlink()
        except OSError:
            stuck.append(p)
    return stuck


def _load_applied(d: Path) -> dict | None:
    ap = d / "applied.json"
    if not ap.is_file():
        return None
    try:
        rec = json.loads(ap.read_text(encoding="utf8"))
        if not isinstance(rec, dict) or not isinstance(rec.get("applied_sha", {}), dict):
            raise ValueError("not an applied.json object")
        for key in ("copied", "added", "deleted"):
            if not isinstance(rec.get(key, []), list):
                raise ValueError(f"{key} is not a list")
    except (OSError, ValueError) as exc:
        raise WorkspaceError(f"applied.json is unreadable: {exc}") from exc
    for key in ("copied", "added", "deleted"):
        for p in rec.get(key, []):
            _check_rel(p)
    return rec


def _restore(d: Path, mf: dict, orig: Path, force: bool) -> dict:
    """Put back ONLY what apply touched. A file the user changed after apply (differs from both the backup and the
    applied version) is left alone and listed in skipped_user_edited, unless force=True.
    matches_backup_now is judged over the touched files only."""
    rec = _load_applied(d)
    if rec is None or rec.get("state") in {"restored", "rolled-back"}:
        return {"mode": "restore", "applied": False, "restored": [], "removed_added_files": [], "skipped_user_edited": [],
                "matches_backup_now": None, "message": _NOTHING}
    base, applied_sha, added = mf["files"], rec.get("applied_sha", {}), set(rec.get("added", []))
    trust = force or rec.get("state") == "in-progress"  # mid-apply crash: a half-written file is ours, not the user's
    touched = [p for p in dict.fromkeys(rec.get("copied", []) + rec.get("deleted", [])) if p in added or p in base]
    restored, removed, skipped = [], [], []
    for p in touched:
        dest = _inside(orig, p)
        cur = _sha(dest) if dest.is_file() else None
        if cur is not None and cur != applied_sha.get(p) and not (p not in added and cur == base[p]) and not trust:
            skipped.append(p)
        elif p in added:
            if cur is not None:
                dest.unlink()
                removed.append(p)
        elif cur != base[p]:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / "backup" / p, dest)
            restored.append(p)
    if not skipped:
        _save(d / "applied.json", {**rec, "state": "restored"})
    return {"mode": "restore", "applied": False, "restored": restored, "removed_added_files": removed,
            "skipped_user_edited": skipped,
            "matches_backup_now": all((not _inside(orig, p).exists()) if p in added
                                      else (_inside(orig, p).is_file() and _sha(_inside(orig, p)) == base[p]) for p in touched)}
