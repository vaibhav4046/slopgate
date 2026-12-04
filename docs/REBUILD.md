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
  - the slop score drops on all 12 fictional pages.
- `backend/tests/test_public_guards.py`: the endpoint refuses private URLs in public mode.
- `scripts/rebuild_bench.py` rebuilds the 12 fictional slop pages and every reachable real site in `docs/SLOP100-BEFORE.json`. It gates both versions in a real browser at 1440/768/390 px and writes `docs/REBUILD-RESULTS.json`. Rebuilt HTML of real sites stays local in `build/rebuild/` because it is their copy; only the measurements are published.

## Results (`docs/REBUILD-RESULTS.json`, 4 Dec 2026)

`python scripts/rebuild_bench.py 4 110`: 121 pages rebuilt and gated, 0 run errors.

| | pages | gate PASS before → after | gate errors before → after | gate warnings before → after |
|---|---|---|---|---|
| Fictional slop pages | 12 | 0 → 12 | 24 → 0 | 84 → 0 |
| Real slop sites | 109 | 53 → 108 | 78 → 1 | 388 → 0 |

- Median diagnose slop score (real sites): 15 → 3.
- No page scored worse after the rebuild, and no page went from PASS to FAIL.
- The one real failure is `page-crash` on openclawdir.com. That rule fires when fewer than 40 characters render. The rebuilt page has 1,743 visible characters and no scripts, and it passed 3 of 3 times when gated on its own. The failure only happens with 4 browsers running in parallel. The table keeps the measured result.
- 43 of 109 real rebuilds and all 12 fictional ones list `needs_human` items, mostly "no product screenshot on the page". The rebuild says so instead of faking one.
- The benchmark exposed real bugs, which were fixed before the measured run:
  - cookie keys, tracker ids, consent-template tokens and escaped SVG were kept as copy. A machine-text filter now drops them, with tests.
  - a grid track let an image overflow 390 px.
  - "Used by" headings survived. The rebuild now uses the gate's ledger patterns.
- A code review then found and fixed three more problems; the numbers above were measured after these fixes:
  - a quadratic regex on quote-heavy input (40 KB took 25 s; now 0.7 s live, with a test);
  - splitting on ":", which turned "Pro plan: unlimited projects" into a claim about the whole product;
  - an invented "What it does" heading.

## Limits

- The hosted endpoint fetches raw HTML; it does not run JavaScript. A page that builds itself in JS gives less to keep. The benchmark renders in a browser first.
- The 6 marks are simple geometry, so two products can share a shape. Colour and wordmark still differ.
- It rebuilds one page, not a whole site.
- The filters are patterns, not understanding. Some slop gets through: "Top 1 AI Web Builder" survived on one site. Clause splitting can also leave an odd fragment. Read the result before you ship it.
