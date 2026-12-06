# Does Polira make a small model build better pages?

Claude Haiku 5.5 built 24 one-page sites three ways, and we measured all three the same way. This file reports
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

## What these numbers do not show

- **Judges.** The judges are language models, not people. Two of them agreeing is evidence, not proof of what
  people would prefer.
- **Screenshots.** The judges see only the first screen at desktop size.
- **Sample size.** 24 requests is small. A swing of 2 or 3 pages moves the result.
- **Cost.** Polira's version costs more: about 15 times the cost of Haiku alone ($0.18 against $0.012 a page) and 3 to 4 times the time, because the model
  reads a brief and checks its work.
