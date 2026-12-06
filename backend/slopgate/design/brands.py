"""Real brand marks for brands the page itself names.

brands.json is a ~250-brand subset of simple-icons (icon data CC0 1.0; the names and logos stay trademarks of
their owners and are used only to identify a product the page names). Matching is exact: the brand title,
case-sensitive, on word boundaries, never after "unlike / vs / alternative to / instead of ...". A brand the
text does not name is never returned.
"""
from __future__ import annotations

import html as htmlmod
import json
import re
from functools import lru_cache
from pathlib import Path

MAX_MARKS = 8
# titles that are also ordinary words: only count them when they do not start a sentence
_AMBIGUOUS = {"React", "Rust", "Stripe", "Apple", "Loom", "Sentry", "Babel", "Framer", "Paddle", "Resend", "Notion",
              "Elixir", "Basecamp", "Prettier", "Postman", "Sonos", "Hugo", "Gatsby", "Sanity", "Bun", "Pocket"}
_NEGATED = re.compile(r"(?:unlike|vs\.?|versus|alternatives?\s+to|instead\s+of|rather\s+than|better\s+than|replaces?)\s+$",
                      re.I)


@lru_cache(maxsize=1)
def _icons() -> list[dict]:
    data = json.loads((Path(__file__).with_name("brands.json")).read_text(encoding="utf8"))
    return sorted(data["icons"], key=lambda i: -len(i["title"]))  # longest first: "Google Chrome" before "Google"


def find(texts: list[str]) -> list[dict]:
    """Brands named in `texts`, in order of first appearance, at most MAX_MARKS, each once."""
    out: dict[str, tuple[int, int, dict]] = {}
    for ti, text in enumerate(texts):
        taken: list[tuple[int, int]] = []
        for ic in _icons():
            if ic["slug"] in out:
                continue
            pat = r"(?<![\w.\-])" + re.escape(ic["title"]) + r"(?!\w)"
            for m in re.finditer(pat, text):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                if _NEGATED.search(text[max(0, m.start() - 24): m.start()]):
                    continue
                if ic["title"] in _AMBIGUOUS and not re.search(r"[a-z,;:]\s+$", text[max(0, m.start() - 3): m.start()]):
                    continue
                taken.append((m.start(), m.end()))
                out[ic["slug"]] = (ti, m.start(), ic)
                break
    return [v[2] for v in sorted(out.values(), key=lambda v: (v[0], v[1]))][:MAX_MARKS]


def mark(icon: dict) -> str:
    """Inline SVG, monochrome (currentColor), with an accessible name."""
    t = htmlmod.escape(icon["title"], quote=True)
    return (f'<svg class="bm__i" viewBox="0 0 24 24" role="img" aria-label="{t}" focusable="false">'
            f'<title>{t}</title><path fill="currentColor" d="{icon["path"]}"/></svg>')


def row(icons: list[dict]) -> str:
    return f'<div class="bm">{"".join(mark(i) for i in icons)}</div>' if icons else ""
