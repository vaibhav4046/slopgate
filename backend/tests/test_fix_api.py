"""Hosted fix flow: POST /api/v1/fix, /p/{id}, feedback, learning, and the public-host guards.

The design engine is replaced by a fake that records how it was called, so these tests pin the
contract of app.py <-> rebuild_html (keyword arguments, weights built from feedback) and run
without the engine, the network or a database."""
import inspect
import sys
import types

import pytest
from fastapi.testclient import TestClient

import app as broker
from slopgate.guard import RateLimiter
from slopgate.rebuild import rebuild_html as real_rebuild_html
from slopgate.store import MAX_BUILD_HTML_CHARS, BuildStore, FeedbackStore

PAGE = "<!doctype html><html><body><h1>Ledgerly matches bank lines to invoices</h1></body></html>"
REBUILT = "<!doctype html><html><head><title>Ledgerly</title></head><body><h1>Ledgerly</h1></body></html>"
HEADERS_WANTED = {
    "x-content-type-options": "nosniff", "referrer-policy": "no-referrer",
    "x-robots-tag": "noindex", "cache-control": "public, max-age=300"}


def fake_result(direction="swiss", variation=0):
    return {
        "name": "Ledgerly", "layout": "split", "html": REBUILT, "assets": {"logo.svg": "<svg/>"},
        "direction": {"key": direction, "label": "Swiss grid", "mood": "calm and exact"},
        "style_params": {"art_seed": 7, "hue": 210, "type_pair": "grotesk+serif"},
        "kept": {}, "fixed": ["lang set"], "variation": variation,
        "removed": [{"text": "Trusted by 10,000+ teams", "reason": "unsourced number"}],
        "needs_human": ["No product screenshot: add one real screenshot."],
        "before": {"slop_score": 61, "markers": ["trust"]}, "after": {"slop_score": 3, "markers": []},
        "design": {"before": {"score": 40, "failed": [
            {"id": f"d{i}", "message": f"check {i}", "fix": f"do {i}"} for i in range(8)]},
            "after": {"score": 92, "failed": []}, "rules_total": 25},
    }


@pytest.fixture()
def api(monkeypatch):
    calls = []

    def fake(html, source_url=None, *, direction_key=None, variation=0, weights=None, style_params=None):
        calls.append({"html": html, "source_url": source_url, "direction_key": direction_key,
                      "variation": variation, "weights": weights, "style_params": style_params})
        return fake_result(direction=direction_key or "swiss", variation=variation)

    monkeypatch.setattr(broker, "rebuild_html", fake)
    monkeypatch.setattr(broker, "_builds", BuildStore())
    monkeypatch.setattr(broker, "_feedback", FeedbackStore())
    monkeypatch.setattr(broker, "_limiter", RateLimiter(100))
    monkeypatch.delenv("SLOPGATE_PUBLIC", raising=False)
    monkeypatch.delenv("SLOPGATE_PUBLIC_URL", raising=False)
    client = TestClient(broker.app)
    client.calls = calls
    return client


def fix(api, **body):
    return api.post("/api/v1/fix", json={"html": PAGE, **body})


# ---------------------------------------------------------------- fix

def test_fix_html_returns_summary_without_html(api):
    r = fix(api)
    assert r.status_code == 200
    out = r.json()
    assert len(out["id"]) == 12 and int(out["id"], 16) >= 0
    assert out["preview_url"] == f"http://testserver/p/{out['id']}"
    assert out["name"] == "Ledgerly" and out["variation"] == 0
    assert out["direction"] == {"key": "swiss", "label": "Swiss grid", "mood": "calm and exact"}
    assert out["before"]["slop_score"] == 61 and out["before"]["design_score"] == 40
    assert [f["id"] for f in out["before"]["failed"]] == ["d0", "d1", "d2", "d3", "d4"]  # top 5
    assert out["before"]["failed"][0] == {"id": "d0", "message": "check 0", "fix": "do 0"}
    assert out["after"]["slop_score"] == 3 and out["after"]["design_score"] == 92
    assert out["removed"][0]["reason"] == "unsourced number"
    assert out["needs_human"] and out["fixed"] == ["lang set"]
    assert "html" not in out and "assets" not in out


def test_fix_reports_the_trained_taste_score_for_both_pages(api):
    out = fix(api).json()
    for side in ("before", "after"):
        t = out[side]["taste"]
        assert 0 <= t["score"] <= 100 and isinstance(t["in_domain"], bool)
        assert len(t["top_reasons"]) <= 3 and all("feature" in r for r in t["top_reasons"])
    assert out["before"]["taste"]["in_domain"] is False  # one-line page: model never saw such pages


def test_taste_line_says_n_a_when_the_original_is_out_of_domain():
    from slopgate import builds
    line = builds._taste_line({"score": 3, "in_domain": False}, {"score": 80, "in_domain": True})
    assert line.startswith("Taste model: n/a") and "-> 80 (" in line
    assert "-> n/a" in builds._taste_line(None, {"score": 50, "in_domain": False})
    assert builds._taste_line(None, None) is None


def test_taste_of_returns_none_when_the_model_cannot_load(monkeypatch):
    from slopgate import builds

    def broken(html):
        raise FileNotFoundError("model.json")
    monkeypatch.setattr(builds, "taste_score", broken)
    assert builds.taste_of("<p>x</p>") is None


def test_include_html_adds_the_page(api):
    assert fix(api).json().get("html") is None
    assert api.post("/api/v1/fix?include=html", json={"html": PAGE}).json()["html"] == REBUILT


def test_preview_url_uses_public_url_env(api, monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC_URL", "https://example.test/")
    out = fix(api).json()
    assert out["preview_url"] == f"https://example.test/p/{out['id']}"


def test_public_host_uses_default_url_not_the_host_header(api, monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    out = api.post("/api/v1/fix", json={"html": PAGE}, headers={"host": "evil.example"}).json()
    assert out["preview_url"] == f"https://slopgate-api.vercel.app/p/{out['id']}"


def test_variation_and_source_are_passed_to_the_engine(api):
    fix(api, variation=3)
    call = api.calls[-1]
    assert call["html"] == PAGE and call["variation"] == 3
    assert call["source_url"] is None and call["direction_key"] is None


def test_variation_bounds(api):
    assert fix(api, variation=-1).status_code == 422
    assert fix(api, variation=51).status_code == 422
    assert fix(api, variation="x").status_code == 422


def test_url_input_goes_through_fetch(api, monkeypatch):
    monkeypatch.setattr(broker, "_fetch", lambda url: ("<h1>fetched</h1>", "https://site.test/"))
    assert api.post("/api/v1/fix", json={"url": "https://site.test/"}).status_code == 200
    assert api.calls[-1]["html"] == "<h1>fetched</h1>" and api.calls[-1]["source_url"] == "https://site.test/"


def test_missing_input_is_400_and_engine_not_called(api):
    assert api.post("/api/v1/fix", json={}).status_code == 400
    assert api.post("/api/v1/fix", json={"html": ""}).status_code == 400
    assert api.calls == []


def test_rebuild_endpoint_is_unchanged(api):
    r = api.post("/api/v1/rebuild", json={"html": PAGE})
    assert r.status_code == 200 and r.json()["html"] == REBUILT
    assert api.calls[-1]["variation"] == 0 and api.calls[-1]["weights"] is None


def test_oversized_rebuilt_page_is_refused_not_stored(api, monkeypatch):
    def huge(*a, **k):
        return {**fake_result(), "html": "x" * (MAX_BUILD_HTML_CHARS + 1)}
    monkeypatch.setattr(broker, "rebuild_html", huge)
    assert fix(api).status_code == 413


# ---------------------------------------------------------------- hosted page

def test_preview_serves_stored_html_with_security_headers(api):
    out = fix(api).json()
    r = api.get(f"/p/{out['id']}")
    assert r.status_code == 200 and r.text == REBUILT
    assert r.headers["content-type"].startswith("text/html")
    for k, v in HEADERS_WANTED.items():
        assert r.headers[k] == v
    csp = r.headers["content-security-policy"]
    assert csp.startswith("default-src 'none'") and "frame-ancestors *" in csp
    assert "script-src" not in csp and "'unsafe-inline' https://fonts.googleapis.com" in csp
    assert "content-disposition" not in r.headers


def test_download_is_an_attachment(api):
    out = fix(api).json()
    r = api.get(f"/p/{out['id']}/download")
    assert r.status_code == 200 and r.text == REBUILT
    assert r.headers["content-disposition"] == 'attachment; filename="ledgerly.html"'
    assert r.headers["x-content-type-options"] == "nosniff"


def test_build_summary_endpoint(api):
    out = fix(api).json()
    assert api.get(f"/api/v1/builds/{out['id']}").json() == out


@pytest.mark.parametrize("path", ["/p/aaaaaaaaaaaa", "/p/not-hex-at-all", "/p/aaaaaaaaaaaa/download",
                                  "/api/v1/builds/aaaaaaaaaaaa", "/api/v1/builds/..%2F..%2Fetc"])
def test_unknown_or_malformed_build_is_404(api, path):
    assert api.get(path).status_code == 404


# ---------------------------------------------------------------- feedback + learning

def rate(api, build_id, rating):
    return api.post("/api/v1/feedback", json={"build_id": build_id, "rating": rating})


@pytest.mark.parametrize("rating", [0, 6, -1, 4.5, "4", True, None])
def test_rating_must_be_an_int_from_1_to_5(api, rating):
    build_id = fix(api).json()["id"]
    assert rate(api, build_id, rating).status_code == 422
    assert api.get("/api/v1/learning").json()["total"] == 0


def test_feedback_shape_is_validated(api):
    assert api.post("/api/v1/feedback", json={"rating": 3}).status_code == 422
    assert api.post("/api/v1/feedback", json={"build_id": "", "rating": 3}).status_code == 422
    assert api.post("/api/v1/feedback", json={"build_id": "a" * 65, "rating": 3}).status_code == 422


def test_feedback_for_unknown_build_is_404_and_not_stored(api):
    assert rate(api, "aaaaaaaaaaaa", 5).status_code == 404
    assert rate(api, "x'; DROP TABLE feedback;--", 5).status_code == 404
    assert api.get("/api/v1/learning").json()["total"] == 0


@pytest.mark.parametrize("rating", [1, 5])
def test_feedback_bounds_accepted_and_direction_taken_from_the_build(api, rating):
    build_id = fix(api).json()["id"]
    r = rate(api, build_id, rating)
    assert r.status_code == 201
    assert r.json() == {"stored": True, "build_id": build_id, "direction": "swiss", "rating": rating}


def test_direction_in_the_request_body_is_ignored(api):
    build_id = fix(api).json()["id"]
    api.post("/api/v1/feedback", json={"build_id": build_id, "rating": 4, "direction": "forged"})
    assert list(api.get("/api/v1/learning").json()["directions"]) == ["swiss"]


def test_learning_aggregates_per_direction(api, monkeypatch):
    swiss = fix(api).json()["id"]
    monkeypatch.setattr(broker, "rebuild_html", lambda *a, **k: fake_result(direction="brutal"))
    brutal = fix(api).json()["id"]
    for b, r in [(swiss, 5), (swiss, 4), (brutal, 2)]:
        assert rate(api, b, r).status_code == 201
    out = api.get("/api/v1/learning").json()
    assert out["directions"] == {"brutal": {"n": 1, "mean": 2.0}, "swiss": {"n": 2, "mean": 4.5}}
    assert out["total"] == 3
    assert "weights" in out["algorithm"] and "not a retrained model" in out["algorithm"]


def test_learning_empty_before_any_rating(api):
    out = api.get("/api/v1/learning").json()
    assert out["directions"] == {} and out["total"] == 0 and out["algorithm"]


def test_feedback_weights_are_passed_to_the_engine(api, monkeypatch):
    fix(api)
    assert api.calls[-1]["weights"] is None  # nothing rated yet
    first = fix(api).json()["id"]
    rate(api, first, 5)
    rate(api, first, 4)
    fix(api, variation=1)
    # ratings 5 and 4: sum 9, both liked, so a 0.25 boost each on top; n is untouched
    assert api.calls[-1]["weights"] == {"swiss": {"n": 2, "sum": 9.5}}
    assert api.get("/api/v1/learning").json()["directions"]["swiss"] == {"n": 2, "mean": 4.5}  # raw, no boost
    assert api.calls[-1]["variation"] == 1


# ---------------------------------------------------------------- public-host guards

def test_public_host_refuses_private_url_before_any_rebuild(api, monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    for url in ("http://127.0.0.1:8000/", "http://169.254.169.254/latest/meta-data/", "http://localhost/"):
        r = api.post("/api/v1/fix", json={"url": url})
        assert r.status_code == 400 and "non-public" in r.json()["detail"]
    assert api.calls == []


def test_public_host_html_size_limit(api, monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    r = api.post("/api/v1/fix", json={"html": "a" * (broker.PUBLIC_HTML_MAX_CHARS + 1)})
    assert r.status_code == 413 and api.calls == []


def test_rate_limit_applies_to_fix_and_feedback(api, monkeypatch):
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(broker, "_limiter", RateLimiter(2))
    build_id = fix(api).json()["id"]          # 1
    assert rate(api, build_id, 5).status_code == 201  # 2
    assert fix(api).status_code == 429
    assert rate(api, build_id, 5).status_code == 429
    assert len(api.calls) == 1


def test_rate_limit_not_applied_off_public_host(api, monkeypatch):
    monkeypatch.setattr(broker, "_limiter", RateLimiter(1))
    assert all(fix(api).status_code == 200 for _ in range(3))


# ---------------------------------------------------------------- style memory

def test_every_fix_returns_a_style_code_and_stores_the_params(api):
    out = fix(api).json()
    assert len(out["style"]) == 8 and int(out["style"], 16) >= 0
    assert broker._builds.style(out["style"]) == {
        "direction_key": "swiss", "variation": 0,
        "style_params": {"art_seed": 7, "hue": 210, "type_pair": "grotesk+serif"}, "mode": "new"}
    assert api.get(f"/api/v1/builds/{out['id']}").json()["style"] == out["style"]
    assert fix(api).json()["style"] != out["style"]  # new look, new code


def test_style_without_engine_params_falls_back_to_direction_and_variation(api, monkeypatch):
    monkeypatch.setattr(broker, "rebuild_html", lambda *a, **k: {
        k_: v for k_, v in fake_result(variation=2).items() if k_ != "style_params"})
    out = fix(api, variation=2).json()
    assert broker._builds.style(out["style"]) == {"direction_key": "swiss", "variation": 2, "style_params": {},
                                                  "mode": "new"}


def test_style_code_is_reused_and_pins_direction_variation_and_params(api, monkeypatch):
    first = fix(api, variation=2).json()
    again = api.post("/api/v1/fix", json={"html": PAGE + "<p>other site</p>", "style": first["style"],
                                          "variation": 9}).json()
    call = api.calls[-1]
    assert again["style"] == first["style"] and again["id"] != first["id"]
    assert call["direction_key"] == "swiss" and call["variation"] == 2  # the style wins over variation=9
    assert call["style_params"] == {"art_seed": 7, "hue": 210, "type_pair": "grotesk+serif"}
    assert again["variation"] == 2


def test_new_fix_without_style_passes_no_style_params(api):
    fix(api)
    assert api.calls[-1]["style_params"] is None


def test_style_works_with_an_engine_that_does_not_take_style_params_yet(api, monkeypatch):
    seen = {}

    def old_engine(html, source_url=None, *, direction_key=None, variation=0, weights=None):
        seen.update(direction_key=direction_key, variation=variation)
        return fake_result(direction=direction_key or "swiss", variation=variation)

    first = fix(api, variation=1).json()
    monkeypatch.setattr(broker, "rebuild_html", old_engine)
    assert fix(api, style=first["style"]).status_code == 200  # no TypeError
    assert seen == {"direction_key": "swiss", "variation": 1}


def test_unknown_or_malformed_style_is_refused_before_the_engine(api):
    before = len(api.calls)
    assert fix(api, style="deadbeef").status_code == 404
    for bad in ("DEADBEEF", "dead", "deadbeef0", "../etc/pw", "xxxxxxxx"):
        assert fix(api, style=bad).status_code == 422
    assert len(api.calls) == before


def test_style_survives_a_dead_database_through_memory():
    store = BuildStore("postgresql://nobody@127.0.0.1:1/none")
    store.put({"id": "c" * 12, "created_at": "t", "html": "<p>", "style": "abcd1234",
               "direction_key": "brutal", "variation": 3, "style_params": {"hue": 12}})
    assert store.style("abcd1234") == {"direction_key": "brutal", "variation": 3, "style_params": {"hue": 12},
                                       "mode": None}  # a build stored before modes existed
    assert store.style("00000000") is None


# ---------------------------------------------------------------- the "before" page

HOSTILE = ("<!doctype html><html><head><base href='https://evil.test/'>"
           "<meta http-equiv='Refresh' content='0;url=https://evil.test/'><title>Old</title></head>"
           "<body onload='steal()'><h1 onclick='x()'>Hello</h1><script>alert(1)</script>"
           "<a href='javascript:alert(2)' title='t'>go</a><img src='a.png' onerror='bad()'>"
           "<iframe srcdoc='<script>1</script>'></iframe><p>Trusted by 10,000+ teams</p></body></html>")


def test_pasted_html_is_kept_defanged_and_served_with_script_src_none(api):
    out = fix(api, html=HOSTILE).json()
    assert out["before_url"] == f"http://testserver/p/{out['id']}/before" and out["source_url"] is None
    r = api.get(f"/p/{out['id']}/before")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    low = r.text.lower()
    for gone in ("<script", "alert(", "<base", "refresh", "onload", "onclick", "onerror", "javascript:",
                 "srcdoc", "evil.test"):
        assert gone not in low, gone
    assert "Trusted by 10,000+ teams" in r.text and "<h1>Hello</h1>" in r.text and 'title="t"' in r.text
    csp = r.headers["content-security-policy"]
    assert csp.startswith("default-src 'none'; script-src 'none';")
    assert "frame-ancestors *" in csp and "base-uri 'none'" in csp and "form-action 'none'" in csp
    for k, v in HEADERS_WANTED.items():
        assert r.headers[k] == v
    # the hosted page itself keeps the original policy (no explicit script-src)
    assert "script-src" not in api.get(f"/p/{out['id']}").headers["content-security-policy"]


def test_url_input_has_no_before_page_but_a_hint_to_open_the_original(api, monkeypatch):
    monkeypatch.setattr(broker, "_fetch", lambda url: ("<h1>fetched</h1>", "https://site.test/final"))
    out = api.post("/api/v1/fix", json={"url": "https://site.test/"}).json()
    assert out["before_url"] is None and out["source_url"] == "https://site.test/"
    r = api.get(f"/p/{out['id']}/before")
    assert r.status_code == 404 and r.json()["open"] == "https://site.test/"
    assert api.get(f"/api/v1/builds/{out['id']}").json()["source_url"] == "https://site.test/"


def test_oversized_pasted_page_is_not_kept(api):
    out = fix(api, html="<p>" + "a" * (MAX_BUILD_HTML_CHARS + 10) + "</p>").json()
    assert out["before_url"] is None
    r = api.get(f"/p/{out['id']}/before")
    assert r.status_code == 404 and "open" not in r.json()
    assert api.get(f"/p/{out['id']}").status_code == 200  # the rebuilt page is unaffected


def test_before_for_unknown_build_is_404(api):
    assert api.get("/p/aaaaaaaaaaaa/before").status_code == 404
    assert api.get("/p/zzz/before").status_code == 404


def test_defang_html_keeps_text_and_entities():
    from slopgate.builds import defang_html
    out = defang_html("<p class=a>fish &amp; chips &#169; <b>bold</b><br></p><style>p>a{c:d}</style>")
    assert out == '<p class="a">fish &amp; chips &#169; <b>bold</b><br></p><style>p>a{c:d}</style>'
    assert defang_html("<script>never closed <p>swallowed") == ""


# ---------------------------------------------------------------- humanize

def install_humanize(monkeypatch, fn):
    mod = types.ModuleType("slopgate.humanize")
    mod.humanize = fn
    monkeypatch.setitem(sys.modules, "slopgate.humanize", mod)


def remove_humanize(monkeypatch):
    monkeypatch.setitem(sys.modules, "slopgate.humanize", None)  # makes the import fail like a missing file


RESULT = {"text": "We help you pay bills.", "changes": ["Replaced 'leverage' with 'use'"],
          "readability": {"before": 18.2, "after": 7.1}}


def test_humanize_returns_the_module_result(api, monkeypatch):
    seen = []
    install_humanize(monkeypatch, lambda text: seen.append(text) or RESULT)
    r = api.post("/api/v1/humanize", json={"text": "We leverage synergies to pay bills."})
    assert r.status_code == 200 and r.json() == RESULT
    assert seen == ["We leverage synergies to pay bills."]


def test_humanize_wraps_a_plain_string_result(api, monkeypatch):
    install_humanize(monkeypatch, lambda text: "plain")
    assert api.post("/api/v1/humanize", json={"text": "x"}).json() == {"text": "plain"}


def test_humanize_is_404_when_the_module_is_missing(api, monkeypatch):
    remove_humanize(monkeypatch)
    r = api.post("/api/v1/humanize", json={"text": "x"})
    assert r.status_code == 404 and "not available" in r.json()["detail"]


def test_humanize_validates_text(api, monkeypatch):
    install_humanize(monkeypatch, lambda text: RESULT)
    assert api.post("/api/v1/humanize", json={}).status_code == 422
    assert api.post("/api/v1/humanize", json={"text": ""}).status_code == 422
    assert api.post("/api/v1/humanize", json={"text": "x" * 20_001}).status_code == 422
    assert api.post("/api/v1/humanize", json={"text": "   \n "}).status_code == 400
    assert api.post("/api/v1/humanize", json={"text": "x" * 20_000}).status_code == 200


def test_humanize_is_rate_limited_on_the_public_host(api, monkeypatch):
    install_humanize(monkeypatch, lambda text: RESULT)
    monkeypatch.setenv("SLOPGATE_PUBLIC", "1")
    monkeypatch.setattr(broker, "_limiter", RateLimiter(1))
    assert api.post("/api/v1/humanize", json={"text": "x"}).status_code == 200
    assert api.post("/api/v1/humanize", json={"text": "x"}).status_code == 429


# ---------------------------------------------------------------- stores

def test_build_store_caps_and_refuses_oversize():
    store = BuildStore()
    assert store.put({"id": "a", "html": "x" * (MAX_BUILD_HTML_CHARS + 1)}) is False
    assert store.get("a") is None
    for i in range(205):
        assert store.put({"id": f"{i:012x}", "html": "<p>"}) is True
    assert store.get(f"{0:012x}") is None and store.get(f"{204:012x}") is not None


def test_stores_never_raise_when_postgres_is_down():
    dead = "postgresql://nobody@127.0.0.1:1/none"
    builds, fb = BuildStore(dead), FeedbackStore(dead)
    assert builds.put({"id": "b" * 12, "created_at": "t", "html": "<p>"}) is True
    assert builds.get("b" * 12)["html"] == "<p>"  # served from memory
    fb.add("t", "b" * 12, "swiss", 4)
    assert fb.stats() == {"swiss": {"n": 1, "sum": 4.0, "liked": 1}}
    assert fb.weights() == {"swiss": {"n": 1, "sum": 4.25}}
    assert builds.backend == fb.backend == "postgres"


# ---------------------------------------------------------------- real engine (once it takes the new arguments)

@pytest.mark.skipif("variation" not in inspect.signature(real_rebuild_html).parameters,
                    reason="design engine with direction_key/variation/weights has not landed")
def test_real_engine_round_trip(monkeypatch):
    monkeypatch.setattr(broker, "rebuild_html", real_rebuild_html)
    monkeypatch.setattr(broker, "_builds", BuildStore())
    monkeypatch.setattr(broker, "_feedback", FeedbackStore())
    client = TestClient(broker.app)
    out = client.post("/api/v1/fix", json={"html": PAGE}).json()
    assert out["direction"]["key"] and out["before"]["design_score"] is not None
    page = client.get(f"/p/{out['id']}")
    assert page.status_code == 200 and "<h1" in page.text


def test_writing_text_shows_flesch_and_flags():
    from slopgate import builds
    out = builds.writing_text({
        "text": "TallyUp helps housemates split rent.", "changes": [],
        "readability": {"before": {"flesch": 34.9, "words": 43}, "after": {"flesch": 59.4, "words": 37}},
        "flags": [{"text": "got you covered", "note": "stock closer"}]})
    assert "Reading ease (Flesch, higher is easier): 34.9 -> 59.4." in out
    assert '- "got you covered": stock closer' in out


# ---------------------------------------------------------------- mode: keep (restyle) vs new (rebuild)

STYLED = ("<!doctype html><html><head><style>" + "body{color:#222;background:#fff}" * 60 +
          "</style></head><body><h1>Ledgerly matches bank lines to invoices</h1></body></html>")


@pytest.fixture()
def restyle_calls(monkeypatch):
    calls = []

    def fake(html, source_url=None, *, direction_key=None, variation=0, weights=None, style_params=None):
        calls.append({"html": html, "direction_key": direction_key, "variation": variation})
        return {**fake_result(direction=direction_key or "own", variation=variation), "mode": "restyle"}

    monkeypatch.setattr(broker, "restyle_html", fake)
    return calls


def test_styled_page_is_restyled_and_bare_page_is_rebuilt(api, restyle_calls):
    styled = api.post("/api/v1/fix", json={"html": STYLED}).json()
    assert styled["mode"] == "keep" and len(restyle_calls) == 1 and not api.calls
    assert fix(api).json()["mode"] == "new" and len(api.calls) == 1 and len(restyle_calls) == 1


def test_mode_can_be_forced_either_way(api, restyle_calls):
    assert api.post("/api/v1/fix", json={"html": STYLED, "mode": "new"}).json()["mode"] == "new"
    assert api.post("/api/v1/fix", json={"html": PAGE, "mode": "keep"}).json()["mode"] == "keep"
    assert len(api.calls) == 1 and len(restyle_calls) == 1
    assert api.post("/api/v1/fix", json={"html": PAGE, "mode": "fancy"}).status_code == 422


def test_style_code_pins_the_mode(api, restyle_calls):
    first = api.post("/api/v1/fix", json={"html": STYLED}).json()
    again = fix(api, style=first["style"]).json()  # bare page, but the style code was made by restyle
    assert again["mode"] == "keep" and len(restyle_calls) == 2 and not api.calls


def test_fix_text_says_whether_the_layout_was_kept():
    from slopgate import builds
    s = builds.summarize(fake_result(), "a" * 12, "https://x.test/p/a", 0, style="ab12cd34",
                         before_url=None, source_url=None, mode="keep")
    assert builds.fix_text(s).startswith('Kept the layout of "Ledgerly"')
    s["mode"] = "new"
    assert builds.fix_text(s).startswith('Rebuilt "Ledgerly"')


def test_fetched_page_gets_its_stylesheets_inlined_with_absolute_urls(api, restyle_calls, monkeypatch):
    css = "h1{background:url(img/bg.png)}" + "p{margin:0}" * 200
    pages = {"https://shop.test/": '<html><head><link rel="stylesheet" href="/s/site.css">'
                                   '<link rel="icon" href="/f.ico"></head><body><h1>Shop</h1></body></html>',
             "https://shop.test/s/site.css": css}
    monkeypatch.setattr(broker, "_fetch", lambda url: (pages[url], url))
    assert api.post("/api/v1/fix", json={"url": "https://shop.test/"}).json()["mode"] == "keep"
    sent = restyle_calls[0]["html"]
    assert '<style data-from="https://shop.test/s/site.css">' in sent
    assert "url(https://shop.test/s/img/bg.png)" in sent and 'rel="icon"' in sent


def test_a_stylesheet_that_fails_to_fetch_stays_a_link(api, restyle_calls, monkeypatch):
    def fetch(url):
        if url.endswith(".css"):
            raise broker.HTTPException(status_code=502, detail="nope")
        return '<html><head><link rel="stylesheet" href="a.css"></head><body><h1>Shop</h1></body></html>', url
    monkeypatch.setattr(broker, "_fetch", fetch)
    assert api.post("/api/v1/fix", json={"url": "https://shop.test/x/"}).json()["mode"] == "new"
    assert 'href="a.css"' in api.calls[0]["html"]
