# SlopGate on Kubernetes

Everything in this directory deploys the SlopGate stack — Postgres +
pgvector, Redis, the FastAPI broker, the Next.js dashboard, the MCP
server, and HPAs — into the `slopgate` namespace.

## Status: what is real and what is not (read this first)

These manifests were written against the repo as it stands on 2 Dec 2026
(Day 1 of the Zyrelyx sprint). Two things the manifests assume do **not**
exist yet, so a blind `kubectl apply` will create pods that never become
Ready. That is deliberate: the probes are written against the intended
contract, and failing probes surface the missing pieces instead of hiding
them.

| Gap | What is missing | Effect on this deploy |
|---|---|---|
| **Broker** | `backend/app.py` does not exist; only the core package (`backend/slopgate/`) has landed. No Dockerfile for `backend/` either. | Broker pods run the placeholder image `slopgate/broker:latest` and the `/health/ready` + `/health/live` probes fail until `app.py` implements them. The documented endpoint today is `GET /api/v1/health` (`docs/API.md`). |
| **Dashboard** | `web/src/app/` has only `globals.css` — no `layout.tsx`, no `page.tsx` — and `package.json` has no `build`/`start` scripts. No Dockerfile for `web/` either. | Dashboard pods run the placeholder image and the `/` probes fail until the pages land. |
| **MCP server** | SSE transport verified in `mcp-server/server.py` (`--transport sse`, port 8001, `GET /sse` + `POST /messages/`). No Dockerfile for `mcp-server/` yet. | `mcp-server` pod runs the placeholder image `slopgate/mcp-server:latest`; build the image first (see below). |

Also missing from the repo: `backend/pipeline.py` and `backend/judge.py`
(the pipeline and the signed-verdict judge), `backend/tests/` (empty
directory), `demo-repos/` (empty), and any `docker-compose.yml`. The
`postgres-init` ConfigMap schema is inferred from the SQL in
`backend/slopgate/dedup.py` — it is the only schema definition in the repo
until migrations land.

## Prerequisites

- A cluster (`kind`, `minikube`, or a cloud cluster) with `kubectl`
  pointed at it, and `metrics-server` for the HPAs (kind: enabled by
  default in recent releases; minikube: `minikube addons enable
  metrics-server`).
- The three images built and pushed (or built locally with kind/minikube's
  image loading). **No Dockerfiles exist in the repo yet** — add one per
  component first, then:

```bash
# From the repo root. Replace the registry with your own.
docker build -t slopgate/broker:latest    ./backend
docker build -t slopgate/dashboard:latest ./web
docker build -t slopgate/mcp-server:latest ./mcp-server
# kind:  kind load docker-image slopgate/broker:latest slopgate/dashboard:latest slopgate/mcp-server:latest
# minikube: minikube image load slopgate/broker:latest ...
```

The manifests use `imagePullPolicy: IfNotPresent` and the tags above, so
locally-loaded images work without a registry.

## Deploy

```bash
# 1. Secrets — placeholders only in the example. Fill in real values.
cp secrets.yaml.example secrets.yaml
# edit POSTGRES_PASSWORD (must match in DATABASE_URL), OPENAI_API_KEY
kubectl apply -f secrets.yaml

# 2. Everything else (namespace, ConfigMaps, Postgres, Redis, broker,
#    dashboard, MCP server, HPAs).
kubectl apply -k .

# 3. Watch the rollout.
kubectl -n slopgate get pods -w
kubectl -n slopgate rollout status deployment/broker
kubectl -n slopgate rollout status deployment/dashboard
kubectl -n slopgate rollout status statefulset/postgres
kubectl -n slopgate rollout status deployment/redis
```

Expected state once the two remaining gaps above are closed: every pod
`Running` and `READY 1/1`. Until then, expect the broker and dashboard
pods to sit at `READY 0/1` (probes failing — see the Status table), and
Postgres, Redis and the MCP server to be `READY 1/1`.

## Reach the services (port-forward)

```bash
kubectl -n slopgate port-forward svc/broker 8000:8000 &
kubectl -n slopgate port-forward svc/dashboard 3000:3000 &
kubectl -n slopgate port-forward svc/mcp-server 8001:8001 &   # SSE: GET /sse, POST /messages/
kubectl -n slopgate port-forward svc/postgres 5432:5432 &     # psql only, debug
kubectl -n slopgate port-forward svc/redis 6379:6379 &        # redis-cli only, debug

curl localhost:8000/api/v1/health        # broker health (documented endpoint)
curl localhost:3000/                     # dashboard
```

## How scaling behaves under load

- **Broker** (`hpa.yaml`): 2 replicas minimum, 10 maximum. Scales up when
  average CPU across pods passes **70%** or average memory passes **80%**
  (either metric alone triggers a scale-up). Scale-down waits 5 minutes
  after load drops, so a short spike does not flap replicas up and down.
  Broker work is CPU-heavy in bursts (cloning a repo, running a PoC in
  the sandbox, running pytest in the fixer), so expect replicas to jump
  during a batch of audits and settle back to 2 afterwards.
- **Dashboard** (`hpa.yaml`): 2 to 6 replicas, CPU 70%. The dashboard is
  mostly static serving plus API proxying, so it scales far less often.
- **Postgres / Redis / MCP server**: fixed at 1 replica. Postgres is a
  StatefulSet with a 5 Gi PVC; Redis is a Deployment with a 2 Gi PVC and
  AOF persistence (`--appendonly yes`, `--maxmemory-policy allkeys-lru`,
  256 MB cap). The MCP server is fixed at 1 because its verdict ledger
  (`mcp-server/data/verdicts.jsonl`) is local to the pod — scaling it
  would split the ledger. Its volume is `emptyDir` today, so the ledger
  is lost if the pod is rescheduled; swap it for a PVC if the ledger must
  survive restarts.
- **Without metrics-server** the HPAs report `Unknown` and never scale;
  the Deployments keep running at their base replica counts (broker 2,
  dashboard 2). Check with `kubectl -n slopgate get hpa`.

## Graceful degradation — implemented vs planned

Every claim below was checked against the code in `backend/slopgate/`,
`mcp-server/server.py` and `web/src/lib/api.ts`. Anything the code does
not do yet is marked **planned, not yet implemented** — do not present it
to judges as working behaviour.

### Redis is down
- **Planned, not yet implemented.** No backend code reads Redis at all:
  there is no Redis client, no `REDIS_URL` anywhere in `backend/` or
  `mcp-server/`. The intended design is: broker caches verdicts in Redis
  (AOF-persisted, see `redis.yaml`) and falls back to Postgres, then to
  the in-memory TF-IDF dedup store, when Redis is unreachable. Until the
  cache code lands, a Redis outage is invisible to the broker because
  nothing talks to Redis — the `REDIS_URL` in `broker-config` is wired
  and waiting.
- What **is** implemented today: `EvidenceAgent` caches cloned repos
  in-process and in a temp dir (`evidence.py`, `_CACHE_ROOT`), so
  re-auditing the same repo+commit does not re-clone.

### The LLM is down (or no key)
- **Implemented — at the parser level.** `parser.py` runs a deterministic
  regex pass first and only then, when `SLOPAGATE_LLM_PARSER=1` and
  `OPENAI_API_KEY` is set, runs an optional LLM fill for fields the regex
  missed. `_llm_fill` swallows every exception and leaves the regex
  results untouched, so an OpenAI outage, a bad key or a timeout costs
  nothing: parsing still returns. The LLM never decides a verdict — the
  evidence check is deterministic (`evidence.py`: file/function/commit
  existence via ripgrep + AST, no LLM).
- **Caveat:** there is no end-to-end pipeline yet (`pipeline.py` and
  `judge.py` have not landed), so today no component returns a verdict
  at all, LLM or no LLM. The degradation story above applies to the
  parser as it stands.

### Postgres is down
- **Partially implemented — dedup only.** `DedupAgent` checks
  `pgvector_available()` (`DATABASE_URL` set) and its pgvector query
  raises if the database is unreachable; callers are expected to fall
  back to the in-memory TF-IDF store (`dedup.py`: "callers must fall
  back to TF-IDF"). So duplicate detection keeps working without
  Postgres, just less precisely (TF-IDF over the in-memory store instead
  of embeddings). What is **planned, not yet implemented**: a broker-wide
  read-only degraded mode serving cached verdicts from Redis when
  Postgres is down — that needs the broker, the cache layer and the
  verdict store, none of which exist yet.
- **MCP server path is genuinely degraded-safe today:** `list_verdicts`
  and the `slopgate://verdicts` resource read the local JSONL ledger
  (`mcp-server/data/verdicts.jsonl`) and work even when the broker and
  Postgres are not running (`server.py` header comment). The ledger is
  hash-chained, so a missing Postgres does not lose the audit trail for
  verdicts produced through the MCP server.

### Broker is down
- **Implemented — dashboard side.** `web/src/lib/api.ts` falls back to
  seeded demo data whenever the backend is unreachable or
  `NEXT_PUBLIC_SLOPGATE_API_URL` is unset: `listReports`/`getReport`
  return the seeded fixtures, `submitReport` runs the local mock
  pipeline, and every result is labelled `source: "live" | "seeded"` so
  the UI says honestly where the data came from. The dashboard never
  shows a fake "live" verdict from a dead backend.

## Tear down

```bash
kubectl delete -k .
kubectl delete -f secrets.yaml
kubectl delete pvc -n slopgate --all   # deletes Postgres + Redis data
```

## Files

| File | Contents |
|---|---|
| `namespace.yaml` | `slopgate` namespace |
| `configmaps.yaml` | `broker-config`, `dashboard-config`, `postgres-init` (schema SQL) |
| `secrets.yaml.example` | Template only — copy to `secrets.yaml`, fill in, never commit |
| `postgres.yaml` | StatefulSet (pgvector/pgvector:pg16) + Service + 5 Gi PVC |
| `redis.yaml` | Deployment (redis:7-alpine, AOF) + Service + 2 Gi PVC |
| `broker.yaml` | Deployment (2 replicas, probes `/health/ready`, `/health/live`) + Service :8000 |
| `dashboard.yaml` | Deployment (2 replicas, probes `/`) + Service :3000 |
| `mcp-server.yaml` | Deployment (1 replica, SSE :8001, tcpSocket probes) + Service |
| `hpa.yaml` | Broker HPA (CPU 70%, mem 80%, 2–10) + dashboard HPA (CPU 70%, 2–6) |
| `kustomization.yaml` | Kustomize entry point |
