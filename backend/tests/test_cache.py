"""Cache tests — redis-py client, in-memory fallback, TTLs."""
import os
import time

import pytest

from slopgate.cache import Cache


def test_radish_is_not_a_redis_client():
    """Regression test for the client choice: the PyPI package named
    `radish` (0.1.10) is a Django/lettuce BDD test-tools package, not a
    Redis client. This module must use redis-py (`redis`)."""
    import redis
    assert redis.__version__.startswith("8.")
    cache = Cache(redis_url="redis://localhost:6399/0")  # nothing there
    assert cache.backend == "memory"


def test_memory_fallback_serves_without_redis():
    cache = Cache(redis_url="redis://localhost:6399/0")
    assert cache.backend == "memory"
    assert cache.set_json("k1", {"a": 1}, ttl=60) is True
    assert cache.get_json("k1") == {"a": 1}


def test_memory_ttl_expires():
    cache = Cache(redis_url="redis://localhost:6399/0")
    cache.set_json("k2", {"a": 1}, ttl=1)
    time.sleep(1.2)
    assert cache.get_json("k2") is None


def test_delete():
    cache = Cache(redis_url="redis://localhost:6399/0")
    cache.set_json("k3", {"a": 1}, ttl=60)
    cache.delete("k3")
    assert cache.get_json("k3") is None


def test_ping_reports_degraded_without_redis():
    cache = Cache(redis_url="redis://localhost:6399/0")
    ok, detail = cache.ping()
    assert ok is False
    assert "in-memory fallback" in detail


def test_key_namespaces_distinct():
    c = Cache(redis_url="redis://localhost:6399/0")
    k1 = c.verdict_key("report", "repo", "c1")
    k2 = c.evidence_key("repo", "c1", "claims")
    k3 = c.diagnose_key("https://example.com")
    assert len({k1, k2, k3}) == 3
    assert k1.startswith("slopgate:verdict:")
    assert k2.startswith("slopgate:evidence:")
    assert k3.startswith("slopgate:diagnose:")


def test_ttls_are_sensible():
    c = Cache(redis_url="redis://localhost:6399/0")
    assert c.TTL_VERDICT == 3600
    assert c.TTL_EVIDENCE == 1800
    assert c.TTL_EMBEDDING == 86400


def test_redis_roundtrip_when_server_available():
    """Skipped when no Redis is running (the common dev case)."""
    cache = Cache(redis_url="redis://localhost:6379/0")
    if cache.backend != "redis":
        pytest.skip("no Redis server on localhost:6379")
    cache.set_json("slopgate:test", {"x": 1}, ttl=5)
    assert cache.get_json("slopgate:test") == {"x": 1}
    ok, _ = cache.ping()
    assert ok
