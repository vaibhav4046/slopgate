# Does Polira make a small model build better pages?

Claude Haiku 5.5 built 24 one-page sites three ways, and we measured all three the same way. Round 6 adds
accessibility, measured with axe-core. This file reports
every round we ran, including the one Polira lost. Scripts, prompts and judge brief: `benchmarks/ab/`.

## How this was run

- **Requests.** 24 one-line requests, the kind a person types. 11 name no style. 13 name one: pixel, neon Y2K,
  retro cassette, brutalist, art deco, botanical, terminal, playful, Swiss, vaporwave, cyberpunk, dark academia
  and calm minimal. The full list is in `benchmarks/ab/prompts.tsv`.
- **Model and setup.** Claude Haiku 5.5 through Claude Code 2.1.319 in headless mode (`claude -p --model haiku`).
  Every run started clean:
  - no user settings (`--setting-sources project`);
  - no CLAUDE.md files (`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`);
  - no skills (`--disable-slash-commands`);
  - no MCP servers except the one named below (`--strict-mcp-config`);
  - only the file tools allowed.
- **Three versions of each page.**
  - **A, Haiku alone.** Builds the page from the request.
  - **C, Haiku alone, second pass.** Gets its own A page back and is asked to redesign it so it looks premium and
    not like a template. This is the control: it shows what a second try is worth without Polira.
  - **B, Haiku with Polira.** Gets the same A page back and redesigns it with Polira's tools (`design_brief`,
    `find_images`, `check_site`) and nothing else new. It may run `check_site` at most 3 times.
  - The exact text sent in each run is saved next to its page (`prompt.txt`), with Claude Code's own run record
    (`run.json`: turns, time, cost).
- **Measured the same way for all three.**
  - **Rendered page.** Chromium screenshots at 1440×900 and 390×844. From the rendered page we read the headline
    font, the button colour, running animations, images, sideways scrolling on a phone and console errors.
  - **Outside detector.** Impeccable 4.13.2 (pbakaus/impeccable, Apache-2.0) is an open-source design and slop
    detector we did not write. We ran it as `impeccable detect --json --no-config` on every page.
  - **Polira's own scores.** We also report Polira's design lint and taste score. B saw `check_site`'s findings
    while it worked, so for B these two are not independent. The comparisons that matter are the outside
    detector, the fonts and colours actually rendered, and the blind judging.
  - **Blind judging.** Each pair of first-screen screenshots was shown side by side in a random order, without
    labels, with the request text, to a judge model. The judge was not told what Polira is or which side used
    it. It picked the page that better fits the request and looks more crafted and less templated, or called a
    tie. There were two judges, Claude Opus and Claude Sonnet, with the full brief in `benchmarks/ab/JUDGE.md`.
    Each round used fresh random side assignments.

## Round 1: Polira lost

| Measure | A: Haiku alone | C: second pass | B: with Polira |
|---|---|---|---|
| Impeccable findings per page, mean (lower is better) | 19.92 | 22.5 | 10.25 |
| Headline in a default font | 7 | 2 | 0 |
| Different headline fonts across the 24 pages | 13 | 11 | 19 |
| Pages with real photos | 0 | 0 | 5 |
| Blind wins, B vs A (Opus / Sonnet) | 16 / 19 | | 8 / 5 |
| Blind wins, B vs C (Opus / Sonnet) | | 17 / 20 | 7 / 4 |

The outside detector found half as many problems on Polira's pages, but both judges preferred the pages Haiku
built alone. Their written reasons named four faults in Polira's briefs:

1. **The variety engine overrode the requested style.** Neon Y2K came out peach, art deco light, vaporwave teal and
   cyberpunk mustard.
2. **Layouts too fragile for a small model.** These included a blob over the headline, overflowing sidebar text and
   a player cut off below the first screen.
3. **Muddy grey grounds.**
4. **Off-topic art,** such as a plant sprig on a ramen page.

A second pass without Polira made pages worse on the detector (19.9 to 22.5 findings), so a second try alone
was not the answer.

**What we changed.**
- Each named style now has a fixed canon (ground, accent, type class, ornament) that the variety engine cannot
  override.
- We removed seven layouts Haiku could not build reliably.
- Muddy grounds are now rejected.
- Photos come first when a camera can see the subject.

The number of distinct design genomes fell from 1,137,448,290 to 30,228,715. We report the smaller number.

## Round 2

| Measure | A: Haiku alone | C: second pass | B: with Polira |
|---|---|---|---|
| Impeccable findings per page, mean (lower is better) | 19.92 | 22.5 | 9.04 |
| Impeccable warnings per page, mean | 17.42 | 19.71 | 7.38 |
| Headline in a default font | 7 | 2 | 0 |
| Different headline fonts across the 24 pages | 13 | 11 | 24 |
| Pages with real photos | 0 | 0 | 10 |
| Pages with running animations | 8 | 9 | 24 |
| Pages that scroll sideways at 390 px | 0 | 2 | 0 |
| Pages with console errors | 0 | 0 | 0 |
| Blind wins, B vs A (Opus / Sonnet) | 10 / 12 | | 14 / 12 |
| Blind wins, B vs C (Opus / Sonnet) | | 8 / 13 | 16 / 11 |
| Cost per run, USD, mean | 0.0123 | 0.0187 | 0.1796 |
| Seconds per run, mean | 60.5 | 69.8 | 228.2 |

Polira won 26 of 48 blind comparisons against Haiku alone and 27 of 48 against the second pass. That is a
small edge, not a clear win. Both judges still preferred the A page on the same handful of requests, for the
same reasons:
- an app or dashboard request answered with a title hero instead of the working UI;
- small ornaments where the A page had one big, style-defining illustration.

**What we changed.**
- Each brief now asked for one large hero piece in the style's signature (a sunburst, glowing type, a poster
  headline).
- App and dashboard briefs asked for the working UI first.

## Round 3: a step back

| Measure | A: Haiku alone | C: second pass | B: with Polira |
|---|---|---|---|
| Impeccable findings per page, mean (lower is better) | 19.92 | 22.5 | 9.12 |
| Different headline fonts across the 24 pages | 13 | 11 | 22 |
| Pages with real photos | 0 | 0 | 9 |
| Blind wins, B vs A (Opus / Sonnet) | 15 / 14 | | 9 / 10 |
| Blind wins, B vs C (Opus / Sonnet) | | 13 / 14 | 11 / 10 |

The bigger hero art hurt. Several heroes broke:
- sunburst rays and a gradient sun ran behind the headline and made it hard to read;
- some pages left an empty placeholder frame where a photo should have been;
- the terminal output was clipped.

Photos helped most. On the 4 pages where a real photo was the hero (dog walker, coffee roaster, beekeeper, bike
shop), Polira won all 8 judgements. Judges called the A version "the generic label, pill and floating card"
template. We kept the
photos and the round 2 canon, and removed art placed behind text.

## Round 4

| Measure | A: Haiku alone | C: second pass | B: with Polira |
|---|---|---|---|
| Impeccable findings per page, mean (lower is better) | 19.92 | 22.5 | 8.12 |
| Different headline fonts across the 24 pages | 13 | 11 | 21 |
| Pages with real photos | 0 | 0 | 15 |
| Pages that scroll sideways at 390 px | 0 | 2 | 1 |
| Blind wins, B vs A (Opus / Sonnet) | 9 / 11 | | 15 / 13 |
| Blind wins, B vs C (Opus / Sonnet) | | 9 / 11 | 15 / 13 |
| Cost per run, USD, mean | 0.0123 | 0.0187 | 0.2069 |

**What we changed.**
- Briefs now include up to two real photo URLs when the subject is photographable.
- Art sits beside or below the text, never behind it.
- `check_site` flags empty or placeholder frames.
- App, dashboard and store pages open on a small brand bar with the working UI.

The same 9 pages lost again and again, mostly requests that name a strong style. The judges gave three
reasons. Haiku alone committed harder to the style. Panels were left empty. A stray Menu button sat next to
the full desktop navigation.

We traced the Menu button to Polira itself. Its own tap-target fix added `display:inline-flex` to every
button, which overrode the page's `display:none` on the menu toggle. We fixed the delta and added a
`menu-beside-nav` check.

## Round 5

| Measure | A: Haiku alone | C: second pass | B: with Polira |
|---|---|---|---|
| Impeccable findings per page, mean (lower is better) | 19.92 | 22.5 | 8.67 |
| Impeccable warnings per page, mean | 17.42 | 19.71 | 7.33 |
| Headline in a default font | 7 | 2 | 0 |
| Different headline fonts across the 24 pages | 13 | 11 | 23 |
| Pages with real photos | 0 | 0 | 13 |
| Pages with running animations | 8 | 9 | 24 |
| Pages that scroll sideways at 390 px | 0 | 2 | 0 |
| Pages with console errors | 0 | 0 | 0 |
| Blind wins, B vs A (Opus / Sonnet) | 8 / 11 | | 16 / 13 |
| Blind wins, B vs C (Opus / Sonnet) | | 8 / 10 | 16 / 14 |
| Cost per run, USD, mean | 0.0123 | 0.0187 | 0.1851 |
| Seconds per run, mean | 60.5 | 69.8 | 228.1 |

**Overall result.** Polira won 29 of 48 blind comparisons against Haiku alone and 30 of 48 against Haiku's
own second pass. That is about 6 in 10, not statistically significant (sign test p about 0.19).

**Where Polira won.** Photo-led pages for local businesses (dog walker, bakery, coffee roaster, beekeeper,
bike shop, ramen bar, yoga studio, wedding photographer), product landing pages and the CLI tool.

**Where it still lost.** On every judge's list or nearly so:
- cassette player, pixel shop, neon festival, energy dashboard, art deco bar, Swiss conference, cyberpunk
  app and dark academia bookshop.

Most of these are requests that name a strong retro or neon style. There, Haiku alone already commits
hard, and the judges preferred its bolder take. The Swiss conference page also stacked its navigation
links in a column.

We stopped iterating here so we could ship. The numbers above are from the version we ship.

The genome count after these changes is 28,094,155 distinct design genomes. The earlier figure of
30,228,715 is from after round 1.

## Round 6: accessibility (the version we ship)

Round 5 pages still failed accessibility checks. We measured them with **axe-core 4.14.1** (Deque's open-source
WCAG engine, which we did not write), WCAG 2.0/2.1/2.2 A and AA rules, at 1440×900 and 390×844
(`benchmarks/ab/axe_measure.py`). Haiku alone left 20 of 24 pages with serious or critical violations, mostly
colour contrast (16 pages) and buttons or links whose accessible name does not contain their visible text
(WCAG 2.5.3, which breaks voice control). Round-5 Polira pages: 12 of 24 clean.

We added WCAG checks with literal fixes to `check_site` (label-in-name, keyboard-reachable scroll areas,
prohibited ARIA naming, and contrast that copes with fade-in opacity and gradients), ARIA guardrails to the
brief, and the `hear_page` tool. Then we ran a fairer test: the control is no longer a plain second pass but
**Haiku alone told to meet WCAG 2.2 AA**, and Polira's run got exactly the same instruction (`run_one.sh`
variants X and P). Same 24 requests, each redesigning the same round-5 page A.

| Measure | Haiku alone | X: Haiku, asked for WCAG AA | P: Haiku with Polira, same ask |
|---|---|---|---|
| Pages with no serious or critical axe violation | 4 of 24 | 16 of 24 | 23 of 24 |
| Failing elements per page, mean | 5.25 | 0.33 | 0.04 |
| Impeccable findings per page, mean | 19.92 | 16.91 | 8 |
| Impeccable warnings per page, mean | 17.42 | 15.57 | 6.42 |
| Headline in a default font | 7 | 2 | 0 |
| Different headline fonts across the 24 pages | 13 | 13 | 21 |
| Pages with real photos | 0 | 0 | 12 |
| Pages that scroll sideways at 390 px | 0 | 0 | 0 |
| Blind design wins, P vs X (Opus / Sonnet) | | 10 / 12 | 14 / 12 |
| Cost per page, USD, mean | 0.0123 | 0.0326 | 0.2415 |
| Seconds per page, mean | 60.5 | 119.1 | 278.7 |

Remaining violations: X failed label-in-name on 6 pages, colour contrast on 1 and a keyboard-unreachable scroll
area on 1. P failed colour contrast on 1 page (stillpoint).

**What this shows.** Simply asking a small model for accessibility does most of the work (4 → 16 clean pages).
Polira's checks close most of the rest (16 → 23), and blind judges rate the Polira pages about the same or
slightly better on design (26 of 48 judgements). That is the honest size of the effect.

**Where the WCAG-asked page won on design.** Both judges: formvoid, ghostline, gildedowl, marginalia, shipit,
sideb, staticbloom, stillpoint, sunledger and tinycastle; Sonnet also fernfig and pennyjar. Again mostly requests
that name a strong retro, neon, pixel or brutalist style.

**Measurement notes.** axe runs 600 ms after load; a few pages' text was still fading in at that moment, which
can flip a contrast result between runs. One run per request. The harness was changed after looking at the
round-5 axe failures on these same 24 requests, so some of the gain may be fitting to them.

## Round 7: new requests, and a plain axe-core loop as the baseline

Rounds 1-6 reused the same 24 requests and Polira was tuned against them. Round 7 uses **24 new requests**
(`benchmarks/ab7/prompts.tsv`, committed in `d358577` before any run) and adds the baseline the earlier rounds lacked.
Every arm is Claude Haiku building the page from the one-line request, asked for WCAG 2.2 AA, with at most 3 passes:

- **X** asked for WCAG AA, no tool.
- **Y** asked for WCAG AA and given axe-core as a command (`benchmarks/ab7/axe.sh`: axe-core in a real browser at desktop and phone width).
- **P** with Polira (design_brief, find_images, check_site, hear_page).
- **Q** is P run again after a fix described below. It is **not held-out**: we changed the code after seeing P's failures.

| | pages with no serious or critical axe failure | failing elements per page | cost per page | time per page |
|---|---|---|---|---|
| X, asked for WCAG AA | 15 of 24 | 0.75 | $0.017 | 88 s |
| Y, plus an axe-core loop | **24 of 24** | 0.00 | $0.021 | 112 s |
| P, plus Polira (held-out) | 22 of 24 | 0.54 | $0.046 | 148 s |
| Q, Polira after the fix (not held-out) | 24 of 24 | 0.00 | $0.069 | 160 s |

**What this says.**
- Asking is not enough on new requests either: 9 of 24 pages still had a serious or critical failure (5 label-in-name, 4 contrast, 4 scroll areas, some pages with more than one).
- **A plain axe-core loop fixes all of them, at about half Polira's cost.** On accessibility, as axe-core measures it, Polira did not beat that baseline: Y 24, P 22, Q 24. P against Y is 0 pages for P and 2 for Y (p = 0.50). P against X is 9 against 2 (p = 0.065), not significant at the usual 0.05. Q against X is 9 against 0 (p = 0.004), but Q is not held-out.
- **Why P missed two pages.** Polira's own scroll-reveal motion faded text in from zero opacity, and axe-core flags text caught partway through the fade. Our checker did not catch it. We changed the reveal to move only, with no fade (`recipes.py`, `css.py`), and Q has no such failures. Measuring after a 3-second wait, or after scrolling the page, gave the same counts for P, so this was not a timing artefact.
- **Design, judged blind in both orders** (each pair shown twice with the sides swapped, so screen side cannot decide it). Polira against the axe loop, Opus: Polira 22, axe loop 26 of 48 judgements. Because each judge gave the same winner in both orders, the real sample is the 24 requests, not 48: Polira won 11, the axe loop 13 (sign test p = 0.84). Polira against asking, Sonnet: 12 each of 24 requests (p = 1.0). No design edge shows up on new requests. Each judge gave the same winner in both orders for all 24 requests. That rules out a simple left-right bias, but it also means each judge may have recognised the mirrored pair, so the two orders are not fully independent judgements, and several reasons are repeated word for word between a pair's two orders. The screenshots (`benchmarks/ab7/shots/`) and the judge brief (`benchmarks/ab/JUDGE.md`) are committed so the pairs can be re-made (`shots_pairs.py pairs`) and re-judged. Verdicts: `benchmarks/ab7/judge-*.json`; `python benchmarks/ab7/judge_summary.py`.
- **Impeccable, an outside design detector:** 12.8 findings per page for X, 12.3 for Y, 4.9 for P and 4.8 for Q. Part of Polira's design lint is modelled on Impeccable's rules, so this is partly agreement, and the blind judges did not prefer Polira's pages.
- **hear_page** found issues on 4 of 24 X pages, 1 of 24 Y pages and none of the P or Q pages. It is Polira's own approximation of a screen reader and P saw it while building, so this is not independent.

**Where this leaves Polira.** On these 24 requests a plain axe-core loop did as well or slightly better on accessibility (24 pages against Polira's 22, not significant at p = 0.50), cost about half as much, and Polira showed no design preference. What it adds is not a measured accuracy gain. It is hosted: one URL any MCP client can use with nothing to install, while the axe-core arm needed a local browser and a script. It also reads the page back as a screen reader would (`hear_page`) and gives a design direction. We have not shown that either of those changes the result.

**Cost across rounds is not comparable.** In round 6 Polira's run cost $0.24 a page and in round 7 $0.046, with the same model. The run records show round 7 used fewer turns (14.8 against 17.8) and fewer tokens (about 0.7 million input and 42 thousand output against 1.05 million and 86 thousand), but that does not account for a five-fold drop. We cannot explain the rest from the records (cache use or pricing are possible). Round 6 was a redesign of an existing page, round 7 builds from scratch. Compare arms within a round only: Polira cost 7.4 times asking in round 6 and 2.8 times in round 7 (2.2 times the axe-core loop).

**A second accessibility engine, to test whether the axe loop's perfect score was circular.** We re-measured all 96 pages with HTML_CodeSniffer (WCAG2AA, via pa11y 8; `benchmarks/ab7/htmlcs_run.mjs`), an engine neither arm used. Pages with no errors: X (asked) 19 of 24, Y (axe-core loop) 23, P (Polira, held-out) 22, Q (Polira after the fix, not held-out) 24. The 18 errors on X were almost all colour contrast. Exact two-sided sign tests: P against X p = 0.45, Q against X p = 0.06, Y against X p = 0.22, P against Y p = 1.0. So the axe loop's result was not just circular (it held up on a different engine), Polira's held-out result is about the same as the axe loop's, and none of these gaps is significant at 24 pages. A keyboard check we also ran (tab through every page, flag stops whose style does not change on focus) found nothing in any arm (0 of about 1,700 stops), so it separates nothing.

**Two engines combined, and one flag that is not a defect.** Counting a page as clean only if both axe-core and HTML_CodeSniffer pass it: X 14 of 24, Y 23, P 20, Q 24. P's two HTML_CodeSniffer flags were a form with no submit button and an in-page link to `#top` with no element of that id. The second is not a defect: the HTML specification scrolls to the top of the page for `#top`, so it is a heuristic false positive. Polira's `real-links` check now also flags in-page links whose target id does not exist (but accepts `#top`); it found none in the 96 round-7 pages, so it changes no number here. HTML_CodeSniffer's 18 errors on the asked-only pages are all colour contrast (1.4.3); it has no rule for label-in-name or scroll areas, so this second engine mostly re-tests contrast.

**Limits of round 7.** One run per arm per request. Haiku only. axe-core measures the pages and Y's loop used it, so Y is measured by the tool it optimised against; Polira's checker is also modelled on axe-core, so neither arm is independent of it. Q's result comes from a fix made after seeing P's failures. Judges are language models. Raw runs, axe results (`axe.json`, plus `axe-settled.json` and `axe-scrolled.json`), Impeccable and hear_page results, judge verdicts and the unblinding key are in `benchmarks/ab7/`; `python benchmarks/ab7/summarize.py` recomputes the table.

## Round 8: a pre-registered test of one claim, on 24 fresh requests (the claim did not survive a fair baseline)

Round 7 suggested one thing the axe-core loop does not give: pages whose colour contrast axe-core can fully check. When axe-core cannot decide a contrast result (text over an image, a gradient or an overlay) it reports the element as "needs review" rather than a violation, and a person has to check it. We wrote the plan before running anything (`benchmarks/ab8/README.md`, commit 5b7d278): 24 new requests, Polira's code frozen, the claim and the bar for believing it fixed in advance (P better than Y on this measure at p < 0.05, with no worse result on the plain axe-core count). Arms as in round 7: X asked, Y asked plus an axe-core loop, P asked plus Polira. Raw runs and results are in `benchmarks/ab8/`.

| Measure (24 pages) | X asked | Y axe-core loop | P Polira |
|---|---|---|---|
| Pages with no serious axe-core violation | 11 | 24 | 24 |
| Pages with some contrast axe-core could not verify | 16 | 15 | 7 |
| Contrast elements needing manual review, total | 247 | 176 | 86 |
| HTML_CodeSniffer, pages with no errors (pages it could read) | 16 of 23 | 21 of 24 | 22 of 22 |
| Cost per page | $0.017 | $0.020 | $0.061 |

- **Plain axe-core count: a tie** (24 against 24). Polira does not beat the axe-core loop on violations.
- **Contrast axe-core could fully verify: Polira better in direction, short of our bar.** P had no unverifiable contrast on 17 pages and Y on 9; P only on 12 pages, Y only on 4, exact two-sided sign test p = 0.077. That is the same direction as round 7 (P 15 of 24 verifiable against Y 7) but it does **not** reach the p < 0.05 we set. Per page, P had fewer such elements than Y on 13 pages and more on 6.
- **Pooling rounds 7 and 8** (48 requests, P held-out in both): P fully verifiable on 32 pages, Y on 16, P only 23, Y only 7, p = 0.005. This pooled figure is post hoc, because round 7 is where the hypothesis came from, so we do not rely on it; the clean statement is the round-8 result above.
- **What the measure means, and does not.** "Needs review" is not a failure. It says the checker could not tell. Pages that use gradients or images behind text are the ones axe-core cannot decide. Polira's pages used a gradient a little less often (9 of 24 against 12 for the loop), and arm Z, once told to avoid them, almost never did (1 of 24). We did not manually check the unverified elements, so we do not know how many of them are real failures.
- **Cost.** Polira cost about 3 times the axe-core loop this round (2.2 in round 7). HTML_CodeSniffer crashed on 3 of the 72 pages (X tidyup, P solarhome, P tidyup) and these are excluded from its row.
- **The measure is mostly about gradients, and arm Z removed them.** Z told the loop the metric, so its pages dropped gradients (1 page of 24 used one, against 9 to 12 in X, Y and P): Z measures following that instruction, not page size, since its pages are about as large as Y’s. Page size matters only for the P-versus-Y gap. `python benchmarks/ab8/contrast_verifiable.py` recomputes all of this. Pages that use a CSS gradient had unverifiable contrast on 27 of 32 pages, pages without one on 13 of 64. Polira's pages are about 15 KB against about 27 KB for the axe loop's, and the needs-review elements per KB are close (0.24 against 0.27 in round 8). Excluding the requests that carry a style word (only Polira's design_brief was given that word; X, Y and Z were not), the round-8 gap is 10 against 4 pages, p = 0.18.
- **Arm Z: a fair baseline erased it.** The judges' objection was that the axe loop was never shown the needs-review items. We added arm Z before running it (plan committed in 41e0c30): the same loop, but the tool also lists the colour-contrast elements axe marks needs review and the prompt says to fix them with a solid background. Z got 22 of 24 pages fully verifiable (P: 17), 24 of 24 with no serious violation, and 7 needs-review elements in total (P: 86), at $0.019 a page (P: $0.061). P-only 2 pages, Z-only 7, p = 0.18. **So on this measure the free axe-core loop, given the right feedback, does better than Polira and costs about a third as much.** Polira has no measured accuracy edge here.
- Two Polira runs (vetclinic, freightly) began before the local server was up and could not reach the tools; they were re-run once, identically, and the re-runs are the ones counted. Nothing else was re-run.

## What these numbers do not show

- **Judges.** The judges are language models, not people. Two of them agreeing is evidence, not proof of what
  people would prefer.
- **Screenshots.** The judges see only the first screen at desktop size.
- **Sample size.** 24 requests is small. A swing of 2 or 3 pages moves the result.
- **Cost.** Polira's version costs more: in round 6 about 7 times the cost of asking Haiku for WCAG AA
  ($0.24 against $0.033 a page) and about 2.3 times the time, because the model reads a brief and checks its work.
- **Judge position bias.** In round 6, P was always shown on the right in 11 pairs and on the left in 13. Both judges picked the right-hand page in 17 of 24 pairs. With P on the left, Opus gave P 5 of 13 and Sonnet 4 of 13; with P on the right, 9 of 11 and 8 of 11. So part of the design verdict tracks screen side, not which tool built the page. We did not judge each pair in both orders.
- **Sonnet judge notes.** All 24 of the Sonnet judge's one-sentence reasons are the same sentence ("Better fit to request and more crafted, less templated, with fewer visible defects."), although its verdicts differ by pair and match Opus on 22 of 24. We have no per-pair reasons from it, so treat its verdicts as a vote, not as explained judgements. The Opus reasons are specific per pair.
- **What the extra clean pages are.** Of the 8 pages that still failed after Haiku was simply asked for WCAG AA, 6 failed only label-in-name, 1 colour contrast and 1 a scroll area (`python benchmarks/ab/rules_r6.py` prints it). Most of Polira's 7 extra clean pages are therefore a strict naming rule, not contrast or keyboard barriers.
- **Strict flags.** Some label-in-name flags are strict readings: Spoke & Chain's logo shows "&" while its name says "and". axe-core flags it, and we did not test with voice-control software, so we cannot say how often such a flag would stop a real user.
- **Accessibility.** Automated tools catch only part of WCAG. A clean axe run is not conformance; no disabled
  person tested these pages.
- **The checker and the outside detector overlap.** Part of Polira's design lint is modelled on Impeccable's rules, so a low Impeccable count is partly agreement. axe-core, which we did not write, is the independent measure, and Polira's checks were tuned against its results on these same 24 requests.
- **Significance.** Polira won 26 of 48 blind comparisons in round 6 (14 of 24 for Opus, 12 of 24 for Sonnet): about even, not a win. In round 5, 29 of 48 gives a two-sided sign-test p-value of about 0.19.
- **Baselines.** Round 7 ran Haiku with a plain axe-core loop (above): it matched Polira on accessibility. A 3-pass self-check loop without any checker was not run.
- **Reproduce.** Raw runs, axe results, judge verdicts and the unblinding key for round 6 are in `benchmarks/ab/data-r6/`; `python benchmarks/ab/rebuild_r6.py` recomputes the table above from them. Rounds 1 to 5 are summarised here but their raw runs are not in the repo.
- **Tuning.** Rounds 1-6 reused the same 24 requests and the harness was changed between rounds after reading the judges' reasons, so some of those rounds' gain may be fitting. Round 7 used 24 new requests fixed in advance.