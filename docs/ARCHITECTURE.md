# Architecture — the real system

This diagram matches the code in this repo at HEAD. Nothing in it is
aspirational: every box is a file or service that exists, and the
"not yet" section names what is written but not running.

```mermaid
flowchart TB
    subgraph User["User / Claude / Codex"]
        Browser["Browser — Next.js dashboard<br/>web/src/app"]
        Claude["Claude Desktop / Claude Code / Codex<br/>via MCP stdio"]
    end

    subgraph Web["Frontend — Next.js (App Router)"]
        Landing["Landing page<br/>web/src/app/page.tsx"]
        Dashboard["Dashboard / queue<br/>web/src/app/dashboard/page.tsx"]
        DiagnosePage["Slop Diagnosis page<br/>web/src/app/diagnose/page.tsx"]
        LiveDemo["LiveDemo + McpSetup<br/>web/src/components/"]
        ApiLib["api.ts / diagnose.ts<br/>fetch the broker; no verdict<br/>is ever invented client-side"]
    end

    subgraph Broker["Broker — FastAPI (backend/app.py, uvicorn)"]
        Reports["POST /api/v1/reports<br/>GET /api/v1/reports[/id]"]
        DiagnoseAPI["POST /api/v1/diagnose<br/>GET /api/v1/diagnose/patterns<br/>POST /api/v1/remediate"]
        EvalAPI["GET /api/v1/eval"]
        Health["GET /api/v1/health<br/>GET /health/live · /health/ready"]
        Store["In-memory report store<br/>(demo; Postgres is the real store)"]
    end

    subgraph Pipeline["Pipeline — backend/slopgate/pipeline.py"]
        Parser["Parser<br/>parser.py — claims, PoC, files,<br/>functions, exception"]
        Evidence["Evidence (deterministic)<br/>evidence.py — git clone at pinned<br/>commit; file/function/commit EXISTS<br/>or MISSING, with paths + lines"]
        Reproducer["Reproducer (sandboxed)<br/>reproducer.py — bwrap: user + net<br/>namespaces, read-only root, 20s<br/>timeout; crash counts only with a<br/>causal link to the cited code (C1)"]
        Dedup["Dedup<br/>dedup.py — TF-IDF cosine over the<br/>in-memory store; pgvector when<br/>DATABASE_URL is set; seeded at<br/>startup with the 12 fixtures"]
        Fixer["Fixer<br/>fixer.py — minimal guard patch +<br/>regression test, suite run on a<br/>temp copy; TS: no safe repair"]
        Judge["Judge + Receipt<br/>judge.py — deterministic decision<br/>table; Ed25519-signed, hash-<br/>chained receipt; offline verify"]
    end

    subgraph Slop["Slop Diagnosis — backend/slopgate/slop.py"]
        Diagnose["diagnose_html — 32 distilled<br/>signatures, per-marker recurrence<br/>+ dated labeled examples"]
        Remediate["remediate_html — 6 automated<br/>removals; 26 guidance markers<br/>as still_needs_human"]
        Corpus["Corpus data — backend/data/<br/>slop-patterns.json (23) +<br/>slop-patterns-v2.json (9) +<br/>slop-corpus-labeled.json (47)"]
    end

    subgraph MCP["MCP server — mcp-server/server.py (FastMCP)"]
        Tools["7 tools: audit_report, verify_claims,<br/>reproduce_poc, propose_fix, list_verdicts,<br/>diagnose_slop, remediate_slop<br/>+ resource slopgate://verdicts<br/>+ prompt audit_report_prompt"]
        Ledger["Local verdict ledger<br/>mcp-server/data/verdicts.jsonl"]
    end

    subgraph Infra["Infra (written, not yet running)"]
        Compose["docker-compose.yml — postgres<br/>(pgvector:pg16) + redis:7-alpine<br/>+ broker on :8000"]
        K8s["k8s/ — broker, postgres, redis,<br/>mcp-server, dashboard, HPA,<br/>configmaps, namespace"]
    end

    Browser --> Landing
    Browser --> Dashboard
    Browser --> DiagnosePage
    Landing --> LiveDemo
    Dashboard --> ApiLib
    DiagnosePage --> ApiLib
    LiveDemo --> ApiLib
    ApiLib --> Reports
    ApiLib --> DiagnoseAPI
    Claude --> Tools
    Tools --> Pipeline
    Tools --> Slop
    Tools --> Ledger
    Reports --> Pipeline
    DiagnoseAPI --> Slop
    EvalAPI --> Pipeline
    Pipeline --> Parser
    Parser --> Evidence
    Evidence --> Reproducer
    Reproducer --> Dedup
    Dedup --> Fixer
    Fixer --> Judge
    Judge --> Store
    Diagnose --> Corpus
    Remediate --> Corpus
    Broker -.-> Compose
    MCP -.-> K8s
```

## Request flow — a report

1. **Submit.** `POST /api/v1/reports {report_text, repo_url, commit,
   repo_path?}`. `repo_path` is a local checkout (the seeded demo
   repos have no public remote); otherwise `repo_url` is cloned.
2. **Parse** (`parser.py`). Extracts claims (file / function / commit
   / version), the PoC code block, the claimed exception. Report text
   is untrusted data — it is never an input to the judge.
3. **Evidence** (`evidence.py`). Clones the repo at the pinned commit
   and checks each claim: EXISTS or MISSING, with path and line. Any
   MISSING core claim ends the pipeline here as HALLUCINATED — dedup
   and the reproducer are skipped.
4. **Dedup** (`dedup.py`). TF-IDF cosine over the in-memory store
   (seeded at startup with the 12 adversarial fixtures). A match at
   or above 0.55 is a duplicate candidate. DUPLICATE requires the
   evidence to have been actually checked — if the repo errored
   (unreachable), the verdict is UNCONFIRMED, not DUPLICATE
   (judge-probe T6 fix, 2 Dec 2026).
5. **Reproduce** (`reproducer.py`). Runs the PoC in a `bwrap`
   sandbox: user namespace, network namespace (no network), root
   filesystem read-only, only the temp dir writable, `/etc` hidden,
   20s timeout. A crash counts only with a causal link: the
   traceback's innermost frames must include the cited file/function,
   or the exception type must match the report (C1). Network
   failures are detected by exception type/errno, not by a suffix
   regex (C2).
6. **Fix** (`fixer.py`, reproduced bugs only, not duplicates). Drafts
   a minimal guard patch + regression test and runs the suite on a
   temp copy. Python `divide` gets `if b == 0: raise
   ValueError("division by zero")` (7 passed). TypeScript
   `firstUpper` gets no patch — no safe mechanical repair applies.
7. **Judge + receipt** (`judge.py`). Deterministic decision table —
   HALLUCINATED on disproof, DUPLICATE on a checked duplicate,
   CONFIRMED on a causally-linked reproduction, UNCONFIRMED on
   everything else. The verdict gets an Ed25519-signed, hash-chained
   receipt (`ReceiptLog`), verifiable offline with the public key.
   The LLM is explanation-only by design and never sets a verdict.

## Request flow — a page (Slop Diagnosis)

1. `POST /api/v1/diagnose {url} or {html}`. A URL is fetched as
   static HTML only (15s timeout, 1MB cap, no JS rendering).
2. `diagnose_html` scores the page against the 32 distilled
   signatures (146 examples analysed: 117 v1 + 29 v2) and returns each
   finding with the marker, the exact evidence, why it reads as slop,
   the root cause and the fix — plus per-marker recurrence ("seen in
   X of Y analysed examples") and, where a labeled corpus item
   exhibits the marker, dated labeled examples with verbatim quotes
   (47 items: 31 slop / 16 real, checked 2 Dec 2026; never added to
   the 146).
3. `POST /api/v1/remediate` removes what is safe to remove (6
   automated markers) and re-scores. The other 26 markers come back
   as `still_needs_human` with the action each needs. Measured on
   the sloppy fixture: 34/100 "reads as slop" → 15/100 "some slop
   markers".

## The MCP server

`mcp-server/server.py` (FastMCP) speaks stdio by default (Claude
Desktop, Claude Code, Codex) and HTTP/SSE on port 8001 for
Docker/Kubernetes (`--transport sse`). Every tool checks
`CORE_STATUS` before delegating and returns `core_unavailable`
instead of a verdict if its core module has not landed. The 7 tools
delegate to the same `backend/slopgate/` code the broker uses — the
MCP server is a second front door to the same core, not a second
implementation. Setup for all three clients is in
`docs/mcp-client-setup.md`; the verify-on-ship loop (Skill + hook)
is in `claude-code/` and `docs/VIBE-CODING.md`.

## Data stores — now vs next

| Store | Now (demo) | Next (real run) |
|---|---|---|
| Report verdicts | In-memory dict in the broker process (`_store`); lost on restart | Postgres (see `docker-compose.yml`, `k8s/postgres.yaml`, `backend/db/init.sql`) |
| Dedup | In-memory TF-IDF store, seeded at startup with the 12 fixtures | pgvector embeddings in Postgres when `DATABASE_URL` is set (`dedup.py pgvector_available()`) |
| Cache (verdicts, evidence, diagnoses) | Redis when `REDIS_URL` is set, else in-memory fallback with TTLs (`cache.py`) | Redis (`redis:7-alpine` in compose; `k8s/redis.yaml`) |
| Receipts | `ReceiptLog` JSONL (broker) + `mcp-server/data/verdicts.jsonl` (MCP ledger) | Same files, or a Postgres receipt table |
| Corpus | JSON files in `backend/data/` (23 + 9 signatures, 47 labeled items) | Same files; v3 via Scrapling (designated, not installed) |

## Degradation — by design, not accident

- Redis down → in-memory cache fallback, still serving.
- No LLM key / LLM down → deterministic checks still return a
  verdict (UNCONFIRMED at worst, never a crash, never a fake
  verdict).
- Postgres not configured → TF-IDF dedup fallback; `/health/ready`
  reports `degraded` but `ready: true` and says which fallback is
  active.
- Frontend backend unreachable → free-text submission is disabled
  and the dashboard shows an empty queue. It never invents a verdict
  (C5).

## What is NOT running

- **No live deployment.** The broker host is TBD (Fly.io
  recommended, `docs/DEPLOY.md`). The dashboard is built for Vercel
  (`web/vercel.json`) but not deployed.
- **Docker Compose was not run end to end** on the build VM (Docker
  Hub TLS failure pulling `python:3.12-slim`; container port
  publishing does not work in that VM). The file was written and
  reviewed carefully; run it on a machine with a normal Docker
  install and Docker Hub access.
- **Kubernetes manifests were not applied** to any cluster. They are
  written (`k8s/`) and untested against a live cluster.
- **No secrets** are in the repo. `k8s/secrets.yaml.example` is
  example-only.

## File map

| Area | Files |
|---|---|
| Broker | `backend/app.py`, `backend/requirements.txt`, `backend/Dockerfile` |
| Core | `backend/slopgate/{parser,evidence,reproducer,dedup,fixer,judge,pipeline,slop,cache,eval_report,models}.py` |
| Corpus | `backend/data/slop-patterns.json`, `slop-patterns-v2.json`, `slop-corpus-labeled.json` |
| Tests/fixtures | `backend/tests/` (252 passed, 1 skipped), `backend/tests/adversarial_cases.json`, `backend/tests/adversarial_results.json` |
| Demo repos | `demo-repos/py-buggy`, `demo-repos/ts-buggy` (plain trees; pinned commit `25092aac068db03cb45bc7df8645ac7b4db5bbe6`) |
| MCP | `mcp-server/server.py`, `mcp-server/test_stdio.py` (9/9 PASS), `mcp-server/Dockerfile` |
| Frontend | `web/src/app/{page,dashboard,diagnose}`, `web/src/components/`, `web/src/lib/`, `web/vercel.json` |
| Claude loop | `claude-code/skills/slopgate-verify/SKILL.md`, `claude-code/hooks/verify-on-ship.py`, `claude-code/demo-verify-on-ship.sh` |
| Infra | `docker-compose.yml`, `k8s/*.yaml` |
| Docs | `docs/` (see `docs/EVIDENCE.md` for the numbers index) |
