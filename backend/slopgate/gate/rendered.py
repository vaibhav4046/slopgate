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


def render(url: str | None = None, html: str | None = None, widths=WIDTHS,
           shots_dir: str | None = None, timeout_ms: int = 25000) -> dict:
    """Return {'facts': {...}, 'runtime': {...}, 'overflow': {width: bool}, 'shots': [...]}."""
    from playwright.sync_api import sync_playwright

    if bool(url) == bool(html):
        raise ValueError("pass exactly one of url or html")
    runtime = {"console_errors": [], "page_errors": [], "failed_requests": [], "main_status": None}
    overflow: dict[int, bool] = {}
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
                    page.on("pageerror", lambda e: runtime["page_errors"].append(str(e)[:200]))
                    page.on("response", lambda r: runtime["failed_requests"].append(f"{r.status} {r.url[:120]}") if r.status >= 400 else None)
                if url:
                    resp = page.goto(url, wait_until="load", timeout=timeout_ms)
                    if w == widths[0] and resp:
                        runtime["main_status"] = resp.status
                else:
                    page.set_content(html, wait_until="load")
                page.wait_for_timeout(600)
                overflow[w] = bool(page.evaluate("document.documentElement.scrollWidth > innerWidth + 2"))
                if w == widths[0]:
                    facts = page.evaluate(_FACTS_JS)
                if shots_dir:
                    Path(shots_dir).mkdir(parents=True, exist_ok=True)
                    p = str(Path(shots_dir) / f"w{w}.png")
                    page.screenshot(path=p, full_page=False)
                    shots.append(p)
                ctx.close()
        finally:
            browser.close()
    return {"facts": facts, "runtime": runtime, "overflow": overflow, "shots": shots}
