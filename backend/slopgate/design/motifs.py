"""Finished inline SVG motifs, one family per style, coloured from a brief's palette and varied by seed.

Small models draw weak SVG, so the brief hands them finished art. Every motif is pure geometry (no text, no
numbers, no claims), decorative (aria-hidden), well-formed XML, under 6 KB, and wired to the motion recipes:
stroked shapes carry pathLength="1" and --k (draw-on), sparkles carry class="spk" (sparkle), cassette reels
class="reel" (reel-spin), the riso second ink class="plate2" (misregister), and one element per motif class="drift".
Palette keys used: bg, surface, ink, muted, accent, accent2, line.
"""
from __future__ import annotations

import math
import random

from .art import art_svg

W, H = 1200, 640


def _svg(body: str, defs: str = "") -> str:
    return (f'<svg class="art draw" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" '
            f'aria-hidden="true" focusable="false">{"<defs>" + defs + "</defs>" if defs else ""}{body}</svg>')


def _n(v: float) -> str:
    return f"{v:.0f}"


def _closed(pts) -> str:
    """Smooth closed path through pts (Catmull-Rom as cubic Beziers)."""
    n, d = len(pts), f"M{_n(pts[0][0])} {_n(pts[0][1])}"
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        d += (f"C{_n(p1[0] + (p2[0] - p0[0]) / 6)} {_n(p1[1] + (p2[1] - p0[1]) / 6)} "
              f"{_n(p2[0] - (p3[0] - p1[0]) / 6)} {_n(p2[1] - (p3[1] - p1[1]) / 6)} {_n(p2[0])} {_n(p2[1])}")
    return d + "Z"


def _blob(cx, cy, rad, r, n=7, jitter=.22) -> str:
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n + r.uniform(-.2, .2)
        k = rad * (1 + r.uniform(-jitter, jitter))
        pts.append((cx + k * math.cos(a), cy + k * math.sin(a)))
    return _closed(pts)


def _spark(x, y, s) -> str:
    x, y, s = round(x), round(y), round(s)
    return f"M{x} {y - s}Q{x} {y} {x + s} {y}Q{x} {y} {x} {y + s}Q{x} {y} {x - s} {y}Q{x} {y} {x} {y - s}Z"


def _sparkles(r, fill, count, area=(0, 0, W, H)) -> str:
    x0, y0, x1, y1 = area
    return "".join(f'<path class="spk" style="--k:{i}" d="{_spark(r.uniform(x0, x1), r.uniform(y0, y1), r.uniform(10, 26))}" fill="{fill}"/>'
                   for i in range(count))


def _k(i: int) -> str:
    return f' pathLength="1" style="--k:{i}"'


# ---------------------------------------------------------------- the motifs

def _pixel(p, r, o):
    u, uid, gy = 10, o["uid"], 470
    defs = f'<pattern id="d{uid}" width="{2 * u}" height="{2 * u}" patternUnits="userSpaceOnUse"><path d="M0 0h{u}v{u}H0zM{u} {u}h{u}v{u}h-{u}z" fill="{p["line"]}"/></pattern>'

    def sprite(x0, y0, s, col):
        rows = [[r.random() < .55 for _ in range(4)] for _ in range(8)]
        rows[0][3] = rows[1][3] = rows[3][2] = rows[3][3] = rows[4][1] = True
        rows[2][2] = False  # an eye
        d = "".join(f"M{x0 + c * s} {y0 + y * s}h{s}v{s}h-{s}z" for y in range(8) for c in range(8) if rows[y][c if c < 4 else 7 - c])
        return f'<path class="sprite" d="{d}" fill="{col}"/>'

    stars = "".join(f'<path d="M{x} {y}h{u}v{u}h-{u}zM{x - u} {y + u}h{3 * u}v{u}h-{3 * u}zM{x} {y + 2 * u}h{u}v{u}h-{u}z" fill="{p["muted"]}"/>'
                    for x, y in ((r.randrange(4, 50) * 10, r.randrange(3, 16) * 10), (r.randrange(60, 110) * 10, r.randrange(3, 12) * 10),
                                 (r.randrange(20, 90) * 10, r.randrange(4, 20) * 10)))
    plat = r.randrange(5, 40) * 10
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><rect y="{gy}" width="{W}" height="{H - gy}" fill="url(#d{uid})"/>'
            f'<rect y="{gy - u}" width="{W}" height="{u}" fill="{p["ink"]}"/>' + stars +
            f'<path d="M{plat} 330h200v20h-200z" fill="{p["accent2"]}"/>'
            + sprite(r.randrange(66, 84) * 10, gy - u - 160, 20, p["accent"]) + sprite(plat + 60, 330 - 80, 10, p["ink"]))
    return _svg(body, defs)


def _horizon(p, r, o):
    hy, vx, uid = H * r.uniform(.5, .58), W * r.uniform(.35, .65), o["uid"]
    sx, rad = vx + r.uniform(-260, 260), H * r.uniform(.22, .3)
    grid = "".join(f"M{_n(vx + i * 22)} {_n(hy)}L{_n(vx + i * 150)} {H}" for i in range(-12, 13))
    grid += "".join(f"M0 {_n(hy + (H - hy) * (k / 9) ** 1.8)}H{W}" for k in range(1, 10))
    ridge = " ".join(f"{_n(x)},{_n(hy - r.uniform(8, 70) * (1 - abs(x - sx) / W))}" for x in range(0, W + 1, 100))
    defs, sun = "", f'<circle cx="{_n(sx)}" cy="{_n(hy - rad * .35)}" r="{_n(rad)}" fill="{p["accent2"]}"'
    if o.get("sun"):
        bars = "".join(f'<rect y="{_n(hy - rad * .35 + k * rad * .16)}" width="{W}" height="{_n(4 + k * 2.2)}"/>' for k in range(6))
        defs = f'<mask id="m{uid}"><rect width="{W}" height="{H}" fill="#fff"/><g fill="#000">{bars}</g></mask>'
        sun += f' mask="url(#m{uid})"'
    stars = "".join(f'<circle cx="{_n(r.uniform(0, W))}" cy="{_n(r.uniform(10, hy - 40))}" r="{r.choice((1.5, 2, 3))}" fill="{p["muted"]}"/>' for _ in range(10))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>{stars}<g class="drift">{sun}/></g>'
            f'<polygon points="0,{_n(hy)} {ridge} {W},{_n(hy)}" fill="{p["surface"]}"/>'
            f'<rect y="{_n(hy)}" width="{W}" height="{_n(H - hy)}" fill="{p["bg"]}"/>'
            f'<path d="{grid}" fill="none" stroke="{p["accent"]}" stroke-opacity=".5" stroke-width="1.5"{_k(0)}/>'
            f'<path d="M0 {_n(hy)}H{W}" stroke="{p["accent"]}" stroke-width="3"{_k(1)}/>')
    return _svg(body, defs)


def _chrome(p, r, o):
    uid, cx, cy = o["uid"], W * r.uniform(.55, .72), H * r.uniform(.42, .56)
    defs = (f'<linearGradient id="g{uid}" x1="0" y1="0" x2=".3" y2="1"><stop offset="0" stop-color="#fff"/><stop offset=".38" stop-color="{p["surface"]}"/>'
            f'<stop offset=".5" stop-color="{p["ink"]}"/><stop offset=".53" stop-color="#fff"/><stop offset=".75" stop-color="{p["accent2"]}"/>'
            f'<stop offset="1" stop-color="{p["ink"]}"/></linearGradient>')
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<path d="{_blob(cx - 260, cy + 120, 90, r, 6)}" fill="{p["accent"]}"/>'
            f'<path d="{_blob(cx, cy, 210, r, 6)}" fill="url(#g{uid})" stroke="{p["line"]}" stroke-width="2"/>'
            f'<ellipse cx="{_n(cx - 70)}" cy="{_n(cy - 90)}" rx="70" ry="26" fill="#fff" fill-opacity=".7" transform="rotate(-25 {_n(cx - 70)} {_n(cy - 90)})"/>'
            + _sparkles(r, p["ink"], 3, (60, 40, W - 60, H - 40)) + _sparkles(r, p["accent"], 2, (cx - 300, 40, cx + 300, H - 40)))
    return _svg(body, defs)


def _cassette(p, r, o):
    x, y, a = W * r.uniform(.28, .4), H * r.uniform(.16, .26), r.uniform(-7, 7)
    ink, sw = p["ink"], 4

    def reel(cx, cy, tape):
        spokes = "".join(f"M{_n(cx)} {_n(cy)}L{_n(cx + 26 * math.cos(t))} {_n(cy + 26 * math.sin(t))}" for t in (0, 2.094, 4.189))
        return (f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{tape}" fill="{p["muted"]}" fill-opacity=".55"/>'
                f'<g class="reel"><circle cx="{_n(cx)}" cy="{_n(cy)}" r="30" fill="{p["surface"]}" stroke="{ink}" stroke-width="3"/>'
                f'<path d="{spokes}" stroke="{ink}" stroke-width="5" stroke-linecap="round"/><circle cx="{_n(cx)}" cy="{_n(cy)}" r="7" fill="{ink}"/></g>')
    left = r.randrange(44, 60)
    lines = "".join(f'<path d="M{_n(x + 50)} {_n(y + 70 + k * 26)}H{_n(x + 470)}" stroke="{ink}" stroke-opacity=".35" stroke-width="2"{_k(k)}/>' for k in range(2))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<circle cx="{_n(x + 520)}" cy="{_n(y + 60)}" r="{r.randrange(150, 210)}" fill="{p["accent2"]}" fill-opacity=".85"/>'
            f'<g transform="rotate({a:.1f} {_n(x + 260)} {_n(y + 165)})">'
            f'<rect x="{_n(x)}" y="{_n(y)}" width="520" height="330" rx="22" fill="{p["surface"]}" stroke="{ink}" stroke-width="{sw}"/>'
            f'<rect x="{_n(x + 30)}" y="{_n(y + 26)}" width="460" height="196" rx="10" fill="{p["accent"]}"/>{lines}'
            f'<rect x="{_n(x + 140)}" y="{_n(y + 116)}" width="240" height="78" rx="39" fill="{p["bg"]}" stroke="{ink}" stroke-width="3"/>'
            + reel(x + 190, y + 155, left) + reel(x + 330, y + 155, 84 - left) +
            f'<path d="M{_n(x + 110)} {_n(y + 330)}L{_n(x + 140)} {_n(y + 268)}H{_n(x + 380)}L{_n(x + 410)} {_n(y + 330)}" fill="{p["bg"]}" stroke="{ink}" stroke-width="3"/>'
            + "".join(f'<circle cx="{_n(cx)}" cy="{_n(y + 300)}" r="9" fill="{p["surface"]}" stroke="{ink}" stroke-width="2"/>' for cx in (x + 190, x + 330))
            + "".join(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="5" fill="{p["muted"]}"/>' for cx, cy in ((x + 16, y + 16), (x + 504, y + 16), (x + 16, y + 314), (x + 504, y + 314)))
            + "</g>")
    return _svg(body)


def _deco(p, r, o):
    cx, base, thin = W * r.uniform(.42, .62), H + 10, o.get("thin")
    n, sw = r.choice((24, 28, 32)), (1.2 if thin else 2)
    rays = "".join(f'<path d="M{_n(cx + 70 * math.cos(t))} {_n(base + 70 * math.sin(t))}L{_n(cx + rad * math.cos(t))} {_n(base + rad * math.sin(t))}"{_k(i)}/>'
                   for i in range(n + 1) for t, rad in [(math.pi + math.pi * i / n, H * (.95 if i % 2 else .7))])
    arcs = "".join(f'<path d="M{_n(cx - k)} {base}A{_n(k)} {_n(k)} 0 0 1 {_n(cx + k)} {base}"{_k(n + j)}/>' for j, k in enumerate((H * .28, H * .45, H * .62)))
    zig = " ".join(f"{_n(cx + dx)},{_n(base - dy)}" for dx, dy in ((-200, 0), (-200, 40), (-140, 40), (-140, 80), (-70, 80), (-70, 120), (70, 120), (70, 80),
                                                                     (140, 80), (140, 40), (200, 40), (200, 0)))
    frame = "".join(f'<rect x="{k}" y="{k}" width="{W - 2 * k}" height="{H - 2 * k}"{_k(n + 4 + i)}/>' for i, k in enumerate((22, 34)))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><g fill="none" stroke="{p["accent"]}" stroke-width="{sw}">{rays}{arcs}{frame}</g>'
            f'<polygon points="{zig}" fill="{p["surface"]}" stroke="{p["accent"]}" stroke-width="{sw}"/>')
    return _svg(body)


def _swiss(p, r, o):
    cw, rh = W / 12, H / 6
    grid = "".join(f"M{_n(i * cw)} 0V{H}" for i in range(1, 12)) + "".join(f"M0 {_n(j * rh)}H{W}" for j in range(1, 6))
    c, row = r.randrange(6, 11), r.randrange(2, 5)
    b1, b2 = r.randrange(0, 4), r.randrange(1, 5)
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><path d="{grid}" stroke="{p["line"]}" stroke-width="1"/>'
            f'<circle cx="{_n(c * cw)}" cy="{_n(row * rh)}" r="{_n(rh * r.uniform(1.4, 2.1))}" fill="{p["accent"]}"/>'
            f'<rect x="{_n(b1 * cw)}" y="{_n(b2 * rh - 10)}" width="{_n(cw * r.randrange(4, 7))}" height="20" fill="{p["ink"]}"/>'
            f'<rect x="{_n(r.randrange(1, 5) * cw - 10)}" y="0" width="20" height="{_n(rh * r.randrange(2, 5))}" fill="{p["ink"]}"/>'
            f'<rect x="{_n(r.randrange(8, 11) * cw)}" y="{_n(r.randrange(4, 6) * rh)}" width="{_n(cw)}" height="{_n(cw)}" fill="{p["accent2"]}"/>'
            f'<circle cx="{_n(c * cw)}" cy="{_n(row * rh)}" r="6" fill="{p["ink"]}"/>')
    return _svg(body)


def _riso(p, r, o):
    uid, mono = o["uid"], o.get("mono")
    c1, c2 = (p["ink"], p["ink"]) if mono else (p["accent"], p["accent2"])
    defs = (f'<pattern id="h{uid}" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(15)"><circle cx="7" cy="7" r="3.6" fill="{c1}"/></pattern>'
            f'<pattern id="i{uid}" width="11" height="11" patternUnits="userSpaceOnUse" patternTransform="rotate(75)"><circle cx="5.5" cy="5.5" r="2.4" fill="{c2}"/></pattern>')
    cx, cy = W * r.uniform(.55, .7), H * r.uniform(.42, .58)
    plate1 = (f'<g style="mix-blend-mode:multiply"><circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(H * .36)}" fill="url(#h{uid})"/>'
              f'<path d="{_blob(cx - 220, cy + 60, 120, r)}" fill="{c1}" fill-opacity=".9"/></g>')
    plate2 = "" if mono else (f'<g class="plate2"><path d="{_blob(cx + 120, cy - 40, 170, r)}" fill="url(#i{uid})"/>'
                              f'<rect x="{_n(cx - 330)}" y="{_n(cy - 200)}" width="180" height="180" fill="{c2}" fill-opacity=".85" transform="rotate({r.randrange(-12, 12)} {_n(cx - 240)} {_n(cy - 110)})"/></g>')
    rules = "" if not mono else "".join(f'<path d="M{x} 40V{H - 40}" stroke="{p["line"]}" stroke-width="1.5"/>' for x in (300, 600, 900))
    return _svg(f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>{rules}{plate1}{plate2}', defs)


def _blueprint(p, r, o):
    uid, ink, cx, cy = o["uid"], p["ink"], W * r.uniform(.5, .6), H * r.uniform(.4, .48)
    pw, ph = r.randrange(32, 44) * 10, r.randrange(20, 26) * 10
    defs = (f'<pattern id="s{uid}" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0H0V16" fill="none" stroke="{p["line"]}" stroke-width=".6"/></pattern>'
            f'<pattern id="b{uid}" width="80" height="80" patternUnits="userSpaceOnUse"><rect width="80" height="80" fill="url(#s{uid})"/>'
            f'<path d="M80 0H0V80" fill="none" stroke="{p["line"]}" stroke-width="1.4"/></pattern>'
            f'<marker id="a{uid}" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{ink}"/></marker>')
    x0, y0, hx = cx - pw / 2, cy - ph / 2, cx - pw * .22
    dim = f'marker-start="url(#a{uid})" marker-end="url(#a{uid})"'
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><rect width="{W}" height="{H}" fill="url(#b{uid})"/>'
            f'<g fill="none" stroke="{ink}" stroke-width="2.5"><rect x="{_n(x0)}" y="{_n(y0)}" width="{pw}" height="{ph}" rx="28"{_k(0)}/>'
            f'<circle cx="{_n(hx)}" cy="{_n(cy)}" r="{_n(ph * .26)}"{_k(1)}/>'
            + "".join(f'<circle cx="{_n(x0 + pw - 60)}" cy="{_n(cy + d)}" r="14"{_k(2 + i)}/>' for i, d in enumerate((-ph * .25, ph * .25))) +
            f'<path d="M{_n(x0)} {_n(y0 + ph + 20)}V{_n(y0 + ph + 70)}M{_n(x0 + pw)} {_n(y0 + ph + 20)}V{_n(y0 + ph + 70)}" stroke-width="1.5"{_k(4)}/>'
            f'<path d="M{_n(x0)} {_n(y0 + ph + 52)}H{_n(x0 + pw)}" stroke-width="1.5" {dim}{_k(5)}/>'
            f'<path d="M{_n(x0 - 70)} {_n(y0)}V{_n(y0 + ph)}" stroke-width="1.5" {dim}{_k(6)}/>'
            f'<rect x="{W - 300}" y="{H - 120}" width="260" height="90" stroke-width="1.5"{_k(7)}/>'
            f'<path d="M{W - 300} {H - 80}H{W - 40}M{W - 170} {H - 80}V{H - 30}" stroke-width="1"{_k(8)}/></g>'
            f'<path d="M{_n(hx - ph * .36)} {_n(cy)}H{_n(hx + ph * .36)}M{_n(hx)} {_n(cy - ph * .36)}V{_n(cy + ph * .36)}" stroke="{p["accent"]}" stroke-width="1.5" stroke-dasharray="14 5 3 5"/>')
    return _svg(body, defs)


def _bez(p0, p1, p2, p3, t):
    u = 1 - t
    return tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3))


def _leaf(x, y, ang, ln, k) -> str:
    tx, ty = x + ln * math.cos(ang), y + ln * math.sin(ang)
    nx, ny = -math.sin(ang) * ln * .32, math.cos(ang) * ln * .32
    mx, my = (x + tx) / 2, (y + ty) / 2
    return f'<path d="M{_n(x)} {_n(y)}Q{_n(mx + nx)} {_n(my + ny)} {_n(tx)} {_n(ty)}Q{_n(mx - nx)} {_n(my - ny)} {_n(x)} {_n(y)}Z"{_k(k)}/>'


def _botanical(p, r, o):
    out, k = [], 0
    if o.get("sun"):
        out.append(f'<circle class="drift" cx="{_n(W * r.uniform(.7, .85))}" cy="{_n(H * .3)}" r="{_n(H * .22)}" fill="{p["accent2"]}" fill-opacity=".6"/>')
    if o.get("laurel"):
        cx, cy, rad = W * .5, H * .58, H * .34
        for side in (-1, 1):
            for i in range(9):
                t = math.pi / 2 + side * (.25 + i * .26)
                x, y = cx + rad * math.cos(t), cy + rad * math.sin(t)
                out.append(_leaf(x, y, t + side * 1.25, 46 - i * 1.5, k))
                k += 1
        stems = f'<path d="M{_n(cx - 30)} {_n(cy + rad)}A{_n(rad)} {_n(rad)} 0 0 1 {_n(cx - rad)} {_n(cy - 20)}M{_n(cx + 30)} {_n(cy + rad)}A{_n(rad)} {_n(rad)} 0 0 0 {_n(cx + rad)} {_n(cy - 20)}"{_k(k)}/>'
    else:
        stems = ""
        for s in range(r.choice((2, 3))):
            x0 = W * (.45 + s * .16 + r.uniform(-.05, .05))
            pts = ((x0, H + 10), (x0 + r.uniform(-80, 80), H * .7), (x0 + r.uniform(-140, 140), H * .4), (x0 + r.uniform(-90, 90), H * r.uniform(.12, .25)))
            stems += f'<path d="M{_n(pts[0][0])} {_n(pts[0][1])}C{" ".join(f"{_n(a)} {_n(b)}" for a, b in pts[1:])}"{_k(k)}/>'
            k += 1
            for i, t in enumerate((.25, .38, .5, .62, .74, .86)):
                x, y = _bez(*pts, t)
                x2, y2 = _bez(*pts, t + .01)
                ang = math.atan2(y2 - y, x2 - x) + (.9 if i % 2 else -.9)
                out.append(_leaf(x, y, ang, (110 - i * 10) * r.uniform(.8, 1.1), k))
                k += 1
            if o.get("flowers"):
                fx, fy = pts[3]
                out.append("".join(f'<circle cx="{_n(fx + 18 * math.cos(a))}" cy="{_n(fy + 18 * math.sin(a))}" r="13" fill="{p["accent2"]}"/>'
                                   for a in (0, 1.257, 2.513, 3.77, 5.027)) + f'<circle cx="{_n(fx)}" cy="{_n(fy)}" r="9" fill="{p["accent"]}"/>')
            else:
                out.append(f'<circle cx="{_n(pts[3][0])}" cy="{_n(pts[3][1])}" r="9" fill="{p["accent2"]}"/>')
    leaves = "".join(x for x in out if x.startswith("<path"))
    rest = "".join(x for x in out if not x.startswith("<path"))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>{rest}'
            f'<g fill="{p["surface"]}" stroke="{p["accent"]}" stroke-width="2" stroke-linejoin="round">{leaves}</g>'
            f'<g fill="none" stroke="{p["ink"]}" stroke-width="2.5" stroke-linecap="round">{stems}</g>')
    return _svg(body)


def _terminal(p, r, o):
    uid, x, y, pw, ph = o["uid"], W * .14, H * .14, W * .72, H * .72
    defs = f'<pattern id="l{uid}" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 .5H4" stroke="{p["ink"]}" stroke-opacity=".08"/></pattern>'
    rows, yy = [], y + 96
    for i in range(r.randrange(5, 8)):
        ind = r.choice((0, 0, 28, 56))
        rows.append(f'<rect x="{_n(x + 90 + ind)}" y="{_n(yy)}" width="{r.randrange(12, 56) * 10}" height="14" rx="3" '
                    f'fill="{p["accent2"] if i == 2 else p["muted"]}" fill-opacity="{1 if i == 2 else .45}"/>')
        yy += 34
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(pw)}" height="{_n(ph)}" rx="10" fill="{p["surface"]}" stroke="{p["line"]}" stroke-width="2"/>'
            f'<path d="M{_n(x)} {_n(y + 52)}H{_n(x + pw)}" stroke="{p["line"]}" stroke-width="2"{_k(0)}/>'
            f'<rect x="{_n(x + 24)}" y="{_n(y + 18)}" width="96" height="16" rx="3" fill="{p["accent"]}"/>'
            f'<path d="M{_n(x + 40)} {_n(y + 92)}l18 14l-18 14" fill="none" stroke="{p["accent"]}" stroke-width="5"{_k(1)}/>' + "".join(rows) +
            f'<rect class="blink" x="{_n(x + 90)}" y="{_n(yy)}" width="16" height="28" fill="{p["accent"]}"/>'
            f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(pw)}" height="{_n(ph)}" rx="10" fill="url(#l{uid})"/>')
    return _svg(body, defs)


def _memphis(p, r, o):
    out, k = [], 0
    for _ in range(3):
        x, y, a, s = r.uniform(40, W - 360), r.uniform(60, H - 60), r.uniform(14, 26), r.uniform(28, 40)
        out.append(f'<path d="M{_n(x)} {_n(y)}q{_n(s / 2)} {_n(-a)} {_n(s)} 0' + f"t{_n(s)} 0" * 7 + f'" fill="none" stroke="{p["ink"]}" stroke-width="6" stroke-linecap="round"{_k(k)}/>')
        k += 1
    zx, zy = r.uniform(60, W - 400), r.uniform(80, H - 80)
    out.append(f'<path d="M{_n(zx)} {_n(zy)}' + "l30 -30l30 30" * 5 + f'" fill="none" stroke="{p["accent2"]}" stroke-width="6" stroke-linejoin="round"{_k(k)}/>')
    for i in range(9):
        x, y, s, col = r.uniform(30, W - 30), r.uniform(30, H - 30), r.uniform(14, 30), (p["accent"], p["accent2"], p["ink"])[i % 3]
        kind = i % 4
        if kind == 0:
            out.append(f'<path d="M{_n(x)} {_n(y - s)}L{_n(x + s)} {_n(y + s)}H{_n(x - s)}Z" fill="{col}" transform="rotate({r.randrange(0, 90)} {_n(x)} {_n(y)})"/>')
        elif kind == 1:
            out.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(s * .7)}" fill="{col}"/>')
        elif kind == 2:
            out.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(s)}" fill="none" stroke="{col}" stroke-width="5"/>')
        else:
            out.append(f'<path d="M{_n(x - s)} {_n(y)}h{_n(2 * s)}" stroke="{col}" stroke-width="7" stroke-linecap="round" transform="rotate({r.randrange(-60, 60)} {_n(x)} {_n(y)})"/>')
    hx, uid = W * r.uniform(.6, .8), o["uid"]
    defs = f'<pattern id="p{uid}" width="20" height="20" patternUnits="userSpaceOnUse"><circle cx="10" cy="10" r="3" fill="{p["ink"]}"/></pattern>'
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<path d="M{_n(hx - 220)} {H}A220 220 0 0 1 {_n(hx + 220)} {H}Z" fill="{p["accent"]}" fill-opacity=".9"/>'
            f'<g transform="rotate(-8 200 140)"><rect x="80" y="60" width="240" height="160" fill="{p["surface"]}"/>'
            f'<rect x="90" y="70" width="220" height="140" fill="url(#p{uid})"/></g>' + "".join(out))
    return _svg(body, defs)


def _orbit(p, r, o):
    cx, cy, rad, tilt = W * r.uniform(.58, .7), H * r.uniform(.45, .55), H * r.uniform(.16, .22), r.uniform(-24, -10)
    ring = lambda sweep: (f'<path d="M{_n(cx - rad * 1.9)} {_n(cy)}A{_n(rad * 1.9)} {_n(rad * .5)} 0 0 {sweep} {_n(cx + rad * 1.9)} {_n(cy)}" '
                          f'fill="none" stroke="{p["ink"]}" stroke-width="5" transform="rotate({tilt:.0f} {_n(cx)} {_n(cy)})"/>')
    orbits = "".join(f'<ellipse cx="{_n(cx)}" cy="{_n(cy)}" rx="{_n(rad * k)}" ry="{_n(rad * k * .42)}" fill="none" stroke="{p["line"]}" stroke-width="1.5" '
                     f'stroke-dasharray="6 10" transform="rotate({_n(tilt + 8 * k)} {_n(cx)} {_n(cy)})"/>' for k in (2.6, 3.4))
    ox, oy = cx + rad * 2.6 * .86, cy - rad * 2.6 * .42 * .5
    stars = "".join(f'<circle cx="{_n(r.uniform(0, W))}" cy="{_n(r.uniform(0, H))}" r="{r.choice((1.5, 2, 3))}" fill="{p["muted"]}"/>' for _ in range(14))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>{stars}{orbits}{ring(0)}'
            f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(rad)}" fill="{p["accent"]}"/>'
            f'<path d="M{_n(cx - rad * .2)} {_n(cy - rad)}A{_n(rad)} {_n(rad)} 0 0 1 {_n(cx - rad * .2)} {_n(cy + rad)}A{_n(rad * .7)} {_n(rad)} 0 0 0 {_n(cx - rad * .2)} {_n(cy - rad)}Z" fill="{p["ink"]}" fill-opacity=".12"/>'
            f'{ring(1)}<g class="drift"><rect x="{_n(ox - 22)}" y="{_n(oy - 9)}" width="44" height="18" rx="9" fill="{p["accent2"]}" '
            f'transform="rotate({tilt:.0f} {_n(ox)} {_n(oy)})"/></g>'
            f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(rad * 3.9)}" fill="none" stroke="{p["surface"]}" stroke-width="14"{_k(0)}/>')
    return _svg(body)


def _hud(p, r, o):
    cx, cy, a = W * r.uniform(.45, .58), H * .5, p["accent"]
    ticks = "".join(f"M{_n(cx + 132 * math.cos(t))} {_n(cy + 132 * math.sin(t))}L{_n(cx + (150 if i % 3 == 0 else 142) * math.cos(t))} "
                    f"{_n(cy + (150 if i % 3 == 0 else 142) * math.sin(t))}" for i in range(24) for t in [i * math.pi / 12])
    b, s = 190, 40
    brackets = "".join(f"M{_n(cx + sx * b)} {_n(cy + sy * (b - s))}V{_n(cy + sy * b)}H{_n(cx + sx * (b - s))}" for sx in (-1, 1) for sy in (-1, 1))

    def panel(x, y, w, h, k):
        c = 18
        return f'<path d="M{_n(x)} {_n(y)}h{_n(w - c)}l{c} {c}v{_n(h - c)}h{_n(-(w - c))}l{-c} {-c}Z" fill="{p["surface"]}" fill-opacity=".7" stroke="{p["line"]}" stroke-width="2"{_k(k)}/>'
    px = r.choice((60, 80))
    filled = r.randrange(3, 9)
    seg = "".join(f'<rect x="{_n(W - 330 + i * 26)}" y="{H - 90}" width="18" height="26" fill="{a if i < filled else "none"}" stroke="{a}" stroke-width="2"/>' for i in range(10))
    bars = "".join(f'<rect x="{px + 24}" y="{_n(H * .3 + 34 + i * 30)}" width="{r.randrange(8, 20) * 10}" height="10" fill="{p["muted"]}" fill-opacity=".6"/>' for i in range(4))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>' + panel(px, H * .3, 280, 170, 0) + bars +
            f'<g fill="none" stroke="{a}" stroke-width="2"><circle cx="{_n(cx)}" cy="{_n(cy)}" r="120"{_k(1)}/>'
            f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="64" stroke="{p["line"]}"{_k(2)}/><path d="{ticks}"{_k(3)}/>'
            f'<path d="M{_n(cx - 100)} {_n(cy)}h70M{_n(cx + 30)} {_n(cy)}h70M{_n(cx)} {_n(cy - 100)}v70M{_n(cx)} {_n(cy + 30)}v70"{_k(4)}/>'
            f'<path d="{brackets}" stroke-width="4"{_k(5)}/></g>{seg}'
            f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="6" fill="{p["accent2"]}"/>')
    return _svg(body)


def _blobs(p, r, o):
    uid, cx, cy = o["uid"], W * r.uniform(.58, .7), H * r.uniform(.48, .56)
    defs = (f'<radialGradient id="r{uid}" cx=".32" cy=".28" r=".75"><stop offset="0" stop-color="#fff" stop-opacity=".55"/>'
            f'<stop offset=".55" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".12"/></radialGradient>') if o.get("clay") or o.get("face") else ""
    big = _blob(cx, cy, 190, r, 7, .18)
    shade = f'<path d="{big}" fill="url(#r{uid})"/>' if defs else ""
    face = ""
    if o.get("face"):
        face = (f'<circle cx="{_n(cx - 50)}" cy="{_n(cy - 10)}" r="11" fill="{p["ink"]}"/><circle cx="{_n(cx + 50)}" cy="{_n(cy - 10)}" r="11" fill="{p["ink"]}"/>'
                f'<path d="M{_n(cx - 22)} {_n(cy + 26)}q22 18 44 0" fill="none" stroke="{p["ink"]}" stroke-width="5" stroke-linecap="round"{_k(0)}/>'
                f'<ellipse cx="{_n(cx - 86)}" cy="{_n(cy + 22)}" rx="20" ry="12" fill="{p["accent2"]}" fill-opacity=".6"/>'
                f'<ellipse cx="{_n(cx + 86)}" cy="{_n(cy + 22)}" rx="20" ry="12" fill="{p["accent2"]}" fill-opacity=".6"/>'
                + _sparkles(r, p["accent2"], 4, (cx - 380, 30, cx + 320, H - 30)))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<ellipse cx="{_n(cx)}" cy="{_n(cy + 210)}" rx="180" ry="22" fill="{p["ink"]}" fill-opacity=".08"/>'
            f'<g class="drift"><path d="{_blob(cx - 300, cy + 60, 120, r)}" fill="{p["accent2"]}"/></g>'
            f'<path d="{_blob(cx + 210, cy - 150, 80, r)}" fill="{p["surface"]}" stroke="{p["line"]}" stroke-width="2"/>'
            f'<path d="{big}" fill="{p["accent"]}"/>{shade}{face}')
    return _svg(body, defs)


def _glass(p, r, o):
    uid = o["uid"]
    defs = f'<filter id="f{uid}" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="46"/></filter>'
    fields = "".join(f'<circle cx="{_n(W * r.uniform(*xs))}" cy="{_n(H * r.uniform(*ys))}" r="{_n(r.uniform(130, 210))}" fill="{c}"/>'
                     for xs, ys, c in (((.55, .8), (.15, .4), p["accent"]), ((.7, .95), (.55, .9), p["accent2"]), ((.25, .45), (.6, .95), p["muted"])))
    x, y, pw, ph = W * .16, H * .2, W * .5, H * .6
    chips = "".join(f'<rect x="{_n(x + 40 + i * 150)}" y="{_n(y + ph - 90)}" width="130" height="44" rx="22" fill="#fff" fill-opacity=".16"/>' for i in range(3))
    lines = "".join(f'<rect x="{_n(x + 40)}" y="{_n(y + 50 + i * 30)}" width="{r.randrange(18, 42) * 10}" height="12" rx="6" fill="#fff" fill-opacity=".28"/>' for i in range(3))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><g class="drift" filter="url(#f{uid})" opacity=".85">{fields}</g>'
            f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(pw)}" height="{_n(ph)}" rx="28" fill="#fff" fill-opacity=".1" stroke="#fff" stroke-opacity=".38" stroke-width="1.5"{_k(0)}/>'
            + lines + chips)
    return _svg(body, defs)


def _atomic(p, r, o):
    cx, cy, rad = W * r.uniform(.6, .72), H * r.uniform(.4, .55), H * r.uniform(.3, .38)
    n = r.choice((12, 14, 16))
    star = " ".join(f"{_n(cx + (rad if i % 2 == 0 else rad * .42) * math.cos(i * math.pi / n))},{_n(cy + (rad if i % 2 == 0 else rad * .42) * math.sin(i * math.pi / n))}"
                    for i in range(2 * n))
    ax, ay = W * r.uniform(.18, .3), H * r.uniform(.3, .6)
    atom = "".join(f'<ellipse cx="{_n(ax)}" cy="{_n(ay)}" rx="90" ry="30" transform="rotate({d} {_n(ax)} {_n(ay)})"{_k(i)}/>' for i, d in enumerate((0, 60, 120)))
    boom = lambda x, y, s, c, a: (f'<path d="M{_n(x)} {_n(y)}q{_n(s)} {_n(-s * .9)} {_n(s * 2)} 0q{_n(-s)} {_n(-s * .35)} {_n(-s * 2)} 0z" fill="{c}" '
                                  f'transform="rotate({a} {_n(x + s)} {_n(y)})"/>')
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><g class="drift"><polygon points="{star}" fill="{p["accent2"]}"/></g>'
            + boom(cx - 300, cy + 150, 90, p["accent"], r.randrange(-30, 10)) + boom(cx + 60, cy - 220, 70, p["ink"], r.randrange(-20, 30))
            + f'<g fill="none" stroke="{p["ink"]}" stroke-width="3">{atom}</g><circle cx="{_n(ax)}" cy="{_n(ay)}" r="12" fill="{p["accent"]}"/>'
            + "".join(f'<circle cx="{_n(W * .08 + 26 * (i % 3))}" cy="{_n(H * .82 + 26 * (i // 3))}" r="6" fill="{p["accent"]}"/>' for i in range(9)))
    return _svg(body)


def _speed(p, r, o):
    sk, x, out = r.randrange(160, 260), W * r.uniform(.35, .5), []
    for i, c in enumerate((p["accent"], p["ink"], p["accent2"], p["line"], p["accent"])):
        w = r.randrange(30, 120)
        out.append(f'<polygon points="{_n(x)},0 {_n(x + w)},0 {_n(x + w - sk)},{H} {_n(x - sk)},{H}" fill="{c}"/>')
        x += w + r.randrange(16, 60)
    lanes = "".join(f'<path d="M{W} {_n(H * .55 + k * 40)}A{_n(500 + k * 40)} {_n(500 + k * 40)} 0 0 0 {_n(W - 500 - k * 40)} {H + 40}" fill="none" '
                    f'stroke="{p["surface"]}" stroke-width="4"{_k(k)}/>' for k in range(4))
    return _svg(f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>' + "".join(out) + lanes)


def _paper(p, r, o):
    x0, y0, x1, y1 = W * .4, H * .16, W * .86, H * .84
    top = " ".join(f"{_n(x)},{_n(y0 + r.uniform(-8, 8))}" for x in range(int(x0), int(x1) + 1, 24))
    sheet = f"{top} {_n(x1)},{_n(y1)} {_n(x0)},{_n(y1)}"
    tape = lambda x, y, a: f'<rect x="{_n(x - 60)}" y="{_n(y - 16)}" width="120" height="32" fill="{p["accent2"]}" fill-opacity=".75" transform="rotate({a} {_n(x)} {_n(y)})"/>'
    ax, ay = W * .1, H * r.uniform(.6, .8)
    arrow = (f'M{_n(ax)} {_n(ay)}Q{_n(ax + 120)} {_n(ay - 160)} {_n(ax + 260)} {_n(ay - 90)}T{_n(x0 - 30)} {_n(H * .38)}'
             f'm-26 -4l26 4l-10 24')
    star = "".join(f"{'M' if i == 0 else 'L'}{_n(W * .2 + 40 * math.cos(i * 2.513))} {_n(H * .22 + 40 * math.sin(i * 2.513))}" for i in range(6))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><g transform="rotate({r.uniform(-3, 3):.1f} {_n((x0 + x1) / 2)} {_n((y0 + y1) / 2)})">'
            f'<polygon points="{sheet}" transform="translate(8 10)" fill="{p["ink"]}" fill-opacity=".1"/><polygon points="{sheet}" fill="{p["surface"]}"/>'
            f'<rect x="{_n(x0 + 30)}" y="{_n(y0 + 40)}" width="{_n(x1 - x0 - 60)}" height="{_n(y1 - y0 - 70)}" fill="none" stroke="{p["accent"]}" stroke-width="2.5" stroke-dasharray="10 8"/>'
            + tape(x0 + 10, y0 + 6, -32) + tape(x1 - 10, y0 + 6, 28) + "</g>"
            f'<g fill="none" stroke="{p["ink"]}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><path d="{arrow}"{_k(0)}/>'
            f'<path d="{star}" stroke="{p["accent"]}"{_k(1)}/></g>')
    return _svg(body)


def _grunge(p, r, o):
    uid = o["uid"]
    defs = (f'<filter id="n{uid}"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="{uid % 97}"/>'
            f'<feColorMatrix values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 .6 0"/></filter>')
    by = H * r.uniform(.35, .5)
    band = " ".join(f"{x},{_n(by + r.uniform(-10, 10))}" for x in range(0, W + 1, 40)) + " " + \
        " ".join(f"{x},{_n(by + 150 + r.uniform(-10, 10))}" for x in range(W, -1, -40))
    cx, cy = W * r.uniform(.55, .7), H * r.uniform(.3, .6)
    scrib = f"M{_n(cx + 160)} {_n(cy)}" + "".join(
        f"Q{_n(cx + 175 * math.cos(t - .4))} {_n(cy + 80 * math.sin(t - .4))} {_n(cx + (160 + r.uniform(-14, 14)) * math.cos(t))} {_n(cy + (70 + r.uniform(-10, 10)) * math.sin(t))}"
        for t in [i * .78 for i in range(1, 12)])
    splat = "".join(f'<circle cx="{_n(r.uniform(0, W))}" cy="{_n(r.uniform(0, H))}" r="{_n(r.uniform(2, 9))}" fill="{p["ink"]}"/>' for _ in range(8))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><polygon points="{band}" fill="{p["ink"]}" transform="rotate(-3 600 320)"/>'
            f'<rect x="{_n(W * .12)}" y="{_n(by - 40)}" width="150" height="36" fill="{p["accent2"]}" fill-opacity=".85" transform="rotate(-8 {_n(W * .12)} {_n(by)})"/>'
            f'<path d="{scrib}" fill="none" stroke="{p["accent"]}" stroke-width="6" stroke-linecap="round"{_k(0)}/>{splat}'
            f'<rect width="{W}" height="{H}" filter="url(#n{uid})" opacity=".35"/>')
    return _svg(body, defs)


def _acid(p, r, o):
    amp, f, ph = r.uniform(14, 30), r.uniform(.006, .012), r.uniform(0, 6)
    hl = "".join("M" + "L".join(f"{x} {_n(y + amp * math.sin(x * f + ph + y * .01))}" for x in range(0, W + 1, 60)) for y in range(40, H, 80))
    vl = "".join("M" + "L".join(f"{_n(x + amp * math.sin(y * f * 1.3 + ph + x * .004))} {y}" for y in range(0, H + 1, 64)) for x in range(60, W, 110))
    cx, cy = W * r.uniform(.55, .7), H * r.uniform(.4, .6)
    cross = "".join(f"M{_n(x - 10)} {_n(y)}h20M{_n(x)} {_n(y - 10)}v20" for x, y in ((r.uniform(40, W - 40), r.uniform(40, H - 40)) for _ in range(4)))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><g class="drift" fill="none" stroke="{p["accent"]}" stroke-width="1.5">'
            f'<path d="{hl}"{_k(0)}/><path d="{vl}"{_k(1)}/></g>'
            f'<path d="{_blob(cx, cy, 170, r, 8, .3)}" fill="none" stroke="{p["ink"]}" stroke-width="3"{_k(2)}/>'
            f'<path d="{cross}" stroke="{p["muted"]}" stroke-width="2"/>' + _sparkles(r, p["accent2"], 3, (cx - 260, 40, cx + 260, H - 40)))
    return _svg(body)


def _guilloche(p, r, o):
    uid, cx, cy = o["uid"], W * r.uniform(.6, .72), H * .5
    a, b, d = r.choice(((5, 3, 4.2), (7, 4, 5.5), (8, 3, 6.5), (9, 4, 7.2), (7, 2, 5.8)))
    s, turns = H * .4 / (a - b + d), b // math.gcd(a, b)
    pts = []
    for i in range(181):
        t = 2 * math.pi * turns * i / 180
        pts.append(f"{_n(cx + s * ((a - b) * math.cos(t) + d * math.cos((a - b) / b * t)))},{_n(cy + s * ((a - b) * math.sin(t) - d * math.sin((a - b) / b * t)))}")
    defs = f'<polyline id="c{uid}" points="{" ".join(pts)}" pathLength="1"/>'
    uses = "".join(f'<use href="#c{uid}" stroke="{p["accent"] if i % 2 else p["line"]}" style="--k:{i}" transform="rotate({i * 7} {_n(cx)} {_n(cy)})"/>' for i in range(5))
    rings = "".join(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(H * k)}"{_k(5 + i)}/>' for i, k in enumerate((.43, .45)))
    return _svg(f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/><g fill="none" stroke-width="1.2" stroke="{p["line"]}">{uses}{rings}</g>', defs)


def _window(p, r, o):
    """Dark academia's signature: a tall arched window glowing warm, mullions, a sill with candles and books."""
    uid, cx, top, ww = o["uid"], W * r.uniform(.42, .58), 60, r.randrange(250, 300)
    x0, x1, sill = cx - ww / 2, cx + ww / 2, H - 150
    arch = f"M{_n(x0)} {sill}V{_n(top + ww / 2)}A{_n(ww / 2)} {_n(ww / 2)} 0 0 1 {_n(x1)} {_n(top + ww / 2)}V{sill}Z"
    defs = (f'<radialGradient id="w{uid}" cx=".5" cy=".75" r=".8"><stop offset="0" stop-color="{p["accent2"]}"/>'
            f'<stop offset="1" stop-color="{p["accent2"]}" stop-opacity=".25"/></radialGradient>'
            f'<radialGradient id="h{uid}"><stop offset="0" stop-color="{p["accent2"]}" stop-opacity=".45"/>'
            f'<stop offset="1" stop-color="{p["accent2"]}" stop-opacity="0"/></radialGradient>')
    mull = (f"M{_n(cx)} {_n(top + 8)}V{sill}" + "".join(f"M{_n(x0)} {_n(y)}H{_n(x1)}" for y in (top + ww * .62, top + ww * 1.05, top + ww * 1.45)))
    candles = ""
    for k, cxx in enumerate((x0 - 70, x1 + 50)):
        hgt, cls = r.randrange(70, 120), ' class="drift"' if k == 0 else ""
        candles += (f'<circle cx="{_n(cxx + 10)}" cy="{_n(sill - hgt - 18)}" r="70" fill="url(#h{uid})"/>'
                    f'<rect x="{_n(cxx)}" y="{_n(sill - hgt)}" width="20" height="{hgt}" fill="{p["surface"]}" stroke="{p["ink"]}" stroke-width="2"/>'
                    f'<ellipse{cls} cx="{_n(cxx + 10)}" cy="{_n(sill - hgt - 16)}" rx="7" ry="15" fill="{p["accent2"]}"/>')
    books = "".join(f'<rect x="{_n(x1 + 110 + i * 26)}" y="{_n(sill - h)}" width="22" height="{h}" fill="{c}" stroke="{p["ink"]}" stroke-width="2"/>'
                    for i, (h, c) in enumerate(((96, p["accent"]), (120, p["surface"]), (84, p["muted"]))))
    body = (f'<rect width="{W}" height="{H}" fill="{p["bg"]}"/>'
            f'<circle cx="{_n(cx)}" cy="{_n(sill - 160)}" r="{_n(ww * 1.1)}" fill="url(#h{uid})"/>'
            f'<path d="{arch}" fill="url(#w{uid})" stroke="{p["accent"]}" stroke-width="6"/>'
            f'<path d="{mull}" stroke="{p["bg"]}" stroke-width="9"{_k(0)}/>'
            f'<rect x="{_n(x0 - 120)}" y="{sill}" width="{_n(ww + 240)}" height="16" fill="{p["surface"]}" stroke="{p["ink"]}" stroke-width="2"/>'
            f'<path d="M0 {sill + 16}H{W}" stroke="{p["line"]}" stroke-width="2"{_k(1)}/>' + candles + books)
    return _svg(body, defs)


def _from_art(kind):
    def gen(p, r, o):
        colors = {"bg2": p["bg"], "ink": p["ink"], "line": p["line"], "muted": p["muted"], "soft": p["surface"], "accent": p["accent"],
                  "accent2": p["accent2"], "surface": p["surface"], "fill": p["accent"], "tint1": p["surface"], "tint2": p["line"],
                  "tint3": p["accent2"], "tint4": p["surface"]}
        return art_svg(kind, o["uid"], colors).replace('class="art"', 'class="art draw"', 1)
    return gen


KINDS = {"pixel": _pixel, "horizon": _horizon, "chrome": _chrome, "cassette": _cassette, "deco": _deco, "swiss": _swiss, "riso": _riso,
         "blueprint": _blueprint, "botanical": _botanical, "terminal": _terminal, "memphis": _memphis, "orbit": _orbit, "hud": _hud,
         "blobs": _blobs, "glass": _glass, "atomic": _atomic, "speed": _speed, "paper": _paper, "grunge": _grunge, "acid": _acid,
         "guilloche": _guilloche, "window": _window, **{k: _from_art(k) for k in ("plates", "arcs", "tiles", "contours")}}


def motif_svg(kind: str, seed: int, palette: dict, options: dict | None = None) -> str:
    """Inline SVG motif `kind` in `palette`, deterministic in seed."""
    r = random.Random(f"motif|{kind}|{seed}")
    return KINDS[kind](palette, r, {**(options or {}), "uid": seed % 100000})
