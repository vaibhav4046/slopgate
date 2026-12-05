"""Pipeline — parser -> evidence -> reproducer -> dedup -> fixer -> judge.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Order matters and is deliberate:
1. Parser (regex; LLM optional, never required).
2. Evidence (deterministic). If a core claim is disproved here, the
   report is already HALLUCINATED by the decision table — the PoC is
   not run (nothing to reproduce against code that does not exist).
   HALLUCINATED is TERMINAL: dedup and the fixer are skipped entirely
   for it, so a hallucinated report can never come back DUPLICATE
   (regression: a reworded hallucinated report matched its own first
   submission in the dedup store at 0.84 while the evidence disproof
   was bypassed by a failed repo clone — see run_pipeline).
3. Dedup (TF-IDF cosine; pgvector when configured).
4. Reproducer (bwrap sandbox) — only when the evidence does not
   disprove the report. A crash counts only with a causal link to the
   cited code (traceback frame names the cited file/function, or the
   claimed exception type matches and the PoC invokes the cited code);
   a crash in the PoC's own scaffolding is UNCONFIRMED, never CONFIRMED.
5. Fixer — only when the PoC reproduced and the report is not a
   duplicate. Draft only; never auto-merges, never commits.
6. Judge — deterministic decision table over the evidence above.

If the LLM is down or no key is set, every step still runs and a
verdict is still returned (UNCONFIRMED at worst). Nothing here raises
for a missing LLM, a missing Redis, or a missing database.

Caching rule: a verdict is only cached when the evidence agent
actually ran (evidence.error is None). A verdict computed while the
repo was unreachable was decided without evidence and must be
recomputed, never served from the cache — a cached verdict is never
returned without the evidence behind it.
"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

from .dedup import DedupAgent
from .evidence import EvidenceAgent, acquire_repo
from .fixer import FixerAgent
from .judge import JudgeAgent
from .models import ReproducerResult, Verdict, VerdictLabel, new_id, utcnow_iso
from .parser import parse_report
from .reproducer import ReproducerAgent


def _content_key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _resolve_repo_path(repo_path: str | None) -> str | None:
    """Resolve a local repo path for the demo: relative paths are
    relative to the SlopGate project root (the parent of backend/),
    absolute paths are used as-is. Returns None when no path given."""
    if not repo_path:
        return None
    p = Path(repo_path).expanduser()
    if not p.is_absolute():
        project_root = Path(__file__).resolve().parent.parent.parent
        p = project_root / p
    return str(p)


def run_pipeline(report_text: str, repo_url: str, commit: str | None = None,
                 dedup_agent: DedupAgent | None = None,
                 judge: JudgeAgent | None = None,
                 cache=None,
                 report_id: str | None = None,
                 repo_path: str | None = None) -> Verdict:
    """Run the full pipeline. Returns a Verdict (never raises for a
    missing LLM/Redis/DB — worst case is UNCONFIRMED with the reason
    recorded in the confidence breakdown).

    ``repo_url`` is the display identifier for the repo (shown in the
    verdict and receipt). ``repo_path`` is an optional local checkout
    to actually check against (e.g. ``demo-repos/py-buggy`` for the
    seeded demo repos, which have no public remote to clone); when
    given, evidence / reproducer / fixer all use it instead of
    cloning ``repo_url``.
    """
    started = time.monotonic()
    report_id = report_id or new_id()
    # The location the agents check against: the local path when one
    # was supplied, otherwise the URL (cloned by acquire_repo).
    repo_ref = _resolve_repo_path(repo_path) or repo_url

    # Cache: identical report+repo+commit returns the stored verdict.
    # Only verdicts computed with working evidence are ever cached
    # (see below), so a cache hit always has evidence behind it.
    cache_key = None
    if cache is not None:
        # repo_ref, not just the label: the same text against another checkout is another verdict
        cache_key = cache.verdict_key(report_text, f"{repo_url}|{repo_ref}", commit or "")
        cached = cache.get_json(cache_key)
        if cached:
            try:
                return verdict_from_cache(cached)
            except Exception:
                pass  # corrupt cache entry: recompute below

    # Parse repo-aware when the checkout is available: bare file/symbol
    # mentions ("In py_buggy/calc.py the divide function crashes") only
    # become claims when validated against the real tree (the backtick
    # gap: without backticks that report used to yield no claims at
    # all, and worse, a phantom function called "crashes"). A failed
    # acquisition falls back to the regex-only parse — never a failure.
    checkout, _acq_err = acquire_repo(repo_ref, commit)
    parsed = parse_report(
        report_text,
        repo_path=checkout if checkout and checkout.exists() else None)

    # --- Evidence (deterministic) -------------------------------------
    evidence = None
    ev_key = None
    if cache is not None:
        ev_key = cache.evidence_key(
            repo_ref, commit or "",
            _content_key(",".join(c.kind + ":" + c.value for c in parsed.claims())))
        cached_ev = cache.get_json(ev_key)
        if cached_ev:
            from .models import ClaimStatus, EvidenceItem, EvidenceReport
            evidence = EvidenceReport(
                repo_url=cached_ev["repo_url"], commit=cached_ev["commit"],
                commit_exists=cached_ev.get("commit_exists"),
                items=[EvidenceItem(**{**i, "status": ClaimStatus(i["status"])})
                       for i in cached_ev["items"]],
                elapsed_seconds=cached_ev.get("elapsed_seconds", 0.0),
                error=cached_ev.get("error"),
            )
    if evidence is None:
        evidence = EvidenceAgent().check(repo_ref, commit, parsed.claims())
        if cache is not None and ev_key:
            try:
                cache.set_json(ev_key, evidence.to_dict(), ttl=cache.TTL_EVIDENCE)
            except Exception:
                pass  # cache is best-effort: a cache outage must never change or block a verdict

    if repo_path and evidence is not None:
        # Show the label the caller gave, never the server's folder path.
        evidence.repo_url = repo_url
        if evidence.error:
            evidence.error = evidence.error.replace(str(repo_ref), repo_url)

    disproved = bool(evidence.missing) if evidence else False

    # --- TERMINAL HALLUCINATED ----------------------------------------
    # A deterministic disproof ends the pipeline here. Dedup is skipped
    # (a hallucinated report must never be re-labelled DUPLICATE by
    # matching its own earlier submission), the reproducer is skipped
    # (nothing to reproduce against code that does not exist), and the
    # fixer is skipped. The verdict below is HALLUCINATED with its
    # evidence attached.
    duplicates: list = []
    reproducer = ReproducerResult()
    fix = None
    if disproved:
        reproducer.sandbox = "none"  # nothing was executed
        reproducer.error = ("skipped: evidence disproved a cited claim "
                            "(file/function/commit does not exist)")
    else:
        # --- Dedup -----------------------------------------------------
        # The parsed PoC is passed so seeded originals (pre-seeded at
        # broker startup) only match a reworded resubmission of the
        # same PoC — see slopgate/dedup.py. Live entries are matched
        # on prose as before.
        dedup = dedup_agent or DedupAgent()
        duplicates = dedup.find_duplicates(parsed.title, report_text,
                                           exclude_id=report_id,
                                           poc=parsed.poc_code)

        # --- Reproducer (skipped when evidence already disproved the report)
        # The cited files/functions/exception are passed so a crash only
        # counts when it is causally linked to the cited code (C1): a PoC
        # that crashes on its own typo, or before the cited code runs,
        # is UNCONFIRMED, never CONFIRMED.
        if parsed.poc_code:
            checkout, _err = acquire_repo(repo_ref, commit)
            reproducer = ReproducerAgent().run(
                parsed.poc_code, language=parsed.poc_language,
                repo_path=checkout if checkout and checkout.exists() else None,
                cited_files=parsed.files,
                cited_functions=parsed.functions,
                claimed_exception=parsed.claimed_exception)
        else:
            reproducer.error = "no PoC code in report"

        # --- Fixer (reproduced bugs only, not duplicates) --------------
        is_duplicate = bool(duplicates and (max(d.similarity for d in duplicates) >= 0.55
                                            or any(d.same_poc for d in duplicates)))
        if reproducer.reproduced and not is_duplicate:
            checkout, _err = acquire_repo(repo_ref, commit)
            if checkout and checkout.exists():
                fix = FixerAgent().propose_fix(
                    checkout, parsed.poc_code or "",
                    reproducer.stdout, reproducer.stderr,
                    function_name=parsed.functions[0] if parsed.functions else None,
                    file_hint=parsed.files[0] if parsed.files else None)

    # --- Judge (deterministic) ----------------------------------------
    judge = judge or JudgeAgent()
    verdict = judge.decide(
        report_id, report_text, repo_url, commit, evidence, reproducer,
        duplicates, fix_applied=bool(fix and fix.patch_applied))
    verdict.title = parsed.title or "(untitled report)"
    verdict.severity = (parsed.severity.capitalize()
                        if parsed.severity else "Medium")
    verdict.fix = fix
    verdict.elapsed_seconds = time.monotonic() - started
    verdict.created_at = utcnow_iso()

    # The dedup store holds confirmed originals only. A hallucinated
    # report is not a bug, so a later report matching it is not its
    # duplicate — it is hallucinated again on its own evidence, and
    # must never be re-labelled DUPLICATE by matching the hallucinated
    # entry. Likewise a DUPLICATE or UNCONFIRMED verdict never becomes
    # an anchor: otherwise the original, submitted after its own
    # duplicate, would match the duplicate and flip to DUPLICATE
    # itself. Only a CONFIRMED report is an original other reports
    # can be duplicates of.
    if verdict.label == VerdictLabel.CONFIRMED:
        (dedup_agent or DedupAgent()).add(
            report_id, verdict.title, report_text, verdict.label.value,
            poc=parsed.poc_code)
    if cache is not None and cache_key:
        # Never cache a verdict computed without evidence: the repo was
        # unreachable, so the verdict was decided without a disproof and
        # a later identical submission must re-run the evidence.
        if not (evidence and evidence.error):
            try:
                cache.set_json(cache_key, _verdict_to_cache(verdict),
                               ttl=cache.TTL_VERDICT)
            except Exception:
                pass  # cache is best-effort: a cache outage must never change or block a verdict
    return verdict


def _verdict_to_cache(verdict: Verdict) -> dict:
    """Serialisable verdict for the cache (receipt + evidence included)."""
    from .models import VerdictLabel
    d = verdict.to_dict()
    d["label"] = verdict.label.value
    return d


def verdict_from_cache(data: dict) -> Verdict:
    from .models import (ClaimStatus, DuplicateMatch, EvidenceItem,
                         EvidenceReport, FixResult, Receipt, ReproducerResult,
                         VerdictLabel)
    ev = None
    if data.get("evidence"):
        e = data["evidence"]
        ev = EvidenceReport(
            repo_url=e["repo_url"], commit=e["commit"],
            commit_exists=e.get("commit_exists"),
            items=[EvidenceItem(claim_kind=i["claim_kind"],
                                claim_value=i["claim_value"],
                                status=ClaimStatus(i["status"]),
                                detail=i.get("detail", ""),
                                path=i.get("path"), line=i.get("line"))
                   for i in e["items"]],
            elapsed_seconds=e.get("elapsed_seconds", 0.0),
            error=e.get("error"))
    rep = None
    if data.get("reproducer"):
        r = data["reproducer"]
        rep = ReproducerResult(**{k: v for k, v in r.items()
                                  if k in ReproducerResult.__dataclass_fields__})
    fix = None
    if data.get("fix"):
        f = data["fix"]
        fix = FixResult(**{k: v for k, v in f.items()
                           if k in FixResult.__dataclass_fields__})
    receipt = None
    if data.get("receipt"):
        receipt = Receipt(**{k: v for k, v in data["receipt"].items()
                             if k in Receipt.__dataclass_fields__})
    return Verdict(
        id=data["id"], title=data["title"],
        label=VerdictLabel(data["verdict"]),
        confidence=data["confidence"],
        confidence_breakdown=data["confidence_breakdown"],
        report_text=data["report_text"], repo_url=data["repo_url"],
        commit=data["commit"], severity=data.get("severity"),
        evidence=ev, reproducer=rep,
        duplicates=[DuplicateMatch(**d) for d in data.get("duplicates", [])],
        fix=fix, receipt=receipt,
        created_at=data.get("created_at", utcnow_iso()),
        elapsed_seconds=data.get("elapsed_seconds", 0.0),
    )
