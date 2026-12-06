# Architecture: the real system

This diagram matches the code in this repo at HEAD. Every box is a file
or service that exists; the "not running" section names what is written
but not deployed.

```mermaid
flowchart TB
    subgraph User["Who calls it"]
        Browser["A person in a browser:<br/>pastes a site address"]
        Agents["Claude Code, Claude, ChatGPT, Cursor, VS Code,<br/>Hermes, OpenClaw, Antigravity: remote MCP"]
        Local["Claude Desktop / Claude Code:<br/>local stdio MCP (18 tools)"]
    end

    subgraph Web["Website: Next.js 16 on Vercel (slopgate-ten.vercel.app)"]
        Home["web/src/app/page.tsx: one input, Fix my site"]
        Result["FixResult: before/after switch, style code,<br/>scores, removed claims, questions, rating"]
        Gallery["Gallery: real before/after cards<br/>(web/public/gallery/manifest.json)"]
        Connect["ConnectAgent: one link, per-client steps"]
    end

    subgraph Broker["Broker: FastAPI as a Vercel Python Function (slopgate-api.vercel.app)"]
        FixAPI["POST /api/v1/fix<br/>GET /p/{id} · /p/{id}/before · /p/{id}/download"]
        Feedback["POST /api/v1/feedback · GET /api/v1/learning"]
        Writing["POST /api/v1/humanize"]
        MCPHTTP["POST /mcp: stateless Streamable HTTP<br/>fix_site · check_site · fix_writing · verify_report"]
        Reports["POST /api/v1/reports (bug-report verifier)"]
        Guard["guard.py: SSRF-safe fetch, size caps,<br/>per-IP rate limit on the public host"]
    end

    subgraph Engine["Design engine: backend/slopgate/design/"]
        Learn["learn.py: Thompson-sampling bandit<br/>over 7 directions, fed by 1-5 star ratings"]
        Directions["directions.py: 7 design systems<br/>(OKLCH palettes fitted to WCAG AA, type, motion)"]
        Restyle["restyle.py: keep the page's layout,<br/>re-theme it, fix what lint flags"]
        Rebuild["rebuild.py + render.py: re-render from the<br/>page's own words (for unstyled pages)"]
        Lint["lint.py: 70 design rules, each with fix advice"]
        Art["art.py, brands.py: generated SVG art,<br/>real brand marks for names on the page"]
    end

    subgraph Judges["Independent checks"]
        Taste["taste/: logistic regression trained on<br/>196 labelled pages (held-out AUC 0.83)"]
        Slop["slop.py: 32 content signatures<br/>(unsourced claims, template copy)"]
        Humanize["humanize.py: plain-language rewriter,<br/>never adds facts"]
    end

    subgraph Stores["Neon Postgres (memory fallback)"]
        Builds["builds: hosted pages + style codes"]
        Ratings["feedback: rating per build and direction"]
        RepStore["reports: verifier verdicts"]
    end

    Browser --> Home --> FixAPI
    Result --> Feedback
    Result --> Writing
    Agents --> MCPHTTP
    MCPHTTP --> FixAPI
    MCPHTTP --> Writing
    MCPHTTP --> Reports
    FixAPI --> Guard
    FixAPI --> Learn --> Directions
    Directions --> Restyle
    Directions --> Rebuild
    Restyle --> Lint
    Rebuild --> Lint
    Rebuild --> Art
    FixAPI --> Taste
    FixAPI --> Slop
    FixAPI --> Builds
    Feedback --> Ratings
    Ratings -. "weights for the next pick" .-> Learn
    Writing --> Humanize
    Reports --> RepStore
    Local --> Slop
```

## Request flow: fix a site

1. `POST /api/v1/fix {url}` (or `{html}`, or the MCP tool `fix_site`). A URL
   is fetched as static HTML through the SSRF-safe fetcher; pasted HTML is
   capped in size.
2. Pick a look. `learn.pick_direction` draws one of 7 directions with
   Thompson sampling over the stored ratings (`variation=N` asks for the
   N-th alternative). A `style` code from an earlier result pins the same
   direction and parameters, so one user's sites keep one look.
3. Fix the page. A page with its own styling (at least 1,500 characters
   of CSS, after a fetched page's linked stylesheets are inlined) is
   restyled in place (`restyle.py`: same layout, sections, links and
   forms, new type and palette, lint fixes). `mode=keep` or `mode=new`
   forces one path, and a style code remembers it. A bare or broken page is re-rendered from its own
   words (`rebuild.py`). Both remove claims the page cannot back up and
   never write new copy; tests check every output word came from the
   source.
4. Score it three ways, before and after: design lint (70 rules), the
   content signatures in `slop.py`, and the trained taste model, which was
   fitted on outside pages and is not tuned to the engine's own output.
5. Store and host it: `/p/{id}` (served with `default-src 'none'`, so no script runs),
   `/p/{id}/before` for pasted pages, `/p/{id}/download`.
6. Learn. A 1-5 star rating on the result is stored against the build's
   direction; the next pick uses those counts. This is a weighting from
   counted ratings, not model training.

## The bug-report verifier

The original pipeline, still live at `POST /api/v1/reports` and the MCP tool `verify_report`.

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

The hosted broker also serves a remote MCP endpoint, `POST /mcp`
(stateless Streamable HTTP, `backend/slopgate/mcp_http.py`), with four
tools: `fix_site`, `check_site`, `fix_writing` and `verify_report`. They
call the same code as the REST routes. The `slopgate-remote` plugin in
`plugins/` points Claude Code at it.

## Data stores

| Store | Hosted broker (now) | When configured |
|---|---|---|
| Fixed pages and style codes | Neon Postgres `builds` table (`builds.py`) | In memory when `SLOPGATE_DATABASE_URL` is unset |
| Ratings | Neon Postgres `feedback` table; `learn.py` reads the counts | In memory |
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
- **pgvector and Redis** are not part of the hosted deploy. Postgres is
  (Neon), for builds, ratings and reports.
- **No secrets** are in the repo; `k8s/secrets.yaml.example` is an
  example only.

## File map

| Area | Files |
|---|---|
| Hosted broker entry | `api/index.py`, `vercel.json`, `requirements.txt`, `.vercelignore` |
| Broker | `backend/app.py`, `backend/slopgate/guard.py`, `backend/slopgate/config.py`, `backend/Dockerfile` |
| Site fixing | `backend/slopgate/design/` (directions, learn, restyle*, render, lint, art, brands, content), `backend/slopgate/{rebuild,builds,humanize}.py`, `backend/slopgate/taste/` |
| Core | `backend/slopgate/{parser,evidence,reproducer,sandbox_vercel,dedup,fixer,judge,pipeline,slop,cache,eval_report,models}.py` |
| Agent-side checks | `backend/slopgate/audit/`, `backend/slopgate/gate/`, `backend/slopgate/rules_select.py` |
| Data | `backend/data/` (corpus, `repo_commits.txt`, rule catalogues) |
| Tests | `backend/tests/` (639 passed, 8 skipped on 5 Dec 2026; see `docs/EVIDENCE.md`), `adversarial_cases.json`, `adversarial_results.json` |
| Demo repos | `demo-repos/py-buggy`, `demo-repos/ts-buggy` |
| MCP + plugin | `mcp-server/server.py`, `mcp-server/test_stdio.py`, `.claude-plugin/`, `claude-code/` |
| Frontend | `web/` |
| Benchmarks | `benchmarks/REPORT.md`, `benchmarks/eval_gate.py`, `scripts/benchmark.py` |
| Docs | `docs/` (`docs/EVIDENCE.md` is the numbers index) |

## Moved from the README: details and honest limits

These sections were moved from the README to keep it short, with one correction (the optional LLM parser is named in the cost note below). Nothing else was removed or reworded.

### Claim-vs-reality audit: probes

AI-built sites often look finished while the wiring is faked: "saved" that vanishes on reload, "sent" with no request, a "live log" that is a string in the bundle, a "~96%" nobody measured. The audit reads what each page promises, does it in a real browser like a tester would, and compares. **It never judges or changes the design.**

```
cd backend
python -m slopgate.audit http://localhost:5173/ http://localhost:5173/#app --repo ../path/to/site --out out/
```

| Probe | What it does | Blocks when |
|---|---|---|
| Persistence | types a unique note, submits, reloads | the page promises it survives a reload and it does not |
| Send | clicks every button (two levels, risky ones skipped), watches the network | a click says "sent/saved" and no request leaves the browser |
| Evidence | loads twice, diffs log-like lines, searches the shipped JS | request ids and latencies are identical every load and hard-coded in the bundle, while the page says "real" |
| Layout | 375 / 768 / 1440 px, then tries to scroll sideways | the page really scrolls sideways (objective break, not taste); a wide carousel inside a page that clips overflow is not a bug and is not flagged |
| Errors | console, uncaught exceptions, hydration warnings | uncaught exceptions block; the rest warn |
| Requests | counts fetch/XHR calls per load | warns when the same request goes out more than once (two in a dev build, where React runs effects twice) |
| Numbers | finds "~96%", "10x", "10,000+" in the copy | warns when the number is not in the repo's tests, benchmarks or docs |

**Sites you do not own: `--read-only`.** Loads pages only (claims, shipped-code evidence, requests, speed, layout) and never types, submits or clicks, so it cannot change anyone's data. A test proves the honest fixture's `/api/send` is never called in this mode. Customer testimonials in quote marks and button labels are not read as the product's promises.

Each finding quotes the page's own sentence and attaches the proof (typed text, screenshots before and after reload, request count, the bundle file the "log" came from). Example on an untouched site: `docs/audit-continuity-original/audit.md` (4 errors, 1 warning; each one checked against the site's source).

In CI: the GitHub Action (`action.yml`, `audit: "true"`) runs it on every PR, posts one comment that updates in place, uploads SARIF for inline annotations, and fails the check on broken promises. Demo workflow: `.github/workflows/slopgate-audit-demo.yml` over `examples/pr-demo/`.

**Not checked (said in every report):** flows behind login or payment; server code no button reaches; whether a claim becomes true once an absent API key is configured; design and taste. A restyle is opt-in only (`examples/restyle-mode/`), never how a finding is fixed.

### Gate v2 details

Five more MCP tools (details and limits in `docs/GATE.md`): `design_brief` (real facts in, three divergent directions out), `gate_page` (real-browser PASS/FAIL at 3 widths: dead links, errors, template fingerprints, facts ledger), `gate_flow` (scripted login/checkout in a browser: failed steps, dead clicks), `gate_repo` (README claims vs code, judge Q&A from evidence), `list_rules` (253 rules from 10 credited libraries; the gate measures 23 in a browser, the rest guide generation). Skill: `claude-code/skills/slopgate-gate/SKILL.md`. Measured, not promised: `docs/GATE-EVAL.json`, `backend/data/slop-calibration.json`.

### Sandbox: mechanism and honest limits

The reproducer has three modes (`backend/slopgate/reproducer.py`, `sandbox_mode`):

- **Vercel Sandbox** (`SLOPGATE_SANDBOX=vercel`, used by the hosted broker): each PoC runs in a fresh Firecracker microVM with a deny-all network policy and a `timeout`, and the VM is destroyed afterwards (`backend/slopgate/sandbox_vercel.py`). Nothing from the broker's environment is passed in. When a PoC dies on `ModuleNotFoundError` for a module the repo does not provide itself, the policy is switched to PyPI-only (pypi.org and files.pythonhosted.org), that one package is installed as a wheel (`--only-binary=:all:`, so no build code runs), the policy is switched back to deny-all, and the PoC re-runs. At most 5 packages, 40 s per install, a 75 s deadline; if the re-lock fails the PoC does not run again. Python only. The PoC never runs with the network open (`backend/tests/test_sandbox_install.py`).
- **bubblewrap** (`bwrap`), the default when it is installed.
- **Plain subprocess**, the weakest, only on a private machine. With `SLOPGATE_PUBLIC=1` the broker refuses to run a PoC unsandboxed instead of falling back.

The bwrap command:

```
bwrap --unshare-user --unshare-net --die-with-parent \
  --ro-bind / / --dev /dev --proc /proc --tmpfs /etc \
  --bind <temp-dir> <temp-dir> --chdir <temp-dir> <interpreter> <poc>
```

Verified live: network is blocked (no-network namespace), writes outside the
temp dir fail (read-only root), writes inside the temp dir succeed, and a PoC
that only fails because of the blocked network is reported as
cannot-reproduce, never as a reproduction. If `bwrap` is not installed the
reproducer falls back to a plain subprocess with the network-import refusal
and records `sandbox: "subprocess"` (a weaker guarantee, stated in the
result), unless public mode is on, in which case the PoC is refused. Honest
limits of bwrap: it is OS-level namespace isolation, not a VM. A hostile PoC
runs as the same user inside the namespace, so on a machine you care about
use Vercel Sandbox or put a VM or container boundary around the broker.

### Public-host guards

With `SLOPGATE_PUBLIC=1` (set on the hosted broker) the API does not trust the
caller (`backend/slopgate/guard.py`, `backend/app.py`):

- `repo_path` is accepted only under `demo-repos/`; `repo_url` must be an https
  git URL that resolves to a public IP.
- The diagnose URL fetch refuses private, loopback and metadata addresses,
  re-checks every redirect, and stops at 1 MB.
- Per-IP rate limit, default 30 requests an hour (`SLOPGATE_RATE_LIMIT_PER_HOUR`).
- The report queue is a shared Postgres table on the hosted broker
  (`SLOPGATE_DATABASE_URL`, `backend/slopgate/store.py`); without it, an
  in-memory store capped at 500 reports. Request fields have
  length caps; the global exception handler returns no stack trace.

Hosts without `git` (a Vercel Function) fetch a GitHub codeload tarball at the
pinned commit. If that 404s the broker falls back to HEAD and records the
commit claim as MISSING. Commits of the seeded demo repos are checked against
`backend/data/repo_commits.txt`; a commit it cannot check is UNKNOWN, never
MISSING. Commit claims against arbitrary non-GitHub hosts cannot be checked
on the hosted broker.

### Language scope (honest)

PoC reproduction runs in the sandbox for **Python and TypeScript/JavaScript**
only (the reproducer detects those two languages; anything else reports
"could not detect PoC language"). For **C/C++** (and any other language)
Polira does the **evidence checks only** — file, function and commit
existence via ripgrep/text search — and a report with a real symbol but no
runnable PoC lands UNCONFIRMED, never CONFIRMED. That is exactly what the
two real-repo curl cases measure (`real-curl-hallucinated` → HALLUCINATED,
`real-curl-advisory` → UNCONFIRMED). C/C++ PoC reproduction (compile in the
sandbox, run the reproducer) is next, not done.

### Slop Diagnosis: the corpus

`POST /api/v1/diagnose` scores a page against distilled slop signatures and
explains, marker by marker, what the page shares with known slop and how to
fix it at the root. Each finding cites recurrence evidence, e.g. "seen in 13
of 117 analysed examples".

**Corpus quality story (honest numbers): 146 examples analysed in total
across two same-day samples (117 v1 + 29 v2), 32 recurring patterns
distilled, each counted pattern verified across at least 2 independent
examples.** The v1 sample of 117 is 95 real saved posts (45 Threads + 50
Instagram, mined in `docs/slop-markers-mined.md`) plus 22 live homepages
fetched from the Tranco top list by `scripts/build-corpus.py` (1,500
attempted over 27 minutes; only 22 fetched successfully — the egress proxy
killed the rest, and the count reports only what was actually analysed).
The live crawl corroborated three patterns the mined sample had at zero:
overused-fonts (5 live), delve-emdash-copy (5 live), identical-hero
(4 live); fake-testimonials rose from K=2 to K=11 (9 live). The v2 sample
of 29 (25 shitfa.st exhibits + 5 first-hand fetches, 4 counted once, +3
reporting-documented sites) added 9 patterns, none duplicating v1's 23;
the two samples are kept separate and never blended into one count
(`docs/CORPUS-EXPANSION-2026-12-02.md`). 2 patterns are verified by named
anti-slop-skill corroboration instead of a sample count, and are labelled
as such. I do not claim a billion: a real verifiable corpus beats a fake
one.

### Slop to Product: details

`POST /api/v1/rebuild {url}` or `{html}`, page `/rebuild`. It rebuilds a slop page from only the
concrete sentences it already has:
- drops unsourced stats, social proof, fake quotes, superlatives, buzzwords and dead links, using the
  gate's own patterns;
- draws an original deterministic SVG mark, wordmark and share card;
- fixes the basics (meta, og, favicon, one h1, no sideways scroll, alt text);
- returns before/after slop scores and a `needs_human` list.

It never writes new claims. On 110 real slop-sample sites, under the final gate rules, the browser gate went from
**91 → 109 PASS** (errors 21 → 1), median slop score 15 → 3, and no page got worse or went from PASS to FAIL.
The gate is a defect lint, not a quality score: a PASS means no checkable defect, not "good" (`docs/REAL-VS-SLOP.md`).
A page that is all slop comes back nearly empty with a list of what to write, and the gate still fails it:
all 12 fictional slop pages stay FAIL by design (`docs/REBUILD.md`, `docs/REBUILD-RESULTS.json`).

### Infrastructure notes

Demo data: the seeded demo repos are sample data. If the broker is unreachable, the website's four preset buttons show a scripted walkthrough, labelled "scripted walkthrough" in the UI and never presented as a live verdict; free-text input is disabled in that state.


- **Redis client: `redis` (redis-py 8.2.0).** The package `radish` on PyPI is
  a Django/lettuce BDD test-tools package, not a Redis client — it is not
  used and never was. Cache TTLs: verdicts 1h, evidence 30min, embeddings
  24h, diagnosis 1h. If Redis is down, the broker falls back to an
  in-memory cache and keeps serving (`/health/ready` reports the
  degradation; the deterministic core never needs Redis or an LLM).
- **Docker: the image was not built on my build machine.** `docker build`
  failed pulling `python:3.12-slim` with a TLS handshake timeout to Docker
  Hub. `backend/Dockerfile` (which copies `demo-repos/`) and
  `docker-compose.yml` are validated by review only. The live deployment
  does not use Docker; it runs on Vercel.
- **Cost & scale — now / next:** the deterministic path (evidence,
  reproducer, dedup, judge) runs with no LLM and no paid API, so the
  marginal cost per report is $0 and the only paid dependency is the
  optional LLM (explanation prose behind `SLOPAGATE_LLM_JUDGE=1`, and
  parser gap-filling behind `SLOPAGATE_LLM_PARSER=1`, both needing
  `OPENAI_API_KEY` and both off on the hosted deployment); the system
  returns the same verdicts without it.
  Measured verdict latency on the 13 seeded fixtures (`benchmarks/REPORT.md`
  §3, `docs/benchmark-results.json`, 4 Dec 2026, Windows laptop, one run):
  median 0.287 s, p95 8.856 s, max 18.888 s; the slow cases are the real
  bugs that run a PoC and the fixer. Real-repo clone time is not included and
  is unmeasured as a separate figure. Repo clones are cached
  per (url, commit) in-process for the life of the broker process, so a
  second report against the same commit does not re-clone. **Now:** reports
  arrive by paste into the dashboard or MCP. **Next:** a GitHub Private
  Vulnerability Reporting webhook so reports flow in automatically, plus
  C/C++ PoC reproduction. The hosted report queue is a shared Postgres
  table, so every function instance serves the same queue; the receipt
  log is still a per-instance file under `/tmp` (see `docs/DEPLOY.md`).
