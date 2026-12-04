# SlopGate MCP setup — Claude Desktop, Claude Code & Codex

SlopGate as an MCP server: connect it to your Claude subscription (or to
Codex) and audit a bug report — or diagnose a slop-looking page — from
inside the assistant, whenever you ship. The assistant calls the tools;
the deterministic core does the proving.

Server name: `slopgate`. Transport: **stdio** (default, for Claude
Desktop/Code and Codex). An HTTP/SSE transport exists for
Docker/Kubernetes — see "Running in Docker" below; Claude Desktop/Code
and Codex do not need it.

> **State at HEAD (4 Dec 2026):** the server registers **13 tools**
> (counted from the `@server.tool()` decorators in
> `mcp-server/server.py`), 1 resource and 1 prompt. The audit pipeline
> (parser → evidence → reproducer → fixer → judge) runs locally through
> these tools; the hosted broker at https://slopgate-api.vercel.app is
> a separate front door to the same core. `diagnose_slop` uses the real
> corpus: **146 examples analysed, 32 recurring patterns** (v1: 117 / 23;
> v2: 29 / 9), plus a labeled corpus of **47 items (31 slop / 16 real)**
> checked 2 Dec 2026; the two counts are never added together. The
> example sessions below use the seeded `demo-repos/py-buggy` at commit
> `393209fa839db43fb88263b689a10e903e029846` and are dated 2 Dec 2026.

## 0. Claude Code plugin (easiest)

The repo is a Claude Code plugin marketplace (`.claude-plugin/plugin.json`,
`.claude-plugin/marketplace.json`):

```
/plugin marketplace add vaibhav4046/slopgate
/plugin install slopgate@slopgate
```

It needs [uv](https://docs.astral.sh/uv/) on PATH: the plugin starts the
MCP server with `uv run`, which installs the Python packages on first
start. You get the 13 tools plus the skills in `claude-code/skills/`
(`slopgate-verify`, `slopgate-gate`). The manual setups below are for
Claude Desktop, Codex, or a Claude Code install without the plugin.

## 1. Install (once)

```bash
cd ~/workspace/slopgate/mcp-server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Check it answers:

```bash
.venv/bin/python server.py --core-status   # JSON: what of the core has landed
.venv/bin/python test_stdio.py             # full stdio smoke test (should PASS)
```

## 2. Claude Desktop — config

Edit your Claude Desktop config file:

- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`

Add SlopGate under `mcpServers` (copy-paste; **replace `/home/hatch`
with your own home directory** — the paths below are from the dev VM):

```json
{
  "mcpServers": {
    "slopgate": {
      "command": "/home/hatch/workspace/slopgate/mcp-server/.venv/bin/python",
      "args": ["/home/hatch/workspace/slopgate/mcp-server/server.py"],
      "env": {}
    }
  }
}
```

Then **fully quit and restart Claude Desktop** (not just close the
window). Open a chat and check it connected: ask "What tools does
SlopGate have?" — Claude should list the 13 tools below. If it does
not appear, check the paths exist and restart again; Claude logs MCP
errors to its app logs.

## 3. Claude Code — config

From a terminal (same replacement of `/home/hatch` with your home):

```bash
claude mcp add slopgate -- /home/hatch/workspace/slopgate/mcp-server/.venv/bin/python /home/hatch/workspace/slopgate/mcp-server/server.py
```

Or add it to the project's `.mcp.json` so the whole team gets it:

```json
{
  "mcpServers": {
    "slopgate": {
      "command": "/home/hatch/workspace/slopgate/mcp-server/.venv/bin/python",
      "args": ["/home/hatch/workspace/slopgate/mcp-server/server.py"]
    }
  }
}
```

Then in Claude Code run `/mcp` and check `slopgate` shows as connected.

## 4. Codex — config

Codex takes the same stdio server. Two ways in (same replacement of
`/home/hatch` with your home):

**CLI:**

```bash
codex mcp add slopgate -- /home/hatch/workspace/slopgate/mcp-server/.venv/bin/python /home/hatch/workspace/slopgate/mcp-server/server.py
```

**Config file** — `~/.codex/config.toml` (user scope) or
`.codex/config.toml` in the project (project scope):

```toml
[mcp_servers.slopgate]
command = "/home/hatch/workspace/slopgate/mcp-server/.venv/bin/python"
args = ["/home/hatch/workspace/slopgate/mcp-server/server.py"]
startup_timeout_sec = 30
tool_timeout_sec = 300
```

The `audit_report` tool can take over a minute on a real repo (clone +
sandbox reproduction), so the 300s tool timeout matters — the Codex
default is shorter. Check it connected with:

```bash
codex mcp list   # slopgate should appear, with its 13 tools
```

Then ask Codex to audit a report the same way as in §5 below — the
tool names and behaviour are identical in Claude Code and Codex.

## 5. The tools

| Tool | What it does |
|---|---|
| `audit_report` | **The main one.** Takes a report + repo URL + commit, runs the full pipeline (parse → deterministic evidence → sandboxed reproduction → dedup → fixer → judge) and returns `CONFIRMED` / `UNCONFIRMED` / `HALLUCINATED` / `DUPLICATE`, with an evidence summary, reproduction result, the proposed fix (if reproduced) and the Ed25519-signed receipt. |
| `verify_claims` | Deterministic evidence check only — no LLM. Checks file / function / commit / version claims against the repo at the pinned commit: `EXISTS` or `MISSING`, with paths and line numbers. A report citing a function that does not exist dies here in seconds. |
| `reproduce_poc` | Runs a proof-of-concept in the sandbox (20s timeout, no network, temp dir only). Returns exit code, stdout/stderr and whether it crashed. |
| `propose_fix` | For a reproduced bug: drafts a minimal patch + regression test, runs the test suite on the changed files, reports whether it passes. Draft only — never applied to the repo by the tool. |
| `list_verdicts` | Past verdicts with receipts from the server's local ledger (newest last; optional verdict filter). |
| `diagnose_slop` | Diagnoses why a page reads as AI slop, marker by marker. Input: a URL or raw HTML. Each finding has the marker, the exact evidence, why it reads as slop, and the fix at the root — plus the **quality summary** (see §7). |
| `remediate_slop` | Removes what can be removed safely from a slop page (chatbot leftovers, fake testimonials, comment/engagement bait, leading emojis) and re-scores it. Everything else is reported as `still_needs_human` with the action each marker needs — never pretended fixed, never replaced with invented copy. See `docs/REMEDIATION.md` and §8. |
| `audit_site` | Claim-vs-behaviour audit in a real browser: reads what each page promises and does it (reload, send, click, scroll at 375/768/1440 px). `read_only` never types, submits or clicks. |
| `gate_page` | Ship gate for one page (URL or HTML) at 3 widths: dead links, script errors, sideways scroll, missing basics, template fingerprints, unbacked numbers. |
| `gate_flow` | Runs scripted steps (for example login or checkout) in a browser and reports failed steps and dead clicks. |
| `gate_repo` | Checks a repo's README claims against its code. |
| `design_brief` | Turns real facts (audience, job, one sourced number) into three divergent design directions. |
| `list_rules` | The 253-rule catalogue; with `html`, returns only the rules that page can break (`slopgate/rules_select.py`). |

Also available: resource `slopgate://verdicts` (the verdict ledger) and
prompt `audit_report_prompt` (a fill-in audit template).

**What the server never does:** it never invents a verdict. If the core
package has not landed yet for a tool, that tool returns
`status: "core_unavailable"` and says so plainly.

## 6. Example session — auditing a report

Real output from the stdio smoke test (`mcp-server/test_stdio.py
--full`, 2 Dec 2026): the seeded demo repo `demo-repos/py-buggy` at
the pinned commit `393209fa839db43fb88263b689a10e903e029846` (one real
planted bug: `divide()` with no zero guard). You paste a report;
Claude calls `audit_report`.

**You:**
> Audit this report against the py-buggy demo repo at commit
> 393209fa…:
> "The `divide()` function in `py_buggy/calc.py` crashes with
> ZeroDivisionError when the divisor is zero."

**Claude (via `audit_report`):**
> **Verdict: CONFIRMED** (confidence 1.0 — 4/4 checks passed)
> - Evidence: commit exists, `py_buggy/calc.py` exists, `divide`
>   defined in `py_buggy/calc.py:20`.
> - Reproduction: the PoC crashed in the sandbox — `ZeroDivisionError:
>   division by zero`, exit code 1, traceback reaches the cited file
>   (causal link, not just any crash).
> - Fix (draft, tests pass — 7 passed): a guard raising
>   `ValueError("division by zero")`, plus a regression test asserting
>   the raise.
> ```diff
>  def divide(a, b):
> +    if b == 0:
> +        raise ValueError("division by zero")
>      return a / b
> ```
> - Receipt: Ed25519-signed, hash-chained (`signature_hex` in the
>   receipt; verify offline).

**You (same repo, a fake report):**
> "The `verify_token_v2()` function in `buggy.py` does not validate
> token expiry."

**Claude (via `audit_report`):**
> **Verdict: HALLUCINATED** — `verify_token_v2` does not exist at the
> pinned commit (no definition or mention found in the repo). No human
> time needed; the reproducer was not even run, because the evidence
> already disproved the report.

## 7. Example session — diagnosing slop

**You:**
> Diagnose this page: `<html><body><h1>Unlock the power of synergy</h1></body></html>`

**Claude (via `diagnose_slop`) — real output, 2 Dec 2026:**
> **Slop score 7/100 — "some slop markers"**, 2 of 32 markers found.
>
> **Quality summary:** 146 examples analysed in total across two
> same-day samples (117 (v1) + 29 (v2)), 32 recurring patterns
> distilled; each counted pattern verified across at least 2
> independent examples within its own sample. Labeled corpus: 47
> items (31 slop / 16 real, checked 2026-12-02); a re-labeling of
> overlapping sources, not added to the 146.
>
> **1. 'Delve' and em-dash-heavy copy** — evidence: `phrase: 'unlock
> the power'`. Seen in 5 of 117 analysed examples. Why it reads as
> slop: these words are rare in human writing and everywhere in model
> output. Fix at the root: short, direct sentences in the founder's
> own words. Say what the product does, in plain verbs.
>
> **2. No product shown** — evidence: `no image, video, canvas or
> embedded demo element in the page`. Seen in 5 of 29 analysed
> examples. Why: a page that never shows the thing it sells reads as
> generated. Fix: a screenshot or recording of the actual product,
> even if it is ugly. Real beats pretty.

**How the quality summary works:** the engine scores against
**distilled recurring-pattern signatures**, not raw examples — a pattern
only enters the corpus when it recurs across independent examples
(threshold: at least max(3, 2%) of analysed examples within its own
sample). The tool reports the true numbers the engine gives it — never
a billion, never invented. If a count is not reported, the tool says so
instead of claiming a number. Every finding also carries its
per-marker recurrence ("seen in X of Y analysed examples") and, where
a labeled corpus item exhibits the marker, dated labeled examples
with verbatim quoted evidence.

**Limits:** a URL is fetched as static HTML only (15s timeout, 1MB cap,
no JavaScript rendering). For a JS-rendered page, paste the rendered
HTML instead.

## 8. Example session — remediating slop

**You:**
> Remediate this page: [a page with a purple gradient hero, a 🚀
> opener, "As an AI language model…" leftovers, fake "John Doe"
> testimonials and "Comment 'LINKS'" bait]

**Claude (via `remediate_slop`) — real output, 2 Dec 2026:**
> **Before: 34/100 — "reads as slop"** (9 markers). **After: 15/100
> — "some slop markers"** (4 markers).
> - Removed: chatbot leftovers, fake testimonials, comment bait,
>   engagement bait, the leading emoji (8 changes).
> - Still needs a human: hype superlative, purple gradient,
>   delve/em-dash copy, no product shown — each with the action it
>   needs. Nothing was invented to replace what was removed.
>
> Automated removal gets a page from slop to clean; premium needs the
> human steps. The full 32-marker map is in `docs/REMEDIATION.md`.

## 9. Running in Docker (SSE transport)

For containers, stdio is not available, so the server also speaks
HTTP/SSE (`GET /sse`, `POST /messages/`, default port 8001):

```bash
# From the repo root:
docker build -f mcp-server/Dockerfile -t slopgate-mcp .
docker run --rm -p 8001:8001 slopgate-mcp
# Check: curl http://localhost:8001/sse  ->  event: endpoint, data: /messages/?session_id=...
```

Or without Docker:

```bash
.venv/bin/python server.py --transport sse --host 0.0.0.0 --port 8001
```

The Dockerfile uses `python:3.12-slim`, a non-root `slopgate` user, and
runs the server with `--transport sse`. Keep a `.dockerignore` at the
repo root (excludes `.venv`, `__pycache__`, `.git`) so the build
context stays small (~1MB, not ~700MB).

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| Claude Desktop shows no `slopgate` tools | Paths in the JSON are wrong, or Claude was not fully restarted. Run `.venv/bin/python server.py --core-status` in a terminal to check the server starts. |
| `status: "core_unavailable"` | That part of the core has not landed yet in this checkout. `server.py --core-status` lists exactly what is missing. Nothing was faked. |
| `audit_report` says HALLUCINATED on a real bug | Check the report text: the parser treats every `name(` in the text — including inside the pasted PoC — as a function claim. A PoC that calls a stdlib helper (e.g. `Path(...)`) will be read as a claim that helper exists in the repo. Keep PoC calls to repo functions, or paste the PoC via `reproduce_poc` instead. |
| `diagnose_slop` finds nothing | The page genuinely has none of the 32 distilled markers. The quality summary will still show the real corpus numbers (146/32) — if it shows 0 signatures instead, the corpus files are missing from this checkout; `diagnose_slop` then falls back to the engine's 15 seed markers and says so. |
| SSE port already in use | Pick another port: `--port 8002`. |
| Codex times out on `audit_report` | Raise `tool_timeout_sec` in `~/.codex/config.toml` (see §4) — a real audit clones a repo and runs a sandboxed reproduction, which can take over a minute. |

## 11. Verify-on-ship: the vibe-coding loop

Config alone does not make vibe coding better — the check has to run
before code lands. `claude-code/` ships the loop: a Skill
(`slopgate-verify`) that tells Claude Code to audit every changed file
through the MCP server before committing, and a `PreToolUse` hook that
runs the same check automatically on `git commit` / `git push`
(advisory only — it prints the verdict, it never blocks the commit).
See `docs/VIBE-CODING.md` for the loop and the real demo output.
