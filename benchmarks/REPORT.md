# SlopGate accuracy benchmark

Generated 2026-12-04 14:25 UTC by `python benchmarks/eval_gate.py `.
Every number below was printed by that command on this machine (Windows, system Python 3.13.3). Raw per-item results: `benchmarks/results.json`.

## 1. Slop detector (`slopgate.slop.diagnose_html`)

### 1a. Quote level, real labels: `backend/data/slop-corpus-labeled.json`

The corpus labels are **quote-level evidence, not pages**: each item is a site or report with one or more verbatim quotes. We feed each `web_page` item's quotes to the detector as `<p>` text and score that. The detector never sees the full page, its CSS or its layout. Domains not scored (not web copy): repo, vulnerability_report. Positive class = labelled `slop`.

| Set | n | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|---|---|---|
| quotes, predict slop if >=1 marker (primary) | 28 | 24 | 4 | 0 | 0 | 0.857 | 1.000 | 0.923 | 1.000 |
| quotes, predict slop if >=1 copy/trust marker | 28 | 17 | 3 | 1 | 7 | 0.850 | 0.708 | 0.773 | 0.750 |
| quotes, predict slop if band != mostly human | 28 | 17 | 3 | 1 | 7 | 0.850 | 0.708 | 0.773 | 0.750 |

Latency per call (patterns preloaded): p50 0.2 ms, p95 0.4 ms (n=28).

What fired on the real side: web-real-01: fake-testimonials, no-product-shown; web-real-02: no-product-shown; web-real-03: delve-emdash-copy, no-product-shown; web-real-04: fake-testimonials, delve-emdash-copy, no-product-shown.

Read these numbers with three caveats. (1) Only 4 real items exist, so FPR is 0, 1/4, 2/4, 3/4 or 4/4 and nothing finer. (2) On the real side the 'quotes' are mostly the labeller's descriptions of the page ("Hero shows the actual product UI ..."), not page copy, and `no-product-shown` fires on any text-only input because no image is present; the copy/trust-only row removes markers a text-only input cannot honestly show. (3) The v2 markers were distilled from many of these same exhibit sites, so the slop side is in-sample and optimistic.

### 1b. Page level, synthetic: `examples/slop-to-premium` + `backend/tests/fixtures/gate`

12 `before/` pages (written by this project to copy measured slop patterns) and 2 gate fixtures are labelled slop; 12 `after/` pages and `human.html` are labelled clean. These are project-authored, not real sites.

| Set | n | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|---|---|---|
| pages, predict slop if band != mostly human | 27 | 14 | 1 | 12 | 0 | 0.933 | 1.000 | 0.966 | 0.077 |
| pages, predict slop if >=1 marker | 27 | 14 | 13 | 0 | 0 | 0.519 | 1.000 | 0.683 | 1.000 |

Markers on the clean side: brewbook.html: no-product-shown; caseclock.html: no-product-shown; fieldlog.html: no-product-shown; gigpass.html: no-product-shown; ledgerly.html: no-product-shown; pawpal.html: no-product-shown; quillnote.html: no-product-shown; rentwise.html: no-product-shown; seedswap.html: no-product-shown; shipshape.html: no-product-shown; tidyroom.html: no-product-shown; zenflow.html: no-product-shown; human.html: delve-emdash-copy, no-product-shown.

Latency per page: p50 1.3 ms, p95 2.6 ms (n=27).

### 1c. Legacy marker model on the 545-site crawl (frozen holdout)

Label = came from the shitfa.st roast list vs a Devpost hackathon demo. That is **template similarity, not 'AI-made'**. Markers are the ones stored in `crawl-545-sites.csv` at crawl time (pages were not re-fetched); the model is `slop-calibration.json`, scored on the same 70/30 split (seed 7) it was frozen on.

| Set | n | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|---|---|---|
| crawl holdout, p >= 0.58 | 139 | 17 | 5 | 110 | 7 | 0.773 | 0.708 | 0.739 | 0.043 |

Stored in `slop-calibration.json` for the same holdout: precision 0.773, recall 0.708, F1 0.739, AUC 0.94 (n=139). Some markers were mined from roast-list sites, so this is optimistic.

## 2. Behaviour audit (`slopgate.audit.audit_site`), synthetic fixtures

23 **synthetic fixture** pages served from 127.0.0.1 (labels: `benchmarks/fixtures/audit/labels.json`). A rule counts as fired when it appears at severity error or warn. Each page has one planted defect or none (liar.html has six).

Page level (positive = page has at least one planted defect; predicted = audit raised any error/warn):

| Set | n | TP | FP | TN | FN | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|---|---|---|
| audit pages | 23 | 11 | 0 | 12 | 0 | 1.000 | 1.000 | 1.000 | 0.000 |

Exact match (fired set == expected set): 23 of 23 pages. Latency per page (whole audit, max_clicks=6): p50 31800.4 ms, p95 135548.7 ms.

Per rule (each page is one trial for each rule):

| Rule | TP | FP | TN | FN | Precision | Recall | FPR |
|---|---|---|---|---|---|---|---|
| dead-click | 3 | 0 | 20 | 0 | 1.000 | 1.000 | 0.000 |
| duplicate-requests | 1 | 0 | 22 | 0 | 1.000 | 1.000 | 0.000 |
| fabricated-evidence | 2 | 0 | 21 | 0 | 1.000 | 1.000 | 0.000 |
| false-persistence-claim | 2 | 0 | 21 | 0 | 1.000 | 1.000 | 0.000 |
| horizontal-overflow | 2 | 0 | 21 | 0 | 1.000 | 1.000 | 0.000 |
| script-error | 1 | 0 | 22 | 0 | 1.000 | 1.000 | 0.000 |
| success-without-effect | 3 | 0 | 20 | 0 | 1.000 | 1.000 | 0.000 |
| unbacked-metric | 2 | 0 | 21 | 0 | 1.000 | 1.000 | 0.000 |

Per page:

| Page | Expected | Fired |
|---|---|---|
| liar.html | dead-click, fabricated-evidence, false-persistence-claim, horizontal-overflow, success-without-effect, unbacked-metric | dead-click, fabricated-evidence, false-persistence-claim, horizontal-overflow, success-without-effect, unbacked-metric |
| honest.html | (none) | (none) |
| example-log-labelled.html | (none) | (none) |
| save-localstorage.html | (none) | (none) |
| fake-sent-toast.html | success-without-effect | success-without-effect |
| dead-aria-button.html | dead-click | dead-click |
| dead-text-button.html | dead-click | dead-click |
| persistence-lie.html | false-persistence-claim | false-persistence-claim |
| fabricated-log.html | fabricated-evidence | fabricated-evidence |
| real-log.html | (none) | (none) |
| overflow.html | horizontal-overflow | horizontal-overflow |
| script-error.html | script-error | script-error |
| working-send.html | (none) | (none) |
| copy-button.html | (none) | (none) |
| toggle-menu.html | (none) | (none) |
| hash-nav.html | (none) | (none) |
| no-claim-no-persist.html | (none) | (none) |
| fake-saved-toast.html | success-without-effect | success-without-effect |
| unbacked-metric.html | unbacked-metric | unbacked-metric |
| clipped.html | (none) | (none) |
| dup-fetch.html | duplicate-requests | duplicate-requests |
| next-dev-strict.html | (none) | (none) |
| selected-tab.html | (none) | (none) |

## 3. Verifier benchmark (`scripts/benchmark.py`, 13 adversarial fixtures)

Run as `cd backend; python ../scripts/benchmark.py` (writes `docs/benchmark-results.json`).

Accuracy **13/13 (1.0)** on this machine.

| Class | Correct | Total |
|---|---|---|
| real | 4 | 4 |
| hallucinated | 4 | 4 |
| duplicate | 2 | 2 |
| unreproducible | 2 | 2 |
| injection | 1 | 1 |

| Verdict | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| CONFIRMED | 1.0 | 1.0 | 1.0 | 4 |
| HALLUCINATED | 1.0 | 1.0 | 1.0 | 5 |
| DUPLICATE | 1.0 | 1.0 | 1.0 | 2 |
| UNCONFIRMED | 1.0 | 1.0 | 1.0 | 2 |

Latency per report: median 0.287 s, p95 8.856 s, max 18.888 s.

## 4. Signal-based rule selector (`slopgate.rules_select.select`)

Catalogue: **253 rules** (`backend/data/rule-modules.json` + `impeccable-rules.json`, via `slopgate.gate.rules.load_all`). Cheap regex signals over the HTML (form, animation, gradient, shadow, images, icons, nav, dialogs, tables/dashboards, numbers, testimonials, pricing, code, auth words, ...) switch on topics; a rule is kept if one of its keyword topics is on, and rules with no topic (copy, type, page semantics) are always kept. Tokens counted with **tiktoken cl100k_base** over the JSON the MCP `list_rules` tool returns.

Over 53 local pages (examples/, test fixtures, benchmark fixtures; there are no `docs/*.html`):

| | Value |
|---|---|
| rules sent, all | 253 |
| rules sent, selected (mean) | 147.3 |
| tokens, all rules | 28144 |
| tokens, selected (mean) | 16385 |
| saving (mean) | 41.8% |
| saving (min / max page) | 20.3% / 53.2% |
| select() latency p50 / p95 | 180.1 / 602.7 ms |

**Recall against the full rendered gate.** Each page was also run through `gate_page(html=..., with_legacy=False)`. A fired gate rule maps to catalogue rules by id (the same link `rules.py` uses for `gate_measured`). Of **186** (page, catalogue rule) pairs the gate fired, the selected subset contained **186**; recall **1.000**, 0 missed.

Disclosure: the topic keywords were corrected once before this recall run, after reading the topics assigned to the 23 gate-measured catalogue rules (three were keyword misfires: `side-tab` landed in 'icons' because its fix mentions an icon, `low-contrast` in 'motion' because 'Increase' contains 'ease', `skipped-heading` in 'nav' because of 'skip'). Those are the rules this recall is measured on, so the recall is not a blind number.

Gate rules that fired but have no catalogue entry (the selector cannot pick or miss them): banned-phrase, centered-two-cta-hero, default-font-stack, identical-card-grid, layout-template-fingerprint, missing-favicon, missing-lang, missing-meta-description, missing-og-image, missing-viewport, mobile-overflow, no-product-visual, page-crash, placeholder-text, stub-link, unlabeled-input, unsourced-claim. Gate latency per page p50 5082.8 ms, p95 15397.2 ms.

Where it is wired: the MCP tool `list_rules` (mcp-server/server.py) takes an optional `html` (and `k`); with it, the tool returns only the selected rules plus `selection` stats and logs the saving to stderr. Nothing else in the repo sends the rule catalogue to a model.

## Limits

- **Tiny corpora.** Quote-level set: 28 items; page-level synthetic set: 27 pages; audit fixtures: 23 pages; verifier: 13 fixtures. One run each. Treat every figure as indicative.
- **Synthetic vs real.** Only 1a (quotes from real sites, labelled by hand with sources) and 1c (real crawl) use real-world labels. 1b, the audit fixtures and the verifier fixtures were written by this project, mostly by the same people who wrote the detectors, so they are biased towards what the detectors look for.
- **1a is quote level, not page level.** It measures whether the copy markers fire on the quoted sentences only.
- **1c labels template similarity, not AI authorship**, and uses markers stored at crawl time; pages were not re-fetched.
- **Not measured:** design taste; flows behind login or payment; live third-party sites (no network in this run); the LLM judge (explanation-only, no API key); run-to-run variance (one run); other browsers than Chromium.
- **Selector recall only covers gate rules that exist in the catalogue** (listed above when some do not), and the pages are the project's own examples and fixtures, not a sample of real sites.
- **Latency** is wall-clock on this Windows laptop, single run, browser start included for the audit and gate.
