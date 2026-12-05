# Deploying SlopGate

Status: **deployed on Vercel** as two projects from this repo.

| Half | What it is | Live URL | Vercel project root |
|---|---|---|---|
| Frontend | Next.js 16 app in `web/`: landing, live demo, dashboard, Slop Diagnosis | https://slopgate-ten.vercel.app | `web` |
| Broker | FastAPI app (`backend/app.py`) served as a Vercel Python Function: verifier pipeline, Slop Diagnosis, receipts | https://slopgate-api.vercel.app | repo root |

The frontend talks to the broker at `NEXT_PUBLIC_SLOPGATE_API_URL`.
Without a reachable broker the frontend still builds and serves, but it
does not invent verdicts: free-text submission is disabled (C5).

## Broker on Vercel

Files at the repo root that make the broker a Vercel project:

- `api/index.py`: the function entry. It imports the FastAPI app from
  `backend/app.py` and restores the original request path.
- `vercel.json`: rewrites every path to `api/index`, sets
  `maxDuration: 120`, and includes `backend/app.py`, `backend/slopgate/`,
  `backend/data/`, the adversarial cases/results and `demo-repos/` in
  the function bundle.
- `requirements.txt`: the broker's runtime deps (including `vercel` for
  the Sandbox SDK).
- `.vercelignore`: keeps the frontend, docs, MCP server and other
  folders out of the broker deployment.

PoCs run in **Vercel Sandbox** (`backend/slopgate/sandbox_vercel.py`):
the PoC and a copy of the repo under test are uploaded to a fresh
Firecracker microVM with a deny-all network policy and run under
`timeout`; the VM is destroyed afterwards. A missing Python dependency is the
one exception: a PyPI-only policy is opened for that single wheel install and
re-locked to deny-all before the PoC re-runs (see docs/ARCHITECTURE.md). Inside a Vercel Function the
SDK authenticates with the request's OIDC token; locally it uses
`VERCEL_OIDC_TOKEN` from `vercel env pull`.

A Vercel Function has no `git`, so the broker fetches a GitHub codeload
tarball at the pinned commit (falling back to HEAD and recording the
commit claim as MISSING if the commit 404s). The seeded demo repos are
plain trees, so their commit claims are checked against
`backend/data/repo_commits.txt`. **Regenerate it before every deploy:**

```bash
git rev-list HEAD > backend/data/repo_commits.txt
```

A commit the broker cannot check is reported UNKNOWN, never MISSING.
Commit claims against non-GitHub hosts cannot be checked on this host.

Deploy steps:

1. Regenerate `backend/data/repo_commits.txt` (above).
2. Create a Vercel project from the repo with the **root directory at
   the repo root** (not `web`).
3. Set the environment variables below (at least `SLOPGATE_PUBLIC=1`
   and `SLOPGATE_SANDBOX=vercel`), and enable Vercel Sandbox for the
   project.
4. Deploy, then run the checks in "Verify after deploy".

## Frontend on Vercel

1. Create a Vercel project from the repo with **Root Directory `web`**.
   Framework preset Next.js; `web/vercel.json` pins the default build
   and install commands.
2. Production env var `NEXT_PUBLIC_SLOPGATE_API_URL` =
   `https://slopgate-api.vercel.app` (no trailing slash). It is baked
   into the client bundle at build time, so redeploy the frontend if
   the broker URL changes.
3. Optional: `NEXT_PUBLIC_SITE_URL` (metadata base URL; defaults to
   `https://slopgate-ten.vercel.app`).

There are no secrets in the frontend.

## Broker environment variables

Each `SLOPGATE_*` variable is also read under the legacy `SLOPAGATE_*`
spelling (`backend/slopgate/config.py`).

| Variable | Hosted value / default | What it does |
|---|---|---|
| `SLOPGATE_PUBLIC` | `1` on the hosted broker | Public mode: `repo_path` only under `demo-repos/`; `repo_url` must be an https git URL resolving to a public IP; the diagnose URL fetch refuses private, loopback and metadata addresses, re-checks redirects and stops at 1 MB; per-IP rate limit on; a PoC is refused rather than run without a sandbox. |
| `SLOPGATE_SANDBOX` | `vercel` on the hosted broker | `vercel` runs PoCs in Vercel Sandbox. `auto` (default) uses bubblewrap when installed, else a plain subprocess, which public mode refuses. |
| `SLOPGATE_RATE_LIMIT_PER_HOUR` | default `30` | Costly requests (repo fetch + PoC run, URL fetch) per client IP per hour, in public mode. |
| `SLOPGATE_ALLOWED_ORIGINS` | default `*` | Comma-separated CORS origins. No cookies or auth headers are used. |
| `SLOPGATE_SIGNING_KEY` | strongly recommended | Base64 of 32 raw bytes; pins the Ed25519 receipt key. If unset, each process generates its own key: receipts still verify offline (the public key is in each receipt), but there is no stable publisher identity across instances. Generate with `python3 -c "import os,base64; print(base64.b64encode(os.urandom(32)).decode())"`. Keep it in the host's secret store. |
| `SLOPGATE_RECEIPT_LOG` | default `backend/data/receipts.jsonl` | Path of the receipt log. On Vercel only `/tmp` is writable, so point it there. |
| `SLOPGATE_DATABASE_URL` | set on the hosted broker | Shared report queue (`backend/slopgate/store.py`). Table: `CREATE TABLE reports (id text PRIMARY KEY, created_at text NOT NULL, data jsonb NOT NULL)`, created by the DB owner; the app role only needs read/write. If the database is down, verdicts are kept in memory and `/health/ready` still answers. |
| `DATABASE_URL` | not set on the hosted broker | Postgres with pgvector for embedding dedup. Unset means the in-memory TF-IDF fallback (`/health/ready` says so). |
| `REDIS_URL` | not set on the hosted broker | Redis cache; otherwise an in-memory cache with TTLs. |
| `OPENAI_API_KEY` + `SLOPGATE_LLM_JUDGE=1` | not set | Optional explanation-only LLM. It never sets a verdict; without it the verdicts are the same. |
| `SLOPGATE_LLM_PARSER=1` | not set | Optional LLM fill-in for fields the regex parser missed. |

## Verify after deploy

```bash
curl https://slopgate-api.vercel.app/api/v1/health    # {"status": "ok", ...}
curl https://slopgate-api.vercel.app/health/ready     # per-dependency readiness
curl https://slopgate-api.vercel.app/api/v1/diagnose/patterns | python3 -c \
  "import json,sys; d=json.load(sys.stdin); print(len(d['signatures']))"
# expect 32
```

Seeded demo report (the function bundle includes `demo-repos/`):

```bash
curl -s -X POST https://slopgate-api.vercel.app/api/v1/reports \
  -H 'Content-Type: application/json' \
  -d '{"report_text": "Title: ZeroDivisionError in divide()\n\nThe `divide()` function in `py_buggy/calc.py` crashes with ZeroDivisionError when the divisor is zero.\n\nReproduce with:\n\n```python\nfrom py_buggy.calc import divide\ndivide(100, 0)\n```\n", "repo_url": "github.com/slopgate-demo/py-buggy", "commit": "393209fa839db43fb88263b689a10e903e029846", "repo_path": "demo-repos/py-buggy"}'
# expect verdict CONFIRMED, reproduction sandbox "vercel-sandbox"
```

Guard checks (each should return HTTP 400): a `repo_path` outside
`demo-repos/`, a `repo_url` pointing at a local address, and a diagnose
URL of `http://169.254.169.254/` or `http://localhost/`.

Result on 4 Dec 2026: the hallucinated preset returned HALLUCINATED
(0.8s), the real Python bug CONFIRMED in Vercel Sandbox (2.5s), the
duplicate preset DUPLICATE, the prompt-injection preset HALLUCINATED,
the `ts-buggy` real bug CONFIRMED (2.1s), a real GitHub repo with an
invented function HALLUCINATED (3.0s), and all four unsafe inputs were
refused with HTTP 400 (`docs/EVIDENCE.md` §5c).

## Known limits of the hosted broker

- **The receipt log is per instance.** The report queue is a shared
  Postgres table (`SLOPGATE_DATABASE_URL`), but the hash-chained
  receipt log is a file under `/tmp`, so each function instance keeps
  its own chain. Every receipt still verifies offline with the pinned
  key.
- **Dedup is TF-IDF**, not pgvector, because `DATABASE_URL` is not set.
- **Commit claims for non-GitHub hosts** cannot be checked (no git).
- **Behaviour audit and gate tools** drive a real browser and run where
  the agent runs (MCP server or CLI), not on the hosted broker.

## Other hosts

The broker also runs anywhere with Python 3.12, `git` and `ripgrep`;
add `bubblewrap` for the sandbox.

- **Docker:** `backend/Dockerfile` (copies `backend/` and `demo-repos/`,
  listens on port 8000, does not read `$PORT`). On Railway or Render,
  override the start command to `uvicorn app:app --host 0.0.0.0 --port
  $PORT` from `backend/`. `docker-compose.yml` adds Postgres (pgvector)
  and Redis. The image was not built on my build machine (Docker Hub
  TLS timeout), so the Dockerfile and compose file are reviewed, not
  run.
- **Without Docker:** `python3.12 -m venv .venv &&
  .venv/bin/pip install -r backend/requirements.txt`, then
  `cd backend && ../.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000`.
- **Kubernetes:** manifests in `k8s/`, not applied to any cluster.

If the host is internet-facing, set `SLOPGATE_PUBLIC=1`; without
bubblewrap or Vercel Sandbox, public mode refuses to run PoCs.

## MCP server

The MCP server (`mcp-server/`) runs on the user's own machine through
Claude Code, Claude Desktop or Codex, or through the Claude Code plugin.
It is not deployed. See `docs/mcp-client-setup.md`.

A three-tool subset is served by the broker as a remote MCP endpoint at `/mcp` (stateless Streamable HTTP, no sign-in). See `docs/API.md`.
