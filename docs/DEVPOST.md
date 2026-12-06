# Devpost submission: Zyrelyx Global AI Hackathon

Every number here comes from `docs/HARNESS.md` or `docs/AB-RESULTS.md`. Polira was formerly SlopGate; the repo, hosts and package still use the old name.

## Title

**Polira: a design harness for AI coding agents**

## Tagline

Your agent builds the page. Polira gives it a design direction, real photos, guardrails and a check loop.

## Inspiration

Ask a small model for a landing page and you get the same page every time: a warm off-white background, a serif headline with one italic word, a small uppercase label above it, two pill buttons, a default font. Nearly all of 24 pages Claude Haiku built on its own had this look. People can tell a model made them.

We wanted to know if a small, cheap model could build distinctive pages if it had what a designer brings: a point of view, real assets, rules for the style, and someone to check the work.

## What it does

Polira is an MCP server. A coding agent (Claude Code, Cursor, or another MCP client) connects to one URL and gets four tools:

- **`design_brief`** samples one design genome and turns it into a brief the agent can copy: an AA-checked palette with its contrast table, a fonts link, CSS tokens, base and grid CSS, a layout plan, reduced-motion-safe motion code, finished SVG art, real photo URLs and a list of banned patterns.
- **`find_images`** returns CC0 and public-domain photos from Openverse, with size and credit.
- **`check_site`** reads the page the agent built and returns a surgical fix list in the genome's own tokens. The agent applies it and checks again, at most 3 times.
- **`rate_design`** sends the user's 1-5 stars back.

Checks and ratings feed a taste ledger, so later briefs move toward what worked.

Try it: type a product into the **Try a brief** box at https://slopgate-ten.vercel.app, or connect `https://slopgate-api.vercel.app/mcp` to your agent.

## How we built it

**Architecture (35%).**
- A genome is one value on each of eight axes: lineage, grid, type, colour, motion, motif, component, density. Compatibility rules prune clashes. There are 28,094,155 valid genomes, counted exactly by `compute_taste_space_size()` and cross-checked by brute force on a reduced spec in the tests.
- Each axis value has a Beta posterior. Briefs are Thompson draws with a 20% uniform exploration floor. Of 8 candidates, any within 2 axes of one of the last 24 genomes is rejected, so the sampler cannot collapse onto one look.
- 37 named styles. Each named style has a canon the sampler cannot override: allowed grounds, accent hue families, type class, ornament. Exploration only varies values inside it.
- `check_site` combines a static design lint, five AI house-style tells, empty-frame checks and content checks. With a genome id it returns a delta to apply mechanically, not "make it better".
- Rewards: each of a genome's first 3 checks adds its lint score; a star rating counts 3 times as much.
- The ledger starts from 472 blind judge verdicts on 118 Polira pages from our benchmark, tagged as LLM-judge evidence and weighted at a third of a star rating. They are held in memory, never written to the ratings store, and never allowed to lift a value the anti-slop priors demote. With this seed, the share of winning axis values in 200 bakery briefs rose from 0.48 to 0.69. That shows the prior takes effect, not that pages got better.
- Remote MCP over stateless Streamable HTTP (FastAPI on Vercel), with REST twins, per-IP rate limits, an SSRF guard and size caps. The ledger goes to Postgres, a JSON file or memory.

**Innovation (25%).** The model does the building; the harness supplies taste. A sampled genome instead of a fixed theme, style canons that keep "art deco" looking like art deco, and a check loop that hands back exact edits a small model can apply.

**Utility (25%).** One URL, no sign-in, for any client that speaks MCP over HTTP. A Claude Code plugin adds a skill that tells the agent when to call each tool.

**Demo (15%).** The video replays one real recorded session (`benchmarks/live-session/`). Claude Haiku, connected only to the hosted endpoint, built a florist landing page in 124 seconds for $0.032. Over 3 check passes the findings went 5, 3, 2 and the design score 94, 96, 98. The website's brief box shows a real brief with nothing to install. The repo has the blind A/B benchmark: method, the 24 prompts, the run and measurement scripts and the judge brief (`benchmarks/ab/`).

## Challenges we ran into

- **Round 1: Polira lost.** Haiku with Polira cut outside-detector findings roughly in half, but both blind judges preferred the pages Haiku built alone: Opus 16 to 8, Sonnet 19 to 5. The variety engine had overridden the requested style (neon Y2K came out peach, art deco came out light), some layouts were too fragile for a small model, grounds were muddy grey, and art was off-topic. We added style canons, removed seven fragile layouts, rejected muddy grounds and put real photos first.
- **Round 3: a step back.** We asked for one big hero piece per style. Art ran behind headlines, some pages left empty placeholder frames, and terminal output was clipped. Polira fell behind again (Opus 9 to 15, Sonnet 10 to 14 against Haiku alone). We kept the photos, removed art behind text, and added checks for empty frames.
- **Round 4: our own fix caused a bug.** Judges kept marking down a stray Menu button next to the full desktop navigation. We traced it to Polira: its tap-target fix set `display:inline-flex` on every button, overriding the page's `display:none` on the menu toggle. We fixed the delta and added a check for it.
- **A second try alone is not the answer.** Without Polira, Haiku's own redesign pass made pages worse on the outside detector (19.92 to 22.5 findings per page).

## Accomplishments that we're proud of

<!-- RESULTS:START -->
Round 5 (the version we ship), 24 pages, Claude Haiku 5.5:

- Blind judging: Polira won 29 of 48 comparisons against Haiku alone and 30 of 48 against Haiku's own second pass. A real but modest edge.
- Outside detector (Impeccable): 8.67 findings per page with Polira, against 19.92 alone and 22.5 for the second pass.
- Headlines in a default font: 0 with Polira, 7 alone.
- Different headline fonts across 24 pages: 23 with Polira, 13 alone.
- Pages with real photos: 13 with Polira, 0 alone.
- Where it still loses: most requests that name a strong retro or neon style (cassette, pixel, neon, cyberpunk, art deco), where Haiku alone already commits hard.
- Cost: $0.19 a page against $0.012 alone, and about 4 times the time.
<!-- RESULTS:END -->

- In round 3, on the 4 pages where a real photo was the hero, Polira won all 8 judgements.
- We published the round we lost and the round that regressed, with the reasons.

## What we learned

- Fidelity before novelty. Variety that breaks the requested style loses.
- Small models need finished pieces (tokens, SVG, CSS) and exact edits, not advice.
- Real photos help most when a camera can see the subject.
- Measure with tools you did not write, and judge blind.
- Check your own fixes: one of our worst regressions came from Polira's own patch.

## What's next

- Run the benchmark with human judges, not only language models.
- Judge whole pages and phone sizes, not only the first desktop screen.
- Subject illustrations (a bowl, a cup, a jar) for the styles that use art.
- Bring the cost down. Today a Polira run costs about 15 times as much as Haiku alone ($0.19 against $0.012 a page) and takes about 4 times as long.
- Win the styles it still loses (retro, neon, pixel, cyberpunk, art deco), and test on requests the harness was not tuned on.
- Authenticated ratings, and ledger state shared across server processes.

## Built with

Python, FastAPI, MCP (Streamable HTTP), Next.js, TypeScript, Vercel, Postgres, Openverse, Claude Code, Claude Haiku, Playwright and Chromium (benchmark screenshots), Impeccable (outside detector).

## Links

- Repo: https://github.com/vaibhav4046/slopgate
- Website: https://slopgate-ten.vercel.app
- MCP endpoint: https://slopgate-api.vercel.app/mcp
- How it works: `docs/HARNESS.md`, `docs/ARCHITECTURE.md`
- Benchmark: `docs/AB-RESULTS.md`, `benchmarks/ab/METHOD.md`
