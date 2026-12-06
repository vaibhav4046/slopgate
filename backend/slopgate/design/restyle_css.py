"""CSS half of restyle-in-place (see restyle.py): rewrite a page's own CSS to a design direction.

Every function here maps CSS text to CSS text; nothing touches the DOM. Colours are remapped in OKLCH (page ground
to direction ground, page ink to direction ink, the page's two main accent families to the direction's accents),
font stacks are swapped by role, font sizes snap to the direction's type scale and radii to its tokens. Fixes the
linter asks for (motion limits, logical properties, the 4px spacing grid, container widths, colour-mix fallbacks)
run only when the source failed the matching rule, so a page that already gets them right is left alone.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from .color import _NAMED, hex_to_rgb, hue_of, oklch_to_hex, parse_color
from .directions import DIRECTIONS, FALLBACK, type_scale
from .lint import Doc, _split_top, _strip_comments

_LEN = Doc("")  # length() only: (px at a 320px viewport, px at 1440px)
_HEX = r"(?<!url\()#[0-9a-fA-F]{3,8}\b"
_COL_RX = re.compile(_HEX + r"|\b(?:rgba?|hsla?|oklch)\([^()]*\)", re.I)
_NAMED_RX = re.compile(r"(?<![\w#.-])(" + "|".join(sorted((n for n in _NAMED if n != "transparent"), key=len, reverse=True))
                       + r")(?![\w-])", re.I)
_COLOR_PROP = re.compile(r"color|background|border|fill|stroke|shadow|outline|^--|caret|column-rule|decoration", re.I)
_GRAD = re.compile(r"(?:repeating-)?(?:linear|radial|conic)-gradient\(", re.I)
_MONO = re.compile(r"mono|code|courier|consolas|menlo", re.I)
_GENERIC_BODY = {"sans-serif", "system-ui", "ui-sans-serif", "-apple-system", "blinkmacsystemfont", "segoe ui", "arial",
                 "helvetica", "helvetica neue"}
_BTN_SEL = re.compile(r"btn|button|cta|pill|chip|badge|\btag\b", re.I)
_SPACING = re.compile(r"^(?:margin|padding)(?:-(?:top|right|bottom|left|block|inline)(?:-(?:start|end))?)?$|^(?:row-|column-)?gap$|"
                      r"^(?:top|right|bottom|left|inset)$")
_LOGICAL = {"margin-left": "margin-inline-start", "margin-right": "margin-inline-end", "padding-left": "padding-inline-start",
            "padding-right": "padding-inline-end", "border-left": "border-inline-start", "border-right": "border-inline-end"}
_KF_OK = {"transform", "opacity", "clip-path", "filter", "translate", "scale", "rotate", "stroke-dashoffset", "visibility",
          "animation-timing-function", "offset-distance"}
_LAYOUT = re.compile(r"\b(?:width|height|top|left|right|bottom|margin[\w-]*|padding[\w-]*)\b")
_SAFE_TRANSITION = "color,background-color,border-color,box-shadow,transform,opacity"
_EASE = "cubic-bezier(.16,1,.3,1)"
_NEUTRAL_C = 0.035


# ---------------------------------------------------------------- colour

def _lin(c: float) -> float:
    c /= 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def to_oklch(rgb) -> tuple[float, float, float]:
    """sRGB (0-255) to OKLCH (L 0-1, C, hue degrees)."""
    r, g, b = (_lin(v) for v in rgb[:3])
    l_ = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m_ = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s_ = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(x) ** (1 / 3), x) for x in (l_, m_, s_))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b2 = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(a, b2), math.degrees(math.atan2(b2, a)) % 360


def fmt(hx: str, alpha: float) -> str:
    if alpha >= 0.999:
        return hx
    r, g, b = hex_to_rgb(hx)
    return f"rgba({r},{g},{b},{round(alpha, 3):g})"


class ColorMap:
    """Page colour -> direction colour. Lightness keeps its place between the page's ink and ground (so contrast
    order survives, and a light page turns dark for a dark direction); the most used hue family becomes the
    accent, the second the second accent, the rest keep their hue relative to the first."""

    def __init__(self, uses: list[tuple], page_bg, page_ink, pal: dict):
        o = {k: to_oklch(hex_to_rgb(pal[k])) for k in ("bg", "ink", "surface", "accent", "accent2")}
        self.d = o
        self.bgL, self.inkL = to_oklch(page_bg)[0], to_oklch(page_ink)[0]
        if abs(self.bgL - self.inkL) < 0.25:
            self.bgL, self.inkL = (0.97, 0.2) if self.bgL >= 0.5 else (0.15, 0.95)
        self.inverted = (self.bgL > self.inkL) != (o["bg"][0] > o["ink"][0])
        ranked = hue_families(uses)
        self.fam = {f: (ref, o["accent"] if i == 0 else o["accent2"] if i == 1 else None) for i, (f, ref) in enumerate(ranked)}
        self.rot = (o["accent"][2] - ranked[0][1][2]) if ranked else 0.0
        self.cache: dict[str, str] = {}

    def _t(self, L: float) -> float:
        return (L - self.inkL) / (self.bgL - self.inkL)

    def _L(self, L: float) -> float:
        t, d = self._t(L), self.d
        if t <= 1:
            return max(0.0, min(1.0, d["ink"][0] + (t if t >= 0 else t * 0.5) * (d["bg"][0] - d["ink"][0])))
        tw = self._t(1.0 if self.bgL > self.inkL else 0.0)
        frac = min(1.0, (t - 1) / (tw - 1)) if tw > 1.0001 else 1.0
        return d["bg"][0] + frac * (d["surface"][0] - d["bg"][0])

    def rgba(self, c) -> str:
        L, C, h = to_oklch(c)
        a, d = c[3], self.d
        if a < 0.6 and C < _NEUTRAL_C and (L < 0.08 or (L > 0.97 and not self.inverted)):
            return fmt("#%02x%02x%02x" % tuple(round(v) for v in c[:3]), a)  # shadows and veils stay as they are
        if C < _NEUTRAL_C:
            t = self._t(L)
            src = d["surface"] if t > 1 else d["bg"] if t >= 0.5 else d["ink"]
            return fmt(oklch_to_hex(self._L(L), src[1], src[2]), a)
        ref, target = self.fam.get(int(((h + 15) % 360) // 30), ((L, C, h), None))
        if target is None:
            h2 = (h + self.rot) % 360
            h2 = 250.0 if 270 <= h2 <= 320 else h2
            return fmt(oklch_to_hex(self._L(L), min(d["accent"][1], C * 0.8), h2), a)
        w = max(0.0, 1 - abs(self._t(L) - self._t(ref[0])) / 0.6)
        L2 = self._L(L) + (target[0] - self._L(ref[0])) * w
        C2 = min(0.3, target[1] * min(1.4, C / max(ref[1], 1e-3)))
        if target is not d["accent"]:  # secondary colours keep the page's own chroma level: muted stays muted
            C2 = min(C2, C * 1.15 + 0.01)
        h2 = (target[2] + (h - ref[2]) * 0.3) % 360
        return fmt(oklch_to_hex(max(0.0, min(1.0, L2)), C2, h2), a)

    def token(self, tok: str) -> str:
        if tok not in self.cache:
            c = parse_color(tok)
            self.cache[tok] = tok if c is None or c[3] == 0 else self.rgba(c)
        return self.cache[tok]

    def value(self, val: str, prop: str = "color") -> str:
        val = _COL_RX.sub(lambda m: self.token(m.group(0)), val)
        if _COLOR_PROP.search(prop):
            val = _NAMED_RX.sub(lambda m: self.token(m.group(1)), val)
        return val


class KeepColors:
    """Variation 0 ("Your colours"): every colour stays as written; restyle_fix moves only text that fails AA."""
    inverted = False

    def __init__(self):
        self.cache: dict[str, str] = {}

    def token(self, tok: str) -> str:
        return tok

    def value(self, val: str, prop: str = "color") -> str:
        return val


def hue_families(uses: list[tuple]) -> list[tuple[int, tuple]]:
    """Chromatic colours grouped in 30-degree hue bins, most used first: [(bin, most common (L, C, h))]."""
    fams: dict[int, Counter] = {}
    for c in uses:
        L, C, h = to_oklch(c)
        if C >= _NEUTRAL_C and c[3] > 0.3:
            fams.setdefault(int(((h + 15) % 360) // 30), Counter())[(round(L, 3), round(C, 3), round(h))] += 1
    ranked = sorted(fams, key=lambda f: (-sum(fams[f].values()), f))
    return [(f, fams[f].most_common(1)[0][0]) for f in ranked]


def colors_in(css: str) -> list[tuple]:
    """Every colour occurrence in CSS text (hex and functions, named colours in colour properties)."""
    out = [c for c in (parse_color(m.group(0)) for m in _COL_RX.finditer(css)) if c]
    for m in re.finditer(r"([\w-]+)\s*:\s*([^;{}]*)", css):
        if _COLOR_PROP.search(m.group(1)):
            out += [c for c in (parse_color(n.group(1)) for n in _NAMED_RX.finditer(m.group(2))) if c]
    return out


# ---------------------------------------------------------------- fonts, sizes, radii

def first_family(stack: str) -> str:
    return _split_top(stack, ",")[0].strip().strip("\"'").lower()


def font_role(fam: str, body: str | None) -> str:
    if _MONO.search(fam) or fam in ("monospace", "ui-monospace"):
        return "mono"
    if fam == body or fam in _GENERIC_BODY:
        return "body"
    return "display"


def _looks_stack(prop: str, val: str) -> bool:
    """A custom property that holds a font stack: a font-ish name, or a value ending in a generic family."""
    if "," not in val or re.search(r"\d", val.split(",")[0]):
        return False
    return bool(re.search(r"font|family|ff\b|serif|sans|mono|display|heading", prop, re.I)
                or re.search(r",\s*(?:serif|sans-serif|monospace|system-ui|ui-[a-z-]+|cursive)\s*$", val.strip(), re.I))


def _max_px(val: str) -> float | None:
    v = val.strip().lower()
    if "var(" in v or "calc(" in v or re.search(r"\d(?:em|ex|ch|%)(?![\w])", v.replace("rem", "R")):
        return None
    ln = _LEN.length(v)
    return ln[1] if ln and ln[1] > 0 else None


@dataclass
class Ctx:
    cmap: ColorMap
    key: str
    stacks: dict  # role -> font stack
    body_family: str | None
    display_weights: list[int]
    fix: set
    head_map: dict = field(default_factory=dict)  # "h3" -> "h2" when heading levels are shifted
    widths: dict = field(default_factory=dict)  # max-width px -> replacement
    root_vars: dict = field(default_factory=dict)
    renames: dict = field(default_factory=dict)  # keyframe name -> new name
    loops: int = 0
    scheme: str = "light"
    log: Counter = field(default_factory=Counter)
    fonts_seen: set = field(default_factory=set)
    base: str = ""  # "own" borrows this direction's type scale and tokens
    font_map: dict = field(default_factory=dict)  # "own": lower-case family -> replacement spec (name, kind, axes)

    def __post_init__(self):
        self.own = self.key == "own"
        b = self.base or self.key
        self.steps = type_scale(b)
        s = DIRECTIONS[b]["scale"]
        self.steps_px = {n: 16 * s["bmax"] * s["rmax"] ** n for n in self.steps}
        self.steps_min_px = {n: 16 * s["bmin"] * s["rmin"] ** n for n in self.steps}
        self.tok = DIRECTIONS[b]["tokens"]

    def size(self, val: str, mobile: bool = False) -> str:
        p = _max_px(val)
        if p is None or (self.own and "type-scale" not in self.fix):
            return val
        # big sizes round down: the new display face is often wider than the old one, and text must still fit its box.
        # Inside a max-width media query the step's small end is what shows, so compare with that end instead.
        ref = self.steps_min_px if mobile else self.steps_px
        n = -1 if p < 13.5 else 0 if p < 19 else max((k for k in range(1, 7) if ref[k] <= p * 1.04), default=1)
        self.log["sizes"] += 1
        return self.steps[n]

    def stack(self, val: str) -> tuple[str, str]:
        fam = first_family(val)
        if not fam or fam in ("inherit", "initial", "unset") or fam.startswith("var("):
            return val, ""
        role = font_role(fam, self.body_family)
        if self.own:  # only the swapped families change; the page's fallbacks stay behind the new name
            spec = self.font_map.get(fam)
            if spec is None:
                return val, role
            rest = _split_top(val, ",")[1:]
            new = ",".join([f'"{spec[0]}"', *(r.strip() for r in rest)] if rest else [f'"{spec[0]}"', FALLBACK[spec[1]]])
            self.fonts_seen.add(fam)
            return new, role
        new = self.stacks["display" if role == "display" or (role == "mono" and self.key == "softmono") else "body"]
        if new != val:
            self.fonts_seen.add(fam)
        return new, role

    def radius(self, val: str, btn: bool, circle: bool) -> str:
        if circle or self.own or "var(" in val or "%" in val:
            return val
        out = []
        for part in re.split(r"(\s+|/)", val):
            ln = _LEN.length(part) if re.fullmatch(r"-?\d*\.?\d+(?:px|rem)", part.strip()) else None
            if ln is None:
                out.append(part)
                continue
            px = ln[1]
            new = self.tok["r-btn"] if px >= 100 or (btn and px >= 6) else self.tok["r-frame"] if px >= 20 else \
                self.tok["r-card"] if px >= 6 else part
            self.log["radii"] += new != part
            out.append(new)
        return "".join(out)


# ---------------------------------------------------------------- motion

def _times(part: str) -> list[re.Match]:
    return list(re.finditer(r"(?<![\w.-])(\d*\.?\d+)(ms|s)\b", part))


def clamp_durations(val: str, ctx: Ctx) -> str:
    parts = []
    for part in _split_top(val, ","):
        ts = _times(part)
        if ts and "infinite" not in part and "timeline" not in part:
            m = ts[0]
            ms = float(m.group(1)) * (1000 if m.group(2) == "s" else 1)
            if not 150 <= ms <= 700:
                part = part[:m.start()] + f"{min(700, max(150, round(ms)))}ms" + part[m.end():]
                ctx.log["durations"] += 1
        parts.append(part)
    return ",".join(parts)


def safe_transition(val: str, ctx: Ctx) -> str:
    out = []
    for part in _split_top(val, ","):
        p = part.strip()
        head = p.split()[0].lower() if p else ""
        if head == "all" or re.fullmatch(r"[\d.]+m?s", head):
            rest = p[len(head):] if head == "all" else " " + p
            out += [f"{prop}{rest}" for prop in _SAFE_TRANSITION.split(",")]
            ctx.log["transitions"] += 1
        elif _LAYOUT.fullmatch(head):
            ctx.log["transitions"] += 1
        else:
            out.append(p)
    return ",".join(out) or "none"


def fix_bounce(val: str, ctx: Ctx) -> str:
    def sub(m):
        y1, y2 = float(m.group(2)), float(m.group(4))
        if -0.01 <= y1 <= 1.01 and -0.01 <= y2 <= 1.01:
            return m.group(0)
        ctx.log["easing"] += 1
        return _EASE
    return re.sub(r"cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", sub, val)


# ---------------------------------------------------------------- the walker

@dataclass
class _Rule:
    sel: str
    chain: tuple
    display: bool = False
    btn: bool = False
    circle: bool = False
    gradtext: bool = False
    grad_color: str = ""
    grad_add: bool = False  # the rule sets no color of its own: add the gradient's first stop as one
    reduced: bool = False
    supports: bool = False


def rewrite_css(css: str, ctx: Ctx) -> str:
    return _walk(_strip_comments(css), ctx, ())


def rewrite_inline(value: str, ctx: Ctx) -> str:
    """A style="" attribute value."""
    return _decls(value, "", ctx, ())


def _walk(css: str, ctx: Ctx, chain: tuple) -> str:
    out, i, n = [], 0, len(css)
    while i < n:
        j, quote = i, ""
        while j < n and (quote or css[j] not in "{;}"):
            quote = ("" if css[j] == quote else quote) if quote else (css[j] if css[j] in "\"'" else "")
            j += 1
        if j >= n:
            out.append(css[i:])
            break
        if css[j] == "}":
            out.append(css[i:j + 1])
            i = j + 1
            continue
        pre = css[i:j]
        if css[j] == ";":
            out.append(_statement(pre, ctx))
            i = j + 1
            continue
        depth, k = 1, j + 1
        while k < n and depth:
            depth += (css[k] == "{") - (css[k] == "}")
            k += 1
        out.append(_block(pre, css[j + 1:k - 1], ctx, chain))
        i = k
    return "".join(out)


def _statement(pre: str, ctx: Ctx) -> str:
    if re.match(r"\s*@import\b.*fonts\.googleapis\.com", pre, re.I):
        ctx.log["font_imports"] += 1
        return ""  # restyle.py links the direction's own fonts in <head>
    return pre + ";"


def _block(pre: str, body: str, ctx: Ctx, chain: tuple) -> str:
    p = pre.strip().lower()
    if p.startswith("@media") and "prefers-color-scheme" in p and "dark" in p:
        ctx.log["dark_mode"] += 1
        return ""  # the direction is one colour scheme; the page's second scheme would undo it
    if p.startswith(("@media", "@supports", "@layer", "@container", "@scope", "@starting-style", "@document")):
        return pre + "{" + _walk(body, ctx, chain + (p,)) + "}"
    if p.startswith(("@keyframes", "@-webkit-keyframes")):
        name = pre.split()[-1]
        return pre.replace(name, ctx.renames.get(name, name)) + "{" + _keyframes(body, ctx) + "}"
    if p.startswith("@") or "{" in body:  # @font-face, @page, nested CSS: colours only
        return pre + "{" + ctx.cmap.value(body) + "}"
    return _selector(pre, body, ctx) + "{" + _decls(body, pre, ctx, chain) + "}"


def _selector(sel: str, body: str, ctx: Ctx) -> str:
    if ":focus" in sel and re.search(r"outline(?:-style|-width)?\s*:\s*(?:none|0)\b", body):
        new = re.sub(r":focus(?![-\w])", ":focus:not(:focus-visible)", sel)
        ctx.log["focus"] += new != sel
        sel = new
    rx = r"(?<![\w.#:\[-])h[1-6](?![\w-])"
    ren = {k: v for k, v in (ctx.head_map or {}).items() if not v.startswith("+")}
    dup = {k: v[1:] for k, v in (ctx.head_map or {}).items() if v.startswith("+")}
    if ren:
        sel = re.sub(rx, lambda m: ren.get(m.group(0), m.group(0)), sel)
    if dup:  # demoted headings keep every rule written for their old tag
        parts = [p.strip() for p in _split_top(sel, ",")]
        more = [re.sub(rx, lambda m: dup.get(m.group(0), m.group(0)), p) for p in parts]
        sel = ",".join(parts + [p for p in more if p not in parts])
    return sel


def _split_decls(body: str) -> list[list[str]]:
    out = []
    for part in _split_top(body, ";"):
        if ":" in part:
            prop, _, val = part.partition(":")
            out.append([prop.strip(), val.strip()])
    return out


def _rule_info(sel: str, decls: list, ctx: Ctx, chain: tuple) -> _Rule:
    info = _Rule(sel, chain, btn=bool(_BTN_SEL.search(sel)),
                 reduced=any("prefers-reduced-motion" in c and "reduce" in c for c in chain),
                 supports=any(c.startswith("@supports") for c in chain))
    d = {p.lower(): v for p, v in decls}
    w, h = d.get("width", ""), d.get("height", "")
    info.circle = bool(w and w == h)
    fam = d.get("font-family") or ""
    info.display = bool(fam) and font_role(first_family(fam), ctx.body_family) == "display"
    clip = (d.get("background-clip", "") + d.get("-webkit-background-clip", "")).lower()
    if "text" in clip:
        info.gradtext = True
        g = d.get("background-image") or d.get("background") or ""
        m = _COL_RX.search(g)
        info.grad_color = ctx.cmap.value(m.group(0)) if m else ""
        info.grad_add = "color" not in d
    return info


def _decls(body: str, sel: str, ctx: Ctx, chain: tuple) -> str:
    decls = _split_decls(body)
    info = _rule_info(sel, decls, ctx, chain)
    out, seen = [], set()
    for prop, val in decls:
        imp = ""
        m = re.search(r"\s*!\s*important\s*$", val, re.I)
        if m:
            imp, val = "!important", val[:m.start()]
        for p2, v2 in _decl(prop, val, info, ctx):
            if re.search(r"color-mix\(|light-dark\(", v2) and p2.lower() not in seen and not info.supports:
                fb = _fallback(v2, ctx)
                if fb:
                    out.append(f"{p2}:{fb}{imp}")
                    ctx.log["fallbacks"] += 1
            out.append(f"{p2}:{v2}{imp}")
            seen.add(p2.lower())
            if p2.lower() == "background" and not re.search(r"gradient\(|url\(|var\(", v2):
                out.append(f"background-image:none{imp}")  # what the shorthand already does, spelled out for lint
    if info.grad_color and info.grad_add:
        out.append(f"color:{info.grad_color}")
    return ";".join(out)


def _decl(prop: str, val: str, info: _Rule, ctx: Ctx) -> list[tuple[str, str]]:
    low, fix = prop.lower(), ctx.fix
    if info.reduced and low in ("animation-duration", "transition-duration"):
        return [("animation" if low.startswith("anim") else "transition", "none")]
    if info.reduced and low in ("animation-iteration-count", "animation-delay", "transition-delay"):
        return []
    if info.gradtext and (low in ("background-clip", "-webkit-background-clip", "-webkit-text-fill-color")
                          or (low in ("background", "background-image") and _GRAD.search(val))):
        ctx.log["gradtext"] += low.endswith("background-clip") and not low.startswith("-")
        return []
    if info.gradtext and low == "color" and (parse_color(val) or (0, 0, 0, 1))[3] < 0.05:
        return [(prop, info.grad_color or "inherit")]  # color:transparent only worked with the gradient behind it
    if low == "color-scheme":
        return [(prop, ctx.scheme)]
    val = ctx.cmap.value(val, low)
    if low in ("background", "background-image") and "radial-gradient(" in val and not ctx.own:
        val = _quiet_blob(val, ctx)
    if low == "font-family" or (low.startswith("--") and _looks_stack(low, val)):
        val, _ = ctx.stack(val)
    elif low == "font":
        m = re.search(r"(?<![\w.-])(\d*\.?\d+(?:px|rem|em|%))(\s*/\s*[\d.]+(?:px|rem|em)?)?\s+(.+)$", val)
        if m:
            val = val[:m.start(1)] + ctx.size(m.group(1)) + (m.group(2) or "") + " " + ctx.stack(m.group(3))[0]
        elif m := re.search(r"\)(?:\s*/\s*[\d.]+(?:px|rem|em)?)?\s+(.+)$", val):  # size given as var()/clamp()
            val = val[:m.start(1)] + ctx.stack(m.group(1))[0]
    elif low == "font-size":
        val = ctx.size(val, any("max-width" in c for c in info.chain))
    elif low == "font-weight" and info.display and ctx.display_weights and val.strip().isdigit():
        val = str(min(ctx.display_weights, key=lambda w: abs(w - int(val))))
    elif "radius" in low:
        val = ctx.radius(val, info.btn, info.circle)
    elif (low == "box-shadow" or (low.startswith("--") and "shadow" in low)) and (not ctx.own or "glow-shadow" in fix):
        val = _no_glow(val, ctx)
    elif low in ("transition", "transition-property") and "layout-animation" in fix:
        val = safe_transition(val, ctx)
    if low in ("animation", "animation-name") and ctx.renames:
        val = re.sub(r"[\w-]+", lambda m: ctx.renames.get(m.group(0), m.group(0)), val)
    if low in ("animation", "animation-iteration-count") and "infinite-motion" in fix and "infinite" in val \
            and not re.search(r"spin|rotate|load", val, re.I):
        ctx.loops += 1
        if ctx.loops > 1:
            ctx.log["loops"] += 1
            return [("animation", "none")] if low == "animation" else [(prop, "1")]
    if low in ("transition", "animation", "transition-duration", "animation-duration") and "motion-duration" in fix:
        val = clamp_durations(val, ctx)
    if "bounce-easing" in fix and "cubic-bezier" in val:
        val = fix_bounce(val, ctx)
    return [_physical(prop, val, ctx)]


def _physical(prop: str, val: str, ctx: Ctx) -> tuple[str, str]:
    low, fix = prop.lower(), ctx.fix
    if "logical-props" in fix:
        m = re.fullmatch(r"(margin|padding|border)-(left|right)(-[\w-]+)?", low)
        if m:
            ctx.log["logical"] += 1
            prop = _LOGICAL[f"{m.group(1)}-{m.group(2)}"] + (m.group(3) or "")
        elif low == "text-align" and val.strip().lower() in ("left", "right"):
            ctx.log["logical"] += 1
            val = "start" if val.strip().lower() == "left" else "end"
    if "spacing-scale" in fix and _SPACING.match(prop.lower()) and not re.search(r"var\(|calc|clamp", val):
        val = re.sub(r"(?<![\w.])(-?\d*\.?\d+)(px|rem)\b", lambda m: _snap(m, ctx), val)
    if "no-fixed-widths" in fix and prop.lower() in ("width", "min-width"):
        m = re.fullmatch(r"\s*(\d*\.?\d+)(px|rem)\s*", val)
        if m and float(m.group(1)) * (16 if m.group(2) == "rem" else 1) > 480:
            ctx.log["widths"] += 1
            val = f"min(100%,{val.strip()})"
    if ctx.widths and prop.lower() == "max-width":
        px = _max_px(val) if "ch" not in val else None
        if px is not None and round(px) in ctx.widths:
            ctx.log["containers"] += 1
            val = ctx.widths[round(px)]
    return prop, val


def _snap(m: re.Match, ctx: Ctx) -> str:
    n, unit = float(m.group(1)), m.group(2)
    px = abs(n) * (16 if unit == "rem" else 1)
    if px <= 2 or abs(px / 4 - round(px / 4)) <= 0.01:
        return m.group(0)
    ctx.log["spacing"] += 1
    snapped = max(4, round(px / 4) * 4) * (1 if n >= 0 else -1)
    return f"{snapped}px" if unit == "px" else f"{snapped / 16:g}rem"


def _no_glow(val: str, ctx: Ctx) -> str:
    parts = []
    var_rx = r"var\(\s*--[\w-]+\s*(?:,[^()]*)?\)"
    for one in _split_top(val, ","):
        cols = [parse_color(t.group(0)) for t in _COL_RX.finditer(_resolve(one, ctx.root_vars))]
        bare = re.sub(var_rx, " ", _COL_RX.sub(" ", one))
        nums = [float(x) for x in re.findall(r"(?<![\w.#])(-?\d*\.?\d+)(?:px|rem)?(?![\w%.])", bare)]
        # a soft shadow tinted with a strong colour reads as a glow once the palette changes: make it a plain shadow
        if cols and cols[0] and len(nums) >= 3 and nums[2] >= 8 and hue_of(cols[0])[1] > 0.25 and cols[0][3] > 0.05:
            plain = "rgba(0,0,0,%.2f)" % min(cols[0][3], 0.28)
            one = _COL_RX.sub(plain, one) if _COL_RX.search(one) else re.sub(var_rx, plain, one)
            ctx.log["glow"] += 1
        parts.append(one)
    return ",".join(parts)


def _quiet_blob(val: str, ctx: Ctx) -> str:
    """A translucent radial 'glow blob' behind a hero turns loud in a new palette: keep it, at a third of its strength."""
    def soften(m: re.Match) -> str:
        r, g, b, a = (m.group(i) for i in range(1, 5))
        if float(a) >= 0.6:
            return m.group(0)
        ctx.log["blobs"] += 1
        return f"rgba({r},{g},{b},{float(a) * 0.35:.3g})"
    return re.sub(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", soften, val)


def _keyframes(body: str, ctx: Ctx) -> str:
    out = []
    for pre, inner in _frames(body):
        keep = []
        for prop, val in _split_decls(inner):
            low = prop.lower()
            if "keyframes-compositor" in ctx.fix and low not in _KF_OK:
                ctx.log["keyframes"] += 1
                continue
            if low == "opacity" and re.search(r"\bfrom\b|(?<![\d.])0%", pre) and _num(val) < 0.5:
                ctx.log["fade_in"] += 1  # an entrance that starts invisible: start visible instead
                continue
            keep.append(f"{prop}:{ctx.cmap.value(val, low)}")
        out.append(pre + "{" + ";".join(keep) + "}")
    return "".join(out)


def _frames(body: str):
    i, n = 0, len(body)
    while i < n:
        j = body.find("{", i)
        if j < 0:
            return
        k = body.find("}", j)
        if k < 0:
            return
        yield body[i:j], body[j + 1:k]
        i = k + 1


def _num(v: str) -> float:
    try:
        return float(v.strip().rstrip("%")) / (100 if v.strip().endswith("%") else 1)
    except ValueError:
        return 1.0


# ---------------------------------------------------------------- color-mix() fallbacks

def _resolve(val: str, roots: dict, depth: int = 0) -> str:
    if depth > 6 or "var(" not in val:
        return val
    return _resolve(re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*))?\)",
                           lambda m: roots.get(m.group(1), m.group(2) or ""), val), roots, depth + 1)


def _fallback(val: str, ctx: Ctx) -> str | None:
    m = re.search(r"(color-mix|light-dark)\(", val)
    if not m:
        return None
    start, depth, k = m.end(), 1, m.end()
    while k < len(val) and depth:
        depth += (val[k] == "(") - (val[k] == ")")
        k += 1
    args = [a.strip() for a in _split_top(val[start:k - 1], ",")]
    if m.group(1) == "light-dark":
        c = parse_color(_resolve(args[0], ctx.root_vars).strip()) if args else None
        return "#%02x%02x%02x" % tuple(round(v) for v in c[:3]) if c else None
    cols = []
    for a in args[1:3]:
        pm = re.search(r"\s(\d*\.?\d+)%\s*$", " " + a)
        col = parse_color(_resolve(a[:pm.start() - 1].strip() if pm else a, ctx.root_vars).strip())
        cols.append((col, float(pm.group(1)) / 100 if pm else None))
    if len(cols) != 2 or not cols[0][0] or not cols[1][0]:
        return None
    (a, pa), (b, pb) = cols
    pa = pa if pa is not None else (1 - pb if pb is not None else 0.5)
    mix = tuple(a[i] * pa + b[i] * (1 - pa) for i in range(3))
    return "#%02x%02x%02x" % tuple(round(v) for v in mix)
