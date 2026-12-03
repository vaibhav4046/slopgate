# SlopGate Chaos Monkey

A tiny fault-injection CLI for the local SlopGate broker. Break the
system on purpose, in a controlled environment, and record what breaks
first.

## The method

One company, one project, done well. This is Netflix's Chaos Monkey,
from the company's own public engineering blog — read one post, build a
tiny version of it, link the post:

> Yury Izrailevsky & Ariel Tseitlin, **"The Netflix Simian Army"**,
> Netflix Technology Blog, 19 July 2011.
> https://netflixtechblog.com/the-netflix-simian-army-16e57fbab116

Netflix's idea in one line: *"the best way to avoid failure is to fail
constantly."* Chaos Monkey randomly disables production instances so
engineers build services that survive losing them; Latency Monkey
induces artificial delays to check upstream services respond
appropriately; and the post names *"graceful degradation on dependency
failures"* as a design goal. This tool is the small local version of
that for SlopGate's FastAPI broker.

## Run it

From the SlopGate repo root:

```bash
backend/.venv/bin/python -m chaos.cli list
backend/.venv/bin/python -m chaos.cli run
backend/.venv/bin/python -m chaos.cli run --scenarios kill-server,kill-redis
```

Or `./chaos/run.sh` for the full run. Full JSON evidence lands in
`chaos/last-run.json`; the human-readable record is `RESULTS.md`.

## Scenarios

| Scenario | From the Netflix post | Fault |
|---|---|---|
| `kill-server` | Chaos Monkey | SIGKILL the broker process, probe, restart, measure recovery time |
| `latency` | Latency Monkey | Proxy adds 2s to every response; probes run with a 1s client timeout, then a 5s one |
| `drop-requests` | Latency Monkey, big-delay variant | Proxy drops every 2nd request without answering |
| `kill-redis` | Graceful degradation on dependency failure (a design goal in the same post, not a named simian) | The cache connection dies mid-run; watch the fallback |

Every scenario probes the same endpoints in the same fixed order —
`/health/live`, `/api/v1/health`, `/health/ready`,
`/api/v1/diagnose/patterns`, `/api/v1/corpus`, `POST /api/v1/diagnose` —
before and after the fault, and records the **first probe that failed**:
what broke first, with its status code or error and latency. When
nothing breaks, `broke_first` is null and the report says so. That is a
finding, not a gap in the tool.

## What it does NOT do

- **Local only.** It starts a broker on 127.0.0.1 and breaks that. It
  never touches production, the Vercel frontend, Postgres, or the MCP
  server.
- **No real Redis in this VM.** There is no `redis-server` binary and no
  usable Docker here, so the "Redis" in `kill-redis` is a minimal
  in-process RESP stub (PING / GET / SET / SETEX / DEL only), labelled
  as a stub everywhere it appears. It exists only to give the broker a
  live cache connection to lose. The broker's cache client only ever
  issues those four commands, so the stub is faithful for this test —
  but it is not Redis, and the results say so.
- **No invented claims.** `RESULTS.md` contains only what a run
  measured: status codes, latencies, timestamps. If a run has not
  happened, there are no results.

## Tests

```bash
backend/.venv/bin/python -m pytest chaos/tests -v
```

Unit tests use stdlib fake servers. Two integration tests start the
real broker, kill it, and verify it recovers.
