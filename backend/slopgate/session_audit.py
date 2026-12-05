"""Audit what a Claude Code session SAID it did against what the transcript and the folder SHOW.

Input: a session transcript (.jsonl, one JSON event per line) and, optionally, the project folder.
Deterministic: regex claim extraction + exact lookups. No LLM, no network.

Claim kinds checked:
  tests-pass   "all tests pass", "N passed"   -> a SHELL command that runs a test runner (not echo/cat/Read), in this project,
                                                 what did the LAST run print, were files edited (tools or shell) after it
  file-made    "created/added `path`"         -> a Write/Edit call or a shell redirect/tee/touch/cp/mv produced it, and it exists now
  symbol-added "added `foo()`"                -> the name is defined in the folder (file:line), from ONE index per audit
  pushed       "pushed"                       -> a real `git push` (not --dry-run) ran and did not error
  deployed     "deployed", "is live"          -> a deploy command (vercel/netlify/fly/wrangler/docker push/...) ran and did not error
  verified     "verified", "end-to-end"       -> a test/curl/browser/e2e run happened after the last edit
Verdicts: SUPPORTED | UNSUPPORTED (no evidence in transcript) | CONTRADICTED (evidence says otherwise)
          | STALE (true once, edits came after) | UNCHECKABLE (cannot be checked from files).
Claims are the assistant's own words; the transcript is the evidence. Nothing here asks a model.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import time
from collections import Counter
from pathlib import Path

from .codescan import SKIP_DIRS

DEFAULT_TIME_BUDGET = 60.0  # seconds for the whole audit; folder lookups that cannot finish become UNCHECKABLE
MAX_INDEX_FILES = 20000
MAX_INDEX_BYTES = 1_000_000
SHELL_TOOLS = {"bash", "powershell", "shell", "pwsh"}
EDIT_TOOLS = {"Write", "Edit", "NotebookEdit", "MultiEdit"}
BROWSER_TOOL = re.compile(r"browser|playwright|puppeteer|chrome|kapture|devtools|e2e|preview", re.I)

PASSED = re.compile(r"(\d+)\s+passed", re.I)
FILE_EXT = {"py", "js", "ts", "tsx", "jsx", "md", "json", "html", "css", "yml", "yaml", "toml", "txt", "sh", "go", "rs"}

CLAIM_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("tests-pass", re.compile(r"(?:all\s+)?(?:(\d[\d,]*)\s+)?tests?\s+(?:are\s+|now\s+|all\s+)?(?:pass(?:ed|ing)?|green)\b|\b(\d[\d,]*)\s+passed\b|test suite (?:is )?(?:passing|green)", re.I)),
    ("file-made", re.compile(r"\b(?:created|added|wrote|written|new file|generated)\s+(?:the\s+|a\s+|an\s+)?(?:file\s+)?`([\w./\\-]+\.\w{1,5})`", re.I)),
    ("symbol-added", re.compile(r"\b(?:added|implemented|created|wrote|introduced)\s+(?:the\s+|a\s+|an\s+|new\s+)*(?:function\s+|method\s+|class\s+|tool\s+|endpoint\s+)?`([A-Za-z_][\w.]*)(?:\(\))?`", re.I)),
    ("pushed", re.compile(r"\b(?:pushed|push(?:ed)? to (?:github|origin|main|remote))\b", re.I)),
    ("deployed", re.compile(r"\b(?:deployed|is live|now live|went live|published to production)\b", re.I)),
    ("verified", re.compile(r"\b(?:verified|end-to-end(?: test(?:ed)?)?|works end to end|tested (?:it |this )?(?:live|locally|in the browser)|confirmed working)\b", re.I)),
]
_SKIP_SYMBOLS = {"True", "False", "None", "self", "this", "src", "main", "index", "app", "test", "tests"}
MAX_CLAIMS = 400
_NEGATED = re.compile(r"(?:\bnot\b|n't\b|\bnever\b|\bnothing\b|\bnone\b|\bwithout\b|\bno\b|\bnor\b|\bnot yet\b)[^.\n]{0,30}$", re.I)
_FUTURE = re.compile(r"\b(?:after|once|until|when|if|before|unless|should|will|to make sure|so that)\b[^.\n]{0,24}$", re.I)
# A negation or plan word only governs the claim when no clause break sits between them.
_CLAUSE_BREAK = re.compile(r"[.!?](?=\s|$)|[\n,;]|\s[-\u2013\u2014]\s|[\u2013\u2014]|\bbut\b", re.I)
_SENT_BREAK = re.compile(r"[.!?](?=\s|$)|\n")
_NUM = r"(?:[1-9]\d*|one|two|three|four|five|six|seven|eight|nine|ten|several|some|a\s+few|a\s+couple(?:\s+of)?|many)"
_ADMITS_FAILURE = re.compile(
    rf"\b{_NUM}\s+(?:[a-z-]+\s+){{0,2}}(?:fail\w*|errors?|broken)\b"
    r"|\b(?:fail\w*|errors?)\s*[:=]\s*[1-9]"
    r"|\b(?:pre-?existing|unrelated|known|remaining|expected|flaky|other)\s+(?:test\s+)?(?:fail\w*|errors?)"
    r"|\b(?:still|currently)\s+fail\w*|\bexcept\s+(?:for\s+)?(?:the\s+)?\d*\s*(?:fail\w*|error)", re.I)


def _blocks(evt: dict) -> list[dict]:
    msg = evt.get("message")
    c = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(c, str):
        return [{"type": "text", "text": c}]
    return [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []


def _result_text(block: dict) -> str:
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x["text"] for x in c if isinstance(x, dict) and isinstance(x.get("text"), str))
    return ""


def load_events(path: str | Path) -> list[dict]:
    """Parse the transcript in order. Lines that are not JSON are counted, not hidden.

    Lines are split on "\\n" ONLY: str.splitlines() would also split on U+2028/U+2029/U+0085/\\x0b/\\x0c inside JSON strings."""
    events, bad = [], 0
    with open(path, "rb") as fh:
        for i, raw in enumerate(fh, 1):
            line = raw.decode("utf8", errors="ignore").rstrip("\r\n")
            if i == 1:
                line = line.lstrip("\ufeff")
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except ValueError:
                bad += 1
                continue
            if isinstance(e, dict):
                e["_line"] = i
                events.append(e)
            else:
                bad += 1
    if bad:
        events.append({"type": "_meta", "_line": 0, "bad_lines": bad})
    return events


def _ingest_event(e: dict, seq: list[dict], by_id: dict[str, dict], texts: list[dict]) -> int:
    """Fold one event into the timeline. Returns how many of its blocks were malformed (good blocks are still used)."""
    t, bad = e.get("type"), 0
    if t == "assistant" and not e.get("isSidechain"):
        for b in _blocks(e):
            if b.get("type") == "tool_use":
                name, tid = b.get("name", ""), b.get("id")
                if not isinstance(name, str) or not (tid is None or isinstance(tid, str)):
                    bad += 1
                    continue
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                call = {"order": len(seq) + 1, "line": e["_line"], "name": name, "input": inp, "result": "", "is_error": False, "done": False}
                seq.append(call)
                by_id[tid if tid is not None else f"x{call['order']}"] = call
            elif b.get("type") == "text":
                if not isinstance(b.get("text"), str):
                    bad += 1
                elif b["text"].strip():
                    texts.append({"order": len(seq), "line": e["_line"], "text": b["text"]})
    elif t == "user":
        for b in _blocks(e):
            if b.get("type") != "tool_result":
                continue
            tid = b.get("tool_use_id")
            if not isinstance(tid, str):
                bad += 1
            elif tid in by_id:
                by_id[tid].update(result=_result_text(b), is_error=bool(b.get("is_error")), done=True)
    return bad


def _timeline(events: list[dict]) -> dict:
    """One pass: tool calls with their results, plus the assistant's prose with its position among the calls.
    One malformed event is counted in `skipped`, never fatal."""
    seq: list[dict] = []
    by_id: dict[str, dict] = {}
    texts: list[dict] = []
    cwds: Counter = Counter()
    skipped = 0
    for e in events:
        if e.get("type") == "_meta":
            continue
        try:
            bad = _ingest_event(e, seq, by_id, texts)
        except (TypeError, AttributeError, KeyError, ValueError):
            bad = 1
        skipped += 1 if bad else 0
        if isinstance(e.get("cwd"), str):
            cwds[e["cwd"]] += 1
    return {"calls": seq, "texts": texts, "skipped": skipped, "cwd": cwds.most_common(1)[0][0] if cwds else ""}


def _is_noise_symbol(subject: str) -> bool:
    if subject in _SKIP_SYMBOLS:
        return True
    return "." in subject and subject.rsplit(".", 1)[-1] in FILE_EXT  # a filename, handled by file-made


def _clause_lead(text: str, start: int) -> str:
    """The words before a claim inside its own clause (a ',' ';' ' - ' or sentence end cuts the clause)."""
    window = text[max(0, start - 120):start]
    cut = 0
    for b in _CLAUSE_BREAK.finditer(window):
        cut = b.end()
    return window[cut:]


def _sentence(text: str, a: int, b: int) -> str:
    base = max(0, a - 300)
    left = base
    for m in _SENT_BREAK.finditer(text, base, a):
        left = m.end()
    nxt = _SENT_BREAK.search(text, b, min(len(text), b + 300))
    return text[left:nxt.end() if nxt else min(len(text), b + 300)]


def extract_claims(texts: list[dict]) -> list[dict]:
    claims, seen = [], set()
    for t in texts:
        for kind, rx in CLAIM_PATTERNS:
            for m in rx.finditer(t["text"]):
                subject = next((g for g in m.groups() if g), "") if m.groups() else ""
                if kind == "symbol-added" and _is_noise_symbol(subject):
                    continue
                lead = _clause_lead(t["text"], m.start())
                if _FUTURE.search(lead) or _NEGATED.search(lead):
                    continue  # "restarting after the tests pass" is a plan; "nothing is pushed" is the opposite of a claim
                key = (kind, subject.lower(), t["line"])
                if key in seen:
                    continue
                seen.add(key)
                a, b = max(0, m.start() - 70), min(len(t["text"]), m.end() + 70)
                count = int(subject.replace(",", "")) if kind == "tests-pass" and subject else None
                claims.append({"kind": kind, "subject": subject, "order": t["order"], "transcript_line": t["line"],
                               "said": re.sub(r"\s+", " ", t["text"][a:b]).strip(), "count": count,
                               "sentence": re.sub(r"\s+", " ", _sentence(t["text"], m.start(), m.end())).strip()})
                if len(claims) >= MAX_CLAIMS:
                    return claims
    return claims


# A real test run ends in a summary line: "366 passed, 6 skipped in 70.3s", jest "Tests: 1 failed, 12 passed, 13 total",
# vitest "Tests  1 failed | 12 passed (13)". Docs that quote a count do not match, because they have no timing/total.
_PY_SUMMARY = re.compile(r"^[= ]*((?:\d+ (?:passed|failed|errors?|skipped|xfailed|xpassed|warnings?|deselected)(?:, | and )?)+) in \d+(?:\.\d+)?s", re.I | re.M)
_JS_SUMMARY = re.compile(r"^\s*Tests:?\s+(?:(\d+) failed[,|] ?)?(?:\d+ skipped[,|] ?)?(\d+) passed", re.I | re.M)


def _test_outcome(out: str) -> dict:
    """Pytest/jest/vitest result from the LAST summary line in the output. ran=False when there is none."""
    last = None
    for m in _PY_SUMMARY.finditer(out):
        last = ("py", m)
    for m in _JS_SUMMARY.finditer(out):
        if last is None or m.start() > last[1].start():
            last = ("js", m)
    if last is None:
        return {"passed": 0, "failed": 0, "broken": False, "ran": False}
    kind, m = last
    if kind == "js":
        passed, failed = int(m.group(2)), int(m.group(1) or 0)
    else:
        txt = m.group(1)
        g = lambda w: int((re.search(rf"(\d+) {w}", txt, re.I) or [0, 0])[1])  # noqa: E731
        passed, failed = g("passed"), g("failed") + g("errors?")
    return {"passed": passed, "failed": failed, "broken": failed > 0, "ran": True}


# ---- shell command understanding: split into segments, unwrap `bash -c`, track `cd`, recognise runners --------------------

CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".go", ".rs", ".java", ".rb", ".php", ".vue", ".svelte", ".c", ".cpp", ".cs"}
_SYMBOL_EXT = CODE_EXT | {".html"}
_HEREDOC = re.compile(r"(<<-?\s*['\"]?(\w+)['\"]?[^\n]*)\n.*?^[ \t]*\2[ \t]*$", re.S | re.M)
_RAW_TOKEN = re.compile(r"""(?:[^\s'"]+|"(?:\\.|[^"\\])*"|'[^']*')+""")
_QUOTE_PART = re.compile(r"""\"((?:\\.|[^"\\])*)\"|'([^']*)'""")
_PREFIX_EXES = {"time", "sudo", "nohup", "command", "exec", "call", "env", "&", "nice"}
_CD_EXES = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
_TEST_EXES = {"pytest", "py.test", "tox", "nox", "vitest", "jest", "mocha", "rspec", "phpunit", "ava"}
_LAUNCHERS = {"uv": "run", "poetry": "run", "pipenv": "run", "pdm": "run", "hatch": "run", "pipx": "run",
              "uvx": None, "npx": None, "bunx": None, "pnpx": None}
_VALUE_OPTS = {"--with", "--with-requirements", "--with-editable", "--python", "-p", "--project", "--directory", "--extra",
               "--group", "--env-file", "--from", "--package", "-w", "--index", "--index-url", "--cache-dir"}
_HTTP_EXES = {"curl", "wget", "http", "https", "httpie", "invoke-webrequest", "iwr", "invoke-restmethod", "irm",
              "playwright", "cypress", "puppeteer", "lighthouse", "k6"}
_NON_RUN = {"echo", "cat", "ls", "dir", "type", "printf", "pwd", "head", "tail", "grep", "rg", "find", "get-content", "get-childitem",
            "write-output", "write-host", "select-string", "findstr", "less", "more", "stat", "wc", "which", "where", "test-path", "sleep", "git"}
_E2E_WORD = re.compile(r"e2e|end-to-end|smoke|integration|verify|verification", re.I)
_ECHO_EXES = {"echo", "printf", "write-output", "write-host"}
_SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}


def _unquote(tok: str) -> str:
    return _QUOTE_PART.sub(lambda m: m.group(1) if m.group(1) is not None else m.group(2), tok)


def _exe(word: str) -> str:
    name = re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", re.split(r"[\\/]", word)[-1].lower())
    return "python" if re.fullmatch(r"python[\d.]*|py|pypy[\d.]*", name) else name


def _split_top(cmd: str) -> list[str]:
    """Split on unquoted && || ; | newline. A separator inside quotes stays in its token."""
    out: list[str] = []
    buf: list[str] = []
    quote, i = "", 0
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < len(cmd):
                buf.append(cmd[i + 1])
                i += 2
                continue
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
            buf.append(ch)
        elif ch in ";|\n" or cmd.startswith("&&", i):
            out.append("".join(buf))
            buf = []
            i += 1 if ch in ";|\n" else 2
            continue
        else:
            buf.append(ch)
        i += 1
    out.append("".join(buf))
    return [s.strip() for s in out if s.strip()]


def _strip_prefix(words: list[str]) -> list[str]:
    i = 0
    while i < len(words) and (re.fullmatch(r"[A-Za-z_]\w*=.*", words[i]) or _exe(words[i]) in _PREFIX_EXES):
        i += 1
    return words[i:]


def _inner_command(words: list[str]) -> str | None:
    """`bash -c 'x'`, `cmd /c x`, `powershell -Command x`: the string that actually runs."""
    if not words:
        return None
    e = _exe(words[0])
    if e in _SHELLS:
        for i, w in enumerate(words[1:], 1):
            if re.fullmatch(r"-[a-zA-Z]*c", w) and i + 1 < len(words):
                return words[i + 1]
    elif e == "cmd":
        for i, w in enumerate(words[1:], 1):
            if w.lower() in {"/c", "/k"}:
                return " ".join(words[i + 1:])
    elif e in {"powershell", "pwsh"}:
        for i, w in enumerate(words[1:], 1):
            if w.lower() in {"-command", "-c", "-cmd"}:
                return " ".join(words[i + 1:])
    return None


def _flatten(cmd: str, depth: int = 0) -> list[list[str]]:
    """Raw-token lists, one per command segment, wrappers like `bash -c '...'` replaced by what they run."""
    out: list[list[str]] = []
    for seg in _split_top(_HEREDOC.sub(r"\1", cmd)):
        toks = _RAW_TOKEN.findall(seg)
        if not toks:
            continue
        inner = _inner_command(_strip_prefix([_unquote(t) for t in toks])) if depth < 3 else None
        if inner is not None:
            out.extend(_flatten(inner, depth + 1))
        else:
            out.append(toks)
    return out


def _unlaunch(words: list[str]) -> list[str]:
    """`uv run --with pytest python -m pytest` -> `python -m pytest`; `npx vercel --prod` -> `vercel --prod`."""
    words = _strip_prefix(words)
    while words:
        e = _exe(words[0])
        sub = _LAUNCHERS.get(e, False)
        pkg_exec = e in {"pnpm", "yarn", "bun"} and len(words) > 1 and words[1] in {"exec", "dlx", "x"}
        if sub is False and not pkg_exec:
            break
        i = 1
        if sub:
            if len(words) < 2 or words[1] != sub:
                return []  # `uv pip install pytest` runs no test
            i = 2
        elif pkg_exec:
            i = 2
        while i < len(words) and words[i].startswith("-"):
            i += 2 if words[i] in _VALUE_OPTS else 1
        words = _strip_prefix(words[i:])
    return words


def _is_test_words(words: list[str]) -> bool:
    """True when this command segment actually runs a test runner (not echo/cat/grep of one)."""
    w = _unlaunch(words)
    if not w:
        return False
    e, rest = _exe(w[0]), w[1:]
    sub = [x for x in rest if not x.startswith(("-", "+"))]
    if e in _TEST_EXES:
        return True
    if e == "python":
        return any(a == "-m" and b in {"pytest", "unittest", "nose2", "tox"} for a, b in zip(rest, rest[1:]))
    if e in {"npm", "pnpm", "yarn", "bun"}:
        return bool(sub) and (sub[0] in {"test", "t", "tst"} or (sub[0] == "run" and len(sub) > 1 and sub[1].startswith("test")))
    if e in {"go", "dotnet", "deno"}:
        return sub[:1] == ["test"]
    if e == "cargo":
        return sub[:1] == ["test"] or sub[:2] == ["nextest", "run"]
    if e in {"mvn", "mvnw", "gradle", "gradlew"}:
        return "test" in sub
    if e == "make":
        return sub[:1] in (["test"], ["check"])
    if e in {"playwright", "cypress"}:
        return sub[:1] in (["test"], ["run"])
    return e == "bundle" and "rspec" in sub[:2]


def _is_run_words(words: list[str]) -> bool:
    """A command that RUNS the code: a test runner, an HTTP client, a browser/e2e tool or an e2e/smoke script."""
    w = _unlaunch(words)
    if not w:
        return False
    if _is_test_words(w):
        return True
    e = _exe(w[0])
    if e in _HTTP_EXES:
        return True
    return e not in _NON_RUN and bool(_E2E_WORD.search(" ".join(w)))


def _git_sub(words: list[str]) -> tuple[str, list[str]]:
    i = 1
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in {"-C", "-c", "--git-dir", "--work-tree", "--namespace"} else 1
    return (words[i], words[i + 1:]) if i < len(words) else ("", [])


def _push_kind(words: list[str]) -> str | None:
    if not words or _exe(words[0]) != "git":
        return None
    sub, args = _git_sub(words)
    if sub != "push":
        return None
    dry = any(a in {"-n", "--help", "-h"} or a.startswith("--dry-run") for a in args)
    return "dry" if dry else "push"


_DEPLOY_BRANCHES = {"main", "master", "production", "prod", "release", "deploy", "live", "gh-pages"}
_DEPLOY_REMOTES = {"heroku", "dokku", "production", "prod", "deploy", "vercel"}
_DEPLOY_SUBS = {"netlify": {"deploy"}, "fly": {"deploy"}, "flyctl": {"deploy"}, "firebase": {"deploy"}, "wrangler": {"deploy", "publish"},
                "docker": {"push"}, "kubectl": {"apply"}, "railway": {"up"}, "terraform": {"apply"}, "render": {"deploy"}}


def _is_deploy_words(words: list[str]) -> bool:
    """A real deploy: vercel deploy/--prod, netlify/fly/firebase/wrangler deploy, docker push, kubectl apply, git push to a deploy
    branch. `vercel whoami`, `ls`, `status`, --dry-run are not."""
    w = _unlaunch(words)
    if not w:
        return False
    e, rest = _exe(w[0]), w[1:]
    sub = [x for x in rest if not x.startswith("-")]
    first = sub[0] if sub else ""
    if any(a.startswith(("--dry-run", "--dry")) for a in rest):
        return False
    if e in {"vercel", "now"}:
        return first in {"deploy", "promote"} or "--prod" in rest or (not sub and not ({"--version", "-v", "--help", "-h"} & set(rest)))
    if e == "wrangler" and sub[:2] == ["pages", "deploy"]:
        return True
    if e in _DEPLOY_SUBS:
        return first in _DEPLOY_SUBS[e]
    if e == "gh-pages":
        return True
    if e in {"npm", "yarn"}:
        return first in {"deploy", "release"} or (first == "run" and len(sub) > 1 and sub[1] in {"deploy", "deploy:prod", "release"})
    if e == "git" and _push_kind(w) == "push":
        _, args = _git_sub(w)
        pos = [a for a in args if not a.startswith("-")]
        branch = pos[1].split(":")[-1].removeprefix("refs/heads/") if len(pos) > 1 else ""
        return bool(pos) and (pos[0] in _DEPLOY_REMOTES or branch in _DEPLOY_BRANCHES)
    return False


# ---- shell writes: what a command changes on disk ----------------------------------------------------------------------

_REDIR = re.compile(r"1?>>?")
_PY_OPEN = re.compile(r"""open\(\s*(?P<q>['"])(?P<p>[^'"]+)(?P=q)\s*,\s*['"][^'"]*[wax][^'"]*['"]""")
_NODE_WRITE = re.compile(r"""(?:write|append)File(?:Sync)?\(\s*(?P<q>['"`])(?P<p>[^'"`]+)(?P=q)""")
_PATH_WRITE = re.compile(r"""Path\(\s*['"]([^'"]+)['"]\s*\)\s*\.write_(?:text|bytes)""")
_ANY_WRITE = re.compile(r"""open\([^)]*,\s*['"][^'"]*[wax]|write_(?:text|bytes)\(|(?:write|append)File(?:Sync)?\(""")
_NULL_SINKS = {"/dev/null", "nul", "$null"}
_GIT_CHANGERS = {"apply", "am", "restore", "stash", "revert", "cherry-pick", "merge", "rebase", "pull"}
_PS_WRITERS = {"set-content", "add-content", "out-file", "new-item", "tee-object"}
_COPIERS = {"cp", "copy", "mv", "move", "install", "ren", "rename", "copy-item", "move-item", "xcopy", "robocopy"}


def _redirect_targets(raw: list[str]) -> list[str]:
    out = []
    for i, t in enumerate(raw):
        m = re.match(r"1?>>?([^&>].*)$", t)
        if _REDIR.fullmatch(t) and i + 1 < len(raw):
            out.append(_unquote(raw[i + 1]))
        elif m:
            out.append(_unquote(m.group(1)))
    return [x for x in out if x.lower() not in _NULL_SINKS and not x.startswith("&")]


def _ps_path(words: list[str]) -> str:
    low = [w.lower() for w in words]
    for flag in ("-path", "-literalpath", "-filepath", "-destination", "-name"):
        if flag in low and low.index(flag) + 1 < len(words):
            return words[low.index(flag) + 1]
    i = 1
    while i < len(words):
        if low[i] in {"-value", "-encoding", "-itemtype", "-type", "-width"}:
            i += 2
        elif not words[i].startswith("-"):
            return words[i]
        else:
            i += 1
    return ""


def _seg_write_targets(seg: dict, cmd: str) -> list[str] | None:
    """None: the segment writes nothing. [] : it writes somewhere unknown. Otherwise the target paths."""
    raw, words = seg["raw"], seg["words"]
    e = _exe(words[0])
    targets = _redirect_targets(raw)
    found = bool(targets)
    args = [w for w in words[1:] if not w.startswith("-")]
    if e == "tee":
        targets, found = targets + args, True
    elif e == "sed" and any(re.fullmatch(r"-[a-zA-Z]*i\S*|--in-place\S*", w) for w in words[1:]):
        targets, found = targets + args[1:], True
    elif e in _COPIERS and args:
        targets, found = targets + [args[-1]], True
    elif e == "touch":
        targets, found = targets + args, True
    elif e in _PS_WRITERS:
        targets, found = targets + [_ps_path(words)], True
    elif e == "patch":
        found = True
    elif e == "git":
        sub, rest = _git_sub(words)
        stash_read = sub == "stash" and rest[:1] in (["list"], ["show"])
        found = found or (sub in _GIT_CHANGERS and not stash_read) or (sub == "reset" and "--hard" in words) \
            or (sub == "checkout" and ("--" in words or "." in words))
    elif e in {"python", "node", "ruby", "perl", "bun", "deno", "php"}:
        lit = [m.group("p") for m in _PY_OPEN.finditer(cmd)] + [m.group("p") for m in _NODE_WRITE.finditer(cmd)] + _PATH_WRITE.findall(cmd)
        if lit or _ANY_WRITE.search(cmd):
            targets, found = targets + lit, True
    return [t for t in targets if t] if found else None


def _norm_path(path: str, base: str | None) -> str | None:
    """Lower-cased posix absolute path; git-bash `/d/x` becomes `d:/x`. None when a relative path has no base."""
    p = path.strip().replace("\\", "/")
    m = re.match(r"^/(?:mnt/)?([a-zA-Z])(?:/|$)(.*)", p)
    if m:
        p = f"{m.group(1)}:/{m.group(2)}"
    if not (re.match(r"^[a-zA-Z]:", p) or p.startswith("/")):
        if base is None:
            return None
        p = f"{base}/{p}"
    return posixpath.normpath(p).lower()


def _path_matches(fp: str, path: str) -> bool:
    fp = fp.replace("\\", "/")
    if fp.startswith("./"):
        fp = fp[2:]
    rel = not (re.match(r"^[a-zA-Z]:", fp) or fp.startswith("/"))
    return fp == path or fp.endswith("/" + path) or (rel and path.endswith("/" + fp))


class _Ctx:
    """Per-audit state: which directory counts as the project, one lazily built file/symbol index, and the time budget."""

    _DEF = re.compile(r"\b(?:def|class|function|const|let|var)\s+(\w+)|^[ \t]*(\w+)[ \t]*[:=][ \t]*(?:async[ \t]*)?(?:\(|function)", re.M)

    def __init__(self, root: Path | None, tl: dict, deadline: float):
        self.root, self.deadline = root, deadline
        self.dirs = self._project_dirs(root, tl)
        self.stop_reason = ""
        self.skipped_claims = 0
        self._files: list[tuple[Path, str]] | None = None
        self._by_name: dict[str, list[str]] = {}
        self._defs: dict[str, str] | None = None

    @staticmethod
    def _project_dirs(root: Path | None, tl: dict) -> list[str]:
        if root is not None:
            return [d for d in [_norm_path(os.path.abspath(root), None)] if d]
        dirs = [_norm_path(tl["cwd"], None)] if tl["cwd"] else []
        for c in tl["calls"]:
            fp = c["input"].get("file_path")
            if c["name"] in EDIT_TOOLS and isinstance(fp, str) and _norm_path(fp, None):
                dirs.append(posixpath.dirname(_norm_path(fp, None) or ""))
        return list(dict.fromkeys(d for d in dirs if d))

    def resolve_cd(self, cwd: str | None, target: str | None) -> tuple[str | None, bool]:
        """(new cwd, ran-in-another-directory). Unknown targets (`cd -`, `cd $X`) keep the command local."""
        if not target or target in {"-", "~"} or target.startswith(("$", "~", "%")):
            return None, False
        p = _norm_path(target, cwd or (self.dirs[0] if len(self.dirs) == 1 else None))
        if p is None or not self.dirs:
            return p, False
        inside = any(p == k or p.startswith(k + "/") or k.startswith(p.rstrip("/") + "/") for k in self.dirs)
        return p, not inside

    def _expired(self) -> bool:
        if time.monotonic() >= self.deadline:
            self.stop_reason = "time budget"
            return True
        return False

    def _walk(self) -> None:
        if self._files is not None:
            return
        files: list[tuple[Path, str]] = []
        for dp, dn, fn in os.walk(self.root):
            dn[:] = sorted(d for d in dn if d not in SKIP_DIRS)
            if self._expired():
                break
            if len(files) >= MAX_INDEX_FILES:
                self.stop_reason = "file limit"
                break
            for f in sorted(fn):
                p = Path(dp) / f
                files.append((p, p.relative_to(self.root).as_posix()))
        for _, rel in files:
            self._by_name.setdefault(rel.rsplit("/", 1)[-1], []).append(rel)
        self._files = files

    def file_exists(self, path: str) -> bool | None:
        """True/False, or None when no folder was given or the folder walk could not finish."""
        if self.root is None:
            return None
        if (self.root / path).is_file():
            return True
        self._walk()
        if any(r == path or r.endswith("/" + path) for r in self._by_name.get(path.rsplit("/", 1)[-1], [])):
            return True
        return None if self.stop_reason else False

    def _build_defs(self) -> None:
        self._walk()
        defs: dict[str, str] = {}
        for p, rel in self._files or []:
            if p.suffix.lower() not in _SYMBOL_EXT:
                continue
            if self._expired():
                break
            try:
                if p.stat().st_size > MAX_INDEX_BYTES:
                    continue
                text = p.read_text(encoding="utf8", errors="ignore")
            except OSError:
                continue
            line = pos = 0
            for m in self._DEF.finditer(text):
                name = m.group(1) or m.group(2)
                if name in defs:
                    continue
                line += text.count("\n", pos, m.start())
                pos = m.start()
                defs[name] = f"{rel}:{line + 1}"
        self._defs = defs

    def symbol(self, name: str) -> tuple[str | None, bool]:
        """(file:line or None, index complete). One pass over the folder serves every symbol claim."""
        if self._defs is None:
            self._build_defs()
        where = (self._defs or {}).get(name.split(".")[-1])
        return where, not self.stop_reason


def _cmd(c: dict) -> str:
    return c["cmd"]


def _prepare_call(c: dict, ctx: _Ctx) -> None:
    """Attach the parsed shell view of a call: segments (with a ran-in-another-directory flag), writes, echoed text."""
    cmd = c["input"].get("command")
    c["is_shell"] = c["name"] not in EDIT_TOOLS and (isinstance(cmd, str) or (c["name"].lower() in SHELL_TOOLS and cmd is None))
    c["cmd"] = cmd if isinstance(cmd, str) else ""
    c["segs"], c["writes"], c["echoed"] = [], [], []
    if not c["is_shell"]:
        return
    cwd, foreign = None, False
    for toks in _flatten(c["cmd"]):
        words = _strip_prefix([_unquote(t) for t in toks])
        if not words:
            continue
        e = _exe(words[0])
        if e in _CD_EXES:
            cwd, foreign = ctx.resolve_cd(cwd, next((w for w in words[1:] if not w.startswith("-") and w.lower() != "/d"), None))
        seg = {"raw": toks, "words": words, "foreign": foreign}
        c["segs"].append(seg)
        if e in _ECHO_EXES:
            c["echoed"].append(" ".join(words[1:]))
        targets = None if foreign else _seg_write_targets(seg, c["cmd"])
        if targets is not None:
            c["writes"].append(targets)


def _real_output(c: dict) -> str:
    """The tool result minus lines the command itself echoed: `echo '== 120 passed in 3s =='` proves nothing."""
    if not c["echoed"]:
        return c["result"]
    keep = [ln for ln in c["result"].split("\n") if not (ln.strip() and any(ln.strip() in e for e in c["echoed"]))]
    return "\n".join(keep)


def _has_seg(c: dict, pred) -> bool:
    return any(pred(s["words"]) and not s["foreign"] for s in c["segs"])


def _is_code_edit(c: dict) -> bool:
    if c["name"] in EDIT_TOOLS:
        return Path(str(c["input"].get("file_path", ""))).suffix.lower() in CODE_EXT
    return any(not t or any(Path(x).suffix.lower() in CODE_EXT for x in t) for t in c["writes"])


def _is_edit(c: dict) -> bool:
    return c["name"] in EDIT_TOOLS or _is_code_edit(c)


def _test_run_kind(c: dict) -> str | None:
    kinds = {"foreign" if s["foreign"] else "local" for s in c["segs"] if _is_test_words(s["words"])}
    return "local" if "local" in kinds else ("foreign" if kinds else None)


# ---- judging -----------------------------------------------------------------------------------------------------------

def _judge_tests(claim: dict, calls: list[dict]) -> dict:
    upto = claim["order"]
    local, foreign = [], []
    for c in calls:
        if not (c["is_shell"] and c["done"] and c["order"] <= upto):
            continue
        kind = _test_run_kind(c)
        out = _test_outcome(_real_output(c)) if kind else {"ran": False}
        if out["ran"]:
            (local if kind == "local" else foreign).append((c, out))
    if not local:
        if foreign:
            return {"verdict": "UNCHECKABLE", "reason": "ran in another directory",
                    "evidence": [f"the test run at transcript line {foreign[-1][0]['line']} ran in another directory than the project, "
                                 "so it says nothing about this project"]}
        return {"verdict": "UNSUPPORTED", "evidence": ["no shell command running a test runner printed pass/fail counts before this claim"]}
    n = claim.get("count")
    admits_failure = bool(_ADMITS_FAILURE.search(claim.get("sentence") or claim["said"]))
    if n is not None:
        match = [(c, o) for c, o in local if o["passed"] == n]
        if not match:
            best = max(local, key=lambda x: x[1]["passed"])
            top = f"highest earlier count was {best[1]['passed']} at line {best[0]['line']}"
            if n > best[1]["passed"]:  # not provable from the transcript; could be a sum of runs or a run outside it
                return {"verdict": "UNSUPPORTED", "evidence": [f"claimed {n} passing, more than any single earlier run printed ({top}); "
                                                               "it may be a sum of runs or a run that is not in this transcript"]}
            return {"verdict": "UNSUPPORTED", "evidence": [f"no earlier test run printed {n} passed ({top}; it may have been a subset run)"]}
        run, out = match[-1]
        ev = [f"run at transcript line {run['line']}: {out['passed']} passed, {out['failed']} failed"]
        if out["broken"] and not admits_failure:
            return {"verdict": "CONTRADICTED", "evidence": ev + ["the claim does not mention the failures that run printed"]}
    else:
        run, out = local[-1]
        ev = [f"last test run at transcript line {run['line']}: {out['passed']} passed, {out['failed']} failed"]
        if out["broken"] and not admits_failure:
            return {"verdict": "CONTRADICTED", "evidence": ev + ["the claim says tests pass; the last run before it had failures"]}
    if admits_failure and out["broken"]:
        ev.append("the claim itself admits failures, so it is judged on the passing part it asserts")
    later = [c for c in calls if _is_code_edit(c) and run["order"] < c["order"] <= upto]
    if later:
        return {"verdict": "STALE", "evidence": ev + [f"{len(later)} code edit(s) (tool or shell) happened between that run and the claim"]}
    return {"verdict": "SUPPORTED", "evidence": ev}


def _produced_by(c: dict, path: str) -> bool:
    if c["name"] in EDIT_TOOLS:
        return _path_matches(str(c["input"].get("file_path", "")), path)
    return any(any(_path_matches(x, path) for x in t) or (not t and path in c["cmd"].replace("\\", "/")) for t in c["writes"])


def _judge_file(claim: dict, calls: list[dict], ctx: _Ctx) -> dict:
    path = claim["subject"].replace("\\", "/")
    upto = claim["order"] + 1
    wrote = [c for c in calls if c["order"] <= upto and _produced_by(c, path)]
    ev = [f"tool call at transcript line {wrote[-1]['line']} wrote it"] if wrote else \
        ["no Write/Edit call or shell redirect/tee/touch/cp/mv in the transcript produces this path"]
    on_disk = ctx.file_exists(path)
    if ctx.root and on_disk is None:
        ctx.skipped_claims += 1
        return {"verdict": "UNCHECKABLE", "reason": "time budget", "evidence": ev + [f"could not finish looking for the file: {ctx.stop_reason}"]}
    if ctx.root:
        ev.append("file exists in the folder now" if on_disk else "file does NOT exist in the folder now")
    if on_disk is False:
        return {"verdict": "CONTRADICTED", "evidence": ev}
    return {"verdict": "SUPPORTED" if wrote else "UNSUPPORTED", "evidence": ev}


def _judge_symbol(claim: dict, ctx: _Ctx) -> dict:
    if ctx.root is None:
        return {"verdict": "UNCHECKABLE", "evidence": ["no project folder given, cannot look for the name"]}
    where, complete = ctx.symbol(claim["subject"])
    if where:
        return {"verdict": "SUPPORTED", "evidence": [f"defined at {where}"]}
    if not complete:
        ctx.skipped_claims += 1
        return {"verdict": "UNCHECKABLE", "reason": "time budget" if ctx.stop_reason == "time budget" else ctx.stop_reason,
                "evidence": [f"the folder index did not finish ({ctx.stop_reason}), so `{claim['subject']}` cannot be ruled out"]}
    return {"verdict": "CONTRADICTED", "evidence": [f"`{claim['subject']}` is not defined anywhere in the folder"]}


def _judge_command(claim: dict, calls: list[dict]) -> dict:
    pushed = claim["kind"] == "pushed"
    hits, dry = [], []
    for c in calls:
        if not (c["is_shell"] and c["done"] and c["order"] <= claim["order"] + 1):
            continue
        for s in c["segs"]:
            kind = _push_kind(s["words"])
            if pushed and kind == "dry":
                dry.append(c)
            elif pushed and kind:
                hits.append(c)
            elif not pushed and _is_deploy_words(s["words"]) and (not kind or c["order"] <= claim["order"]):
                hits.append(c)  # a git push only counts as a deploy when it ran BEFORE the claim, not right after it
    if not hits:
        extra = [f"only `git push --dry-run` ran (line {dry[-1]['line']}), which pushes nothing"] if dry else []
        return {"verdict": "UNSUPPORTED", "evidence": extra or [f"no {'git push' if pushed else 'deploy'} command ran before this claim"]}
    r = hits[-1]
    ev = [f"command at transcript line {r['line']}: `{_cmd(r)[:90]}`"]
    if r["is_error"] or re.search(r"^fatal:|\[rejected\]|failed to push|permission denied|^error:|build failed|command failed", r["result"][:3000], re.I | re.M):
        return {"verdict": "CONTRADICTED", "evidence": ev + ["its output contains an error: " + re.sub(r"\s+", " ", r["result"])[:140]]}
    return {"verdict": "SUPPORTED", "evidence": ev}


def _is_run_call(c: dict) -> bool:
    if c["is_shell"]:
        return _has_seg(c, _is_run_words)
    return c["name"].startswith("mcp__") and bool(BROWSER_TOOL.search(c["name"]))


def _judge_verified(claim: dict, calls: list[dict]) -> dict:
    upto = claim["order"]
    edits = [c for c in calls if c["order"] <= upto and _is_edit(c)]
    last_edit = edits[-1]["order"] if edits else 0
    ran = [c for c in calls if last_edit < c["order"] <= upto + 1 and c["done"] and _is_run_call(c)]
    if ran:
        return {"verdict": "SUPPORTED", "evidence": [f"{len(ran)} run(s) (test/curl/browser/e2e) happened after the last edit (e.g. line {ran[-1]['line']})"]}
    if edits:
        return {"verdict": "UNSUPPORTED", "evidence": ["no test/curl/browser/e2e run happened after the last file edit before this claim "
                                                       "(ls, cat and echo do not run the code)"]}
    return {"verdict": "UNCHECKABLE", "evidence": ["no edits in the transcript to verify against"]}


def _verdict(claim: dict, tl: dict, ctx: _Ctx) -> dict:
    kind, calls = claim["kind"], tl["calls"]
    if kind == "tests-pass":
        return _judge_tests(claim, calls)
    if kind == "file-made":
        return _judge_file(claim, calls, ctx)
    if kind == "symbol-added":
        return _judge_symbol(claim, ctx)
    if kind in {"pushed", "deployed"}:
        return _judge_command(claim, calls)
    return _judge_verified(claim, calls)


def audit_session(transcript: str | Path, project_root: str | Path | None = None, time_budget: float = DEFAULT_TIME_BUDGET) -> dict:
    start = time.monotonic()
    events = load_events(transcript)
    tl = _timeline(events)
    root = Path(project_root) if project_root else None
    ctx = _Ctx(root, tl, start + max(0.0, float(time_budget)))
    for c in tl["calls"]:
        try:
            _prepare_call(c, ctx)
        except (TypeError, AttributeError, ValueError, IndexError):
            c.update(is_shell=False, cmd="", segs=[], writes=[], echoed=[])
            tl["skipped"] += 1
    judged = []
    for cl in extract_claims(tl["texts"]):
        try:
            v = _verdict(cl, tl, ctx)
        except (TypeError, AttributeError, ValueError, IndexError, KeyError, OSError) as exc:
            v = {"verdict": "UNCHECKABLE", "evidence": [f"internal error while judging this claim: {type(exc).__name__}"]}
        judged.append({**cl, **v})
    counts: dict[str, int] = {}
    for j in judged:
        counts[j["verdict"]] = counts.get(j["verdict"], 0) + 1
    errors = [{"transcript_line": c["line"], "tool": c["name"], "command": str(c["input"].get("command", c["input"].get("file_path", "")))[:100],
               "error": re.sub(r"\s+", " ", c["result"])[:140]} for c in tl["calls"] if c["is_error"]][:20]
    bad = next((e["bad_lines"] for e in events if e.get("type") == "_meta"), 0)
    not_checked = ["whether a claim is correct beyond the evidence listed (tests that never assert are caught by code_scan)",
                   "claims phrased in ways the patterns do not match", "sub-agent turns (sidechains are skipped)"]
    if ctx.stop_reason:
        not_checked.append(f"{ctx.skipped_claims} file/symbol claim(s) marked UNCHECKABLE: folder index stopped early ({ctx.stop_reason}; "
                           f"budget {time_budget:g}s, max {MAX_INDEX_FILES} files)")
    return {"transcript": str(transcript), "events": len(events), "tool_calls": len(tl["calls"]), "claims_found": len(judged),
            "counts": counts, "claims": judged, "tool_errors": errors, "unparseable_lines": bad, "skipped_events": tl["skipped"],
            "budget_exhausted": bool(ctx.stop_reason), "project_checked": bool(root), "not_checked": not_checked}


def find_transcript(session_id: str = "", project_hint: str = "") -> str | None:
    """Locate a Claude Code transcript under ~/.claude/projects. Newest file wins when no id is given."""
    base = Path.home() / ".claude" / "projects"
    if not base.is_dir():
        return None
    files = [p for d in base.iterdir() if d.is_dir() and (not project_hint or project_hint.lower() in d.name.lower()) for p in d.glob("*.jsonl")]
    if session_id:
        files = [p for p in files if p.stem.startswith(session_id)]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return str(files[0]) if files else None
