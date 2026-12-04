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


def test_resubmission_keeps_one_row_and_synced_original_catches_reword(monkeypatch):
    """Serverless: each instance has its own memory. Ids are content hashes and
    confirmed rows are synced from the shared queue before judging."""
    import app as broker
    from slopgate.dedup import DedupAgent

    assert broker._content_id("a", "r", None) == broker._content_id("a", "r", "")
    assert broker._content_id("a", "r", None) != broker._content_id("b", "r", None)

    original = "# Crash in parse()\n\nIn `lib/p.py` the function `parse` crashes on empty input.\n\n```python\nparse('')\n```"
    reword = "# parse fails on empty string\n\nCalling `parse` from `lib/p.py` with an empty input crashes.\n\n```python\nparse('')\n```"
    shared = MemoryStore()
    shared.backend = "postgres"  # behave like the shared queue
    shared.put({"id": "legacy-random-1", "created_at": "2026-12-04T10:00", "verdict": "CONFIRMED",
                "title": "Crash in parse()", "report_text": original, "repo_url": "github.com/x/y", "commit": None})
    shared.put({"id": "legacy-random-2", "created_at": "2026-12-04T11:00", "verdict": "CONFIRMED",
                "title": "Crash in parse()", "report_text": original, "repo_url": "github.com/x/y", "commit": None})
    fresh = DedupAgent()  # a new instance that never saw the original
    monkeypatch.setattr(broker, "_store", shared)
    monkeypatch.setattr(broker, "_dedup", fresh)
    monkeypatch.setattr(broker, "_synced_ids", set())

    assert len(broker.list_reports()) == 1  # identical legacy rows collapse
    broker._sync_dedup()
    assert fresh.count() == 1
    cid = broker._content_id(original, "github.com/x/y", None)
    assert fresh.find_duplicates("Crash in parse()", original, exclude_id=cid, poc="parse('')") == []
    hits = fresh.find_duplicates("parse fails on empty string", reword, exclude_id="other", poc="parse('')")
    assert hits and hits[0].report_id == cid
