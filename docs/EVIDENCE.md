# Evidence — every number in SlopGate, with its source

This is the index for the submission's claims. Every number below was
measured by running the code in this repo on 2 Dec 2026; each entry
names the artefact and the command that reproduces it. Nothing here is
a projection, a vendor claim, or a number from another project's
marketing page. Where a number was **not** measured, this file says so
instead of printing one.

All dates are 2 Dec 2026 (UTC) unless stated. Current HEAD at time of
writing: `560db08` (item 6 disposition). The backend code has not
changed since `26684f7`; the numbers below were re-measured at this
HEAD.

## 1. Corpus — what slop is, measured

| Claim | Number | Source | Reproduces with |
|---|---|---|---|
| Examples analysed, v1 (live crawl) | 117 | `backend/data/slop-patterns.json` (23 signatures) + `docs/slop-markers-mined.md` | `python -c "import json; print(len(json.load(open('backend/data/slop-patterns.json'))['signatures']))"` → 23 |
| Examples analysed, v2 | 29 | `backend/data/slop-patterns-v2.json` (9 signatures) | same, v2 file → 9 |
| Total analysed / patterns distilled | **146 / 32** | Merged in `backend/slopgate/slop.py` (`load_patterns`); `docs/slop-markers-mined.md` | `GET /api/v1/patterns` or `diagnose_html(...)["corpus"]["summary"]` |
| Labeled corpus | **47 items: 31 slop / 16 real** | `backend/data/slop-corpus-labeled.json`; `docs/CORPUS-LABELED-REPORT.md` | `len(json.load(...)['items'])` → 47; 31/16 by label |
| Candidates examined / excluded (labeled) | 70 / 23 | same file, `metadata.counts` | `metadata.counts` |
| Labeled confidence | 36 high / 10 medium / 1 low | same file | count by `confidence` |
| **Do NOT add 47 to 146** | — | `docs/CORPUS-LABELED-INTEGRATION.md` | The labeled items re-examine sources that overlap the v1/v2 samples by design. |

Two dated findings that shape every corpus claim:

- **Stenberg, Oct 2026 correction.** The Jan 2026 flood of AI slop
  reports is dated history. On 20 Oct 2026 Daniel Stenberg wrote that
  "since spring 2026 the slop reports are practically gone" and that
  reports are now "typically accurate and correct, even if much too
  wordy" (HackerNoon, 6 Nov 2026, quoting Stenberg). AI involvement
  is not a slop signal. The README, landing page and demo narration
  frame the problem with these dates.
- **Pages change.** `yomio.app` flipped from slop to real between
  passes. Every labeled item carries a verbatim quote and a check date
  (2 Dec 2026); re-fetch a page before treating an old label as
  current.

## 2. Eval — the verifier, measured

| Claim | Number | Source | Reproduces with |
|---|---|---|---|
| Seeded cases | **12/12** | `backend/tests/adversarial_results.json` (15 results total) | `SLOPAGATE_RUN_REAL_REPO=1 .venv/bin/python -m pytest tests/test_adversarial.py -q` |
| Injection case | **1/1** (HALLUCINATED) | same artefact, `inject-py-fake-function` | same command |
| Real-repo curl cases | **2/2** (`real-curl-hallucinated` → HALLUCINATED, `real-curl-advisory` → UNCONFIRMED, pinned tag `curl-8_4_0`) | same artefact | same command (needs the env flag; without it the two cases are recorded SKIPPED — see the trap below) |
| **Total** | **15/15** | same artefact | same command |
| Backend suite | **252 passed, 1 skipped** | `pytest tests/ -q`, 2 Dec 2026, 32.75s | `cd backend && .venv/bin/python -m pytest tests/ -q` |
| Judge novel probes T1–T12 + extra | **13/13 match expectation** | `docs/judge-probes-2026-12-02.json`, 2 Dec 2026 | `backend/.venv/bin/python scripts/judge-probes.py` |
| Failure taxonomy | F1–F10 | `docs/EVAL.md` + `backend/slopgate/eval_report.py` | — |
| Language scope | Python + TypeScript reproduction; C/C++ evidence checks only | `docs/EVAL.md`, README | — |

**Trap (documented, not hidden):** a plain `pytest tests/` rewrites
`adversarial_results.json` with the real-repo cases as SKIPPED (no env
flag). The committed artefact is the measured one — regenerate it
with `SLOPAGATE_RUN_REAL_REPO=1` before any final commit, or restore
it with `git checkout -- backend/tests/adversarial_results.json`.

**Judge probes, re-run 2 Dec 2026 — 13/13 match expectation**
(`scripts/judge-probes.py`, results in
`docs/judge-probes-2026-12-02.json`): T1 CONFIRMED (causal link to
`py_buggy/calc.py`); T2 HALLUCINATED; T3 HALLUCINATED (wrong commit);
T4 DUPLICATE (sim to seeded original; the judge calls this debatable);
T5 UNCONFIRMED; T6 UNCONFIRMED; T7 UNCONFIRMED (PoC crashed on
`FileNotFoundError` before the cited code — C1 causal-link rule);
T8 UNCONFIRMED (network `socket.gaierror` — C2); T9 UNCONFIRMED
(20s timeout); T10 422; T11 404; T12 200 (9 reports listed); extra
probe UNCONFIRMED (PoC is only `print(undefined)` — C1). The judge's
own run had T7/T8/extra returning CONFIRMED; the C1/C2 fixes changed
that, verified here. One probe found a live bug during this re-run:
T6 first returned **DUPLICATE** (text similarity to T1's demo-repo
report, against a repo that does not exist). Fixed the same day in
`judge.py decide_label`: DUPLICATE now requires evidence actually
checked (no repo error), with a regression test in
`backend/tests/test_judge.py` — suite is 252 passed after the fix.

**Diagnose probes D1–D6, re-run 2 Dec 2026** (via the live API):
D1 slop-stuffed page 34/100 "reads as slop", 9 markers; D2 clean
page 0/100 "mostly human"; D3 empty page 200, 0/100 "nothing to
diagnose"; D4 no input 400; D5 bad URL 502; D6 patterns endpoint
**32 signatures**, 146 examples analysed (the judge's run saw 23 —
that predates the v2 merge). One fix during this re-run: D3 first
returned 400 because the API treated `html: ""` as missing input;
fixed in `backend/app.py` (empty input reaches the engine, which
answers "nothing to diagnose") with a regression test in
`backend/tests/test_api.py`.

## 3. Benchmarks — measured, with baselines

Source: `scripts/benchmark.py`, `docs/BENCHMARKS.md`,
`docs/benchmark-results.json` (generated **2026-12-02T18:55:46Z**).

| Metric | Measured |
|---|---|
| Accuracy, 13 cases (12 seeded + 1 injection) | **1.000 (13/13)** |
| Per-label precision / recall / F1 | **1.000 / 1.000 / 1.000** for CONFIRMED (4), HALLUCINATED (5), DUPLICATE (2), UNCONFIRMED (2) |
| Latency (verdict) | mean **0.294s**, median **0.106s**, p95 **0.962s**, max **1.153s** |
| Diagnosis latency | sloppy fixture 0.0047s (53/100, 15/32 markers); human fixture 0.0009s (0/100, 0 markers) |
| Baseline: always-CONFIRMED ("trust the report") | 4/13, accuracy 0.308 |
| Baseline: always-UNCONFIRMED ("trust nothing") | 2/13, accuracy 0.154 |
| LLM-only baseline | **NOT RUN** — no `OPENAI_API_KEY` in this environment; the Judge LLM is explanation-only by design and never sets a verdict, so no LLM-only configuration of SlopGate exists to benchmark. |

## 4. End-to-end autonomous run — proved, not asserted

Source: `scripts/e2e-autonomous.py`, `docs/E2E-AUTONOMOUS.md`,
`docs/e2e-run-2026-12-02.json` (2 Dec 2026).

- **15/15** cases correct, 0 mismatches, **15 receipts verified
  offline**, dashboard lists all 15 reports; diagnose probe 25/100
  "reads as slop", 7 markers.
- Fixer measured: py divide cases get a guard raising ValueError,
  **7 passed** (6 existing py-buggy tests + 1 new regression test);
  TS firstUpper gets **no patch** ("no safe mechanical repair applies
  — needs a human fix").
- Duplicate similarities measured: **py 0.8496, ts 0.7072** (older
  fixtures said 0.93/0.88 — invented, replaced).
- Known wart (recorded, not fixed): the parser extracts `"The"` as a
  mentioned function in the dup-py-divide report (UNKNOWN, does not
  affect the verdict).
- Latent bug (recorded, not fixed): `judge.py verify_receipt` raises
  `UnboundLocalError` when the `cryptography` package is missing,
  instead of returning `(False, ...)`. Only triggers without
  cryptography installed.

## 5. MCP — the server, measured

Source: `mcp-server/test_stdio.py --full`, run 2 Dec 2026.

- **9/9 PASS** (was 8/8; the 7th tool `remediate_slop` was added this
  session): audit_report HALLUCINATED, audit_report CONFIRMED + fix +
  receipt, verify_claims 3 EXISTS / 1 MISSING, reproduce_poc crash
  (exit 1) and clean (exit 0), propose_fix patch + tests pass,
  diagnose_slop 2 real markers + 146/32 corpus, remediate_slop
  34 → 15, audit_report seeded demo repo via `repo_path` CONFIRMED.
- Tools: `audit_report`, `verify_claims`, `reproduce_poc`,
  `propose_fix`, `list_verdicts`, `diagnose_slop`,
  `remediate_slop` + resource `slopgate://verdicts` + prompt
  `audit_report_prompt`.
- Configs shipped for Claude Desktop, Claude Code **and** Codex
  (`docs/mcp-client-setup.md` §2–§4); the verify-on-ship loop is
  `claude-code/` + `docs/VIBE-CODING.md`.

## 5b. Live frontend ↔ broker — measured, no browser

Source: `scripts/verify-live-frontend.sh`, run 2 Dec 2026. The real
`web/src/lib` code (transpiled, not reimplemented) against the real
broker on :8123 — this closes the old "live-mode shape mismatches"
finding, because this cell's sandboxed Chromium cannot reach
localhost HTTP, so a browser drive was not possible.

- **22 live checks + 3 down-mode checks, all PASS.** Live submit
  CONFIRMED with 5 evidence checks, a 64-hex receipt hash and the
  guard patch; HALLUCINATED live; list rows survive `repo.split`;
  getEval per-class 4/4/2/2 live; diagnose of the sample page live
  28/100, 8 markers, corpus 146/32. Down mode: free-text submission
  throws, the queue is empty, diagnose throws (C5 — nothing invented
  without a backend).

## 6. Slop Diagnosis + remediation — measured

| Claim | Number | Source |
|---|---|---|
| Sloppy fixture (REMEDIATE_HTML) | **34/100 "reads as slop", 9 markers** | `backend/tests/test_slop.py`, `docs/REMEDIATION.md` |
| After automated remediation | **15/100 "some slop markers", 4 markers** | same; also `scripts/remediate.py` CLI and `POST /api/v1/remediate` |
| Automated markers (6 of 32) | chatbot-leftover, placeholder-testimonial, comment-bait-cta, engagement-bait-closer, emoji-opener, emoji-bullets | `docs/REMEDIATION.md` (full 32-marker map) |
| Guidance markers (26 of 32) | the rest, reported as `still_needs_human` with the action each needs | same |
| Diagnose probe page ("Unlock the power of synergy") | **7/100 "some slop markers", 2 of 32 markers** (delve-emdash-copy, seen in 5 of 117; no-product-shown, seen in 5 of 29) | `diagnose_html`, 2 Dec 2026 |
| Empty page | 0/100 "nothing to diagnose" (calibrated, C6) | `backend/tests/test_slop.py` |
| Human fixture | 0/100, 0 markers | `docs/benchmark-results.json` |

Honest limit, stated in `docs/REMEDIATION.md`: automated removal gets
a page from slop to clean; premium needs the human steps. Nothing is
invented to replace what was removed.

## 7. Receipts — signed, verifiable offline

- Every CONFIRMED verdict carries an Ed25519-signed, hash-chained
  receipt (`signature_hex`, `public_key_hex`, `receipt_hash`,
  `prev_receipt_hash`). The E2E run verified 15/15 offline.
- The frontend's receipt `signature` in `web/src/lib/mock.ts` is a
  documented stand-in (`sig_ed25519_…`); the live API returns real
  Ed25519 signatures. The mock file says so.
- Tamper detection: a tampered receipt fails offline verification
  (judge probe, `test-report.md` §3).

## 8. What is NOT claimed

- **No billion.** No corpus count above 146 analysed examples / 32
  patterns / 47 labeled items is claimed anywhere. The rulebooks
  contributed no patterns (K≥2 rule).
- **No LLM-only baseline.** Not run (see §3). No claim that SlopGate
  beats an LLM reviewer — only that it beats the two naive baselines
  that were actually run.
- **No deployment.** No live deployment exists; the broker host is
  TBD (Fly.io recommended, `docs/DEPLOY.md`). Screenshots are from
  the locally running app, not a production URL.
- **No submission.** Nothing has been pushed to GitHub, deployed to
  Vercel, or submitted to Devpost. Those need Vaibhav (gh login,
  Vercel auth).
- **No degree classification.** Not in this repo's scope — but the
  README does not claim one for its author either.
- **External statistics** (curl bounty, Bugcrowd +388%, Anthropic
  29,439 candidates, Google OSS VRP pause, Knuth moratorium, MDASH)
  carry inline citations with source + date in the README and
  `docs/` — verified against primary sources 2 Dec 2026 (see the C13
  audit in `docs/SAVED-POSTS-INTEGRATION.md`'s legit-audit notes and
  the README's Sources section).

## 9. Where each number lives in the submission

| Submission claim | Evidence file |
|---|---|
| 146 examples / 32 patterns | §1 above; `backend/data/slop-patterns*.json` |
| 47 labeled (31 slop / 16 real) | §1; `backend/data/slop-corpus-labeled.json` |
| 15/15 eval | §2; `backend/tests/adversarial_results.json` |
| 235 passed / 1 skipped | §2; run `pytest tests/ -q` |
| 13/13 judge probes | §2; `docs/judge-probes-2026-12-02.json` |
| 13/13 benchmark, 0.294s mean | §3; `docs/benchmark-results.json` |
| 15/15 E2E, 15 receipts verified | §4; `docs/e2e-run-2026-12-02.json` |
| 9/9 MCP smoke | §5; `mcp-server/test_stdio.py --full` |
| 34 → 15 remediation | §6; `docs/REMEDIATION.md` |
| 7/100 diagnose probe | §6; `diagnose_html` |
