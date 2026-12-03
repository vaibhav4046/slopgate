"""Gate every before/after pair in examples/slop-to-premium and write docs/SLOP-TO-PREMIUM.json.
'Premium' here means exactly: verdict PASS, 0 errors, 0 warnings, no overflow at 1440/768/390, facts ledger satisfied.
Usage: python scripts/gate_pairs.py
"""
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples/slop-to-premium"
sys.path.insert(0, str(ROOT / "backend"))
from slopgate.gate import gate_page  # noqa: E402


def serve(port=8765):
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(EX))
    h.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def summarise(r):
    return {"verdict": r["verdict"], "errors": r["errors"], "warnings": r["warnings"], "advisories": r["advisories"],
            "overflow": r["overflow"], "rules": sorted({f"{f['severity']}:{f['rule']}" for f in r["findings"]})}


if __name__ == "__main__":
    srv = serve()
    index = json.loads((EX / "index.json").read_text(encoding="utf8"))
    out = []
    for x in index:
        row = {"slug": x["slug"], "name": x["name"], "direction": x["direction"]}
        for side in ("before", "after"):
            r = gate_page(url=f"http://127.0.0.1:8765/{side}/{x['slug']}.html",
                          facts_path=str(EX / "after/facts.json") if side == "after" else None,
                          with_legacy=False, shots_dir=str(EX / "shots" / side / x["slug"]))
            row[side] = summarise(r)
        print(x["slug"], row["before"]["verdict"], row["before"]["errors"], "->", row["after"]["verdict"], row["after"]["errors"], row["after"]["warnings"], flush=True)
        out.append(row)
    prem = [r for r in out if r["after"]["verdict"] == "PASS" and r["after"]["errors"] == 0 and r["after"]["warnings"] == 0]
    doc = {"definition": "premium = PASS, 0 errors, 0 warnings at 1440/768/390, facts ledger satisfied",
           "products_are_fictional": True, "pairs": len(out), "before_pass": sum(r["before"]["verdict"] == "PASS" for r in out),
           "after_premium": len(prem), "rows": out}
    (ROOT / "docs/SLOP-TO-PREMIUM.json").write_text(json.dumps(doc, indent=1), encoding="utf8")
    print(f"before PASS {doc['before_pass']}/{len(out)}  after premium {len(prem)}/{len(out)}")
    srv.shutdown()
