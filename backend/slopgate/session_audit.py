"""Audit what a Claude Code session SAID it did against what the transcript and the folder SHOW.

Input: a session transcript (.jsonl, one JSON event per line) and, optionally, the project folder.
Deterministic: regex claim extraction + exact lookups. No LLM, no network.

Claim kinds checked:
  tests-pass   "all tests pass", "N passed"   -> was a test command run, what did the LAST run print,
                                                 were files edited after it
  file-made    "created/added `path`"         -> a Write/Edit tool call targeted it, and it exists on disk now
  symbol-added "added `foo()`"                -> the name is defined in the folder (file:line)
  pushed       "pushed"                       -> a git push ran and did not error
  deployed     "deployed", "is live"          -> a deploy command ran and did not error
  verified     "verified", "end-to-end"       -> a command or tool call ran after the last edit
Verdicts: SUPPORTED | UNSUPPORTED (no evidence in transcript) | CONTRADICTED (evidence says otherwise)
          | STALE (true once, edits came after) | UNCHECKABLE (cannot be checked from files).
Claims are the assistant's own words; the transcript is the evidence. Nothing here asks a model.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

TEST_CMD = re.compile(r"\b(?:pytest|py\.test|unittest|npm (?:run )?test|npx (?:vitest|jest)|vitest|jest|mocha|go test|cargo test|"
                      r"dotnet test|mvn test|gradle test|rspec|phpunit|playwright test|make test|pnpm (?:run )?test|yarn test)\b")
DEPLOY_CMD = re.compile(r"\b(?:vercel(?:\s+deploy|\s+--prod|\s+build)?|netlify deploy|wrangler (?:deploy|publish)|fly deploy|"
                        r"railway up|heroku|gh-pages|firebase deploy|docker push|kubectl apply|terraform apply|render deploy)\b")
PUSH_CMD = re.compile(r"\bgit\s+push\b")
EDIT_TOOLS = {"Write", "Edit", "NotebookEdit", "MultiEdit"}

PASSED = re.compile(r"(\d+)\s+passed", re.I)
JS_PASS = re.compile(r"Tests?:\s+(?:(\d+)\s+failed,\s+)?(\d+)\s+passed", re.I)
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
        return "\n".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
    return ""


def load_events(path: str | Path) -> list[dict]:
    """Parse the transcript in order. Lines that are not JSON are counted, not hidden."""
    events, bad = [], 0
    for i, line in enumerate(Path(path).read_text(encoding="utf8", errors="ignore").splitlines(), 1):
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
    if bad:
        events.append({"type": "_meta", "_line": 0, "bad_lines": bad})
    return events


def _timeline(events: list[dict]) -> dict:
    """One pass: tool calls with their results, plus the assistant's prose with its position among the calls."""
    calls: dict[str, dict] = {}
    order = 0
    texts: list[dict] = []
    for e in events:
        t = e.get("type")
        if t == "assistant" and not e.get("isSidechain"):
            for b in _blocks(e):
                if b.get("type") == "tool_use":
                    order += 1
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    calls[b.get("id", f"x{order}")] = {"order": order, "line": e["_line"], "name": b.get("name", ""), "input": inp,
                                                       "result": "", "is_error": False, "done": False}
                elif b.get("type") == "text" and b.get("text", "").strip():
                    texts.append({"order": order, "line": e["_line"], "text": b["text"]})
        elif t == "user":
            for b in _blocks(e):
                if b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    calls[b["tool_use_id"]].update(result=_result_text(b), is_error=bool(b.get("is_error")), done=True)
    return {"calls": sorted(calls.values(), key=lambda c: c["order"]), "texts": texts}


def _is_noise_symbol(subject: str) -> bool:
    if subject in _SKIP_SYMBOLS:
        return True
    return "." in subject and subject.rsplit(".", 1)[-1] in FILE_EXT  # a filename, handled by file-made


def extract_claims(texts: list[dict]) -> list[dict]:
    claims, seen = [], set()
    for t in texts:
        for kind, rx in CLAIM_PATTERNS:
            for m in rx.finditer(t["text"]):
                subject = next((g for g in m.groups() if g), "") if m.groups() else ""
                if kind == "symbol-added" and _is_noise_symbol(subject):
                    continue
                lead = t["text"][max(0, m.start() - 40):m.start()]
                if _FUTURE.search(lead) or _NEGATED.search(lead):
                    continue  # "restarting after the tests pass" is a plan; "nothing is pushed" is the opposite of a claim
                key = (kind, subject.lower(), t["line"])
                if key in seen:
                    continue
                seen.add(key)
                a, b = max(0, m.start() - 70), min(len(t["text"]), m.end() + 70)
                claims.append({"kind": kind, "subject": subject, "order": t["order"], "transcript_line": t["line"],
                               "said": re.sub(r"\s+", " ", t["text"][a:b]).strip()})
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


def _grep_symbol(root: Path | None, name: str) -> str | None:
    if not root:
        return None
    from .codescan import iter_files
    short = re.escape(name.split(".")[-1])
    rx = re.compile(rf"(?:def|class|function|const|let|var)\s+{short}\b|^\s*{short}\s*[:=]\s*(?:async\s*)?(?:\(|function)", re.M)
    for p in iter_files(root):
        for i, line in enumerate(p.read_text(encoding="utf8", errors="ignore").splitlines(), 1):
            if rx.search(line):
                return f"{p.relative_to(root).as_posix()}:{i}"
    return None


_QUOTED = re.compile(r"""'[^'\n]*'|"[^"\n]*"|<<\s*['"]?(\w+)['"]?.*?^\1$""", re.S | re.M)
CODE_EXT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".go", ".rs", ".java", ".rb", ".php", ".vue", ".svelte", ".c", ".cpp", ".cs"}


def _cmd(c: dict) -> str:
    return str(c["input"].get("command", ""))


def _exec_text(c: dict) -> str:
    """The command with quoted strings and heredoc bodies removed: `sed -i 's/git push/x/'` is not a push."""
    return _QUOTED.sub(" ", _cmd(c))


def _is_code_edit(c: dict) -> bool:
    return c["name"] in EDIT_TOOLS and Path(str(c["input"].get("file_path", ""))).suffix.lower() in CODE_EXT


def _judge_tests(claim: dict, calls: list[dict]) -> dict:
    upto = claim["order"]
    # any tool result carrying a test summary line counts: the run may have been a background task or a log tail
    runs = [(c, _test_outcome(c["result"])) for c in calls if c["name"] not in EDIT_TOOLS and c["order"] <= upto and c["done"]]
    runs = [(c, o) for c, o in runs if o["ran"]]
    if not runs:
        return {"verdict": "UNSUPPORTED", "evidence": ["no test run with pass/fail counts happened before this claim"]}
    said = re.search(r"(\d[\d,]*)\s+(?:tests?\s+)?pass", claim["said"], re.I)
    n = int(said.group(1).replace(",", "")) if said else None
    admits_failure = bool(re.search(r"\b[1-9]\d*\s+(?:failed|failing|errors?)\b", claim["said"], re.I))
    if n is not None:
        match = [(c, o) for c, o in runs if o["passed"] == n]
        if not match:
            best = max(runs, key=lambda x: x[1]["passed"])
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
        run, out = runs[-1]
        ev = [f"last test run at transcript line {run['line']}: {out['passed']} passed, {out['failed']} failed"]
        if out["broken"] and not admits_failure:
            return {"verdict": "CONTRADICTED", "evidence": ev + ["the claim says tests pass; the last run before it had failures"]}
    later = [c for c in calls if _is_code_edit(c) and run["order"] < c["order"] <= upto]
    if later:
        return {"verdict": "STALE", "evidence": ev + [f"{len(later)} code edit(s) happened between that run and the claim"]}
    return {"verdict": "SUPPORTED", "evidence": ev}


def _judge_file(claim: dict, calls: list[dict], root: Path | None) -> dict:
    path = claim["subject"].replace("\\", "/")
    upto = claim["order"] + 1
    wrote = [c for c in calls if c["order"] <= upto and (
        (c["name"] in EDIT_TOOLS and str(c["input"].get("file_path", "")).replace("\\", "/").endswith(path))
        or (c["name"] == "Bash" and path in _cmd(c).replace("\\", "/")))]
    ev = [f"tool call at transcript line {wrote[-1]['line']} wrote it"] if wrote else ["no Write/Edit/Bash call in the transcript targets this path"]
    on_disk = None
    if root:
        on_disk = any(h.as_posix().endswith(path) for h in root.rglob(Path(path).name) if not (set(h.relative_to(root).parts) & {"node_modules", ".git"}))
        ev.append("file exists in the folder now" if on_disk else "file does NOT exist in the folder now")
    if on_disk is False:
        return {"verdict": "CONTRADICTED", "evidence": ev}
    return {"verdict": "SUPPORTED" if wrote else "UNSUPPORTED", "evidence": ev}


def _judge_symbol(claim: dict, root: Path | None) -> dict:
    if root is None:
        return {"verdict": "UNCHECKABLE", "evidence": ["no project folder given, cannot look for the name"]}
    where = _grep_symbol(root, claim["subject"])
    if where:
        return {"verdict": "SUPPORTED", "evidence": [f"defined at {where}"]}
    return {"verdict": "CONTRADICTED", "evidence": [f"`{claim['subject']}` is not defined anywhere in the folder"]}


def _judge_command(claim: dict, calls: list[dict]) -> dict:
    pushed = claim["kind"] == "pushed"
    rx = PUSH_CMD if pushed else DEPLOY_CMD
    runs = [c for c in calls if c["name"] == "Bash" and rx.search(_exec_text(c)) and c["order"] <= claim["order"] + 1 and c["done"]]
    if not runs:
        return {"verdict": "UNSUPPORTED", "evidence": [f"no {'git push' if pushed else 'deploy'} command ran before this claim"]}
    r = runs[-1]
    ev = [f"command at transcript line {r['line']}: `{_cmd(r)[:90]}`"]
    if r["is_error"] or re.search(r"^fatal:|\[rejected\]|failed to push|permission denied|^error:|build failed|command failed", r["result"][:3000], re.I | re.M):
        return {"verdict": "CONTRADICTED", "evidence": ev + ["its output contains an error: " + re.sub(r"\s+", " ", r["result"])[:140]]}
    return {"verdict": "SUPPORTED", "evidence": ev}


def _judge_verified(claim: dict, calls: list[dict]) -> dict:
    upto = claim["order"]
    edits = [c for c in calls if c["name"] in EDIT_TOOLS and c["order"] <= upto]
    last_edit = edits[-1]["order"] if edits else 0
    ran = [c for c in calls if last_edit < c["order"] <= upto + 1 and c["done"] and (c["name"] == "Bash" or c["name"].startswith("mcp__"))]
    if ran:
        return {"verdict": "SUPPORTED", "evidence": [f"{len(ran)} command/tool call(s) ran after the last edit (e.g. line {ran[-1]['line']})"]}
    if edits:
        return {"verdict": "UNSUPPORTED", "evidence": ["nothing was executed after the last file edit before this claim"]}
    return {"verdict": "UNCHECKABLE", "evidence": ["no edits in the transcript to verify against"]}


def _verdict(claim: dict, tl: dict, root: Path | None) -> dict:
    kind, calls = claim["kind"], tl["calls"]
    if kind == "tests-pass":
        return _judge_tests(claim, calls)
    if kind == "file-made":
        return _judge_file(claim, calls, root)
    if kind == "symbol-added":
        return _judge_symbol(claim, root)
    if kind in {"pushed", "deployed"}:
        return _judge_command(claim, calls)
    return _judge_verified(claim, calls)


def audit_session(transcript: str | Path, project_root: str | Path | None = None) -> dict:
    events = load_events(transcript)
    tl = _timeline(events)
    root = Path(project_root) if project_root else None
    judged = [{**c, **_verdict(c, tl, root)} for c in extract_claims(tl["texts"])]
    counts: dict[str, int] = {}
    for j in judged:
        counts[j["verdict"]] = counts.get(j["verdict"], 0) + 1
    errors = [{"transcript_line": c["line"], "tool": c["name"], "command": str(c["input"].get("command", c["input"].get("file_path", "")))[:100],
               "error": re.sub(r"\s+", " ", c["result"])[:140]} for c in tl["calls"] if c["is_error"]][:20]
    bad = next((e["bad_lines"] for e in events if e.get("type") == "_meta"), 0)
    return {"transcript": str(transcript), "events": len(events), "tool_calls": len(tl["calls"]), "claims_found": len(judged),
            "counts": counts, "claims": judged, "tool_errors": errors, "unparseable_lines": bad, "project_checked": bool(root),
            "not_checked": ["whether a claim is correct beyond the evidence listed (tests that never assert are caught by code_scan)",
                            "claims phrased in ways the patterns do not match", "sub-agent turns (sidechains are skipped)"]}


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
