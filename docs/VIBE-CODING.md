# Vibe coding in Claude — SlopGate verify-on-ship

AI-written code ships fast and unverified. SlopGate makes the Claude
loop better by putting a deterministic check between "Claude wrote it"
and "it landed": every changed page is diagnosed for slop, every bug
report is audited with a sandboxed reproduction, and nothing ships on
a vibe alone. The assistant calls the tools; the core proves things.

## The loop

```
Claude writes code / a page
        │
        ▼
verify-before-ship (Skill: claude-code/skills/slopgate-verify/SKILL.md)
  ├─ HTML changed?  → diagnose_slop → remediate_slop → human steps
  └─ Bug report?    → audit_report (pinned commit) → propose_fix → suite
        │
        ▼
ship — or stop, with the verdict and the reason in the open
```

The Skill tells Claude Code / Codex what to run and when. The hook
(`claude-code/hooks/verify-on-ship.sh`, PreToolUse on Bash) runs the
page half of the loop automatically on every `git commit` / `git
push`. It is **advisory only**: it prints the diagnosis to stderr and
always exits 0 — it never blocks a commit. If the MCP server cannot
start or the check times out, it says the check was skipped and the
ship proceeds.

## Install

1. Connect the MCP server — `docs/mcp-client-setup.md` §3 (Claude
   Code) or §4 (Codex). The Skill and the hook both call it over
   stdio; without it they print "check skipped" and do nothing else.
2. Skill: copy `claude-code/skills/slopgate-verify/` into your Claude
   Code skills directory (or keep it in the repo — Claude Code reads
   project skills from `.claude/skills/`; the repo ships it under
   `claude-code/skills/` so it travels with the project).
3. Hook: copy `claude-code/settings.json` into your Claude Code
   settings (project `.claude/settings.json` or `~/.claude/settings.json`)
   and **replace `<path-to-slopgate>` with the folder you cloned the repo into**. Verify with
   `/hooks` in Claude Code.

## Demo — real output, 2 Dec 2026

`./claude-code/demo-verify-on-ship.sh` runs the whole loop against
the real MCP server (no mocks). It builds a temp git repo, stages a
slop-stuffed page, fires the hook with a synthetic `git commit`
PreToolUse event, then audits the seeded py-buggy demo repo. Measured
output:

```
=== A. Hook on 'git commit' with a slop page staged ===
SlopGate verify-on-ship: slop-page.html — slop 34/100 (reads as slop),
9 marker(s): comment-bait-cta, engagement-bait-closer, emoji-opener,
hype-superlative, purple-gradient, delve-emdash-copy,
chatbot-leftover, no-product-shown, placeholder-testimonial —
reads as slop; run remediate_slop (or fix the human steps) before
shipping.
(hook exit: 0 — advisory only, never blocks)

=== A2. Hook on 'git commit' with a clean page staged too ===
SlopGate verify-on-ship: clean-page.html — slop 0/100 (mostly human),
0 marker(s)
SlopGate verify-on-ship: slop-page.html — slop 34/100 (reads as slop),
9 marker(s): ... — reads as slop; run remediate_slop (or fix the
human steps) before shipping.
(hook exit: 0)

=== B. Audit through the MCP server: seeded py-buggy repo ===
divide() report -> CONFIRMED (confidence 1.0)
  fix: patch present=True, tests_passed=True,
  output='.......  [100%]\n7 passed in 0.02s'
  receipt: signature present=True
verify_token_v2 report -> HALLUCINATED
```

What each part proves:

- **A:** the hook fires on `git commit`, finds the staged HTML, and
  diagnoses it through the MCP server — 34/100, 9 markers, with the
  remediation pointer. Exit 0: the commit is not blocked.
- **A2:** a clean page scores 0/100 "mostly human" and is reported as
  such; the slop page is still flagged in the same ship. The hook
  checks every changed HTML file, not just the first.
- **B:** the audit half of the loop — a real bug report on the seeded
  demo repo audits CONFIRMED with a guard patch, 7 tests passing and
  an Ed25519-signed receipt; a fake report audits HALLUCINATED. Same
  tools Claude Code calls from the Skill.

## What the loop does not do

- It does not block a commit or push. A human can ship a 34/100 page
  or a CONFIRMED bug; the loop only makes sure the verdict was seen.
- It does not fix pages by itself. `remediate_slop` removes what is
  safe to remove; the human steps (real numbers, real product
  imagery, a real palette, rewritten copy) are listed, not done —
  see `docs/REMEDIATION.md`. Measured on the demo page: automated
  remediation took it from **34/100 "reads as slop" (9 markers) to
  15/100 "some slop markers" (4 markers)**; the remaining four
  markers still needed a human.
- It does not audit code without a report. If there is no bug report
  to check, the code half of the loop has nothing to run — the Skill
  says so rather than inventing a report.

## Files

| File | What it is |
|---|---|
| `claude-code/skills/slopgate-verify/SKILL.md` | The Skill: the verify-before-ship loop, when to run each tool, the verdict meanings, ship/stop rules. |
| `claude-code/hooks/verify-on-ship.py` | The hook: PreToolUse payload in, MCP `diagnose_slop` per changed HTML file, advisory to stderr, always exit 0. |
| `claude-code/hooks/verify-on-ship.sh` | Wrapper: resolves the MCP venv python. |
| `claude-code/settings.json` | Claude Code hooks config snippet (replace `<path-to-slopgate>`). |
| `claude-code/demo-verify-on-ship.sh` | The demo above; leaves its temp repo in `/tmp/slopgate-ship-demo-<pid>`. |
| `docs/mcp-client-setup.md` | MCP setup for Claude Desktop, Claude Code and Codex, including the 7th tool `remediate_slop`. |
