"""Slop to product: rebuild a slop landing page around what it actually says.

Input: the HTML of a generated-looking page. Output: a new page that keeps
only the page's own concrete statements (verbatim clauses), drops the hype,
unsourced stats, fake testimonials, fake logo rows and dead links, and sets
them in a designed layout with an original SVG mark, favicon and share card.

It never invents copy, numbers, quotes or logos: every sentence on the new
page is a clause of the old one (tests enforce this). What it cannot fix
without a human (no concrete description, no product visual) is reported in
``needs_human`` instead of being filled with made-up text.
"""
from __future__ import annotations

import hashlib
import html as htmlmod

# The content model lives in design/content.py; these names stay importable from here (tests, scripts).
from .design.content import NEEDS, _banned, _why_dropped, clean_clauses, extract, missing  # noqa: F401

# ---------------------------------------------------------------- logo

def _seed(name: str) -> int:
    return int(hashlib.sha256(name.strip().lower().encode()).hexdigest(), 16)


def mark_svg(name: str, accent: str, ink: str, size: int = 64) -> str:
    """Original geometric symbol, deterministic from the name. No letters,
    so it reads at 16 px and never collides with a font licence."""
    s = _seed(name)
    kind = s % 6
    a, k = accent, ink
    shapes = [
        # split disc: a circle with an offset vertical cut
        f'<circle cx="32" cy="32" r="26" fill="{a}"/><rect x="{30 + s % 8}" y="4" width="6" height="56" fill="{k}"/>',
        # stepped bars, lengths from the seed
        "".join(f'<rect x="8" y="{10 + i * 16}" width="{24 + ((s >> (i * 4)) % 5) * 6}" height="11" rx="2" '
                f'fill="{a if i != 1 else k}"/>' for i in range(3)),
        # notched square: rounded square with one quarter disc removed
        f'<path d="M8 8h48v{24 + s % 8}a{24 - s % 8} {24 - s % 8} 0 0 0-{24 - s % 8} {24 - s % 8}H8z" fill="{a}"/>'
        f'<circle cx="52" cy="52" r="6" fill="{k}"/>',
        # interlocked rings
        f'<circle cx="25" cy="32" r="15" fill="none" stroke="{a}" stroke-width="7"/>'
        f'<circle cx="39" cy="32" r="15" fill="none" stroke="{k}" stroke-width="7"/>',
        # chevron stack
        f'<path d="M10 22l22 16 22-16" fill="none" stroke="{a}" stroke-width="8" stroke-linejoin="round"/>'
        f'<path d="M10 40l22 16 22-16" fill="none" stroke="{k}" stroke-width="8" stroke-linejoin="round"/>',
        # quartered tile: one quadrant set apart
        "".join(f'<rect x="{8 + (i % 2) * 26}" y="{8 + (i // 2) * 26}" width="22" height="22" rx="{4 + s % 4}" '
                f'fill="{k if i == s % 4 else a}"/>' for i in range(4)),
    ]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="{size}" height="{size}" '
            f'role="img" aria-label="{htmlmod.escape(name)} mark">{shapes[kind]}</svg>')


def logo_svg(name: str, accent: str, ink: str, display_font: str) -> str:
    mark = mark_svg(name, accent, ink, 64)
    inner = mark[mark.index(">") + 1:-len("</svg>")]
    width = 84 + int(len(name) * 26)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 64" width="{width}" height="64" '
            f'role="img" aria-label="{htmlmod.escape(name)}"><g>{inner}</g>'
            f'<text x="78" y="43" font-family="\'{display_font}\', Georgia, serif" font-size="34" font-weight="600" '
            f'fill="{ink}">{htmlmod.escape(name)}</text></svg>')


def og_svg(name: str, headline: str, pal: dict, display_font: str) -> str:
    mark = mark_svg(name, pal["accent"], pal["ink"], 64)
    inner = mark[mark.index(">") + 1:-len("</svg>")]
    lines, line = [], ""
    for w in headline.split():
        if len(line) + len(w) > 30:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    lines = (lines + [line])[:3]
    text = "".join(f'<tspan x="80" dy="{0 if i == 0 else 76}">{htmlmod.escape(t)}</tspan>' for i, t in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630">'
            f'<rect width="1200" height="630" fill="{pal["bg"]}"/><g transform="translate(80 80) scale(1.25)">{inner}</g>'
            f'<text x="80" y="300" font-family="\'{display_font}\', Georgia, serif" font-size="64" font-weight="600" '
            f'fill="{pal["ink"]}">{text}</text>'
            f'<text x="80" y="560" font-family="Georgia, serif" font-size="30" fill="{pal["accent"]}">'
            f'{htmlmod.escape(name)}</text></svg>')


# ---------------------------------------------------------------- entry point

_FIXED = ["lang, viewport, title, meta description, og tags and favicon set",
          "dead links (href=\"#\" / empty / javascript:) removed",
          "one h1, no skipped heading levels, landmarks and a skip link",
          "contrast checked to WCAG AA for every text/background pair of the palette",
          "fluid type scale, 4px spacing scale, no fixed widths: no sideways scroll",
          "visible focus, 44px tap targets, reduced-motion respected", "images get alt text and reserved space"]


def rebuild_html(html: str, source_url: str | None = None, *, direction_key: str | None = None,
                 variation: int = 0, weights: dict | None = None, style_params: dict | None = None) -> dict:
    """Return the rebuilt page, its brand assets, a measured design score and an honest change log.

    direction_key forces one design direction; otherwise design.learn.pick_direction chooses one from the
    user feedback in `weights` ({key: {"n": ratings, "sum": total}}); `variation` re-rolls to another one.
    `style_params` (the dict a previous build returned) re-applies that look to this page: direction, variation,
    art seed, palette hue and type pair. An explicit direction_key / variation argument wins over it.
    """
    from .design import DIRECTIONS, build_palette, pick_direction
    from .design.directions import resolve_style
    from .design.lint import RULES, lint
    from .design.render import render as render_page
    from .slop import diagnose_html

    sp = style_params if isinstance(style_params, dict) else {}
    content = extract(html, source_url)
    seed = _seed(content["name"] + html[:2000])
    if variation == 0 and isinstance(sp.get("variation"), int) and 0 <= sp["variation"] < 1000:
        variation = sp["variation"]
    wanted = direction_key or sp.get("direction_key")
    key = wanted if wanted in DIRECTIONS else pick_direction(content["name"], weights, variation, seed)
    art_seed = sp["art_seed"] if isinstance(sp.get("art_seed"), int) and 0 <= sp["art_seed"] < 10**6 else seed % 997 + variation
    style = resolve_style(key, art_seed, sp)
    page, info = render_page(content, key, art_seed, style)
    pal, d = build_palette(key, style["hue"]), DIRECTIONS[key]
    display = style["fonts"]["display"][0]
    needs = [NEEDS[k] for k in missing(content)]

    def summary(h):
        dg = diagnose_html(h)
        return {"slop_score": dg.get("slop_score"), "markers": sorted({f["marker_id"] for f in dg.get("findings", [])})}

    def design_side(h):
        r = lint(h)
        return {"score": r["score"], "failed": [{k: f[k] for k in ("id", "message", "fix")} for f in r["failed"]]}

    return {
        "name": content["name"], "layout": info["hero"], "sections": info["sections"], "variation": variation,
        "direction": {"key": key, "label": d["label"], "mood": d["mood"],
                      "fonts": {"display": display, "body": style["fonts"]["body"][0]},
                      "palette": {k: pal[k] for k in ("bg", "ink", "accent", "muted")}},
        "design": {"before": design_side(html), "after": design_side(page), "rules_total": len(RULES)},
        "html": page,
        "assets": {"logo.svg": logo_svg(content["name"], pal["accent"], pal["ink"], display),
                   "mark.svg": mark_svg(content["name"], pal["accent"], pal["ink"], 64),
                   "og.svg": og_svg(content["name"], content["headline"] or content["name"], pal, display)},
        "kept": {"headline": content["headline"], "sections": content["sections"], "links": content["links"],
                 "visual": content["visual"], "audience": content["audience"], "rewritten": content["rewritten"]},
        "removed": content["removed"],
        "fixed": list(_FIXED),
        "needs_human": needs,
        "before": summary(html), "after": summary(page),
        "style_params": {"direction_key": key, "variation": variation, "art_seed": art_seed, "hue": style["hue"],
                         "type_pair": {"display": display, "body": style["fonts"]["body"][0]}},
    }
