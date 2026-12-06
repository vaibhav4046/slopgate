"""Polira FastAPI broker.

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
- POST /api/v1/fix {url|html, variation} -> hosted rebuild: id, preview_url, scores
- GET  /p/{id} (+ /download), GET /api/v1/builds/{id} -> the stored page and summary
- GET  /p/{id}/before -> the pasted original, defanged (404 + {"open": url} for a url input)
- POST /api/v1/feedback {build_id, rating}, GET /api/v1/learning -> ratings per direction
- POST /api/v1/humanize {text} -> plainer text (404 when slopgate.humanize is not installed)
- POST /api/v1/brief {product, style?, page?, audience?, genome_id?} -> art direction built on a taste genome
- GET|POST /api/v1/images {query, count?} -> CC0 / public-domain photos (Openverse) with credit lines
- POST /api/v1/rate {genome_id, stars, note?} -> a 1-5 rating for a design_brief genome (note is not stored)
- POST /api/v1/hear {url|html} -> what a screen-reader user hears (approximate spoken lines + WCAG issues)
- GET  /api/v1/learning also returns "taste": the genome ledger summary (design/learn.py)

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

import html as htmlmod
import json
import logging
import hashlib
from dataclasses import replace
import inspect
import os
import time
from pathlib import Path
from typing import Literal
from urllib.parse import urljoin, urlparse

from fastapi.exceptions import RequestValidationError
from pydantic import field_validator
import re
from fastapi import FastAPI, HTTPException, Query, Request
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
from slopgate.store import (MAX_BUILD_HTML_CHARS, build_fits, make_build_store,
                            make_feedback_store, make_store, make_taste_store)
from slopgate import builds
from slopgate.mcp_http import Tool, ToolFailure, handle_message
from slopgate.rebuild import rebuild_html
from slopgate.design.restyle import restyle_html
from slopgate.design import brief as design_brief_mod
from slopgate.design import delta as design_delta
from slopgate.design.hear import hear as hear_html, hear_text
from slopgate.design.house import house_tells
from slopgate.design.frames import frame_failed
from slopgate.design.learn import STAR_WEIGHT, TasteLedger
from slopgate.design.learn import seed_path as taste_seed_path
from slopgate.design.recipes import PAGES as BRIEF_PAGES
from slopgate.slop import (diagnose_html, load_labeled_corpus,
                            load_patterns, remediate_html)

app = FastAPI(title="Polira broker", version="0.1.0")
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
# Cheap endpoints (brief, image search) and ratings get their own buckets, so a builder agent's
# brief/check loop does not eat the costly-endpoint allowance, and ratings cannot be sprayed.
_light_limiter = RateLimiter(int(env("LIGHT_RATE_LIMIT_PER_HOUR") or 120))
_rating_limiter = RateLimiter(int(env("RATING_LIMIT_PER_HOUR") or 20))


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
            f"{PUBLIC_HTML_MAX_CHARS}. Run Polira locally for larger pages."))


def _rate_limit(request: Request) -> None:
    if not public_mode():
        return
    ip = _client_ip(request)
    if not _limiter.allow(ip):
        raise HTTPException(status_code=429, detail=(
            f"rate limit: {_limiter.limit} verifications per hour per client "
            "on this public demo; run Polira locally (MCP/plugin) for more"))

def _bucket_limit(request: Request, limiter: RateLimiter, what: str) -> None:
    if public_mode() and not limiter.allow(_client_ip(request)):
        raise HTTPException(status_code=429, detail=(
            f"rate limit: {limiter.limit} {what} per hour per client on this public host; run Polira locally for more"))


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
_builds = make_build_store()
_feedback = make_feedback_store()
# The taste ledger (design_brief genomes): the feedback table when DATABASE_URL is set, a JSON file when
# SLOPGATE_TASTE_LEDGER_PATH is set, else process memory. Its own store instance, so the rebuild
# feedback list in memory is never crowded out by ledger rows.
_ledger = TasteLedger(make_taste_store(), seed=taste_seed_path())  # judge-verdict prior when the ledger is empty


class ReportIn(BaseModel):
    report_text: str = Field(min_length=1, max_length=50_000)
    repo_url: str = Field(min_length=1, max_length=500)
    commit: str | None = Field(default=None, max_length=80)
    # Optional local checkout to check against (e.g.
    # "demo-repos/py-buggy" for the seeded demo repos, which have no
    # public remote to clone). Relative paths resolve against the
    # Polira project root. When omitted, repo_url is cloned.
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
    return {"status": "ok", "service": "polira-api",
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
    return {"status": "ok", "service": "polira-api"}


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
                      "Do not submit anything private; run Polira locally for private reports.")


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
# One-step "fix my site": rebuild, host the result at an unguessable URL, collect ratings.
# ---------------------------------------------------------------------------
class FixIn(DiagnoseIn):
    variation: int = Field(default=0, ge=0, le=50)
    style: str | None = Field(default=None, pattern=builds.STYLE_CODE)  # a code from an earlier build
    # keep = restyle the page in place, new = rebuild it from its own words, auto = keep when it has its own CSS
    mode: Literal["auto", "keep", "new"] = "auto"


class FeedbackIn(BaseModel):
    build_id: str = Field(min_length=1, max_length=64)
    rating: int = Field(strict=True, ge=1, le=5)  # strict: no true/false, no "4", no 4.5


class BriefIn(BaseModel):
    product: str = Field(min_length=2, max_length=300)
    style: str | None = Field(default=None, max_length=80)
    page: Literal[BRIEF_PAGES] = "landing"  # type: ignore[valid-type]
    audience: str | None = Field(default=None, max_length=200)
    genome_id: str | None = Field(default=None, max_length=24, pattern=r"^[0-9a-z]+-[0-9a-z]{3}$")


class ImagesIn(BaseModel):
    query: str = Field(min_length=2, max_length=100)
    count: int = Field(default=4, strict=True, ge=1, le=8)


class RateIn(BaseModel):
    genome_id: str = Field(min_length=5, max_length=24, pattern=r"^[0-9a-z]+-[0-9a-z]{3}$")
    stars: int = Field(strict=True, ge=1, le=5)  # strict: no true/false, no "4", no 4.5
    note: str | None = Field(default=None, max_length=280)  # validated, never stored


class HumanizeIn(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)


MIN_OWN_CSS = 1500        # characters of CSS that make a page "designed" rather than bare text
MAX_CSS_FILES = 6         # linked stylesheets inlined per fetched page
MAX_CSS_BYTES = 600_000   # all inlined stylesheets together
CSS_FETCH_SECONDS = 12    # time budget for all of them
_LINK_TAG = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_CSS_URL = re.compile(r"""url\(\s*(['"]?)(?!data:|https?:|#|/\/)([^'")]+)\1\s*\)""", re.IGNORECASE)


def _inline_css(html: str, page_url: str) -> str:
    """A fetched page keeps its look: its linked stylesheets are fetched through the same guards and
    inlined, with url() references made absolute. The preview's CSP blocks third-party stylesheets, and
    restyle can only re-theme CSS it can read. A stylesheet that fails or is over budget stays a link."""
    state = {"n": 0, "bytes": 0, "until": time.monotonic() + CSS_FETCH_SECONDS}

    def swap(m: re.Match) -> str:
        tag = m.group(0)
        href = re.search(r"""href\s*=\s*["']([^"']+)["']""", tag, re.IGNORECASE)
        if not re.search(r"""rel\s*=\s*["']?stylesheet""", tag, re.IGNORECASE) or not href:
            return tag
        css_url = urljoin(page_url, htmlmod.unescape(href.group(1)))
        if urlparse(css_url).hostname == "fonts.googleapis.com" or state["n"] >= MAX_CSS_FILES \
                or time.monotonic() > state["until"]:
            return tag
        try:
            css, final = _fetch(css_url)
        except HTTPException:
            return tag
        if state["bytes"] + len(css) > MAX_CSS_BYTES:
            return tag
        state["n"] += 1
        state["bytes"] += len(css)
        css = _CSS_URL.sub(lambda u: f"url({u.group(1)}{urljoin(final, u.group(2))}{u.group(1)})", css)
        css = re.sub(r"</(style)", r"<\\/\1", css, flags=re.IGNORECASE)
        return f'<style data-from="{htmlmod.escape(css_url, quote=True)}">{css}</style>'
    return _LINK_TAG.sub(swap, html)


def _pick_mode(html: str, asked: str) -> str:
    """keep (restyle in place) for a page with its own styling, new (rebuild from its words) for bare HTML."""
    if asked in ("keep", "new"):
        return asked
    own_css = sum(len(c) for c in re.findall(r"<style\b[^>]*>(.*?)</style\s*>", html, re.IGNORECASE | re.DOTALL))
    return "keep" if own_css >= MIN_OWN_CSS else "new"


def _engine_kwargs(body: FixIn, style: dict | None, engine=None) -> dict:
    """Keyword arguments for the design engine. A style code pins the direction and variation it was made
    with, and its engine parameters when this engine takes them (so an older engine still works)."""
    kwargs = {"direction_key": None, "variation": body.variation, "weights": _feedback.weights() or None}
    if style:
        kwargs["direction_key"], kwargs["variation"] = style["direction_key"], style["variation"]
        accepted = inspect.signature(engine or rebuild_html).parameters.values()
        if style["style_params"] and any(
                q.name == "style_params" or q.kind is q.VAR_KEYWORD for q in accepted):
            kwargs["style_params"] = style["style_params"]
    return kwargs


def _run_fix(body: FixIn, request: Request) -> dict:
    """Guards, style lookup, feedback weights, rebuild, store. Returns the summary plus the html under '_html'."""
    if not body.url and not body.html:
        raise HTTPException(status_code=400, detail="supply url or html")
    _check_html_size(body.html)
    _rate_limit(request)
    style = None
    if body.style:
        style = _builds.style(body.style)
        if style is None:
            raise HTTPException(status_code=404, detail="unknown style code; leave style out to get a new one")
    html, target = _fetch(body.url) if body.url else (body.html, None)
    if target:
        html = _inline_css(html, target)
    mode = _pick_mode(html, (style or {}).get("mode") or body.mode)
    engine = restyle_html if mode == "keep" else rebuild_html
    result = engine(html, target or None, **_engine_kwargs(body, style, engine))
    build_id = builds.new_build_id()
    base = builds.public_base(str(request.base_url))
    # The pasted original is kept (defanged) so the page can be compared; a fetched one is not.
    before = None if body.url else builds.defang_html(html)
    if before is not None and len(before) > MAX_BUILD_HTML_CHARS:
        before = None
    summary = builds.summarize(result, build_id, f"{base}/p/{build_id}", body.variation,
                               style=body.style or builds.new_style_code(),
                               before_url=f"{base}/p/{build_id}/before" if before is not None else None,
                               source_url=body.url or None,
                               taste=(builds.taste_of(html), builds.taste_of(result.get("html") or "")),
                               mode=mode)
    engine_style = result.get("style_params")
    record = {"id": build_id, "created_at": builds.now_iso(), "name": result.get("name"),
              "direction_key": summary["direction"]["key"], "variation": summary["variation"], "mode": mode,
              "style": summary["style"], "style_params": engine_style if isinstance(engine_style, dict) else {},
              "html": result.get("html") or "", "before_html": before,
              "assets": result.get("assets") or {}, "summary": summary}
    if not build_fits(record) or not _builds.put(record):
        raise HTTPException(status_code=413, detail="the rebuilt page is too large for this host to keep")
    return {**summary, "_html": record["html"]}


@app.post("/api/v1/fix")
def fix(body: FixIn, request: Request, include: str | None = Query(default=None, max_length=16)):
    """Rebuild a page and host it. The html is only in the response with ?include=html."""
    out = _run_fix(body, request)
    html = out.pop("_html")
    return {**out, "html": html} if include == "html" else out


_CSP = ("default-src 'none'; style-src 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src https: data:; base-uri 'none'; "
        "form-action 'none'; frame-ancestors *")
_PAGE_HEADERS = {
    "Content-Security-Policy": _CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Robots-Tag": "noindex",
    "Cache-Control": "public, max-age=300",
}


def _get_build(build_id: str) -> dict:
    data = _builds.get(build_id) if builds.BUILD_ID.fullmatch(build_id) else None
    if data is None:
        raise HTTPException(status_code=404, detail="build not found")
    return data


@app.get("/p/{build_id}")
def preview(build_id: str):
    return Response(_get_build(build_id)["html"], media_type="text/html; charset=utf-8",
                    headers=_PAGE_HEADERS)


@app.get("/p/{build_id}/download")
def preview_download(build_id: str):
    data = _get_build(build_id)
    return Response(data["html"], media_type="text/html; charset=utf-8", headers={
        **_PAGE_HEADERS,
        "Content-Disposition": f'attachment; filename="{builds.download_name(data.get("name"))}"'})


@app.get("/p/{build_id}/before")
def preview_before(build_id: str):
    data = _get_build(build_id)
    if data.get("before_html") is not None:
        # The pasted original, already defanged; script-src 'none' is stated outright, not left to default-src.
        return Response(data["before_html"], media_type="text/html; charset=utf-8", headers={
            **_PAGE_HEADERS,
            "Content-Security-Policy": _CSP.replace("default-src 'none'; ", "default-src 'none'; script-src 'none'; ")})
    source = (data.get("summary") or {}).get("source_url")
    if source:
        return JSONResponse(status_code=404, content={
            "detail": "the original page is not kept for a url input; open it at its own address",
            "open": source})
    raise HTTPException(status_code=404, detail="the original page was not kept for this build")


@app.get("/api/v1/builds/{build_id}")
def get_build(build_id: str):
    return _get_build(build_id)["summary"]


@app.post("/api/v1/feedback", status_code=201)
def post_feedback(body: FeedbackIn, request: Request):
    _rate_limit(request)
    build = _get_build(body.build_id)
    direction = build.get("direction_key") or "unknown"
    _feedback.add(builds.now_iso(), body.build_id, direction, body.rating)
    return {"stored": True, "build_id": body.build_id, "direction": direction, "rating": body.rating}


def _run_humanize(body: HumanizeIn, request: Request) -> dict:
    try:
        from slopgate.humanize import humanize
    except ModuleNotFoundError as exc:
        if exc.name != "slopgate.humanize":
            raise  # a missing dependency inside the module is a real fault, not "not offered"
        raise HTTPException(status_code=404, detail="humanize is not available on this host")
    if not body.text.strip():
        raise HTTPException(status_code=400, detail="supply text")
    _rate_limit(request)
    out = humanize(body.text)
    return out if isinstance(out, dict) else {"text": str(out)}


@app.post("/api/v1/humanize")
def humanize_text(body: HumanizeIn, request: Request):
    """Rewrite text so people can read it: plainer words, shorter sentences, no buzzwords. Adds no facts."""
    return _run_humanize(body, request)


@app.get("/api/v1/learning")
def get_learning():
    # Taste-ledger rows share the feedback table; their keys all contain ":" and are summarised under "taste".
    stats = {k: v for k, v in _feedback.stats().items() if ":" not in k}
    return {"directions": {k: {"n": v["n"], "mean": round(v["sum"] / v["n"], 2)}
                           for k, v in sorted(stats.items()) if v["n"]},
            "total": sum(v["n"] for v in stats.values()),
            "algorithm": builds.LEARNING_STATEMENT,
            "taste": _ledger.summary()}


def _photo_search(query: str, count: int) -> list[dict]:
    """Real photo URLs for the brief (looked up at call time so tests can stub photos.search_photos)."""
    return design_brief_mod.photos.search_photos(query, count=count)


def _run_brief(body: BriefIn, request: Request) -> dict:
    _bucket_limit(request, _light_limiter, "briefs and image searches")
    try:
        return design_brief_mod.design_brief(body.product, body.style, body.page, body.audience,
                                             genome_id=body.genome_id, ledger=_ledger, photo_search=_photo_search)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _run_images(body: ImagesIn, request: Request) -> dict:
    _bucket_limit(request, _light_limiter, "briefs and image searches")
    try:
        return design_brief_mod.find_images(body.query, body.count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _run_rate(body: RateIn, request: Request) -> dict:
    gid = str(body.genome_id).strip().lower()
    try:
        genome = design_brief_mod.decode(gid)[0]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if gid not in _ledger.emitted:
        _ledger.sync()  # the brief may have been issued by another server instance
    if gid not in _ledger.emitted:
        raise HTTPException(status_code=400, detail="genome_id: this server never issued that brief; rate a page built from a design_brief it returned")
    _bucket_limit(request, _rating_limiter, "ratings")
    _ledger.rate(gid, genome, body.stars)
    return {"stored": True, "genome_id": gid, "stars": body.stars, "note_stored": False,
            "weight": f"counts {STAR_WEIGHT}x a check_site score"}


@app.post("/api/v1/brief")
def post_brief(body: BriefIn, request: Request):
    """Art direction for a new page: genome id, palette, fonts, CSS, motion, SVG art, guardrails, loop."""
    return _run_brief(body, request)


@app.get("/api/v1/images")
def get_images(request: Request, query: str = Query(min_length=2, max_length=100), count: int = Query(4, ge=1, le=8)):
    return _run_images(ImagesIn(query=query, count=count), request)


@app.post("/api/v1/images")
def post_images(body: ImagesIn, request: Request):
    return _run_images(body, request)


@app.post("/api/v1/rate", status_code=201)
def post_rate(body: RateIn, request: Request):
    return _run_rate(body, request)


def _run_hear(body: DiagnoseIn, request: Request) -> dict:
    """Approximate screen-reader transcript (slopgate/design/hear.py). A url costs a guarded fetch, so it
    uses the costly bucket; pasted html is cheap static parsing and uses the light bucket."""
    if not body.url and body.html is None:
        raise HTTPException(status_code=400, detail="supply url or html")
    _check_html_size(body.html)
    if body.url:
        _rate_limit(request)
        html, _ = _fetch(body.url)
    else:
        _bucket_limit(request, _light_limiter, "briefs, image searches and hear_page calls")
        html = body.html
    try:
        return hear_html(html or "")
    except RecursionError:
        raise HTTPException(status_code=422, detail="page is nested too deeply to read") from None


@app.post("/api/v1/hear")
def post_hear(body: DiagnoseIn, request: Request):
    """What a screen-reader user hears moving through the page (an approximation, not NVDA itself)."""
    return _run_hear(body, request)


# ---------------------------------------------------------------------------
# Remote MCP (POST /mcp): one URL that Claude, ChatGPT, Cursor, VS Code and any MCP-over-HTTP
# client can add as a connector. Same guarded code as the REST routes above.
# ---------------------------------------------------------------------------
MAX_MCP_BODY_BYTES = 2_500_000
_URL_OR_HTML = {"type": "object", "properties": {
    "url": {"type": "string", "description": "Public http(s) address of the page."},
    "html": {"type": "string", "description": "The page's HTML, pasted, instead of an address."}}}
_CHECK_SCHEMA = {"type": "object", "properties": {
    **_URL_OR_HTML["properties"],
    "genome_id": {"type": "string", "description": "The genome_id from design_brief, when the page was built from "
                                                   "one: returns the pass number and a surgical delta in its tokens."}}}
_BRIEF_SCHEMA = {"type": "object", "required": ["product"], "properties": {
    "product": {"type": "string", "description": "What the page is for, in a few words (2-300 characters)."},
    "style": {"type": "string", "description": "Optional style words, e.g. 'pixel', 'neon y2k', 'retro cassette'."},
    "page": {"type": "string", "enum": list(BRIEF_PAGES), "default": "landing"},
    "audience": {"type": "string", "description": "Optional: who it is for."},
    "genome_id": {"type": "string", "description": "Optional: an earlier brief's genome_id, to get that exact brief again."}}}
_FIX_SCHEMA = {"type": "object", "properties": {
    **_URL_OR_HTML["properties"],
    "variation": {"type": "integer", "minimum": 0, "maximum": 50, "default": 0,
                  "description": "0 for the first design. Use 1, 2, 3 to get a different look."},
    "style": {"type": "string", "description": "A style code from an earlier fix_site result, to keep the same look."},
    "mode": {"type": "string", "enum": ["auto", "keep", "new"], "default": "auto",
             "description": "keep = same layout, restyled; new = rebuilt from the page's own words; "
                            "auto = keep when the page has its own styling."}}}


def _check_site(body: DiagnoseIn, request: Request, genome_id: str | None = None) -> str:
    """Content problems, failed design checks and AI house-style tells, each with its fix, as text.
    With a design_brief genome_id: the inner loop (pass number, finding count, surgical delta)."""
    if not body.url and not body.html:
        raise HTTPException(status_code=400, detail="supply url or html")
    if genome_id is not None:
        try:
            design_brief_mod.decode(genome_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    _check_html_size(body.html)
    _rate_limit(request)
    html, target = _fetch(body.url) if body.url else (body.html, None)
    slop = diagnose_html(html, url=target or None, patterns=load_patterns())
    if genome_id is not None:
        content = [{"rule": f"content:{f.get('name')}", "where": str((f.get("evidence") or [""])[0])[:100],
                    "do": str(f.get("fix") or ""), "css": None} for f in (slop.get("findings") or [])[:8]]
        return design_delta.check_text(design_delta.check_genome(html, genome_id, _ledger, extra=content))
    design = _design_before(html, target)
    design = {**design, "failed": [*(design.get("failed") or []), *frame_failed(html)]}
    return builds.check_text(slop, design, builds.taste_of(html), house_tells(html))


def _design_before(html: str, source_url: str | None) -> dict:
    """{score, failed: [{id, message, fix}]} for a page. The engine's lint entry point when it has
    one; otherwise the 'before' half of a full rebuild (same checks, one wasted render)."""
    try:
        from slopgate.design.lint import lint_html
    except ImportError:
        return (rebuild_html(html, source_url or None).get("design") or {}).get("before") or {}
    return lint_html(html)


_MCP_MAIN = ("design_brief", "find_images", "check_site", "hear_page", "rate_design")
_MCP_ORDER = (*_MCP_MAIN, "fix_site", "fix_writing", "verify_report")


def _mcp_tools(request: Request) -> dict[str, Tool]:
    def guarded(call):
        def run(args: dict):
            try:
                return call(args)
            except ToolFailure:
                raise
            except HTTPException as exc:
                raise ToolFailure(str(exc.detail))
            except ValidationError as exc:
                raise ToolFailure("invalid arguments: " + "; ".join(
                    f"{'.'.join(str(x) for x in e['loc'])}: {e['msg']}" for e in exc.errors()[:3]))
            except Exception:
                _log.exception("mcp tool failed")
                raise ToolFailure("internal error; the request was not processed")
        return run

    def fix_site(a: dict) -> str:
        out = _run_fix(FixIn(url=a.get("url"), html=a.get("html"), variation=a.get("variation") or 0,
                             style=a.get("style") or None), request)
        out.pop("_html")
        return builds.fix_text(out)

    def fix_writing(a: dict) -> str:
        return builds.writing_text(_run_humanize(HumanizeIn(text=a.get("text") or ""), request))

    def check_site(a: dict) -> str:
        gid = a.get("genome_id")
        if gid is not None and not isinstance(gid, str):
            raise ToolFailure("invalid arguments: genome_id must be a string")
        return _check_site(DiagnoseIn(url=a.get("url"), html=a.get("html")), request, gid or None)

    def hear_page(a: dict) -> str:
        return hear_text(_run_hear(DiagnoseIn(url=a.get("url"), html=a.get("html")), request))

    def brief(a: dict) -> str:
        return _run_brief(BriefIn(product=a.get("product") or "", style=a.get("style") or None,
                                  page=a.get("page") or "landing", audience=a.get("audience") or None,
                                  genome_id=a.get("genome_id") or None), request)["text"]

    def images(a: dict) -> str:
        return _run_images(ImagesIn(query=a.get("query") or "", count=a.get("count", 4)), request)["text"]

    def rate(a: dict) -> str:
        out = _run_rate(RateIn(genome_id=a.get("genome_id") or "", stars=a.get("stars"), note=a.get("note")), request)
        return (f"Stored {out['stars']} stars for genome {out['genome_id']} ({out['weight']}). "
                "The note was read for validation only and not stored.")

    tools = [
        Tool("fix_site", "Fix and redesign a website",
             "Use when the user shares a website address or pasted page and wants it fixed, redesigned "
             "or made production quality. Rebuilds the page from only the real text it already has "
             "(no invented claims, quotes or numbers), hosts the result at a link, and says what was "
             "removed and what only the user can fill in. Give the user the link.",
             _FIX_SCHEMA, guarded(fix_site), read_only=False),
        Tool("check_site", "Check a website for problems",
             "Use when you have just written or changed a web page and want to know if it is good "
             "enough to show, or when the user wants a list of what is wrong with a page. Lists each "
             "problem with how to fix it so you can change your own code and check again. Changes nothing.",
             _CHECK_SCHEMA, guarded(check_site)),
        Tool("hear_page", "Hear a page as a screen-reader user",
             "Call after check_site to hear the page the way a blind visitor using a screen reader would: "
             "numbered spoken lines in reading order (title, landmarks, headings, links, buttons, images, "
             "fields, lists, text). Lines marked '!' are problems with their WCAG 2.2 criterion (no alt text, "
             "unnamed buttons, unlabelled fields, heading jumps, vague links, missing lang). Fix every '!' line "
             "and call it again. An approximation of NVDA-style browse mode from static HTML, not a real "
             "screen reader. Changes nothing.",
             _URL_OR_HTML, guarded(hear_page)),
        Tool("fix_writing", "Rewrite text so people can read it",
             "Use when the user wants text rewritten so people can read it: plainer words, shorter "
             "sentences, no buzzwords. It never adds facts. Returns the new text, a numbered list of "
             "what changed, and how readable it was before and after.",
             {"type": "object", "required": ["text"], "properties": {
                 "text": {"type": "string", "description": "The text to rewrite (up to 20,000 characters)."}}},
             guarded(fix_writing)),
        Tool("design_brief", "Get an art direction before building a page",
             "Call FIRST when you are about to build or redesign a web page. Returns one fresh art direction: "
             "a genome_id, palette (AA-checked hex), Google fonts link, CSS tokens, base and grid CSS, a layout "
             "plan, reduced-motion-safe motion code, finished inline SVG art, photo search queries, banned "
             "patterns and the loop. Build from it, then call check_site with the same genome_id.",
             _BRIEF_SCHEMA, guarded(brief), read_only=False),
        Tool("find_images", "Find free photos for a page",
             "Search CC0 and public-domain photos (Openverse). Put the subject noun first ('bread loaf', not "
             "'fresh bread'). Returns url, size, licence and a credit_html line for each photo; says plainly "
             "when nothing was found. Changes nothing.",
             {"type": "object", "required": ["query"], "properties": {
                 "query": {"type": "string", "description": "What is in the picture, subject noun first."},
                 "count": {"type": "integer", "minimum": 1, "maximum": 8, "default": 4}}},
             guarded(images)),
        Tool("rate_design", "Send the user's rating of a design",
             "After the user has seen a page built from a design_brief, send their 1-5 stars with the "
             "genome_id. Ratings count three times a check_site score in what future briefs favour. The "
             "optional note (280 characters) is validated and NOT stored.",
             {"type": "object", "required": ["genome_id", "stars"], "properties": {
                 "genome_id": {"type": "string", "description": "The genome_id from design_brief."},
                 "stars": {"type": "integer", "minimum": 1, "maximum": 5},
                 "note": {"type": "string", "maxLength": 280, "description": "Optional; not stored."}}},
             guarded(rate), read_only=False),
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
    ]
    # The accessibility harness first; the earlier SlopGate tools stay available, labelled as such.
    tools.sort(key=lambda t: _MCP_ORDER.index(t.name))
    return {t.name: (t if t.name in _MCP_MAIN else replace(
        t, description="Earlier SlopGate tool, not part of the accessibility harness. " + t.description)) for t in tools}


@app.get("/mcp")
def mcp_get():
    # Stateless server: no event stream to open. Spec-compliant answer for GET.
    return JSONResponse(status_code=405, headers={"Allow": "POST"}, content={
        "detail": "Polira MCP endpoint: POST JSON-RPC 2.0 here (MCP Streamable HTTP, stateless).",
        "tools": list(_MCP_ORDER)})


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
    return {"service": "Polira broker",
            "docs": "/docs",
            "health": "/api/v1/health",
            "live": "/health/live",
            "ready": "/health/ready"}
