# Round 7: held-out requests, three arms plus a re-run

24 new one-line requests (`prompts.tsv`), committed in `d358577` before any run. Every arm is Claude Haiku building the
page from the request, asked for WCAG 2.2 AA, at most 3 passes.

| arm | what it had |
|---|---|
| X | nothing |
| Y | axe-core as a command (`axe.sh`, `axe_cli.py`), run in a loop |
| P | Polira over MCP (design_brief, find_images, check_site, hear_page), held-out |
| Q | the P recipe re-run after a code fix made on seeing P's failures: **not held-out** |

Files: `runs/<id>/<arm>/` holds `index.html`, `prompt.txt`, `run.json` (Claude Code's record: turns, time, cost),
`axe.json` (axe-core at 600 ms after load, the round 1-6 protocol), `axe-settled.json` (3 s) and `axe-scrolled.json`
(after scrolling the page) for X, Y and P, `impeccable.json`, `hear.json`. `judge-PY-*.json` (Opus) and `judge-PX-*.json`
(Sonnet) are the blind verdicts, `key.json` is the unblinding key.

Rebuild:

```
python benchmarks/ab7/summarize.py        # clean pages, failing elements, cost, time, exact tests, rules, Impeccable
python benchmarks/ab7/judge_summary.py    # blind design verdicts, both orders
```

Reproduce a run: `run_one.sh <X|Y|P|Q> <id>` (P and Q need the Polira backend on 127.0.0.1:8000), then
`AB_DIR=benchmarks/ab7 AXE_JS=web/node_modules/axe-core/axe.min.js python benchmarks/ab/axe_measure.py X Y P Q`.
`shots_pairs.py` makes the screenshots and the side-by-side pairs, each pair in both orders.

Result in one line: asked 15 of 24 clean, axe-core loop 24, Polira 22 (24 after the fix), and no design preference
either way. Read `docs/AB-RESULTS.md`, round 7, for what that does and does not show.
