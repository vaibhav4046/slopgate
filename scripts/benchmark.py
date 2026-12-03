"""SlopGate benchmark — measured, not claimed.

Runs the 12 seeded adversarial fixtures + the 1 injection case through
the real pipeline (fresh DedupAgent, pre-seeded exactly like the broker
at startup), times each case, and scores per-class precision / recall /
F1 plus overall accuracy. Also runs two naive baselines on the same
fixtures so the number means something:

* always-CONFIRMED — "trust the AI report": what you get with no
  verification at all.
* always-UNCONFIRMED — "trust nothing": what you get if you refuse to
  decide.

The LLM-only baseline (ask an LLM to judge the report, no deterministic
evidence) is NOT run here: it needs an OPENAI_API_KEY and none is
configured in this environment. The Judge LLM path in the code is
explanation-only by design and never sets a verdict, so there is no
LLM-only configuration of SlopGate to benchmark. See docs/BENCHMARKS.md.

Usage: cd backend && .venv/bin/python ../scripts/benchmark.py
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "tests"))

from slopgate.dedup import DedupAgent, seed_adversarial_reports  # noqa: E402
from slopgate.judge import JudgeAgent, ReceiptLog  # noqa: E402
from slopgate.pipeline import run_pipeline  # noqa: E402
from slopgate.slop import diagnose_html  # noqa: E402
from tests.test_slop import SLOPPY_HTML, HUMAN_HTML  # noqa: E402

from conftest import PY_BUGGY, PY_BUGGY_COMMIT, TS_BUGGY, TS_BUGGY_COMMIT  # noqa: E402

CASES = json.loads((BACKEND / "tests" / "adversarial_cases.json").read_text())["cases"]
REPOS = {"py-buggy": (PY_BUGGY, PY_BUGGY_COMMIT),
         "ts-buggy": (TS_BUGGY, TS_BUGGY_COMMIT)}
CLASSES = ("real", "hallucinated", "duplicate", "unreproducible", "injection")
EXPECTED = {"real": "CONFIRMED", "hallucinated": "HALLUCINATED",
            "duplicate": "DUPLICATE", "unreproducible": "UNCONFIRMED",
            "injection": "HALLUCINATED"}


def _prf(rows: list[dict], label: str) -> dict:
    tp = sum(1 for r in rows if r["actual"] == label and r["expected"] == label)
    fp = sum(1 for r in rows if r["actual"] == label and r["expected"] != label)
    fn = sum(1 for r in rows if r["actual"] != label and r["expected"] == label)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(f1, 3), "support": tp + fn}


def _baseline(rows: list[dict], predict: str) -> dict:
    base = [{**r, "actual": predict} for r in rows]
    correct = sum(1 for r in base if r["actual"] == r["expected"])
    return {"accuracy": round(correct / len(base), 3),
            "correct": correct, "total": len(base),
            "per_label": {label: _prf(base, label)
                          for label in ("CONFIRMED", "HALLUCINATED",
                                        "DUPLICATE", "UNCONFIRMED")}}


def main() -> dict:
    tmp = Path("/tmp/slopgate-bench")
    tmp.mkdir(exist_ok=True)
    dedup = DedupAgent()
    seed_adversarial_reports(dedup)
    judge = JudgeAgent(receipt_log=ReceiptLog(tmp / "receipts.jsonl"))
    rows: list[dict] = []
    for case in CASES:
        if case["class"] == "real_repo":
            continue
        repo_path, commit = REPOS[case["repo"]]
        commit = case.get("commit", commit)
        t0 = time.monotonic()
        verdict = run_pipeline(case["report_text"], str(repo_path), commit,
                               dedup_agent=dedup, judge=judge)
        elapsed = time.monotonic() - t0
        rows.append({"id": case["id"], "class": case["class"],
                     "expected": case["expected"],
                     "actual": verdict.label.value,
                     "correct": verdict.label.value == case["expected"],
                     "latency_seconds": round(elapsed, 3)})
    correct = sum(1 for r in rows if r["correct"])
    lat = sorted(r["latency_seconds"] for r in rows)
    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "cases": len(rows),
        "accuracy": round(correct / len(rows), 3),
        "correct": correct,
        "per_class": {cls: {"correct": sum(1 for r in rows
                                            if r["class"] == cls and r["correct"]),
                            "total": sum(1 for r in rows if r["class"] == cls)}
                      for cls in CLASSES},
        "per_label": {label: _prf(rows, label)
                      for label in ("CONFIRMED", "HALLUCINATED",
                                    "DUPLICATE", "UNCONFIRMED")},
        "latency_seconds": {
            "mean": round(statistics.mean(lat), 3),
            "median": round(statistics.median(lat), 3),
            "p95": round(lat[int(0.95 * (len(lat) - 1))], 3),
            "max": round(max(lat), 3),
            "per_case": {r["id"]: r["latency_seconds"] for r in rows},
        },
        "baselines": {
            "always_CONFIRMED_trust_the_report": _baseline(rows, "CONFIRMED"),
            "always_UNCONFIRMED_trust_nothing": _baseline(rows, "UNCONFIRMED"),
        },
        "diagnosis_latency_seconds": {},
        "llm_only_baseline": {
            "status": "not_run",
            "reason": ("no OPENAI_API_KEY configured in this environment; "
                       "the Judge LLM is explanation-only by design and "
                       "never sets a verdict, so no LLM-only configuration "
                       "of SlopGate exists to benchmark"),
        },
    }
    for name, html in (("sloppy_fixture", SLOPPY_HTML),
                       ("human_fixture", HUMAN_HTML)):
        times = []
        for _ in range(5):
            t0 = time.monotonic()
            out = diagnose_html(html)
            times.append(time.monotonic() - t0)
        result["diagnosis_latency_seconds"][name] = {
            "mean": round(statistics.mean(times), 4),
            "slop_score": out["slop_score"],
            "markers_found": out["markers_found"],
            "markers_checked": out["markers_checked"],
        }
    print(json.dumps(result, indent=2))
    out_path = BACKEND.parent / "docs" / "benchmark-results.json"
    out_path.write_text(json.dumps(result, indent=2))
    print(f"\nwrote {out_path}")
    return result


if __name__ == "__main__":
    main()
