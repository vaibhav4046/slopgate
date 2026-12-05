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
import re
from pathlib import Path

SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", ".next",
             ".pytest_cache", "vendor", "coverage", ".slopgate", ".mypy_cache", ".ruff_cache", ".claude", ".cursor", ".idea", ".vscode"}
PY, JS = {".py"}, {".js", ".jsx", ".ts", ".tsx", ".mjs", ".vue", ".svelte", ".html"}
MAX_BYTES = 400_000
MAX_FILES = 6000
TEST_PATH = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|bench|benchmarks?|fixtures?|e2e)/|(?:^|/)test_[^/]*$|_test\.py$|\.(?:test|spec)\.[cm]?[jt]sx?$")
IGNORE_MARK = "slopgate: ignore-file"

# (rule, severity, message, regex). Applied per line to JS-family files; the generic ones to every file.
_JS_LINE = [
    ("empty-handler", "error", "empty event handler: the control does nothing",
     re.compile(r"on[cC]lick=\{\s*\(\s*\)\s*=>\s*\{\s*\}\s*\}|addEventListener\([^,]+,\s*(?:function\s*)?\(\s*\)\s*(?:=>)?\s*\{\s*\}\s*\)")),
    ("dead-link", "error", 'href="#" link goes nowhere', re.compile(r"""href=["']#["']""")),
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
    ("assert-true", "error", "assert True proves nothing", re.compile(r"^\s*assert\s+True\s*(?:#.*)?$")),
    ("fake-sleep-result", "error", "sleep() then reports success: simulated work",
     re.compile(r"time\.sleep\([^)]*\)\s*(?:#.*)?$")),  # confirmed against the next lines in _py_sleep_fake
]


def _finding(rel: str, line: int, rule: str, sev: str, msg: str, src: str) -> dict:
    return {"file": rel, "line": line, "rule": rule, "severity": sev, "message": msg, "source": src.strip()[:160]}


def _is_abstractish(fn: ast.AST, parents: list[ast.AST]) -> bool:
    names = {getattr(d, "id", getattr(d, "attr", "")) for d in getattr(fn, "decorator_list", [])}
    if names & {"abstractmethod", "overload", "abstractproperty"}:
        return True
    return any(isinstance(p, ast.ClassDef) and any(getattr(b, "id", getattr(b, "attr", "")) in {"Protocol", "ABC"}
                                                   for b in p.bases) for p in parents)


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
        call = s.exc.func if isinstance(s.exc, ast.Call) else s.exc
        if getattr(call, "id", "") == "NotImplementedError":
            return "not-implemented"
    if isinstance(s, ast.Return) and isinstance(s.value, (ast.Dict, ast.List, ast.Constant)):
        v = s.value
        if isinstance(v, ast.Constant) and v.value in (None, True, False, 0, ""):
            return None  # trivial returns are normal
        if isinstance(v, (ast.Dict, ast.List)) and (getattr(v, "keys", None) or getattr(v, "elts", None)):
            try:
                ast.literal_eval(v)  # only a fixed value counts: {"sent": order["id"]} depends on its input
            except ValueError:
                return None
            return "literal-return"
    return None


_DATA_VERBS = re.compile(r"^(?:fetch|get|load|query|search|find|list|send|submit|save|create|update|delete|predict|analy[sz]e|"
                         r"generate|classify|score|verify|validate|authenticate|login|charge|pay|upload|download|sync)", re.I)


def _py_findings(rel: str, text: str, is_test: bool) -> list[dict]:
    out: list[dict] = []
    lines = text.splitlines()
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [_finding(rel, exc.lineno or 1, "syntax-error", "error", f"does not parse: {exc.msg}", lines[(exc.lineno or 1) - 1] if lines else "")]

    def src(n: int) -> str:
        return lines[n - 1] if 0 < n <= len(lines) else ""

    def walk(node: ast.AST, parents: list[ast.AST]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _check_function(child, parents + [node])
            elif isinstance(child, ast.ExceptHandler):
                _check_handler(child)
            walk(child, parents + [node])

    def _check_function(fn: ast.FunctionDef | ast.AsyncFunctionDef, parents: list[ast.AST]) -> None:
        if is_test and fn.name.startswith("test"):
            has_check = any(isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and "raises" in ast.unparse(n.func))
                            or (isinstance(n, ast.Call) and getattr(n.func, "attr", "").startswith("assert"))
                            for n in ast.walk(fn))
            if not has_check:
                out.append(_finding(rel, fn.lineno, "test-no-assert", "error",
                                    f"test `{fn.name}` never asserts anything: it cannot fail", src(fn.lineno)))
            return
        kind = _body_kind(fn.body)
        if kind in {"pass", "ellipsis", "docstring-only"} and not _is_abstractish(fn, parents) and not fn.name.startswith("__"):
            out.append(_finding(rel, fn.lineno, "stub-function", "warn",
                                f"`{fn.name}` has an empty body ({kind})", src(fn.lineno)))
        elif kind == "not-implemented" and not _is_abstractish(fn, parents):
            out.append(_finding(rel, fn.lineno, "stub-function", "error",
                                f"`{fn.name}` only raises NotImplementedError", src(fn.lineno)))
        elif kind == "literal-return" and _DATA_VERBS.match(fn.name) and not is_test:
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
    for i, line in enumerate(lines, 1):
        for rule, sev, msg, rx in _PY_LINE:
            if rule == "fake-sleep-result":
                if rx.search(line) and re.search(r"return\s+(?:\{[^}]*(?:success|ok|done)|True)", "\n".join(lines[i:i + 3]), re.I):
                    out.append(_finding(rel, i, rule, sev, msg, line))
            elif rx.search(line):
                out.append(_finding(rel, i, rule, sev, msg, line))
    return out


def _line_findings(rel: str, text: str, rules: list) -> list[dict]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if len(line) > 600:  # minified blobs: not human-written, not scannable by line
            continue
        for rule, sev, msg, rx in rules:
            if rx.search(line):
                out.append(_finding(rel, i, rule, sev, msg, line))
    return out


def _js_no_expect(rel: str, text: str) -> list[dict]:
    out = []
    for m in re.finditer(r"^\s*(?:it|test)\(\s*(['\"`])(.*?)\1\s*,\s*(?:async\s*)?(?:\(\s*\)|\w+)\s*=>\s*\{", text, re.M):
        depth, j = 1, m.end()
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        if not re.search(r"\bexpect\(|\bassert\b|\.should\b|toMatchSnapshot", text[m.end():j]):
            out.append(_finding(rel, text.count("\n", 0, m.start()) + 1, "test-no-assert", "error",
                                f"test '{m.group(2)[:60]}' never asserts anything", m.group(0)))
    return out


def iter_files(root: Path):
    n = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file() or (set(p.relative_to(root).parts) & SKIP_DIRS):
            continue
        if p.suffix.lower() not in PY | JS or p.stat().st_size > MAX_BYTES:
            continue
        n += 1
        if n > MAX_FILES:
            return
        yield p


def scan_code(root: str | Path) -> dict:
    """Scan a folder. Returns findings sorted error>warn>info then by file:line, plus honest coverage numbers."""
    root = Path(root)
    findings: list[dict] = []
    scanned = skipped_marked = 0
    for p in iter_files(root):
        text = p.read_text(encoding="utf8", errors="ignore")
        if IGNORE_MARK in text[:400]:
            skipped_marked += 1
            continue
        rel = p.relative_to(root).as_posix()
        is_test = bool(TEST_PATH.search(rel))
        scanned += 1
        if p.suffix.lower() in PY:
            findings += _py_findings(rel, text, is_test)
            rules = _ANY_LINE
        else:
            rules = _JS_LINE + _ANY_LINE
            findings += _js_no_expect(rel, text) if is_test else []
        for f in _line_findings(rel, text, rules):
            # TODO and fake-person inside tests/fixtures is normal; test files keep only the proof-of-test rules
            if is_test and f["rule"] in {"todo-left", "fake-person", "placeholder-secret", "empty-handler", "dead-link", "lorem-ipsum"}:
                continue
            findings.append(f)
    rank = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (rank[f["severity"]], f["file"], f["line"]))
    by_sev = {s: sum(1 for f in findings if f["severity"] == s) for s in rank}
    return {"root": str(root), "files_scanned": scanned, "files_skipped_by_marker": skipped_marked,
            "file_cap_hit": scanned >= MAX_FILES, "counts": by_sev, "findings": findings,
            "not_checked": ["languages other than Python/JS/TS/Vue/Svelte/HTML", "runtime behaviour (use the test suite)",
                            f"files over {MAX_BYTES // 1000} KB", "business logic correctness"]}
