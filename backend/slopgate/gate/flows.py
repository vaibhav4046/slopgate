"""Scripted user flows (login, checkout, any multi-step path) run in a real browser.

A flow is a list of steps; every step either passes or fails with the real
error. Beyond pass/fail it catches the thing judges catch: a click that does
nothing (no navigation, no DOM change, no network request), plus script errors,
failed requests and alert() used as the feature.

Safety: password / card-like fields are only filled on dev hosts (localhost,
*.localhost, *.test, or a host label like staging/dev/qa/sandbox/preview).
Secrets are never put in the step file: use "$ENV:NAME" as the value.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from .rendered import _launch

DEV_LABELS = {"staging", "dev", "test", "qa", "sandbox", "preview", "localhost"}
SENSITIVE = re.compile(r"pass|card|cc-|cvc|cvv|iban|ssn", re.I)
KINDS = {"goto", "click", "fill", "press", "select", "wait_for", "expect_text", "expect_not_text", "expect_url",
         "expect_visible", "screenshot"}

# counts DOM mutations and requests so a click can be judged "did anything happen"
_PROBE = """() => { if (window.__sg) return; window.__sg = {m: 0, r: 0};
  new MutationObserver(l => { window.__sg.m += l.length; }).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  const f = window.fetch; window.fetch = function() { window.__sg.r++; return f.apply(this, arguments); };
  const o = XMLHttpRequest.prototype.open; XMLHttpRequest.prototype.open = function() { window.__sg.r++; return o.apply(this, arguments); }; }"""


def is_dev_host(url: str) -> bool:
    h = (urlparse(url).hostname or "").lower()
    if h in ("localhost", "127.0.0.1", "::1") or h.endswith((".localhost", ".test")):
        return True
    return bool(set(h.split(".")) & DEV_LABELS)


def _value(v: str) -> str:
    if isinstance(v, str) and v.startswith("$ENV:"):
        name = v[5:]
        if name not in os.environ:
            raise ValueError(f"environment variable {name} is not set")
        return os.environ[name]
    return v


def run_flow(base_url: str, steps: list[dict], shots_dir: str | None = None, width: int = 1280,
             step_timeout_ms: int = 8000, continue_on_fail: bool = False) -> dict:
    if not base_url.lower().startswith(("http://", "https://")):
        raise ValueError("base_url must be http(s)")
    bad = [s for s in steps if s.get("do") not in KINDS]
    if bad:
        raise ValueError(f"unknown step kind(s): {sorted({str(s.get('do')) for s in bad})}; allowed: {sorted(KINDS)}")
    from playwright.sync_api import sync_playwright  # after validation: bad input fails without a browser

    dev = is_dev_host(base_url)
    results: list[dict] = []
    runtime = {"console_errors": [], "page_errors": [], "failed_requests": [], "dialogs": []}
    findings: list[dict] = []
    with sync_playwright() as pw:
        browser = _launch(pw)
        try:
            page = browser.new_context(viewport={"width": width, "height": 900}).new_page()
            page.set_default_timeout(step_timeout_ms)
            page.on("console", lambda m: runtime["console_errors"].append(m.text[:200]) if m.type == "error" else None)
            page.on("pageerror", lambda e: runtime["page_errors"].append(str(e)[:200]))
            page.on("response", lambda r: runtime["failed_requests"].append(f"{r.status} {r.url[:100]}") if r.status >= 500 else None)

            def on_dialog(d):
                runtime["dialogs"].append(f"{d.type}: {d.message[:80]}")
                d.dismiss()
            page.on("dialog", on_dialog)
            for i, s in enumerate(steps):
                t0, rec = time.time(), {"i": i, "do": s["do"], "target": s.get("target") or s.get("url"), "ok": True}
                try:
                    _step(page, s, base_url, dev, shots_dir, rec, findings)
                except Exception as e:  # real error text, trimmed
                    rec["ok"], rec["error"] = False, f"{type(e).__name__}: {str(e).splitlines()[0][:220]}"
                    if shots_dir:
                        Path(shots_dir).mkdir(parents=True, exist_ok=True)
                        p = str(Path(shots_dir) / f"fail-step{i}.png")
                        try:
                            page.screenshot(path=p)
                            rec["screenshot"] = p
                        except Exception:
                            pass  # a failed step is already recorded; the screenshot is only extra evidence
                rec["ms"] = round((time.time() - t0) * 1000)
                results.append(rec)
                if not rec["ok"] and not continue_on_fail:
                    break
            final_url = page.url
        finally:
            browser.close()
    failed = [r for r in results if not r["ok"]]
    if runtime["page_errors"]:
        findings.append({"rule": "script-error", "severity": "error", "message": "Uncaught script exception during the flow.", "evidence": runtime["page_errors"][:3]})
    if runtime["failed_requests"]:
        findings.append({"rule": "failed-requests", "severity": "error", "message": "Server errors (5xx) during the flow.", "evidence": runtime["failed_requests"][:4]})
    if runtime["dialogs"]:
        findings.append({"rule": "alert-as-feature", "severity": "warn", "message": "alert/confirm/prompt fired: a native dialog is not a finished UI.", "evidence": runtime["dialogs"][:3]})
    if runtime["console_errors"]:
        findings.append({"rule": "console-errors", "severity": "warn", "message": f"{len(runtime['console_errors'])} console error(s) during the flow.", "evidence": runtime["console_errors"][:3]})
    blocking = [f for f in findings if f["severity"] == "error"] + [
        {"rule": "step-failed", "severity": "error", "message": f"Step {r['i']} ({r['do']} {r['target']}) failed.", "evidence": [r.get("error", "")]} for r in failed]
    return {"verdict": "FAIL" if blocking else "PASS", "steps": results, "passed": len(results) - len(failed), "total": len(steps),
            "ran": len(results), "findings": findings, "blocking": blocking, "final_url": final_url, "dev_host": dev,
            "not_checked": ["Steps after the first failure (unless continue_on_fail)", "Real payment/login with live credentials: use a test mode or staging"]}


def _step(page, s, base, dev, shots_dir, rec, findings):
    do = s["do"]
    tgt = s.get("target")
    if do == "goto":
        url = s.get("url", "")
        full = url if url.startswith("http") else base.rstrip("/") + "/" + url.lstrip("/")
        page.goto(full, wait_until="load")
        page.evaluate(_PROBE)
    elif do == "fill":
        el = page.locator(tgt).first
        attrs = " ".join(str(el.get_attribute(a) or "") for a in ("type", "name", "autocomplete", "id"))
        if SENSITIVE.search(attrs) and not dev:
            raise PermissionError("refused: password/card-like field on a non-dev host. Use localhost or a staging/test host.")
        el.fill(_value(s.get("value", "")))
    elif do == "click":
        page.evaluate(_PROBE)
        before_url = page.url
        page.evaluate("() => { window.__sg.m = 0; window.__sg.r = 0; }")
        page.locator(tgt).first.click()
        page.wait_for_timeout(int(s.get("settle_ms", 900)))
        try:
            changed = page.url != before_url or page.evaluate("() => window.__sg.m + window.__sg.r") > 0
        except Exception:  # page navigated and the probe is gone: that is a change
            changed = True
        if not changed and s.get("expect_change", True):
            rec["ok"] = False
            rec["error"] = "DeadClick: no navigation, no DOM change, no network request after click"
            findings.append({"rule": "dead-click", "severity": "error", "message": f"Clicking {tgt!r} did nothing.", "evidence": [tgt]})
    elif do == "press":
        page.keyboard.press(s["value"])
        page.wait_for_timeout(300)
    elif do == "select":
        page.locator(tgt).first.select_option(_value(s["value"]))
    elif do == "wait_for":
        page.locator(tgt).first.wait_for(state="visible")
    elif do == "expect_visible":
        if not page.locator(tgt).first.is_visible():
            raise AssertionError(f"not visible: {tgt}")
    elif do == "expect_text":
        page.get_by_text(s["value"], exact=False).first.wait_for(state="visible")
    elif do == "expect_not_text":
        page.wait_for_timeout(300)
        if page.get_by_text(s["value"], exact=False).count():
            raise AssertionError(f"unexpected text present: {s['value']!r}")
    elif do == "expect_url":
        page.wait_for_url(re.compile(s["value"]))
    elif do == "screenshot":
        Path(shots_dir or ".").mkdir(parents=True, exist_ok=True)
        rec["screenshot"] = str(Path(shots_dir or ".") / f"{s.get('name', 'shot')}.png")
        page.screenshot(path=rec["screenshot"])
