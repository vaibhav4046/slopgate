# Devpost submission: Zyrelyx Global AI Hackathon

Every number here comes from `docs/AB-RESULTS.md` or `docs/HARNESS.md`. Polira was formerly SlopGate; the repo, hosts and package still use the old name.

## Title

**Polira: the accessibility harness for AI coding agents**

## Tagline

Your agent builds the page. Polira checks it for accessibility barriers, returns exact fixes, and lets you hear it the way a screen reader reads it (an approximation, not a real screen reader).

## Inspiration

AI coding agents now build a large share of new web pages, and they build them for everyone except the people who rely on assistive technology. We asked Claude Haiku to build 24 pages from one-line requests (shops, apps, a conference, a CLI tool) and ran axe-core, Deque's open-source WCAG engine, on every one: 20 of 24 had serious or critical accessibility failures. Text too faint to read was the most common (16 pages). Next came buttons whose spoken name differs from their visible text, which voice-control software may not match to what the user says.

That is a real cost for real people: about one in four adults in the US lives with a disability, and in Europe the Accessibility Act has applied to many online services since June 2025. Small businesses are exactly the ones who ship whatever the agent wrote.

## What it does

Polira is an MCP server. A coding agent (Claude Code, Cursor or any MCP client) connects to one URL and gets:

- **`design_brief`**: one design direction to build from: an AA-checked palette with its contrast table, fonts, CSS tokens, layout, reduced-motion-safe motion code, real photos, and accessibility guardrails written as finished instructions a small model can follow.
- **`check_site`**: checks the page the agent built against WCAG 2.2 AA and design rules, and returns **exact fixes**, not advice: the old tag and the new tag, or the exact replacement colour that reaches 4.5:1. The agent applies them and checks again, at most 3 times.
- **`hear_page`**: what a screen-reader user hears, line by line, with every place they get stuck marked with its WCAG criterion. It makes accessibility something a sighted developer can actually experience.
- **`find_images`** and **`rate_design`**: real photos with credits, and the user's star rating fed back into the taste ledger.

On the website you can **hear a page**: switch between a page Haiku built alone and the one it built with Polira, read what a screen reader says on each, listen to it, and see the page through simulated colour blindness and low vision. Or paste any public URL.

Try it: https://slopgate-ten.vercel.app, or connect `https://slopgate-api.vercel.app/mcp` to your agent.

## How we built it

**Architecture (35%).**
- A harness, not a generator: the agent's own model writes the page; Polira supplies direction, guardrails and a verified check loop over stateless Streamable HTTP MCP (FastAPI on Vercel), with REST twins, per-IP rate limits, an SSRF guard and size caps.
- `check_site` parses the page without a browser and runs WCAG rules modelled on axe-core's: contrast (including text that fades in and text over gradients), names and labels, label-in-name (WCAG 2.5.3), keyboard-reachable scroll areas (2.1.1) and prohibited ARIA naming (4.1.2). With a genome id it returns a surgical delta: literal tag replacements, deletions and CSS. We checked our results against axe-core's on the benchmark pages and fixed the disagreements we found; that comparison is not an independent test (see the limits below).
- `hear_page` computes accessible names (aria-labelledby, aria-label, labels, alt, content, title), skips hidden content, and linearises the page in screen-reader browse order: landmarks, heading levels, links, buttons, images, fields and lists, with plain-English problems.
- Design direction comes from a genome sampler: eight axes, 28,094,155 valid genomes (counted exactly), Beta posteriors per value, Thompson draws with a 20% exploration floor and a rule that rejects genomes too close to recent ones, and 37 named style canons the sampler cannot break.

**Innovation (25%).** Accessibility usually arrives as an audit after launch, written for specialists. Polira puts it inside the agent's build loop as exact edits a small model applies mechanically, over one hosted URL with nothing to install, and turns the result into something you can hear. We do not claim better accuracy than a plain axe-core loop: on 24 new requests an axe-core loop and Polira both got to 0 to 2 failing pages (round 7 in `docs/AB-RESULTS.md`).

**Utility (25%).** One URL, no sign-in, any MCP client. The people who benefit are the visitors who use screen readers, voice control, keyboard only or who see colour differently, and the small businesses who would otherwise ship pages those visitors cannot use.

Who would pay, and what for: a small agency or freelancer who has an AI agent build client sites and has to hand over pages that pass an accessibility check, in Europe under the Accessibility Act. What it costs, from our own data: Polira's run is $0.2415 a page against $0.0326 for simply asking Haiku for WCAG AA, so the 24 pages cost about $5.01 more and gave 7 more pages with no serious or critical axe failure (23 against 16). Read that carefully: of the 8 pages that still failed after simply asking, 6 failed only label-in-name (WCAG 2.5.3, mostly logo links whose spoken name differs from the visible text), 1 failed colour contrast and 1 a keyboard-reachable scroll area (`benchmarks/ab/rules_r6.py` prints the split). So most of the extra clean pages are a strict naming rule, and the cost of removing real barriers such as contrast is closer to $2.50 each. If asking is enough for you, ask. If you can run axe-core in a loop on your own machine, that was as accurate and cheaper in round 7 ($0.021 a page against Polira's $0.046 held-out, 24 of 24 clean pages against 22); Polira is for when you want a hosted URL with nothing to install, the screen-reader readout, or a design direction.

**Demo (15%).** The video shows the problem, a real recorded agent session with the check loop, a page heard before and after, and the measured results. The recorded accessibility session, with every tool call timed, is in `benchmarks/live-session-physio/`. The repo has the full benchmark: method, 24 prompts, run and measurement scripts and the blind judge brief (`benchmarks/ab/`).

## Challenges we ran into

- **Round 1: Polira lost.** Both blind judges preferred the pages Haiku built alone (Opus 16 to 8, Sonnet 19 to 5). The variety engine overrode the requested style. We added style canons and removed fragile layouts.
- **Round 4: our own fix caused a bug.** A tap-target fix set `display:inline-flex` on every button, un-hiding the mobile menu toggle on desktop. We fixed the delta and added a check for it.
- **Round 8, pre-registered, on 24 fresh requests:** a plain axe-core loop and Polira both reached 24 of 24 pages with no serious violation. Polira's pages left less contrast that axe-core could not verify than a plain loop's (7 of 24 pages with some, against 15; p = 0.077, short of the bar we set), but an axe loop that was shown those items did better still (2 of 24) at about a third of Polira's cost. We therefore claim no accuracy edge. What Polira offers is one hosted URL with nothing to install, the screen-reader readout, a design direction and the prompt-injection guards.
- **Round 7: a plain axe-core loop did as well or better.** On 24 new requests written before the runs, Haiku asked for WCAG AA left 15 of 24 pages clean; with an axe-core loop 24 of 24; with Polira 22 of 24 (24 of 24 after we fixed a scroll-fade bug our own motion code caused, which is no longer held-out). Blind design judging in both orders showed no preference either way. Polira cost about twice the axe-core loop (cost per page is not comparable across rounds; see AB-RESULTS). So the case for Polira is not accuracy; it is that it is hosted, installs nothing, reads the page back as a screen reader would, and gives a design direction.
- **Asking is most of the answer, and we say so.** Our fairest control tells Haiku alone to meet WCAG 2.2 AA. That alone takes it from 4 to 16 clean pages of 24. Polira's checks close most of the rest (23 of 24).
- **Our checker is partly the thing we measure it against.** Polira's rules were tuned against axe-core's results on these same 24 requests, and part of its design lint is modelled on Impeccable's rules, so a low Impeccable count is partly agreement, not independent proof. The 26 of 48 blind judgements is not a significant win (about even). On 24 requests we never tuned on (round 7), a plain axe-core loop did as well or slightly better, and a second engine (HTML_CodeSniffer) agreed: 22 of 24 clean for Polira, 23 for the axe loop, 19 for Haiku asked.
- **Accessibility we were wrong about.** Our own contrast check judged text by its fade-in start state and ignored backgrounds under gradients. We compared our findings against axe-core's on the benchmark pages and fixed the places they disagreed.

## Accomplishments that we're proud of

<!-- RESULTS:START -->
Round 6 (the version we ship), 24 requests, Claude Haiku 5.5, accessibility measured with axe-core 4.14.1:

- Pages with no serious or critical WCAG violations: **4 of 24** for Haiku alone, **16 of 24** when Haiku is asked for WCAG AA, **23 of 24** with Polira under the same ask.
- Failing elements per page: 5.25 alone, 0.33 asked, 0.04 with Polira.
- Design held up: the outside detector Impeccable found 8 problems per page with Polira against 16.91 for the WCAG-asked page; 0 headlines in a default font; real photos on 12 pages. Blind judges preferred the Polira page in 26 of 48 comparisons, about even.
- Cost: in round 6, $0.24 a page with Polira against $0.033 for asking (about 7 times as much, about 2.3 times the time). In round 7 (new requests, built from scratch) Polira cost 2.8 times asking and 2.2 times an axe-core loop. The two rounds are different tasks, so use the ratio within a round, not the dollar figures across rounds.
<!-- RESULTS:END -->

- We published every round, including the one we lost and the one where our own fix broke pages.
- The site practises what it preaches: zero axe violations on every page at desktop and phone sizes.

## What we learned

- Asking a model for accessibility gets you most of the way; verifying it closes the gap.
- Small models need finished pieces and exact edits, not advice.
- Measure with tools you did not write, and judge blind.
- Check your own fixes: one of our worst regressions came from Polira's own patch.

## What's next

- Test with disabled people using real screen readers, voice control and switch access, not only automated tools.
- Judge whole pages and phone sizes; add dialogs, tables and live regions to `hear_page`.
- Run a real browser in the check loop for the rules static parsing cannot see.
- Bring the cost down, and test on requests the harness was not tuned on.

## Built with

Python, FastAPI, MCP (Streamable HTTP), Next.js, TypeScript, Vercel, Postgres, Openverse, axe-core, Impeccable, Playwright and Chromium, Claude Code, Claude Haiku, ElevenLabs (video voice).

## Links

- Repo: https://github.com/vaibhav4046/slopgate
- Raw round-6 data and one-command rebuild of the table: `benchmarks/ab/data-r6/`, `benchmarks/ab/rebuild_r6.py`
- Website: https://slopgate-ten.vercel.app
- MCP endpoint: https://slopgate-api.vercel.app/mcp
- Results: `docs/AB-RESULTS.md`; method: `benchmarks/ab/METHOD.md`
