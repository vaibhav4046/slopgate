"""The AI "house style": the look most model-built landing pages share, counted as tells.

Where the list comes from (measured, not guessed): 24 landing pages that Claude Haiku built on its own, plus 24
where it redesigned its own page with no tools, read by eye and with Impeccable's detector. Nearly every page
had the same look: a warm off-white background, a serif headline with one italic accent word, a small
uppercase letter-spaced kicker above the h1, a primary pill button beside a ghost pill button, and a default
or system font. Each is fine alone; together they are why people can tell a model made the page.

house_tells(html) reads the page's own CSS with the design linter's cascade (no browser, no network) and returns
one finding per tell found, each with a fix. Pages with no CSS of their own get no CSS-based tells.
"""
from __future__ import annotations

import math
import re

from .color import parse_color
from .lint import DEFAULT_STACKS, Doc, Node, _descendants, _first_family, _short
from .styles import FONTS

TELLS: dict[str, tuple[str, str]] = {
    "italic-accent-headline": (
        "Serif headline with one italic accent word, the most common generated-page headline.",
        "Set the whole headline upright in one style; get emphasis from size, weight, colour on a whole line, or "
        "line breaks, not one italic word."),
    "kicker-above-h1": (
        "Small uppercase letter-spaced label (a kicker) directly above the h1.",
        "Delete the kicker; put that fact in the headline, the sentence under it, or the page header."),
    "warm-offwhite-bg": (
        "Warm off-white page background (the generated-page cream).",
        "Use the background your art direction picked: a cool or neutral white, a tinted ground, or a dark one. "
        "Keep cream only when the style itself is about paper."),
    "pill-pair-hero": (
        "Two pill buttons side by side in the hero (primary + ghost).",
        "Keep one primary action in the hero; make the second a plain text link, or move it out of the hero. "
        "Use the style's own button shape."),
    "default-font": (
        "Headline or body set in a default or system font.",
        "Load the display and body faces from your art direction with one Google Fonts <link> and use them."),
}

_SERIFS = {name.lower() for name, (kind, _, _) in FONTS.items() if kind == "serif"} | {
    "fraunces", "iowan old style", "georgia", "times new roman", "times", "palatino", "palatino linotype",
    "playfair display", "instrument serif", "dm serif display", "dm serif text", "cormorant", "cormorant garamond",
    "eb garamond", "garamond", "libre baskerville", "baskerville", "lora", "merriweather", "newsreader",
    "source serif 4", "source serif pro", "crimson pro", "crimson text", "spectral", "literata", "bodoni moda",
    "young serif", "gloock", "noto serif", "pt serif", "ui-serif", "serif"}
_SYSTEM = set(DEFAULT_STACKS) | {"inter", "roboto", "open sans", "arial", "helvetica", "ui-sans-serif", "system-ui",
                                 "-apple-system", "segoe ui", "iowan old style", "georgia", "palatino", "palatino linotype",
                                 "times", "times new roman"}
_KICKER_CLASS = re.compile(r"eyebrow|kicker|overline|pretitle|pre-title|tagline|superhead|label", re.I)
_BUTTONISH = re.compile(r"btn|button|cta", re.I)
_PILL_CLASS = re.compile(r"pill|rounded-full", re.I)


def oklch_of(rgb) -> tuple[float, float, float]:
    """sRGB (0-255) -> OKLCH (L 0-1, C, hue degrees)."""
    lin = [((c / 255 + 0.055) / 1.055) ** 2.4 if c / 255 > 0.04045 else c / 255 / 12.92 for c in rgb[:3]]
    l_, m_, s_ = (math.copysign(abs(v) ** (1 / 3), v) for v in (
        0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2],
        0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2],
        0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def is_warm_offwhite(color: str) -> bool:
    """Light (OKLCH L >= .9), faintly tinted (C .004-.06), warm hue (40-110 deg): the generated-page cream."""
    rgb = parse_color(color or "")
    if rgb is None or (len(rgb) > 3 and rgb[3] < 0.9):
        return False
    L, C, h = oklch_of(rgb)
    return L >= 0.9 and 0.004 <= C <= 0.06 and 40 <= h <= 110


def _family(d: Doc, n: Node) -> str | None:
    stack = d.get(n, "font-family")
    return _first_family(stack) if stack else None


def _is_serif(d: Doc, n: Node) -> bool:
    stack = (d.get(n, "font-family") or "").lower()
    if not stack:
        return False
    first = _first_family(stack)
    return first in _SERIFS or (first not in _SYSTEM and bool(re.search(r"(?<!sans-)\bserif\b", stack))
                                and "sans-serif" not in stack)


def _italic(d: Doc, n: Node) -> bool:
    style = (d.get(n, "font-style") or "").strip().lower()
    return style.startswith(("italic", "oblique")) if style else n.tag in ("em", "i")


def _visible(d: Doc, tags: tuple[str, ...]) -> list[Node]:
    return [n for n in d.find(*tags) if not d.hidden(n)]


def _accent_headline(d: Doc) -> list[str]:
    out = []
    for h in _visible(d, ("h1", "h2")):
        if not _is_serif(d, h) or _italic(d, h):
            continue  # a fully italic heading is a different choice, not the one-accent-word tell
        words = [_short(c.full_text(), 30) for c in _descendants(h) if c.tag in ("em", "i", "span") and c.full_text() and _italic(d, c)]
        if words:
            out.append(f'{h.tag}: "{words[0]}"')
    return out[:3]


def selector(n: Node) -> str:
    """A CSS selector for one element: tag, id or classes."""
    if n.attrs.get("id") and re.fullmatch(r"[A-Za-z][\w-]*", n.attrs["id"]):
        return f"{n.tag}#{n.attrs['id']}"
    classes = [c for c in sorted(n.classes) if re.fullmatch(r"-?[A-Za-z_][\w-]*", c)]
    return n.tag + "".join(f".{c}" for c in classes)


def _kicker(d: Doc) -> list[str]:
    n = kicker_node(d)
    return [_short(n.full_text(), 40)] if n is not None else []


def kicker_node(d: Doc) -> Node | None:
    h1 = _visible(d, ("h1",))
    if not h1 or h1[0].parent is None:
        return None
    sibs = [c for c in h1[0].parent.children if c.tag not in ("script", "style", "template") and not d.hidden(c)]
    k = sibs.index(h1[0]) if h1[0] in sibs else 0
    if not k:
        return None
    prev = sibs[k - 1]
    text = prev.full_text()
    if not text or len(text) > 60 or prev.tag in ("nav", "img", "svg", "picture", "figure"):
        return None
    named = any(_KICKER_CLASS.search(c) for c in prev.classes)
    upper = (d.get(prev, "text-transform") or "").strip().lower() == "uppercase" or (text.upper() == text and re.search(r"[A-Z]{3}", text))
    spacing = (d.length(d.get(prev, "letter-spacing") or "", d.font_px(prev)) or (0, 0))[1] >= 0.8
    small = d.font_px(prev)[1] <= 16
    return prev if named or (small and (upper or spacing)) else None


def _page_bg(d: Doc) -> str | None:
    for tag in ("body", "html"):
        for n in d.find(tag):
            v = d.get(n, "background-color", inherit=False)
            if v and parse_color(v) is not None:
                return v
    root = d.declared(d.top)
    return next((root[k] for k in ("--bg", "--background", "--color-bg", "--paper", "--surface") if k in root), None)


def _warm_bg(d: Doc, allow_bg: str | None) -> list[str]:
    bg = _page_bg(d)
    if not bg or not is_warm_offwhite(bg):
        return []
    if allow_bg and parse_color(bg) == parse_color(allow_bg):
        return []  # the art direction chose this ground on purpose
    return [bg.strip()]


def _pill(d: Doc, n: Node) -> bool:
    if any(_PILL_CLASS.search(c) for c in n.classes):
        return True
    raw = (d.get(n, "border-radius", inherit=False) or d.get(n, "border-top-left-radius", inherit=False) or "").strip().lower()
    if not raw:
        return False
    first = raw.split()[0]
    if first.endswith("%"):
        return float(re.sub(r"[^\d.]", "", first) or 0) >= 25
    px = d.length(first, d.font_px(n))
    return bool(px and px[1] >= 20)


def _is_button(d: Doc, n: Node) -> bool:
    return n.tag == "button" or (n.tag == "a" and (any(_BUTTONISH.search(c) for c in n.classes) or n.attrs.get("role") == "button"
                                                   or any(k.startswith("padding") for k in d.declared(n))))


def _hero(d: Doc) -> Node | None:
    h1 = _visible(d, ("h1",))
    if not h1:
        return None
    return next((a for a in h1[0].ancestors() if a.tag in ("section", "header", "main")), h1[0].parent)


def pill_pair_nodes(d: Doc) -> tuple[Node, Node] | None:
    hero = _hero(d)
    if hero is None:
        return None
    for parent in [hero, *(c for c in _descendants(hero))]:
        kids = [c for c in parent.children if not d.hidden(c)]
        for a, b in zip(kids, kids[1:]):
            if _is_button(d, a) and _is_button(d, b) and _pill(d, a) and _pill(d, b):
                return a, b
    return None


def _pill_pair(d: Doc) -> list[str]:
    pair = pill_pair_nodes(d)
    return [f'"{_short(pair[0].full_text(), 24)}" + "{_short(pair[1].full_text(), 24)}"'] if pair else []


def _default_font(d: Doc) -> list[str]:
    found = []
    for tag in ("h1", "body"):
        nodes = _visible(d, (tag,))
        fam = _family(d, nodes[0]) if nodes else None
        if fam and fam in _SYSTEM:
            found.append(f"{tag}: {fam}")
    return found


def house_tells(html: str, allow_bg: str | None = None) -> list[dict]:
    """[{id, message, fix, evidence}] for each house-style tell on the page. allow_bg: a background the brief chose."""
    d = Doc(html or "")
    has_css = bool(d.css_raw.strip()) or any("style" in n.attrs for n in d.nodes)
    checks = [("kicker-above-h1", _kicker)]
    if has_css:
        checks += [("italic-accent-headline", _accent_headline), ("warm-offwhite-bg", lambda x: _warm_bg(x, allow_bg)),
                   ("pill-pair-hero", _pill_pair), ("default-font", _default_font)]
    out = []
    for tell_id, fn in checks:
        evidence = fn(d)
        if evidence:
            message, fix = TELLS[tell_id]
            out.append({"id": tell_id, "message": message, "fix": fix, "evidence": evidence})
    return out
