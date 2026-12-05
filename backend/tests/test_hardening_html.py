"""S1: untrusted HTML must not be a CPU DoS (linear-time scans, size cap, rate limit)."""
import time

import pytest
from fastapi.testclient import TestClient

import app as appmod
from slopgate.guard import RateLimiter
from slopgate.rebuild import rebuild_html
from slopgate.slop import _visible_text, detect_markers, diagnose_html, remediate_html

client = TestClient(appmod.app)
BUDGET_SECONDS = 3.0
SIZE = 300_000


def _timed(fn, html):
    start = time.perf_counter()
    fn(html)
    return time.perf_counter() - start


def test_unclosed_anchor_tags_diagnose_and_rebuild_in_linear_time():
    html = "<a " * 100_000
    assert _timed(diagnose_html, html) < BUDGET_SECONDS
    assert _timed(rebuild_html, html) < BUDGET_SECONDS
    assert _timed(remediate_html, html) < BUDGET_SECONDS


@pytest.mark.parametrize("unit", [
    "<script ", "<script>", "<style>", "<style ", "<h1 ", "<h2 ", "<", "grid ", "font-family ",
    "linear-gradient(", "1", "1,", "<img ", "<a href="])
def test_pathological_page_shapes_stay_fast(unit):
    html = unit * (SIZE // len(unit))
    assert _timed(diagnose_html, html) < BUDGET_SECONDS


def test_tag_dense_page_rebuilds_within_budget():
    assert _timed(rebuild_html, "<p>x" * (SIZE // 4)) < BUDGET_SECONDS


def test_bounded_scans_still_read_normal_pages():
    html = ("<html><head><style>body{font-family: Inter}</style><script>var a=1</script></head>"
            "<body><h1 class='x'>AI-powered <b>notes</b></h1><h2>Note Maker</h2>"
            "<p>Hello &amp; welcome</p></body></html>")
    text = _visible_text(html)
    assert "Hello & welcome" in text and "var a" not in text and "font-family" not in text
    assert "<" not in text
    assert "ai-powered-headline" in detect_markers(html)
    # An unclosed <script> is not swallowed to the end of the page.
    assert "visible" in _visible_text("<script>oops <p>visible</p>")


# ---- API: size cap + rate limit on the html paths ---------------------------------

def _public(monkeypatch, limit=1000):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(appmod, "_limiter", RateLimiter(limit))


@pytest.mark.parametrize("path", ["/api/v1/diagnose", "/api/v1/remediate", "/api/v1/rebuild"])
def test_public_html_over_300kb_is_413_json(monkeypatch, path):
    _public(monkeypatch)
    r = client.post(path, json={"html": "x" * (appmod.PUBLIC_HTML_MAX_CHARS + 1)})
    assert r.status_code == 413
    assert "300000" in r.json()["detail"]


def test_public_html_at_the_cap_is_accepted(monkeypatch):
    _public(monkeypatch)
    r = client.post("/api/v1/diagnose", json={"html": "<p>" + "a " * 100 + "</p>"})
    assert r.status_code == 200


def test_local_mode_has_no_html_cap(monkeypatch):
    monkeypatch.delenv("SLOPGATE_PUBLIC", raising=False)
    r = client.post("/api/v1/remediate", json={"html": "<p>x</p>" + " " * (appmod.PUBLIC_HTML_MAX_CHARS + 1)})
    assert r.status_code == 200


@pytest.mark.parametrize("path", ["/api/v1/diagnose", "/api/v1/remediate", "/api/v1/rebuild"])
def test_public_html_paths_share_the_per_ip_rate_limit(monkeypatch, path):
    _public(monkeypatch, limit=2)
    hdr = {"x-real-ip": "203.0.113.7"}
    codes = [client.post(path, json={"html": f"<p>page {path} {i}</p>"}, headers=hdr).status_code
             for i in range(3)]
    assert codes == [200, 200, 429]
    other = client.post(path, json={"html": "<p>other</p>"}, headers={"x-real-ip": "203.0.113.8"})
    assert other.status_code == 200
