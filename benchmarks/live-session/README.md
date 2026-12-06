# One real session: Claude Haiku with Polira

Recorded 6 Dec 2026. Claude Haiku 5.5 ran in Claude Code's headless mode, connected only to the hosted Polira
MCP endpoint (`https://slopgate-api.vercel.app/mcp`). It ran with no user settings, no CLAUDE.md files and no
skills, the same clean setup as `benchmarks/ab/`.

- `prompt.txt`: the exact request.
- `timeline.json`: every tool call, tool result and message, each timed from the start. It was cleaned from
  Claude Code's `stream-json` output, which drops account metadata and cuts long tool inputs and results short.
- `index.html`: the page Haiku wrote.
- `shot-d.png` (1440×900) and `shot-m.png` (390×844): that page, rendered.

What happened, from `timeline.json`:

| Time | Step |
|---|---|
| 2 s | `design_brief` returns a botanical direction, genome `i6tmft3p-069` |
| 17 to 19 s | `find_images` three times (bouquet, wedding flowers, leaf macro) |
| 42 s | Haiku writes `index.html` |
| 61 s | `check_site` pass 1: 5 findings, design score 94 |
| 92 s | pass 2: 3 findings, score 96 |
| 116 s | pass 3: 2 findings, score 98 |
| 124 s | done, 15 turns, $0.032 |

Haiku judged that two of the pass-1 findings did not apply to this page, because the hero already had a photo,
and skipped them. They are visible in the timeline. This is one run, not a benchmark; the benchmark is in
`benchmarks/ab/` and `docs/AB-RESULTS.md`.
