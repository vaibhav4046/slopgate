# Design engine

`backend/slopgate/design/` turns a messy page into a responsive, accessible, finished page that looks different each
time. `rebuild_html()` in `backend/slopgate/rebuild.py` is the entry point. This document says what it does, what it
refuses to do, and where it is weak.

```python
rebuild_html(html, source_url=None, *, direction_key=None, variation=0, weights=None, style_params=None) -> dict
```

It returns `name, layout, direction, html, assets, kept, removed, fixed, needs_human, before, after, design,
variation, sections, style_params`. `design` is `{before|after: {score, failed: [{id, message, fix}]}, rules_total}`.
`style_params` goes out with every build and can be passed back in to pin the look (palette hue and type pair) across
sites. The output is one self-contained HTML file: no network at render time, no JavaScript for content, no web font
required (every font has an offline system fallback; the Google Fonts link is an enhancement only).

## What it will not do

1. **Never invent copy.** Every word on the page comes from the source page or from this fixed whitelist, which the
   tests enforce word by word:
   - `Skip to content` (skip link), `Primary` and `Footer` (landmark labels);
   - `Who it is for`, the label above an audience sentence that the source itself states;
   - `What we still need from you` and its fixed sentences, shown only when the source is too thin to build a page
     (see "Thin sources").
2. **No fake stats, logos, testimonials, prices or ratings.** Numbers on the page are numbers in the source.
3. **No network, no JS for content, `prefers-reduced-motion` respected.** With `reduce`, nothing moves.
4. **Brand marks only when the page names the brand.** `brands.json` is a 250-brand subset of simple-icons 16.39.0
   (icon data CC0 1.0; names and logos remain trademarks of their owners and are used only to identify a product the
   page itself names). Matching is exact, case-sensitive, on word boundaries, never after "unlike / vs / alternative to".

## Pipeline

`extract` (content.py) -> `_plan` (render.py) -> direction + palette (directions.py, color.py) -> `render` ->
`lint` (lint.py + rules_extra.py). Each step is a pure function of its inputs plus a seed derived from the brand name,
so the same input and `variation` always give the same page.

## Content retention

Before this layer existed, a rebuilt page kept about 7 words of a 70-word source. The rule now is: **keep every
sentence that says what the product does, who it is for, a feature, a step or a limit, rewritten plainer if needed;
remove only claims, superlatives, fake numbers, testimonials and fake logos.**

- **Claim surgery is deletion only.** A sentence with hype in it is not thrown away; the hype is cut out and what is
  left must still be a sentence of at least 3 words (a trailing hype phrase is cut back to a clean boundary). Filler
  tails ("and more"), hype modifiers ("seamlessly", "all-in-one", ...) and generic CTAs are deleted. If the hype
  sentence says "empowers X to ...", the audience phrase X is kept for the "Who it is for" row. Every kept word is
  still a word from the source; each rewrite is listed in `kept.rewritten` and each deletion in `removed` with a reason.
- **Facts bypass the stat and "too short" filters.** Money (`$9`, `€5`), `free`, `per <unit>`, `up to N`, times and
  hours, units, "no X" policies ("No subscription"), places and small counts (under 100) are kept however short,
  because a price or a limit is exactly what a visitor came for. Social proof is still dropped: `+`, `%`, `k`, `m`, `x`
  multipliers, stars, "N average rating", uptime, "trusted / loved / used by", "our customers", and rows of logo names.
- **The brand name is never dropped.** It is chosen from the title, `og:site_name`, the header brand and the
  copyright line, and reused as the product name on the page.
- **Mock UI is skipped, not turned into cards.** An element is treated as an illustration when it is `aria-hidden` or
  its `aria-label` says example, demo, mock, sample or illustration. Counters ("01") and fake read-outs ("0.0 km
  0 min") are dropped; short step labels and headings are kept whenever their section survives.
- **Buttons stay buttons.** Elements with btn/button/cta classes are removed from the text stream and come back as
  real buttons; in-page anchors are rewritten to `#sec-N` and each section carries `id="sec-N"`, so a button points at
  the section it meant. Nav links stay a nav and are never turned into cards. Links already shown in the nav or as
  buttons are left out of the footer.
- **Structure survives.** Section titles, kickers, group heads and a leading `<strong>` per item (used as the item
  heading) are kept; ordered lists become a connected flow. At most 8 sections are drawn (the rest are listed in
  `removed` as "section left out").

### Thin sources

When fewer than 4 statements survive (`THIN_BELOW` in `content.py`), padding would mean inventing text, so the page
keeps a small honest structure instead: the headline (the first surviving action clause), the one-line description,
whatever features or steps the source has, a `Who it is for` row if the source states an audience, and a closing
block titled `What we still need from you` that lists, from a fixed set of sentences, which content-related pieces the
source did not provide (name, headline, sections, product visual, links). Such pages are intentionally short, and
they fall outside the taste model's domain (it needs 80+ words), which is reported honestly as `in_domain: false`.

## Directions

Seven deliberately different finished design systems, written in OKLCH, fitted to WCAG AA on every background they
are used on, fluid type (modular scale per direction), a 4px spacing scale, and a per-direction hero, header, frame
and generative art. Two of them never look alike, and none of them trips Polira's own gate (no overused font, no
violet gradient, no glow, no cream-paper default, no italic-serif hero, no eyebrow chips, no 01/02/03 labels).

| key | label | mood | display / body | accent hue | motion personality | hero recipes | art |
|---|---|---|---|---|---|---|---|
| `folio` | Folio | editorial, quiet, long-form | Newsreader / Source Sans 3 | 25 | editorial rise (0.7s) | stack, split | arcs |
| `grid` | Grid | Swiss, rigorous, high-contrast | Familjen Grotesk / Public Sans | 28 | crisp wipe (0.45s) | poster, stack | tiles |
| `graphite` | Graphite | calm, dark, product-focused | Instrument Serif / Hanken Grotesk | 78 | soft focus (0.7s) | split, stack | contours |
| `softmono` | Soft Mono | technical, friendly, precise | IBM Plex Mono / IBM Plex Sans | 170 | gentle fade (0.5s) | stack, split | dots |
| `bento` | Bento | friendly, tiled, tactile | Bricolage Grotesque / Figtree | 35 | tile pop (0.6s) | tile, tile | blocks |
| `plate` | Plate | loud, honest, brutalist-lite | Archivo / Literata | 245 | hard slide (0.45s) | split, poster | plates |
| `atlas` | Atlas | committed, deep green, cartographic | Young Serif / Albert Sans | 125 | slow lens (0.7s) | poster, split | topo |

Per build, `resolve_style` shifts the accent hue within +-18 degrees of the direction's own (kept out of the violet
band) and `style_params` can pin the hue and the display/body pair.

### Choosing one: a bandit, not training

`pick_direction(name, weights, variation, rng_seed)` is Thompson sampling over the seven directions. Feedback per
direction is `(n, sum)` of 1-5 ratings; `p = (mean - 1) / 4`; the posterior is `Beta(1 + n*p, 1 + n*(1 - p))` (uniform
with no feedback). One draw per arm, highest wins, with a 15 percent chance (`EPSILON`) of a uniform pick so an arm
with one unlucky rating is never starved. A re-roll (`variation`) excludes the last `K - 1` picks, so it never repeats
and cycles through all seven. The stream is seeded by `sha256(rng_seed | name | step)`: the result is a pure function
of its inputs. Nothing here is a trained model.

### Hero and section recipes

Heroes: `stack` (headline over the lead, art beneath), `split` (copy and art side by side), `poster` (oversized
headline on the ground colour), `tile` (copy plus ornament, the real picture full width underneath). Each direction
lists two, and the build seed picks one. Sections: `statement` (a single short sentence set large), `columns`,
`index`, `rules`, `bento` and `flow` (ordered steps drawn as numbered nodes joined by connectors; the numbers are CSS
counters, not text). The recipe follows the content: few short items get columns, many short ones an index, long
ones rules, an ordered list a flow.

## Modern web platform, with fallbacks

Every modern feature sits behind `@supports` or on top of a plain declaration, so an older browser gets the same page
without the polish: `color-mix()` washes, `subgrid` rows, `:has()` spacing, scroll-driven reveal
(`animation-timeline: view()`), view transitions, `@starting-style` and `transition-behavior: allow-discrete`.
Mobile first, logical properties, `text-wrap: balance` on headings and `pretty` on prose, `min()`/`clamp()` fluid type.

**Scroll reveal never hides content from a static capture.** The reveal animates with `animation-fill-mode: forwards`, not `both`. With `both`, every section below the fold sits at `opacity: 0` until the page is scrolled, so a full-page screenshot, a print or a link preview shows an empty page; with `forwards` the section is in its normal state until it nears the viewport and then fades in. (Found by viewing the first default-motion screenshot: everything under the hero was blank.)

`content-visibility: auto` is **deliberately not used**. It is the web.dev advice for long pages, but a section it skips
stays an empty placeholder in a full-page screenshot or a link preview until it is scrolled near, which made the proof
screenshots show blank bands (found while viewing them). These pages are a few thousand pixels tall, so it saves
nothing; the `content-visibility` lint rule only applies from 12 sections up.

**Motion contract:** motion is limited to `transform`, `opacity`, `clip-path` (and `stroke-dashoffset` for the art
draw-on); everything is declared inside `@media (prefers-reduced-motion: no-preference)`, and under `reduce` a single
rule sets `animation: none` and `transition: none`. There is no JavaScript.

## Lint: 70 rules

`design/lint.py` (47 rules) and `design/rules_extra.py` (23 rules: modern platform with fallbacks,
CSS-only motion craft, visual perception) parse the HTML and CSS themselves (no browser), resolve inherited and
cascaded values, and report only what they can prove from declared CSS. Every rule has an id, a weight, a message,
a `fix` that is meant to be pasted as is (a property and value or a snippet, not advice), and a public source (MDN,
web.dev, WCAG 2.2, the Laws of UX collection, Nielsen Norman Group articles, the original psychology papers). The
rules are the author's distillation of that public guidance; no model was trained on any of it. The perception rules
are estimates from declared CSS: there is no layout engine here, so "one dominant element" or "left edges" are proxied
by declared sizes and widths.

`design.lint.lint_html(html)` runs the same rules on any page, so the rebuild and a restyle are judged by one linter.

| # | id | weight | what it checks | exact fix (copy-paste) | public source |
|---|---|---|---|---|---|
| 1 | `lang-attr` | 3 | <html> has no lang attribute. | `<html lang="en"> (use the page language code, for example lang="ja" for Japanese).` | WCAG 3.1.1 |
| 2 | `viewport-meta` | 4 | No responsive viewport meta, or zoom is disabled. | `<meta name="viewport" content="width=device-width,initial-scale=1"> inside <head>; delete user-scalable=no and maximum-scale=1.` | WCAG 1.4.4 / Impeccable adapt |
| 3 | `page-title` | 3 | Empty or missing <title>. | `<title>ProductName: what it does</title> inside <head>, with the real product name and a one-line description.` | WCAG 2.4.2 |
| 4 | `meta-description` | 2 | No meta description. | `<meta name="description" content="One sentence: what it does and for whom."> inside <head>, with real words.` | Polira gate/checks.py |
| 5 | `single-h1` | 5 | The page does not have exactly one <h1>. | `Keep exactly one <h1> (the product statement) and change every other <h1> to <h2>.` | WCAG 1.3.1 / gate missing-h1 |
| 6 | `heading-order` | 3 | Heading levels skip (for example h1 then h3). | `Change a heading that skips a level to the next level down: an <h3> straight after the <h1> becomes <h2>.` | WCAG 1.3.1 / Impeccable skipped-heading |
| 7 | `landmarks` | 4 | Missing page landmarks (one <main>, a <header> and a <footer>). | `<body><header>...</header><main id="main">...</main><footer>...</footer></body> (one of each, as direct children of body).` | WCAG 1.3.1 / 2.4.1 |
| 8 | `skip-link` | 2 | No skip-to-content link as the first focusable element. | `<a class="skip" href="#main">Skip to content</a> as the first child of <body>, plus .skip{position:absolute;top:-6rem}.skip:focus{top:1rem} and <main id="main">.` | WCAG 2.4.1 |
| 9 | `nav-labels` | 1 | More than one <nav> without distinguishing labels. | `<nav aria-label="Primary"> for the header menu and <nav aria-label="Footer"> for the footer menu.` | WCAG 2.4.1 / ARIA APG |
| 10 | `img-alt` | 5 | Images without alt text (or with a filename as alt). | `<img src="..." alt="a short phrase saying what the picture shows"> (use alt="" only for pure decoration; never a file name).` | WCAG 1.1.1 |
| 11 | `img-dimensions` | 3 | Images reserve no space, so the page jumps as they load. | `<img src="..." width="1200" height="800"> with the real pixel size, and img{max-width:100%;height:auto}.` | Core Web Vitals CLS / ui-ux-pro-max |
| 12 | `link-purpose` | 3 | Links with no accessible name or a vague one ("click here"). | `<a href="/docs/setup">Read the setup guide</a>: name the destination or action; delete "click here" and "read more".` | WCAG 2.4.4 / Impeccable |
| 13 | `real-links` | 4 | Links that go nowhere (href="#", empty or javascript:). | `<a href="https://real.example/path">Label</a> with the real URL, or <button type="button">Label</button> for an action; delete href="#".` | Polira gate stub-link |
| 14 | `form-labels` | 3 | Form controls or buttons without an accessible name. | `<label for="email">Email</label><input id="email" name="email" type="email"> and <button type="submit">Send</button>.` | WCAG 1.3.1 / 4.1.2 |
| 15 | `contrast-aa` | 8 | Text that fails WCAG AA contrast (4.5:1, or 3:1 for large text). | `Set the failing text to a colour with at least 4.5:1 against its background, for example color:#1f2937 on a white background, or color:#ffffff on background:#1f2937.` | WCAG 1.4.3 / Impeccable low-contrast |
| 16 | `ai-palette` | 4 | Violet/purple gradient: the most recognisable generated-page palette. | `Delete the violet/purple linear-gradient and use one solid accent: background:#b3261e; (one hue, no gradient stops in violet).` | Impeccable ai-color-palette / gate |
| 17 | `gradient-text` | 3 | Gradient-filled text. | `Delete background-clip:text and -webkit-text-fill-color:transparent from the heading and set color:#111827;` | Impeccable gradient-text |
| 18 | `side-stripe` | 3 | Thick coloured side border on a rounded card or callout. | `Delete border-left:4px solid ... on the card and use border:1px solid #e5e7eb; instead.` | Impeccable side-tab |
| 19 | `glow-shadow` | 3 | Coloured glow shadows (blurred, saturated, offset-free). | `Replace the coloured glow with box-shadow:0 1px 2px rgba(0,0,0,.12); (or box-shadow:none).` | Impeccable dark-glow / gate glowShadows |
| 20 | `body-size` | 4 | Body text is smaller than 16px. | `body{font-size:1rem;} and make sure no p, li or td is set below 1rem.` | WCAG 1.4.4 / ui-ux-pro-max |
| 21 | `min-text-size` | 3 | Text smaller than 12px. | `Set every text size to at least font-size:.75rem; (12px) and body copy to 1rem.` | Impeccable tiny-text / ui-ux-pro-max |
| 22 | `line-length` | 4 | Paragraphs run past about 75 characters per line. | `p{max-width:65ch;}` | Impeccable line-length |
| 23 | `line-height` | 3 | Body line-height under 1.4. | `body{line-height:1.6;}` | WCAG 1.4.12 / ui-ux-pro-max |
| 24 | `type-hierarchy` | 4 | Headline is not clearly larger than body text (less than 2.2x). | `h1{font-size:clamp(2.75rem,1rem + 6vw,6rem);line-height:1.05;} body{font-size:1rem;}` | Impeccable flat-type-hierarchy / gate |
| 25 | `type-scale` | 4 | Font sizes are unsystematic: too many, or near-duplicates (15px next to 16px). | `:root{--step-0:1rem;--step-1:1.25rem;--step-2:1.563rem;--step-3:1.953rem;--step-4:2.441rem;--step-5:3.052rem;} and use only font-size:var(--step-N).` | Impeccable flat-type-hierarchy / ui-ux-pro-max |
| 26 | `spacing-scale` | 4 | Spacing values are off a 4px grid. | `:root{--s-1:.25rem;--s-2:.5rem;--s-3:.75rem;--s-4:1rem;--s-5:1.5rem;--s-6:2rem;--s-7:3rem;--s-8:4rem;} and use only these values in margin, padding and gap.` | ui-ux-pro-max (4/8dp rhythm) / Impeccable layout |
| 27 | `font-count` | 3 | More than two font families. | `Keep two font-family declarations: --f-display for h1-h3 and --f-body for everything else; delete the others.` | Impeccable typeset (cap on families) |
| 28 | `overused-font` | 4 | Uses a font that generated pages default to (Inter, Roboto, Poppins, Space Grotesk...). | `Replace the font with another: h1,h2{font-family:"Newsreader",Georgia,serif} body{font-family:"Source Sans 3",ui-sans-serif,sans-serif}.` | Impeccable overused-font / gate overused-font |
| 29 | `default-font-stack` | 3 | Only browser-default fonts: no typographic decision was made. | `body{font-family:"Source Sans 3",ui-sans-serif,"Helvetica Neue",sans-serif} and add <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Sans+3&display=swap">.` | gate default-font-stack |
| 30 | `font-fallback` | 2 | A font stack does not end in a generic family. | `End every font-family list with a generic family: font-family:"Newsreader",Georgia,serif;` | web.dev font best practices |
| 31 | `font-display` | 2 | Web fonts load without font-display: swap (invisible text while loading). | `Add &display=swap to the Google Fonts URL, or font-display:swap; inside every @font-face.` | web.dev font-display |
| 32 | `hero-size` | 2 | Headline is oversized (over 96px) or its letters are crushed together. | `h1{font-size:min(5rem,12vw);letter-spacing:-0.02em;}` | Impeccable oversized-h1 / extreme-negative-tracking |
| 33 | `heading-balance` | 1 | Headings are not balanced (ragged last lines). | `h1,h2,h3{text-wrap:balance;}` | Impeccable typeset |
| 34 | `body-text-style` | 2 | Justified or all-caps body text. | `p{text-align:start;text-transform:none;}` | Impeccable justified-text / all-caps-body |
| 35 | `tap-targets` | 4 | Buttons and navigation links shorter than 44px. | `.btn,nav a,button{min-height:2.75rem;padding-inline:1rem;} (replace .btn with your button class).` | WCAG 2.5.8 / Apple HIG / ui-ux-pro-max (44x44) |
| 36 | `focus-visible` | 5 | No visible keyboard focus style (or outlines are removed). | `:focus-visible{outline:3px solid #b3261e;outline-offset:3px;} and delete every outline:none.` | WCAG 2.4.7 / ui-ux-pro-max |
| 37 | `reduced-motion` | 4 | Animations ignore prefers-reduced-motion. | `@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}` | WCAG 2.3.3 / Impeccable animate |
| 38 | `no-fixed-widths` | 4 | Fixed pixel widths wider than a phone (sideways scroll). | `Replace width:960px with width:100%;max-width:60rem; (and min-width:600px with min-width:0).` | WCAG 1.4.10 reflow / gate mobile-overflow |
| 39 | `identical-cards` | 3 | Three or more identical rounded cards in a row (the generated feature-grid). | `Make the first card larger: li:first-child{grid-column:span 2;font-size:1.5rem}; style the rest as a ruled list: li{border-top:1px solid #ddd;padding-block:1rem;border-radius:0;box-shadow:none}.` | Impeccable identical card grids / gate identicalCardGrids |
| 40 | `hero-eyebrow` | 2 | Tiny uppercase label or pill above the headline. | `Delete the small uppercase label or pill element that sits directly above the <h1>.` | Impeccable hero-eyebrow-chip / gate |
| 41 | `centered-two-cta` | 2 | Centred hero with exactly two call-to-action buttons. | `.hero{text-align:start} .actions{justify-content:flex-start} (or keep a single primary button).` | gate centered-two-cta-hero |
| 42 | `infinite-motion` | 2 | More than one endless animation, or an endless one that moves anything but transform/opacity. | `Keep at most one ambient loop, on one decorative element, transform only: `animation: drift 30s ease-in-out infinite alternate` with `@keyframes drift{to{transform:translate3d(1%,-1%,0)}}`. Delete every other `infinite`; animate e...` | Impeccable marquee / pulsing-dot / gate; coordinator brief: one ambient loop on screen |
| 43 | `bounce-easing` | 2 | Bounce or elastic easing. | `transition-timing-function:cubic-bezier(.16,1,.3,1); (delete every bounce, elastic or spring easing).` | Impeccable bounce-easing |
| 44 | `layout-animation` | 2 | Animating layout properties (width, height, margin, top, left, or transition: all). | `Replace transition:all .3s with transition:transform .2s cubic-bezier(.16,1,.3,1),opacity .2s; and move with transform:translate3d(0,-2px,0).` | Impeccable layout-transition / ui-ux-pro-max |
| 45 | `placeholder-copy` | 3 | Placeholder or unfinished copy (lorem ipsum, John Doe, TODO). | `Delete every element whose text contains `lorem ipsum`, `John Doe` or `TODO` (for example <p>Lorem ipsum...</p>), or replace its text with the real sentence.` | Polira gate placeholder-text |
| 46 | `buzzwords` | 3 | Generic marketing phrases (seamless, supercharge, empower...). | `Rewrite each flagged phrase as <verb> <object>: for example 'Matches bank lines to invoices'; delete the buzzword.` | Impeccable marketing-buzzword / gate |
| 47 | `emoji-icons` | 2 | Emoji used as icons or bullets. | `Delete the emoji bullets; use <svg aria-hidden="true">...</svg> icons or ul{list-style:disc}.` | gate / slop.py emoji-bullets |
| 48 | `fallback-supports` | 4 | A modern-only feature (scroll-driven animation, view transitions, @starting-style, subgrid, :has()) is not behind @supports. | `Wrap it: `@supports (animation-timeline: view()) { ... }` (use `@supports selector(:has(a))` for :has, `@supports (grid-template-rows: subgrid)` for subgrid, `@supports (view-transition-name: none)` for view transitions) and keep ...` | MDN: @supports / feature queries; web.dev progressive enhancement |
| 49 | `fallback-color` | 3 | color-mix() or light-dark() is used with no plain colour declared before it. | `Declare the plain colour first, then the modern one: `background: #f4f1ea; background: color-mix(in oklch, var(--accent) 12%, var(--bg));` (for custom properties, define the plain value on :root and override it inside `@supports (...` | MDN: color-mix(), light-dark(); CSS Color Level 5 |
| 50 | `fallback-container` | 3 | A @container rule has no plain base rule for the same selector. | `Give the selector a normal rule outside @container and let @container only enlarge it: `.card p { font-size: 1rem; } @container (min-width: 26rem) { .card p { font-size: 1.25rem; } }` and set `container-type: inline-size` on the c...` | MDN: CSS container queries; web.dev container queries |
| 51 | `logical-props` | 2 | Physical left/right spacing (margin-left, padding-right, border-left...) instead of logical properties. | `Replace margin-left/right with margin-inline-start/end, padding-left/right with padding-inline-start/end, border-left/right with border-inline-start/end (or use the shorthand `margin-inline`, `padding-inline`), and text-align:left...` | MDN: CSS logical properties; W3C CSS Logical Properties Level 1 |
| 52 | `text-wrap-pretty` | 1 | Body paragraphs are not set with text-wrap: pretty (orphans and ragged last lines). | `Add `p, li { text-wrap: pretty; }` (headings keep `text-wrap: balance`).` | MDN: text-wrap; Chrome for Developers: text-wrap: pretty |
| 53 | `content-visibility` | 2 | A very long page (12+ sections) renders every section up front. | `Add `main > section { content-visibility: auto; contain-intrinsic-size: auto 28rem; }` so off-screen sections are skipped until needed.` | web.dev: content-visibility |
| 54 | `contrast-forced-colors` | 2 | No support for high-contrast preferences (prefers-contrast, forced-colors). | `Add `@media (prefers-contrast: more) { :root { --line: currentColor; } a { text-decoration-thickness: .14em; } } @media (forced-colors: active) { .btn { border: 2px solid ButtonText; } }` (replace .btn with your button class).` | WCAG 1.4.11 / 1.4.6; MDN: prefers-contrast, forced-colors |
| 55 | `motion-duration` | 3 | Transitions or animations outside 150-700 ms. | `Set every transition/animation duration between 150ms and 700ms, e.g. `transition: transform 200ms cubic-bezier(.16,1,.3,1);` (ambient loops with `infinite` and scroll-driven animations are exempt).` | NN/g animation duration guidance (about 100-500 ms for UI, widened to 700 ms for long ease-out entrances); Material motion |
| 56 | `keyframes-compositor` | 3 | @keyframes animate properties that cost layout or paint (not transform, opacity, clip-path, filter). | `Rewrite the keyframes to change only `transform` (translate3d/scale), `opacity`, `clip-path` or `filter`; replace top/left/width/height/margin/color/box-shadow steps with transform.` | web.dev: high-performance CSS animations; Impeccable layout-transition |
| 57 | `hero-stagger` | 2 | The hero appears all at once: no staggered entrance. | `Give each hero child its own step, `style="--i:0"`, `style="--i:1"`... and add `.rv { animation: rise 600ms cubic-bezier(.16,1,.3,1) both; animation-delay: calc(var(--i, 0) * 70ms); } @keyframes rise { from { opacity: 0; transform...` | Material Design: choreography and stagger; Disney, The Illusion of Life (follow-through and overlap) |
| 58 | `scroll-reveal` | 2 | Sections have no scroll-driven reveal. | `Add `@media (prefers-reduced-motion: no-preference) { @supports (animation-timeline: view()) { main section > * { animation: rise linear forwards; animation-timeline: view(); animation-range: entry 0% entry 40%; } } }` with `@keyf...` | MDN: CSS scroll-driven animations (animation-timeline: view()) |
| 59 | `interaction-states` | 3 | Buttons lack designed hover, active or focus states. | `Add `.btn:hover { transform: translateY(-1px); } .btn:active { transform: translateY(1px) scale(.98); } .btn:focus-visible { outline: 3px solid currentColor; outline-offset: 4px; }` (replace .btn with your button class).` | WCAG 2.4.7; Nielsen heuristic 1 (visibility of system status); Apple HIG feedback |
| 60 | `gestalt-proximity` | 3 | Spacing inside a group is as large as the spacing between groups, so items do not read as grouped. | `Make the gap between items smaller than the section padding: item gap `gap: 1.5rem` (24px) inside, section `padding-block: clamp(4rem, 7vw, 8rem)` between.` | Gestalt law of proximity (Wertheimer 1923); NN/g Gestalt principles |
| 61 | `focal-point` | 3 | No single dominant element: the h1 is under 2.5x body size, or another text block rivals it. | `Set `h1 { font-size: clamp(2.75rem, 1rem + 6vw, 6rem); line-height: 1.05; }` and keep body at `font-size: 1rem`; no other text above 85% of the h1 size.` | NN/g visual hierarchy and focal point; Refactoring UI (hierarchy through size) |
| 62 | `fluency-leading` | 2 | Line-height does not follow type size: large headings too loose, body copy too tight or too loose. | `Headings 28px and up: `line-height: 1.1`; body copy: `line-height: 1.6` (keep between 1.45 and 1.8).` | Processing fluency (Reber and Schwarz 1999); Bringhurst, Elements of Typographic Style; WCAG 1.4.12 |
| 63 | `measure-range` | 3 | Paragraph measure is narrower than 45 characters per line. | `Set `p { max-width: 65ch; }` (anything from 45ch to 75ch is comfortable).` | Processing fluency; Bringhurst 45-75 characters; Baymard line-length study |
| 64 | `von-restorff` | 3 | More than one accent colour is used for buttons, so no single action stands out. | `Use one chromatic fill for the primary action (`background: var(--accent)`) and make every other button ghost (`background: transparent; border: 1px solid currentColor`).` | Von Restorff isolation effect (1933); Laws of UX |
| 65 | `hicks-law` | 3 | More than two actions compete in the hero. | `Delete every <a> and <button> in the hero <section> except two: <a class="btn btn--primary" href="..."> and <a class="btn btn--ghost" href="...">; move the others into <nav aria-label="Primary"> in the header.` | Hick's law (Hick 1952, Hyman 1953); Laws of UX |
| 66 | `fitts-primary` | 3 | The primary action is smaller than 44px, or smaller than a secondary action. | `Give the primary button `min-height: 2.75rem; padding-inline: 1.5rem; font-size: 1rem;` and put it first in the hero; secondary buttons must not be larger.` | Fitts's law (Fitts 1954); WCAG 2.5.8; Laws of UX |
| 67 | `palette-proportion` | 2 | Too many accent hue families for a 60-30-10 palette (one dominant ground, a secondary surface, a small accent). | `On :root keep one ground (--bg), one secondary surface (--bg2) and at most two accent hues (--accent, --accent2); alias every other chromatic variable to one of them, e.g. --tint3: var(--bg2);` | 60-30-10 rule (interior-design folk rule used in UI guides; no formal study), checked as hue families |
| 68 | `section-rhythm` | 2 | Section spacing has no rhythm: more than two different vertical paddings. | `Give every `section` the same `padding-block: clamp(4rem, 7vw, 8rem)` (the hero may differ).` | Swiss grid and baseline rhythm (Müller-Brockmann); Material 8dp grid |
| 69 | `hero-whitespace` | 2 | The hero is cramped: little room above the headline or below the hero. | `Give the hero `padding-block: clamp(3rem, 6vw, 6rem) clamp(4rem, 7vw, 8rem);`.` | Whitespace and breathing room (Lidwell et al., Universal Principles of Design) |
| 70 | `grid-alignment` | 2 | More than two different container widths, so left edges wander (aesthetic-usability: alignment reads as order). | `Use one page container (`.wrap { max-width: 72rem; margin-inline: auto; padding-inline: 1.5rem; }`) for header, sections and footer, and at most one narrower measure container.` | Aesthetic-usability effect (Kurosu and Kashimura 1995); NN/g; Swiss grid |

### Render matrix

Every source below rebuilt in all seven directions (`design.after.score`, hero recipe in brackets). Pre-existing
sources start at the `before` score.

| source | before | folio | grid | graphite | softmono | bento | plate | atlas |
|---|---|---|---|---|---|---|---|---|
| fieldnotes | 68 | 100 (stack) | 100 (poster) | 100 (split) | 100 (stack) | 100 (tile) | 100 (split) | 100 (poster) |
| hana | 75 | 100 (stack) | 100 (poster) | 100 (split) | 100 (stack) | 100 (tile) | 100 (split) | 100 (poster) |
| handbook | 69 | 100 (stack) | 100 (poster) | 100 (split) | 100 (stack) | 100 (tile) | 100 (split) | 100 (poster) |
| kiln | 77 | 100 (split) | 100 (stack) | 100 (stack) | 100 (split) | 100 (tile) | 100 (poster) | 100 (split) |
| ledgerly | 69 | 100 (stack) | 100 (poster) | 100 (split) | 100 (stack) | 100 (tile) | 100 (split) | 100 (poster) |
| marlow | 67 | 100 (stack) | 100 (poster) | 100 (split) | 100 (stack) | 100 (tile) | 100 (split) | 100 (poster) |
| ovenco | 69 | 100 (split) | 100 (stack) | 100 (stack) | 100 (split) | 100 (tile) | 100 (poster) | 100 (split) |
| quillcli | 67 | 100 (split) | 100 (stack) | 100 (stack) | 100 (split) | 100 (tile) | 100 (poster) | 100 (split) |
| zenflow | 48 | 100 (stack) | 100 (poster) | 100 (split) | 100 (stack) | 100 (tile) | 100 (split) | 100 (poster) |

Screenshots (Chromium, 1440 and 390 wide, plus animated captures at two scroll positions and a reduced-motion static
check) are written by the proof run to `C:\Users\lalwa\AppData\Local\Temp\claude\s\697344727174\scratchpad\proof`.

## Taste scores

`slopgate.taste.taste_score` is the separate, independent static model (logistic regression on static features such as
repeated template phrases, headings, images, reading ease). Higher means more crafted. It is **not** the design
lint, which grades the page against its own rules and would be a self-grade. Before -> after for the 12
`examples/slop-to-premium/before/*.html` fixtures (direction picked by the bandit), plus two realistic pages with real
content:

| page | taste before | taste after | in_domain after | words before -> after |
|---|---|---|---|---|
| brewbook | 0 | 38 | False | 147 -> 77 |
| caseclock | 0 | 39 | False | 146 -> 74 |
| fieldlog | 0 | 39 | False | 143 -> 70 |
| gigpass | 0 | 37 | False | 143 -> 70 |
| ledgerly | 0 | 40 | False | 142 -> 70 |
| pawpal | 0 | 36 | False | 144 -> 66 |
| quillnote | 0 | 38 | False | 146 -> 74 |
| rentwise | 0 | 40 | False | 146 -> 76 |
| seedswap | 0 | 27 | False | 143 -> 69 |
| shipshape | 0 | 37 | False | 146 -> 70 |
| tidyroom | 0 | 38 | False | 143 -> 68 |
| zenflow | 0 | 38 | False | 141 -> 68 |
| ledgerline (Claude-style page: features, pricing, FAQ) | 1 | 9 | True | 246 -> 220 |
| pawtrail (real prices, steps, buttons) | 5 | 11 | True | 433 -> 338 |

Read these honestly. The 12 fixtures are thin on facts (about 66 to 77 words of text once the slop is gone), so the rebuilt
pages are short and the model marks them `in_domain: false`; the number is shown but should not be read as a quality
score. The two realistic pages are in the model's domain and move up, but a static text model cannot see layout,
motion or a product screenshot, so it keeps scoring "no product shown" and "no images" against a page that has none
in its source. The largest remaining push on both is the source's own phrase "how it works", which the model counts
as a template phrase; it is real content, so it is kept.

## Known weaknesses

- Hostile input is guarded: a `<` that no `>` follows before the next `<` is made plain text once a page has 200 of them (CPython 3.13.3's `html.parser` is quadratic on `"<a " * 100000`; `design/safe_html.py`), and parsing stops once a page has more elements than the engine will draw. `tests/test_hardening_html.py` covers it.
- Taste scores are static estimates; they do not see rendered pixels.
- The retention filters are regular expressions (facts, social proof, eyebrows, mock UI). They can misfire both ways:
  a real number dropped as a stat, or a stat kept because it looks like a price. Everything dropped is listed in
  `removed` with a reason so a person can check.
- A group heading can absorb the paragraph that follows it when the source markup gives no boundary.
- Only 8 sections are drawn.
- Mock-UI sample data (a fake "walker arrived" feed) is dropped as illustration; if it was the only description of the
  feature, the feature loses its detail.
- Thin pages are short on purpose. The engine would rather say what is missing than make it up.
- The design lint grades the output against the engine's own rules; use `taste_score` and the screenshots for an
  independent view.
