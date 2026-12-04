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
