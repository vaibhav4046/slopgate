"""Cache — Redis (redis-py) with graceful fallback to in-memory.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

NOTE ON THE CLIENT (verified 2 Dec 2026): the PyPI package named
``radish`` is NOT a Redis client — it is a Django/lettuce BDD test-tools
package (radish 0.1.10: "a set of common tools for testing django
projects with lettuce"). The standard Python Redis client is ``redis``
(redis-py, here 8.2.0). This module uses redis-py and nothing else.

Behaviour:
- ``REDIS_URL`` env (default ``redis://localhost:6379/0``). On start,
  ping with a 1s timeout; if Redis is unreachable, every operation
  falls back to a process-local dict with the same TTL semantics and
  the backend reports ``"memory"`` (degraded, still serving).
- A Redis failure mid-run (connection error on get/set) also falls
  back per-operation; nothing here raises to the caller.
- TTLs: verdicts 1h, evidence 30min, embeddings 24h, diagnoses 1h.

Postgres is the durable store when configured; the cache never
pretends to be durable — a verdict is always recomputable from the
pipeline, and the broker's in-memory report store is the demo store.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time

TTL_VERDICT = 3600       # 1h
TTL_EVIDENCE = 1800      # 30min
TTL_EMBEDDING = 86400    # 24h
TTL_DIAGNOSE = 3600      # 1h


def _hash(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]


class Cache:
    def __init__(self, redis_url: str | None = None):
        self.TTL_VERDICT = TTL_VERDICT
        self.TTL_EVIDENCE = TTL_EVIDENCE
        self.TTL_EMBEDDING = TTL_EMBEDDING
        self.TTL_DIAGNOSE = TTL_DIAGNOSE
        self.redis_url = redis_url or os.environ.get(
            "REDIS_URL", "redis://localhost:6379/0")
        self.backend = "memory"
        self._memory: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()
        self._client = None
        self._last_error: str | None = None
        try:
            import redis
            client = redis.Redis.from_url(
                self.redis_url, socket_connect_timeout=1.0,
                socket_timeout=2.0, decode_responses=True)
            client.ping()
            self._client = client
            self.backend = "redis"
        except Exception as exc:
            self._last_error = str(exc)

    # -- key helpers ------------------------------------------------------
    @staticmethod
    def verdict_key(report_text: str, repo_url: str, commit: str) -> str:
        return "slopgate:verdict:" + _hash(report_text, repo_url, commit)

    @staticmethod
    def evidence_key(repo_url: str, commit: str, claims_hash: str) -> str:
        return "slopgate:evidence:" + _hash(repo_url, commit, claims_hash)

    @staticmethod
    def embedding_key(text: str) -> str:
        return "slopgate:embedding:" + _hash(text)

    @staticmethod
    def diagnose_key(target: str) -> str:
        return "slopgate:diagnose:" + _hash(target)

    # -- core ops (never raise) -------------------------------------------
    def get_json(self, key: str):
        if self._client is not None:
            try:
                raw = self._client.get(key)
                if raw:
                    return json.loads(raw)
                return None
            except Exception as exc:
                self._last_error = str(exc)
                self._client = None
                self.backend = "memory"
        return self._memory_get(key)

    def set_json(self, key: str, value, ttl: int) -> bool:
        payload = json.dumps(value)
        if self._client is not None:
            try:
                self._client.setex(key, ttl, payload)
                return True
            except Exception as exc:
                self._last_error = str(exc)
                self._client = None
                self.backend = "memory"
        return self._memory_set(key, payload, ttl)

    def delete(self, key: str) -> None:
        try:
            if self._client is not None:
                self._client.delete(key)
        except Exception:
            self._client = None
            self.backend = "memory"
        with self._lock:
            self._memory.pop(key, None)

    def ping(self) -> tuple[bool, str]:
        """(ok, detail) — used by /health/ready."""
        if self._client is not None:
            try:
                self._client.ping()
                return True, f"redis ok ({self.redis_url})"
            except Exception as exc:
                self._client = None
                self.backend = "memory"
                self._last_error = str(exc)
                return False, f"redis down ({exc}); in-memory fallback active"
        return False, ("redis not connected "
                       f"({self._last_error or 'no server at ' + self.redis_url}); "
                       "in-memory fallback active")

    # -- in-memory fallback -------------------------------------------------
    def _memory_get(self, key: str):
        with self._lock:
            entry = self._memory.get(key)
            if not entry:
                return None
            expires, payload = entry
            if time.time() > expires:
                del self._memory[key]
                return None
            return json.loads(payload)

    def _memory_set(self, key: str, payload: str, ttl: int) -> bool:
        with self._lock:
            self._memory[key] = (time.time() + ttl, payload)
        return True
