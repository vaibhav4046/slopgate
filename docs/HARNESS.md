# Polira design harness

Polira is an MCP server that a coding agent (Claude Code, Haiku included) connects to while it builds a web page. The agent asks for a design brief, builds from it, gets a surgical list of fixes, applies them, and reports how the user rated the result. Each step feeds a taste ledger, so later briefs move toward what worked.

The design space has 28,094,155 distinct design genomes (computed by `compute_taste_space_size()` in `backend/slopgate/design/genome.py`, and cross-checked by brute force on a reduced spec in `backend/tests/test_brief.py`). It was 1,137,448,290 before the style canons below. Most of the drop comes from no longer mixing other styles' fonts and art into a lineage, and from removing fragile layouts. Round 3 took it from 29,850,955 to 28,094,155 by keeping playful kids to rounded buttons and no texture.

## Tools

| Tool | Input | Returns |
|------|-------|---------|
| `design_brief` | `product` (required), `style`, `page`, `audience`, `genome_id` | One brief under 12,000 characters: genome_id, direction, concept, signature moment, an AA palette with its contrast table, a fonts link, `:root` tokens, base CSS, a layout plan, motion recipes that respect reduced motion, inline SVG art, photo queries, banned patterns, guardrails, a Watch out list and the loop. |
| `find_images` | `query`, `count` (1 to 8) | Photos from `photos.search_photos` with width, height, alt text and `credit_html`. Put the subject noun first in the query. |
| `check_site` | `html` or `url`, optional `genome_id` | Design and honesty findings. With a `genome_id` it returns the pass number, the finding count and a surgical delta (replace, delete and css lines in the genome's own tokens). It says Clean, or stops after 3 passes. |
| `rate_design` | `genome_id`, `stars` (1 to 5), optional `note` (at most 280 characters) | Confirms the rating. One rating weighs as much as 3 checks. |

REST equivalents: `POST /api/v1/brief`, `GET` and `POST /api/v1/images`, `POST /api/v1/rate` (returns 201). `check_site` is MCP only. `GET /api/v1/learning` now includes a `taste` summary.

## The loop

1. `design_brief` gives the agent a genome and everything needed to build from it.
2. The server's brief route already searches for photos of a subject a camera can see and puts up to two real URLs (with width, height and credit) into the brief. `find_images` fills any other photo slot. If nothing is found, the agent uses the brief's SVG art, never an empty box.
3. Inner loop: `check_site` with the `genome_id`. The agent applies the delta exactly and checks again, at most `MAX_PASSES = 3` times. The loop stops early when the page is clean.
4. Outer loop: the user gives stars and the agent sends them with `rate_design`.
5. The next `design_brief` call samples from posteriors that now include that run.

## Style canon (fidelity before novelty)

Blind judges preferred plain Haiku pages to the first Polira-briefed ones: neon came out peach, art deco light, swiss dark, vaporwave teal, cyberpunk mustard, and terminal got a rounded display face. The cause was the sampler mixing other styles' fonts, art and grounds into a lineage. Now (`backend/slopgate/design/canon.py`):

- Every lineage uses only its own font pairs and its own ornament. A second named style is noted, never mixed in.
- Named styles have a canon of hard anchors the sampler cannot override: allowed grounds (neon, vaporwave, cyberpunk, art deco, terminal and dark academia are dark only; brutalist, swiss, scandinavian and calm-medical are light only), accent hue families (swiss red, art deco gold, neon and cyberpunk magenta and cyan, vaporwave pink on purple), textures, display font class (terminal mono, dark academia serif) and grids. The brief states the canon in a "Style canon (check this first)" line.
- Glow is allowed where it is the style (neon, vaporwave, cyberpunk, terminal, y2k): the brief does not ban it and `check_site` does not flag glow shadows there.
- Exploration (Thompson draws and `EXPLORE_FLOOR`) only varies values inside the canon.
- Fragile layouts are gone: sidebar-rail, horizontal-rail, index-table, zine-collage, offset-stack, hud-panels and kinetic-grid. Every brief requires the first 900px to show the h1, one sentence, the main action and the product's core thing (player controls, dashboard numbers, product cards with prices, the dish), with no decorative shape over text.
- Grounds are never mid-lightness with low chroma. Drenched grounds are deep (L 0.24-0.32) or bright (L 0.82-0.88) with chroma of at least 0.12. A warm off-white is replaced by clean white, not grey. Grain is faint, so dark grounds stay dark.
- When a camera can see the subject, the hero picture is a photo from `find_images` and the SVG is a small ornament.
- Unstyled requests pick from the 3 or 4 lineages with the strongest affinity for the domain. Dashboards and apps get product-UI lineages.
- Tested: for each named benchmark style, 20 briefs all keep the canon, and no style gets a muddy ground.

Round 2 (judges preferred one big, style-defining hero piece and a working UI on app pages):

- Every brief has a "Hero (one large signature piece)" section. Canon styles get finished CSS for it: art deco spaced gold capitals with the sunburst below; neon and vaporwave glow type with the art beside or below and a band of real facts; y2k chrome type; a swiss poster headline (up to 15rem) with a red numeral; a brutalist slab; a terminal session; and a candlelit window SVG for dark academia (`_window` in motifs.py). Calm styles (scandinavian, calm-medical) get no ornament and no graph-paper texture: a photo or nothing. Other styles get their art large in its own cell, or a large subject photo when a camera can see the subject.
- `check_site` does not report what a canon does on purpose (`allowed_rules`): glow for glowing styles, `hero-size` for poster headlines (neon, vaporwave, cyberpunk, y2k, brutalist, swiss). Other styles are still flagged.
- App and dashboard pages: no marketing hero. The first screen is the product UI itself (stat tiles and the main chart, or the working player with its controls), filled with realistic sample data labelled as a demo.
- Hard-to-read display faces are out of their canons (Monoton for neon and vaporwave, Major Mono Display for cyberpunk). Playful-kids grounds are light or a bright drench, never dark. Dark academia accents are oxblood and brass only.
- Buttons and links use only the palette's fill and link colours, and the brief says so. One navigation (no Menu button beside desktop links). Photos sit whole, never cut by the viewport edge.

Round 3 (judges kept real photos and penalised art behind text, empty frames and big titles on product pages):

- Hero art sits beside or below the text block, never behind it. The round 2 full-bleed backdrop recipe (art deco, neon, vaporwave) is gone, and a test checks that no hero CSS uses `position:absolute`, `inset:0` or a negative `z-index`.
- Empty frames: `check_site` reports `empty-frame` (an img with no or placeholder src, a figure with no image, an empty element whose class names a frame such as art, panel, photo or terminal, an empty `pre`, a dashed border on a frame selector, the words "image placeholder") and `hero-art-below-fold` (the hero has no image while the page has one further down). Code: `backend/slopgate/design/frames.py`, in both the genome loop and the plain check. The brief says never to leave a frame empty.
- App, dashboard and store pages: no big title. The brand is small in a slim top bar (`h1` at step-1) and the UI, the player controls or the first row of the product grid sit inside the first 800px.
- Photos: the brief route passes `photos.search_photos` into `design_brief`, which lists up to two real URLs and says to use the first as the hero image when the hero is a photo (otherwise in the sections below). Unstyled photographable subjects (photographers, weddings, bakeries, coffee, restaurants) with photos found get no SVG ornament; photographers get editorial, light luxury or scandinavian. Network trouble or no results fall back to the SVG art.
- Styles: playful kids keeps to rounded buttons (soft block, tactile switch, gel capsule), pill buttons and rounded art; brutalist has no art and giant capitals across every column with 6px rules; the swiss headline spans every column so its clamp is reached; terminal output wraps (`white-space:pre-wrap`) instead of being clipped; header navigation is one flex row with the Menu button hidden on desktop.

Round 4 (Polira won 15/13 of 24; losses came from a stray Menu button, tame named styles, big titles on app pages, empty panels):

- Menu button: the `tap-targets` fix set `display:inline-flex` on `button,[class*=btn]` and came after `.menu-btn{display:none}`, so six pages showed the hamburger beside the desktop links (confirmed in a browser at 1440px). The fix now sets display on links only, the base CSS hides `.menu-btn` from 48rem, and `check_site` reports `menu-beside-nav`. On the round-4 pages that check matches the browser exactly (crumbly, emberoak, formvoid, ghostline, marginalia, mayaokafor).
- Named styles put the style in the headline: neon gets chrome-and-glow type, glowing buttons and a ticker tape; pixel gets pixel type with a hard shadow and a priced product grid; cyberpunk gets a terminal readout; dark academia gets a large serif title and oxblood accents; art deco is centred inside an arch at weight 700; playful kids gets chunky pill buttons and normal-size nav links.
- App pages: the app-page `h1` is held to 1.75rem by `:root body h1`. A landing page for an app (app, tracker, planner, monitor, dashboard in the product) with no named style shows the app's own screen beside a headline of at most 3rem.
- Mobile: pawtrail scrolled sideways at 390px from a grid cell without `min-width:0` and a table whose wrapper rule had a typo. The base CSS now has `body{overflow-x:clip}` and `.g>*{min-inline-size:0}`, and the brief asks for tables inside an `overflow-x:auto` div.

## What learns from what

- **Sampler.** Each axis value has a Beta posterior (Thompson sampling). With probability `EXPLORE_FLOOR = 0.20` each axis is drawn uniformly instead. No value counts more than 40 observations, so a winner never becomes certain. The last 24 genomes are kept. Of 8 candidates, any that differs from a recent genome on fewer than 3 axes (Hamming distance 0 to 2) is rejected, and the survivor least similar to history (Jaccard over axis values) is used. If no candidate survives, the least similar of all 8 is used. The history is shared by everyone using one server process. Values tied to the AI house style start with a few pseudo one-star ratings (`HARD_NEGATIVE` in learn.py), a weak prior that real ratings can outweigh; the 20% exploration draws ignore them, and the house-style check in `check_site` is what actually keeps those patterns off the page.
- **Inner loop.** Every `check_site` pass for a genome rewards it with its lint rating, minus 1 from pass 2 on, so a genome whose pages need many fixes loses weight. Only genomes this server issued earn rewards, and only for the first `MAX_PASSES` (3) checks; later checks are logged but change nothing.
- **Outer loop.** `rate_design` maps the stars to a reward and adds it 3 times (`STAR_WEIGHT`).
- **Tested behaviour.** In 50 simulated rated runs, a value that is always rated low loses its share. A pair that is always rated high gains share. Entropy over 400 draws stays above 0.9 x floor x ln K, so the sampler does not collapse onto one look.

## Seeded from blind judging

`backend/data/taste-seed.json` holds priors from 472 blind LLM-judge verdicts across 5 rounds on the same 24 requests (118 Polira pages; 2 pages skipped because their recorded brief had no full genome line, so their 8 verdicts were not used). Each verdict is a Claude Opus or Sonnet judge picking Polira's page against Haiku alone or against Haiku's own second pass. They are not human ratings.

- **Genome per page.** Read from the `Genome:` line of the `design_brief` result in that run's Claude Code transcript (the brief whose `genome_id` the last `check_site` used), not decoded from the id, so older rounds keep the genome they were actually given. Note it is the briefed genome: Haiku built the page from it.
- **Weight.** A win is rating 5, a loss 1, a tie 3 (there were no ties). One verdict is one observation (`JUDGE_WEIGHT = 1`); a human star rating is 3 (`STAR_WEIGHT`), so a verdict weighs a third of a rating. Rows are tagged: build id `judge:blind-llm-judge` and a `gjudge:blind-llm-judge` row, never `grate`.
- **When it loads.** At every start, in memory only, added on top of whatever real check and star rewards the store holds. Seed rows are never written to the store, so they cannot be counted twice across restarts, and real rewards keep accumulating on top (one verdict weighs a third of a star rating). `SLOPGATE_TASTE_SEED_PATH` points elsewhere; `off` disables it. A missing or broken file means an empty ledger.
- **What it learned** (posterior mean, verdicts): top `colour=light/duotone/none`, `lineage=athletic`, `motif=horizon-sun`, `motif=speed` (0.94, 16 each), `lineage=organic` (0.82, 36); bottom `motif=horizon` (0.04, 24), `lineage=retro-hifi` (0.05, 20), `lineage=neon` (0.06, 16), `lineage=swiss` (0.09, 32), `lineage=dark-academia` (0.09, 20).
- **Measured shift.** 200 briefs per product, empty ledger vs seeded, share of axis values that the seed rates above / below 0.5 (values with 8+ verdicts): bakery 0.48/0.33 -> 0.69/0.14; budgeting app 0.42/0.35 -> 0.55/0.22; neon festival 0.17/0.58 -> 0.32/0.43; coffee roaster 0.48/0.32 -> 0.68/0.14. The winner and loser sets come from the same seed, so this shows the prior takes effect, not that the pages get better.
- **Caveats.** Overfitting: all evidence is the same 24 requests, so a lineage's score mostly says how Polira did on the one or two requests that used it (a named style always gets its own lineage: `lineage=neon` low means the neon festival page lost, not that neon is bad). The 4 verdicts on a page are correlated (same page, two judges, two opponents). 31 of the 118 genomes are no longer valid under today's canon (each of their values still is). The raw seed rates `motif=blobs` high (0.83, 28), which would work against its `HARD_NEGATIVE` prior. So the loader skips any seed row that would lift a value the anti-slop priors demote (`_seed_would_lift_house_look` in learn.py). Losses on those values still load. Exploration (`EXPLORE_FLOOR = 0.20`), the 40-observation cap and the anti-collapse checks are unchanged and tested with the seed loaded.
- **Rebuild.** `AB_DIR=<judging folder> python backend/scripts/seed_ledger_from_judging.py --measure 200` (transcripts default to `~/.claude/projects`; it refuses to write a seed from fewer than 40 judged pages).

## What each tool stores and where

| Tool | Stores |
|------|--------|
| `design_brief` | One `gemit:{genome_id}` row (that the genome was issued). |
| `check_site` with `genome_id` | A `gpass` row per pass. For a genome this server issued, on its first 3 passes, reward rows on `g` and `g2` keys (and `gd` when the brief's domain is still in memory) and a `gfind` row per finding rule. |
| `check_site` without `genome_id` | Nothing new. |
| `rate_design` | Only for a genome this server issued. Reward rows on `g` and `g2` keys (and `gd` when the domain is in memory), 3 times, plus one `grate` row. The note is validated and then dropped. It is never stored. |
| `find_images` | Nothing. |

Where those rows go:

- When `DATABASE_URL` is set: the existing `feedback` table (written in one batch through `FeedbackStore.add_many`).
- When `SLOPGATE_TASTE_LEDGER_PATH` is set: one JSON file of `{key: [n, sum]}` totals, written atomically (`TasteFileStore`).
- Otherwise: process memory only. It is lost on restart.

Ledger keys contain `:`. `/api/v1/learning` filters them out of `directions` and totals so they do not mix with rebuild feedback, and reports them under `taste`.

## AI house style

`check_site` counts five tells that most generated pages share, gives a fix for each, and prints `house-style tells: N`:

1. A cream or warm off-white background.
2. An italic accent word in the headline.
3. A small uppercase kicker above the h1.
4. A pair of pill buttons.
5. A default font stack.

Briefs steer away from all five: no warm off-white unless the user asks for cream, no italic accent, no kicker, one primary action plus a text link, and named font pairs. The genome delta removes the kicker and turns the second pill into a text link.

## Motion rules

The motion rules in each brief follow Emil Kowalski's animation guidance (MIT licence, github.com/emilkowalski/skills):

- Animate `transform` and `opacity` only.
- Durations stay between 150 ms and 700 ms. Use ease-out for things that enter.
- At most one looping animation per page.
- Every recipe has a `prefers-reduced-motion: reduce` block that turns the animation off.
- Scroll reveals use `animation-timeline: view()`, so no scroll handlers are needed.

## Libraries

1. Native CSS first: transitions, `@keyframes`, scroll-driven animations, view transitions.
2. Then Motion or AutoAnimate, when native CSS cannot do it.
3. GSAP only from its CDN, never bundled.
4. No Lottie or Rive.

## Licences

Never copy or bundle screenshots, assets or code from Mobbin, Refero, Awwwards, Dribbble, Aceternity or Animate UI. Their terms do not allow it. Polira describes directions in its own words and tokens.

## Honest limits

- The recent-genome history and the rate limiters live in process memory. They reset on restart and are not shared between workers.
- Ratings are not authenticated: anyone may rate a genome this server issued. One caller at the hourly limit (20 five-star ratings) measurably pulls later briefs toward that genome; in a test, 297 of 300 following briefs were still distinct. No pruning yet: the feedback table and JSON ledger grow with use. Rate limits are the only guard (`RATING_LIMIT_PER_HOUR`, default 20 per IP. Briefs and images use `LIGHT_RATE_LIMIT_PER_HOUR`, default 120). Limits apply in public mode only.
- The lint is a static approximation, not a browser. It composites gradient stops over white. It does not parse `background:none`, `max-inline-size` or `min-block-size`. It treats each selector in a list as its own rule. It does not resolve `var()` inside the `font` shorthand. Briefs are written to avoid those gaps.
- The empty-frame and below-the-fold checks are regex over the HTML, not layout. They skip elements a script fills or CSS paints (so CSS-drawn art passes), and they cannot see art cut off by the viewport or an SVG that merely looks like an empty box (round 3 crumbly). On the 24 round-3 pages they flag 0 A pages and 1 B3 page (grid26, hero with no picture).
- The canon is our reading of each style, written once, not learned. Off-topic art is reduced (own ornament, photos first), but there are no subject illustrations (a bowl, a cup, a jar) yet.
- A clean result means the static rules pass. It does not mean the design is good. The stars are the only signal of taste.
- The delta assumes the agent applies it exactly. If the agent rewrites the page instead, the next pass can find new problems.
