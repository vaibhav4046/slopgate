"""Runtime-evidence tests for the rendered gate, each born from a real bug found while gating another product.

1. A SPA catch-all that returns index.html for /assets/app.js shipped a blank production site.
2. A script error with only its message cost an hour; the file:line must be in the evidence.
3. "Page scrolls sideways" without naming the element makes the fix a hunt.
"""
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

pytest.importorskip("playwright.sync_api")

PAGE = ("<!doctype html><html lang=en><head><meta charset=utf-8><title>T</title>"
        "<meta name=description content=d><meta name=viewport content='width=device-width,initial-scale=1'></head>"
        "<body><h1>Ledger for small teams</h1><p>{body}</p>{extra}</body></html>")


def _serve(routes: dict):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            ctype, body = routes.get(self.path, routes.get("*", ("text/plain", "not found")))
            data = body.encode()
            self.send_response(200)
            self.send_header("content-type", ctype)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/"


def _gate(url):
    from slopgate.gate import gate_page
    try:
        return gate_page(url=url, with_legacy=False)
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("no chromium")
        raise


def _by_rule(rep, rule):
    return [f for f in rep["findings"] if f["rule"] == rule]


def test_spa_catch_all_swallowing_assets_is_named_precisely():
    index = PAGE.format(body="Loading", extra="<script src=/app.js></script><link rel=stylesheet href=/app.css>")
    srv, url = _serve({"*": ("text/html", index)})  # every path, including /app.js, returns HTML
    try:
        rep = _gate(url)
    finally:
        srv.shutdown()
    hit = _by_rule(rep, "asset-mime-mismatch")
    assert hit and hit[0]["severity"] == "error" and rep["verdict"] == "FAIL"
    assert any("app.js" in e for e in hit[0]["evidence"])
    assert "catch-all" in hit[0]["message"]


def test_correct_asset_mime_is_not_flagged():
    srv, url = _serve({"/": ("text/html", PAGE.format(body="Real", extra="<script src=/app.js></script>")), "/app.js": ("text/javascript", "window.ok=1")})
    try:
        rep = _gate(url)
    finally:
        srv.shutdown()
    assert not _by_rule(rep, "asset-mime-mismatch")


def test_script_error_evidence_carries_a_stack_frame():
    js = "function boom(list){ return list.length }\nsetTimeout(function tick(){ boom(undefined) }, 10)"
    srv, url = _serve({"/": ("text/html", PAGE.format(body="Real", extra="<script src=/app.js></script>")), "/app.js": ("text/javascript", js)})
    try:
        rep = _gate(url)
    finally:
        srv.shutdown()
    hit = _by_rule(rep, "script-error")
    assert hit, rep["findings"]
    ev = " ".join(hit[0]["evidence"])
    assert "length" in ev and "app.js" in ev, ev  # message and where it happened


def test_mobile_overflow_names_the_element():
    wide = "<div class='wide-tag' style='width:900px;white-space:nowrap'>this tag never wraps on a phone</div>"
    srv, url = _serve({"/": ("text/html", PAGE.format(body="Real", extra=wide))})
    try:
        rep = _gate(url)
    finally:
        srv.shutdown()
    hit = _by_rule(rep, "mobile-overflow")
    assert hit and hit[0]["severity"] == "error"
    ev = " ".join(hit[0]["evidence"])
    assert "wide-tag" in ev and "right edge" in ev, ev
