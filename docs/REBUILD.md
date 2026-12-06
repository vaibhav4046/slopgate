# Slop to Product (rebuild)

`POST /api/v1/rebuild {url}` or `{html}` · page: `/rebuild` · code: `backend/slopgate/rebuild.py`

The rebuild takes a slop page and returns a cleaner page built only from what the original already says.

## What it does

1. **Keeps** concrete sentences: the h1, or failing that the meta description or first paragraph, plus the paragraphs and list items under each h2/h3, and real links.
2. **Drops** whatever the gate would flag. It reuses the gate's own patterns (`gate/checks.py`, `gate/ledger.py`), so the rebuild and the gate cannot disagree:
   - unsourced numbers and social proof ("10,000+ teams", "trusted by", "used by", "featured in");
   - unattributed testimonials;
   - superlatives ("the most intuitive", "all-in-one", "#1");
   - buzzword and banned phrases, and AI cadence ("not X, it's Y");
   - placeholder text and generic CTAs ("Get started", "Learn more");
   - dead links (`#`, `javascript:`, empty).

   Every drop is logged with its reason.
3. **Brands** the page with an original geometric SVG mark and wordmark, deterministic from the product name (`logo.svg`, `mark.svg`), plus a 1200×630 share card (`og.svg`). The font pair avoids the overused fonts the gate flags. The palette avoids violet and is checked for WCAG AA contrast.
4. **Fixes the basics:**
   - lang, viewport, title, meta description, og tags and favicon;
   - one h1;
   - no fixed widths, so the 390 px layout never scrolls sideways;
   - alt text on images.
5. **Reports honestly:**
   - before and after slop scores from the same diagnose engine;
   - `removed` (each item with a reason);
   - `fixed`;
   - `needs_human`: what it could not fill, such as no screenshot or no concrete description.

## What it never does

- It never writes new copy, numbers, quotes or customer logos.
- Every kept sentence is text from the source page, and `backend/tests/test_rebuild.py` checks that its words all come from the input.
- A page with nothing concrete left gets a short page and a `needs_human` list, not invented filler.

## Proof

- `backend/tests/test_rebuild.py`:
  - nothing invented;
  - no numbers that are not in the source;
  - no stub links;
  - valid, deterministic SVG;
  - the slop score drops on all 12 fictional pages;
  - clauses are kept verbatim: no trimmed endings, no changed casing, no split abbreviations.
- `backend/tests/test_public_guards.py`: the endpoint refuses private URLs in public mode.
- `scripts/rebuild_bench.py` rebuilds the 12 fictional slop pages and every reachable real site in `docs/SLOP100-BEFORE.json`. It gates both versions in a real browser at 1440/768/390 px and writes `docs/REBUILD-RESULTS.json`. Rebuilt HTML of real sites stays local in `build/rebuild/` because it is their copy; only the measurements are published.

## Results (`docs/REBUILD-RESULTS.json`, 4 Dec 2026, final gate rules)

`python scripts/rebuild_bench.py 3`: 122 pages (12 fictional, 110 real), all 122 rebuilt and gated, 0 run errors.
The earlier run under stricter v1 rules (52 -> 107 PASS of 108, errors 79 -> 1) is kept as
`docs/archive/REBUILD-RESULTS.v1-prior-rules.json`; the gate rules were relaxed since (see `docs/archive/REAL-VS-SLOP.md`), so the two are not comparable.

| | pages | gate PASS before -> after | gate errors before -> after | gate warnings before -> after |
|---|---|---|---|---|
| Real slop sites | 110 | 91 -> 109 | 21 -> 1 | 444 -> 3 |
| Fictional slop pages | 12 | 0 -> 0 | 12 -> 12 | 96 -> 0 |

- Real sites, before: 91 PASS, 18 FAIL, 1 INCONCLUSIVE (site-blocked). After: 109 PASS, 1 FAIL.
- Median diagnose slop score (real sites): 15 -> 3. Fictional pages: 22 -> 3.
- No page scored worse after the rebuild, and no page went from PASS to FAIL.
- A PASS is a statement that no checkable defect was found, not that the page is good: the same gate fails 17% of 30 respected product sites (`docs/CONTROL-RESULTS.json`).
- **The 12 fictional pages are all slop, so nothing concrete survives.** Each rebuild is the brand, an empty page and a `needs_human` list ("write what it does, for whom, in one sentence"). The gate fails each with `page-crash`, the rule for fewer than 40 visible characters. That is the correct answer: there is nothing true to publish yet. An earlier run showed 12 of 12 passing; that was a bug (see below), not a better result.
- The one real failure is openclawdir.com, and it is the correct answer. Re-checked alone three times: the site answers the headless browser with an error page (`http-error`, fewer than 40 visible characters; plain `curl` gets a 200), so the "before" page is already empty and the rebuild has nothing to keep. It returns the brand and a `needs_human` list, and the gate fails it with `page-crash`.
- 43 of 110 real rebuilds and all 12 fictional ones list `needs_human` items, mostly "no product screenshot on the page". The rebuild says so instead of faking one.

### Bugs found and fixed before this run

- **Two filters were dead.** The superlative and machine-text patterns held literal backspace bytes where `\b` was meant, so "the best", "#1" and `session_id_token` were kept as copy. An odd-input stress test found it. The earlier published numbers (109 sites, 53 → 108, fictional 0 → 12) were measured with those filters dead and are replaced by the table above.
- The rebuild edited text instead of only selecting it: "This tool is not for everyone" became "This tool is not.", "So far we support" became "Far we support", "iOS" became "IOS", "Dr. Smith's clinic" lost "Dr.", and `H<sub>2</sub>O` became "H 2 O". Clauses are now kept verbatim or dropped whole.
- Half of a fake testimonial and a marquee of repeated words ("Fast Secure Scalable Beautiful…") were published from the repo's own example pages.
- `lang="en"` was hardcoded and pages in scripts without spaces (Japanese) lost all body text. The source `lang` is kept and such text is counted by characters.
- Sections past the sixth vanished without a trace. They are now listed in `removed`.
- An image with no alt text got an invented "… screenshot" alt. It now gets the product name.
- Earlier: cookie keys and escaped SVG kept as copy, a grid track overflowing 390 px, "Used by" headings surviving, a quadratic regex on quote-heavy input, splitting on ":", and an invented "What it does" heading.

Each has a test in `backend/tests/test_rebuild.py`.

## Second batch: 60 fresh sites, recorded live (5 Dec 2026)

`python scripts/slop60.py 3 60`, results in `docs/SLOP60-RESULTS.json`, one line per finished site in `docs/SLOP60-LIVE.jsonl`.

- **Selection rule, no hand-picking:** rows of `backend/data/crawl-545-sites.csv` that rendered with HTTP 200, are in set `devpost-other`, are not among the 110 sites above, ordered by the legacy slop score, top 60.
- **Result:** 60 of 60 rebuilt and gated, 0 run errors. Gate PASS before 53, after 60. Gate errors 7 -> 0, warnings 225 -> 1. Median diagnose slop score 7 -> 3. No page went from PASS to FAIL.
- **Read it honestly:** 53 of the 60 already passed, so this batch is mostly sites with warnings, not broken ones. Seven FAILed before (mobile overflow, stub links, a broken image). The diagnose score rose on 2 sites (7 -> 12, 4 -> 7) while the gate verdict stayed PASS. 54 of 60 rebuilds list `needs_human` items (mostly "no product screenshot").
- **Live recording:** the run was recorded as one unbroken real-time take, 286 s of pipeline wall time, with a board that shows each site the moment its result is written (`scripts/live_board.py`, `scripts/record_live.py`). Nothing is sped up or cut. The recording stays local (`video/slop60/`, not committed); the animated stage on the hosted demo is a faster illustration and is labelled as such.
- A name here is a site that was gated, not a verdict on its authors.

## Limits

- The hosted endpoint fetches raw HTML; it does not run JavaScript. A page that builds itself in JS gives less to keep. The benchmark renders in a browser first.
- The 6 marks are simple geometry, so two products can share a shape. Colour and wordmark still differ.
- It rebuilds one page, not a whole site.
- The filters are patterns, not understanding. Some slop gets through: "Top 1 AI Web Builder" survived on one site. Adjacent inline elements with no space between them in the source are joined ("AcmeGlobex"). Read the result before you ship it.
