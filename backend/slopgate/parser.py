"""Parser Agent — extract structured claims from a raw report.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Regex-based extraction works with no API key and no network. An LLM
extraction path is available only when SLOPAGATE_LLM_PARSER=1 and an
``OPENAI_API_KEY`` is set; it is never required and never overrides the
regex results — it only fills fields the regex pass missed.

Backtick-less reports (2 Dec 2026): a report that never puts file /
symbol names in backticks used to yield no claims at all — worse,
"the divide function crashes" was misread as a function called
"crashes" (the word after "function"), so a REAL bug report came back
HALLUCINATED on a phantom claim. ``parse_report(text, repo_path=...)``
closes that gap: a repo-aware pass re-scans the prose and validates
each bare mention against the real checkout (file list + AST/regex
symbol index from evidence.py). The safe direction is absolute — a
candidate that resolves to exactly one real file/symbol becomes a
claim; a strong-shaped candidate that resolves to nothing is still
claimed literally so evidence can disprove it; a weak-shaped candidate
that resolves to nothing is dropped (ordinary English must never
become a claim); a candidate with several matches is ambiguous,
recorded in ``ParsedReport.ambiguous_symbols``, and never guessed.
Without a repo, ``parse_report(text)`` behaves exactly as before.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from .config import env
from .models import ParsedReport

_FILE_RE = re.compile(
    r"(?:^|[\s\"'`(\[])"
    r"((?:src|lib|app|pkg|backend|tests?|test|docs?|api|core|utils?)/"
    r"[A-Za-z0-9_.\-/$]+?\.(?:py|ts|tsx|js|jsx|mts|cts|go|rs|java|rb|php|c|cpp|h))"
    r"(?:[\s\"'`)\].,;:]|$)"
)
_BARE_FILE_RE = re.compile(
    r"`([A-Za-z0-9_.\-/]+?\.(?:py|ts|tsx|js|jsx|go|rs|java))`"
)
_FUNC_BACKTICK_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")
_FUNC_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_DEF_RE = re.compile(r"\bdef\s+([A-Za-z_][A-Za-z0-9_]*)")
_TS_DEF_RE = re.compile(r"\bfunction\s+([A-Za-z_$][\w$]*)")
_COMMIT_RE = re.compile(r"\b([0-9a-f]{40})\b|\b([0-9a-f]{7,12})\b")
_VERSION_RE = re.compile(r"\bv?(\d+\.\d+\.\d+(?:[-+][\w.]+)?)\b")
_SEVERITY_RE = re.compile(
    r"\b(critical|high|medium|moderate|low|info(?:rmational)?)\b", re.IGNORECASE)
_EXCEPTION_RE = re.compile(r"\b([A-Z][A-Za-z]*?(?:Error|Exception))\b")
_CODE_BLOCK_RE = re.compile(r"```(\w+)?\n(.*?)```", re.DOTALL)
# [ \t]* not \s*: \s also eats newlines, which made 50 KB of blank lines take 26 s.
_STEP_RE = re.compile(r"^[ \t]*(?:\d+[.)]|[-*])[ \t]+(.+)$", re.MULTILINE)

# Words that look like function calls but are ordinary English / keywords.
# Also Python/JS builtins that appear as `name(` in prose or PoC text.
_STOPWORDS = {
    "if", "for", "while", "switch", "return", "print", "len", "range",
    "the", "a", "an", "and", "or", "not", "in", "is", "to", "of", "on",
    "at", "by", "as", "it", "do", "go", "up", "no", "so", "an", "be",
    "import", "from", "with", "as", "try", "except", "raise", "assert",
    "int", "str", "list", "dict", "set", "float", "bool", "None", "True",
    "False", "console", "log", "require", "module", "exports",
    "open", "type", "id", "isinstance", "hasattr", "getattr", "setattr",
    "super", "self", "cls", "new", "this", "void", "char", "long",
    "main", "exit", "abort",
}
# PoC-internal helpers that must never become claims even if they leak
# into prose (they live in the fenced block; this is belt-and-braces).
_POC_HELPERS = {"Path", "SystemExit", "resolve", "read_text", "write_text",
                "joinpath", "exists", "mkdir", "glob"}

# Words that may sit before "function"/"method"/"class"/"def" without
# the construction being "NAME function": determiners and declaration
# keywords ("the function divide", "export function foo"). Anything
# else in that slot is a name ("the divide function"), so the word
# AFTER the role word is prose — usually a verb — not the name.
_ROLE_PREFIX_OK = {
    "the", "a", "an", "this", "that", "these", "those", "our", "its",
    "each", "every", "any", "some", "no", "one",
    "export", "async", "public", "private", "protected", "static",
    "declare", "def", "function", "method", "class",
}
# Clause-ending punctuation: a word before one of these cannot be the
# name in a "NAME function" construction ("arrays. function foo" is a
# new sentence, not "arrays function").
_CLAUSE_END = ".!?;:,"
# Role words themselves are never symbol names.
_ROLE_WORDS = {"function", "method", "class", "file", "module", "package"}
# Crash verbs: "NAME crashes/throws/..." asserts NAME is code — but
# only when the repo proves NAME exists (weak shape; see below).
_CRASH_VERBS = {
    "crashes", "throws", "fails", "raises", "breaks", "overflows",
    "segfaults", "hangs", "leaks", "corrupts", "mishandles", "returns",
}


def _name_first_before(prose: str, match_start: int) -> bool:
    """True when the word immediately before ``match_start`` is an
    identifier that is not a determiner or declaration keyword — i.e.
    the report wrote "NAME function" ("the divide function crashes"),
    so the word after "function" is a verb, not the name.

    Without this, the ``function\\s+(NAME)`` regex claims a function
    called "crashes" from that sentence, and the evidence agent kills
    a real report as HALLUCINATED on the phantom claim.
    """
    before = prose[max(0, match_start - 200):match_start].rstrip()  # the word before is near; no full rescan
    if not before or before[-1] in _CLAUSE_END:
        return False
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)[^A-Za-z0-9_]*$", before)
    if not m:
        return False
    return m.group(1).lower() not in _ROLE_PREFIX_OK


def _clean_name(name: str) -> str | None:
    """A plausible function/symbol name, or None (stopword, too short,
    builtin, all-caps constant, PoC helper)."""
    if not name or len(name) < 3:
        return None
    if name in _STOPWORDS or name in _POC_HELPERS:
        return None
    if name[0].isupper() and name.isupper():
        return None
    return name


def _dedupe_keep_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _strip_code_blocks(text: str) -> str:
    """Remove fenced ``` code blocks. Claim extraction runs on the prose
    only: names that appear solely inside the PoC (Path(), resolve(),
    SystemExit(), ...) are PoC internals, not claims about the repo."""
    return _CODE_BLOCK_RE.sub(" ", text)


def _extract_functions(prose: str, files: list[str]
                       ) -> tuple[list[str], list[str]]:
    """Return (asserted, mentioned) function names from the prose.

    ASSERTED — the report asserts the function exists in the repo, so a
    MISSING verdict on it is a legitimate kill signal:
      * `def name` / `function name` declarations,
      * backticked `name`,
      * "function NAME" phrasing,
      * a `name(` call on the same line as a cited file, or in the title
        line (the report's subject).
    MENTIONED — a bare `name(` call site elsewhere in the prose. Recorded
    for transparency (ParsedReport.mentioned_functions) but NEVER turned
    into a claim: a mere mention is not an assertion that the function
    exists, and must not kill a report.
    """
    asserted: list[str] = []
    mentioned: list[str] = []

    def add_asserted(name: str | None):
        name = _clean_name(name) if name else None
        if name and name not in asserted:
            asserted.append(name)

    def add_mentioned(name: str | None):
        name = _clean_name(name) if name else None
        if name and name not in asserted and name not in mentioned:
            mentioned.append(name)

    for m in _DEF_RE.finditer(prose):
        if not _name_first_before(prose, m.start()):
            add_asserted(m.group(1))
    for m in _TS_DEF_RE.finditer(prose):
        if not _name_first_before(prose, m.start()):
            add_asserted(m.group(1))
    for m in _FUNC_BACKTICK_RE.finditer(prose):
        name = m.group(1)
        if "." in name or "/" in name:
            continue
        add_asserted(name)

    # "function NAME" phrasing (covers non-backticked prose). Guarded
    # the same way: "the divide function crashes" must not yield a
    # function called "crashes".
    for m in re.finditer(r"\bfunction\s+([A-Za-z_$][\w$]*)", prose):
        if not _name_first_before(prose, m.start()):
            add_asserted(m.group(1))

    # Lines that cite a file: any `name(` on the same line is asserted
    # ("In `py_buggy/calc.py`, the function divide crashes...").
    file_basenames = {f.rsplit("/", 1)[-1] for f in files}
    lines = prose.splitlines()
    title_line = lines[0] if lines else ""
    for line in lines:
        cites_file = any(f in line for f in files) or any(
            b in line for b in file_basenames if len(b) > 3)
        is_title = (line == title_line)
        for m in _FUNC_CALL_RE.finditer(line):
            name = m.group(1)
            if name in file_basenames:
                continue
            if cites_file or is_title:
                add_asserted(name)
            else:
                add_mentioned(name)
    return _dedupe_keep_order(asserted), _dedupe_keep_order(mentioned)


def _extract_files(prose: str) -> list[str]:
    found: list[str] = []
    for m in _FILE_RE.finditer(prose):
        found.append(m.group(1))
    for m in _BARE_FILE_RE.finditer(prose):
        found.append(m.group(1))
    return _dedupe_keep_order(found)


# --- Backtick-less extraction (repo-aware) ---------------------------
# Shapes the regex pass misses, validated against the real checkout.
# Claiming rules — the safe direction is absolute:
#   STRONG (claim literally even on zero matches, so the evidence
#     agent can deterministically disprove it -> HALLUCINATED):
#       * a pathed file reference, "dir/name.ext" (optionally ":line")
#       * "function|method|class NAME" (role word before the name)
#   WEAK (claim ONLY on a unique real match; zero matches are dropped
#     because ordinary English sits in these slots — "the server
#     crashes", "in production" must never become a claim and kill a
#     real report; several matches are ambiguous and dropped too):
#       * a bare basename file, "name.ext"
#       * "NAME function|method|class" (the slot before the role word
#         is adjective position in English: "the broken function")
#       * a quoted name, 'NAME' / "NAME"
#       * "in|at|of|from NAME"
#       * "NAME <crash verb>" ("divide crashes", "firstUpper throws")
# A multi-match candidate is recorded in ambiguous_symbols (symbols)
# or dropped silently (files) — the report degrades to UNCONFIRMED,
# never a guess at one file. This pass never runs without a repo.
_SOURCE_EXTS = "py|ts|tsx|js|jsx|mts|cts|go|rs|java|rb|php|c|cpp|h|hpp|cc"
_PATH_CANDIDATE_RE = re.compile(
    r"(?<![\w/.-])"
    r"((?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]+\.(?:" + _SOURCE_EXTS + r"))"
    r"(?::\d+(?::\d+)?)?"
    r"(?![\w/\-])"
)
_BASENAME_RE = re.compile(
    r"(?<![\w/.-])"
    r"([A-Za-z0-9_.\-]+\.(?:" + _SOURCE_EXTS + r"))"
    r"(?![\w/\-])"
)
_ROLE_AFTER_RE = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(\))?\s+"
    r"(?:function|method|class)\b")
_ROLE_BEFORE_RE = re.compile(
    r"\b(?:function|method|class)\s+([A-Za-z_][A-Za-z0-9_]*)")
_QUOTED_NAME_RE = re.compile(r"""["']([A-Za-z_][A-Za-z0-9_]*)["']""")
_PREP_NAME_RE = re.compile(
    r"\b(?:in|at|of|from)\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_VERB_NAME_RE = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_]*)\s+(?:" + "|".join(sorted(_CRASH_VERBS)) + r")\b")


def _resolve_file(candidate: str, repo_files: list[str],
                  file_set: set[str]) -> str | None:
    """Resolve a claimed path against the real tree. Returns the
    repo-relative path to claim, or None when the candidate is
    ambiguous (several files share that suffix — never guess).

    Exact match wins; otherwise a UNIQUE suffix match normalises the
    claim to the real path ("calc.py" -> "py_buggy/calc.py"). No match
    returns the literal candidate: a deliberate pathed reference the
    evidence agent can disprove (MISSING -> HALLUCINATED).
    """
    if candidate in file_set:
        return candidate
    matches = [rel for rel in repo_files if rel.endswith("/" + candidate)]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return None
    return candidate


def _repo_aware_files(prose: str, files: list[str],
                      repo_path: str | Path) -> list[str]:
    """Revalidate the regex-pass file claims against the real tree and
    add bare path mentions. Returns the merged file list."""
    from .evidence import list_repo_files
    root = Path(repo_path)
    if not root.is_dir():
        return list(files)
    repo_files = list_repo_files(root)
    file_set = set(repo_files)
    by_basename: dict[str, list[str]] = {}
    for rel in repo_files:
        by_basename.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)

    resolved: list[str] = []
    for f in files:  # revalidate: an ambiguous regex claim is dropped
        r = _resolve_file(f, repo_files, file_set)
        if r is not None and r not in resolved:
            resolved.append(r)

    for m in _PATH_CANDIDATE_RE.finditer(prose):
        cand = m.group(1)
        if cand in resolved:
            continue
        r = _resolve_file(cand, repo_files, file_set)
        if r is not None and r not in resolved:
            resolved.append(r)

    claimed_basenames = {f.rsplit("/", 1)[-1] for f in resolved}
    for m in _BASENAME_RE.finditer(prose):
        name = m.group(1)
        if name in claimed_basenames:
            continue
        matches = by_basename.get(name, [])
        if len(matches) == 1:
            resolved.append(matches[0])
            claimed_basenames.add(name)
        # Zero or several: a bare basename is a weak reference — drop.
    return resolved


def _repo_aware_symbols(prose: str, files: list[str], functions: list[str],
                        repo_path: str | Path
                        ) -> tuple[list[str], list[str]]:
    """Extract symbol claims from backtick-less prose, validated
    against the repo's symbol index. Returns (extra_functions,
    ambiguous_symbols)."""
    from .evidence import build_symbol_locations
    root = Path(repo_path)
    if not root.is_dir():
        return [], []
    locations = build_symbol_locations(root)
    extra: list[str] = []
    ambiguous: list[str] = []

    def consider(name: str | None, strong: bool):
        cleaned = _clean_name(name) if name else None
        if not cleaned or cleaned in _ROLE_WORDS:
            return
        if cleaned in functions or cleaned in extra:
            return
        sites = locations.get(cleaned, [])
        if len(sites) == 1:
            extra.append(cleaned)
        elif len(sites) > 1:
            if cleaned not in ambiguous:
                ambiguous.append(cleaned)
        elif strong:
            # Strong shape, nothing in the repo: claim literally so
            # evidence can disprove it (MISSING -> HALLUCINATED).
            extra.append(cleaned)
        # Weak shape + no match: ordinary English — never a claim.

    for m in _ROLE_AFTER_RE.finditer(prose):
        consider(m.group(1), strong=False)
    for m in _ROLE_BEFORE_RE.finditer(prose):
        if _name_first_before(prose, m.start()):
            continue
        consider(m.group(1), strong=True)
    for m in _QUOTED_NAME_RE.finditer(prose):
        consider(m.group(1), strong=False)
    for m in _PREP_NAME_RE.finditer(prose):
        consider(m.group(1), strong=False)
    for m in _VERB_NAME_RE.finditer(prose):
        consider(m.group(1), strong=False)
    return _dedupe_keep_order(extra), ambiguous


def _extract_poc(text: str) -> tuple[str | None, str | None]:
    blocks = _CODE_BLOCK_RE.findall(text)
    for lang, code in blocks:
        code = code.strip()
        if not code:
            continue
        low = lang.lower() if lang else ""
        if low in ("python", "py"):
            return code, "python"
        if low in ("javascript", "js", "typescript", "ts"):
            return code, "typescript" if low in ("typescript", "ts") else "javascript"
        # Unlabelled block: guess from content.
        if re.search(r"\bdef\s+\w+\s*\(|import\s+\w+|print\(", code):
            return code, "python"
        if re.search(r"\b(const|let|function|console\.log|require\()", code):
            return code, "javascript"
        return code, low or None
    return None, None


def parse_report(text: str, repo_path: str | Path | None = None
                 ) -> ParsedReport:
    """Regex-only parse. Deterministic; safe to run offline.

    Claim extraction runs on the PROSE (fenced PoC blocks stripped):
    only asserted function names become claims (see _extract_functions).
    The PoC is extracted from the raw text, untouched.

    ``repo_path`` (a checkout directory) enables the repo-aware pass:
    bare file/symbol mentions in the prose are validated against the
    real tree, so a report that never uses backticks still yields
    claims. Without it, parsing is exactly the regex pass.
    """
    text = text or ""
    title = ""
    for line in text.splitlines():
        line = line.strip().lstrip("# ").strip()
        if line:
            title = line[:120]
            break
    prose = _strip_code_blocks(text)
    files = _extract_files(prose)
    if repo_path is not None:
        files = _repo_aware_files(prose, files, repo_path)
    functions, mentioned = _extract_functions(prose, files)
    ambiguous: list[str] = []
    if repo_path is not None:
        extra_functions, ambiguous = _repo_aware_symbols(
            prose, files, functions, repo_path)
        functions = _dedupe_keep_order(functions + extra_functions)
    # A backticked name that is also a file basename is not a function.
    basenames = {f.rsplit("/", 1)[-1].rsplit(".", 1)[0] for f in files}
    functions = [f for f in functions if f not in basenames]
    mentioned = [f for f in mentioned if f not in basenames]

    commit = None
    for m in _COMMIT_RE.finditer(text):
        candidate = m.group(1) or m.group(2)
        # Avoid matching a bare version-like hex run inside a longer word.
        if candidate and len(candidate) >= 7:
            commit = candidate
            break
    version = None
    vm = _VERSION_RE.search(text)
    if vm:
        version = vm.group(1)

    severity = None
    sm = _SEVERITY_RE.search(text)
    if sm:
        severity = sm.group(1).lower()
        if severity.startswith("info"):
            severity = "info"
        elif severity == "moderate":
            severity = "medium"

    # Exception type the prose claims (first one named). Prose only —
    # names inside the PoC block are the PoC's own business, not a claim.
    claimed_exception = None
    em = _EXCEPTION_RE.search(prose)
    if em:
        claimed_exception = em.group(1)

    steps = [m.group(1).strip() for m in _STEP_RE.finditer(text)
             if len(m.group(1).strip()) > 3][:20]
    poc_code, poc_lang = _extract_poc(text)

    parsed = ParsedReport(
        title=title, files=files, functions=functions,
        mentioned_functions=mentioned,
        ambiguous_symbols=ambiguous,
        commit=commit, version=version, severity=severity,
        claimed_exception=claimed_exception,
        steps=steps, poc_code=poc_code, poc_language=poc_lang, raw_text=text,
    )
    if env("LLM_PARSER") == "1":
        _llm_fill(parsed)
    return parsed


_LLM_FILE_OK = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.\-/$]*")
_LLM_SYMBOL_OK = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")


def _llm_file_ok(value: str) -> bool:
    return len(value) <= 200 and ".." not in value and _LLM_FILE_OK.fullmatch(value) is not None


def _llm_symbol_ok(value: str) -> bool:
    return len(value) <= 200 and _LLM_SYMBOL_OK.fullmatch(value) is not None


def _llm_fill(parsed: ParsedReport) -> None:
    """Optional LLM pass: only fills fields the regex pass missed.

    Requires OPENAI_API_KEY. Any failure leaves the regex results untouched.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return
    try:
        import json
        import urllib.request
        prompt = (
            "Extract from this bug report as JSON with keys: files (list), "
            "functions (list), severity (string or null). Reply JSON only.\n\n"
            + parsed.raw_text[:4000]
        )
        body = json.dumps({
            "model": "gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }).encode()
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=body, headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read())
        content = data["choices"][0]["message"]["content"]
        extra = json.loads(content[content.find("{"):content.rfind("}") + 1])
        # LLM output is untrusted: it becomes evidence claims that reach the filesystem and rg,
        # so only values shaped like what the regex parser itself would extract are kept.
        files = [f for f in map(str, extra.get("files") or []) if _llm_file_ok(f)][:20]
        functions = [f for f in map(str, extra.get("functions") or []) if _llm_symbol_ok(f)][:20]
        if not parsed.files and files:
            parsed.files = files
        if not parsed.functions and functions:
            parsed.functions = functions
        if not parsed.severity and extra.get("severity"):
            parsed.severity = str(extra["severity"]).lower()
    except Exception:
        return
