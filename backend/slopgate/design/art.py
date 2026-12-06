"""Decorative SVG art, one generator per direction.

Pure geometry: no text, no numbers, no claims. Deterministic from (kind, seed),
coloured only from the direction palette, always aria-hidden. Used where a page
has no real product picture, and as small ornaments.
"""
from __future__ import annotations

import math
import random
import re
from urllib.parse import quote


def _wrap(w: int, h: int, body: str, bg: str, live: bool = False) -> str:
    """Stroke-only shapes become draw-on paths (pathLength=1, class dr); `live` adds one slow ambient drift."""
    n = iter(range(1, 99))
    body = re.sub(r'<(circle|rect|polygon|path)\b([^>]*?fill="none"[^>]*?)/>',
                  lambda m: f'<{m.group(1)} class="dr" pathLength="1" style="--k:{next(n)}"{m.group(2)}/>', body)
    if live:
        body = f'<g class="drift">{body}</g>'
    return (f'<svg class="art" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMid slice" '
            f'aria-hidden="true" focusable="false"><rect width="{w}" height="{h}" fill="{bg}"/>{body}</svg>')


def _scatter(w, h, c, r):
    """A seeded constellation of tiny marks: the part of the art that differs most between two builds."""
    out = []
    for i in range(8 + r.randrange(6)):
        x, y = w * (0.04 + 0.92 * ((i * 0.618 + r.random() * 0.3) % 1)), h * (0.1 + 0.8 * r.random())
        k = r.randrange(3)
        if k == 0:
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{3 + r.randrange(4)}" fill="{c["muted"]}" fill-opacity=".4"/>')
        elif k == 1:
            out.append(f'<path d="M{x - 7:.0f} {y:.0f}h14M{x:.0f} {y - 7:.0f}v14" fill="none" stroke="{c["muted"]}" stroke-opacity=".5" stroke-width="1.5"/>')
        else:
            out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{9 + r.randrange(8)}" fill="none" stroke="{c["accent2"]}" stroke-opacity=".6" stroke-width="1.5"/>')
    return "".join(out)


def _arcs(w, h, c, r):
    cx, cy = w * (0.62 + r.random() * 0.22), h * (0.95 + r.random() * 0.3)
    rings = "".join(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{(i + 1) * h * 0.2:.0f}" fill="none" '
                    f'stroke="{c["ink"] if i % 3 == 0 else c["line"]}" stroke-width="{1.6 if i % 3 == 0 else 1.2}"/>'
                    for i in range(9))
    dot_r = h * 0.2 * (3 + r.randint(0, 2))
    return (f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{dot_r:.0f}" fill="{c["soft"]}"/>' + rings +
            f'<circle cx="{w * 0.2:.0f}" cy="{h * 0.3:.0f}" r="{h * 0.07:.0f}" fill="{c["accent"]}"/>')


def _tiles(w, h, c, r):
    s = h / 3
    cols = math.ceil(w / s)
    fills = [c["ink"], c["accent"], c["accent2"], c["surface"]]
    out = []
    for gy in range(3):
        for gx in range(cols):
            x, y, roll = gx * s, gy * s, r.random()
            f = fills[r.randrange(len(fills))]
            if roll < 0.42:
                continue
            if roll < 0.62:
                out.append(f'<circle cx="{x + s / 2:.0f}" cy="{y + s / 2:.0f}" r="{s * 0.42:.0f}" fill="{f}"/>')
            elif roll < 0.82:
                q = r.randrange(4)
                ox, oy = (x if q in (0, 3) else x + s), (y if q in (0, 1) else y + s)
                sx, sy = (1 if q in (0, 3) else -1), (1 if q in (0, 1) else -1)
                out.append(f'<path d="M{ox:.0f} {oy:.0f}h{sx * s:.0f}a{s:.0f} {s:.0f} 0 0 {1 if sx * sy > 0 else 0} '
                           f'{-sx * s:.0f} {sy * s:.0f}z" fill="{f}"/>')
            else:
                out.append(f'<rect x="{x + s * 0.12:.0f}" y="{y + s * 0.12:.0f}" width="{s * 0.76:.0f}" '
                           f'height="{s * 0.76:.0f}" fill="{f}"/>')
    return "".join(out)


def _contours(w, h, c, r):
    cx, cy = w * (0.58 + r.random() * 0.2), h * 0.55
    out = []
    for i in range(14):
        k = 0.5 + i * 0.2
        out.append(f'<rect x="{cx - 150 * k:.0f}" y="{cy - 90 * k:.0f}" width="{300 * k:.0f}" height="{180 * k:.0f}" '
                   f'rx="{40 * k:.0f}" fill="none" stroke="{c["muted"]}" stroke-opacity="{0.55 - i * 0.03:.2f}" stroke-width="1.5"/>')
    return "".join(out) + f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{h * 0.07:.0f}" fill="{c["accent"]}"/>'


def _dots(w, h, c, r):
    gap, ph1, ph2 = 40, r.random() * 6, r.random() * 6
    groups: dict[int, list[str]] = {}
    for gy in range(h // gap + 1):
        for gx in range(w // gap + 1):
            v = 0.5 + 0.5 * math.sin(gx * 0.45 + ph1) * math.cos(gy * 0.7 + ph2)
            size = 2 + round(v * 3) * 2
            groups.setdefault(size, []).append(f'<circle cx="{gx * gap + 20}" cy="{gy * gap + 20}" r="{size}"/>')
    fills = {2: c["line"], 4: c["muted"], 6: c["accent2"], 8: c["accent"]}
    return "".join(f'<g fill="{fills[s]}">{"".join(v)}</g>' for s, v in sorted(groups.items()))


def _blocks(w, h, c, r):
    cols = [c["tint1"], c["tint2"], c["tint3"], c["tint4"], c["soft"], c["surface"]]
    r.shuffle(cols)
    # a 12 x 10 unit mosaic, each cell (x, y, w, h) in units; gaps come from the inset
    cells = [(0, 0, 5, 6), (5, 0, 4, 3), (9, 0, 3, 5), (5, 3, 4, 5), (9, 5, 3, 5), (0, 6, 5, 4), (5, 8, 4, 2)]
    ux, uy, g = w / 12, h / 10, 10
    out = [f'<rect x="{x * ux + g / 2:.0f}" y="{y * uy + g / 2:.0f}" width="{cw * ux - g:.0f}" height="{ch * uy - g:.0f}" '
           f'rx="{min(w, h) * 0.05:.0f}" fill="{cols[i % len(cols)]}"/>' for i, (x, y, cw, ch) in enumerate(cells)]
    a, b = r.randrange(len(cells)), 3
    x, y, cw, ch = cells[a]
    out.append(f'<circle cx="{(x + cw / 2) * ux:.0f}" cy="{(y + ch / 2) * uy:.0f}" r="{min(cw * ux, ch * uy) * 0.22:.0f}" fill="{c["fill"]}"/>')
    x, y, cw, ch = cells[(a + b) % len(cells)]
    out.append(f'<rect x="{x * ux + cw * ux * 0.3:.0f}" y="{y * uy + ch * uy * 0.35:.0f}" width="{cw * ux * 0.4:.0f}" '
               f'height="{ch * uy * 0.3:.0f}" rx="{ch * uy * 0.15:.0f}" fill="{c["accent2"]}"/>')
    return "".join(out)


def _plates(w, h, c, r):
    ink, sw = c["ink"], 6
    cx = w * (0.3 + r.random() * 0.1)
    return (f'<rect x="{cx - 130 + 14:.0f}" y="{h * 0.2 + 14:.0f}" width="260" height="{h * 0.62:.0f}" fill="{ink}"/>'
            f'<rect x="{cx - 130:.0f}" y="{h * 0.2:.0f}" width="260" height="{h * 0.62:.0f}" fill="{c["surface"]}" stroke="{ink}" stroke-width="{sw}"/>'
            f'<circle cx="{w * 0.58:.0f}" cy="{h * 0.5:.0f}" r="{h * 0.28:.0f}" fill="{c["accent2"]}" stroke="{ink}" stroke-width="{sw}"/>'
            f'<path d="M{w * 0.72:.0f} {h * 0.82:.0f}l{h * 0.3:.0f} {-h * 0.55:.0f} {h * 0.3:.0f} {h * 0.55:.0f}z" fill="{c["bg2"]}" stroke="{ink}" stroke-width="{sw}" stroke-linejoin="round"/>')


def _topo(w, h, c, r):
    cx, cy = w * (0.68 + r.random() * 0.12), h * 0.5
    p1, p2, p3 = (r.random() * 6.28 for _ in range(3))
    out = []
    for k in range(16):
        base = h * (0.06 + k * 0.045)
        pts = []
        for i in range(48):
            t = i / 48 * 6.2832
            rad = base * (1 + 0.16 * math.sin(3 * t + p1 + k * 0.12) + 0.07 * math.sin(5 * t + p2) + 0.04 * math.sin(2 * t + p3))
            pts.append(f"{cx + rad * 1.55 * math.cos(t):.0f},{cy + rad * math.sin(t):.0f}")
        accent = k == 9
        out.append(f'<polygon points="{" ".join(pts)}" fill="none" stroke="{c["accent"] if accent else c["line"]}" '
                   f'stroke-width="{3 if accent else 1.5}" stroke-linejoin="round"/>')
    return "".join(out) + f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{h * 0.025:.0f}" fill="{c["accent2"]}"/>'


_KINDS = {"arcs": _arcs, "tiles": _tiles, "contours": _contours, "dots": _dots, "blocks": _blocks, "plates": _plates,
          "topo": _topo}


_SCATTERED = {"arcs", "contours", "topo"}  # the dense kinds (tiles, blocks, dots, plates) already fill the canvas


def art_svg(kind: str, seed: int, colors: dict, wide: bool = True, live: bool = False) -> str:
    """Decorative composition for a direction. `colors` is directions.build_palette(key)."""
    w, h = (1200, 400) if wide else (800, 640)
    r = random.Random(seed)
    body = _KINDS[kind](w, h, colors, r) + (_scatter(w, h, colors, r) if kind in _SCATTERED else "")
    return _wrap(w, h, body, colors["bg2"], live)


def ornament_svg(seed: int, color: str) -> str:
    """Strokes-only band ornament (rotated squares and rings) in a single colour; the page fades it with CSS."""
    r = random.Random(seed * 7 + 3)
    cx, cy = 300 + r.randint(-60, 60), 200 + r.randint(-40, 40)
    tilt = r.choice((0, 12, 20, 45))
    shapes = []
    for i in range(10):
        k = 28 + i * 24
        op = 0.9 - i * 0.07
        shape = (f'<circle cx="{cx}" cy="{cy}" r="{k}"' if i % 2 == 0 else
                 f'<rect x="{cx - k}" y="{cy - k}" width="{2 * k}" height="{2 * k}" rx="8" transform="rotate({tilt} {cx} {cy})"')
        shapes.append(f'{shape} fill="none" stroke="{color}" stroke-opacity="{op:.2f}" stroke-width="1.5"/>')
    dots = "".join(f'<circle cx="{r.randint(20, 580)}" cy="{r.randint(20, 380)}" r="{2 + r.randrange(3)}" fill="{color}"/>' for _ in range(7))
    return _wrap(600, 400, "".join(shapes) + dots, "none").replace('class="art"', 'class="orn"').replace('<rect width="600" height="400" fill="none"/>', "")


def grain_url(dark: bool) -> str:
    """CSS url() for a tiny feTurbulence noise tile (paper grain); white noise on dark grounds, black on light."""
    c = "1" if dark else "0"
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'><feTurbulence type='fractalNoise' "
           "baseFrequency='.8' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 " + c + " 0 0 0 0 " + c +
           " 0 0 0 0 " + c + " 0 0 0 .55 0'/></filter><rect width='100%' height='100%' filter='url(#n)'/></svg>")
    return f'url("data:image/svg+xml,{quote(svg)}")'


def pip_svg(colors: dict, seed: int) -> str:
    """Small corner ornament for the lead tile of a bento grid (also breaks the identical-card shape)."""
    k = seed % 3
    a = colors["accent"]
    shape = (f'<circle cx="16" cy="16" r="12" fill="{a}"/>' if k == 0 else
             f'<rect x="4" y="4" width="24" height="24" rx="6" fill="{a}"/>' if k == 1 else
             f'<path d="M4 28L16 4l12 24z" fill="{a}"/>')
    return f'<svg class="pip" viewBox="0 0 32 32" width="32" height="32" aria-hidden="true" focusable="false">{shape}</svg>'
