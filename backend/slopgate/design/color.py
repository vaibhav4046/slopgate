"""Colour maths shared by the design directions and the linter.

OKLCH is used to *design* palettes (equal lightness steps look equal);
everything is emitted as sRGB hex so it renders and lints the same everywhere.
"""
from __future__ import annotations

import math
import re

_NAMED = {"white": "#ffffff", "black": "#000000", "red": "#ff0000", "green": "#008000", "blue": "#0000ff",
          "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0", "yellow": "#ffff00", "orange": "#ffa500",
          "purple": "#800080", "navy": "#000080", "teal": "#008080", "maroon": "#800000", "lime": "#00ff00",
          "aqua": "#00ffff", "cyan": "#00ffff", "magenta": "#ff00ff", "fuchsia": "#ff00ff", "olive": "#808000",
          "pink": "#ffc0cb", "brown": "#a52a2a", "gold": "#ffd700", "indigo": "#4b0082", "violet": "#ee82ee",
          "whitesmoke": "#f5f5f5", "lightgray": "#d3d3d3", "lightgrey": "#d3d3d3", "darkgray": "#a9a9a9",
          "dimgray": "#696969", "crimson": "#dc143c", "coral": "#ff7f50", "tomato": "#ff6347", "ivory": "#fffff0",
          "beige": "#f5f5dc", "salmon": "#fa8072", "skyblue": "#87ceeb", "royalblue": "#4169e1"}


# ---------------------------------------------------------------- OKLCH


def _lin_to_srgb(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def oklch_to_linear(L: float, C: float, h: float) -> tuple[float, float, float]:
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l_, m_, s_ = L + 0.3963377774 * a + 0.2158037573 * b, L - 0.1055613458 * a - 0.0638541728 * b, \
        L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def _in_gamut(rgb: tuple[float, float, float]) -> bool:
    return all(-1e-4 <= v <= 1 + 1e-4 for v in rgb)


def oklch_to_hex(L: float, C: float, h: float) -> str:
    """Gamut-map by shrinking chroma until the colour fits sRGB."""
    L = max(0.0, min(1.0, L))
    lin = oklch_to_linear(L, C, h)
    while not _in_gamut(lin) and C > 1e-4:
        C *= 0.97
        lin = oklch_to_linear(L, C, h)
    return "#%02x%02x%02x" % tuple(round(_lin_to_srgb(v) * 255) for v in lin)


# ---------------------------------------------------------------- WCAG


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h[:3])
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def luminance(rgb: tuple[float, float, float]) -> float:
    c = [v / 255 for v in rgb[:3]]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b) -> float:
    """WCAG 2.x contrast ratio of two colours (hex strings or rgb tuples)."""
    ra = hex_to_rgb(a) if isinstance(a, str) else a
    rb = hex_to_rgb(b) if isinstance(b, str) else b
    x, y = luminance(ra), luminance(rb)
    return (max(x, y) + 0.05) / (min(x, y) + 0.05)


def fit_lightness(spec: tuple[float, float, float], against: list[str], minimum: float, lighten: bool) -> str:
    """Move OKLCH lightness (keeping hue/chroma) until `minimum` contrast holds against every colour."""
    L, C, h = spec
    for _ in range(100):
        hx = oklch_to_hex(L, C, h)
        if all(contrast(hx, bg) >= minimum for bg in against):
            return hx
        L = min(1.0, L + 0.01) if lighten else max(0.0, L - 0.01)
    return oklch_to_hex(L, C, h)


# ---------------------------------------------------------------- CSS colour parsing (for the linter)


def _num(tok: str, pct_scale: float = 1.0) -> float:
    tok = tok.strip()
    return float(tok[:-1]) / 100 * pct_scale if tok.endswith("%") else float(tok)


def _hsl_to_rgb(h: float, s: float, l: float) -> tuple[float, float, float]:
    h = (h % 360) / 360
    q = l * (1 + s) if l < 0.5 else l + s - l * s
    p = 2 * l - q

    def f(t):
        t %= 1
        return p + (q - p) * 6 * t if t < 1 / 6 else q if t < 1 / 2 else p + (q - p) * (2 / 3 - t) * 6 if t < 2 / 3 else p
    return f(h + 1 / 3) * 255, f(h) * 255, f(h - 1 / 3) * 255


_FUNC = re.compile(r"^(rgba?|hsla?|oklch)\(\s*([^)]*)\)$", re.I)


def parse_color(value: str):
    """CSS colour -> (r, g, b, alpha) with channels 0-255, or None if not a plain solid colour."""
    v = (value or "").strip().lower()
    if not v or v in ("transparent", "currentcolor", "inherit", "initial", "unset"):
        return None if v != "transparent" else (0, 0, 0, 0.0)
    v = _NAMED.get(v, v)
    if v.startswith("#"):
        h = v[1:]
        if not re.fullmatch(r"[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8}", h):
            return None
        a = 1.0
        if len(h) in (4, 8):
            a = int(h[-1] * 2 if len(h) == 4 else h[6:8], 16) / 255
            h = h[:3] if len(h) == 4 else h[:6]
        r, g, b = hex_to_rgb(h)
        return r, g, b, a
    m = _FUNC.match(v)
    if not m:
        return None
    kind, body = m.group(1), m.group(2)
    parts = [p for p in re.split(r"[\s,/]+", body.strip()) if p]
    try:
        alpha = _num(parts[3]) if len(parts) > 3 else 1.0
        if kind.startswith("rgb"):
            r, g, b = (_num(p, 255) if p.endswith("%") else float(p) for p in parts[:3])
            return r, g, b, alpha
        if kind.startswith("hsl"):
            r, g, b = _hsl_to_rgb(float(parts[0].rstrip("deg")), _num(parts[1]), _num(parts[2]))
            return r, g, b, alpha
        hx = oklch_to_hex(_num(parts[0]), _num(parts[1], 0.4), float(parts[2].rstrip("deg")))
        return (*hex_to_rgb(hx), alpha)
    except (ValueError, IndexError):
        return None


def hue_of(rgb) -> tuple[float, float]:
    """(hue degrees, HSL saturation) of an rgb tuple."""
    r, g, b = (c / 255 for c in rgb[:3])
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    if not d:
        return 0.0, 0.0
    h = ((g - b) / d) % 6 if mx == r else (b - r) / d + 2 if mx == g else (r - g) / d + 4
    light = (mx + mn) / 2
    return (h * 60) % 360, d / (1 - abs(2 * light - 1))


def over(fg, bg):
    """Composite an rgba foreground over an opaque rgb background."""
    a = fg[3] if len(fg) > 3 else 1.0
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))
