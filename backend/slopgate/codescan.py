# slopgate: ignore-file (defines the patterns it scans for)
"""Line-level scan for fake, placeholder and stub code in a project folder.

Deterministic: Python is parsed with `ast` (exact line numbers, no regex guessing
for function bodies); other languages use narrow line regexes. No network, no LLM.
Every finding carries file, line and the source text, so it can be checked by eye.

Severity: error = the code pretends to do something it does not do;
warn = likely unfinished; info = worth a look.
"""
from __future__ import annotations

import ast
import os
import re
import warnings
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".next",
             ".pytest_cache", "vendor", "coverage", ".slopgate", ".mypy_cache", ".ruff_cache", ".claude", ".cursor", ".idea", ".vscode"}
PY, JS = {".py"}, {".js", ".jsx", ".ts", ".tsx", ".mjs", ".vue", ".svelte", ".html"}
MAX_BYTES = 400_000
MAX_FILES = 6000
MAX_SKIPPED_LISTED = 500
TEST_PATH = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|bench|benchmarks?|fixtures?|e2e)/|(?:^|/)test_[^/]*$|_test\.py$|\.(?:test|spec)\.[cm]?[jt]sx?$")
IGNORE_MARK = "slopgate: ignore-file"
_REPARSE_POINT = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT

# (rule, severity, message, regex). Applied per line to JS-family files; the generic ones to every file.
# dead-link is not here: it needs the whole tag to tell a real dead link from a button with a handler (_js_dead_links).
_JS_LINE = [
    ("empty-handler", "error", "empty event handler: the control does nothing",
     re.compile(r"on[cC]lick=\{\s*\(\s*\)\s*=>\s*\{\s*\}\s*\}|addEventListener\([^,]+,\s*(?:function\s*)?\(\s*\)\s*(?:=>)?\s*\{\s*\}\s*\)")),
    ("alert-as-feature", "error", "alert() used as the feature", re.compile(r"""onclick=["']\s*alert\(|^\s*alert\(""", re.I)),
    ("fake-async", "error", "setTimeout pretends the work finished",
     re.compile(r"setTimeout\([^;\n]*?(?:success|done|complete|saved|sent)[^;\n]*,\s*\d{3,5}\s*\)", re.I)),
    ("random-metric", "error", "Math.random() shown as a real number",
     re.compile(r"Math\.random\(\)[^\n]{0,60}(?:score|accuracy|confidence|percent|users?|price|revenue|count)", re.I)),
    ("not-implemented", "error", "throws 'not implemented'",
     re.compile(r"throw new Error\(\s*['\"`][^'\"`]*(?:not (?:yet )?implemented|todo|coming soon)", re.I)),
    ("empty-catch", "warn", "empty catch block swallows errors", re.compile(r"catch\s*(?:\([^)]*\))?\s*\{\s*\}")),
    ("skipped-test", "warn", "test is skipped or todo", re.compile(r"\b(?:it|test|describe)\.(?:skip|todo)\(|\bxit\(|\bxdescribe\(")),
    ("console-only-handler", "info", "handler only logs to the console",
     re.compile(r"(?:\bon[A-Z]\w*=\{|addEventListener\([^,]+,\s*)\(?[^)=]*\)?\s*=>\s*\{?\s*console\.log\([^)]*\)\s*;?\s*\}?")),
]
_ANY_LINE = [
    ("todo-left", "warn", "TODO/FIXME left in source", re.compile(r"(?:#|//|/\*|<!--)\s*(?:TODO|FIXME|XXX|HACK)\b")),
    ("lorem-ipsum", "error", "lorem ipsum placeholder text", re.compile(r"lorem ipsum", re.I)),
    ("placeholder-secret", "warn", "placeholder credential or URL in source",
     re.compile(r"""['"](?:your[-_ ]?(?:api[-_ ]?)?(?:key|token|secret)[-_ a-z]*|changeme|xxx+|replace[-_ ]me)['"]""", re.I)),
    ("fake-person", "warn", "stock fake name/email (John Doe, example.com address) shown as content",
     re.compile(r"\bJohn Doe\b|\bJane Doe\b|[\w.+-]+@example\.(?:com|org)")),
]
_PY_LINE = [
    ("skipped-test", "warn", "test is skipped", re.compile(r"@pytest\.mark\.(?:skip|xfail)\b|@unittest\.skip\b|\bpytest\.skip\(")),
]
_TEST_ONLY_SKIP = {"todo-left", "fake-person", "placeholder-secret", "empty-handler", "dead-link", "lorem-ipsum"}
_LITERAL_ERRORS = (ValueError, TypeError, MemoryError, RecursionError, SyntaxError)


# ---------------------------------------------------------------- file walking

def is_reparse(path: str | Path) -> bool:
    """True for symlinks and Windows directory junctions: the walk must not follow them out of the project."""
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    if isjunction is not None:
        return isjunction(path)
    try:  # Python < 3.12 has no isjunction
        return bool(getattr(os.lstat(path), "st_file_attributes", 0) & _REPARSE_POINT)
    except OSError:
        return True


def walk_files(root: str | Path, skip: set[str] = SKIP_DIRS):
    """Yield regular files under root in a stable order, pruning skipped folders, symlinks and junctions."""
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in skip and not is_reparse(os.path.join(dirpath, d)))
        for name in sorted(filenames):
            fp = os.path.join(dirpath, name)
            if name not in skip and os.path.isfile(fp) and not is_reparse(fp):
                yield Path(fp)


def iter_files(root: Path):
    """Scannable files (known language, under the size cap), at most MAX_FILES."""
    n = 0
    for p in walk_files(root):
        if p.suffix.lower() not in PY | JS:
            continue
        try:
            if p.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        n += 1
        if n > MAX_FILES:
            return
        yield p


def _finding(rel: str, line: int, rule: str, sev: str, msg: str, src: str) -> dict:
    return {"file": rel, "line": line, "rule": rule, "severity": sev, "message": msg, "source": src.strip()[:160]}


# ---------------------------------------------------------------- python helpers

def _name_of(node: ast.AST) -> str:
    """Final name of a Name / Attribute / Call / Subscript expression: `a.b.c(x)` -> 'c', `Protocol[T]` -> 'Protocol'."""
    if isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Subscript):
        node = node.value
    return getattr(node, "id", getattr(node, "attr", ""))


def _dec_names(fn: ast.AST) -> set[str]:
    return {_name_of(d) for d in getattr(fn, "decorator_list", [])}


def _is_abstractish(fn: ast.AST, parents: list[ast.AST]) -> bool:
    if _dec_names(fn) & {"abstractmethod", "overload", "abstractproperty"}:
        return True
    for p in parents:
        if isinstance(p, ast.ClassDef):
            if any(_name_of(b) in {"Protocol", "ABC", "ABCMeta"} for b in p.bases):
                return True
            if any(k.arg == "metaclass" and _name_of(k.value) == "ABCMeta" for k in p.keywords):
                return True
    return False


def _body_kind(body: list[ast.stmt]) -> str | None:
    """'pass' | 'ellipsis' | 'not-implemented' | 'literal-return' | None. A docstring alone does not count as work."""
    stmts = [s for s in body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str))]
    if not stmts:
        return "docstring-only"
    if len(stmts) != 1:
        return None
    s = stmts[0]
    if isinstance(s, ast.Pass):
        return "pass"
    if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis:
        return "ellipsis"
    if isinstance(s, ast.Raise) and s.exc is not None:
        if _name_of(s.exc) == "NotImplementedError":
            return "not-implemented"
    if isinstance(s, ast.Return) and isinstance(s.value, (ast.Dict, ast.List, ast.Constant)):
        v = s.value
        if isinstance(v, ast.Constant):
            if v.value in (None, True, False, 0, "") or not isinstance(v.value, (int, float, str)):
                return None  # trivial returns are normal
            return "literal-return"
        if not (getattr(v, "keys", None) or getattr(v, "elts", None)):
            return "literal-return"  # `return []` / `return {}`: judged by the function name and its unused parameters
        try:
            ast.literal_eval(v)  # only a fixed value counts: {"sent": order["id"]} depends on its input
        except _LITERAL_ERRORS:
            return None
        return "literal-return"
    return None


# fetch/load/... only; get_default_* and list_* builders of constants are normal
_DATA_VERBS = re.compile(r"^(?:fetch|load|get|find|search|query|compute|calculate|predict|score)(?:_|[A-Z0-9]|$)")


def _real_params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    a = fn.args
    names = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + [x.arg for x in (a.vararg, a.kwarg) if x]
    return [n for n in names if n not in {"self", "cls"}]


_ASSERT_NAME = re.compile(r"^(?:assert|check_|verify_|expect)")
_ASSERT_CALLS = {"raises", "warns", "fail", "approx", "deprecated_call"}


def _has_direct_check(fn: ast.AST) -> bool:
    for n in ast.walk(fn):
        if isinstance(n, ast.Assert):
            return True
        if isinstance(n, ast.Raise) and n.exc is not None and _name_of(n.exc) == "AssertionError":
            return True
        if isinstance(n, ast.Call):
            nm = _name_of(n)
            if nm in _ASSERT_CALLS or _ASSERT_NAME.match(nm):
                return True
    return False


def _calls_asserting_helper(fn: ast.AST, helpers: set[str]) -> bool:
    return any(isinstance(n, ast.Call) and _name_of(n) in helpers for n in ast.walk(fn))


def _is_sleep_stmt(s: ast.stmt) -> bool:
    return isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and ast.unparse(s.value.func) in {"time.sleep", "sleep"}


def _is_success_return(s: ast.stmt) -> bool:
    if not isinstance(s, ast.Return) or s.value is None:
        return False
    if isinstance(s.value, ast.Constant):
        return s.value.value is True
    return isinstance(s.value, ast.Dict) and bool(re.search(r"success|ok|done", ast.unparse(s.value), re.I))


def _fake_sleeps(node: ast.AST, inside: bool = False):
    """Line numbers of `time.sleep(..)` directly followed (same block, within 3 lines) by a success return,
    when no if/loop wraps the sleep. `while not up(): sleep()` then `return True` is a legitimate wait."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
        inside = False
    else:
        inside = inside or isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor))
    if not inside:
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if isinstance(block, list):
                for a, b in zip(block, block[1:]):
                    if _is_sleep_stmt(a) and _is_success_return(b) and b.lineno - a.lineno <= 3:
                        yield a.lineno
    for child in ast.iter_child_nodes(node):
        yield from _fake_sleeps(child, inside)


def _py_findings(rel: str, text: str, is_test: bool) -> list[dict]:
    out: list[dict] = []
    lines = text.splitlines()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # invalid-escape SyntaxWarnings are not our finding
            tree = ast.parse(text)
    except SyntaxError as exc:
        return [_finding(rel, exc.lineno or 1, "syntax-error", "error", f"does not parse: {exc.msg}", lines[(exc.lineno or 1) - 1] if lines else "")]
    is_conftest = rel.rsplit("/", 1)[-1] == "conftest.py"
    helpers = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
               and not n.name.startswith("test") and _has_direct_check(n)}

    def src(n: int) -> str:
        return lines[n - 1] if 0 < n <= len(lines) else ""

    def walk(node: ast.AST, parents: list[ast.AST]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _check_function(child, parents + [node])
            elif isinstance(child, ast.ExceptHandler):
                _check_handler(child)
            elif isinstance(child, ast.Assert) and isinstance(child.test, ast.Constant) and child.test.value is True:
                out.append(_finding(rel, child.lineno, "assert-true", "error", "assert True proves nothing", src(child.lineno)))
            walk(child, parents + [node])

    def _check_function(fn: ast.FunctionDef | ast.AsyncFunctionDef, parents: list[ast.AST]) -> None:
        if is_test and fn.name.startswith("test") and not is_conftest and "fixture" not in _dec_names(fn):
            if not (_has_direct_check(fn) or _calls_asserting_helper(fn, helpers)):
                out.append(_finding(rel, fn.lineno, "test-no-assert", "error",
                                    f"test `{fn.name}` never asserts anything: it cannot fail", src(fn.lineno)))
            return
        kind = _body_kind(fn.body)
        framework = bool(_dec_names(fn) - {"staticmethod", "classmethod"})  # click/typer/pytest hooks: a docstring body is the idiom
        if kind in {"pass", "ellipsis", "docstring-only"} and not _is_abstractish(fn, parents) and not fn.name.startswith("__") \
                and not (kind == "docstring-only" and framework):
            out.append(_finding(rel, fn.lineno, "stub-function", "warn",
                                f"`{fn.name}` has an empty body ({kind})", src(fn.lineno)))
        elif kind == "not-implemented" and not _is_abstractish(fn, parents):
            out.append(_finding(rel, fn.lineno, "stub-function", "error",
                                f"`{fn.name}` only raises NotImplementedError", src(fn.lineno)))
        elif kind == "literal-return" and _DATA_VERBS.match(fn.name) and not fn.name.startswith("get_default") \
                and _real_params(fn) and not is_test:
            out.append(_finding(rel, fn.lineno, "hardcoded-return", "warn",
                                f"`{fn.name}` takes no real action: it returns a fixed literal", src(fn.lineno)))

    def _check_handler(h: ast.ExceptHandler) -> None:
        only_pass = all(isinstance(s, ast.Pass) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)) for s in h.body)
        broad = h.type is None or getattr(h.type, "id", "") in {"Exception", "BaseException"}
        # a comment on the handler or inside it means someone decided to ignore the error on purpose
        explained = "#" in src(h.lineno) or any("#" in src(n) for n in range(h.lineno, (h.end_lineno or h.lineno) + 1))
        if only_pass and broad and not explained:
            out.append(_finding(rel, h.lineno, "swallowed-exception", "warn",
                                "broad except with `pass`: failures disappear silently", src(h.lineno)))

    walk(tree, [])
    for ln in _fake_sleeps(tree):
        out.append(_finding(rel, ln, "fake-sleep-result", "error", "sleep() then reports success: simulated work", src(ln)))
    for i, line in enumerate(lines, 1):
        for rule, sev, msg, rx in _PY_LINE:
            if rx.search(line):
                out.append(_finding(rel, i, rule, sev, msg, line))
    return out


# ---------------------------------------------------------------- JS / HTML helpers

def _line_findings(rel: str, text: str, rules: list) -> list[dict]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if len(line) > 600:  # minified blobs: not human-written, not scannable by line
            continue
        for rule, sev, msg, rx in rules:
            if rx.search(line):
                out.append(_finding(rel, i, rule, sev, msg, line))
    return out


_HANDLER_ATTR = re.compile(r"""\bon[A-Za-z]+\s*=|\brole\s*=\s*["']button|\bdata-(?:bs-)?(?:toggle|action|target|dismiss)\b|@click|\bv-on:|\bx-on:|\(click\)""")
_DEAD_HREF = re.compile(r"""href=["']#["']""")
_TAG_SPAN = 800


def _tag_end(text: str, i: int) -> int:
    """Index of the `>` that closes the tag we are inside at i (braces and `=>` inside handlers are skipped)."""
    depth, stop = 0, min(len(text), i + _TAG_SPAN)
    while i < stop:
        c = text[i]
        depth += (c == "{") - (c == "}")
        if c == ">" and depth <= 0 and text[i - 1] != "=":
            return i
        i += 1
    return stop


def _js_dead_links(rel: str, text: str) -> list[dict]:
    """href="#" is dead unless the same tag carries a handler (onClick/onclick/@click), role=button or a data-toggle."""
    out, lines = [], text.splitlines()
    for m in _DEAD_HREF.finditer(text):
        start = text.rfind("<", max(0, m.start() - _TAG_SPAN), m.start())
        if _HANDLER_ATTR.search(text[max(start, 0):_tag_end(text, m.end())]):
            continue
        ln = text.count("\n", 0, m.start()) + 1
        line = lines[ln - 1] if ln <= len(lines) else ""
        if len(line) <= 600:
            out.append(_finding(rel, ln, "dead-link", "error", 'href="#" link goes nowhere', line))
    return out


_JS_REGEX_PREV = set("(,=:[!&|?{};+-*%<>~^")
_JS_TEST_START = re.compile(
    r"^[ \t]*(?:it|test)(?:\.(?:only|concurrent))?\(\s*(['\"`])((?:\\.|(?!\1).)*?)\1\s*,\s*"
    r"(?:async\s*)?(?:(?:\([^)]*\)|\w+)\s*=>\s*|function\s*\w*\s*\([^)]*\)\s*)\{", re.M)
_JS_ASSERT = re.compile(r"\b(?:expect|assert)\b|\.should\b|\.to[A-Z]\w*\(|\b(?:get|find)(?:All)?By\w+\(")


def _skip_quoted(text: str, i: int) -> int:
    q, n = text[i], len(text)
    i += 1
    while i < n and text[i] != q and text[i] != "\n":
        i += 2 if text[i] == "\\" else 1
    return i + 1


def _skip_regex(text: str, i: int) -> int:
    """i is on `/`. Return the index after a regex literal and its flags, or i+1 if this is not one."""
    n, j, in_class = len(text), i + 1, False
    while j < n and text[j] != "\n":
        c = text[j]
        if c == "\\":
            j += 1
        elif c == "[":
            in_class = True
        elif c == "]":
            in_class = False
        elif c == "/" and not in_class:
            j += 1
            while j < n and text[j].isalpha():
                j += 1
            return j
        j += 1
    return i + 1


def _js_template(text: str, i: int) -> tuple[int, str]:
    """i is on the opening backtick. Return (index after the closing one, code inside `${...}`)."""
    code, n, i = [], len(text), i + 1
    while i < n and text[i] != "`":
        if text[i] == "\\":
            i += 2
        elif text.startswith("${", i):
            i, inner = _js_block(text, i + 2)
            code.append(inner)
        else:
            i += 1
    return i + 1, " ".join(code)


def _js_block(text: str, i: int) -> tuple[int, str]:
    """i is just after an opening `{`. Return (index after the matching `}`, the code with strings/comments/regexes blanked).
    Braces inside string, template and regex literals and comments do not count."""
    code, depth, n, prev = [], 1, len(text), ""
    while i < n:
        c = text[i]
        if c in "'\"":
            i = _skip_quoted(text, i)
            code.append('""')
            prev = '"'
            continue
        if c == "`":
            i, inner = _js_template(text, i)
            code.append('"" ' + inner)
            prev = '"'
            continue
        if text.startswith("//", i):
            i = text.find("\n", i)
            i = n if i < 0 else i
            continue
        if text.startswith("/*", i):
            i = text.find("*/", i + 2)
            i = n if i < 0 else i + 2
            continue
        if c == "/" and (not prev or prev in _JS_REGEX_PREV):
            j = _skip_regex(text, i)
            if j > i + 1:
                code.append("/r/")
                prev = "r"
                i = j
                continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1, "".join(code)
        code.append(c)
        if not c.isspace():
            prev = c
        i += 1
    return n, "".join(code)


def _js_no_expect(rel: str, text: str) -> list[dict]:
    out = []
    for m in _JS_TEST_START.finditer(text):
        _, body = _js_block(text, m.end())
        if not _JS_ASSERT.search(body):
            out.append(_finding(rel, text.count("\n", 0, m.start()) + 1, "test-no-assert", "error",
                                f"test '{m.group(2)[:60]}' never asserts anything", m.group(0)))
    return out


# ---------------------------------------------------------------- scan

def _scan_file(rel: str, suffix: str, text: str) -> list[dict]:
    is_test = bool(TEST_PATH.search(rel))
    out: list[dict] = []
    if suffix in PY:
        out += _py_findings(rel, text, is_test)
        extra, rules = [], _ANY_LINE
    else:
        rules = _JS_LINE + _ANY_LINE
        out += _js_no_expect(rel, text) if is_test else []
        extra = _js_dead_links(rel, text)
    for f in _line_findings(rel, text, rules) + extra:
        # TODO and fake-person inside tests/fixtures is normal; test files keep only the proof-of-test rules
        if is_test and f["rule"] in _TEST_ONLY_SKIP:
            continue
        out.append(f)
    return out


def scan_code(root: str | Path, honor_marker: bool = True) -> dict:
    """Scan a folder. Returns findings sorted error>warn>info then by file:line, plus honest coverage numbers.

    honor_marker=False scans files even when they carry the `slopgate: ignore-file` marker (use it when the
    files are not yours to exempt, e.g. comparing a clone against its backup). Files that could not be scanned
    (over the size cap, unreadable) are listed in `skipped_files`."""
    root = Path(root)
    findings: list[dict] = []
    skipped: list[dict] = []
    scanned = skipped_marked = 0
    cap_hit = False
    for p in walk_files(root):
        suffix = p.suffix.lower()
        if suffix not in PY | JS:
            continue
        rel = p.relative_to(root).as_posix()
        try:
            if p.stat().st_size > MAX_BYTES:
                skipped.append({"file": rel, "reason": f"over {MAX_BYTES // 1000} KB"})
                continue
            if scanned + skipped_marked >= MAX_FILES:
                cap_hit = True
                break
            text = p.read_text(encoding="utf-8-sig", errors="ignore")  # utf-8-sig: a BOM must not look like a syntax error
        except OSError as exc:
            skipped.append({"file": rel, "reason": f"unreadable: {exc.__class__.__name__}"})
            continue
        if honor_marker and IGNORE_MARK in text[:400]:
            skipped_marked += 1
            continue
        scanned += 1
        try:
            findings += _scan_file(rel, suffix, text)
        except Exception as exc:  # one odd file must not abort the scan of the rest
            findings.append(_finding(rel, 1, "scan-error", "info", f"could not analyse this file: {type(exc).__name__}: {str(exc)[:100]}", ""))
    rank = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (rank[f["severity"]], f["file"], f["line"]))
    by_sev = {s: sum(1 for f in findings if f["severity"] == s) for s in rank}
    return {"root": str(root), "files_scanned": scanned, "files_skipped_by_marker": skipped_marked,
            "file_cap_hit": cap_hit, "counts": by_sev, "findings": findings,
            "skipped_files": skipped[:MAX_SKIPPED_LISTED], "skipped_count": len(skipped),
            "not_checked": ["languages other than Python/JS/TS/Vue/Svelte/HTML", "runtime behaviour (use the test suite)",
                            f"files over {MAX_BYTES // 1000} KB", "business logic correctness"]}
