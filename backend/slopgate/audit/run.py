"""Audit a site like a human tester: read what it promises, do it, and compare.

The design is not judged here. A finding means the product does not do what it
says, shows evidence that is not real, or breaks for the user.
"""
from __future__ import annotations

from pathlib import Path

from ..gate.rendered import _launch
from . import claims as claims_mod
from .explore import explore, perf, viewports
from .probes import body_text, persistence, static_evidence

LCP_POOR_MS = 4000          # web.dev Core Web Vitals: LCP above 4 s is "poor"
HEAVY_BYTES = 5 * 1024 ** 2  # page weight worth flagging in a production build

FIX = {
    "false-persistence-claim": "Make it true (save to the store the page names, or local storage), or change the sentence to say what happens without it.",
    "fabricated-evidence": "Build the log from real operations, or label the block clearly as example output.",
    "success-without-effect": "Send a real request, or relabel the control so it does not claim delivery (for example 'Mark as done').",
    "dead-click": "Wire the control to an action, or remove it.",
    "script-error": "Fix the uncaught exception; it breaks the page for real users.",
    "console-errors": "Fix the failing resource or call shown in the evidence.",
    "slow-or-heavy": "Cut the largest resources listed, lazy-load media, and measure again on a production build.",
    "failed-requests": "Fix or remove the resource that answers with an error status.",
    "horizontal-overflow": "Constrain the widest element listed (max-width: 100%, wrap, or scroll inside its own box); keep the design otherwise.",
    "hydration-mismatch": "Render the same markup on server and client (move time, random or browser-only values into an effect).",
    "duplicate-requests": "Fetch once and share the result (one hook or cache, or dedupe in-flight requests); every copy costs quota and latency.",
    "unbacked-metric":"Link each number to the test or benchmark that measured it, or remove the number.",
}


def _f(rule, sev, msg, evidence, claims=None):
    out = {"rule": rule, "severity": sev, "message": msg, "evidence": evidence, "fix": FIX.get(rule, "")}
    if claims:
        out["claims"] = claims
    return out


def _judge_persistence(p, cl):
    if not p.get("ran") or not p["shown_before_reload"] or p["shown_after_reload"]:
        return []
    claimed = claims_mod.best(cl, "persistence")[:1]  # quote the clearest promise only; others stay UNTESTED
    ev = [f"typed and sent: {p['typed']!r}", "visible before reload: yes", "visible after reload: no"] + p.get("screenshots", [])
    if claimed:
        return [_f("false-persistence-claim", "error", f"The site says {claimed[0]['text']!r}, but what was typed was gone after one reload.", ev, claimed)]
    return [_f("state-lost-on-reload", "advisory", "What was typed is gone after a reload (fine if the site never promises otherwise).", ev)]


def _judge_static(s, cl):
    if not s.get("hardcoded"):
        return []
    real = claims_mod.best(cl, "realness")[:1]
    ev = [f"{h['line']}  (found verbatim in {h['found_in']})" for h in s["hardcoded"][:4]]
    if real:
        return [_f("fabricated-evidence", "error", f"Log-style lines are hard-coded in the shipped code while the site says {real[0]['text']!r}.", ev, real)]
    if s.get("labelled_example"):
        return []  # the page itself says this is example output: honest
    return [_f("hardcoded-log-lines", "warn", "Log-style lines with request ids or timings are hard-coded, not measured.", ev)]


def _judge_clicks(e, cl):
    out, deliver = [], claims_mod.best(cl, "delivery")[:1]
    for c in e.get("clicks", []):
        name = " > ".join(c["path"])
        if not c["clicked"]:
            continue
        quiet = not (c["url_changed"] or c["dom_mutations"] or c["app_requests"] or c["clipboard_writes"])
        if quiet:
            out.append(_f("dead-click", "error", f"Clicking {name!r} did nothing: no page change, no request, no copy.", [name]))
        if c["success_text"] and not c["app_requests"]:
            sev = "error" if deliver else "warn"
            ev = [f"clicked: {name}", f"page then said: {c['success_text'][0]!r}", "requests leaving the browser: 0"]
            out.append(_f("success-without-effect", sev, f"{name!r} reports success but nothing left the browser.", ev, deliver))
        if c["console_errors"]:
            out.append(_f("console-errors", "warn", f"Clicking {name!r} logged errors.", c["console_errors"][:3]))
    return out


def _judge_viewports(v):
    out, rs = [], v["results"]
    if over := [r for r in rs if r["overflow_px"]]:
        ev = [f"{r['width']}px: page scrolls sideways by {r['overflow_px']}px; widest: {', '.join(r['wide']) or '?'}" for r in over]
        out.append(_f("horizontal-overflow", "error", f"Page scrolls sideways at {', '.join(str(r['width']) for r in over)}px.", ev))
    uniq = lambda k: list(dict.fromkeys(x for r in rs for x in r[k]))
    if errs := uniq("page_errors"):
        out.append(_f("script-error", "error", "Uncaught exception while loading.", errs[:3]))
    if hyd := uniq("hydration"):
        out.append(_f("hydration-mismatch", "warn", "Server and client render disagree (hydration warning).", hyd[:3]))
    if con := uniq("console_errors"):
        out.append(_f("console-errors", "warn", "Errors in the console while loading.", con[:4]))
    return out


def _judge_metrics(cl, repo):
    """A number that sounds measured needs a measurement behind it. With --repo, look for the
    same number in the repo's tests, benchmarks and docs; without one it is unbacked as far as we can tell."""
    out = []
    for c in (c for c in cl if c["kind"] == "metric"):
        nums = claims_mod.NUMBER.findall(c["text"])
        c["backed_by"] = _find_numbers(repo, nums) if repo and nums else None
    unbacked = [c for c in cl if c["kind"] == "metric" and not c.get("backed_by")]
    if unbacked:
        where = "anywhere in the repo's tests, benchmarks or docs" if repo else "(no --repo given, so nothing to check them against)"
        out.append(_f("unbacked-metric", "warn", f"{len(unbacked)} number(s) on the page are not backed {where}.",
                      [c["text"] for c in unbacked[:6]], unbacked))
    return out


_EVIDENCE_DIRS = ("test", "tests", "bench", "benchmarks", "docs", "eval", "evals")
_TEXT = {".md", ".json", ".py", ".ts", ".js", ".mjs", ".txt", ".csv", ".yml", ".yaml"}


def _find_numbers(repo: str, nums: list[str]) -> str | None:
    # ponytail: literal-number grep, not a proof the number was measured; a reader still checks the file
    for p in Path(repo).rglob("*"):
        if p.suffix in _TEXT and p.is_file() and "node_modules" not in p.parts and any(d in p.parts for d in _EVIDENCE_DIRS):
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if all(n in text for n in nums):
                return str(p)
    return None


def _judge_perf(p):
    out = []
    if p["failed_responses"]:
        out.append(_f("failed-requests", "warn", "Requests failed while loading.", p["failed_responses"][:4]))
    # a dev build (React StrictMode) runs effects twice on purpose, so 2 is only suspicious in production
    dups = [d for d in p.get("duplicate_calls", []) if d["times"] >= (3 if p["dev_server"] else 2)]
    if dups:
        out.append(_f("duplicate-requests", "warn", "The same request is sent more than once on a single page load.",
                      [f"{d['times']}x {d['url']}" for d in dups[:4]]))
    slow = (p.get("lcp_ms") or 0) > LCP_POOR_MS or p["transfer_bytes"] > HEAVY_BYTES
    if slow and not p["dev_server"]:
        ev = [f"LCP {p.get('lcp_ms')} ms", f"{p['transfer_bytes'] // 1024} KB over {p['requests']} requests"] + [f"{x['bytes'] // 1024} KB {x['url']}" for x in p["largest"][:3]]
        out.append(_f("slow-or-heavy", "warn", "Slow or heavy page load.", ev))
    return out


def _claim_status(c, findings, probes):
    if c["kind"] == "metric":
        return "SOURCED" if c.get("backed_by") else "UNBACKED"
    if any(c in f.get("claims", []) for f in findings):
        return "CONTRADICTED"
    if c["kind"] == "persistence" and any(p.get("probe") == "persistence" and p.get("ran") and p.get("shown_after_reload") for p in probes):
        return "HELD"
    if c["kind"] == "delivery" and any(k["success_text"] and k["app_requests"]
                                       for p in probes if p.get("probe") == "explore" for k in p["clicks"] if k["clicked"]):
        return "HELD"  # a click said "sent" and a request really left the browser
    return "UNTESTED"


READ_ONLY_SKIPS = ["Typing, submitting and reload checks (read-only mode: persistence probe skipped).",
                   "Clicking buttons (read-only mode: dead-click and success-without-effect not checked)."]


def audit_site(urls: list[str], shots_dir: str | None = None, max_clicks: int = 16, repo: str | None = None,
               read_only: bool = False) -> dict:
    """read_only: for sites you do not own. Only loads pages (claims, shipped-code evidence, speed,
    viewports); never types, submits or clicks, so it cannot change anyone's data."""
    from playwright.sync_api import sync_playwright

    found, probes, findings = [], [], []
    with sync_playwright() as pw:
        browser = _launch(pw)
        try:
            for i, url in enumerate(urls):
                page = browser.new_page()
                page.goto(url, wait_until="load")
                page.wait_for_timeout(1200)
                found += claims_mod.extract(body_text(page), url)
                page.close()
            for i, url in enumerate(urls):
                shots = str(Path(shots_dir) / f"page{i}") if shots_dir else None
                if not read_only:
                    probes += [dict(persistence(browser, url, shots), url=url), dict(explore(browser, url, max_clicks=max_clicks), url=url)]
                probes += [dict(static_evidence(browser, url), url=url), dict(perf(browser, url), url=url), dict(viewports(browser, url), url=url)]
        finally:
            browser.close()
    for p in probes:
        judge = {"persistence": lambda x: _judge_persistence(x, found), "static-evidence": lambda x: _judge_static(x, found),
                 "explore": lambda x: _judge_clicks(x, found), "perf": _judge_perf, "viewports": _judge_viewports}[p["probe"]]
        findings += [dict(f, url=p["url"]) for f in judge(p)]
    findings += [dict(f, url=", ".join(urls)) for f in _judge_metrics(found, repo)]
    statuses = [dict(c, status=_claim_status(c, findings, probes)) for c in found]
    errors = [f for f in findings if f["severity"] == "error"]
    return {"verdict": "FAIL" if errors else "PASS", "errors": len(errors),
            "warnings": sum(f["severity"] == "warn" for f in findings), "advisories": sum(f["severity"] == "advisory" for f in findings),
            "targets": urls, "read_only": read_only, "claims": statuses, "findings": findings, "probes": probes,
            "not_checked": ["Flows behind login or payment (use scripted flows on a test host).",
                            "Server-side code paths no button reaches.",
                            "Whether a claim is true when an API key or backend that is absent here is configured.",
                            "Design and taste: this audit only checks behaviour, claims and evidence."] + (READ_ONLY_SKIPS if read_only else [])}
