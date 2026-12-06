# One real session: Claude Haiku with Polira, accessibility

Recorded 6 Dec 2026. Claude Haiku 5.5 ran in Claude Code's headless mode, connected only to the hosted Polira
MCP endpoint (`https://slopgate-api.vercel.app/mcp`), with no user settings, no CLAUDE.md files and no skills,
the same clean setup as `benchmarks/ab/`. The request asked for WCAG 2.2 AA and for `hear_page`.

- `prompt.txt`: the exact request.
- `timeline.json`: every tool call, tool result and message, timed from the start, cleaned from Claude Code's
  `stream-json` output (account metadata dropped, long inputs and results cut at 1,500 characters).
- `index.html`: the page Haiku wrote. `shot-d.png` (1440 wide) and `shot-m.png` (390 wide): that page, full length, rendered with reduced motion.

| Time | Step |
|---|---|
| 3 s | `design_brief` returns a calm-medical direction, genome `l1rj22ko-0tq`; `find_images` returns 2 photos |
| 55 s | Haiku writes `index.html`, with placeholders for facts it did not have (address, hours, fees) |
| 72 s | `check_site` pass 1: 7 findings, design score 89 |
| 76 s | `hear_page`: no problems (Haiku said this call used a shortened copy of the page) |
| 126 s | pass 2: 2 findings, score 96 |
| 164 s | pass 3: 1 finding, score 98 (the card note, which Haiku judged already met) |
| 180 s | `hear_page` on the full final page: no problems |
| 185 s | done, 12 turns, $0.079 |

Measured afterwards with axe-core 4.14.1 (WCAG A and AA rules): 0 violations at 390×844; 0 at 1440×900 once
the page is scrolled through or with reduced motion on. Straight after load at 1440×900, axe flags 5 paragraphs
at the bottom edge of the screen whose scroll-driven fade-in is part-way done (our muted colour at about 79%
opacity). This is one run, not a benchmark; the benchmark is in `benchmarks/ab/` and `docs/AB-RESULTS.md`.
