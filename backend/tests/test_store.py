"""Report store: memory always; Postgres when SLOPGATE_TEST_DATABASE_URL is set
(a throwaway database: never point it at the live queue)."""
import uuid

import pytest

from slopgate.config import env
from slopgate.store import MemoryStore, PostgresStore


def _item(created_at: str) -> dict:
    return {"id": "test-" + uuid.uuid4().hex[:12], "created_at": created_at, "verdict": "CONFIRMED"}


def test_memory_store_orders_newest_first_and_caps():
    store = MemoryStore(max_items=2)
    a, b, c = _item("2026-01-01"), _item("2026-01-03"), _item("2026-01-02")
    for x in (a, b, c):
        store.put(x)
    assert [x["id"] for x in store.list()] == [b["id"], c["id"]]
    assert store.get(a["id"]) is None


def test_postgres_store_survives_new_instance():
    url = env("TEST_DATABASE_URL")
    if not url:
        pytest.skip("needs SLOPGATE_TEST_DATABASE_URL")
    item = _item("2099-01-01T00:00:00")
    PostgresStore(url).put(item)
    fresh = PostgresStore(url)  # another "instance": empty memory
    try:
        assert fresh.get(item["id"]) == item
        assert fresh.list()[0]["id"] == item["id"]
    finally:
        with fresh._conn() as conn:
            conn.execute("DELETE FROM reports WHERE id = %s", (item["id"],))


def test_postgres_store_falls_back_to_memory_when_db_down():
    store = PostgresStore("postgresql://nobody@127.0.0.1:1/none?connect_timeout=1")
    item = _item("2026-01-01")
    store.put(item)
    assert store.get(item["id"]) == item
    assert store.list() == [item]
