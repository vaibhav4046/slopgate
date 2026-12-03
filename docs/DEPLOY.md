# Deploying SlopGate

Status: **prepared, not deployed.** There is no live deployment yet
(judge C3). Everything below is ready to run; the steps under "What
Vaibhav must do" need his GitHub login, his Vercel auth, and a Fly.io
account, so only he can do them. Do not deploy on his behalf.

## Known gap — read before deploying (found 2 Dec 2026, verified)

**The Docker image does not contain the seeded demo repos, so the
live demo's presets return the wrong verdict on any Docker-based
broker (Fly.io / Railway / Render) until this is fixed.** The
frontend's live demo always posts `repo_path: demo-repos/py-buggy`
(or `ts-buggy`), and `_resolve_repo_path` resolves that relative to
the project root — but `backend/Dockerfile` copies only `backend/`,
so `/app/demo-repos` does not exist in the image. The broker then
fails to acquire the repo (evidence error), the judge blocks
DUPLICATE on evidence error, nothing is disproved so HALLUCINATED
never fires, and the PoC cannot import the demo code — so **every
preset returns UNCONFIRMED** instead of CONFIRMED / HALLUCINATED /
DUPLICATE. The fix is one line in `backend/Dockerfile` (see Option A
below): `COPY demo-repos ./demo-repos`. That line is NOT yet in the
Dockerfile — it is a code change for Vaibhav to approve, not a doc
edit — so until it lands, verify a Docker broker against a real
public repo instead (see "Broker — verify after deploy"). On a
full-checkout host (Option C/D) the seeded demo works as written.

## The two halves

| Half | What it is | Where it runs |
|---|---|---|
| Frontend | Next.js 16 app in `web/` (`output: "standalone"`) — landing, live demo, dashboard, Slop Diagnosis | Vercel |
| Broker | FastAPI app in `backend/` (`backend/app.py`) — the verifier pipeline, Slop Diagnosis, receipts | Any host that runs Python 3.12 + git + bubblewrap (Fly.io, Railway, Render, or a VPS; see below) |

The frontend talks to the broker at `NEXT_PUBLIC_SLOPGATE_API_URL`.
**Without a reachable broker the frontend still builds and serves, but
it will not invent verdicts:** free-text submission is disabled and
only the four scripted presets run as a static walkthrough (judge C5).
A live deployment therefore means both halves up, with the env var
pointing at the broker.

## Frontend — Vercel

`web/vercel.json` is committed. Vercel auto-detects Next.js; the file
exists so the framework choice is explicit and reviewable, and it pins
the default build/install commands (`npm run build`, `npm install`).

1. In the Vercel dashboard: **Add New → Project → import the
   `slopgate` repo** (after Vaibhav pushes it to GitHub).
2. **Root Directory: `web`** (the repo root is not a Next.js app).
3. Framework Preset: Next.js (auto-detected). Build command and
   output are the Next.js defaults, already pinned in `vercel.json`;
   do not override them.
4. Environment variable (Production):
   - `NEXT_PUBLIC_SLOPGATE_API_URL` = the broker's public URL, e.g.
     `https://slopgate-broker.fly.dev` (no trailing slash).
   - This is a `NEXT_PUBLIC_` variable: it is baked into the client
     bundle at build time. If the broker URL changes, redeploy the
     frontend.
5. Deploy. Verify: open the deployment, run a preset in the live demo,
   and confirm the header reads "live backend" (not "static
   walkthrough"). If it reads "static walkthrough", the broker URL is
   wrong or the broker is down — check the broker first.

No other frontend env vars exist. There are no secrets in the frontend.

## Broker — hosting options

The broker is a plain Python service. It needs: Python 3.12, `git`,
`ripgrep`, and `bubblewrap` (`bwrap`) for the sandboxed PoC runner.
Without `bwrap` the reproducer falls back to a plain subprocess (the
verdict records `sandbox: "subprocess"` — see
`backend/slopgate/models.py`, `ReproducerResult.sandbox`, default
`"subprocess"`; the other value is `"bwrap"`).

**Option A — Fly.io (recommended for the demo):** no `fly.toml` is
committed, so `fly launch` generates one interactively. From the repo
root:

```bash
fly launch --dockerfile backend/Dockerfile   # answer: app name, region;
                                             # internal_port must be 8000 —
                                             # the Dockerfile listens on
                                             # port 8000, hardcoded (see
                                             # PORT row below)
fly secrets set SLOPAGATE_SIGNING_KEY="$(python3 -c "import os,base64; print(base64.b64encode(os.urandom(32)).decode())")"
fly deploy
```

`DATABASE_URL` / `REDIS_URL` are only set if Postgres / Redis are
actually provisioned for the broker — the demo runs without them
(TF-IDF dedup, in-memory cache), so do not invent values for them.

Before deploying, decide on the demo repos (see "Known gap" above):
the seeded demo presets only work on the broker if the image
contains `demo-repos/`. The one-line fix, in `backend/Dockerfile`
after the `COPY backend/ ./backend/` line:

```dockerfile
COPY demo-repos ./demo-repos
```

This is a code change, not yet committed — approve it first, then
`fly deploy` picks it up. Without it, the live demo presets return
UNCONFIRMED (see "Known gap") and the POST verify below must use a
real public repo instead.

**Option B — Railway / Render:** same Dockerfile; set the same env
vars. **The start command is not `uvicorn ... --port 8000` here:**
the Dockerfile hardcodes port 8000 and does not read `$PORT`, while
Railway/Render assign the port dynamically — override the start
command to `uvicorn app:app --host 0.0.0.0 --port $PORT` (run from
`backend/`). The same `demo-repos` caveat as Option A applies.

**Option C — a VPS with Docker:** `docker compose up --build`
(`docker-compose.yml` at the repo root: Postgres + pgvector, Redis,
broker). Note: this exact compose file was **not run end-to-end** on
the build machine — `docker build` failed there pulling
`python:3.12-slim` (TLS handshake timeout to Docker Hub; the daemon's
network was restricted). Build it on a machine with normal Docker Hub
access first.

**Option D — a VPS without Docker:** `python3.12 -m venv .venv &&
.venv/bin/pip install -r backend/requirements.txt`, then
`cd backend && .venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000`.
Postgres and Redis are both optional (below); the broker serves
without them.

## Broker — environment variables

| Variable | Required? | What it does |
|---|---|---|
| `SLOPAGATE_SIGNING_KEY` | Strongly recommended | Base64 of 32 raw bytes. Pins the Ed25519 receipt-signing key so every receipt from every process verifies under one stable publisher identity. **If unset, each process generates a fresh key** (judge C17): receipts still verify offline — the public key is embedded in each receipt — but there is no stable publisher identity across restarts. Generate with: `python3 -c "import os,base64; print(base64.b64encode(os.urandom(32)).decode())"`. Rotate by setting a new value and redeploying; old receipts keep verifying under their own embedded public key, but a verifier that pins one publisher key must be told about the rotation. Treat the value as a secret: set it in the host's secret store, never commit it. |
| `DATABASE_URL` | No | Postgres (pgvector) for embedding dedup. If unset, dedup uses TF-IDF (`/health/ready` reports "TF-IDF dedup fallback in use"). The seeded eval (12/12) was measured with the TF-IDF path. |
| `REDIS_URL` | No | Redis cache (`redis://localhost:6379/0` default). If unreachable, the broker falls back to an in-memory cache and keeps serving (`/health/ready` reports `degraded`). |
| `PORT` | Host-dependent | Fly/Railway/Render set this, but the Dockerfile does **not** read it — it hardcodes `--port 8000`. On Fly, set `internal_port = 8000` in the generated `fly.toml`; on Railway/Render, override the start command to use `$PORT` (see Option B). |
| `OPENAI_API_KEY` | No | Optional. Enables the explanation-only LLM (parser + judge). The LLM never sets a verdict bit; without the key the broker runs the deterministic path only, with the same verdicts. `/health/ready` reports `not_configured` when unset. |
| `SLOPAGATE_LLM_JUDGE` | No | Set to `1` (with `OPENAI_API_KEY`) to enable the explanation-only LLM. Any other value — including unset — means deterministic only. |

No other env vars. There is no Anthropic key: the verifier is
deterministic and the judge LLM is explanation-only by design, so the
broker needs no model credentials at all to serve verdicts.

## Broker — verify after deploy

```bash
curl https://<broker>/health/live    # {"status": "ok", ...}
curl https://<broker>/health/ready   # per-dependency readiness
curl https://<broker>/api/v1/health  # {"status": "ok", ...}
curl https://<broker>/api/v1/diagnose/patterns | python3 -c \
  "import json,sys; d=json.load(sys.stdin); print(len(d['signatures']))"
# expect 32 (23 v1 + 9 v2, merged by the loader — verified 2 Dec 2026)
```

Seeded-demo POST — **only on a host where `demo-repos/` is present
(full checkout, Option C/D, or a Docker image built after the
`COPY demo-repos` fix in Option A):**

```bash
curl -s -X POST https://<broker>/api/v1/reports \
  -H 'Content-Type: application/json' \
  -d '{"report_text": "Title: ZeroDivisionError in divide()\n\nThe `divide()` function in `py_buggy/calc.py` crashes with ZeroDivisionError when the divisor is zero.\n\nReproduce with:\n\n```python\nfrom py_buggy.calc import divide\ndivide(100, 0)\n```\n", "repo_url": "github.com/slopgate-demo/py-buggy", "commit": "25092aac068db03cb45bc7df8645ac7b4db5bbe6", "repo_path": "demo-repos/py-buggy"}'
# expect verdict CONFIRMED
```

**On a Docker broker built without the `COPY demo-repos` fix, the
command above returns UNCONFIRMED, not CONFIRMED** (see "Known gap"):
`repo_path` points at a directory that is not in the image, the
broker cannot acquire the repo, and the judge honestly refuses to
confirm. That is the broker working correctly against a missing repo
— do not "fix" it by editing the verdict. Either apply the
`COPY demo-repos` fix and redeploy, or verify against a real public
repo instead (omit `repo_path`; the broker clones `repo_url` — this
only works for real public repos, the demo repos have no public
remote):

```bash
curl -s -X POST https://<broker>/api/v1/reports \
  -H 'Content-Type: application/json' \
  -d '{"report_text": "<a real report against a real public repo>", "repo_url": "https://github.com/<owner>/<repo>", "commit": "<a real commit sha>"}'
# expect a verdict with evidence attached; CONFIRMED only if the PoC
# actually reproduces against the cited code
```

## What Vaibhav must do (checklist — nobody else can)

Do these in order. Nothing here needs anyone else's credentials:
GitHub login (push), a Fly.io account (broker; free tier — `fly auth
signup` if you have none), and Vercel auth (frontend).

- [ ] **0. Decide the demo-repos fix.** The live demo presets only
  return the right verdicts if the broker image contains
  `demo-repos/` (see "Known gap"). Approve adding one line to
  `backend/Dockerfile` after `COPY backend/ ./backend/`:
  `COPY demo-repos ./demo-repos`. Without it, the deployed live
  demo shows UNCONFIRMED for every preset — deploy anyway only if
  you accept that and verify against a real public repo instead.
- [ ] **1. Push the repo to GitHub as public `slopgate`** (needs his
  `gh` login; the tree is clean and ready — see README "Status",
  which lists what still needs him).
- [ ] **2. Deploy the broker on Fly.io** (needs his Fly.io account):
  `cd` to the repo root, then `fly launch --dockerfile
  backend/Dockerfile` (app name, region, `internal_port = 8000`),
  then `fly secrets set SLOPAGATE_SIGNING_KEY="$(python3 -c "import
  os,base64; print(base64.b64encode(os.urandom(32)).decode())")"`
  — keep a copy of that key somewhere safe; losing it means new
  receipts sign under a new identity — then `fly deploy`. Note the
  broker URL it prints, e.g. `https://slopgate-broker.fly.dev`.
- [ ] **3. Verify the broker** (commands in "Broker — verify after
  deploy"): `/health/live` returns `{"status": "ok", ...}`;
  `/api/v1/diagnose/patterns` returns 32 signatures; the seeded
  POST returns CONFIRMED (only if step 0 was done — otherwise
  verify against a real public repo and expect an evidenced
  verdict, CONFIRMED only if the PoC reproduces).
- [ ] **4. Create the Vercel project from that repo, Root Directory
  `web`** (needs his Vercel auth). Set Production env var
  `NEXT_PUBLIC_SLOPGATE_API_URL` to the broker URL from step 2
  (no trailing slash); redeploy if the URL changes later, because
  the value is baked into the client bundle at build time.
- [ ] **5. Verify the frontend:** open the deployment, run a preset
  in the live demo, and confirm the header reads "live backend"
  (not "static walkthrough"). If it reads "static walkthrough",
  the broker URL is wrong or the broker is down — check the broker
  first. If it reads "live backend" but every preset says
  UNCONFIRMED, the broker is up but `demo-repos/` is missing from
  the image — see step 0.
- [ ] **6. Submit to Devpost before Mon 7 Dec 2026 05:00 GMT** (hard
  deadline). Draft the submission text from the README (numbers
  there are the verified ones) — do not submit before the demo
  video and screenshots are final.

## What is NOT deployed, and why it is fine

- **Postgres / Redis:** optional. The demo runs fully on the TF-IDF
  dedup path and the in-memory cache. Add them when traffic needs them,
  not before.
- **Kubernetes (`k8s/`):** manifests exist for a production rollout;
  not needed for the hackathon demo and not applied anywhere.
- **MCP server (`mcp-server/`):** runs on the user's own machine via
  Claude Code (`claude mcp add`), not on a server. No deploy needed.
