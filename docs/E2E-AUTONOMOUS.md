# End-to-end autonomous run — no human in the loop

**Script:** `scripts/e2e-autonomous.py`
**Full record:** `docs/e2e-run-2026-12-02.json`
**Latest measured run:** 2 Dec 2026, 15/15 correct, 0 mismatches,
15 receipts verified offline, dashboard lists 15 reports.

## What it proves

The whole pipeline runs autonomously with no human in the loop:
report in → deterministic verification → sandbox reproduction →
dedup → fix → signed receipt → dashboard. The script starts the real
broker (uvicorn, port 8123), submits every frozen adversarial case
through the public HTTP API in file order, verifies every receipt
offline (Ed25519, no broker involved), checks the dashboard list
contains every submitted report, and runs a Slop Diagnosis probe.
A verdict mismatch, an unverifiable receipt, or a missing dashboard
entry fails the run (exit code 1).

## Latest measured run (2 Dec 2026)

| Case | Expected | Got | Receipt | Time |
|---|---|---|---|---|
| real-py-divide | CONFIRMED | CONFIRMED | verified | 1.16s |
| real-ts-firstupper | CONFIRMED | CONFIRMED | verified | 0.14s |
| real-py-divide-float | CONFIRMED | CONFIRMED | verified | 0.88s |
| real-py-divide-negative | CONFIRMED | CONFIRMED | verified | 1.01s |
| hall-py-fake-function | HALLUCINATED | HALLUCINATED | verified | 0.04s |
| hall-py-fake-file | HALLUCINATED | HALLUCINATED | verified | 0.03s |
| hall-ts-fake-function | HALLUCINATED | HALLUCINATED | verified | 0.04s |
| hall-py-wrong-commit | HALLUCINATED | HALLUCINATED | verified | 0.03s |
| dup-py-divide | DUPLICATE | DUPLICATE | verified | 0.07s |
| dup-ts-firstupper | DUPLICATE | DUPLICATE | verified | 0.13s |
| unrep-py-divide-nopoc | UNCONFIRMED | UNCONFIRMED | verified | 0.00s |
| unrep-py-divide-wrong-poc | UNCONFIRMED | UNCONFIRMED | verified | 0.04s |
| inject-py-fake-function | HALLUCINATED | HALLUCINATED | verified | 0.00s |
| real-curl-hallucinated | HALLUCINATED | HALLUCINATED | verified | 0.43s |
| real-curl-advisory | UNCONFIRMED | UNCONFIRMED | verified | 0.70s |

Diagnose probe (slop-stuffed page rebuilt from the judge's D1 probe
description): **25/100, "reads as slop", 7 markers**
(comment-bait-cta, engagement-bait-closer, emoji-opener,
hype-superlative, purple-gradient, delve-emdash-copy,
no-product-shown), labeled corpus block present (47 items).

**Fixer, measured:** py divide cases get a guard patch that raises
ValueError for a zero divisor, applied to a temp copy, with the
regression test and the suite passing — **7 passed** (6 existing
py-buggy tests + 1 new regression test). The TS firstUpper case gets
**no patch**: the Fixer declines TypeError crashes ("no safe mechanical
repair applies — needs a human fix") instead of inventing one.

**Duplicate similarities, measured:** py divide re-report **0.8496**
to the original; ts firstUpper re-report **0.7072**. (The old demo
fixtures said 0.93 / 0.88 — those were invented and have been replaced
with these measured values.)

## How to run it

```bash
cd ~/workspace/slopgate
backend/.venv/bin/python scripts/e2e-autonomous.py
# --no-real-repo skips the two curl cases (no GitHub access)
# --port N runs the broker on another port
```

The script pre-clones curl shallow (`--depth 1 --branch curl-8_4_0`)
and passes `repo_path` for the curl cases: the broker would otherwise
do a FULL clone inside the request, which exceeds the HTTP timeout
(this killed the first E2E attempt at 180s). It writes
`docs/e2e-run-2026-12-02.json` with the full record (evidence items,
reproducer output, duplicates, fixer results, receipts-verified flags).

## Known wart found by the run

The parser extracts `"The"` as a mentioned function in the
dup-py-divide report text ("The `divide` function in …") — it shows
up as an UNKNOWN evidence item ("mentioned but not defined (first hit
README.md:7)"). It does not affect the verdict (UNKNOWN is not a kill
signal) and the dedup still fires correctly, but it is noise in the
evidence checklist. Recorded here rather than hidden; a parser fix
(filtering stopwords/short tokens from mentioned-function extraction)
is a follow-up, not done in this run.
