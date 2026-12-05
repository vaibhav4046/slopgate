"""SlopGate FastAPI broker.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Endpoints (docs/API.md):
- POST /api/v1/reports {report_text, repo_url, commit} -> verdict
- GET  /api/v1/reports -> list (id, title, verdict, created_at)
- GET  /api/v1/reports/{id} -> full detail incl. evidence, receipt, fix
- GET  /api/v1/health -> {status}
- GET  /health/live -> process alive (liveness probe)
- GET  /health/ready -> per-dependency readiness (readiness probe)
- POST /api/v1/diagnose {url} or {html} -> slop diagnosis
- GET  /api/v1/diagnose/patterns -> distilled signatures + corpus summary
- POST /api/v1/rebuild {url} or {html} -> rebuilt page + SVG brand + before/after

CORS open for the dashboard. In-memory report store for the demo;
Postgres+pgvector via docker-compose.yml for the real run. The dedup
store is pre-seeded at startup with the 12 adversarial fixture
reports, so the Duplicate demo preset returns DUPLICATE on a fresh
backend (see slopgate/dedup.py for the guards that keep the other
11 fixture verdicts unchanged).

Degradation (by design, not accident):
- Redis down -> in-memory cache fallback, still serving (see Cache).
- LLM down / no key -> deterministic checks still return a verdict
  (UNCONFIRMED at worst, never a crash, never a fake verdict).
- Postgres not configured -> pgvector dedup unavailable; TF-IDF
  fallback is used and the health endpoint says so.
"""
from __future__ import annotations

import json
import logging
import hashlib
import os
import time
from pathlib import Path

from fastapi.exceptions import RequestValidationError
from pydantic import field_validator
import re
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError

from slopgate.cache import Cache
from slopgate.config import env, public_mode
from slopgate.guard import (PROJECT_ROOT, GuardError, RateLimiter, check_repo_path,
                            check_repo_url, fetch_html)
from slopgate.dedup import DedupAgent, seed_adversarial_reports
from slopgate.parser import _extract_poc
from slopgate.eval_report import build_eval_report
from slopgate.judge import JudgeAgent, verify_receipt
from slopgate.pipeline import run_pipeline, verdict_from_cache
from slopgate.store import make_store
from slopgate.mcp_http import Tool, ToolFailure, handle_message
from slopgate.rebuild import rebuild_html
from slopgate.slop import (diagnose_html, load_labeled_corpus,
                            load_patterns, remediate_html)

app = FastAPI(title="SlopGate broker", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    # No cookies or auth headers are used, so credentials stay off and
    # any origin may read the (public) verdicts. SLOPGATE_ALLOWED_ORIGINS
    # narrows it to a comma-separated list.
    allow_origins=(env("ALLOWED_ORIGINS") or "*").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"], allow_headers=["*"],
)
_log = logging.getLogger("slopgate.broker")
# Costly endpoints (clone + sandboxed PoC run, URL fetch) per client IP
# per hour, on a public host only.
_limiter = RateLimiter(int(env("RATE_LIMIT_PER_HOUR") or 30))


@app.exception_handler(RequestValidationError)
async def _invalid(request: Request, exc: RequestValidationError):
    # No echo of the input: NaN or a lone surrogate in it cannot be sent back as JSON (was a 500).
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": [str(x) for x in e.get("loc", ())], "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
        for e in exc.errors()]})


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    # One JSON shape for unexpected failures; details go to the log only.
    _log.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={
        "detail": "internal error; the request was not processed",
        "error": type(exc).__name__})


def _client_ip(request: Request) -> str:
    """The client address to rate-limit on.

    Never the FIRST x-forwarded-for entry: a client sends its own header and the proxy only
    appends, so the first entry is attacker-chosen and rotating it evades the limit. Use what the
    platform proxy sets itself (x-vercel-forwarded-for, x-real-ip), else the LAST x-forwarded-for
    entry (the one the nearest trusted proxy added), else the socket peer."""
    for name in ("x-vercel-forwarded-for", "x-real-ip"):
        value = request.headers.get(name, "").split(",")[-1].strip()
        if value:
            return value
    last = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return last or (request.client.host if request.client else "?")


# Public hosts parse submitted HTML on shared CPU: refuse big pages before any work.
PUBLIC_HTML_MAX_CHARS = 300_000


def _check_html_size(html: str | None) -> None:
    if public_mode() and html is not None and len(html) > PUBLIC_HTML_MAX_CHARS:
        raise HTTPException(status_code=413, detail=(
            f"html is {len(html)} characters; this public host accepts at most "
            f"{PUBLIC_HTML_MAX_CHARS}. Run SlopGate locally for larger pages."))


def _rate_limit(request: Request) -> None:
    if not public_mode():
        return
    ip = _client_ip(request)
    if not _limiter.allow(ip):
        raise HTTPException(status_code=429, detail=(
            f"rate limit: {_limiter.limit} verifications per hour per client "
            "on this public demo; run SlopGate locally (MCP/plugin) for more"))

_STARTED = time.monotonic()
_cache = Cache()
_dedup = DedupAgent()
# Pre-seed the dedup store once, at startup, with the 12 adversarial
# fixture reports (backend/tests/adversarial_cases.json is the single
# source of truth). Without this the Duplicate demo preset returns
# CONFIRMED on a fresh backend, because the in-memory store is empty
# until the original has been submitted in the same session. Seeding
# is one small JSON read + 12 regex parses (no repo/network access),
# and the seeded entries only anchor duplicates for reworded
# resubmissions of the same PoC — the other 11 fixture verdicts are
# unchanged (see slopgate/dedup.py). Runs once; a second call is a
# no-op. If the fixture file is absent, the broker still starts with
# an empty store.
_SEEDED_DEDUP_COUNT = seed_adversarial_reports(_dedup)
_judge = JudgeAgent()
_store = make_store()  # Postgres when SLOPGATE_DATABASE_URL is set, else memory


class ReportIn(BaseModel):
    report_text: str = Field(min_length=1, max_length=50_000)
    repo_url: str = Field(min_length=1, max_length=500)
    commit: str | None = Field(default=None, max_length=80)
    # Optional local checkout to check against (e.g.
    # "demo-repos/py-buggy" for the seeded demo repos, which have no
    # public remote to clone). Relative paths resolve against the
    # SlopGate project root. When omitted, repo_url is cloned.
    repo_path: str | None = Field(default=None, max_length=300)

    @field_validator("repo_url", "commit", "repo_path")
    @classmethod
    def _plain(cls, v):
        if v and re.search(r"[<>\x00-\x1f]", v):
            raise ValueError("must not contain control characters or angle brackets")
        return v

    @field_validator("repo_url", "commit")
    @classmethod
    def _receipt_safe(cls, v):
        # Receipt.canonical() joins fields with an unescaped "|": such a value could collide.
        if v and "|" in v:
            raise ValueError("must not contain '|'")
        return v


class DiagnoseIn(BaseModel):
    url: str | None = Field(default=None, max_length=2048)
    html: str | None = Field(default=None, max_length=2_000_000)


def _dependency_status() -> dict:
    redis_ok, redis_detail = _cache.ping()
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        try:
            import psycopg
            with psycopg.connect(db_url, connect_timeout=2) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    cur.fetchone()
            pg = {"status": "ok", "detail": "postgres reachable"}
        except Exception as exc:
            pg = {"status": "down", "detail": f"postgres unreachable: {exc}"}
    else:
        pg = {"status": "not_configured",
              "detail": "DATABASE_URL not set; TF-IDF dedup fallback in use"}
    llm = ({"status": "configured", "detail": "OPENAI_API_KEY set; LLM is "
             "explanation-only, never decides a verdict"}
           if os.environ.get("OPENAI_API_KEY")
           else {"status": "not_configured",
                 "detail": "no OPENAI_API_KEY; deterministic path only"})
    return {
        "redis": {"status": "ok" if redis_ok else "degraded",
                  "detail": redis_detail, "backend": _cache.backend},
        "postgres": pg,
        "llm": llm,
        "evidence": {"status": "ok",
                     "detail": "deterministic evidence agent (no LLM, no network for local repos)"},
        "report_store": {"status": "ok", "backend": _store.backend,
                         "detail": "shared Postgres queue" if _store.backend == "postgres"
                         else "in-memory queue, per process"},
        "broker": {"status": "ok",
                   "detail": f"uptime {time.monotonic() - _STARTED:.1f}s"},
    }


@app.get("/health/live")
def health_live():
    return {"status": "ok", "service": "slopgate-broker",
            "uptime_seconds": round(time.monotonic() - _STARTED, 1)}


@app.get("/health/ready")
def health_ready():
    deps = _dependency_status()
    # Ready to serve as long as the deterministic core works. Redis or
    # Postgres being down degrades (fallback active) but does not block.
    degraded = [k for k, v in deps.items() if v["status"] in ("degraded", "down")]
    if public_mode():
        # Hostnames, ports and driver errors in the details are internals: booleans only.
        return {"status": "degraded" if degraded else "ok", "ready": True,
                "cache_ok": "redis" not in degraded, "database_ok": "postgres" not in degraded}
    return {"status": "degraded" if degraded else "ready",
            "ready": True, "degraded_dependencies": degraded,
            "dependencies": deps}


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "slopgate-broker"}


def _content_id(report_text: str, repo_url: str | None, commit: str | None) -> str:
    """Same report + repo + commit -> same id on every instance, so a
    resubmission updates its queue row instead of adding a copy."""
    key = "\x00".join((report_text, repo_url or "", commit or ""))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


_synced_ids: set[str] = set()


def _sync_dedup() -> None:
    """Teach this instance the confirmed reports other instances stored,
    so a reworded duplicate is caught wherever it lands. Entries are keyed
    by content id: the report being judged never matches its own row."""
    if _store.backend != "postgres":
        return  # one process: the pipeline already records its own
    for row in _store.list():
        if row.get("verdict") != "CONFIRMED":
            continue
        cid = _content_id(row.get("report_text") or "", row.get("repo_url"), row.get("commit"))
        if cid not in _synced_ids:
            text = row.get("report_text") or ""
            _dedup.add(cid, row.get("title") or "", text, "CONFIRMED", poc=_extract_poc(text)[0])
            _synced_ids.add(cid)


# Temp work folders and the install folder, in either slash style: not for callers to see.
_SERVER_PATH = re.compile(r"(?:[A-Za-z]:)?[\\/][^\s\"'<>|]*?slopgate-(?:poc|fix)(?:-\w+)?(?:[\\/]repo)?[\\/]?")


def _scrub(obj):
    if isinstance(obj, dict):
        return {k: _scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub(v) for v in obj]
    if isinstance(obj, str):
        out = _SERVER_PATH.sub("", obj)
        for root in (str(PROJECT_ROOT), PROJECT_ROOT.as_posix()):
            out = out.replace(root + os.sep, "").replace(root + "/", "").replace(root, "")
        return out
    return obj


@app.post("/api/v1/reports", status_code=201)
def create_report(body: ReportIn, request: Request):
    if public_mode():
        try:
            if body.repo_path:
                check_repo_path(body.repo_path)
                # The label must name the same demo repo, or the queue could show any repo name.
                name = body.repo_path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
                if body.repo_url.rstrip("/").rsplit("/", 1)[-1] != name:
                    raise GuardError(f"repo_url must end with /{name} to match repo_path on this public host")
            else:
                check_repo_url(body.repo_url)
        except GuardError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    _rate_limit(request)
    _sync_dedup()
    verdict = run_pipeline(body.report_text, body.repo_url, body.commit,
                           dedup_agent=_dedup, judge=_judge, cache=_cache,
                           report_id=_content_id(body.report_text, body.repo_url, body.commit),
                           repo_path=body.repo_path)
    data = _scrub(verdict.to_dict())
    _store.put(data)
    if public_mode():
        # Not stored: a per-response notice, not part of the report record.
        return {**data, "public_demo_notice": PUBLIC_DEMO_NOTICE}
    return data


PUBLIC_DEMO_NOTICE = ("Public demo: the report text you submit, and the verdict, are stored and "
                      "readable by anyone through GET /api/v1/reports and /api/v1/reports/{id}. "
                      "Do not submit anything private; run SlopGate locally for private reports.")


@app.get("/api/v1/pubkey")
def get_pubkey():
    """The Ed25519 key this broker signs receipts with. A receipt is only meaningful if its
    public_key_hex equals this value (or a key you pinned some other way)."""
    return {"algorithm": "Ed25519", "public_key_hex": _judge.public_key_hex,
            "note": ("Receipts embed their own public key, so a signature alone proves nothing. "
                     "Accept a receipt only when its public_key_hex matches this key. A broker "
                     "without SLOPGATE_SIGNING_KEY generates a new key at every restart.")}


MAX_RECEIPT_BYTES = 64 * 1024
_RECEIPT_FIELDS = ("report_id", "report_hash", "repo_url", "verdict", "evidence_hash",
                   "prev_receipt_hash", "receipt_hash", "signature_hex", "public_key_hex",
                   "created_at")


@app.post("/api/v1/receipts/verify")
async def verify_receipt_endpoint(request: Request):
    """Verify a receipt JSON body against this broker's key. Returns {valid, reason, key_trusted}."""
    raw = await request.body()
    if len(raw) > MAX_RECEIPT_BYTES:
        raise HTTPException(status_code=413, detail=f"receipt larger than {MAX_RECEIPT_BYTES} bytes")
    try:
        receipt = json.loads(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="body must be a JSON receipt object")
    missing = [k for k in _RECEIPT_FIELDS if not isinstance(receipt, dict)
               or not isinstance(receipt.get(k), str)]
    if missing or not isinstance(receipt.get("commit"), (str, type(None))):
        raise HTTPException(status_code=422, detail=(
            "not a receipt: string fields required: " + ", ".join(missing or ["commit"])))
    broker_key = _judge.public_key_hex
    key_trusted = receipt["public_key_hex"].lower() == broker_key
    valid, reason = verify_receipt(receipt, trusted_keys={broker_key})
    return {"valid": valid, "reason": reason, "key_trusted": key_trusted}


@app.get("/api/v1/reports")
def list_reports():
    # Rows are newest first: keep the newest of identical submissions
    # (rows stored before ids were content hashes can repeat).
    seen: set[str] = set()
    out = []
    for v in _store.list():
        cid = _content_id(v.get("report_text") or "", v.get("repo_url"), v.get("commit"))
        if cid in seen:
            continue
        seen.add(cid)
        out.append({"id": v["id"], "title": v["title"], "verdict": v["verdict"],
                    "repo_url": v.get("repo_url"), "commit": v.get("commit"),
                    "severity": v.get("severity"), "created_at": v["created_at"]})
    return out


@app.get("/api/v1/reports/{report_id}")
def get_report(report_id: str):
    data = _store.get(report_id)
    if data is None:
        raise HTTPException(status_code=404, detail="report not found")
    return data


def _fetch(url: str) -> tuple[str, str]:
    """Fetch a public page through the SSRF guards (400 on a guard, 502 on a fetch failure)."""
    try:
        kwargs: dict = {"trust_env": False}
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
        if proxy:
            kwargs["proxy"] = proxy
        cafile = os.environ.get("SSL_CERT_FILE")
        if cafile:
            kwargs["verify"] = cafile
        return fetch_html(url, public_only=public_mode(), client_kwargs=kwargs)
    except GuardError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=(
            f"could not fetch url ({type(exc).__name__})"))


@app.post("/api/v1/diagnose")
def diagnose(body: DiagnoseIn, request: Request):
    # html="" IS a supplied input (an empty page) — it reaches the
    # engine, which answers 0 "nothing to diagnose" (C6). Only a
    # wholly absent input is a 400. Previously `not body.html` treated
    # "" as missing, so the API 400'd where the engine diagnoses.
    if not body.url and body.html is None:
        raise HTTPException(status_code=400,
                            detail="supply url or html")
    _check_html_size(body.html)
    target = body.url or ""
    html = body.html
    cache_key = None
    if body.url:
        cache_key = _cache.diagnose_key(body.url)
        cached = _cache.get_json(cache_key)
        if cached:
            cached["cached"] = True
            return cached
        _rate_limit(request)
        html, target = _fetch(body.url)
    elif body.html:
        cache_key = _cache.diagnose_key("html:" + body.html)
        cached = _cache.get_json(cache_key)
        if cached:
            cached["cached"] = True
            return cached
        _rate_limit(request)  # only a cache miss costs CPU
    result = diagnose_html(html or "", url=target or None,
                           patterns=load_patterns())
    result["cached"] = False
    if cache_key:
        try:
            _cache.set_json(cache_key, result, ttl=_cache.TTL_DIAGNOSE)
        except Exception:
            _log.warning("diagnose cache write failed", exc_info=True)
    return result


@app.get("/api/v1/eval")
def get_eval():
    """Measured adversarial results (per-class, frozen labels, named
    misses, failure taxonomy). 'pending' until the suite has run —
    never an invented number."""
    return build_eval_report()


@app.get("/api/v1/diagnose/patterns")
def list_patterns():
    patterns = load_patterns()
    return {"metadata": patterns.get("metadata", {}),
            "signatures": patterns.get("signatures", [])}


@app.post("/api/v1/remediate")
def remediate(body: DiagnoseIn, request: Request):
    """Mechanically remediate the slop markers that can be fixed safely
    (removal only — never invented copy, numbers or imagery). Returns
    the remediated HTML, the before/after diagnose summaries, the change
    list, and what still needs a human. See docs/REMEDIATION.md."""
    if not body.html:
        raise HTTPException(status_code=400,
                            detail="supply html to remediate")
    _check_html_size(body.html)
    _rate_limit(request)
    result = remediate_html(body.html, patterns=load_patterns())
    return result


@app.post("/api/v1/rebuild")
def rebuild(body: DiagnoseIn, request: Request):
    """Slop -> product: rebuild a page from only the concrete text it
    already has, with an original SVG mark, fixed basics, and before/after
    slop scores. Never invents copy, numbers, logos or quotes; what it
    cannot fill goes to needs_human. See docs/REBUILD.md."""
    if not body.url and not body.html:
        raise HTTPException(status_code=400, detail="supply url or html")
    _check_html_size(body.html)
    _rate_limit(request)
    html, target = _fetch(body.url) if body.url else (body.html, None)
    return rebuild_html(html, source_url=target or None)


# ---------------------------------------------------------------------------
# Remote MCP (POST /mcp): one URL that Claude, ChatGPT, Cursor, VS Code and any MCP-over-HTTP
# client can add as a connector. Same guarded code as the REST routes above.
# ---------------------------------------------------------------------------
MAX_MCP_BODY_BYTES = 2_500_000
_URL_OR_HTML = {"type": "object", "properties": {
    "url": {"type": "string", "description": "Public http(s) URL of the page."},
    "html": {"type": "string", "description": "Raw HTML instead of a URL."}}}


def _mcp_tools(request: Request) -> dict[str, Tool]:
    def guarded(call):
        def run(args: dict):
            try:
                return call(args)
            except HTTPException as exc:
                raise ToolFailure(str(exc.detail))
            except ValidationError as exc:
                raise ToolFailure("invalid arguments: " + "; ".join(
                    f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:3]))
            except Exception:
                _log.exception("mcp tool failed")
                raise ToolFailure("internal error; the request was not processed")
        return run

    tools = [
        Tool("verify_report", "Verify a bug report",
             "Checks an AI-written bug or vulnerability report against the repo at the cited commit "
             "and returns a signed verdict: CONFIRMED, UNCONFIRMED, HALLUCINATED or DUPLICATE, with the "
             "evidence. PUBLIC DEMO: the report text and verdict are stored and readable by anyone; "
             "do not send private reports.",
             {"type": "object", "required": ["report_text", "repo_url"], "properties": {
                 "report_text": {"type": "string", "description": "The full report text."},
                 "repo_url": {"type": "string", "description": "Public GitHub repo URL the report is about."},
                 "commit": {"type": "string", "description": "Commit hash or tag the report refers to."}}},
             guarded(lambda a: create_report(ReportIn(
                 report_text=a.get("report_text", ""), repo_url=a.get("repo_url", ""),
                 commit=a.get("commit") or None), request)),
             read_only=False),
        Tool("diagnose_slop", "Diagnose a web page for slop",
             "Scores a page for checkable slop markers (fake testimonials, unsourced numbers, dead "
             "links, chatbot leftovers) and lists each marker with evidence. A defect check, not a "
             "quality score.", _URL_OR_HTML,
             guarded(lambda a: diagnose(DiagnoseIn(url=a.get("url"), html=a.get("html")), request))),
        Tool("rebuild_page", "Rebuild a slop page",
             "Rebuilds a page from only the concrete text it already has: drops unsourced claims, fake "
             "quotes and dead links, adds an original SVG mark and fixes the basics. Never writes new "
             "copy. Returns the HTML plus what was removed and what a human must still supply.",
             _URL_OR_HTML,
             guarded(lambda a: rebuild(DiagnoseIn(url=a.get("url"), html=a.get("html")), request))),
    ]
    return {t.name: t for t in tools}


@app.get("/mcp")
def mcp_get():
    # Stateless server: no event stream to open. Spec-compliant answer for GET.
    return JSONResponse(status_code=405, headers={"Allow": "POST"}, content={
        "detail": "SlopGate MCP endpoint: POST JSON-RPC 2.0 here (MCP Streamable HTTP, stateless).",
        "tools": ["verify_report", "diagnose_slop", "rebuild_page"]})


@app.post("/mcp")
async def mcp_post(request: Request):
    raw = await request.body()
    if len(raw) > MAX_MCP_BODY_BYTES:
        return JSONResponse(status_code=413, content={"jsonrpc": "2.0", "id": None, "error": {
            "code": -32600, "message": "request too large"}})
    try:
        payload = json.loads(raw)
    except ValueError:
        return JSONResponse(status_code=400, content={"jsonrpc": "2.0", "id": None, "error": {
            "code": -32700, "message": "parse error"}})
    tools = _mcp_tools(request)
    if isinstance(payload, list):
        replies = []
        for message in payload[:20]:
            reply = await run_in_threadpool(handle_message, message, tools)
            if reply:
                replies.append(reply)
        return JSONResponse(replies) if replies else Response(status_code=202)
    reply = await run_in_threadpool(handle_message, payload, tools)
    return Response(status_code=202) if reply is None else JSONResponse(reply)


@app.get("/api/v1/corpus")
def get_labeled_corpus():
    """Labeled slop-vs-real corpus (47 items, 31 slop / 16 real, every
    item with verbatim quoted evidence and a check date). Counts are
    reported exactly as the file states them; the corpus overlaps
    v1/v2 by design and is NEVER added to the 146 analysed examples.
    Returns status 'absent' when the file has not landed — never an
    invented corpus."""
    labeled = load_labeled_corpus()
    if labeled is None:
        return {"status": "absent",
                "note": ("backend/data/slop-corpus-labeled.json has not "
                         "landed yet; diagnosis runs without it.")}
    meta = labeled.get("metadata", {}) or {}
    return {"status": "measured",
            "name": meta.get("name", "slop-corpus-labeled"),
            "version": meta.get("version"),
            "generated_at": meta.get("generated_at"),
            "counts": meta.get("counts", {}),
            "counts_by_domain": meta.get("counts_by_domain", {}),
            "labels": meta.get("labels", {}),
            "method": meta.get("method"),
            "exclusions": meta.get("exclusions", []),
            "items": labeled.get("items", [])}


@app.get("/")
def root():
    return {"service": "SlopGate broker",
            "docs": "/docs",
            "health": "/api/v1/health",
            "live": "/health/live",
            "ready": "/health/ready"}
