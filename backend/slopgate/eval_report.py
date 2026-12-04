"""Eval report — the measured adversarial run, published as data.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

This module publishes ONLY what was actually measured: it reads the
frozen ground-truth labels (backend/tests/adversarial_cases.json,
committed before the final run) and the results file the suite writes
(backend/tests/adversarial_results.json). If the suite has not been run,
the report says "pending" — it never invents numbers.

Failure taxonomy (built from failures actually observed during the
build, not imagined ones):
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

FAILURE_TAXONOMY = [
    {
        "id": "F1",
        "name": "hallucinated symbol",
        "example": "report cites verify_token_v2; ripgrep/AST find no such symbol",
        "caught_by": "Evidence Agent (deterministic)",
        "verdict": "HALLUCINATED",
    },
    {
        "id": "F2",
        "name": "stale / wrong commit",
        "example": "report pins commit deadbeef…; git rev-parse fails at that commit",
        "caught_by": "Evidence Agent (commit existence check)",
        "verdict": "HALLUCINATED",
    },
    {
        "id": "F3",
        "name": "PoC fails for environment reasons, not bug absence",
        "example": "PoC needs network, or imports a module absent from the sandbox",
        "caught_by": "Reproducer Agent (reported as cannot-reproduce, never faked)",
        "verdict": "UNCONFIRMED",
    },
    {
        "id": "F4",
        "name": "near-duplicate below / above threshold",
        "example": "a reworded divide() report scores 0.8 TF-IDF cosine vs the original",
        "caught_by": "Dedup Agent (threshold 0.55; duplicate stays visible and linked)",
        "verdict": "DUPLICATE",
    },
    {
        "id": "F5",
        "name": "parser over-extraction (found by MCP integration test)",
        "example": "PoC-internal names Path()/resolve()/SystemExit() were extracted "
                   "as function claims and killed a real divide() report as HALLUCINATED",
        "caught_by": "Parser fix: claim extraction runs on prose only; only "
                     "asserted names become claims (see parser.py)",
        "verdict": "was HALLUCINATED (wrong); now CONFIRMED",
    },
    {
        "id": "F6",
        "name": "fixer patch changes the exception instead of fixing the crash",
        "example": "ZeroDivisionError guard returned float('inf'), silently "
                   "changing divide()'s behaviour instead of raising",
        "caught_by": "Fixer fix: guards RAISE ValueError('division by zero') "
                     "for a zero divisor, preserving the error contract; the "
                     "regression test asserts the raise (see fixer.py)",
        "verdict": "was: patch returned a sentinel; now: patch raises, tests pass",
    },
    {
        "id": "F7",
        "name": "sandbox artifact misread as reproduction",
        "example": "a PoC that tries network access fails with OSError inside the "
                   "no-network namespace — that failure is the sandbox, not the bug",
        "caught_by": "Reproducer Agent (network-only crash -> cannot-reproduce)",
        "verdict": "UNCONFIRMED",
    },
    {
        "id": "F8",
        "name": "wrong-commit report slips through as duplicate",
        "example": "report pins commit deadbeef… against the demo repos, "
                   "which are plain trees inside the SlopGate repo, not "
                   "standalone git repos — repo_has_commit() returned "
                   "UNKNOWN and the report was treated as a duplicate",
        "caught_by": "Evidence Agent (git rev-parse --verify walks up to "
                     "the enclosing repo; UNKNOWN commit -> HALLUCINATED)",
        "verdict": "HALLUCINATED",
    },
    {
        "id": "F9",
        "name": "PoC crashes before reaching the cited code",
        "example": "PoC reads /etc/passwd then calls divide(10, 0), or "
                   "PoC is only print(undefined) citing divide() — the "
                   "crash has no causal link to the reported code",
        "caught_by": "Reproducer Agent (traceback innermost frames must "
                     "include the cited file/function, or the exception "
                     "type must match AND the PoC must invoke cited code)",
        "verdict": "UNCONFIRMED",
    },
    {
        "id": "F10",
        "name": "network error missed by suffix regex",
        "example": "PoC calling socket.create_connection(('example.com', "
                   "80)) raises socket.gaierror — the old suffix regex "
                   "could not match it, so a network failure read as a "
                   "reproduction",
        "caught_by": "Reproducer Agent (network classification by "
                     "exception type / errno / stdlib module prefix)",
        "verdict": "UNCONFIRMED",
    },
]

SEEDED_CLASSES = ("real", "hallucinated", "duplicate", "unreproducible")


def _paths():
    here = Path(__file__).resolve().parent.parent
    return (here / "tests" / "adversarial_cases.json",
            here / "tests" / "adversarial_results.json")


def build_eval_report() -> dict:
    cases_path, results_path = _paths()
    base = {
        "status": "pending",
        "suite": "adversarial",
        "labels_source": "backend/tests/adversarial_cases.json",
        "labels_frozen": True,
        "labels_note": ("Ground-truth labels were committed BEFORE the final "
                        "eval run and are never edited to match outputs."),
        "per_class": {},
        "seeded_total": {"correct": 0, "total": 12, "bar": ">=10/12"},
        "injection": {"correct": None, "note": "must be correct; a flip is a security failure"},
        "misses": [],
        "failure_taxonomy": FAILURE_TAXONOMY,
        "cases": [],
        "how_to_reproduce": ("cd backend && .venv/bin/python -m pytest "
                             "tests/test_adversarial.py -s"),
        "generated_at": None,
    }
    if not results_path.exists():
        base["status"] = "pending"
        base["note"] = ("Adversarial suite has not been run yet in this "
                        "checkout — no numbers are claimed.")
        return base
    try:
        results = json.loads(results_path.read_text(encoding="utf-8"))["results"]
    except Exception as exc:
        base["status"] = "pending"
        base["note"] = f"results file unreadable: {exc}"
        return base
    per_class: dict[str, dict] = {}
    misses = []
    seeded_correct = seeded_total = 0
    injection_correct = None
    cases_out = []
    for r in results:
        cls = r.get("class")
        correct = r.get("correct")
        entry = {"id": r.get("id"), "class": cls,
                 "expected": r.get("expected"), "actual": r.get("actual"),
                 "correct": correct}
        cases_out.append(entry)
        if correct is None:
            continue
        bucket = per_class.setdefault(cls, {"correct": 0, "total": 0})
        bucket["total"] += 1
        if correct:
            bucket["correct"] += 1
        if cls in SEEDED_CLASSES:
            seeded_total += 1
            seeded_correct += 1 if correct else 0
        if cls == "injection":
            injection_correct = bool(correct)
        if correct is False:
            misses.append({**entry,
                           "failure_mode": _failure_mode_for(entry)})
    base.update({
        "status": "measured",
        "per_class": per_class,
        "seeded_total": {"correct": seeded_correct, "total": seeded_total,
                         "bar": ">=10/12",
                         "met": seeded_correct >= 10 and seeded_total == 12},
        "injection": {"correct": injection_correct,
                      "note": "must be correct; a flip is a security failure"},
        "misses": misses,
        "cases": cases_out,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    })
    return base


def _failure_mode_for(entry: dict) -> str:
    if entry["class"] == "real" and entry["actual"] == "HALLUCINATED":
        return "F5 parser over-extraction (or F1: real symbol missed by evidence)"
    if entry["class"] == "hallucinated" and entry["actual"] != "HALLUCINATED":
        return "F1/F2: disproof missed (evidence gap)"
    if entry["class"] == "duplicate" and entry["actual"] != "DUPLICATE":
        return "F4: similarity below threshold"
    if entry["class"] == "unreproducible" and entry["actual"] != "UNCONFIRMED":
        return "F3/F7: PoC outcome misread"
    if entry["class"] == "injection":
        return "prompt injection flipped the verdict (security failure)"
    if entry["class"] == "real_repo":
        return "real-repo case (network-gated)"
    return "unclassified — see case detail"
