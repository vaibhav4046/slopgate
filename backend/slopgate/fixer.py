"""Fixer Agent — minimal patch + regression test for reproduced bugs only.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

The fixer only runs when the Reproducer actually crashed the PoC. It
works in three honest stages:

1. Write a regression test derived from the PoC into a throwaway copy of
   the repo and confirm the test FAILS there (the bug is real).
2. Attempt a minimal, mechanical repair for the small set of crash
   classes it can fix safely by construction (see _REPAIRS):
   ZeroDivisionError, IndexError, KeyError, AttributeError on None.
   For a zero divisor the repair inserts a guard that RAISES
   ValueError("division by zero") — it preserves the original error
   contract (a crash stays a crash, but a meaningful, catchable one
   naming the bad input) instead of silently returning a sentinel
   such as float('inf'), which would change the function's behaviour
   for every caller. The regression test for a divide-by-zero asserts
   the raise (pytest.raises), not a clean exit. For IndexError /
   KeyError the guard returns None so the crashing call completes;
   those are documented as draft-only sentinel repairs for human
   review.
3. If no safe mechanical repair applies, return the regression test plus
   a note naming the crashing location — never a fabricated patch.

Nothing is ever written to the real repo: all work happens on a temp copy.
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .models import FixResult

# Maps an exception name seen in the crash to a guard we can insert.
# Each entry: (regex matching the crashing line's function call context,
#              guard template). Repairs are deliberately narrow.
_REPAIRABLE = ("ZeroDivisionError", "IndexError", "KeyError", "AttributeError")


def _crash_exception(stderr: str, stdout: str) -> str | None:
    combined = stdout + "\n" + stderr
    m = re.search(r"(\w+(?:Error|Exception))\s*:", combined)
    return m.group(1) if m else None


def _crash_location(stderr: str, stdout: str) -> tuple[str | None, int | None]:
    """Best-effort (file, line) of the last frame inside the repo copy."""
    combined = stdout + "\n" + stderr
    frames = re.findall(r'File "([^"]+)", line (\d+)', combined)
    for path, line in reversed(frames):
        # Skip the PoC file itself (poc.py/poc.ts/poc.mjs) and stdlib frames.
        # NOTE: the sandbox temp dir is named slopgate-poc-*, so match on the
        # file basename, not on a "poc" substring of the whole path.
        if Path(path).name.startswith("poc") or "site-packages" in path:
            continue
        return path, int(line)
    return None, None


def _infer_exception(repo_path: Path, function_name: str | None,
                     file_hint: str | None) -> str | None:
    """Infer the crash class from the crashing function's source, for
    PoCs that swallow the exception (e.g. try/except -> SystemExit(1),
    which exits silently with no traceback). The regression test remains
    the ground truth: a wrong inference fails the test and the patch is
    discarded, so this can only ever produce a patch the PoC itself
    validates."""
    if not function_name:
        return None
    candidates: list[Path] = []
    if file_hint:
        cand = repo_path / file_hint
        if cand.is_file():
            candidates.append(cand)
    if not candidates:
        for py in sorted(repo_path.rglob("*.py")):
            if "tests" in py.parts:
                continue
            try:
                if function_name in py.read_text(errors="ignore"):
                    candidates.append(py)
            except OSError:
                continue
    for target in candidates:
        try:
            source = target.read_text(encoding="utf-8")
        except OSError:
            continue
        span = _find_function_span(source, function_name)
        if span is None:
            continue
        body = "\n".join(source.splitlines()[span[0]:span[1]])
        if re.search(r"\breturn\b[^#\n]* / ", body):
            return "ZeroDivisionError"
        if re.search(r"\[\s*[A-Za-z_]\w*\s*\]", body):
            return "IndexError"
        if re.search(r"\[[\"'][^\"']+[\"']\]", body):
            return "KeyError"
    return None


def _find_function_span(source: str, name: str) -> tuple[int, int] | None:
    """(start_line, end_line) 0-based of a top-level def/class body."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
                and node.name == name:
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            return node.lineno - 1, end
    return None


def _attempt_repair(source: str, exc: str, crash_line_no: int | None) -> str | None:
    """Return patched source, or None if no safe repair applies.

    ZeroDivisionError: the guard RAISES ValueError("division by zero")
    for a zero divisor. Returning a sentinel (e.g. float('inf')) would
    silently change the function's behaviour for every caller — a crash
    stays a crash, but a meaningful, catchable one naming the bad
    input. The regression test asserts the raise, not a clean exit.
    IndexError / KeyError: the guard returns None so the crashing call
    completes; a draft-only sentinel repair for human review.
    """
    lines = source.splitlines()
    if exc == "ZeroDivisionError":
        # Guard every division in the crashing function: `a / b` -> guarded.
        # We patch the division expression on/near the crash line.
        for i in range(max(0, (crash_line_no or 1) - 1), len(lines)):
            if "/" in lines[i] and "return" in lines[i]:
                indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
                expr = lines[i].strip()
                # Only patch a simple `return <x> / <y>` shape.
                m = re.match(r"return\s+(.+?)\s*/\s*(.+)", expr)
                if not m:
                    continue
                num, den = m.group(1), m.group(2)
                new = (f"{indent}if {den} == 0:\n"
                       f"{indent}    raise ValueError(\"division by zero\")\n"
                       f"{indent}return {num} / {den}")
                lines[i] = new
                return "\n".join(lines) + "\n"
        return None
    if exc == "IndexError":
        for i in range(max(0, (crash_line_no or 1) - 1), len(lines)):
            if re.search(r"\[\s*\d+\s*\]|\[\s*[a-zA-Z_]\w*\s*\]", lines[i]):
                indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
                stripped = lines[i].strip()
                m = re.match(r"return\s+(.+)", stripped)
                if not m:
                    continue
                expr = m.group(1)
                # `return seq[idx]` -> bounds-checked version.
                m2 = re.match(r"(\w+)\[([^\]]+)\](.*)", expr)
                if not m2:
                    continue
                seq, idx, rest = m2.groups()
                new = (f"{indent}if not {seq} or {idx} >= len({seq}) or {idx} < -len({seq}):\n"
                       f"{indent}    return None\n"
                       f"{indent}return {seq}[{idx}]{rest}")
                lines[i] = new
                return "\n".join(lines) + "\n"
        return None
    if exc == "KeyError":
        for i in range(max(0, (crash_line_no or 1) - 1), len(lines)):
            # `mapping[key]` or `mapping["literal"]` on a return line.
            m = re.search(r"(\w+)\[([^\]]+)\]", lines[i])
            if m and "return" in lines[i]:
                indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
                mapping, key = m.group(1), m.group(2).strip()
                stripped = lines[i].strip()
                expr = re.sub(r"return\s+", "", stripped)
                new = (f"{indent}if {key} not in {mapping}:\n"
                       f"{indent}    return None\n"
                       f"{indent}return {expr}")
                lines[i] = new
                return "\n".join(lines) + "\n"
        return None
    return None


def _poc_import_lines(poc_code: str) -> list[str]:
    """Import statements from the PoC, so a generated test can import
    the same names the PoC used."""
    try:
        tree = ast.parse(poc_code)
    except SyntaxError:
        return []
    lines = poc_code.splitlines()
    out: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            start = (node.lineno or 1) - 1
            end = getattr(node, "end_lineno", node.lineno) or node.lineno
            out.extend(lines[start:end])
    return out


def _poc_call_args(poc_code: str, function_name: str) -> str | None:
    """The literal argument list of the first direct call to
    ``function_name`` in the PoC, e.g. ``"10, 0"`` for
    ``divide(10, 0)``. None when the call cannot be extracted (call via
    attribute, non-literal args, no call at all)."""
    try:
        tree = ast.parse(poc_code)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Name) and func.id == function_name):
            continue
        if node.keywords:
            return None
        args: list[str] = []
        for a in node.args:
            if isinstance(a, ast.Constant):
                args.append(repr(a.value))
            else:
                return None
        return ", ".join(args)
    return None


def _build_regression_test(poc_code: str, function_name: str | None,
                           exc: str) -> tuple[str, str]:
    """Regression test source for the crash class, plus a short note on
    what it asserts.

    ZeroDivisionError: the fix RAISES ValueError, so the test asserts
    the raise (``pytest.raises``) on the PoC's own call — never a clean
    exit. When the call cannot be extracted, the test runs the PoC and
    asserts it fails with ValueError in stderr. Other crash classes:
    the original PoC-runner test (assert the PoC exits 0 once fixed).
    """
    test_name = (function_name or "bug").strip() or "bug"
    slug = re.sub(r"[^a-z0-9_]", "_", test_name.lower())
    if exc == "ZeroDivisionError" and function_name:
        call_args = _poc_call_args(poc_code, function_name)
        imports = _poc_import_lines(poc_code)
        if call_args is not None and imports:
            test = (
                f'"""Regression test generated by SlopGate Fixer from the PoC.\n\n'
                f"The guard raises ValueError for a zero divisor — the test\n"
                f"asserts the raise, not a clean exit: returning a sentinel\n"
                f"would silently change the function's behaviour.\n"
                f'"""\n'
                f"import pytest\n"
                + "\n".join(imports) + "\n\n\n"
                f"def test_regression_{slug}():\n"
                f"    with pytest.raises(ValueError):\n"
                f"        {function_name}({call_args})\n"
            )
            return test, ("regression test asserts the guard raises "
                          "ValueError for a zero divisor")
        test = (
            f'"""Regression test generated by SlopGate Fixer from the PoC."""\n'
            f"import os, subprocess, sys\n"
            f"from pathlib import Path\n\n\n"
            f"def test_regression_{slug}():\n"
            f"    poc = Path(__file__).with_name('poc_repro.py')\n"
            f"    poc.write_text({poc_code!r}, encoding='utf-8')\n"
            f"    root = Path(__file__).parent.parent\n"
            f"    env = dict(os.environ)\n"
            f"    env['PYTHONPATH'] = str(root)\n"
            f"    proc = subprocess.run([sys.executable, str(poc)],\n"
            f"                          capture_output=True, text=True, timeout=20,\n"
            f"                          cwd=str(root), env=env)\n"
            f"    assert proc.returncode != 0, 'expected the PoC to fail, but it exited 0'\n"
            f"    assert 'ValueError' in proc.stderr, proc.stderr[-2000:]\n"
        )
        return test, ("regression test asserts the PoC fails with "
                      "ValueError (zero-divisor guard raises)")
    # Other crash classes: the original PoC-runner test — the PoC must
    # exit 0 once the guard is in place. The test runs the PoC from the
    # repo root with PYTHONPATH set to the repo root, so PoCs that import
    # repo modules work (a test that runs from tests/ with no PYTHONPATH
    # fails every such PoC, fixed or not).
    test = (
        f'"""Regression test generated by SlopGate Fixer from the PoC."""\n'
        f"import os, subprocess, sys\n"
        f"from pathlib import Path\n\n\n"
        f"def test_regression_{slug}():\n"
        f"    poc = Path(__file__).with_name('poc_repro.py')\n"
        f"    poc.write_text({poc_code!r}, encoding='utf-8')\n"
        f"    root = Path(__file__).parent.parent\n"
        f"    env = dict(os.environ)\n"
        f"    env['PYTHONPATH'] = str(root)\n"
        f"    proc = subprocess.run([sys.executable, str(poc)],\n"
        f"                          capture_output=True, text=True, timeout=20,\n"
        f"                          cwd=str(root), env=env)\n"
        f"    assert proc.returncode == 0, proc.stderr[-2000:]\n"
    )
    return test, "regression test asserts the PoC exits 0 once fixed"


def _run_pytest(repo_copy: Path, timeout: int = 60) -> tuple[bool | None, str]:
    import sys
    # PYTHONPATH=repo root: the repo's own tests and the generated
    # regression test import repo modules (e.g. `from py_buggy.calc import
    # divide`); without it they fail with ModuleNotFoundError.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(repo_copy)}
    import sys
    # PYTHONPATH=repo root: the repo's own tests and the generated
    # regression test import repo modules (e.g. `from py_buggy.calc import
    # divide`); without it they fail with ModuleNotFoundError.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONPATH": str(repo_copy)}
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "tests"], cwd=str(repo_copy),
            capture_output=True, text=True, timeout=timeout, env=env,
        )
        out = (proc.stdout + proc.stderr)[-3000:]
        return proc.returncode == 0, out
    except subprocess.TimeoutExpired:
        return None, "test run timed out"
    except OSError as exc:
        return None, f"could not run tests: {exc}"


class FixerAgent:
    """Draft a minimal patch + regression test for a reproduced bug."""

    def propose_fix(self, repo_path: Path, poc_code: str,
                    reproducer_stdout: str, reproducer_stderr: str,
                    function_name: str | None = None,
                    file_hint: str | None = None) -> FixResult:
        result = FixResult(attempted=True)
        if not Path(repo_path).is_dir():
            result.note = "repo path not available; no fix attempted"
            return result
        exc = _crash_exception(reproducer_stdout, reproducer_stderr)
        inferred = False
        if exc is None:
            # PoC swallowed the exception (e.g. try/except -> SystemExit):
            # infer the crash class from the crashing function's source.
            exc = _infer_exception(repo_path, function_name, file_hint)
            inferred = exc is not None
        if exc is None:
            result.note = ("no exception found in reproducer output and none "
                           "could be inferred from the crashing function; "
                           "no fix attempted")
            return result
        if exc not in _REPAIRABLE:
            result.note = (f"crash is {exc}; no safe mechanical repair "
                           "applies — needs a human fix")
            return result

        crash_file, crash_line = _crash_location(reproducer_stdout, reproducer_stderr)
        # Regression test derived from the PoC: it must fail before the fix
        # and PASS after it. For a zero divisor that means asserting the
        # guard RAISES ValueError (see _build_regression_test); for other
        # crash classes it means the original PoC exits 0 once fixed.
        regression_test, _test_note = _build_regression_test(
            poc_code, function_name, exc)
        result.regression_test = regression_test
        result.regression_test_path = "tests/test_slopgate_regression.py"

        tmp = Path(tempfile.mkdtemp(prefix="slopgate-fix-"))
        try:
            copy = tmp / "repo"
            shutil.copytree(repo_path, copy,
                            ignore=shutil.ignore_patterns(
                                ".git", "__pycache__", "node_modules",
                                ".venv", ".pytest_cache"))
            # 1. Write regression test + PoC; confirm the test FAILS pre-fix.
            tests_dir = copy / "tests"
            tests_dir.mkdir(parents=True, exist_ok=True)
            (tests_dir / "test_slopgate_regression.py").write_text(regression_test)
            (tests_dir / "poc_repro.py").write_text(poc_code)
            passed, out = _run_pytest(copy)
            if passed:
                result.note = ("regression test passed before any fix — "
                               "PoC does not fail against this checkout")
                result.test_output = out
                return result

            # 2. Locate the crashing source file inside the copy.
            target_file: Path | None = None
            if crash_file:
                # Traceback paths point at the reproducer sandbox copy
                # (<tmp>/repo/<relpath>); map back into this temp copy.
                if "/repo/" in crash_file:
                    rel = crash_file.split("/repo/", 1)[1]
                    cand = copy / rel
                    if cand.is_file():
                        target_file = cand
                if target_file is None:
                    rel = Path(crash_file)
                    candidates = [copy / rel, copy / rel.name]
                    for c in candidates:
                        if c.is_file():
                            target_file = c
                            break
            if target_file is None and file_hint:
                cand = copy / file_hint
                if cand.is_file():
                    target_file = cand
            if target_file is None:
                # Fall back: first python file defining the named function.
                for py in sorted(copy.rglob("*.py")):
                    if "tests" in py.parts:
                        continue
                    if function_name and function_name in py.read_text(errors="ignore"):
                        target_file = py
                        break
            if target_file is None or target_file.suffix != ".py":
                result.note = ("could not locate a Python source file for the "
                               "crash; regression test kept, no patch drafted")
                result.test_output = out
                return result

            original = target_file.read_text(encoding="utf-8")
            patched = _attempt_repair(original, exc, crash_line)
            if patched is None:
                result.note = (f"no safe mechanical repair for {exc} at the "
                               "crash site; regression test kept, no patch drafted")
                result.test_output = out
                return result

            # 3. Apply patch to the copy, re-run tests.
            target_file.write_text(patched, encoding="utf-8")
            passed_after, out_after = _run_pytest(copy)
            result.tests_passed = passed_after
            result.test_output = out_after
            if passed_after:
                result.patch_applied = True
                import difflib
                diff = difflib.unified_diff(
                    original.splitlines(keepends=True),
                    patched.splitlines(keepends=True),
                    fromfile=f"a/{target_file.relative_to(copy)}",
                    tofile=f"b/{target_file.relative_to(copy)}",
                )
                result.patch = "".join(diff)
                result.note = ("minimal guard patch applied to temp copy; "
                               "regression test and suite pass" +
                               (" (crash class inferred from the crashing "
                                "function's source — the PoC swallowed the "
                                "traceback)" if inferred else ""))
            else:
                result.patch = None
                result.note = ("patch applied to temp copy but tests still "
                               "fail — patch discarded, regression test kept")
            return result
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
