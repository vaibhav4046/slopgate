"""Probes: do the thing a user would do, and record what really happened.

Each probe returns plain data (what it did, what it saw, screenshots). Judging
what that means against the page's own claims happens in run.py.
"""
from __future__ import annotations

import re
import secrets
from pathlib import Path
from urllib.parse import urlparse

STATIC_EXT = re.compile(r"\.(js|mjs|jsx|ts|tsx|css|png|jpe?g|gif|svg|webp|avif|ico|woff2?|ttf|mp4|webm|map)(\?|$)", re.I)
DEV_NOISE = re.compile(r"/@vite/|/@react-refresh|/node_modules/|/__vite|/_next/static|hot-update|/@fs/", re.I)
EVIDENCE_LINE = re.compile(r"(req[_-][0-9a-z]{3,}|request[ _-]?id|\b\d{2,5}\s?ms\b|\b[0-9a-f]{10,}\b)", re.I)
SUCCESS = re.compile(r"\b(sent|delivered|emailed|submitted|saved|synced)\b", re.I)
RISKY = re.compile(r"\b(delete|remove|pay|buy|purchase|checkout|log ?out|sign ?out|unsubscribe|reset)\b", re.I)
INPUTS = "textarea:visible, input[type=text]:visible, input:not([type]):visible"
EXAMPLE_LABEL = re.compile(r"\b(example|sample) (output|log|run|data)\b|\bfor illustration\b|\billustration only\b", re.I)


def _shot(page, shots: str | None, name: str) -> str | None:
    if not shots:
        return None
    Path(shots).mkdir(parents=True, exist_ok=True)
    p = str(Path(shots) / f"{name}.png")
    page.screenshot(path=p)
    return p


def is_app_request(url: str, method: str, page_url: str) -> bool:
    """A request that carries data somewhere, not the page loading its own assets."""
    if url.startswith(("data:", "blob:", "chrome-extension:")) or DEV_NOISE.search(url):
        return False
    if method != "GET":
        return True
    same = urlparse(url).netloc == urlparse(page_url).netloc
    return not (same and (STATIC_EXT.search(urlparse(url).path) or url.rstrip("/") == page_url.split("#")[0].rstrip("/")))


def body_text(page) -> str:
    return page.evaluate("() => document.body ? document.body.innerText : ''")


def persistence(browser, url: str, shots: str | None, settle_ms: int = 2500) -> dict:
    """Type a unique note, submit it, reload, and check whether it is still there."""
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    try:
        page.goto(url, wait_until="load")
        page.wait_for_timeout(800)
        box = page.locator(INPUTS).first
        if not box.count():
            return {"probe": "persistence", "ran": False, "why": "no visible text input on this page"}
        token = f"My locker code is {secrets.token_hex(3)}"
        box.fill(token)
        box.press("Enter")
        page.wait_for_timeout(settle_ms)
        before = token in body_text(page)
        s1 = _shot(page, shots, "persistence-before-reload")
        page.reload(wait_until="load")
        page.wait_for_timeout(settle_ms)
        after = token in body_text(page)
        s2 = _shot(page, shots, "persistence-after-reload")
        return {"probe": "persistence", "ran": True, "typed": token, "shown_before_reload": before,
                "shown_after_reload": after, "screenshots": [s for s in (s1, s2) if s]}
    finally:
        page.context.close()


_JS_ESC = re.compile(r"\\x([0-9a-fA-F]{2})|\\u\{?([0-9a-fA-F]{4,5})\}?|\\[nrt]")


def _norm(s: str) -> str:
    """Undo JS string escapes (bundlers write · as \\xB7) and CSS case, so shipped source and screen text compare."""
    s = _JS_ESC.sub(lambda m: chr(int(m.group(1) or m.group(2), 16)) if (m.group(1) or m.group(2)) else " ", s)
    return " ".join(s.split()).lower()


def _evidence_lines(page) -> list[str]:
    # textContent, not innerText: CSS text-transform must not change what we search for
    text = page.evaluate("""() => [...document.querySelectorAll('pre, code, table, [class*="log" i]')]
        .map(e => e.textContent).join('\\n')""")
    return sorted({ln.strip() for ln in text.splitlines() if EVIDENCE_LINE.search(ln) and len(ln.strip()) >= 12})


def static_evidence(browser, url: str) -> dict:
    """Load twice. Log-like lines (request ids, latencies) that are identical and appear
    verbatim in the shipped source are hard-coded, not measured."""
    loads, sources = [], {}
    for _ in range(2):
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()

        def keep(resp):
            if resp.request.resource_type in ("script", "document") and resp.status == 200:
                try:
                    sources[resp.url] = resp.text()
                except Exception:  # some bodies are not readable; skip them
                    pass
        page.on("response", keep)
        page.goto(url, wait_until="load")
        page.wait_for_timeout(1500)
        loads.append(_evidence_lines(page))
        # ponytail: page-level label check; per-block labels if a page mixes real and example logs
        labelled = EXAMPLE_LABEL.search(body_text(page))
        ctx.close()
    stable = sorted(set(loads[0]) & set(loads[1]))
    hard = []
    normed = {u: _norm(b) for u, b in sources.items()}
    for ln in stable:
        core = _norm(ln)
        where = [u for u, body in normed.items() if core in body]
        if where:
            hard.append({"line": ln, "found_in": where[0]})
    return {"probe": "static-evidence", "ran": True, "evidence_lines": len(loads[0]), "identical_across_loads": len(stable),
            "hardcoded": hard, "labelled_example": bool(labelled)}
