"""Render a page in a real browser at 3 widths and return measured facts.

This is what makes the gate evasion-resistant: it reads computed styles and
layout, not the HTML text, so swapping Inter for Geist or purple for teal
does not hide a template.
"""
from __future__ import annotations

from pathlib import Path

_FACTS_JS = (Path(__file__).with_name("facts.js")).read_text(encoding="utf8")
WIDTHS = (1440, 768, 390)


def _launch(pw):
    """Default launch; if the pinned build is missing, reuse any installed Chromium (no download)."""
    import glob
    import os
    exe = os.environ.get("SLOPGATE_CHROMIUM")
    if not exe:
        try:
            return pw.chromium.launch()
        except Exception:
            base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright") if os.name == "nt" else os.path.expanduser("~/.cache/ms-playwright")
            found = sorted(glob.glob(os.path.join(base, "chromium-*", "chrome-*", "chrome*")), reverse=True)
            found = [f for f in found if os.path.isfile(f) and f.lower().endswith(("chrome.exe", "/chrome"))]
            if not found:
                raise
            exe = found[0]
    return pw.chromium.launch(executable_path=exe)


# How far a user can really scroll sideways, in px. Being wider than the viewport is not enough:
# a page that clips (overflow-x: hidden/clip on html or body) cannot scroll, so a wide carousel inside it is fine.
# ponytail: iOS Safari can still pan a body-only overflow-x: hidden page; add a WebKit run if that matters.
SIDEWAYS_PX_JS = """() => { const d = document.documentElement, y = window.scrollY;
  const clips = e => e && ['hidden', 'clip'].includes(getComputedStyle(e).overflowX);
  if (clips(d) || clips(document.body)) return 0;
  window.scrollTo(1e6, y); const moved = Math.round(window.scrollX); window.scrollTo(0, y); return moved; }"""

# Names the elements that push the page wider than the viewport, so the fix is one look away.
_OVERFLOW_JS = r"""() => { const W = document.documentElement.clientWidth, out = [];
  document.querySelectorAll('body *').forEach(e => { const r = e.getBoundingClientRect();
    if (r.width > 0 && r.right > W + 2) { const c = typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '';
      out.push(e.tagName.toLowerCase() + c + ' (right edge ' + Math.round(r.right) + 'px, viewport ' + W + 'px) "' + (e.textContent || '').trim().slice(0, 28) + '"'); } });
  return out.slice(0, 5); }"""


def _describe_error(e) -> str:
    """Message plus the top stack frames, so a script error points at a file and line, not just its text."""
    msg = str(e).strip().splitlines()[0][:160] if str(e).strip() else type(e).__name__
    frames = [ln.strip() for ln in (getattr(e, "stack", None) or "").splitlines() if ln.strip().startswith("at ")][:2]
    return msg + ("  |  " + "  <-  ".join(frames) if frames else "")[:260]


def _on_response(r, runtime: dict) -> None:
    if r.status >= 400:
        runtime["failed_requests"].append(f"{r.status} {r.url[:120]}")
        return
    try:
        kind = r.request.resource_type
        ctype = (r.headers.get("content-type") or "").lower()
    except Exception:
        return
    if kind in ("script", "stylesheet") and "text/html" in ctype:
        runtime["mime_mismatch"].append(f"{kind} {r.url[:120]} came back as text/html")


def _eval(page, js: str):
    """page.evaluate with one retry: sites that redirect or hydrate right after load can destroy the execution
    context (or have no <body> yet) at the moment of the first call."""
    try:
        return page.evaluate(js)
    except Exception:  # noqa: BLE001 - Playwright raises plain Error subclasses for these
        page.wait_for_load_state("domcontentloaded")
        page.wait_for_timeout(1500)
        return page.evaluate(js)


def render(url: str | None = None, html: str | None = None, widths=WIDTHS,
           shots_dir: str | None = None, timeout_ms: int = 25000) -> dict:
    """Return {'facts': {...}, 'runtime': {...}, 'overflow': {width: bool}, 'shots': [...]}."""
    from playwright.sync_api import sync_playwright

    if bool(url) == bool(html):
        raise ValueError("pass exactly one of url or html")
    runtime = {"console_errors": [], "page_errors": [], "failed_requests": [], "mime_mismatch": [], "main_status": None}
    overflow: dict[int, bool] = {}
    culprits: dict[int, list[str]] = {}
    shots: list[str] = []
    facts: dict = {}
    with sync_playwright() as pw:
        browser = _launch(pw)
        try:
            for w in widths:
                ctx = browser.new_context(viewport={"width": w, "height": 900})
                page = ctx.new_page()
                if w == widths[0]:
                    page.on("console", lambda m: runtime["console_errors"].append(m.text[:200]) if m.type == "error" else None)
                    page.on("pageerror", lambda e: runtime["page_errors"].append(_describe_error(e)))
                    page.on("response", lambda r: _on_response(r, runtime))
                if url:
                    resp = page.goto(url, wait_until="load", timeout=timeout_ms)
                    if w == widths[0] and resp:
                        runtime["main_status"] = resp.status
                else:
                    page.set_content(html, wait_until="load")
                page.wait_for_timeout(600)
                overflow[w] = _eval(page, SIDEWAYS_PX_JS) > 2
                if overflow[w]:
                    culprits[w] = _eval(page, _OVERFLOW_JS)
                if w == widths[0]:
                    facts = _eval(page, _FACTS_JS)
                if shots_dir:
                    Path(shots_dir).mkdir(parents=True, exist_ok=True)
                    p = str(Path(shots_dir) / f"w{w}.png")
                    page.screenshot(path=p, full_page=False)
                    shots.append(p)
                ctx.close()
        finally:
            browser.close()
    return {"facts": facts, "runtime": runtime, "overflow": overflow, "overflow_culprits": culprits, "shots": shots}
