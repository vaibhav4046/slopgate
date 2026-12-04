"""Slop -> product benchmark: rebuild many slop pages and gate both sides.

Inputs: the 12 fictional slop pages (examples/slop-to-premium/before) and the
real slop sites from docs/SLOP100-BEFORE.json (rendered in a browser first,
so JS-built pages count). Each page is rebuilt by slopgate.rebuild, then the
original and the rebuild are gated in a real browser at 1440/768/390 px.

Rebuilt HTML of real sites stays local (build/rebuild/, gitignored): it is
their copy. Only the measurements go to docs/REBUILD-RESULTS.json.
Usage: python scripts/rebuild_bench.py [workers=4] [max_real=110]
"""
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "build" / "rebuild"
RESULT = ROOT / "docs" / "REBUILD-RESULTS.json"


def _rules(rep: dict) -> list[dict]:
    seen, out = set(), []
    for f in rep["findings"]:
        k = (f["severity"], f["rule"])
        if k not in seen:
            seen.add(k)
            out.append({"severity": f["severity"], "rule": f["rule"]})
    return out


def _side(rep: dict) -> dict:
    r = _rules(rep)
    return {"verdict": rep["verdict"], "errors": sum(x["severity"] == "error" for x in r),
            "warns": sum(x["severity"] == "warn" for x in r), "advisories": sum(x["severity"] == "advisory" for x in r),
            "rules": [x["rule"] for x in r if x["severity"] != "advisory"]}


def _rendered_html(url: str) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--mute-audio"])
        try:
            page = b.new_page()
            page.goto(url, wait_until="load", timeout=25_000)
            page.wait_for_timeout(1500)
            return page.content()
        finally:
            b.close()


def _og_png(svg: str, dest: Path) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            page = b.new_page(viewport={"width": 1200, "height": 630})
            page.set_content(f"<html><body style='margin:0'>{svg}</body></html>")
            page.screenshot(path=str(dest))
        finally:
            b.close()


def run_one(item: dict) -> dict:
    from slopgate.gate import gate_page
    from slopgate.rebuild import rebuild_html

    t = time.time()
    base = {"kind": item["kind"], "name": item["name"], "url": item.get("url")}
    try:
        html = item["html"] if "html" in item else _rendered_html(item["url"])
        rb = rebuild_html(html, source_url=item.get("url"))
        d = OUT / item["slug"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(rb["html"], encoding="utf8")
        for fname, svg in rb["assets"].items():
            (d / fname).write_text(svg, encoding="utf8")
        _og_png(rb["assets"]["og.svg"], d / "og.png")
        # The rebuild drops every number/quote/logo claim, so its ledger is empty by design.
        (d / "facts.json").write_text("[]", encoding="utf8")
        before = gate_page(url=item["url"], with_legacy=False) if "url" in item else gate_page(html=html, with_legacy=False)
        after = gate_page(html=rb["html"], facts_path=str(d / "facts.json"), with_legacy=False)
    except Exception as e:  # noqa: BLE001 - record and continue
        return {**base, "error": f"{type(e).__name__}: {str(e)[:120]}"}
    return {**base, "layout": rb["layout"], "before": _side(before), "after": _side(after),
            "slop_score": {"before": rb["before"]["slop_score"], "after": rb["after"]["slop_score"]},
            "kept": {"headline": bool(rb["kept"]["headline"]), "sections": len(rb["kept"]["sections"]),
                     "links": len(rb["kept"]["links"]), "visual": bool(rb["kept"]["visual"])},
            "removed": len(rb["removed"]), "needs_human": len(rb["needs_human"]), "secs": round(time.time() - t, 1)}


def items(max_real: int) -> list[dict]:
    out = []
    for f in sorted((ROOT / "examples/slop-to-premium/before").glob("*.html")):
        out.append({"kind": "fictional", "slug": "fx-" + f.stem, "name": f.stem, "html": f.read_text(encoding="utf8")})
    real = json.loads((ROOT / "docs/SLOP100-BEFORE.json").read_text(encoding="utf8"))["results"]
    for i, r in enumerate(x for x in real if x.get("url") and "error" not in x):
        if i >= max_real:
            break
        out.append({"kind": "real", "slug": f"real-{i:03d}", "name": r["name"], "url": r["url"]})
    return out


def summary(res: list[dict]) -> dict:
    ok = [r for r in res if "error" not in r]

    def count(kind, side, key, val):
        return sum(1 for r in ok if (kind is None or r["kind"] == kind) and r[side][key] == val)
    s = {"pages": len(res), "rebuilt_and_gated": len(ok), "errors": len(res) - len(ok)}
    for kind in ("fictional", "real", None):
        sub = [r for r in ok if kind is None or r["kind"] == kind]
        if not sub:
            continue
        s[kind or "all"] = {
            "n": len(sub),
            "before_pass": count(kind, "before", "verdict", "PASS"), "after_pass": count(kind, "after", "verdict", "PASS"),
            "before_errors_total": sum(r["before"]["errors"] for r in sub),
            "after_errors_total": sum(r["after"]["errors"] for r in sub),
            "before_warns_total": sum(r["before"]["warns"] for r in sub),
            "after_warns_total": sum(r["after"]["warns"] for r in sub),
            "after_with_needs_human": sum(1 for r in sub if r["needs_human"]),
        }
    return s


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    max_real = int(sys.argv[2]) if len(sys.argv) > 2 else 110
    todo = items(max_real)
    res = []
    with Pool(workers) as p:
        for i, r in enumerate(p.imap_unordered(run_one, todo), 1):
            res.append(r)
            tag = r.get("error") or f"{r['before']['verdict']}->{r['after']['verdict']} e{r['before']['errors']}->{r['after']['errors']}"
            print(i, len(todo), r["kind"], r["name"][:30], tag, flush=True)
            RESULT.write_text(json.dumps({"generated_by": "python scripts/rebuild_bench.py", "summary": summary(res),
                                          "results": sorted(res, key=lambda x: (x["kind"], x["name"]))}, indent=1),
                              encoding="utf8")
    print(json.dumps(summary(res), indent=1))
