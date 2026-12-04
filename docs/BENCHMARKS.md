# SlopGate — Benchmarks

Measured, not claimed. Reproduce with `cd backend && .venv/bin/python
../scripts/benchmark.py` (writes `docs/benchmark-results.json`).

## Verifier benchmark (latest: 4 Dec 2026)

In-process pipeline runs over the 13 frozen adversarial fixtures (12
seeded + 1 injection; ground truth in
`backend/tests/adversarial_cases.json`, never edited to match outputs).
Same fixtures, same labels as `docs/EVAL.md`.

| Class | Correct | Total |
|---|---|---|
| real | 4 | 4 |
| hallucinated | 4 | 4 |
| duplicate | 2 | 2 |
| unreproducible | 2 | 2 |
| injection | 1 | 1 |
| **Total** | **13** | **13** |

### Precision / recall / F1 per verdict label

| Verdict | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| CONFIRMED | 1.000 | 1.000 | 1.000 | 4 |
| HALLUCINATED | 1.000 | 1.000 | 1.000 | 5 |
| DUPLICATE | 1.000 | 1.000 | 1.000 | 2 |
| UNCONFIRMED | 1.000 | 1.000 | 1.000 | 2 |

Overall accuracy **1.000 (13/13)** on this fixture set.

### Latency (in-process, local demo repos, no network)

Latest run: `docs/benchmark-results.json`, generated 2026-12-04T14:43:04Z
on a Windows laptop, one run (also `benchmarks/REPORT.md` §3).

| | seconds |
|---|---|
| mean per report | 2.882 |
| median | 0.287 |
| p95 | 8.856 |
| max | 18.888 (`real-py-divide-float`: PoC reproduction + fix drafting) |

The 2 Dec 18:05 UTC run on the Linux VM measured mean 0.27, median 0.06,
p95 0.93, max 1.16; the figures below are from that run.

Hallucinated reports die fastest (0.02–0.03s: the evidence agent
disproves the claim and the pipeline stops before the reproducer).
Real reports cost the most (0.15–1.16s: sandbox reproduction + fixer).

Slop Diagnosis on the test fixtures (mean of 5 runs): sloppy fixture
53/100, 15 of 32 markers, 0.004s; human fixture 0/100, 0 markers,
0.001s.

### Live API latency (same day, uvicorn on this VM)

| Endpoint | Time |
|---|---|
| `GET /api/v1/eval` | 0.002–0.003s |
| `POST /api/v1/diagnose` (short HTML) | 0.011s |
| `POST /api/v1/reports` (real divide-by-zero, py-buggy) | 0.93s → CONFIRMED, confidence 1.0 |

## Baselines on the same 13 fixtures

| Baseline | Correct | Accuracy | What it is |
|---|---|---|---|
| **SlopGate** | **13** | **1.000** | deterministic evidence + sandbox repro + dedup + judge |
| always-CONFIRMED ("trust the report") | 4 | 0.308 | what you get with no verification: every fake accepted |
| always-UNCONFIRMED ("trust nothing") | 2 | 0.154 | what you get if you refuse to decide: every real bug missed |

The always-CONFIRMED baseline is the honest stand-in for uncritical
acceptance of AI-written reports: it gets the 4 real cases and every
fake, duplicate and injected report wrong (HALLUCINATED precision 0,
recall 0). SlopGate's edge over it is the whole product: 9 of 13
fixtures are cases where blind trust fails.

## LLM-only baseline — NOT run

A naive LLM-only review baseline (ask an LLM to judge the report, no
deterministic evidence) was **not run**: no `OPENAI_API_KEY` is
configured in this environment, and SlopGate's Judge LLM is
explanation-only by design — it never sets a verdict — so there is no
LLM-only configuration of SlopGate to benchmark. Running it would need
an API key and a separate harness that sends each fixture to a model
with no evidence tools. It is listed here as not run rather than
claimed; do not quote an LLM-baseline number for SlopGate anywhere.

## What these numbers do NOT prove

- **n = 13 is tiny.** 13/13 proves the decision logic works on the
  cases it was built against, not that it generalises to arbitrary
  reports. The two real-repo curl cases (`docs/EVAL.md`) exist to
  close that gap; they are in the 15-case adversarial suite, not in
  these 13.
- **Seeded repos are toys.** The latency numbers are for small local
  repos; a large real repo costs more in the evidence scan (ripgrep +
  AST over the whole tree) and in the clone.
- **Confidence is evidence completeness** (checks passed / checks run),
  labelled "NOT a calibrated probability" everywhere it is shown.
- **One run, one machine.** Latency was measured once per case on this
  VM; treat the figures as indicative, not a performance guarantee.
