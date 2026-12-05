# Architecture: the real system

This diagram matches the code in this repo at HEAD. Every box is a file
or service that exists; the "not running" section names what is written
but not deployed.

```mermaid
flowchart TB
    subgraph User["User / Claude / Codex"]
        Browser["Browser"]
        Claude["Claude Desktop / Claude Code / Codex<br/>via MCP stdio (or the Claude Code plugin)"]
    end

    subgraph Web["Frontend: Next.js 16 on Vercel<br/>slopgate-ten.vercel.app"]
        Landing["Landing + live demo<br/>web/src/app/page.tsx"]
        Dashboard["Dashboard / queue<br/>web/src/app/dashboard/"]
        DiagnosePage["Slop Diagnosis page<br/>web/src/app/diagnose/"]
        ApiLib["web/src/lib: fetch the broker;<br/>no verdict is invented client-side"]
    end

    subgraph Broker["Broker: FastAPI as a Vercel Python Function<br/>slopgate-api.vercel.app (api/index.py + vercel.json)"]
        Reports["POST /api/v1/reports<br/>GET /api/v1/reports[/id]"]
        DiagnoseAPI["POST /api/v1/diagnose<br/>GET /api/v1/diagnose/patterns<br/>POST /api/v1/remediate"]
        EvalAPI["GET /api/v1/eval · GET /api/v1/corpus"]
        Health["GET /api/v1/health<br/>GET /health/live · /health/ready"]
        Guard["Public-mode guards<br/>guard.py: repo_path / repo_url /<br/>SSRF-safe fetch / per-IP rate limit"]
        Store["Report store: shared Postgres table<br/>(store.py; memory fallback)"]
    end

    subgraph Core["Deterministic core: backend/slopgate/pipeline.py"]
        Parser["Parser<br/>parser.py"]
        Evidence["Evidence<br/>evidence.py: repo at pinned commit<br/>(git, or GitHub tarball on no-git hosts);<br/>file/function/commit EXISTS / MISSING / UNKNOWN"]
        Reproducer["Reproducer<br/>reproducer.py: causal-link rule (C1),<br/>network errors by type (C2)"]
        Dedup["Dedup<br/>dedup.py: TF-IDF in memory;<br/>pgvector when DATABASE_URL is set"]
        Fixer["Fixer<br/>fixer.py: guard patch + regression test"]
        Judge["Judge + Receipt<br/>judge.py: fixed decision table;<br/>Ed25519, hash-chained, atomic append"]
    end

    subgraph Sandbox["PoC sandbox"]
        VSandbox["Vercel Sandbox<br/>sandbox_vercel.py: Firecracker microVM,<br/>network deny-all, timeout"]
        Bwrap["bubblewrap (local / VPS)"]
    end

    subgraph Slop["Slop Diagnosis: backend/slopgate/slop.py"]
        Diagnose["diagnose_html: 32 signatures"]
        Remediate["remediate_html: 6 automated removals"]
    end

    subgraph Agent["Agent-side checks (MCP / CLI)"]
        Audit["audit/: claim-vs-behaviour audit<br/>in a real browser"]
        Gate["gate/: gate_page, gate_flow,<br/>gate_repo, design_brief, rules"]
        RulesSel["rules_select.py: picks the rules<br/>a page can break"]
    end

    subgraph MCP["MCP server: mcp-server/server.py (FastMCP)"]
        Tools["18 tools + resource slopgate://verdicts<br/>+ prompt audit_report_prompt"]
    end

    Browser --> Web
    Landing --> ApiLib
    Dashboard --> ApiLib
    DiagnosePage --> ApiLib
    ApiLib --> Reports
    ApiLib --> DiagnoseAPI
    Reports --> Guard
    DiagnoseAPI --> Guard
    Guard --> Core
    Guard --> Slop
    EvalAPI --> Core
    Parser --> Evidence --> Dedup --> Reproducer --> Fixer --> Judge
    Reproducer --> VSandbox
    Reproducer --> Bwrap
    Judge --> Store
    Claude --> Tools
    Tools --> Core
    Tools --> Slop
    Tools --> Agent
```

## Request flow: a report

1. **Submit.** `POST /api/v1/reports {report_text, repo_url, commit,
   repo_path?}`. With `SLOPGATE_PUBLIC=1` (the hosted broker),
   `repo_path` is accepted only under `demo-repos/`, `repo_url` must be
   an https git URL that resolves to a public IP, fields have length
   caps, and each IP gets 30 requests an hour by default
   (`SLOPGATE_RATE_LIMIT_PER_HOUR`). A refused input is HTTP 400.
2. **Parse** (`parser.py`). Extracts claims (file, function, commit,
   version), the PoC block and the claimed exception. Report text is
   untrusted data; it is never an input to the judge.
3. **Evidence** (`evidence.py`). Gets the repo at the pinned commit:
   `git` where it exists; on a host without git (a Vercel Function) a
   GitHub codeload tarball at that commit. If the tarball 404s it falls
   back to HEAD and records the commit claim as MISSING. Commits of the
   seeded demo repos are checked against `backend/data/repo_commits.txt`
   (regenerate with `git rev-list HEAD > backend/data/repo_commits.txt`
   before deploying); a commit it cannot check is UNKNOWN, never
   MISSING. Any MISSING core claim ends the pipeline as HALLUCINATED.
4. **Dedup** (`dedup.py`). TF-IDF cosine over the in-memory store,
   seeded at startup with the fixtures. A match at or above 0.55 is a
   duplicate candidate; DUPLICATE also requires the evidence to have
   been actually checked (no repo error). pgvector replaces TF-IDF only
   when `DATABASE_URL` points at Postgres; the hosted deploy does not
   set it.
5. **Reproduce** (`reproducer.py`). Sandbox mode is picked by
   `sandbox_mode`: `SLOPGATE_SANDBOX=vercel` sends the PoC and a copy of
   the repo to a fresh Vercel Sandbox microVM with a deny-all network
   policy and a `timeout`, destroyed afterwards; otherwise bubblewrap
   when installed; otherwise a plain subprocess, which public mode
   refuses. A crash counts only with a causal link to the cited file or
   function, or a matching exception type (C1). Network failures are
   detected by exception type and errno (C2).
6. **Fix** (`fixer.py`, reproduced bugs only). Drafts a minimal guard
   patch and a regression test and runs the suite on a temp copy.
7. **Judge + receipt** (`judge.py`). Fixed decision table: HALLUCINATED
   on disproof, DUPLICATE on a checked duplicate, CONFIRMED on a
   causally linked reproduction, UNCONFIRMED otherwise. The receipt is
   Ed25519-signed and hash-chained; appends are atomic under a lock
   (covered by a 16-thread concurrency test). The LLM is
   explanation-only and never sets a verdict.

## Request flow: a page (Slop Diagnosis)

1. `POST /api/v1/diagnose {url} or {html}`. A URL is fetched as static
   HTML only. In public mode the fetch refuses private, loopback and
   metadata addresses, re-checks each redirect, and stops at 1 MB.
2. `diagnose_html` scores the page against the 32 distilled signatures
   (146 examples analysed) and returns each finding with its evidence,
   root cause and fix, plus per-marker recurrence and dated labeled
   examples (47 items, never added to the 146).
3. `POST /api/v1/remediate` removes what is safe to remove (6 automated
   markers) and re-scores; the other 26 come back as `still_needs_human`.

## Agent-side checks

These run where the agent runs (MCP server or CLI), not on the hosted
broker, because they drive a real browser:

- `backend/slopgate/audit/`: reads what each page promises and does it
  (persistence, send, evidence, layout at 375/768/1440 px, errors,
  duplicate requests, unbacked numbers). `--read-only` never types,
  submits or clicks.
- `backend/slopgate/gate/`: `gate_page`, `gate_flow`, `gate_repo`,
  `design_brief` and the 253-rule catalogue (`gate/rules.py`).
- `backend/slopgate/rules_select.py`: cheap regex signals over the HTML
  pick the rules a page can break; used by the MCP `list_rules` tool
  when it gets `html` (measured saving and recall in
  `benchmarks/REPORT.md` §4).

## The MCP server

`mcp-server/server.py` (FastMCP) registers 18 tools: `audit_report`,
`verify_claims`, `reproduce_poc`, `propose_fix`, `diagnose_slop`,
`remediate_slop`, `list_verdicts`, `audit_site`, `gate_page`,
`gate_repo`, `gate_flow`, `design_brief`, `list_rules`, and the five Claude Code
workflow tools `session_audit`, `code_scan`, `backup_clone`, `verify_changes`,
`apply_clone`; plus the
resource `slopgate://verdicts` and the prompt `audit_report_prompt`. It
speaks stdio by default and SSE on port 8001 (`--transport sse`). The
tools call the same `backend/slopgate/` code the broker uses. The Claude
Code plugin (`.claude-plugin/plugin.json`) starts this server with `uv`
and adds the skills in `claude-code/skills/`. Setup:
`docs/mcp-client-setup.md`.

## Data stores

| Store | Hosted broker (now) | When configured |
|---|---|---|
| Report verdicts | Shared Postgres `reports` table (`SLOPGATE_DATABASE_URL`, `store.py`), same queue on every instance; written through to memory if the database is down | In-memory dict capped at 500 when the variable is unset |
| Dedup | In-memory TF-IDF | pgvector when `DATABASE_URL` is set |
| Cache | In-memory fallback with TTLs (`cache.py`) | Redis when `REDIS_URL` is set |
| Receipts | `ReceiptLog` JSONL (broker) + `mcp-server/data/verdicts.jsonl` (MCP ledger) | Same |
| Corpus | JSON files in `backend/data/` | Same |

## Degradation

- Redis down: in-memory cache, still serving.
- No LLM key: same verdicts, no explanation text.
- No Postgres: TF-IDF dedup; `/health/ready` says which fallback is
  active.
- No isolating sandbox on a public host: the PoC is refused, not run.
- Backend unreachable from the frontend: submission is disabled; no
  verdict is invented (C5).

## What is not running

- **Docker Compose and Kubernetes** (`docker-compose.yml`, `k8s/`) are
  written but were not run end to end. `backend/Dockerfile` copies
  `demo-repos/`, so a Docker broker can serve the seeded presets.
- **Postgres, pgvector and Redis** are not part of the hosted deploy.
- **No secrets** are in the repo; `k8s/secrets.yaml.example` is an
  example only.

## File map

| Area | Files |
|---|---|
| Hosted broker entry | `api/index.py`, `vercel.json`, `requirements.txt`, `.vercelignore` |
| Broker | `backend/app.py`, `backend/slopgate/guard.py`, `backend/slopgate/config.py`, `backend/Dockerfile` |
| Core | `backend/slopgate/{parser,evidence,reproducer,sandbox_vercel,dedup,fixer,judge,pipeline,slop,cache,eval_report,models}.py` |
| Agent-side checks | `backend/slopgate/audit/`, `backend/slopgate/gate/`, `backend/slopgate/rules_select.py` |
| Data | `backend/data/` (corpus, `repo_commits.txt`, rule catalogues) |
| Tests | `backend/tests/` (366 passed, 6 skipped on 4 Dec 2026), `adversarial_cases.json`, `adversarial_results.json` |
| Demo repos | `demo-repos/py-buggy`, `demo-repos/ts-buggy` |
| MCP + plugin | `mcp-server/server.py`, `mcp-server/test_stdio.py`, `.claude-plugin/`, `claude-code/` |
| Frontend | `web/` |
| Benchmarks | `benchmarks/REPORT.md`, `benchmarks/eval_gate.py`, `scripts/benchmark.py` |
| Docs | `docs/` (`docs/EVIDENCE.md` is the numbers index) |
