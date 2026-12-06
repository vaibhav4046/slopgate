"""Verdict store for the broker's queue.

Postgres when ``SLOPGATE_DATABASE_URL`` is set, so every function
instance on a serverless host sees the same queue; otherwise an
in-memory dict (single process, lost on restart). The Postgres store
also writes through to memory, so a database outage degrades to the
per-instance queue instead of losing the verdict just computed.

Table (created once by the database owner; the app role is read/write):
    CREATE TABLE reports (id text PRIMARY KEY, created_at text NOT NULL,
                          data jsonb NOT NULL);
"""
from __future__ import annotations

import logging
from collections import OrderedDict

from .config import env

_log = logging.getLogger("slopgate.store")
MAX_ITEMS = 500


class MemoryStore:
    backend = "memory"

    def __init__(self, max_items: int = MAX_ITEMS):
        self._items: OrderedDict[str, dict] = OrderedDict()
        self._max = max_items

    def put(self, data: dict) -> None:
        self._items[data["id"]] = data
        while len(self._items) > self._max:
            self._items.popitem(last=False)

    def get(self, report_id: str) -> dict | None:
        return self._items.get(report_id)

    def list(self) -> list[dict]:
        return sorted(self._items.values(), key=lambda v: v["created_at"], reverse=True)


class PostgresStore:
    # ponytail: one short connection per call through Neon's pooler; add a
    # pool if the queue ever sees sustained traffic. No row pruning: list()
    # reads the newest MAX_ITEMS.
    backend = "postgres"

    def __init__(self, url: str):
        self._url = url
        self._mem = MemoryStore()

    def _conn(self):
        import psycopg
        return psycopg.connect(self._url, connect_timeout=5, autocommit=True)

    def put(self, data: dict) -> None:
        self._mem.put(data)
        try:
            from psycopg.types.json import Jsonb
            with self._conn() as conn:
                conn.execute(
                    "INSERT INTO reports (id, created_at, data) VALUES (%s, %s, %s) "
                    "ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data",
                    (data["id"], data["created_at"], Jsonb(data)))
        except Exception:
            _log.exception("report store write failed; kept in memory only")

    def get(self, report_id: str) -> dict | None:
        try:
            with self._conn() as conn:
                row = conn.execute("SELECT data FROM reports WHERE id = %s",
                                   (report_id,)).fetchone()
            return row[0] if row else self._mem.get(report_id)
        except Exception:
            _log.exception("report store read failed; using memory")
            return self._mem.get(report_id)

    def list(self) -> list[dict]:
        try:
            with self._conn() as conn:
                rows = conn.execute("SELECT data FROM reports ORDER BY created_at DESC "
                                    "LIMIT %s", (MAX_ITEMS,)).fetchall()
            return [r[0] for r in rows]
        except Exception:
            _log.exception("report store list failed; using memory")
            return self._mem.list()


def make_store() -> MemoryStore | PostgresStore:
    url = env("DATABASE_URL")
    return PostgresStore(url) if url else MemoryStore()


# ---------------------------------------------------------------------------
# Hosted "fix my site" builds and the ratings people give them.
#
# Tables (already created in the live database; the app role is read/write):
#     CREATE TABLE builds (id text PRIMARY KEY, created_at text NOT NULL,
#                          data jsonb NOT NULL);
#     CREATE TABLE feedback (id bigserial PRIMARY KEY, created_at text NOT NULL,
#                            build_id text NOT NULL, direction text NOT NULL,
#                            rating int NOT NULL CHECK (rating BETWEEN 1 AND 5));
# Same contract as the report store: Postgres when a URL is set, memory
# otherwise, writes always land in memory too, and nothing raises to callers.
# ---------------------------------------------------------------------------
MAX_BUILDS = 200
MAX_BUILD_HTML_CHARS = 400_000  # a rebuilt page is small; refuse to host anything bigger
MAX_FEEDBACK = 5000
LIKED_RATING = 4        # a rating at or above this counts as "liked"
STYLE_LIKE_BOOST = 0.25  # extra weight sum per liked rating, so liked looks edge ahead of equal means


def build_fits(data: dict) -> bool:
    return len(data.get("html") or "") <= MAX_BUILD_HTML_CHARS


class BuildStore:
    """Rebuilt pages by unguessable id. data: {id, created_at, name, direction_key, html, assets, summary}."""

    def __init__(self, url: str | None = None):
        self._url = url
        self._mem: OrderedDict[str, dict] = OrderedDict()

    @property
    def backend(self) -> str:
        return "postgres" if self._url else "memory"

    def put(self, data: dict) -> bool:
        """True when stored (memory always, Postgres when configured). False only for an oversize page."""
        if not build_fits(data):
            return False
        self._mem[data["id"]] = data
        while len(self._mem) > MAX_BUILDS:
            self._mem.popitem(last=False)
        if self._url:
            try:
                import psycopg
                from psycopg.types.json import Jsonb
                with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
                    conn.execute("INSERT INTO builds (id, created_at, data) VALUES (%s, %s, %s) "
                                 "ON CONFLICT (id) DO NOTHING",
                                 (data["id"], data["created_at"], Jsonb(data)))
            except Exception:
                _log.exception("build store write failed; kept in memory only")
        return True

    def get(self, build_id: str) -> dict | None:
        if self._url:
            try:
                import psycopg
                with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
                    row = conn.execute("SELECT data FROM builds WHERE id = %s", (build_id,)).fetchone()
                if row:
                    return row[0]
            except Exception:
                _log.exception("build store read failed; using memory")
        return self._mem.get(build_id)


    def style(self, code: str) -> dict | None:
        """{direction_key, variation, style_params} of the newest build that carries this style code."""
        # ponytail: unindexed jsonb lookup, fine for a small table; add an index on (data->>'style')
        # if builds grow into the hundreds of thousands.
        if self._url:
            try:
                import psycopg
                with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
                    row = conn.execute("SELECT data FROM builds WHERE data->>'style' = %s "
                                       "ORDER BY created_at DESC LIMIT 1", (code,)).fetchone()
                if row:
                    return _style_of(row[0])
            except Exception:
                _log.exception("style lookup failed; using memory")
        for data in reversed(self._mem.values()):
            if data.get("style") == code:
                return _style_of(data)
        return None


def _style_of(data: dict) -> dict:
    return {"direction_key": data.get("direction_key"), "variation": int(data.get("variation") or 0),
            "style_params": data.get("style_params") if isinstance(data.get("style_params"), dict) else {},
            "mode": data.get("mode") if data.get("mode") in ("keep", "new") else None}


class FeedbackStore:
    """One row per rating. stats() -> {direction_key: {"n", "sum", "liked"}}; weights() is what the
    design engine receives: {direction_key: {"n", "sum"}} with a small boost per liked rating."""

    def __init__(self, url: str | None = None):
        self._url = url
        self._mem: list[tuple[str, str, int]] = []  # (created_at, direction, rating)

    @property
    def backend(self) -> str:
        return "postgres" if self._url else "memory"

    def add(self, created_at: str, build_id: str, direction: str, rating: int) -> None:
        self._mem.append((created_at, direction, rating))
        del self._mem[:-MAX_FEEDBACK]
        if self._url:
            try:
                import psycopg
                with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
                    conn.execute("INSERT INTO feedback (created_at, build_id, direction, rating) "
                                 "VALUES (%s, %s, %s, %s)", (created_at, build_id, direction, rating))
            except Exception:
                _log.exception("feedback write failed; kept in memory only")

    def add_many(self, created_at: str, build_id: str, rows: list[tuple[str, int]]) -> None:
        """Several (direction, rating) rows in one connection; the taste ledger writes ~40 per event."""
        self._mem.extend((created_at, d, r) for d, r in rows)
        del self._mem[:-MAX_FEEDBACK]
        if self._url and rows:
            try:
                import psycopg
                with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn, conn.cursor() as cur:
                    cur.executemany("INSERT INTO feedback (created_at, build_id, direction, rating) VALUES (%s, %s, %s, %s)",
                                    [(created_at, build_id, d, r) for d, r in rows])
            except Exception:
                _log.exception("feedback write failed; kept in memory only")

    def stats(self) -> dict[str, dict]:
        if self._url:
            try:
                import psycopg
                with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
                    rows = conn.execute("SELECT direction, count(*), sum(rating), "
                                        "count(*) FILTER (WHERE rating >= %s) FROM feedback "
                                        "GROUP BY direction", (LIKED_RATING,)).fetchall()
                return {d: {"n": int(n), "sum": float(s), "liked": int(k)} for d, n, s, k in rows}
            except Exception:
                _log.exception("feedback read failed; using memory")
        out: dict[str, dict] = {}
        for _, direction, rating in self._mem:
            slot = out.setdefault(direction, {"n": 0, "sum": 0.0, "liked": 0})
            slot["n"] += 1
            slot["sum"] += rating
            slot["liked"] += rating >= LIKED_RATING
        return out

    def weights(self) -> dict[str, dict]:
        return {d: {"n": v["n"], "sum": v["sum"] + STYLE_LIKE_BOOST * v["liked"]}
                for d, v in self.stats().items()}


def make_build_store() -> BuildStore:
    return BuildStore(env("DATABASE_URL"))


def make_feedback_store() -> FeedbackStore:
    return FeedbackStore(env("DATABASE_URL"))


class TasteFileStore:
    """Local taste-ledger persistence: aggregated {key: [n, sum]} in one JSON file, rewritten atomically.
    Same add/add_many/stats contract as FeedbackStore; build ids and timestamps are not kept."""
    backend = "file"

    def __init__(self, path: str):
        import json
        self._path = path
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            self._agg = {k: [int(v[0]), float(v[1])] for k, v in data.items()
                         if isinstance(k, str) and isinstance(v, list) and len(v) == 2}
        except (OSError, ValueError, TypeError, IndexError):
            self._agg = {}

    def add(self, created_at: str, build_id: str, direction: str, rating: int) -> None:
        self.add_many(created_at, build_id, [(direction, rating)])

    def add_many(self, created_at: str, build_id: str, rows: list[tuple[str, int]]) -> None:
        import json
        import os
        for key, rating in rows:
            slot = self._agg.setdefault(key, [0, 0.0])
            slot[0] += 1
            slot[1] += rating
        try:
            tmp = f"{self._path}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self._agg, fh, separators=(",", ":"))
            os.replace(tmp, self._path)
        except OSError:
            _log.exception("taste ledger file write failed; kept in memory only")

    def stats(self) -> dict[str, dict]:
        return {k: {"n": n, "sum": s, "liked": 0} for k, (n, s) in self._agg.items()}


def make_taste_store():
    """Where the taste ledger persists: the feedback table when DATABASE_URL is set, a JSON file when
    TASTE_LEDGER_PATH is set, otherwise nowhere (process memory only)."""
    url = env("DATABASE_URL")
    if url:
        return FeedbackStore(url)
    path = env("TASTE_LEDGER_PATH")
    return TasteFileStore(path) if path else None
