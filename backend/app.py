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

import os
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from slopgate.cache import Cache
from slopgate.dedup import DedupAgent, seed_adversarial_reports
from slopgate.eval_report import build_eval_report
from slopgate.judge import JudgeAgent
from slopgate.pipeline import run_pipeline, verdict_from_cache
from slopgate.slop import (diagnose_html, load_labeled_corpus,
                            load_patterns, remediate_html)

app = FastAPI(title="SlopGate broker", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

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
_store: dict[str, dict] = {}  # id -> verdict dict (demo store)


class ReportIn(BaseModel):
    report_text: str = Field(min_length=1)
    repo_url: str = Field(min_length=1)
    commit: str | None = None
    # Optional local checkout to check against (e.g.
    # "demo-repos/py-buggy" for the seeded demo repos, which have no
    # public remote to clone). Relative paths resolve against the
    # SlopGate project root. When omitted, repo_url is cloned.
    repo_path: str | None = None


class DiagnoseIn(BaseModel):
    url: str | None = None
    html: str | None = None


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
    return {"status": "degraded" if degraded else "ready",
            "ready": True, "degraded_dependencies": degraded,
            "dependencies": deps}


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "slopgate-broker"}


@app.post("/api/v1/reports", status_code=201)
def create_report(body: ReportIn):
    verdict = run_pipeline(body.report_text, body.repo_url, body.commit,
                           dedup_agent=_dedup, judge=_judge, cache=_cache,
                           repo_path=body.repo_path)
    data = verdict.to_dict()
    _store[verdict.id] = data
    return data


@app.get("/api/v1/reports")
def list_reports():
    return [{"id": v["id"], "title": v["title"], "verdict": v["verdict"],
             "repo_url": v.get("repo_url"), "commit": v.get("commit"),
             "severity": v.get("severity"), "created_at": v["created_at"]}
            for v in sorted(_store.values(), key=lambda x: x["created_at"],
                            reverse=True)]


@app.get("/api/v1/reports/{report_id}")
def get_report(report_id: str):
    if report_id not in _store:
        raise HTTPException(status_code=404, detail="report not found")
    return _store[report_id]


@app.post("/api/v1/diagnose")
def diagnose(body: DiagnoseIn):
    # html="" IS a supplied input (an empty page) — it reaches the
    # engine, which answers 0 "nothing to diagnose" (C6). Only a
    # wholly absent input is a 400. Previously `not body.html` treated
    # "" as missing, so the API 400'd where the engine diagnoses.
    if not body.url and body.html is None:
        raise HTTPException(status_code=400,
                            detail="supply url or html")
    target = body.url or ""
    html = body.html
    if body.url:
        cache_key = _cache.diagnose_key(body.url)
        cached = _cache.get_json(cache_key)
        if cached:
            cached["cached"] = True
            return cached
        try:
            import httpx
            kwargs: dict = {"trust_env": False}
            proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
            if proxy:
                kwargs["proxy"] = proxy
            cafile = os.environ.get("SSL_CERT_FILE")
            if cafile:
                kwargs["verify"] = cafile
            with httpx.Client(timeout=15, follow_redirects=True, **kwargs,
                              headers={"User-Agent": "SlopGate-diagnose/0.1"}) as client:
                resp = client.get(body.url)
                resp.raise_for_status()
                html = resp.text
                target = str(resp.url)
        except Exception as exc:
            raise HTTPException(status_code=502,
                                detail=f"could not fetch url: {exc}")
    elif body.html:
        cache_key = _cache.diagnose_key("html:" + body.html[:2000])
        cached = _cache.get_json(cache_key)
        if cached:
            cached["cached"] = True
            return cached
    result = diagnose_html(html or "", url=target or None,
                           patterns=load_patterns())
    result["cached"] = False
    try:
        _cache.set_json(cache_key, result, ttl=_cache.TTL_DIAGNOSE)
    except Exception:
        pass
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
def remediate(body: DiagnoseIn):
    """Mechanically remediate the slop markers that can be fixed safely
    (removal only — never invented copy, numbers or imagery). Returns
    the remediated HTML, the before/after diagnose summaries, the change
    list, and what still needs a human. See docs/REMEDIATION.md."""
    if not body.html:
        raise HTTPException(status_code=400,
                            detail="supply html to remediate")
    result = remediate_html(body.html, patterns=load_patterns())
    return result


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
