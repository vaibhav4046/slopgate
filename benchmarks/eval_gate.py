"""SlopGate accuracy benchmark: one command, real numbers, writes benchmarks/REPORT.md.

    python benchmarks/eval_gate.py                 # everything (~10-15 min: browser + verifier)
    python benchmarks/eval_gate.py --skip-browser  # pure parts only (slop detector, crawl holdout, selector stats)
    python benchmarks/eval_gate.py --skip-verifier # skip scripts/benchmark.py

Sections
  1a slop detector, QUOTE level: backend/data/slop-corpus-labeled.json web_page items
  1b slop detector, PAGE level: examples/slop-to-premium before/after + backend/tests/fixtures/gate (synthetic)
  1c legacy marker model on the 545-site crawl: frozen holdout, stored markers (no re-crawl)
  2  behaviour audit on synthetic fixtures (benchmarks/fixtures/audit/labels.json)
  3  verifier benchmark: scripts/benchmark.py, run from backend/
  4  signal-based rule selector: token saving and recall against what the rendered gate fired
Raw per-item output: benchmarks/results.json
"""
from __future__ import annotations

import csv
import glob
import json
import statistics
import subprocess
import sys
import threading
import time
from functools import partial
from html import escape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from slopgate.gate import calibrate  # noqa: E402
from slopgate.gate.rules import load_all  # noqa: E402
from slopgate.rules_select import select  # noqa: E402
from slopgate.slop import diagnose_html, load_patterns  # noqa: E402

OUT_MD = ROOT / "benchmarks" / "REPORT.md"
OUT_JSON = ROOT / "benchmarks" / "results.json"


# ---- scoring helpers --------------------------------------------------------

def confusion(pairs: list[tuple[bool, bool]]) -> dict:
    """pairs = (expected_positive, predicted_positive)."""
    tp = sum(e and p for e, p in pairs)
    fp = sum(p and not e for e, p in pairs)
    fn = sum(e and not p for e, p in pairs)
    tn = sum(not e and not p for e, p in pairs)
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
    fpr = fp / (fp + tn) if fp + tn else None
    return {"n": len(pairs), "tp": tp, "fp": fp, "tn": tn, "fn": fn, "precision": prec, "recall": rec, "f1": f1, "fpr": fpr}


def lat(xs: list[float]) -> dict:
    """p50 / p95 by nearest rank, in milliseconds."""
    if not xs:
        return {"n": 0, "p50_ms": None, "p95_ms": None}
    s = sorted(xs)
    rank = lambda q: s[min(len(s) - 1, max(0, int(round(q * len(s) + 0.5)) - 1))]
    return {"n": len(s), "p50_ms": round(1000 * statistics.median(s), 1), "p95_ms": round(1000 * rank(0.95), 1)}


def f3(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def cm_row(name: str, c: dict) -> str:
    return (f"| {name} | {c['n']} | {c['tp']} | {c['fp']} | {c['tn']} | {c['fn']} | {f3(c['precision'])} | "
            f"{f3(c['recall'])} | {f3(c['f1'])} | {f3(c['fpr'])} |")


CM_HEAD = "| Set | n | TP | FP | TN | FN | Precision | Recall | F1 | FPR |\n|---|---|---|---|---|---|---|---|---|---|"


# ---- 1a / 1b: slop detector -------------------------------------------------

def _diag(html: str, patterns: dict) -> tuple[dict, float]:
    t = time.perf_counter()
    d = diagnose_html(html, patterns=patterns, _load_labeled=False)
    return d, time.perf_counter() - t


TEXT_CATS = ("copy", "trust")  # markers a text-only input can honestly show; layout/colour/imagery need the page


def slop_quote_level(patterns: dict) -> dict:
    items = json.loads((BACKEND / "data/slop-corpus-labeled.json").read_text(encoding="utf8"))["items"]
    web = [i for i in items if i["domain"] == "web_page"]
    rows, times = [], []
    for i in web:
        html = "<html><body>" + "".join(f"<p>{escape(e['quote'])}</p>" for e in i["evidence"]) + "</body></html>"
        d, dt = _diag(html, patterns)
        times.append(dt)
        rows.append({"id": i["id"], "label": i["label"], "markers": [f["marker_id"] for f in d["findings"]],
                     "text_markers": [f["marker_id"] for f in d["findings"] if f["category"] in TEXT_CATS],
                     "score": d["slop_score"], "band": d["band"]})
    return {"items": rows, "skipped_domains": sorted({i["domain"] for i in items} - {"web_page"}),
            "any_marker": confusion([(r["label"] == "slop", bool(r["markers"])) for r in rows]),
            "text_marker": confusion([(r["label"] == "slop", bool(r["text_markers"])) for r in rows]),
            "real_side": [(r["id"], r["markers"]) for r in rows if r["label"] == "real"],
            "band": confusion([(r["label"] == "slop", r["band"] not in ("mostly human", "nothing to diagnose")) for r in rows]),
            "latency": lat(times)}


def slop_page_level(patterns: dict) -> dict:
    pages = [(p, True) for p in sorted(glob.glob(str(ROOT / "examples/slop-to-premium/before/*.html")))]
    pages += [(p, False) for p in sorted(glob.glob(str(ROOT / "examples/slop-to-premium/after/*.html")))]
    fx = BACKEND / "tests/fixtures/gate"
    pages += [(str(fx / "textbook.html"), True), (str(fx / "evaded.html"), True), (str(fx / "human.html"), False)]
    rows, times = [], []
    for p, slop in pages:
        d, dt = _diag(Path(p).read_text(encoding="utf8"), patterns)
        times.append(dt)
        rows.append({"page": str(Path(p).relative_to(ROOT)), "slop": slop, "markers": d["markers_found"],
                     "marker_ids": [f["marker_id"] for f in d["findings"]], "score": d["slop_score"], "band": d["band"]})
    return {"pages": rows,
            "band": confusion([(r["slop"], r["band"] not in ("mostly human", "nothing to diagnose")) for r in rows]),
            "any_marker": confusion([(r["slop"], r["markers"] > 0) for r in rows]), "latency": lat(times)}


# ---- 1c: crawl holdout ------------------------------------------------------

def crawl_holdout() -> dict:
    try:
        import numpy as np
        from sklearn.model_selection import train_test_split
    except ImportError as e:
        return {"skipped": f"needs scikit-learn for the frozen split: {e}"}
    model = json.loads(calibrate.OUT.read_text(encoding="utf8"))
    rows = calibrate._rows(str(BACKEND / "data/crawl-545-sites.csv"))
    y = np.array([r["set"] == "shitfa-roasted" for r in rows], dtype=int)
    # same call as calibrate.train(): the split depends only on n, y and the seed, not on X
    _, test_idx = train_test_split(np.arange(len(rows)), test_size=0.3, stratify=y, random_state=7)
    pairs = [(bool(y[i]), calibrate.score(calibrate._mk(rows[i]), model) >= model["threshold"]) for i in test_idx]
    return {"rows_rendered": len(rows), "threshold": model["threshold"], "holdout": confusion(pairs),
            "stored_holdout": model["holdout"]}


# ---- local server for browser sections --------------------------------------

class _Handler(SimpleHTTPRequestHandler):
    def do_POST(self):  # pages that "send" really reach somewhere
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok":true}')

    def log_message(self, *a):
        pass


# ---- 2: behaviour audit -----------------------------------------------------

def audit_eval() -> dict:
    from slopgate.audit import audit_site

    labels = json.loads((ROOT / "benchmarks/fixtures/audit/labels.json").read_text(encoding="utf8"))["pages"]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Handler, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    rows, times = [], []
    try:
        for p in labels:
            t = time.perf_counter()
            try:
                rep = audit_site([f"{base}/{p['path']}"], max_clicks=6)
                fired = sorted({f["rule"] for f in rep["findings"] if f["severity"] in ("error", "warn")})
                err = None
            except Exception as e:  # record the crash as a miss, never hide it
                fired, err = [], f"{type(e).__name__}: {str(e)[:160]}"
            times.append(time.perf_counter() - t)
            rows.append({"page": p["path"], "expect": sorted(p["expect"]), "fired": fired, "error": err,
                         "secs": round(times[-1], 1)})
            print(f"  audit {Path(p['path']).name}: expect {p['expect']} fired {fired}", flush=True)
    finally:
        srv.shutdown()
    rules = sorted({r for x in rows for r in x["expect"] + x["fired"]})
    per_rule = {r: confusion([(r in x["expect"], r in x["fired"]) for x in rows]) for r in rules}
    return {"pages": rows, "per_rule": per_rule, "page_level": confusion([(bool(x["expect"]), bool(x["fired"])) for x in rows]),
            "exact": sum(x["expect"] == x["fired"] for x in rows), "latency": lat(times)}


# ---- 3: verifier benchmark --------------------------------------------------

def verifier() -> dict:
    t0 = time.time()
    cmd = [sys.executable, "../scripts/benchmark.py"]
    p = subprocess.run(cmd, cwd=BACKEND, capture_output=True, text=True, encoding="utf8", errors="replace")
    res = ROOT / "docs/benchmark-results.json"
    if p.returncode != 0 or not res.is_file() or res.stat().st_mtime < t0:
        return {"ran": False, "returncode": p.returncode, "stderr_tail": p.stderr[-800:]}
    d = json.loads(res.read_text(encoding="utf8"))
    return {"ran": True, "secs": round(time.time() - t0, 1), "cases": d["cases"], "correct": d["correct"], "accuracy": d["accuracy"],
            "per_class": d["per_class"], "per_label": d["per_label"],
            "latency_seconds": {k: v for k, v in d["latency_seconds"].items() if k != "per_case"},
            "per_case_seconds": d["latency_seconds"]["per_case"]}


# ---- 4: rule selector -------------------------------------------------------

def selector_eval(with_gate: bool) -> dict:
    rules = load_all()["rules"]
    by_short: dict[str, list[str]] = {}
    for r in rules:
        by_short.setdefault(r["id"].split("/", 1)[-1], []).append(r["id"])
    pages = sorted(glob.glob(str(ROOT / "examples/**/*.html"), recursive=True) + glob.glob(str(ROOT / "docs/*.html"))
                   + glob.glob(str(BACKEND / "tests/fixtures/**/*.html"), recursive=True)
                   + glob.glob(str(ROOT / "benchmarks/fixtures/**/*.html"), recursive=True))
    rows, sel_t, gate_t = [], [], []
    for p in (p for p in pages if Path(p).is_file()):  # a folder can be named x.html (screenshot dirs are)
        html = Path(p).read_text(encoding="utf8")
        t = time.perf_counter()
        s = select(html, rules=rules)
        sel_t.append(time.perf_counter() - t)
        row = {"page": str(Path(p).relative_to(ROOT)), **s["stats"], "topics_on": s["topics_on"]}
        if with_gate:
            from slopgate.gate import gate_page
            t = time.perf_counter()
            rep = gate_page(html=html, with_legacy=False)
            gate_t.append(time.perf_counter() - t)
            fired = sorted({f["rule"] for f in rep["findings"]})
            chosen = {r["id"] for r in s["rules"]}
            need = sorted({cid for f in fired for cid in by_short.get(f, [])})
            row.update({"gate_fired": fired, "fired_in_catalogue": need, "missed": sorted(set(need) - chosen),
                        "fired_not_in_catalogue": [f for f in fired if f not in by_short]})
            print(f"  gate {row['page']}: fired {len(fired)}, in catalogue {len(need)}, missed {row['missed']}", flush=True)
        rows.append(row)
    out = {"pages": rows, "n_pages": len(rows), "rules_total": len(rules), "tokenizer": rows[0]["tokenizer"] if rows else None,
           "avg_tokens_all": round(statistics.mean(r["tokens_all"] for r in rows)),
           "avg_tokens_selected": round(statistics.mean(r["tokens_selected"] for r in rows)),
           "avg_rules_selected": round(statistics.mean(r["rules_selected"] for r in rows), 1),
           "avg_saved_pct": round(statistics.mean(r["saved_pct"] for r in rows), 1),
           "min_saved_pct": min(r["saved_pct"] for r in rows), "max_saved_pct": max(r["saved_pct"] for r in rows),
           "select_latency": lat(sel_t)}
    if with_gate:
        need = sum(len(r["fired_in_catalogue"]) for r in rows)
        missed = sum(len(r["missed"]) for r in rows)
        out.update({"fired_pairs": need, "missed_pairs": missed, "recall": (need - missed) / need if need else None,
                    "fired_not_in_catalogue": sorted({f for r in rows for f in r["fired_not_in_catalogue"]}),
                    "gate_latency": lat(gate_t)})
    return out


# ---- report -----------------------------------------------------------------

def report(r: dict, argv: list[str]) -> str:
    L = [f"# SlopGate accuracy benchmark", "",
         f"Generated {r['generated_at']} by `python benchmarks/eval_gate.py {' '.join(argv)}`".rstrip() + ".",
         "Every number below was printed by that command on this machine (Windows, system Python "
         f"{sys.version.split()[0]}). Raw per-item results: `benchmarks/results.json`.", ""]
    a, b = r["slop_quote"], r["slop_page"]
    L += ["## 1. Slop detector (`slopgate.slop.diagnose_html`)", "",
          "### 1a. Quote level, real labels: `backend/data/slop-corpus-labeled.json`", "",
          f"The corpus labels are **quote-level evidence, not pages**: each item is a site or report with one or more "
          f"verbatim quotes. We feed each `web_page` item's quotes to the detector as `<p>` text and score that. "
          f"The detector never sees the full page, its CSS or its layout. Domains not scored (not web copy): "
          f"{', '.join(a['skipped_domains'])}. Positive class = labelled `slop`.", "",
          CM_HEAD, cm_row("quotes, predict slop if >=1 marker (primary)", a["any_marker"]),
          cm_row("quotes, predict slop if >=1 copy/trust marker", a["text_marker"]),
          cm_row("quotes, predict slop if band != mostly human", a["band"]), "",
          f"Latency per call (patterns preloaded): p50 {a['latency']['p50_ms']} ms, p95 {a['latency']['p95_ms']} ms (n={a['latency']['n']}).", "",
          "What fired on the real side: " + "; ".join(f"{i}: {', '.join(m) or '(none)'}" for i, m in a["real_side"]) + ".", "",
          "Read these numbers with three caveats. (1) Only 4 real items exist, so FPR is 0, 1/4, 2/4, 3/4 or 4/4 and nothing finer. "
          "(2) On the real side the 'quotes' are mostly the labeller's descriptions of the page (\"Hero shows the actual product UI ...\"), "
          "not page copy, and `no-product-shown` fires on any text-only input because no image is present; the copy/trust-only row "
          "removes markers a text-only input cannot honestly show. (3) The v2 markers were distilled from many of these same "
          "exhibit sites, so the slop side is in-sample and optimistic.", "",
          "### 1b. Page level, synthetic: `examples/slop-to-premium` + `backend/tests/fixtures/gate`", "",
          "12 `before/` pages (written by this project to copy measured slop patterns) and 2 gate fixtures are labelled slop; "
          "12 `after/` pages and `human.html` are labelled clean. These are project-authored, not real sites.", "",
          CM_HEAD, cm_row("pages, predict slop if band != mostly human", b["band"]),
          cm_row("pages, predict slop if >=1 marker", b["any_marker"]), "",
          "Markers on the clean side: " + "; ".join(f"{Path(p['page']).name}: {', '.join(p['marker_ids']) or '(none)'}"
                                                    for p in b["pages"] if not p["slop"]) + ".", "",
          f"Latency per page: p50 {b['latency']['p50_ms']} ms, p95 {b['latency']['p95_ms']} ms (n={b['latency']['n']}).", ""]
    c = r["crawl"]
    L += ["### 1c. Legacy marker model on the 545-site crawl (frozen holdout)", ""]
    if "skipped" in c:
        L += [f"Skipped: {c['skipped']}", ""]
    else:
        s = c["stored_holdout"]
        L += ["Label = came from the shitfa.st roast list vs a Devpost hackathon demo. That is **template similarity, not 'AI-made'**. "
              "Markers are the ones stored in `crawl-545-sites.csv` at crawl time (pages were not re-fetched); the model is "
              "`slop-calibration.json`, scored on the same 70/30 split (seed 7) it was frozen on.", "",
              CM_HEAD, cm_row(f"crawl holdout, p >= {c['threshold']}", c["holdout"]), "",
              f"Stored in `slop-calibration.json` for the same holdout: precision {s['precision']}, recall {s['recall']}, "
              f"F1 {s['f1']}, AUC {s['auc']} (n={s['n']}). Some markers were mined from roast-list sites, so this is optimistic.", ""]
    au = r.get("audit")
    L += ["## 2. Behaviour audit (`slopgate.audit.audit_site`), synthetic fixtures", ""]
    if not au:
        L += ["Not run (`--skip-browser`).", ""]
    else:
        L += [f"{len(au['pages'])} **synthetic fixture** pages served from 127.0.0.1 (labels: `benchmarks/fixtures/audit/labels.json`). "
              "A rule counts as fired when it appears at severity error or warn. Each page has one planted defect or none "
              "(liar.html has six).", "",
              "Page level (positive = page has at least one planted defect; predicted = audit raised any error/warn):", "",
              CM_HEAD, cm_row("audit pages", au["page_level"]), "",
              f"Exact match (fired set == expected set): {au['exact']} of {len(au['pages'])} pages. "
              f"Latency per page (whole audit, max_clicks=6): p50 {au['latency']['p50_ms']} ms, p95 {au['latency']['p95_ms']} ms.", "",
              "Per rule (each page is one trial for each rule):", "",
              "| Rule | TP | FP | TN | FN | Precision | Recall | FPR |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| {k} | {v['tp']} | {v['fp']} | {v['tn']} | {v['fn']} | {f3(v['precision'])} | {f3(v['recall'])} | {f3(v['fpr'])} |"
              for k, v in au["per_rule"].items()]
        L += ["", "Per page:", "", "| Page | Expected | Fired |", "|---|---|---|"]
        L += [f"| {Path(x['page']).name} | {', '.join(x['expect']) or '(none)'} | {', '.join(x['fired']) or '(none)'}"
              f"{' ERROR: ' + x['error'] if x['error'] else ''} |" for x in au["pages"]]
        L += [""]
    v = r.get("verifier")
    L += ["## 3. Verifier benchmark (`scripts/benchmark.py`, 13 adversarial fixtures)", "",
          "Run as `cd backend; python ../scripts/benchmark.py` (writes `docs/benchmark-results.json`).", ""]
    if not v:
        L += ["Not run (`--skip-verifier`).", ""]
    elif not v["ran"]:
        L += [f"Did not complete: return code {v['returncode']}.", "", "```", v["stderr_tail"], "```", ""]
    else:
        L += [f"Accuracy **{v['correct']}/{v['cases']} ({v['accuracy']})** on this machine.", "",
              "| Class | Correct | Total |", "|---|---|---|"]
        L += [f"| {k} | {x['correct']} | {x['total']} |" for k, x in v["per_class"].items()]
        L += ["", "| Verdict | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
        L += [f"| {k} | {x['precision']} | {x['recall']} | {x['f1']} | {x['support']} |" for k, x in v["per_label"].items()]
        ls = v["latency_seconds"]
        L += ["", f"Latency per report: median {ls['median']} s, p95 {ls['p95']} s, max {ls['max']} s.", ""]
        if v["per_class"]["real"]["correct"] < v["per_class"]["real"]["total"]:
            slow = sorted(k for k, s in v["per_case_seconds"].items() if s >= 19)
            L += [f"Read this before quoting it: the real-bug cases fail here. Cases that ran into the 20 s PoC timeout: "
                  f"{', '.join(slow) or 'none'}. A direct run of `real-py-divide` on this machine reported "
                  "`PoC timed out after 20s` with stderr from the Windows Python install manager "
                  "(`Failed to read unmanaged installs ... Waiting for other operations to complete`), i.e. the sandbox's "
                  "`python` subprocess hung before running the PoC. That is an environment fault of this Windows box, "
                  "not a verdict-logic result, but it is the number this machine produced. `docs/BENCHMARKS.md` "
                  "reports 13/13 from a Linux VM on 2 Dec 2026; that run was not reproduced here.", ""]
    s = r["selector"]
    L += ["## 4. Signal-based rule selector (`slopgate.rules_select.select`)", "",
          f"Catalogue: **{s['rules_total']} rules** (`backend/data/rule-modules.json` + `impeccable-rules.json`, via "
          "`slopgate.gate.rules.load_all`). Cheap regex signals over the HTML (form, animation, gradient, shadow, images, "
          "icons, nav, dialogs, tables/dashboards, numbers, testimonials, pricing, code, auth words, ...) switch on topics; "
          "a rule is kept if one of its keyword topics is on, and rules with no topic (copy, type, page semantics) are always kept. "
          f"Tokens counted with **{s['tokenizer']}** over the JSON the MCP `list_rules` tool returns.", "",
          f"Over {s['n_pages']} local pages (examples/, test fixtures, benchmark fixtures; there are no `docs/*.html`):", "",
          "| | Value |", "|---|---|",
          f"| rules sent, all | {s['rules_total']} |", f"| rules sent, selected (mean) | {s['avg_rules_selected']} |",
          f"| tokens, all rules | {s['avg_tokens_all']} |", f"| tokens, selected (mean) | {s['avg_tokens_selected']} |",
          f"| saving (mean) | {s['avg_saved_pct']}% |", f"| saving (min / max page) | {s['min_saved_pct']}% / {s['max_saved_pct']}% |",
          f"| select() latency p50 / p95 | {s['select_latency']['p50_ms']} / {s['select_latency']['p95_ms']} ms |", ""]
    if "recall" in s:
        L += [f"**Recall against the full rendered gate.** Each page was also run through `gate_page(html=..., with_legacy=False)`. "
              f"A fired gate rule maps to catalogue rules by id (the same link `rules.py` uses for `gate_measured`). "
              f"Of **{s['fired_pairs']}** (page, catalogue rule) pairs the gate fired, the selected subset contained "
              f"**{s['fired_pairs'] - s['missed_pairs']}**; recall **{f3(s['recall'])}**, {s['missed_pairs']} missed.", "",
              "Disclosure: the topic keywords were corrected once before this recall run, after reading the topics assigned "
              "to the 23 gate-measured catalogue rules (three were keyword misfires: `side-tab` landed in 'icons' because its "
              "fix mentions an icon, `low-contrast` in 'motion' because 'Increase' contains 'ease', `skipped-heading` in 'nav' "
              "because of 'skip'). Those are the rules this recall is measured on, so the recall is not a blind number.", "",
              f"Gate rules that fired but have no catalogue entry (the selector cannot pick or miss them): "
              f"{', '.join(s['fired_not_in_catalogue']) or 'none'}. Gate latency per page p50 {s['gate_latency']['p50_ms']} ms, "
              f"p95 {s['gate_latency']['p95_ms']} ms.", ""]
        missed = [(x["page"], x["missed"]) for x in s["pages"] if x.get("missed")]
        if missed:
            L += ["Misses:", ""] + [f"- `{p}`: {', '.join(m)}" for p, m in missed] + [""]
    else:
        L += ["Recall against the rendered gate: not run (`--skip-browser`).", ""]
    L += ["Where it is wired: the MCP tool `list_rules` (mcp-server/server.py) takes an optional `html` (and `k`); with it, the "
          "tool returns only the selected rules plus `selection` stats and logs the saving to stderr. Nothing else in the "
          "repo sends the rule catalogue to a model.", ""]
    L += ["## Limits", "",
          f"- **Tiny corpora.** Quote-level set: {a['any_marker']['n']} items; page-level synthetic set: {b['band']['n']} pages; "
          f"audit fixtures: {len(au['pages']) if au else 0} pages; verifier: 13 fixtures. One run each. Treat every figure as indicative.",
          "- **Synthetic vs real.** Only 1a (quotes from real sites, labelled by hand with sources) and 1c (real crawl) use real-world "
          "labels. 1b, the audit fixtures and the verifier fixtures were written by this project, mostly by the same people "
          "who wrote the detectors, so they are biased towards what the detectors look for.",
          "- **1a is quote level, not page level.** It measures whether the copy markers fire on the quoted sentences only.",
          "- **1c labels template similarity, not AI authorship**, and uses markers stored at crawl time; pages were not re-fetched.",
          "- **Not measured:** design taste; flows behind login or payment; live third-party sites (no network in this run); "
          "the LLM judge (explanation-only, no API key); run-to-run variance (one run); other browsers than Chromium.",
          "- **Selector recall only covers gate rules that exist in the catalogue** (listed above when some do not), and the "
          "pages are the project's own examples and fixtures, not a sample of real sites.",
          "- **Latency** is wall-clock on this Windows laptop, single run, browser start included for the audit and gate.", ""]
    return "\n".join(L)


def main() -> None:
    argv = sys.argv[1:]
    browser, verify = "--skip-browser" not in argv, "--skip-verifier" not in argv
    r = {"generated_at": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}
    patterns = load_patterns()
    print("1a/1b slop detector ...", flush=True)
    r["slop_quote"], r["slop_page"] = slop_quote_level(patterns), slop_page_level(patterns)
    print("1c crawl holdout ...", flush=True)
    r["crawl"] = crawl_holdout()
    if browser:
        print("2 audit (browser) ...", flush=True)
        r["audit"] = audit_eval()
    if verify:
        print("3 verifier (scripts/benchmark.py, ~2 min) ...", flush=True)
        r["verifier"] = verifier()
    print("4 rule selector ...", flush=True)
    r["selector"] = selector_eval(with_gate=browser)
    OUT_JSON.write_text(json.dumps(r, indent=1, default=str), encoding="utf8")
    OUT_MD.write_text(report(r, argv), encoding="utf8")

    def show(name, c):
        print(f"{name:44s} TP={c['tp']} FP={c['fp']} TN={c['tn']} FN={c['fn']} P={f3(c['precision'])} "
              f"R={f3(c['recall'])} F1={f3(c['f1'])} FPR={f3(c['fpr'])}")
    print("\n== results ==")
    show("1a slop, quotes (>=1 marker)", r["slop_quote"]["any_marker"])
    show("1b slop, synthetic pages (band)", r["slop_page"]["band"])
    if "holdout" in r["crawl"]:
        show("1c crawl holdout (legacy model)", r["crawl"]["holdout"])
    print(f"   slop latency quotes p50/p95 ms: {r['slop_quote']['latency']['p50_ms']}/{r['slop_quote']['latency']['p95_ms']}; "
          f"pages: {r['slop_page']['latency']['p50_ms']}/{r['slop_page']['latency']['p95_ms']}")
    if browser:
        au = r["audit"]
        show("2 audit, synthetic pages", au["page_level"])
        for k, v in au["per_rule"].items():
            show(f"   rule {k}", v)
        print(f"   audit latency p50/p95 ms: {au['latency']['p50_ms']}/{au['latency']['p95_ms']}; exact {au['exact']}/{len(au['pages'])}")
    if verify:
        v = r["verifier"]
        print(f"3 verifier: {v.get('correct')}/{v.get('cases')} ran={v['ran']} latency={v.get('latency_seconds')}")
    s = r["selector"]
    print(f"4 selector: {s['n_pages']} pages, rules {s['rules_total']} -> {s['avg_rules_selected']} (mean), tokens "
          f"{s['avg_tokens_all']} -> {s['avg_tokens_selected']} (mean saved {s['avg_saved_pct']}%), tokenizer: {s['tokenizer']}")
    if "recall" in s:
        print(f"   recall vs gate: {s['fired_pairs'] - s['missed_pairs']}/{s['fired_pairs']} = {f3(s['recall'])}")
    print(f"\nwrote {OUT_MD.relative_to(ROOT)} and {OUT_JSON.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
