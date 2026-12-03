"""Flow runner tests against a tiny local app (login, checkout, dead button)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from slopgate.gate import flows

PAGES = {
    "/": """<h1>Sign in</h1><label>Email <input id=e name=email></label><label>Password <input id=p type=password name=password></label>
<button id=go>Sign in</button><div id=out></div>
<script>go.onclick=async()=>{const r=await fetch('/api/login',{method:'POST',body:JSON.stringify({e:e.value,p:p.value})});
const j=await r.json();out.textContent=j.ok?'Welcome back':'Wrong password';if(j.ok)location.href='/checkout'}</script>""",
    "/checkout": """<h1>Checkout</h1><button id=pay>Pay £5 (test mode)</button><div id=res></div>
<script>pay.onclick=async()=>{const r=await fetch('/api/pay',{method:'POST'});res.textContent=(await r.json()).msg}</script>""",
    "/broken": "<h1>Broken</h1><button id=dead>Save</button><a id=stub href='#'>Docs</a>",
    "/crash": "<h1>Crash</h1><button id=boom onclick='nope()'>Go</button>",
}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="text/html", code=200):
        b = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in PAGES:
            self._send("<!doctype html><meta charset=utf-8><title>t</title>" + PAGES[self.path])
        else:
            self._send("nf", code=404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else "{}"
        if self.path == "/api/login":
            ok = json.loads(body).get("p") == "correct-horse"
            self._send(json.dumps({"ok": ok}), "application/json")
        elif self.path == "/api/pay":
            self._send(json.dumps({"msg": "Payment received (test)"}), "application/json")
        else:
            self._send("{}", "application/json", 404)


@pytest.fixture(scope="module")
def app():
    pytest.importorskip("playwright.sync_api")
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _run(base, steps, **kw):
    try:
        return flows.run_flow(base, steps, **kw)
    except Exception as e:
        if "Executable doesn't exist" in str(e):
            pytest.skip("no chromium")
        raise


def test_login_then_checkout_flow_passes(app, monkeypatch):
    monkeypatch.setenv("SG_TEST_PW", "correct-horse")
    steps = [{"do": "goto", "url": "/"}, {"do": "fill", "target": "#e", "value": "a@b.test"},
             {"do": "fill", "target": "#p", "value": "$ENV:SG_TEST_PW"}, {"do": "click", "target": "#go"},
             {"do": "expect_url", "value": "/checkout$"}, {"do": "click", "target": "#pay"},
             {"do": "expect_text", "value": "Payment received"}]
    r = _run(app, steps)
    assert r["verdict"] == "PASS", r["blocking"]
    assert r["passed"] == r["total"] == 7 and r["dev_host"] is True


def test_wrong_password_fails_the_expectation(app):
    steps = [{"do": "goto", "url": "/"}, {"do": "fill", "target": "#p", "value": "nope"}, {"do": "click", "target": "#go"},
             {"do": "expect_url", "value": "/checkout$"}]
    r = _run(app, steps, step_timeout_ms=1500)
    assert r["verdict"] == "FAIL" and r["steps"][-1]["ok"] is False and r["ran"] == 4


def test_dead_click_is_caught(app):
    r = _run(app, [{"do": "goto", "url": "/broken"}, {"do": "click", "target": "#dead"}])
    assert r["verdict"] == "FAIL"
    assert "dead-click" in {f["rule"] for f in r["findings"]}


def test_script_error_is_blocking(app):
    r = _run(app, [{"do": "goto", "url": "/crash"}, {"do": "click", "target": "#boom", "expect_change": False}])
    assert r["verdict"] == "FAIL" and "script-error" in {f["rule"] for f in r["blocking"]}


def test_missing_env_secret_fails_loudly(app, monkeypatch):
    monkeypatch.delenv("SG_NOPE", raising=False)
    r = _run(app, [{"do": "goto", "url": "/"}, {"do": "fill", "target": "#p", "value": "$ENV:SG_NOPE"}])
    assert r["verdict"] == "FAIL" and "SG_NOPE" in r["steps"][-1]["error"]


def test_dev_host_rules():
    assert flows.is_dev_host("http://localhost:3000") and flows.is_dev_host("https://app.staging.example.com")
    assert flows.is_dev_host("http://x.test") and flows.is_dev_host("https://preview.vercel.app") is True
    assert not flows.is_dev_host("https://www.example.com") and not flows.is_dev_host("https://mybank.com")


def test_sensitive_field_refused_on_non_dev_host(monkeypatch):
    """No network needed: the guard fires before any fill on a prod-looking host."""
    pw = pytest.importorskip("playwright.sync_api")
    from slopgate.gate.rendered import _launch
    with pw.sync_playwright() as p:
        try:
            b = _launch(p)
        except Exception:
            pytest.skip("no chromium")
        page = b.new_page()
        page.set_content("<input id=p type=password>")
        with pytest.raises(PermissionError):
            flows._step(page, {"do": "fill", "target": "#p", "value": "x"}, "https://www.example.com", False, None, {}, [])
        flows._step(page, {"do": "fill", "target": "#p", "value": "x"}, "http://localhost", True, None, {}, [])
        b.close()


def test_unknown_step_kind_rejected():
    with pytest.raises(ValueError):
        flows.run_flow("http://localhost:1", [{"do": "eval", "value": "1"}])
