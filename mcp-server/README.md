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

| Tool | What it does |
|---|---|
| `audit_report` | Full pipeline on a report + repo URL + commit; returns verdict, evidence summary, receipt. |
| `verify_claims` | Deterministic evidence check only (file/function/commit existence), no LLM. |
| `reproduce_poc` | Run a PoC in the sandbox (20s timeout, no network); returns exit code / stdout / crash. |
| `propose_fix` | Minimal patch + regression test draft for a reproduced bug. |
| `list_verdicts` | Past verdicts with receipts from the local ledger. |
| `diagnose_slop` | Slop Diagnosis for a URL or raw HTML: markers found, evidence, why slop, fix at root, plus the quality summary (examples analysed / patterns distilled / verification floor) and per-finding recurrence counts. |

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
python test_stdio.py   # initialize, tools/list (13 tools), tool calls, resources, prompts
python test_sse.py     # SSE transport: GET /sse answers with the endpoint event
```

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
