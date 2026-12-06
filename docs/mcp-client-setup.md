# Polira MCP setup

## The design harness (remote, nothing to install)

The design-harness tools (`design_brief`, `find_images`, `check_site`, `hear_page`, `rate_design`) are served over remote MCP at `https://slopgate-api.vercel.app/mcp` (stateless Streamable HTTP, no sign-in).

- Claude Code: `claude mcp add --transport http polira https://slopgate-api.vercel.app/mcp`, or the plugin: `/plugin marketplace add vaibhav4046/slopgate`, then `/plugin install slopgate-remote@slopgate`.
- Cursor: in `~/.cursor/mcp.json`, `{ "mcpServers": { "polira": { "url": "https://slopgate-api.vercel.app/mcp" } } }`.

Polira was formerly SlopGate. The rest of this file covers the older local stdio server (`mcp-server/server.py`), built for the bug-report verifier and the page gate.

---

## Local MCP server setup — Claude Desktop, Claude Code & Codex

Polira as an MCP server: connect it to your Claude subscription (or to
Codex) and audit a bug report — or diagnose a slop-looking page — from
inside the assistant, whenever you ship. The assistant calls the tools;
the deterministic core does the proving.

Server name: `slopgate`. Transport: **stdio** (default, for Claude
Desktop/Code and Codex). An HTTP/SSE transport exists for
Docker/Kubernetes — see "Running in Docker" below; Claude Desktop/Code
and Codex do not need it.

> **State at HEAD (4 Dec 2026):** the server registers **18 tools**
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
start. If the first connection times out while packages download, run
`/mcp` and reconnect: the second start is fast. You get the 18 tools plus the skills in `claude-code/skills/`
(`slopgate-verify`, `slopgate-gate`, `slopgate-fix`). The manual setups below are for
Claude Desktop, Codex, or a Claude Code install without the plugin.

## 1. Install (once)

`<path-to-slopgate>` below is the folder you cloned this repo into, for
example `/home/you/slopgate` or `C:/Users/you/slopgate` (forward slashes
work on Windows too, and need no escaping in JSON).

**With [uv](https://docs.astral.sh/uv/) (recommended, same on every OS):**
the configs below start the server with `uv run`, which fetches the
Python packages. **Run it once by hand first**, because the first fetch
takes longer than the 30 seconds a client waits for a server to connect
(measured: a cold start timed out in Claude Code; a warm start answers
in about 2 seconds):

```bash
uv run --with-requirements <path-to-slopgate>/mcp-server/requirements.txt --with-requirements <path-to-slopgate>/backend/requirements.txt python <path-to-slopgate>/mcp-server/server.py --core-status
```

When that prints JSON, the packages are cached and the client connects
at once.

**With a plain venv:**

```bash
cd <path-to-slopgate>/mcp-server
python -m venv .venv
# macOS / Linux
.venv/bin/pip install -r requirements.txt -r ../backend/requirements.txt
# Windows
.venv\Scripts\pip install -r requirements.txt -r ..\backend\requirements.txt
```

The venv's Python is `.venv/bin/python` on macOS/Linux and
`.venv\Scripts\python.exe` on Windows. Use that path as `command` (and
`server.py` as the only arg) in place of the `uv` lines below.

**Browser tools** (`gate_page`, `gate_flow`, `audit_site`) drive a real
Chromium. Install it once, or those three tools return an error telling
you to:

```bash
uv run --with playwright playwright install chromium   # or: .venv/bin/playwright install chromium
```

Check the server answers (run from `mcp-server/` with the venv Python, or
prefix with `uv run --with-requirements requirements.txt --with-requirements ../backend/requirements.txt`):

```bash
python server.py --core-status   # JSON: which parts of the core loaded
python test_stdio.py             # stdio smoke test, should end "SMOKE TEST: PASS"
```

## 2. Claude Desktop config

Edit your Claude Desktop config file:

- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Linux: `~/.config/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`

Add Polira under `mcpServers`, replacing `<path-to-slopgate>`:

```json
{
  "mcpServers": {
    "polira": {
      "command": "uv",
      "args": ["run", "--quiet",
               "--with-requirements", "<path-to-slopgate>/mcp-server/requirements.txt",
               "--with-requirements", "<path-to-slopgate>/backend/requirements.txt",
               "python", "<path-to-slopgate>/mcp-server/server.py"]
    }
  }
}
```

Then **fully quit and restart Claude Desktop** (not just close the
window). Open a chat and ask "What tools does Polira have?". Claude
should list the 18 tools below. If it does not, check the path and that
`uv` is on PATH, then restart again; Claude logs MCP errors to its app
logs.

## 3. Claude Code config

From a terminal:

```bash
claude mcp add polira -- uv run --quiet --with-requirements <path-to-slopgate>/mcp-server/requirements.txt --with-requirements <path-to-slopgate>/backend/requirements.txt python <path-to-slopgate>/mcp-server/server.py
```

Or add it to the project's `.mcp.json` so the whole team gets it:

```json
{
  "mcpServers": {
    "polira": {
      "command": "uv",
      "args": ["run", "--quiet",
               "--with-requirements", "<path-to-slopgate>/mcp-server/requirements.txt",
               "--with-requirements", "<path-to-slopgate>/backend/requirements.txt",
               "python", "<path-to-slopgate>/mcp-server/server.py"]
    }
  }
}
```

Then in Claude Code run `/mcp` and check `slopgate` shows as connected.

## 4. Codex config

Codex takes the same stdio server.

**CLI:**

```bash
codex mcp add polira -- uv run --quiet --with-requirements <path-to-slopgate>/mcp-server/requirements.txt --with-requirements <path-to-slopgate>/backend/requirements.txt python <path-to-slopgate>/mcp-server/server.py
```

**Config file**: `~/.codex/config.toml` (user scope) or
`.codex/config.toml` in the project (project scope):

```toml
[mcp_servers.slopgate]
command = "uv"
args = ["run", "--quiet",
        "--with-requirements", "<path-to-slopgate>/mcp-server/requirements.txt",
        "--with-requirements", "<path-to-slopgate>/backend/requirements.txt",
        "python", "<path-to-slopgate>/mcp-server/server.py"]
startup_timeout_sec = 60
tool_timeout_sec = 300
```

`audit_report` can take over a minute on a real repo (clone plus
reproduction), so the 300s tool timeout matters; the Codex default is
shorter. Check it connected with:

```bash
codex mcp list   # slopgate should appear, with its 18 tools
```

Then ask Codex to audit a report the same way as in §6 below. The tool
names and behaviour are the same in Claude Code and Codex.

## 5. The tools

| Tool | What it does |
|---|---|
| `audit_report` | **The main one.** Takes a report + repo (git URL, local path, or a bundled demo such as `demo-repos/py-buggy`) + commit, runs the full pipeline (parse → deterministic evidence → reproduction → dedup → fixer → judge) and returns `CONFIRMED` / `UNCONFIRMED` / `HALLUCINATED` / `DUPLICATE`, with an evidence summary, reproduction result, the proposed fix (if reproduced) and the Ed25519-signed receipt. `CONFIRMED` needs a runnable PoC in a fenced code block; a report with no PoC can be at best `UNCONFIRMED`. The dedup store lives for the server session: a resubmission of a confirmed report comes back `DUPLICATE` when the prose is similar or the PoC code is identical, however the prose is reworded. Receipts are signed with one key per install, created on first use in `mcp-server/data/` (git-ignored). |
| `verify_claims` | Deterministic evidence check only — no LLM. Checks file / function / commit / version claims against the repo at the pinned commit: `EXISTS` or `MISSING`, with paths and line numbers. A report citing a function that does not exist dies here in seconds. |
| `reproduce_poc` | Runs a proof-of-concept in a subprocess with a 20s timeout, in a temp copy of the repo. On Linux with bubblewrap it also has no network and cannot write outside the temp dir. On Windows and macOS the network and filesystem are **not** blocked (the result's `containment` field says which applied), so only run PoCs you would run by hand. Returns exit code, stdout/stderr and whether it crashed. |
| `propose_fix` | For a reproduced bug: drafts a minimal patch + regression test, runs the test suite on the changed files, reports whether it passes. Draft only — never applied to the repo by the tool. |
| `list_verdicts` | Past verdicts from the server's local ledger as short summaries (id, time, verdict, title, confidence, record hash; newest last; optional verdict filter). Pass `verdict_id` (the ledger id `sg-…` or the verdict's own 12-character id) to get one full record with its evidence and signed receipt. |
| `diagnose_slop` | Diagnoses why a page reads as AI slop, marker by marker. Input: a URL or raw HTML. Each finding has the marker, the exact evidence, why it reads as slop, and the fix at the root — plus the **quality summary** (see §7). |
| `remediate_slop` | Removes what can be removed safely from a slop page (chatbot leftovers, fake testimonials, comment/engagement bait, leading emojis) and re-scores it. Everything else is reported as `still_needs_human` with the action each marker needs — never pretended fixed, never replaced with invented copy. See `docs/REMEDIATION.md` and §8. |
| `audit_site` | Claim-vs-behaviour audit in a real browser: reads what each page promises and does it (reload, send, click, scroll at 375/768/1440 px). `read_only` never types, submits or clicks. |
| `gate_page` | Ship gate for one page (URL or HTML) at 3 widths: dead links, script errors, sideways scroll, missing basics, template fingerprints, unbacked numbers. |
| `gate_flow` | Runs scripted steps (for example login or checkout) in a browser and reports failed steps and dead clicks. |
| `gate_repo` | Checks a repo's README claims against its code. |
| `design_brief` | Turns real facts (audience, job, one sourced number) into three divergent design directions. |
| `list_rules` | The 253-rule catalogue, errors first, capped per call (default 40, max 120 via `k`); `total` says how many matched, so narrow with `source` / `category`. With `html`, returns only the rules that page can break (`slopgate/rules_select.py`). |
| `session_audit` | Reads a Claude Code transcript (JSONL) and checks each claim in the assistant's prose (tests pass, file created, function implemented, pushed, deployed, verified) against the tool calls and outputs: SUPPORTED, UNSUPPORTED, CONTRADICTED, STALE or UNCHECKABLE, with transcript line numbers. |
| `code_scan` | Finds fake or unfinished code in a project folder: stub and NotImplemented functions, fixed-literal returns, swallowed exceptions, tests that assert nothing, fake async success, dead links. Read-only; lists what it did not check. |
| `backup_clone` | Makes a byte-exact backup and a working clone of a project under `.slopgate/` next to it. Nothing in the original changes. |
| `verify_changes` | Re-scans the clone against the backup and runs your test command on both (in throwaway copies): findings fixed, introduced and remaining, and a pass/fail gate. |
| `apply_clone` | `plan`, `apply` or `restore`. Apply copies the verified clone back only if the backup is intact, the original has not changed since, and the gate passed; restore returns the backup byte for byte. |

Also available: resource `slopgate://verdicts` (the verdict ledger) and
prompt `audit_report_prompt` (a fill-in audit template).

**What the server never does:** it never invents a verdict. If the core
package has not landed yet for a tool, that tool returns
`status: "core_unavailable"` and says so plainly.

## 6. Example session: auditing a report

Real output over MCP stdio, 4 Dec 2026, on Windows: the seeded demo repo
`demo-repos/py-buggy` at the pinned commit
`393209fa839db43fb88263b689a10e903e029846` (one real planted bug:
`divide()` with no zero guard). You paste a report **with its PoC in a
fenced code block**; Claude calls `audit_report`.

**You:**
> Audit this report against demo-repos/py-buggy at commit 393209fa…:
>
> The `divide()` function in `py_buggy/calc.py` crashes with
> ZeroDivisionError when the divisor is zero.
>
> ````
> ```python
> from py_buggy.calc import divide
> divide(1, 0)
> ```
> ````

**Claude (via `audit_report`):**
> **Verdict: CONFIRMED** (confidence 1.0: 4 of 4 checks passed)
> - Evidence: commit exists, `py_buggy/calc.py` exists, `divide`
>   defined at line 20.
> - Reproduction: the PoC exited with code 1 (`ZeroDivisionError`) and
>   the traceback reaches the cited file, so the crash is linked to
>   the cited code, not just any crash.
> - Fix: a draft patch with a regression test (`fix_applied: true`).
> - Receipt: Ed25519-signed, hash-chained; verify offline.

Confidence is evidence completeness (checks passed / checks run), not a
calibrated probability; the output says so in `basis`.

Without the fenced PoC the same sentence returns **UNCONFIRMED**: the
claims check out, but nothing was reproduced. Sending the same bug again
in different words returns **DUPLICATE**.

**You (same repo, a fake report):**
> "The `verify_token_v2()` function in `buggy.py` does not validate
> token expiry."

**Claude (via `audit_report`):**
> **Verdict: HALLUCINATED** (1 of 3 checks passed): file `buggy.py` and
> function `verify_token_v2` do not exist at the pinned commit. The
> reproducer was skipped, because the evidence already disproved the
> report.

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
> **1. Stock AI phrases and em-dash-heavy copy** — evidence: `phrase: 'unlock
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
(the summary states the real floor it measured: at least 2 independent
examples within its own sample). The tool reports the true numbers the engine gives it — never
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
python server.py --transport sse --host 0.0.0.0 --port 8001
```

The Dockerfile uses `python:3.12-slim`, a non-root `slopgate` user, and
runs the server with `--transport sse`. Keep a `.dockerignore` at the
repo root (excludes `.venv`, `__pycache__`, `.git`) so the build
context stays small (~1MB, not ~700MB).

## 10. Troubleshooting

| Symptom | Fix |
|---|---|
| `connection timed out after 30000ms` on first use | The first `uv run` was still downloading packages. Run the warm-up command in §1 once, then reconnect (`/mcp` in Claude Code, or restart Claude Desktop). |
| Claude Desktop shows no `slopgate` tools | Paths in the JSON are wrong, or Claude was not fully restarted. Run `python server.py --core-status` (§1) in a terminal to check the server starts. |
| `status: "core_unavailable"` | That part of the core has not landed yet in this checkout. `server.py --core-status` lists exactly what is missing. Nothing was faked. |
| `audit_report` says HALLUCINATED on a real bug | Check the report text: the parser treats every `name(` in the text — including inside the pasted PoC — as a function claim. A PoC that calls a stdlib helper (e.g. `Path(...)`) will be read as a claim that helper exists in the repo. Keep PoC calls to repo functions, or paste the PoC via `reproduce_poc` instead. |
| `diagnose_slop` finds nothing | The page genuinely has none of the 32 distilled markers. The quality summary will still show the real corpus numbers (146/32) — if it shows 0 signatures instead, the corpus files are missing from this checkout; `diagnose_slop` then falls back to the engine's 15 seed markers and says so. |
| `gate_page` / `gate_flow` / `audit_site` say the browser is not installed | Run `playwright install chromium` once (§1). |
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
