---
name: slopgate-gate
description: Build and ship a web product that holds up under judges, interviews and real users. Use when starting any UI/landing/demo, before saying a page is done, before a hackathon/portfolio submission, or when asked to remove AI slop. Runs through the SlopGate MCP server (design_brief, gate_page, gate_repo).
---

# SlopGate gate: facts in, brief, build, measure, fix, repeat

SlopGate checks properties (does it work, is it consistent, is it true).
It does not choose your taste. Taste comes from the brief, which is
seeded from your real facts so two projects do not converge.
No tool here can promise "zero bugs": the report lists what passed,
what failed, and what was NOT checked. Never claim more than it says.

## The loop (do not skip a step)

### 1. Facts first (blocking)
Call `design_brief` with no guesses. If it returns `needs_input`, ASK the
user those exact questions. Do not invent an audience, a number or a
customer. Required: audience, the one job, one measured number + source,
the 3-click demo path.

### 2. Pick a direction
`design_brief` returns 3 divergent directions (layout, fonts, palette,
tokens.css). Choose one, say why in one sentence, do not blend.
Build only on its tokens: no hardcoded colours, fonts or spacing.

### 3. Write the content like a person who knows the product
- The headline says what it does for whom. Use the user's words.
- One real number, with its source. Every number, quote and logo goes in
  `facts.json` as `{"value","source","kind"}` or comes off the page.
- State one real limitation on the page.
- Show the working product above the fold (screenshot, live widget or demo),
  not decoration.
- Ban list the gate enforces: the generation-default fonts, violet gradients,
  gradient text, glow shadows, eyebrow pill above the H1, centered hero with
  two buttons, three identical icon cards, "unlock/seamless/elevate/
  cutting-edge/all-in-one", "No X. No Y. Just Z." cadence, "it's not X, it's Y".

### 4. Gate the running page
Start the app, then call `gate_page` with the URL (and `facts_path`).
- FAIL = any blocking finding. Fix each at its root, rerun. Loop until PASS.
- Warnings: fix or justify in one line each.
- Read `not_checked`; test those flows yourself (login, payments, multi-step).

### 4b. Gate the flows
`gate_page` sees one URL. Anything behind state (login, checkout, a form that
saves) needs `gate_flow`: write the steps a judge will click (see
`docs/flow-example.json`), run them against localhost or a staging/test host,
fix every failed step and every dead click. Use test credentials from the
environment (`"$ENV:NAME"`) and a payment provider's test mode. The tool
refuses to fill password/card fields on a production-looking host.

### 5. Gate the repo
Call `gate_repo` on the project folder. It proves README claims against code:
"AI-powered" needs a model call, "N tests" needs N tests, no `href="#"`,
no fake async, no random numbers as metrics, no committed `CLAUDE.md`/
`.cursorrules`, no single giant commit, run steps present.
Anything marked UNBACKED in `judge_qa` is a question a judge will ask that
you cannot yet answer from the repo: fix the repo or write the honest answer.

### 6. Report
Paste the real PASS/FAIL, counts, and `not_checked`. If something is
mocked, say so in the README. Never write "100% working" or "no bugs".

## Where the rules come from
`list_rules` shows every rule and its source: distilled from 8 MIT-licensed
rule libraries plus the public rule catalogue of impeccable (Apache-2.0),
each credited in `docs/CREDITS.md`. Rules marked `gate_measured` are
checked in a real browser; the rest only guide generation. Where two
libraries disagree the rule carries `conflicts_with`: follow the brief.

## Limits you must say out loud
- `gate_page` renders one URL; flows are only as good as the steps you script in `gate_flow`.
- The slop calibration is trained on a 545-site crawl: it measures
  similarity to roast-list templates, not "AI-made". The same signals did
  NOT predict hackathon winners (AUC 0.53).
- Facts are checked for having a source, not for being true.
