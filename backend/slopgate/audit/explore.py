"""Click every visible button like a curious user (two levels deep) and measure
what each click really did; plus a page-weight and speed reading."""
from __future__ import annotations

from .probes import RISKY, SUCCESS, is_app_request

# counts DOM mutations and clipboard writes so "nothing visible happened" can be told apart from "it copied"
_WATCH = """() => { if (window.__sga) return; window.__sga = {m: 0, clip: 0};
  new MutationObserver(l => { window.__sga.m += l.length; }).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  if (navigator.clipboard && navigator.clipboard.writeText) { const w = navigator.clipboard.writeText.bind(navigator.clipboard);
    navigator.clipboard.writeText = (t) => { window.__sga.clip++; return w(t).catch(() => {}); }; }
  const ex = document.execCommand.bind(document); document.execCommand = (c, ...a) => { if (c === 'copy') window.__sga.clip++; return ex(c, ...a); }; }"""
_LABELS = """() => [...document.querySelectorAll('button, [role=button]')]
  .filter(e => e.offsetParent !== null && !e.disabled)
  .map(e => (e.innerText || e.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ')).filter(Boolean)"""


def _labels(page) -> list[str]:
    return list(dict.fromkeys(page.evaluate(_LABELS)))


def _lines(page) -> set[str]:
    return {" ".join(x.split()) for x in page.evaluate("() => document.body.innerText").splitlines() if x.strip()}


def _click(page, label: str, path: list[str], settle_ms: int) -> dict:
    page.evaluate(_WATCH)
    page.evaluate("() => { window.__sga.m = 0; window.__sga.clip = 0; }")
    reqs: list[str] = []
    errs: list[str] = []
    on_req = lambda r: reqs.append(f"{r.method} {r.url[:120]}") if is_app_request(r.url, r.method, page.url) else None
    on_con = lambda m: errs.append(m.text[:160]) if m.type == "error" else None
    page.on("request", on_req)
    page.on("console", on_con)
    before_url, before = page.url, _lines(page)
    rec = {"path": path, "clicked": False}
    try:
        loc = page.locator("button, [role=button]").filter(has_text=label)
        if not loc.count():  # icon-only control: its label came from aria-label, not text
            q = label.replace("\\", "\\\\").replace('"', '\\"')
            loc = page.locator(f'button[aria-label="{q}"], [role=button][aria-label="{q}"]')
        loc.first.click(timeout=4000)
        rec["clicked"] = True
        page.wait_for_timeout(settle_ms)
        w = page.evaluate("() => window.__sga || {m: 0, clip: 0}")
    except Exception as e:  # report the real reason the click could not happen
        rec["error"] = f"{type(e).__name__}: {str(e).splitlines()[0][:160]}"
        w = {"m": 0, "clip": 0}
    finally:
        page.remove_listener("request", on_req)
        page.remove_listener("console", on_con)
    new_lines = sorted(_lines(page) - before) if rec["clicked"] else []
    rec.update({"url_changed": page.url != before_url, "dom_mutations": w.get("m", 0), "clipboard_writes": w.get("clip", 0),
                "app_requests": reqs, "console_errors": errs, "success_text": [x for x in new_lines if SUCCESS.search(x)][:3]})
    return rec


def explore(browser, url: str, max_clicks: int = 16, depth2: int = 4, settle_ms: int = 1500) -> dict:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.goto(url, wait_until="load")
    page.wait_for_timeout(800)
    first = _labels(page)
    ctx.close()
    clicks, skipped = [], [x for x in first if RISKY.search(x)]
    for label in [x for x in first if not RISKY.search(x)][:max_clicks]:
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        try:
            page.goto(url, wait_until="load")
            page.wait_for_timeout(800)
            rec = _click(page, label, [label], settle_ms)
            clicks.append(rec)
            if rec["clicked"] and not rec["url_changed"]:
                appeared = [x for x in _labels(page) if x not in first and not RISKY.search(x)]
                for l2 in appeared[:depth2]:
                    clicks.append(_click(page, l2, [label, l2], settle_ms))
        finally:
            ctx.close()
    return {"probe": "explore", "ran": True, "buttons_seen": len(first), "clicks": clicks, "skipped_risky": skipped}


WIDTHS = (375, 768, 1440)  # phone, tablet, desktop
HYDRATION = r"hydrat|did not match|server rendered|text content does not match"
# Measure whether the page really scrolls sideways, not whether something is wider than the
# viewport: a page that clips (overflow-x: hidden/clip on html or body) has wide children and no bug.
# ponytail: iOS Safari can still pan a body-only overflow-x: hidden page; add a WebKit run if that matters.
_OVERFLOW = """() => { const d = document.documentElement, cw = d.clientWidth, y = window.scrollY;
  const clips = e => e && ['hidden', 'clip'].includes(getComputedStyle(e).overflowX);
  window.scrollTo(1e6, y); const moved = Math.round(window.scrollX); window.scrollTo(0, y);
  const wide = [...document.querySelectorAll('body *')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.right > cw + 1; })
    .slice(0, 3).map(e => e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\\s+/)[0] : ''));
  return {overflow_px: (clips(d) || clips(document.body)) ? 0 : moved, wide}; }"""


def viewports(browser, url: str, widths=WIDTHS) -> dict:
    """Load at each width: sideways scroll, console errors, uncaught exceptions, hydration warnings."""
    import re
    out = []
    for w in widths:
        ctx = browser.new_context(viewport={"width": w, "height": 900})
        page = ctx.new_page()
        con, errs = [], []
        page.on("console", lambda m: con.append((m.type, m.text[:200])))
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        try:
            page.goto(url, wait_until="load")
            page.wait_for_timeout(1500)
            o = page.evaluate(_OVERFLOW)
        finally:
            ctx.close()
        out.append({"width": w, **o, "page_errors": errs,
                    "console_errors": [t for k, t in con if k == "error" and not re.search(HYDRATION, t, re.I)],
                    "hydration": [t for _, t in con if re.search(HYDRATION, t, re.I)]})
    return {"probe": "viewports", "ran": True, "results": out}


_PERF = """() => { const r = performance.getEntriesByType('resource'); const n = performance.getEntriesByType('navigation')[0];
  const by = {}; let total = n ? (n.transferSize || 0) : 0;
  for (const e of r) { by[e.initiatorType] = (by[e.initiatorType] || 0) + (e.transferSize || 0); total += e.transferSize || 0; }
  const big = [...r].sort((a, b) => (b.transferSize || 0) - (a.transferSize || 0)).slice(0, 5).map(e => ({url: e.name.slice(0, 120), bytes: e.transferSize || 0}));
  const calls = {}; for (const e of r) if (e.initiatorType === 'fetch' || e.initiatorType === 'xmlhttprequest') calls[e.name] = (calls[e.name] || 0) + 1;
  const dup = Object.entries(calls).filter(([, k]) => k > 1).map(([u, k]) => ({url: u.slice(0, 120), times: k}));
  return {requests: r.length + 1, transfer_bytes: total, by_type: by, largest: big, duplicate_calls: dup,
    dom_content_loaded_ms: n ? Math.round(n.domContentLoadedEventEnd) : null, load_ms: n ? Math.round(n.loadEventEnd) : null,
    dev_server: !!document.querySelector('script[src*="@vite/client"]') || !!(window.__NEXT_DATA__ && window.__NEXT_DATA__.buildId === 'development')}; }"""
_LCP = """() => new Promise(res => { let v = null;
  try { new PerformanceObserver(l => { const e = l.getEntries(); if (e.length) v = e[e.length - 1].startTime; })
    .observe({type: 'largest-contentful-paint', buffered: true}); } catch (e) {}
  setTimeout(() => res(v === null ? null : Math.round(v)), 600); })"""


def perf(browser, url: str) -> dict:
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errs, page_errs, failed = [], [], []
    page.on("console", lambda m: errs.append(m.text[:160]) if m.type == "error" else None)
    page.on("pageerror", lambda e: page_errs.append(str(e)[:160]))
    page.on("response", lambda r: failed.append(f"{r.status} {r.url[:120]}") if r.status >= 400 else None)
    try:
        page.goto(url, wait_until="load")
        page.wait_for_timeout(2000)
        m = page.evaluate(_PERF)
        m["lcp_ms"] = page.evaluate(_LCP)
    finally:
        ctx.close()
    m.update({"probe": "perf", "ran": True, "console_errors": errs, "page_errors": page_errs, "failed_responses": failed})
    return m
