# Restyle in place

`slopgate.design.restyle.restyle_html(html, source_url=None, *, direction_key=None, variation=0, weights=None, style_params=None)`

Polira's page fixer has two modes. `rebuild_html` lays the page out again from scratch. `restyle_html` keeps the page as it is: the same DOM, sections,
buttons, links, forms, inline SVG and mockups, in the same order. It changes the look and fixes what the design
linter flags. It returns the same keys as `rebuild_html`, plus `mode: "restyle"` and `layout: "original"`.

## What it does

1. **Removes claims that have no source, and nothing else.**
   - It removes unattributed testimonials, made-up counts and ratings, and "trusted by" logo rows.
   - It also removes product superlatives: a whole sentence when the block has other sentences, or just the hype
     word (`all-in-one`, `seamlessly`).
   - Detection reuses `design.content` and `gate.ledger.TRUST`.
   - It keeps the brand, prices, hours, places, plan limits, step text and form labels.
   - Each removal is listed in `removed` with its reason.
2. **Never invents words.** Every word in the output is from the source. The skip link's fixed label
   (`CHROME_TEXT`) is the one exception. The meta description is built from the page's own sentences.
3. **Re-themes the page.** `variation` picks how far the look moves.
   - **Variation 0 keeps your colours** (direction `{key: "own", label: "Your colours"}`).
     - The page keeps its hues and its light or dark ground. A colour changes only when it fails AA contrast, and
       then only its lightness and chroma.
     - Fonts on lint's overused list, or a bare default stack, are swapped for a face of the same kind (serif,
       sans or mono) and role (display or body). The faces come from a curated list in `restyle_own.py` that is
       not on the overused list. Fonts that are not overused are kept.
     - If the page uses more than two families, the extras are set in the display or body face.
     - Sizes, radii and shadows stay as they are, unless lint flags the type scale or a glow.
   - **Variation 1 and up re-theme fully, closest direction first.**
     - Each direction is scored against the page:
       - 4 points if the light or dark ground matches;
       - 2 if the accent is warm (hue under 110 or from 330) or cool on both;
       - 1 if the display face is the same kind;
       - up to 0.5 for how near the accent hues are.
     - The bandit's ratings are mixed in as `learn.py` uses them: `2 * (posterior mean - 0.5)` per direction.
     - Variation 1 is the top-ranked direction, variation 2 the next, and so on. No direction repeats until all
       have been used, and then the cycle starts again at "own".
     - `style_params` or `direction_key` still pin a direction exactly. `direction_key="own"` pins variation 0.
   - In a full re-theme:
     - The page's own CSS is rewritten (`restyle_css.py`).
     - Font families and Google Fonts links are swapped by role: display, body, mono.
     - Colours are remapped in OKLCH. Each colour keeps its place between the page's ink and background, so the
       contrast order survives, and a light page turns dark for a dark direction.
     - The most-used hue becomes the accent and the second becomes accent 2.
     - Font sizes snap to the direction's type scale (large sizes round down). Radii map to its tokens.
   - **The hero headline is fitted** (`restyle_fit.py`), in every variation.
     - The h1 wraps to at most four lines at 390px and at 1440px. At 1440 it aims for three lines when that keeps
       at least three quarters of the size.
     - The buttons under it stay in the first 1440x900 screen.
     - Nothing is measured in a browser. The box width comes from the CSS lint sees: widths, max-widths,
       `min()`/`clamp()`/`calc()`, padding, grid tracks and flex shares. Glyph widths are averages measured in
       Chromium for each curated face, plus a 10% margin. Lines come from a greedy word wrap.
     - The cap is one `clamp()`, so the size still scales between the two widths. It keeps clear of lint's
       type-scale near-duplicates and of the focal-point floor (2.5x the body size).
4. **Fixes what lint flags.**
   - Lint runs on the restyled page. Each failed rule maps to a class, and each class to one rule in a single
     `<style id="slopgate-restyle">` (`restyle_fix.py`).
   - Fixes:
     - 16px body text, 44px tap targets, a line measure of at most 70ch;
     - focus-visible styles, plus reduced-motion and forced-colours blocks;
     - a stagger for the hero entrance;
     - toned-down eyebrow labels;
     - identical cards varied by emphasis.
   - WCAG AA is enforced on the colour pairs the page actually uses: the nearest lightness that passes on every
     background. If no single text colour reads on every stop of a gradient button, the button gets a solid fill.
   - DOM edits are minimal:
     - `lang`, viewport and meta tags;
     - `main`, `header` and `footer` landmarks plus a skip link;
     - heading levels;
     - emoji icons become drawn SVG icons.
5. **Never hides content.**
   - Nothing starts at opacity 0.
   - Reveal-on-scroll effects (an opacity-0 rule plus a `.in`/`.visible` companion, an IntersectionObserver or an
     animation) are pinned visible.
   - Opacity-0 start frames are dropped from keyframes.
   - The entrance and scroll animations move content (`translate`) and never fade it.
   - `<script>` tags are kept as they were. The page works with `script-src 'none'`.
6. **Reports.** `fixed` lists the changes in plain lines. `needs_human` lists questions only the owner can answer:
   dead `#` links, removed claims, generic copy, missing alt text, a missing screenshot, and exporting the og image.

## What it will not do

- It does not rewrite copy. Buzzwords stay, and `needs_human` flags them.
- It does not invent link targets. `href="#"` stays, and `needs_human` flags it.
- It does not re-lay out the page. The one exception: a centred hero over two buttons is left-aligned on the
  page's own container edge, because lint asks for that.

## Known limits

- Every variation drops the page's own `prefers-color-scheme: dark` block. Contrast is fixed for one scheme, and
  the report says so.
- Variation 0 keeps a generated-looking palette (for example violet on near-black). Lint may still flag
  `ai-palette`, and `needs_human` then suggests variation 1.
- Accent 2 comes from the direction. In bento it is green, so a warm page's second accent turns green there.
- The headline fit is an estimate. It leaves 48px free below the buttons to absorb the layout error, but a hero
  with a tall image or form above the h1 can still push the buttons lower.
- Dead links and buzzwords are copy and URL issues. Polira reports them and leaves them alone.

## Files

- `restyle.py`: entry point, claims, text edits, landmarks, report.
- `restyle_own.py`: variation 0 (palette, curated fonts) and the closeness ranking for variations 1 and up.
- `restyle_css.py`: CSS rewrite.
- `restyle_fix.py`: lint-driven overrides and the contrast loop.
- `restyle_fit.py`: hero headline fit.
- `restyle_dom.py`: offset-based HTML edits. Element N matches `lint.Doc` node N.
- Tests: `backend/tests/test_restyle.py`.
