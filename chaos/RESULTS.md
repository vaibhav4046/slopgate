# SlopGate Chaos Monkey — results

Measured run, **3 Dec 2026, 06:04:13 UTC** (started_at in
`last-run.json`). One run, one scenario each — these are single
measurements, not averages. Full probe-by-probe evidence is in
[`last-run.json`](last-run.json); nothing below is claimed beyond what
that file shows.

Method: a local broker on 127.0.0.1, probed in the same fixed order
before and after each fault — `/health/live`, `/api/v1/health`,
`/health/ready`, `/api/v1/diagnose/patterns`, `/api/v1/corpus`,
`POST /api/v1/diagnose`. "Broke first" is the first probe in that
order that did not return 2xx.

## kill-server (Chaos Monkey — SIGKILL the broker)

- Baseline: **6/6 probes ok** (latencies 3.9, 2.2, 2.3, 6.3, 12.5,
  13.7 ms).
- After the kill: **0/6 ok**.
- **Broke first: `GET /health/live`** — `ConnectError: [Errno 111]
  Connection refused`, 0.8 ms. Everything fails at once once the
  process is dead; the liveness probe is simply first in line.
- **Recovered in 0.89 s** (cold restart: uvicorn + module import +
  dedup seeding). After restart: **6/6 ok** (3.1, 2.0, 1.8, 7.9, 14.0,
  11.5 ms). Fully recovered.

## latency (Latency Monkey — proxy adds 2.0 s to every response)

- Baseline: **6/6 probes ok**.
- With a **1 s client timeout: 0/6 ok. Broke first: `GET /health/live`**
  — `ReadTimeout: timed out`, 1002.3 ms. All six failures were
  ReadTimeouts.
- With a **5 s client timeout: 6/6 ok, nothing broke** — latencies
  2010.1–2045.5 ms, median 2043.9 ms. The breakage is a client-timeout
  property, not a server failure: the broker answers every call, just
  2 s late.

## drop-requests (partial outage — proxy drops every 2nd request)

- Baseline: **6/6 probes ok**.
- Under the fault (4 rounds × 6 probes = 24): **12/24 ok, 50%
  success rate**. Statuses alternated exactly 200, none, 200, none…
- **Broke first: `GET /api/v1/health`** — `RemoteProtocolError:
  Server disconnected without sending a response.`, 0.8 ms.
  `/health/live` passed (it was request 1); `/api/v1/health` was
  request 2, the first one dropped. Drops are deterministic, so the
  50% rate is exact, not sampled.

## kill-redis (cache connection dies mid-run)

- Baseline: **6/6 probes ok**. The baseline diagnose probe put **1
  key** in the cache before the kill.
- After the kill: **6/6 ok. Broke first: NOTHING — no endpoint
  failed.**
- `/health/ready` redis status flipped **ok (`redis`) → degraded
  (`memory`)**: "redis not connected (Error 111 connecting to
  127.0.0.1:35125. Connection refused.); in-memory fallback active".
- The fallback works as designed: the cache died, the broker kept
  serving, and the lost cache key is recomputed rather than served
  stale. That is the design working, not a gap.

## Scope — what this run does and does not prove

- **Local only.** A broker on 127.0.0.1 in this VM. It says nothing
  about the Vercel frontend, Postgres/pgvector, the MCP server, or
  any deployed environment.
- **The "Redis" was a stub, not Redis.** No real Redis exists in this
  VM, so `kill-redis` kills a minimal in-process RESP stub (PING /
  GET / SET / SETEX / DEL). It proves the broker's fallback triggers
  when its cache connection dies; it does not prove anything about
  real Redis behaviour under load.
- **One run.** Recovery time (0.89 s) and latencies are single
  measurements on a shared-CPU VM. Re-run before quoting them as
  characteristics of the system.
- **What was NOT tested:** Postgres going down (not configured in
  this run), the LLM being absent (already the default — no key set),
  concurrent load, or a kill during a long verdict computation.
