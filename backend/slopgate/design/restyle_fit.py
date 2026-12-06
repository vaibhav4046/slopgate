"""Hero headline fit for restyle: cap the h1 so it wraps to at most four lines at 390px and 1440px wide, and so the
hero's buttons stay in the first 1440x900 screen. At 1440 it aims for three lines when that keeps at least three
quarters of the size.

Nothing is measured in a browser here. The h1's box is estimated from the CSS lint sees (max-width, padding and
the grid track or flex share of every ancestor; lint applies min-width media rules, so this is the desktop
layout), its glyph width from the display face (average advance per character, in em), and the line count from a
greedy word wrap. The cap is written as one clamp() so the size still scales between the two widths.
"""
from __future__ import annotations

import math
import re

from .lint import Doc, Node, _split_top

MAX_LINES = 4
WIDE_LINES = 3  # preferred at 1440
FOLD = 900.0
SLACK = 48.0  # px kept free below the buttons: the layout estimate runs short by up to about this much
# average advance per character (letters and spaces) in em at weight 600, measured in Chromium over five hero
# headlines; unknown faces use the kind's default
_GLYPH = {"young serif": 0.506, "newsreader": 0.451, "instrument serif": 0.345, "literata": 0.503, "fraunces": 0.490,
          "familjen grotesk": 0.441, "bricolage grotesque": 0.486, "archivo": 0.460, "ibm plex mono": 0.600,
          "public sans": 0.475, "source sans 3": 0.436, "hanken grotesk": 0.457, "figtree": 0.462, "albert sans": 0.469}
SAFETY = 1.1  # a short headline's words run wider than the average (round letters, few spaces)


def glyph_em(d: Doc, n: Node) -> float:
    stack = (d.get(n, "font-family") or "").lower()
    fam = _split_top(stack, ",")[0].strip().strip("\"'") if stack else ""
    em = _GLYPH.get(fam) or (0.6 if "mono" in stack else 0.48)
    w = re.match(r"\d+", d.get(n, "font-weight") or "")
    em *= 1.03 if (w and int(w.group(0)) >= 650) or (d.get(n, "font-weight") or "") == "bold" else 1.0
    return em * SAFETY * (1.2 if (d.get(n, "text-transform") or "") == "uppercase" else 1.0)


def _split_ops(e: str, ops: str) -> list[str]:
    """Split at top-level binary operators in `ops` (written with spaces around them in CSS)."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(e):
        ch = e[i]
        depth += ch == "("
        depth -= ch == ")"
        if depth == 0 and ch in ops and i and e[i - 1] == " " and i + 1 < len(e) and e[i + 1] == " ":
            out += [cur, ch]
            cur, i = "", i + 1
            continue
        cur += ch
        i += 1
    return out + [cur]


def _ev(d: Doc, n: Node, expr: str, base: float, vp: int) -> float | None:
    """A CSS length in px at viewport `vp` (0: the narrow end, 1: 1440px); % of `base`. Handles min, max, clamp and
    calc with + - * /. None when it cannot be known (auto, a var() left unresolved, an unknown unit)."""
    e = (expr or "").strip().lower()
    if not e or e in ("auto", "none", "initial", "inherit", "unset") or "var(" in e:
        return None
    m = re.fullmatch(r"(min|max|clamp|calc)?\((.*)\)", e)
    if m:
        if m.group(1) in (None, "calc"):
            return _ev(d, n, m.group(2), base, vp)
        args = [_ev(d, n, a, base, vp) for a in _split_top(m.group(2), ",")]
        known = [a for a in args if a is not None]
        if m.group(1) == "min":
            return min(known) if known else None  # an unknown part can only make it smaller: the known cap holds
        if len(known) != len(args):
            return None
        return max(args) if m.group(1) == "max" else max(args[0], min(args[1], args[2]))
    terms = _split_ops(e, "+-")
    if len(terms) > 1:
        vals = [_ev(d, n, t, base, vp) for t in terms[::2]]
        if any(v is None for v in vals):
            return None
        return vals[0] + sum(v if op == "+" else -v for op, v in zip(terms[1::2], vals[1:]))
    fac = _split_ops(e, "*/")
    if len(fac) == 3:
        a, b = _ev(d, n, fac[0], base, vp), fac[2].strip()
        num = float(b) if re.fullmatch(r"\d*\.?\d+", b) else None
        if a is None or not num:
            return None
        return a * num if fac[1] == "*" else a / num
    if re.fullmatch(r"-?\d*\.?\d+%", e):
        return float(e[:-1]) / 100 * base
    ln = d.length(e, d.font_px(n))
    return ln[vp] if ln else None


def _tracks(gtc: str) -> list[str]:
    gtc = re.sub(r"repeat\(\s*(\d+)\s*,\s*([^()]*(?:\([^()]*\))?[^()]*)\)", lambda m: " ".join([m.group(2).strip()] * int(m.group(1))), gtc)
    return re.findall(r"minmax\([^()]*\)|fit-content\([^()]*\)|[^\s]+", gtc.strip())


def _share(d: Doc, par: Node, kid: Node, width: float) -> float:
    """Width of `kid` inside `par` at 1440 when `par` is a multi-column grid or a row flexbox."""
    disp = (d.get(par, "display", inherit=False) or "").strip()
    kids = [c for c in par.children if c.tag not in ("script", "style", "template") and not d.hidden(c)]
    gap_px = _ev(d, par, d.get(par, "column-gap", inherit=False) or d.get(par, "gap", inherit=False) or "", width, 1) or 0.0
    if "grid" in disp:
        tracks = _tracks(d.get(par, "grid-template-columns", inherit=False) or "")
        col = (d.get(kid, "grid-column", inherit=False) or "").replace(" ", "")
        if len(tracks) < 2 or "auto-fit" in str(tracks) or "auto-fill" in str(tracks) or col in ("1/-1", "-1/1") or "span" in col:
            return width
        sizes = [re.sub(r"minmax\([^,]*,\s*([^()]*)\)", r"\1", t) for t in tracks]
        frs = [float(m.group(1)) if (m := re.fullmatch(r"(\d*\.?\d+)fr", t)) else 0.0 for t in sizes]
        fixed = sum(_ev(d, par, t, width, 1) or 0.0 for t, f in zip(sizes, frs) if not f)
        i = kids.index(kid) % len(tracks) if kid in kids else 0
        free = max(0.0, width - fixed - gap_px * (len(tracks) - 1))
        if frs[i]:
            return free * frs[i] / (sum(frs) or 1.0)
        return _ev(d, par, sizes[i], width, 1) or width / len(tracks)
    if "flex" in disp and not (d.get(par, "flex-direction", inherit=False) or "").startswith("column") and len(kids) >= 2:
        basis = _ev(d, kid, d.get(kid, "flex-basis", inherit=False) or "", width, 1)
        return basis or (width - gap_px * (len(kids) - 1)) / len(kids)
    return width


def box_px(d: Doc, h1: Node) -> tuple[float, float]:
    """Estimated content width of the h1 at (390, 1440). At 390 every grid is taken as one column (the usual
    mobile collapse lives in max-width media rules, which lint does not apply)."""
    chain = [a for a in reversed(list(h1.ancestors())) if a.tag not in ("#root", "html")] + [h1]
    out = []
    for vp, w in ((0, 390.0), (1, 1440.0)):
        for a in chain:
            if vp and a.parent is not None and a.parent.tag not in ("#root", "html"):
                w = _share(d, a.parent, a, w)
            for prop in ("width", "max-width"):
                v = _ev(d, a, d.get(a, prop, inherit=False) or "", w, vp)
                w = min(w, v) if v and v > 0 else w
            w -= sum(max(0.0, _ev(d, a, d.get(a, s, inherit=False) or "", w, vp) or 0.0) for s in ("padding-left", "padding-right"))
        out.append(max(w, 160.0))
    return out[0], out[1]


def lines(text: str, size: float, width: float, em: float) -> int:
    cap = width / (size * em)
    n, cur = 1, 0.0
    for word in text.split():
        if cur and cur + 1 + len(word) > cap:
            n, cur = n + 1, float(len(word))
        else:
            cur += (1 if cur else 0) + len(word)
    return n


def _below(d: Doc, h1: Node, width: float) -> float:
    """Height of what follows the h1 in its box (lead paragraph, buttons), at 1440."""
    par = h1.parent
    if par is None:
        return 0.0
    out = 0.0
    for s in par.children[par.children.index(h1) + 1:][:4]:
        if d.hidden(s):
            continue
        acts = s.tag in ("a", "button") or any(x.tag in ("a", "button") for x in _walk(s))
        txt = s.full_text()
        fs = d.font_px(s)[1]
        if txt and not acts:
            out += math.ceil(len(txt) * fs * 0.5 / max(width, 200.0)) * fs * 1.55 + 20
        if acts:
            return out + 72
    return out


def _walk(n: Node):
    for c in n.children:
        yield c
        yield from _walk(c)


def above(d: Doc, h1: Node, roomy: bool) -> float:
    """Estimated y of the h1's top at 1440: header, the top padding of its boxes, and anything stacked above it."""
    first = next((n for n in d.nodes if n.tag in ("header", "nav") and not n.is_inside("header")), None)
    y = 80.0 if first is not None and first.idx < h1.idx and h1 not in _walk(first) else 0.0
    for a in [h1, *h1.ancestors()]:
        if a.tag in ("body", "html", "#root"):
            break
        p = _ev(d, a, d.get(a, "padding-top", inherit=False) or "", 1440.0, 1)
        y += min(p, 200.0) if p else 0.0
        par = a.parent
        for s in (par.children[:par.children.index(a)] if par is not None and a.tag != "#root" else []):
            if not d.hidden(s) and s.full_text() and s.tag not in ("nav", "header", "script", "style"):
                y += d.font_px(s)[1] * 1.5 + 16
        if a.tag in ("section", "header", "main"):
            break
    return y + (96.0 if roomy else 0.0)


def rule(d: Doc, h1: Node, cur: tuple[float, float], line_h: float, top: float, body_px: float) -> str | None:
    """The clamp() for a fitted h1, or None when it already fits. Keeps clear of lint's type-scale near-duplicates
    (two sizes under 80px within 8% of each other) and of the 2.5x-body focal-point floor."""
    from .directions import fluid
    from .lint import _sizes_used
    got = fit(d, h1, cur, line_h, top)
    if got is None:
        return None
    small, big = got
    big = max(big, 2.5 * body_px + 0.5)
    used = sorted({round(p, 1) for _, p in _sizes_used(d) if p > 0})
    if big < 80:
        near = [p for p in used if big / 1.08 < p <= big]
        over = [p for p in used if big < p < big * 1.08]
        big = max(near) if near else min(over) / 1.081 if over else big
    a = max(16.0, (small - big * 0.0625) / 0.9375)
    return fluid(min(a, big) / 16, big / 16)


def fit(d: Doc, h1: Node, cur: tuple[float, float], line_h: float, above: float) -> tuple[float, float] | None:
    """(px at 390, px at 1440) for the h1, or None when the current size already fits."""
    text = h1.full_text()
    if not text:
        return None
    em, (w390, w1440) = glyph_em(d, h1), box_px(d, h1)
    margins = sum(_ev(d, h1, d.get(h1, s, inherit=False) or "", w1440, 1) or 0.0 for s in ("margin-top", "margin-bottom"))
    room = FOLD - above - _below(d, h1, w1440) - margins - SLACK

    def largest(most: int) -> float:
        s = cur[1]
        while s > 28 and (lines(text, s, w1440, em) > most or lines(text, s, w1440, em) * line_h * s > room):
            s -= 1
        return s
    # on a wide screen three lines read better than four, unless that costs more than a quarter of the size
    big = largest(WIDE_LINES) if largest(WIDE_LINES) >= 0.75 * cur[1] else largest(MAX_LINES)
    longest = max(len(w) for w in text.split())
    small = cur[0] + (cur[1] - cur[0]) * 70 / 1120
    while small > 22 and (lines(text, small, w390, em) > MAX_LINES or longest * small * em > w390):
        small -= 1
    if big >= cur[1] - 0.5 and small >= cur[0] + (cur[1] - cur[0]) * 70 / 1120 - 0.5:
        return None
    return small, big
