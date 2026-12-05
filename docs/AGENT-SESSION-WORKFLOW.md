# SlopGate inside Claude Code: audit, back up, fix in a clone, verify, apply

For people who run Claude Code sessions and do not care about the hosted dashboard: install the plugin and run
`/slopgate:fix` in a project a session already worked on. Everything below runs locally on your machine.

## What it does, in order

| Step | Tool | What you get |
|---|---|---|
| 1. Audit the session | `session_audit` | Reads the session transcript (`~/.claude/projects/<project>/<id>.jsonl`) and checks what the assistant *said* against what the transcript *shows*: "all tests pass", "created `x.py`", "added `foo()`", "pushed", "deployed", "verified". Each claim gets SUPPORTED, UNSUPPORTED, CONTRADICTED, STALE or UNCHECKABLE, with transcript line numbers. |
| 2. Scan the code | `code_scan` | Fake and placeholder code with `file:line`: empty or NotImplemented functions, functions returning a fixed literal, swallowed exceptions, tests that assert nothing, `assert True`, skipped tests, `href="#"`, empty click handlers, fake `setTimeout` success, `Math.random()` shown as a metric, lorem ipsum, TODO/FIXME. |
| 3. Ask, then back up | `backup_clone` | The skill asks you first. Copies the project twice into `<parent>/.slopgate/<name>-<time>/`: `backup/` (never edited) and `work/` (the clone), with a sha256 manifest. |
| 4. Fix in the clone | (Claude edits `work/`) | The original is untouched. |
| 5. Prove it | `verify_changes` | Findings fixed / introduced / remaining, matched by file + rule + source text (not line number); every changed file that had *no* finding before (so unrequested edits are visible); your test command run on backup and on clone. `gate.pass` is false if the clone adds error-level findings or fails tests. |
| 6. Apply | `apply_clone` | `plan` shows what would be copied. `apply` re-checks that the backup still matches its manifest, that your original has not changed since the backup, and that the verify gate passes; deletions need `allow_delete`. `restore` puts the original back. |

## Rules the code enforces (tests in `backend/tests/test_code_workflow.py`, `mcp-server/test_code_workflow.py`)

- the original is never written before `apply_clone(mode="apply")`
- apply refuses if the original changed after the backup (it would overwrite newer work)
- apply refuses if the backup folder no longer matches its manifest
- apply refuses when the clone introduces new error-level findings (only `force=true` overrides that)
- restore returns every backed-up file byte for byte and removes only files that apply added
- drive roots and projects over 20,000 files or 500 MB are refused; `node_modules`, `.git`, build output and `.claude` are never copied

## Measured on a real session (this project's own build)

`scripts/session_audit_report.py` on the 167 MB transcript of the session that built SlopGate itself
(35,486 events, 1,726 tool calls), result in `docs/SESSION-AUDIT-BUILD.json`:

- 74 claims found: 61 SUPPORTED, 5 STALE, 8 UNSUPPORTED, 0 CONTRADICTED
- the 8 UNSUPPORTED are claims no single test run in the transcript backs: totals such as "349 / 364 / 366 passed" that the
  transcript never printed as one run (they may be sums of runs or runs outside the transcript; the audit cannot tell and says so)
- found while testing the auditor on this transcript: counting a run by command text missed runs read back from log files,
  "nothing is pushed" was read as a claim, and a `sed` command containing the words "git push" counted as a push. All three
  are fixed and have regression tests; the first version of the auditor did not survive its first real transcript.

## Limits (the tools print these too)

- The audit checks claims against evidence in the transcript and folder. It does not judge whether a claim is *meaningful*.
- Claim extraction is pattern-based: claims phrased in other ways are missed. Sub-agent turns are skipped.
- `code_scan` reads Python (AST, exact lines) and JS/TS/Vue/Svelte/HTML (line patterns). Other languages are not scanned.
  It finds fake-looking code, not wrong business logic: your tests do that part.
- `verify_changes` runs your test command on this machine, inside the two copies.
- Windows, macOS and Linux are supported; nothing here needs a network.
