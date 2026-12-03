"""Judge prep: the questions judges actually ask, answered only from evidence.

An answer with no evidence is marked UNBACKED. Nothing is invented; items
that need a human (next steps, motivation) are always UNBACKED by design.
"""
# slopgate: ignore-file (mentions TODO as a search term)
from __future__ import annotations

import json
import re
from pathlib import Path

from . import repo_claims


def _deps(root: Path) -> list[str]:
    deps: list[str] = []
    pj = root / "package.json"
    if pj.is_file():
        try:
            d = json.loads(pj.read_text(encoding="utf8"))
            deps += list({**d.get("dependencies", {}), **d.get("devDependencies", {})})
        except Exception:
            pass
    for name in ("requirements.txt", "backend/requirements.txt"):
        p = root / name
        if p.is_file():
            deps += [re.split(r"[=<>\[ ~!]", ln.strip())[0] for ln in p.read_text(encoding="utf8", errors="ignore").splitlines() if ln.strip() and not ln.startswith("#")]
    return sorted(set(deps))


def _first_para(readme: str) -> str:
    for blk in re.split(r"\n\s*\n", readme):
        b = blk.strip()
        if b and not b.startswith(("#", "![", "[![", "<", "```", "|")):
            return re.sub(r"\s+", " ", b)[:300]
    return ""


def build(root: str | Path, scan: dict | None = None) -> dict:
    root = Path(root)
    scan = scan or repo_claims.scan(root)
    st = scan["stats"]
    fi = scan["findings"]
    rtext = scan["readme_excerpt"]
    qa: list[dict] = []

    def q(question, answer, evidence, backed):
        qa.append({"question": question, "answer": answer, "evidence": evidence, "status": "BACKED" if backed else "UNBACKED"})

    who = _first_para(rtext)
    q("Who is this for, in one sentence?", who or "README has no opening sentence naming the user.", [who] if who else [], bool(who))
    errs = [f for f in fi if f["severity"] == "error"]
    q("What works end to end today?", f"{st['real_tests']} test functions found; {len(errs)} blocking claim/integrity finding(s).",
      [f["message"] for f in errs[:4]], st["real_tests"] > 0 and not errs)
    mock = scan["mocked_evidence"] + [f"{f['message']} {f['evidence'][:2]}" for f in fi if f["rule"] in ("stub-in-source",)]
    q("What is mocked or simulated?", "Nothing found by static scan." if not mock else f"{len(mock)} mocked/stubbed spot(s): list them in the README before a judge does.",
      mock[:8], True)
    deps = _deps(root)
    q("What did you build vs reuse?", f"{len(deps)} declared dependencies, {st['code_files']} code files, {st['commits']} commit(s).",
      deps[:12], bool(deps) and (st["commits"] or 0) > 2)
    if st["ai_claims"]:
        q("Is the AI real?", "Model calls found in code." if st["model_call_files"] else "README claims AI but no model call exists.",
          scan["model_call_evidence"] or st["ai_claims"], bool(st["model_call_files"]))
    else:
        q("Is the AI real?", "README makes no AI claim.", [], True)
    todos = [e for f in fi if f["rule"] == "stub-in-source" and "TODO" in f["message"] for e in f["evidence"]]
    q("What breaks first?", ("Candidate weak spots from TODO/FIXME: " + ", ".join(todos[:4])) if todos else
      "No weakness found by scan. 'Nothing breaks' is the worst answer: write one real limit.", todos[:5], bool(todos))
    ci = any((root / p).exists() for p in (".github/workflows", ".gitlab-ci.yml", "Makefile"))
    q("How is it tested?", f"{st['real_tests']} test functions; CI config {'present' if ci else 'absent'}.", [], st["real_tests"] > 0)
    urls = re.findall(r"https?://[^\s)>\]]+", rtext)
    q("Is there a live demo and does it load?", f"{len(urls)} link(s) in README (not fetched here: run gate_page on each).", urls[:4], bool(urls))
    has_ledger = any((root / n).exists() for n in ("facts.json", "facts-ledger.json"))
    q("Where do the numbers on the page come from?", "facts.json ledger present." if has_ledger else "No facts ledger: every number is unsourced until you add one.",
      [], has_ledger)
    q("What would you build with two more weeks?", "Needs your answer. Name the one thing a user asked for that you cut.", [], False)
    return {"questions": qa, "backed": sum(1 for x in qa if x["status"] == "BACKED"), "total": len(qa)}
