# SlopGate labeled corpus — report

**File:** `backend/data/slop-corpus-labeled.json` (v1, generated 2 Dec 2026 ~18:45 GMT)
**Built by:** labeled-corpus build task, 2 Dec 2026. No Python code, tests, or other repo files were touched; the only writes are this report and the corpus file.

## True counts — nothing inflated

| | Examined | Labeled slop | Labeled real | Excluded |
|---|---:|---:|---:|---:|
| Vulnerability reports (from the research report's problem sources) | 15 | 7 | 7 | 1 |
| Web pages (live fetch + v2 documented exhibits) | 28 | 24 | 4 | 0 |
| GitHub repos (anti-slop skills/libraries from the saved-posts list) | 5 | 0 | 5 | 0 |
| v1 live-crawl pages (slop-corpus.json) | 22 | 0 | 0 | 22 |
| **Total** | **70** | **31** | **16** | **23** |

**Total labeled items: 47 (31 slop, 16 real).** That is the whole corpus. It is not a million, and it does not claim to be one. The earlier v1/v2 work analysed 117 + 29 = 146 examples to distill 32 patterns; this file turns 47 of the underlying examples into labeled training items with quotable evidence each. Do not add these numbers together and call it 193 — the v1/v2 analyses and this corpus overlap by design (the same pages were examined again and labeled).

Confidence split: 36 high, 10 medium, 1 low. The one low-confidence item is postsyncer.com, labeled on the lowest-precision marker in v2 (triple-slogan headings, weight 1); it is flagged in the file as supporting evidence only, never a sole verdict.

## Method

Every item was either:

1. **Read first-hand in this pass** — a live page fetch on 2 Dec 2026 (17 sources: 6 vulnerability-report sources, 6 web pages, 5 GitHub repos), or
2. **Taken from a primary source fetched first-hand** — e.g. a quote from Stenberg's blog or the GitHub MDASH post, or
3. **Taken from documented exhibit evidence already recorded in `slop-patterns-v2.json`** — the v2 pass quoted each shitfa.st exhibit's live-page copy verbatim in its provenance, and those quotes are carried into this corpus with `source_type: documented_exhibit`.

No item was labeled on a marker count alone. Every item carries at least one verbatim quote as its evidence, plus the source URL, source type, and the date it was checked. An item with no quotable evidence does not appear in the file.

## What is in the corpus

### Vulnerability reports — 14 items (7 slop, 7 real)

The slop side is the verification failure, not the AI involvement:

- curl's confirmed rate collapsing below 5% in 2025 (Stenberg's own blog, primary source).
- Bugcrowd's triage queue up a median 388% in Oct 2026 on unverified AI submissions (Stingrai, citing Bugcrowd).
- Knuth's errata bounty: the vast majority of recent reports are duplicates (Knuth's sampling, via Winzheng).
- MDASH pilot: 9,791 raw findings → 99 reports after AI triage + hand review by 7 researchers (GitHub Blog).
- Anthropic: 29,439 candidates, ~6,123 reviewed, 4,824 disclosed unvalidated, 516 patched (Anthropic dashboard via HackerNoon; THN).
- Google pausing OSS bounty intake on 1 Oct 2026 over automated submissions — with the precision note that Google did not say they were AI-generated and gave no figures.
- curl: 7 reports in 16 hours in one Jan 2026 week, none a genuine vulnerability (Winzheng, secondary reporting — medium confidence).

The real side is the same channels' verified output: curl's 87 confirmed vulnerabilities ($100,000+ paid); MDASH's 55 of 99 fixed by 15 Nov, Caddy fixing all 22 in a week, an ImageMagick fix in 15 minutes; Anthropic's 516 patched / 584 advisories; HackerOne's 92,194 valid reports ($89.1M paid); a model-found high-severity curl flaw Stenberg fixed in Oct 2026.

**The most important item is vuln-real-07.** Stenberg wrote on 20 Oct 2026 that "since spring 2026 the slop reports are practically gone" and the reports are "typically accurate and correct, even if much too wordy" — and that "ignoring real vulnerabilities because they were found by AI does not make users safe and secure." Any SlopGate demo or training copy that presents the Jan 2026 flood as the current state is out of date. AI-assisted is not slop; unverified is. This item exists to stop the corpus being used to teach the wrong lesson.

### Web pages — 28 items (24 slop, 4 real)

- **First-hand fetches (6):** graph-maker.ai and rankspot.ai labeled slop (four quoted markers on graph-maker.ai; rankspot.ai's SEO-farm + post-forum-replies-as-yourself business model); stripe.com, linear.app, notion.com and yomio.app labeled real (sourced stats with units and timeframes, named testimonials with links, real product UI).
- **v2 documented exhibits (22):** the shitfa.st archive sites and NewsGuard content-farm sites behind the v2 patterns, each with its quoted marker — chatbot leftovers (medicaloutline.com, countylocalnews.com, alaskacommons.com, world-today-news.com), self-contradicting copy (aiclonevoicefree.com, coursebox.ai, codeagent-mobile.com, fluenta.space, postel.app, chartsignal.io, loova.ai, wysera.ai), unitless stats, no-product-shown, placeholder testimonials, catch-all personas, triple-slogan headings.

**Yomio is the cautionary item (web-real-04).** At roast time it had placeholder testimonials ("Sarah Doe", "Tali Tester") and is documented as slop in v2. Fetched today it shows real product screenshots, specific FAQ copy and no named testimonials — and its shopper count changed from "Join 10,000+" to "Join 5,000+". It is labeled real **only as fetched 2 Dec 2026**, at medium confidence, with the change recorded. Labels are dated, not permanent. Any consumer of this corpus must re-check a page before treating an old label as current.

### Repos — 5 items (all real)

Hallmark (65,031 stars, 349 commits), anti-slop (10,687 stars, 171 commits, 40 rules), Impeccable (120,850 stars, 4,228 commits, 62 deterministic detector rules), Taste Skill (124,604 stars, 328 commits, built from a study of 247 curated sites) and Humanizer (76,237 stars, 130 commits, 26 patterns from Wikipedia's "Signs of AI writing"). All five fetched live from GitHub in this pass. They are the real side for the design/code domain: public history, deterministic checks, before/after proof. Star and commit counts are as shown on the repo pages on 2 Dec 2026.

## What was excluded, and why

- **All 22 v1 live-crawl pages (slop-corpus.json).** Marker hits alone are not evidence. v1 markers fired on established real sites — fake-testimonials on wired.com and vercel.app, overused-fonts on google.com.hk, delve-emdash-copy on ntp.org and issuu.com. Labeling those pages "slop" on that basis would be false, so none of the 22 was carried over. The v1 pages were examined, not ignored; the examination is the reason for the exclusion.
- **The research report's "0 of the first 20 submissions in 2026 were valid" (curl).** It does not appear in the primary source fetched in this pass (Stenberg's blog, 26 Jan 2026), which states only that the confirmed rate fell below 5% in 2025. The claim may be true, but it is not verified here, so it is not in the corpus.
- **One failed fetch.** The live re-fetch of medicaloutline.com timed out (RECV_TIMEOUT) in this pass. The item is included only on the first-hand fetch already documented in slop-patterns-v2.json, flagged as `documented_exhibit` evidence, not as a fresh fetch.

## How this extends v1/v2 (no duplication)

- v1 (`slop-patterns.json`): 23 signatures distilled from 117 analysed examples. This corpus does not re-distill patterns; it labels pages.
- v2 (`slop-patterns-v2.json`): 9 signatures from 29 analysed sites. This corpus re-uses the v2 exhibit evidence (cited, not copied as new work) and adds first-hand fetches for 3 of those sites (graph-maker.ai, rankspot.ai, yomio.app) plus 3 new real pages (stripe.com, linear.app, notion.com) and 5 repos.
- The vuln-report domain is new: v1/v2 covered web/design slop only. The 14 vuln items are the first labeled items for SlopGate's core verifier use case (report in → verdict out).

## What remains

1. **Wire-in (completion agent's job, not this task's):** the corpus file is written for Slop Diagnosis to consume — each item has `id`, `domain`, `label`, `signals`, `confidence`, and `evidence` with verbatim quotes. No code was changed here.
2. **Re-check before demo:** yomio.app, backrun.co and rankspot.ai all changed between the v2 pass and this pass. Any demo that shows a labeled page should re-fetch it first; the corpus records the check date per item for exactly this.
3. **Growth, honestly:** 47 labeled items is a seed, not a training set. The next honest step is more first-hand fetches (the remaining 17 v2 sites were not re-fetched; the 22 v1 pages need real evidence, not marker counts), plus real labeled vuln reports — the aggregate items here teach the shape of the problem, but individual report text (a hallucinated report vs a confirmed one, with the cited function/commit checked) is what the verifier trains on. Do not inflate the count by splitting aggregates into fake individual reports.
4. **The Oct 2026 correction matters:** Stenberg's update (vuln-real-07) should be reflected in SlopGate's demo narrative and docs — the flood was a Jan–mid-2026 story; by Oct 2026 the intake was mostly accurate AI-assisted reports. A verifier that treats "AI involved" as slop will be wrong most of the time now.
