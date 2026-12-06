# Round 6 raw data

What `docs/AB-RESULTS.md` round 6 is computed from. `python benchmarks/ab/rebuild_r6.py` rebuilds the table.

- `runs/<request>/<A|X|P>/`: the page (`index.html`), the model run (`run.json`: cost, time), the axe-core result
  (`axe.json`), the Impeccable result and the prompt. A = Haiku alone, X = Haiku asked for WCAG 2.2 AA,
  P = Haiku with Polira, same ask.
- `judge-r6-opus.json`, `judge-r6-sonnet.json`: blind verdicts (left or right); `key-r6.json`: which side was which.
- `prompts.tsv`, `metrics.json`, `axe-summary.json`: the 24 requests and the measurements.

Rounds 1 to 5 raw runs are not included. Run IDs inside `run.json` are the model session IDs, nothing else.
