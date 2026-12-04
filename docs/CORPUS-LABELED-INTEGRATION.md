# Labeled corpus — integration into Slop Diagnosis

**File:** `backend/data/slop-corpus-labeled.json` (v1, generated 2 Dec 2026
~18:45 GMT). Full build report: `docs/CORPUS-LABELED-REPORT.md`.
**Wired in:** 2 Dec 2026 (commit `d0879e4`).

## True counts — nothing inflated

| | Examined | Labeled slop | Labeled real | Excluded |
|---|---:|---:|---:|---:|
| Vulnerability reports | 15 | 7 | 7 | 1 |
| Web pages | 28 | 24 | 4 | 0 |
| GitHub repos | 5 | 0 | 5 | 0 |
| v1 live-crawl pages | 22 | 0 | 0 | 22 |
| **Total** | **70** | **31** | **16** | **23** |

**47 labeled items (31 slop / 16 real).** Confidence: 36 high, 10 medium,
1 low (postsyncer.com — supporting evidence only, never a sole verdict).
Every item carries at least one verbatim quote, a source URL, a source
type, and the date it was checked (2 Dec 2026).

## What the wiring does

- `slopgate.slop.load_labeled_corpus()` reads the file when it exists and
  returns `None` when it does not — diagnosis works without it and says
  so (`labeled_corpus: null` in the response). The file is never
  overwritten by the diagnosis code; it is read-only input.
- Every diagnose finding carries `labeled_examples`: the labeled **slop**
  items whose `signals` list contains that marker id, each with its
  `id`, `name`, `url`, `confidence` and `checked` date. 10 of the 32
  marker ids appear as signals in the corpus
  (`chatbot-leftover`, `self-contradicting-copy`, `unitless-stats`,
  `no-product-shown`, `placeholder-testimonial`, `unresolved-sentence`,
  `catch-all-persona`, `triple-slogan-headings`, `seo-scaffolded-page`,
  `vague-stats`); markers with no labeled item return an empty list.
- The diagnose response carries a `labeled_corpus` block with the exact
  counts from the file (47 items, 31 slop / 16 real, 70 examined,
  23 excluded, `generated_at`) and the overlap warning.
- `GET /api/v1/corpus` serves the whole corpus (metadata, counts,
  per-domain counts, method, exclusions, all 47 items with evidence).
  When the file has not landed it returns `{"status": "absent"}` — never
  an invented corpus.

## The no-blending rule

The labeled corpus re-examines sources that overlap v1 (117 examples)
and v2 (29 sites) **by design**. Its 47 items are NOT added to the 146:
there is no "193 examples" anywhere in the code, the API, the docs or
the UI. The three numbers are always stated separately with their own
dates and methods.

## Labels are dated, not permanent

Pages change. yomio.app was documented as slop in v2 (placeholder
testimonials "Sarah Doe", "Tali Tester") and fetched as real on
2 Dec 2026 (real product screenshots, specific FAQ copy, no named
testimonials; shopper count changed from "Join 10,000+" to "Join
5,000+"). It is labeled real **only as fetched 2 Dec 2026**, at medium
confidence. Every labeled example carries its `checked` date, and any
demo that shows a labeled page must **re-fetch it first** and re-check
the label before treating it as current. The same applies to
backrun.co and rankspot.ai, which also changed between the v2 pass
and the labeled pass.

## The Oct 2026 correction (vuln-real-07)

The most important item in the corpus. Stenberg wrote on 20 Oct 2026
that "since spring 2026 the slop reports are practically gone" and the
reports are "typically accurate and correct, even if much too wordy" —
and that "ignoring real vulnerabilities because they were found by AI
does not make users safe and secure" (HackerNoon, 6 Nov 2026, quoting
Stenberg). **AI involvement is not a slop signal.** Any SlopGate demo,
training copy or submission text that presents the Jan 2026 flood as
the current state is out of date. The README, the landing page and the
demo narration all carry this correction with dates (see
`README.md` "The problem", `web/src/app/page.tsx` "The problem",
the v1 video narration, Segment 1, in git history). The verifier's job is unchanged by
the correction — check the evidence, claim by claim — but its
justification is: volume is still up and every AI-assisted report
still needs checking, not "AI wrote it, therefore fake".

## What the corpus does NOT do

- It does not add patterns: no marker enters the 32-pattern set from
  the labeled corpus. A pattern enters only with K≥2 mined examples
  (v1/v2 rule).
- It does not train a classifier: 47 items is a seed, not a training
  set. The next honest step is more first-hand fetches (the remaining
  17 v2 sites were not re-fetched; the 22 v1 pages need real evidence,
  not marker counts) plus individual labeled vuln reports — the
  aggregate items teach the shape of the problem, but a hallucinated
  report vs a confirmed one, with the cited function/commit checked,
  is what the verifier trains on. Do not inflate the count by
  splitting aggregates into fake individual reports.
- It does not label the 22 v1 live-crawl pages: marker hits alone are
  not evidence (v1 markers fired on wired.com, vercel.app,
  google.com.hk, ntp.org, issuu.com — all real sites). They were
  examined and excluded, and the exclusion is recorded in the file's
  metadata.

## Tests

`backend/tests/test_slop.py` (4 tests, all passing at the wiring
commit): true counts load (47/31/16, 70 examined, 23 excluded);
every item has a quote and a check date; `labeled_examples_for_marker`
returns dated examples for `chatbot-leftover` and an empty list for a
marker with none; `diagnose_html` carries the `labeled_corpus` block
and per-finding examples; a missing file returns `None` without an
error and diagnosis still works.
