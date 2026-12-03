"""Run the same login flow on a broken and a fixed page. Output: docs/FLOW-BROKEN-VS-FIXED.json"""
import functools, http.server, json, sys, threading
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "backend"))
from slopgate.gate.flows import run_flow  # noqa: E402
h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(Path(__file__).parent)); h.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8766), h); threading.Thread(target=srv.serve_forever, daemon=True).start()
steps = [{"do": "goto", "url": "/{p}"}, {"do": "fill", "target": "#email", "value": "tester@example.test"},
         {"do": "fill", "target": "#password", "value": "test-only-not-a-real-password"},
         {"do": "click", "target": "#go"}, {"do": "expect_text", "value": "Welcome back"}]
out = {}
for page in ("broken-login.html", "fixed-login.html"):
    s = json.loads(json.dumps(steps).replace("{p}", page))
    r = run_flow("http://127.0.0.1:8766", s, shots_dir=str(Path(__file__).parent / "shots" / page))
    out[page] = {"verdict": r["verdict"], "passed": r["passed"], "total": r["total"],
                 "findings": [{"severity": f["severity"], "rule": f["rule"]} for f in r["findings"] + r.get("blocking", [])],
                 "failed_step": next((x for x in r["steps"] if not x["ok"]), None)}
    print(page, r["verdict"], r["passed"], "/", r["total"], [f["rule"] for f in r["findings"]])
(ROOT / "docs/FLOW-BROKEN-VS-FIXED.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf8")

