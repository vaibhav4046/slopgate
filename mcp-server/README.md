# SlopGate MCP server

Thin MCP transport layer over the SlopGate core (`backend/slopgate/`).
Connect it to Claude Desktop or Claude Code and audit a vulnerability/bug
report from inside Claude: paste the report, get a verdict
(CONFIRMED / UNCONFIRMED / HALLUCINATED / DUPLICATE) with evidence and a
signed receipt, plus a fix for reproduced bugs. It can also diagnose why
a page reads as AI slop, marker by marker.

## Setup

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt -r ../backend/requirements.txt          # macOS / Linux
.venv\Scripts\pip install -r requirements.txt -r ..\backend\requirements.txt      # Windows
playwright install chromium    # once, for gate_page / gate_flow / audit_site
```

Or skip the venv and let [uv](https://docs.astral.sh/uv/) do it; see
`../docs/mcp-client-setup.md`.

## Run

With the venv's Python (`.venv/bin/python`, or `.venv\Scripts\python.exe` on Windows):

```bash
python server.py                                  # stdio, what Claude launches
python server.py --transport sse --port 8001      # HTTP/SSE, Docker/Kubernetes
python server.py --core-status                    # which parts of the core loaded
```

## Claude config

See `../docs/mcp-client-setup.md` for the copy-paste `mcpServers` JSON for
Claude Desktop and Claude Code.

## Tools

18 tools, registered with `@server.tool()` in `server.py`.

Report verification (the core pipeline):

| Tool | What it does |
|---|---|
| `audit_report(report_text, repo_url, commit, repo_path)` | Full pipeline on a report + repo URL + commit; returns verdict, evidence summary, receipt. |
| `verify_claims(repo_url, claims, commit)` | Deterministic evidence check only (file/function/commit existence), no LLM. |
| `reproduce_poc(repo_url, poc_code, commit, language)` | Run a PoC in the sandbox (20s timeout, no network); returns exit code / stdout / crash. |
| `propose_fix(repo_url, bug_summary, commit, poc_code, ...)` | Minimal patch + regression test draft for a reproduced bug. |
| `list_verdicts(limit, verdict, verdict_id)` | Past verdicts with receipts from the local ledger. |

Slop diagnosis:

| Tool | What it does |
|---|---|
| `diagnose_slop(url, html)` | Slop Diagnosis for a URL or raw HTML: markers found, evidence, why slop, fix at root, plus the quality summary (examples analysed / patterns distilled / verification floor) and per-finding recurrence counts. |
| `remediate_slop(url, html)` | Removes what can be removed safely from a slop page and reports what still needs a human. |

Claim-vs-reality audit and ship gate (drive a real browser):

| Tool | What it does |
|---|---|
| `audit_site(urls, repo, read_only, screenshots_dir)` | Does the product do what its pages say? Reloads, sends, clicks, scrolls; `read_only` never types or clicks. |
| `gate_page(url, html, facts_path, screenshots_dir)` | PASS/FAIL for a running page at 1440/768/390 px: dead links, errors, broken images, placeholder copy, sideways scroll. |
| `gate_flow(url, steps_json, screenshots_dir, continue_on_fail)` | Runs a scripted user flow (login, checkout) and reports PASS/FAIL per step. |
| `gate_repo(path, facts_path)` | README claims vs code for a project folder, plus judge prep. |
| `design_brief(audience, job, one_number, ...)` | Turns real facts into three divergent design directions before any UI is written. |
| `list_rules(source, category, html, k)` | Lists the combined rule catalogue (253 rules from 10 credited libraries); with `html`, picks the rules a page can break. |

Claude Code session workflow:

| Tool | What it does |
|---|---|
| `session_audit(transcript_path, project_path, session_id)` | Checks what a session said it did against its transcript and folder (advisory, after the fact). |
| `code_scan(path, max_findings)` | Fake, placeholder and stub code with file:line. |
| `backup_clone(path)` | Step 1 of a safe fix: a byte-exact backup plus a working clone. |
| `verify_changes(session_dir, test_command)` | Step 3: findings fixed / introduced / remaining, and tests run on both sides. |
| `apply_clone(session_dir, mode, force, allow_delete, test_command)` | Step 4: plan, apply (after re-checks) or restore. |

Also: resource `slopgate://verdicts` (the verdict ledger) and prompt
`audit_report_prompt` (audit-report template).

## Docker

Build from the **repo root** (the image needs `backend/` too):

```bash
docker build -f mcp-server/Dockerfile -t slopgate-mcp .
docker run --rm -p 8001:8001 slopgate-mcp
# SSE endpoint: http://localhost:8001/sse
```

The image is `python:3.12-slim`, runs as the non-root `slopgate` user,
and starts the server with `--transport sse --host 0.0.0.0 --port 8001`.
A `.dockerignore` at the repo root keeps the build context small.

## Tests

```bash
python test_stdio.py   # smoke test: initialize, tools/list, a few tool calls, resources, prompts (prints responses; asserts no tool count)
python test_sse.py     # SSE transport: GET /sse answers with the endpoint event
```

`test_stdio.py` was last recorded on 2 Dec 2026, when the server had seven tools; it has not been re-recorded for the 18-tool server (see `../docs/EVIDENCE.md` §5).

## Notes

- This server never re-implements the pipeline: it imports
  `backend/slopgate/` and delegates. If a core part has not landed yet,
  the tools that need it return `status: "core_unavailable"` instead of
  inventing a verdict. `list_verdicts` works regardless.
- Verdicts produced through this server are appended to
  `data/verdicts.jsonl` (hash-chained ledger).
- `diagnose_slop` scores against distilled recurring-pattern
  signatures. Its quality summary reports the true corpus numbers
  (examples analysed, patterns distilled, per-pattern verification
  floor); when the corpus is empty it falls back to the engine's seed
  markers and says so.
- All SlopGate code was written fresh during the 1–7 Dec 2026 Zyrelyx
  sprint. No Yuzu/Koda code was copied.
