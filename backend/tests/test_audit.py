"""Behaviour audit against two small sites that make the same promises:
one lies about all of them, one keeps them. Needs a local chromium (skips otherwise)."""
from __future__ import annotations

import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from slopgate.audit import claims
from slopgate.audit.probes import _norm, is_app_request

FIXTURES = Path(__file__).parent / "fixtures" / "audit"


# ---- pure units -------------------------------------------------------------

def test_log_lines_are_not_claims():
    found = claims.extract("QUERY hydradb ok restored 5 memories · 278ms · req_8576", "x")
    assert found == []


def test_aside_loses_to_self_claim():
    cl = claims.extract("No context, same reply every other bot sends.\nIt drafts, you approve, it sends.", "x")
    assert claims.best(cl, "delivery")[0]["text"] == "It drafts, you approve, it sends."


def test_metric_claims_found_and_looked_up(tmp_path):
    from slopgate.audit.run import _judge_metrics
    cl = claims.extract("Trusted by 10,000+ teams.\nIt is ~96% deterministic.\nWe ship daily.", "x")
    assert [c["text"] for c in cl if c["kind"] == "metric"] == ["Trusted by 10,000+ teams.", "It is ~96% deterministic."]
    (tmp_path / "benchmarks").mkdir()
    (tmp_path / "benchmarks" / "REPORT.md").write_text("determinism: 96% over 200 runs")
    f = _judge_metrics(cl, str(tmp_path))
    assert [c["text"] for c in f[0]["claims"]] == ["Trusted by 10,000+ teams."]  # 96% is sourced, 10,000 is not


def test_testimonials_and_button_labels_are_not_claims():
    """Found auditing a live production site: a customer's quoted '20%' was reported as an unbacked product
    metric, and the button 'Log in with email' was read as a delivery promise."""
    text = ("“We've hired 20% of our team through them and it's going to be 100%.”\n"
            "Log in with email\nIt sends you a summary by email.")
    assert [(c["kind"], c["text"]) for c in claims.extract(text, "x")] == [("delivery", "It sends you a summary by email.")]


def test_norm_undoes_bundler_escapes_and_case():
    assert _norm(r"OK restored \xB7 278ms") == _norm("ok RESTORED · 278ms")


def test_page_assets_are_not_app_requests():
    page = "http://localhost:5173/#app"
    assert not is_app_request("http://localhost:5173/src/main.js", "GET", page)
    assert is_app_request("http://localhost:5173/api/send", "POST", page)
    assert is_app_request("https://api.example.com/v1/x", "GET", page)


# ---- end to end -------------------------------------------------------------

class _Handler(SimpleHTTPRequestHandler):
    posts: list[str] = []  # every POST the server ever saw, so read-only mode can prove it sent none

    def do_POST(self):  # the honest page's /api/send really goes somewhere
        _Handler.posts.append(self.path)
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def reports():
    sync_api = pytest.importorskip("playwright.sync_api")
    from slopgate.audit import audit_site
    from slopgate.gate.rendered import _launch

    try:  # only a missing browser may skip; an audit crash below must fail the test
        with sync_api.sync_playwright() as pw:
            _launch(pw).close()
    except Exception as e:
        pytest.skip(f"no chromium to drive: {e}")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Handler, directory=str(FIXTURES)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        out = {name: audit_site([f"{base}/{name}.html"], max_clicks=6) for name in ("liar", "honest")}
        posts_before = len(_Handler.posts)
        out["readonly"] = audit_site([f"{base}/honest.html"], read_only=True)
        out["readonly_liar"] = audit_site([f"{base}/liar.html"], read_only=True)
        out["readonly_posts"] = _Handler.posts[posts_before:]
        out["clipped"] = audit_site([f"{base}/clipped.html"], read_only=True)
        out["dup"] = audit_site([f"{base}/dup-fetch.html"], read_only=True)
        out["next_dev"] = audit_site([f"{base}/next-dev-strict.html"], read_only=True)
        out["selected_tab"] = audit_site([f"{base}/selected-tab.html"])
        yield out
    finally:
        srv.shutdown()


def _rules(rep, sev="error"):
    return sorted({f["rule"] for f in rep["findings"] if f["severity"] == sev})


def test_liar_fails_on_every_broken_promise(reports):
    rep = reports["liar"]
    assert rep["verdict"] == "FAIL"
    assert _rules(rep) == ["dead-click", "fabricated-evidence", "false-persistence-claim", "horizontal-overflow",
                           "success-without-effect"]
    assert "unbacked-metric" in _rules(rep, "warn")
    over = next(f for f in rep["findings"] if f["rule"] == "horizontal-overflow")
    assert "375" in over["message"] and "1440" not in over["message"]
    quoted = {f["rule"]: f["claims"][0]["text"] for f in rep["findings"] if f.get("claims")}
    assert quoted["false-persistence-claim"] == "Reload the tab and your notes are restored."
    assert quoted["fabricated-evidence"] == "Every log below is real, not faked."
    assert quoted["success-without-effect"] == "It sends you a summary by email."


def test_honest_site_passes_with_the_same_words(reports):
    rep = reports["honest"]
    assert rep["verdict"] == "PASS", rep["findings"]
    assert rep["errors"] == 0
    held = [c for c in rep["claims"] if c["status"] == "HELD"]
    assert {"persistence", "delivery"} <= {c["kind"] for c in held}
    assert not any(c["status"] == "CONTRADICTED" for c in rep["claims"])


def test_read_only_mode_never_writes_but_still_catches_load_time_lies(reports):
    """Auditing a site you do not own: no typing, no clicks, no POSTs; the honest page's
    /api/send must never be called, yet the liar's hard-coded log and overflow are still caught."""
    assert reports["readonly_posts"] == []
    assert {p["probe"] for p in reports["readonly"]["probes"]} == {"static-evidence", "perf", "viewports"}
    assert reports["readonly"]["read_only"] is True
    assert any("read-only" in n for n in reports["readonly"]["not_checked"])
    assert _rules(reports["readonly_liar"]) == ["fabricated-evidence", "horizontal-overflow"]


def test_clipped_page_is_not_reported_as_scrolling_sideways(reports):
    """Found auditing a live production site at 768px: a wide child inside a body with overflow-x: clip was
    reported as sideways scroll. The page cannot scroll, so there is nothing to fix."""
    rep = reports["clipped"]
    assert "horizontal-overflow" not in _rules(rep)
    assert all(r["overflow_px"] == 0 for p in rep["probes"] if p["probe"] == "viewports" for r in p["results"])
    assert not [c for c in rep["claims"] if c["kind"] in ("metric", "delivery")]


def test_same_request_three_times_per_load_is_flagged(reports):
    """Found on a live production dashboard: three identical fetches to an IP-location API on one load."""
    dup = next(f for f in reports["dup"]["findings"] if f["rule"] == "duplicate-requests")
    assert dup["severity"] == "warn" and dup["evidence"][0].startswith("3x ") and "geo.json" in dup["evidence"][0]
    assert not any(f["rule"] == "duplicate-requests" for k in ("honest", "liar", "clipped") for f in reports[k]["findings"])


def test_gate_uses_the_same_real_scroll_check(reports):  # `reports` only to share the no-browser skip
    from slopgate.gate.rendered import render
    wide = '<div style="width:1600px">wide</div>'
    clipped = render(html=f'<body style="margin:0;overflow-x:clip">{wide}</body>', widths=(390,))
    loose = render(html=f'<body style="margin:0">{wide}</body>', widths=(390,))
    assert clipped["overflow"] == {390: False}
    assert loose["overflow"] == {390: True}


def test_react_dev_double_fetch_on_next_app_router_is_not_flagged(reports):
    # Next App Router dev has no __NEXT_DATA__; the dev overlay element marks it. StrictMode's 2x is expected there.
    assert not any(f["rule"] == "duplicate-requests" for f in reports["next_dev"]["findings"])


def test_clicking_the_already_selected_tab_or_filter_is_not_a_dead_click(reports):
    # found on SlopGate's own live site: the active "URL" tab and the pressed "All" filter were reported as dead
    assert not any(f["rule"] == "dead-click" for f in reports["selected_tab"]["findings"])
