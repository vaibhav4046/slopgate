"""Dedup Agent — near-duplicate detection over past reports.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Primary path: pgvector embeddings in Postgres when ``DATABASE_URL`` is
set and the ``pgvector`` table exists. Fallback (always available, no DB,
no API key): pure-Python TF-IDF cosine similarity over tokenised
title + report text. The fallback is the honest default for the demo;
the pgvector path is used only when a real database is configured.

Pre-seeding (see :func:`seed_adversarial_reports`): at broker startup
the store is seeded with the 12 reports from the adversarial suite
(``backend/tests/adversarial_cases.json`` — the single source of
truth, never copied). That is what makes the demo's Duplicate preset
return DUPLICATE on a fresh backend, where the in-memory store would
otherwise be empty. Seeded entries carry their frozen expected
verdict, and only a seeded entry whose verdict is CONFIRMED can
anchor a duplicate — a hallucinated / duplicate / unreproducible
fixture is not an original, so it can never be the "original" a
later report is linked to (the same rule the pipeline applies to
live submissions: hallucinated reports never enter the store).

Two guards keep the seed from flipping the other 11 fixture
verdicts (the fixture set contains near-variants of the same bug
that are labelled as distinct real reports, e.g. the float-zero and
negative-numerator divide() cases score 0.77 against the plain
divide() original on prose alone). The same guards apply to live
entries, because a live original anchors its variants the same way:

1. Same PoC: an entry only matches a submission whose PoC code is
   identical (whitespace-insensitive) — or where either side has
   no PoC, in which case prose alone decides, as before. A reworded
   resubmission keeps the PoC; a genuinely different input does not.
   A verbatim resubmission of a live entry still matches (same
   text, same PoC).
2. Not the original itself: a submission whose normalised text is
   identical to a *seeded* entry is the original, not its duplicate,
   so it is re-verified on its own evidence instead of being
   labelled DUPLICATE of itself.

And only a seeded entry whose verdict is CONFIRMED can anchor a
duplicate — a hallucinated / duplicate / unreproducible fixture is
not an original, so it can never be the "original" a later report
is linked to (the same rule the pipeline applies to live
submissions: only CONFIRMED verdicts enter the store).
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from pathlib import Path

from .models import DuplicateMatch
from .parser import parse_report

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "are", "was", "were", "it", "this", "that", "by", "at", "as",
    "from", "when", "then", "than", "i", "you", "we", "they", "he", "she",
    "report", "bug", "issue", "vulnerability", "please", "also", "using",
    "function", "file", "code", "error", "crash",
}

DEFAULT_THRESHOLD = 0.55
_MIN_POC_CHARS = 12

# Classes in adversarial_cases.json that make up the 12 seeded reports.
# Injection and real_repo cases are NOT seeded: the injection case is a
# security probe, not a past report, and the real_repo cases are gated
# on network access.
_SEEDED_CLASSES = {"real", "hallucinated", "duplicate", "unreproducible"}


def _norm_text(text: str) -> str:
    """Normalised full text for "is this the same report?" checks:
    case- and whitespace-insensitive, so a line-break rewrap of the
    same report still counts as the same report."""
    return " ".join(text.lower().split())


def _norm_poc(poc: str | None) -> str:
    """Normalised PoC code for "is this the same proof?" checks:
    whitespace-insensitive, so `divide(10, 0)` and `divide(10,0)`
    count as the same PoC."""
    return "".join(poc.split()) if poc else ""


def tokenise(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]


def _tfidf_vectors(docs: list[list[str]]) -> list[dict[str, float]]:
    n = len(docs)
    df: Counter = Counter()
    for tokens in docs:
        for tok in set(tokens):
            df[tok] += 1
    vectors: list[dict[str, float]] = []
    for tokens in docs:
        counts = Counter(tokens)
        vec: dict[str, float] = {}
        for tok, c in counts.items():
            idf = math.log((1 + n) / (1 + df[tok])) + 1.0
            vec[tok] = (c / len(tokens)) * idf if tokens else 0.0
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({k: v / norm for k, v in vec.items()})
    return vectors


def cosine_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    small, big = (a, b) if len(a) <= len(b) else (b, a)
    return sum(v * big.get(k, 0.0) for k, v in small.items())


def tfidf_similarity(text_a: str, text_b: str) -> float:
    docs = [tokenise(text_a), tokenise(text_b)]
    if not docs[0] or not docs[1]:
        return 0.0
    vec_a, vec_b = _tfidf_vectors(docs)
    return cosine_similarity(vec_a, vec_b)


class DedupAgent:
    """In-memory TF-IDF store, with an optional pgvector backend."""

    def __init__(self, threshold: float = DEFAULT_THRESHOLD):
        self.threshold = threshold
        self._store: list[dict] = []  # {id, title, text, verdict, seeded, poc}
        self._seeded = False  # seed_adversarial_reports() ran on this agent

    # -- in-memory store -------------------------------------------------
    def add(self, report_id: str, title: str, text: str,
            verdict: str | None = None, *, seeded: bool = False,
            poc: str | None = None) -> None:
        self._store = [r for r in self._store if r["id"] != report_id]
        self._store.append({"id": report_id, "title": title,
                            "text": text, "verdict": verdict,
                            "seeded": seeded, "poc": _norm_poc(poc)})

    def find_duplicates(self, title: str, text: str,
                        exclude_id: str | None = None,
                        threshold: float | None = None,
                        *, poc: str | None = None) -> list[DuplicateMatch]:
        """TF-IDF cosine over the in-memory store.

        ``poc`` is the submission's PoC code (from the parser). It is
        consulted as in the module docstring: an entry anchors a
        duplicate only for a reworded resubmission of the same PoC
        (or a verbatim resubmission of a live entry); a different-PoC
        variant is a distinct report, not a duplicate. When either
        side has no PoC, prose similarity alone decides, as before.
        """
        threshold = self.threshold if threshold is None else threshold
        query = f"{title}\n{text}"
        query_norm = _norm_text(query)
        query_poc = _norm_poc(poc)
        matches: list[DuplicateMatch] = []
        for rec in self._store:
            if exclude_id and rec["id"] == exclude_id:
                continue
            rec_norm = _norm_text(f"{rec['title']}\n{rec['text']}")
            rec_poc = rec.get("poc") or ""
            if rec.get("seeded"):
                # Seeded entries are the frozen fixture set, which
                # contains distinct real variants of the same bug:
                # prose similarity alone cannot tell a duplicate
                # from a new variant, so a seeded entry anchors a
                # duplicate only when it is a CONFIRMED original,
                # the PoC is identical, and the text is a reword
                # (not the original itself).
                if rec.get("verdict") != "CONFIRMED":
                    continue
                if not query_poc or not rec_poc:
                    continue
                if query_poc != rec_poc:
                    continue
                if query_norm == rec_norm:
                    continue
            elif (query_poc and rec_poc and query_poc != rec_poc
                    and query_norm != rec_norm):
                # Live entry, different PoC, different text: a
                # distinct report of (maybe) the same bug, not a
                # resubmission — e.g. the float-zero divide() case
                # after the plain divide() original. It must be
                # re-verified on its own PoC, not labelled DUPLICATE
                # on prose alone. A verbatim resubmission (same
                # text) and a no-PoC report still match on prose.
                continue
            sim = tfidf_similarity(query, f"{rec['title']}\n{rec['text']}")
            # Prose similarity misses a full paraphrase; an identical PoC against
            # a CONFIRMED report does not. Very short PoCs are too generic to count.
            same_poc = (len(query_poc) >= _MIN_POC_CHARS and query_poc == rec_poc
                        and rec.get("verdict") == "CONFIRMED" and query_norm != rec_norm)
            if sim >= threshold or same_poc:
                matches.append(DuplicateMatch(
                    report_id=rec["id"], title=rec["title"],
                    similarity=sim, verdict=rec.get("verdict"),
                    seeded=bool(rec.get("seeded")), same_poc=same_poc))
        matches.sort(key=lambda m: m.similarity, reverse=True)
        return matches

    def count(self) -> int:
        return len(self._store)

    # -- pgvector backend (optional) --------------------------------------
    @staticmethod
    def pgvector_available() -> bool:
        return bool(os.environ.get("DATABASE_URL"))

    def find_duplicates_pgvector(self, embedding: list[float],
                                 threshold: float | None = None) -> list[DuplicateMatch]:
        """Query a Postgres+pgvector ``reports`` table.

        Expected schema (see docker-compose.yml / docs): reports(id, title,
        verdict, embedding vector). Raises RuntimeError if no DB is
        configured — callers must fall back to TF-IDF.
        """
        db_url = os.environ.get("DATABASE_URL")
        if not db_url:
            raise RuntimeError("DATABASE_URL not set; pgvector unavailable")
        try:
            import psycopg  # type: ignore
        except ImportError as exc:
            raise RuntimeError("psycopg not installed; pgvector unavailable") from exc
        threshold = self.threshold if threshold is None else threshold
        vec = "[" + ",".join(f"{x:.6f}" for x in embedding) + "]"
        matches: list[DuplicateMatch] = []
        with psycopg.connect(db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, title, verdict, 1 - (embedding <=> %s::vector) "
                    "AS sim FROM reports WHERE embedding IS NOT NULL "
                    "ORDER BY embedding <=> %s::vector LIMIT 5",
                    (vec, vec),
                )
                for rid, title, verdict, sim in cur.fetchall():
                    if sim is not None and sim >= threshold:
                        matches.append(DuplicateMatch(
                            report_id=str(rid), title=title,
                            similarity=float(sim), verdict=verdict))
        return matches


def seed_adversarial_reports(agent: DedupAgent,
                             cases_path: str | Path | None = None) -> int:
    """Pre-seed ``agent`` with the 12 adversarial-suite reports.

    The fixture file ``backend/tests/adversarial_cases.json`` is the
    single source of truth: report texts are read from it, never
    copied into a second file, and each seeded entry carries its
    frozen expected verdict (``case["expected"]``) under its fixture
    id (e.g. ``real-py-divide``), so a duplicate match links back
    to the original by that id.

    Runs once per agent (a second call is a no-op returning 0) and
    does no repo or network access — just one small JSON read and
    12 regex parses, so startup cost is negligible. If the fixture
    file is missing or unreadable (e.g. a deploy that ships the
    package without the tests), it returns 0 and startup continues
    with an empty store rather than crashing.
    """
    if agent._seeded:
        return 0
    path = (Path(cases_path) if cases_path else
            Path(__file__).resolve().parent.parent
            / "tests" / "adversarial_cases.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    added = 0
    for case in data.get("cases", []):
        if case.get("class") not in _SEEDED_CLASSES:
            continue
        parsed = parse_report(case["report_text"])
        agent.add(case["id"], parsed.title, case["report_text"],
                  case.get("expected"), seeded=True,
                  poc=parsed.poc_code)
        added += 1
    agent._seeded = True
    return added
