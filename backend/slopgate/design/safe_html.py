"""Guard for untrusted HTML before it goes into html.parser (shared by the content extractor and the linter).

A "<" that no ">" follows before the next "<" starts no real tag. CPython's html.parser (3.13.3, before its 2025
fix) re-scans the whole remainder for each such "<" when the input ends, which is quadratic: 300 KB of "<a " ran
for minutes. Only a page with hundreds of them is hostile, so only then are they made plain text; a normal page
(even one with a "<" inside an attribute value) is returned untouched.
"""
from __future__ import annotations

import re

_STRAY_LT = re.compile(r"<(?![^<>]{0,2000}>)")  # linear: each scan stops at the next "<" or ">"
STRAY_LT_LIMIT = 200


CHUNK = 65_536


def defuse(html: str) -> str:
    if len(_STRAY_LT.findall(html)) < STRAY_LT_LIMIT:
        return html
    return _STRAY_LT.sub("&lt;", html)


def feed(parser, html: str, enough) -> None:
    """Feed `parser` the defused page in chunks and stop once `enough()` says the caller's cap is reached, so a
    300 KB tag-dense input costs the work of its first few thousand elements, not all of them."""
    html = defuse(html)
    for i in range(0, len(html), CHUNK):
        parser.feed(html[i:i + CHUNK])
        if enough():
            break
    parser.close()
