"""Broker API tests — TestClient, no network, no API key."""
from pathlib import Path

from fastapi.testclient import TestClient

from app import app
from conftest import PY_BUGGY, PY_BUGGY_COMMIT

client = TestClient(app)

REAL_PY = """# Crash in divide() on zero divisor

In `py_buggy/calc.py`, the function `divide` crashes when called as
`divide(10, 0)`.

```python
from py_buggy.calc import divide
print(divide(10, 0))
```

Severity: high
"""

SLOPPY_HTML = ("<html><head><style>.hero { background: linear-gradient(135deg, "
               "#7c3aed, #a855f7); font-family: Inter; }</style></head><body>"
               "<section><span>✨ Introducing SlopAI 2.0</span>"
               "<h1>Unlock the power of AI</h1><p>Delve into the future — "
               "cutting-edge, seamless, revolutionary.</p>"
               "<button>Get Started</button><button>Learn More</button></section>"
               "<ul><li>✅ Fast</li><li>🚀 Powerful</li></ul>"
               "<p>★★★★★ \"Game changer!\" — Sarah</p>"
               "<p>Comment 'GUIDE' and I'll send you the list. Save this post.</p>"
               "<p>Join 10,000+ happy teams. 10x faster!</p>"
               "</body></html>")


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_health_live():
    r = client.get("/health/live")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_health_ready_reports_dependencies():
    r = client.get("/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["ready"] is True
    assert "redis" in body["dependencies"]
    assert "postgres" in body["dependencies"]
    assert "llm" in body["dependencies"]
    assert "evidence" in body["dependencies"]
    # No Redis running in this environment: must report degraded, not crash.
    assert body["dependencies"]["redis"]["status"] in ("ok", "degraded")


def create_report_confirmed():
    r = client.post("/api/v1/reports", json={
        "report_text": REAL_PY, "repo_url": str(PY_BUGGY),
        "commit": PY_BUGGY_COMMIT})
    assert r.status_code == 201
    body = r.json()
    assert body["verdict"] == "CONFIRMED"
    assert body["receipt"] is not None
    assert body["evidence"] is not None
    assert body["reproducer"]["reproduced"] is True
    return body["id"]


def test_create_report_confirmed():
    assert create_report_confirmed()


def test_create_report_with_local_repo_path():
    """The demo path: a local repo_path (seeded demo repo, no public
    remote) is checked against the checkout instead of cloning
    repo_url. repo_url stays the display identifier."""
    # A genuinely different bug from the one test_create_report_confirmed
    # already submitted — the shared broker dedup store would rightly
    # call a near-identical resubmission DUPLICATE.
    text = """# firstUpper() crashes on empty arrays

In `src/index.ts`, the function `firstUpper` throws when called with an
empty array.

```typescript
import { firstUpper } from "./repo/src/index.ts";
console.log(firstUpper([]));
```

Severity: high
"""
    from conftest import TS_BUGGY_COMMIT
    r = client.post("/api/v1/reports", json={
        "report_text": text,
        "repo_url": "github.com/slopgate-demo/ts-buggy",
        "commit": TS_BUGGY_COMMIT,
        "repo_path": "demo-repos/ts-buggy"})
    assert r.status_code == 201
    body = r.json()
    assert body["verdict"] == "CONFIRMED"
    assert body["repo_url"] == "github.com/slopgate-demo/ts-buggy"
    # the label, never the server's folder path
    assert body["evidence"]["repo_url"] == "github.com/slopgate-demo/ts-buggy"
    assert body["severity"] == "High"
    # The Python-only fixer drafts no patch for TypeScript.
    assert body["fix"]["patch"] is None


def test_list_includes_repo_and_severity():
    created = create_report_confirmed()
    r = client.get("/api/v1/reports")
    assert r.status_code == 200
    item = next(i for i in r.json() if i["id"] == created)
    assert item["repo_url"]
    assert item["commit"] == PY_BUGGY_COMMIT
    assert item["severity"] == "High"
    assert item["created_at"]


def test_list_and_get_report():
    created = create_report_confirmed()
    r = client.get("/api/v1/reports")
    assert r.status_code == 200
    assert any(item["id"] == created for item in r.json())
    r = client.get(f"/api/v1/reports/{created}")
    assert r.status_code == 200
    assert r.json()["id"] == created
    assert "fix" in r.json()


def test_get_missing_report_404():
    assert client.get("/api/v1/reports/does-not-exist").status_code == 404


def test_create_report_validation():
    assert client.post("/api/v1/reports",
                       json={"report_text": ""}).status_code == 422


def test_diagnose_html():
    r = client.post("/api/v1/diagnose", json={"html": SLOPPY_HTML})
    assert r.status_code == 200
    body = r.json()
    assert body["slop_score"] >= 25
    assert body["findings"]
    assert "corpus" in body
    assert "examples analysed" in body["corpus"]["summary"]


def test_diagnose_requires_input():
    assert client.post("/api/v1/diagnose", json={}).status_code == 400


def test_diagnose_empty_html_is_nothing_to_diagnose():
    # Judge probe D3 (re-run 2 Dec 2026): html="" used to 400 because
    # `not body.html` treated "" as missing. An empty page is a real
    # input — the engine answers 0 "nothing to diagnose" (C6) — so
    # the API must let it through. No input at all is still a 400.
    r = client.post("/api/v1/diagnose", json={"html": ""})
    assert r.status_code == 200
    assert r.json()["slop_score"] == 0
    assert r.json()["band"] == "nothing to diagnose"


def test_diagnose_patterns():
    r = client.get("/api/v1/diagnose/patterns")
    assert r.status_code == 200
    assert len(r.json()["signatures"]) >= 10
    assert "examples_analysed" in r.json()["metadata"]


def test_eval_endpoint_shape():
    r = client.get("/api/v1/eval")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("measured", "pending")
    assert body["labels_frozen"] is True
    assert "per_class" in body
    assert "failure_taxonomy" in body
    assert "misses" in body
    assert len(body["failure_taxonomy"]) >= 5
    if body["status"] == "measured":
        # Per-class numbers must be internally consistent.
        total = sum(v["total"] for v in body["per_class"].values())
        correct = sum(v["correct"] for v in body["per_class"].values())
        assert total >= 12
        assert 0 <= correct <= total
        assert body["seeded_total"]["total"] == 12
        assert set(body["per_class"]) >= {
            "real", "hallucinated", "duplicate", "unreproducible"}


def test_root():
    assert client.get("/").status_code == 200


# -- demo presets against the pre-seeded dedup store -------------------
# These run last in this file, after the Real-bug submissions above,
# so they also pass when the original was already submitted in this
# session. The fresh-backend case (Duplicate clicked before the
# original was ever submitted) is covered by the seeded-store tests
# in test_dedup.py / test_pipeline.py and by a live restart check.

DUP_PY = """# ZeroDivisionError in divide function

The `divide` function in `py_buggy/calc.py` crashes with ZeroDivisionError when the divisor is zero, e.g. `divide(10, 0)`.

```python
from py_buggy.calc import divide
print(divide(10, 0))
```

Severity: high
"""

HALLUCINATED_PY = """# Crash in verify_token_v2()

In `py_buggy/calc.py`, the function `verify_token_v2` crashes on any input.

```python
from py_buggy.calc import verify_token_v2
print(verify_token_v2("x"))
```

Severity: critical
"""


def test_duplicate_preset_returns_duplicate():
    """The Duplicate demo preset (reworded divide-by-zero report) must
    come back DUPLICATE with a similarity score and a link to the
    seeded original (fixture id ``real-py-divide``), whose verdict is
    CONFIRMED — the exact API call the UI makes (repo_path
    demo-repos/py-buggy)."""
    r = client.post("/api/v1/reports", json={
        "report_text": DUP_PY,
        "repo_url": "github.com/slopgate-demo/py-buggy",
        "commit": PY_BUGGY_COMMIT,
        "repo_path": "demo-repos/py-buggy"})
    assert r.status_code == 201
    body = r.json()
    assert body["verdict"] == "DUPLICATE"
    assert body["duplicates"]
    assert any(d["report_id"] == "real-py-divide"
               and d["similarity"] >= 0.55
               and d["verdict"] == "CONFIRMED"
               for d in body["duplicates"])


def test_hallucinated_preset_returns_hallucinated():
    """The Hallucinated demo preset must still be HALLUCINATED, never
    DUPLICATE, even though the dedup store is now pre-seeded."""
    r = client.post("/api/v1/reports", json={
        "report_text": HALLUCINATED_PY,
        "repo_url": "github.com/slopgate-demo/py-buggy",
        "commit": PY_BUGGY_COMMIT,
        "repo_path": "demo-repos/py-buggy"})
    assert r.status_code == 201
    body = r.json()
    assert body["verdict"] == "HALLUCINATED"
    assert body["duplicates"] == []
