---
name: slopgate-verify
description: Verify AI-written code and pages before they ship, through the SlopGate MCP server. Use before any git commit or git push, when a page or landing has changed, when a bug report lands, or when asked to check whether something is slop or a real bug.
---

# SlopGate verify-before-ship

SlopGate is a deterministic checker, not a judge of taste. It proves
things with evidence: a bug report is CONFIRMED only when the PoC
crashes in a sandbox with a causal link to the cited code; a page is
slop only when distilled recurring patterns fire against it, with the
exact evidence quoted. The assistant (Claude Code / Codex) calls the
tools; the core does the proving. Never invent a verdict — if a tool
returns `core_unavailable` or an error, say so and stop.

## Setup

The MCP server must be connected first — see
`docs/mcp-client-setup.md` §3 (Claude Code) or §4 (Codex). The tools
this skill uses are `audit_report`, `verify_claims`, `reproduce_poc`,
`propose_fix`, `list_verdicts`, `diagnose_slop`, `remediate_slop`. The
server has 18 in all; the gate tools (`gate_page`, `gate_flow`,
`gate_repo`, `audit_site`, `design_brief`, `list_rules`) belong to the
`slopgate-gate` skill, and the five session tools (`session_audit`, `code_scan`,
`backup_clone`, `verify_changes`, `apply_clone`) to the `slopgate-fix` skill.

## The loop

### 1. What changed?

```bash
git status --porcelain
git diff --cached --name-only   # what is about to be committed
```

### 2. Pages / landing / HTML changed → diagnose, then remediate

For every changed `.html` file (or a URL, if the page is already live):

1. Call `diagnose_slop` with the file's HTML (or the URL — static
   fetch only, 15s timeout, 1MB cap, no JS rendering; paste rendered
   HTML for JS pages).
2. Read the score and band honestly:
   - **0–9 "some slop markers" or lower** — note the markers, fix
     what is cheap, ship.
   - **≥30 "reads as slop"** — do not ship as-is. Call
     `remediate_slop` on the same HTML: it removes what is safe to
     remove (chatbot leftovers, fake testimonials, bait lines,
     leading emojis) and re-scores. The rest comes back as
     `still_needs_human` — each marker with the action it needs
     (real numbers, real product imagery, a real palette, rewritten
     copy). Do those, or say plainly they are not done.
3. Never replace removed slop with invented copy, numbers, or
   imagery. Removal only; premium needs the human steps
   (`docs/REMEDIATION.md`).

Real numbers from the demo (`docs/VIBE-CODING.md`): a slop-stuffed
page went **34/100 "reads as slop" (9 markers) → 15/100 "some slop
markers" (4 markers)** after automated remediation; the purple
gradient, hype copy, delve/em-dash copy and missing product shot
still needed a human.

### 3. Code changed and a bug report exists → audit it

For a report claiming a bug in the changed code, call
`audit_report` with the report text, the repo URL (or local
`repo_path`) and the **pinned commit**. The verdicts:

- **CONFIRMED** — the PoC reproduced in the sandbox with a causal
  link to the cited code. Call `propose_fix`, apply the patch +
  regression test, re-run the suite. Ship the fix with the report.
- **HALLUCINATED** — a core claim is deterministically disproved
  (file/function/commit does not exist at the pinned commit). Do not
  spend human time on it; say what does not exist.
- **DUPLICATE** — a near-duplicate past report already covers it.
  Point at the original.
- **UNCONFIRMED** — the PoC did not reproduce, could not run, or
  crashed without a causal link. Say why; do not upgrade it to
  CONFIRMED on vibes.

Real numbers from the demo: the seeded py-buggy `divide()` report
audits **CONFIRMED, confidence 1.0 (4/4 checks)**, with a guard patch
and **7 passed** tests; the fake `verify_token_v2` report audits
**HALLUCINATED**.

### 4. Ship or stop

- Ship when: no CONFIRMED bug is left unfixed in the change, and no
  page scores "reads as slop" without its human steps done or
  explicitly deferred in the commit message.
- Stop and tell the human when: a tool is unavailable, a verdict is
  UNCONFIRMED and the reason is unclear, or the fix's regression
  test fails.

## Automation

The same loop runs automatically on every `git commit` / `git push`
via the hook in `claude-code/hooks/verify-on-ship.sh` (PreToolUse on
Bash). It is **advisory only**: it prints the diagnosis to stderr and
never blocks the commit. Install it by copying
`claude-code/settings.json` into your Claude Code settings (replace
the repo path in it with your own). See `docs/VIBE-CODING.md` for the demo.
