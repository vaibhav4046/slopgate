---
name: slopgate-fix
description: De-slop a real project that a Claude Code session already worked on. Audits what the session claimed against its transcript, finds fake/placeholder/stub code with file:line, asks about a backup, fixes in a clone, proves each change with a before/after verify, and only then applies to the original. Use when asked to "clean up", "make it real", "audit what the AI did", or before shipping AI-built work. Runs through the SlopGate MCP server (session_audit, code_scan, backup_clone, verify_changes, apply_clone).
---

# slopgate-fix: audit, back up, fix in a clone, verify, apply

Goal: turn work that LOOKS done into work that IS done, with evidence for every
change. The rules below are enforced by the tools; do not argue around them.

## 0. Ground rules
- The audit comes first and changes nothing.
- Never edit the original. All edits go under the clone's `work/` folder.
- Never claim a fix the verify step did not show. Never claim "perfect" or
  "no bugs": report what was checked and what was NOT checked (every tool
  returns `not_checked`).
- No fabricated content to fill a stub. If the right behaviour is unknown, say
  so and ask, or remove the fake feature and tell the user what was removed.

## 1. Audit (read-only, no questions needed)
1. `session_audit` with `project_path` set to the project (add `transcript_path`
   or `session_id` if the user names a session; otherwise the newest transcript
   is used). Read the verdicts: CONTRADICTED and UNSUPPORTED claims are the work
   to redo; STALE means "re-run the tests, files changed since".
2. `code_scan` on the project. Group findings by file. error = pretends to work;
   warn = probably unfinished.
3. Show the user ONE short summary: counts per verdict, top findings with
   `file:line`, and what was not checked. Do not start fixing yet.

## 2. Ask before touching anything
Use AskUserQuestion. Ask exactly this:
- "Make a backup and work on a clone first?" Options: "Yes, backup + clone (Recommended)" / "No, edit in place".
If the user says no, still do not skip verification; edit in place only on their
explicit yes, and say plainly that restore will not be available.
Also ask for the test command (e.g. `python -m pytest -q`, `npm test`) unless
it is obvious from the repo; it will be run on both copies.

## 3. Backup and clone
`backup_clone` on the project. Tell the user the `session_dir`. From here on,
edit only files under `<session_dir>/work/`.

## 4. Fix, smallest honest change first
For each finding, in order of severity:
- Stub function: implement it for real from the surrounding code and tests, or,
  if the intent is unknowable, delete the dead path and say so.
- Test that asserts nothing: add the assertion the test name promises, or delete
  the test. A deleted test is reported, not hidden.
- Swallowed exception: handle or log it; keep the intent.
- Fake async / random metric / dead link / empty handler: wire it to the real
  action or remove the control. Do not leave a decorative control.
- Claims in docs or UI that the code does not back: change the claim, not the
  code, unless the user wants the feature.
- After each batch run the tests in `work/`.

## 5. Verify (this is the proof, not a formality)
`verify_changes` with `session_dir` and the `test_command`. Report:
- findings fixed / introduced / remaining (matched by file+rule+text)
- the test result on backup vs clone
- every changed file that had NO finding before. For each, say in one line why
  it changed, or revert it in `work/` and re-verify. Unrequested changes are the
  most common way a "cleanup" breaks things.
If `gate.pass` is false, fix it in `work/` and verify again. Never use
`force` without the user's explicit yes.

## 6. Apply only on a yes
`apply_clone` with `mode="plan"`: show the exact list of files that would be
copied. Ask the user (AskUserQuestion) "Apply these N files to the original?".
On yes: `mode="apply"`. The tool refuses if the original changed since the
backup or the backup no longer matches its manifest; report a refusal as is.
If the user later wants it undone: `mode="restore"`.

## 7. Close with evidence
List: what the session claimed that was not true, what you changed (file:line),
the verify numbers, the test result, what remains and what was not checked.
