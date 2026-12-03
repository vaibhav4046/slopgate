"""Design brief with forced divergence.

Inputs are the REAL facts (who, the one job, one sourced number, the demo path).
Output: three genuinely different directions (layout archetype x font pair x
palette), seeded from the intent so two projects never converge, with the
default fingerprints rejected up front, plus one tokens.css to build on and the
rule list the gate will enforce afterwards. SlopGate does not pick taste for
you; it removes the defaults and makes you choose among alternatives.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
from pathlib import Path

from .checks import OVERUSED_FONTS, _dials

DATA = Path(__file__).resolve().parents[2] / "data"
REQUIRED = {
    "audience": "Who is it for? One sentence, a real kind of person (not 'everyone', not 'teams').",
    "job": "The one job it does for them, in a verb phrase.",
    "one_number": "One measured number about the product (your own test, with units).",
    "number_source": "Where that number comes from (command, file:line, or URL).",
    "demo_path": "The 3 clicks a judge will take, in order.",
}
OPTIONAL = {"real_customer": "A real user/quote you can name and link.", "tone": "3 words for the voice.", "constraints": "Brand/stack constraints."}
ARCHETYPES = [
    ("product-first", "The working product fills the first screen; copy sits in a narrow side column."),
    ("document", "Reads like a well-set article or spec: one measure, margin notes, inline figures."),
    ("terminal-ledger", "Dense monospace data table as the hero; prose is captions."),
    ("poster", "One oversized statement plus one real artefact; no nav chrome, no cards."),
    ("split-compare", "Before/after or A/B in the first viewport; the claim is the diff."),
    ("map-or-timeline", "A spatial or temporal structure organises the page instead of sections."),
    ("catalogue", "Numbered specimen entries with unequal sizes; each shows a real output."),
    ("workbench", "The page is the tool: inputs on the left, live result on the right, explanation below."),
]
FONT_PAIRS = [("Fraunces", "Source Sans 3"), ("Newsreader", "IBM Plex Sans"), ("Instrument Serif", "Hanken Grotesk"),
              ("Bricolage Grotesque", "Figtree"), ("JetBrains Mono", "Public Sans"), ("Libre Caslon Text", "Karla"),
              ("Syne", "Work Sans"), ("Young Serif", "Albert Sans"), ("Space Mono", "Literata"), ("Familjen Grotesk", "Spectral")]
# fonts the rule libraries and the gate both flag as defaults
_dials()  # merge the combined rule modules' overused fonts into OVERUSED_FONTS first
BANNED_FONTS = {f.lower() for f in OVERUSED_FONTS} | {"fraunces", "space grotesk"}


def _hex(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h % 1, l, s)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def _lum(hexc):
    c = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]


def contrast(a, b):
    x, y = _lum(a), _lum(b)
    return (max(x, y) + .05) / (min(x, y) + .05)


def palette(seed: int, dark: bool) -> dict:
    """Accent hue avoids the violet band (255-295 deg) that reads as the AI default."""
    hue = (seed % 360)
    if 245 <= hue <= 300:
        hue = (hue + 70) % 360
    h = hue / 360
    bg, ink = (_hex(h, .12, .08), _hex(h, .10, .93)) if dark else (_hex(h, .20, .955), _hex(h, .30, .10))
    light = .62 if dark else .34
    accent = _hex(h, .62, light)
    for _ in range(14):  # nudge lightness until the accent is readable on the background
        if contrast(accent, bg) >= 4.5:
            break
        light = min(.95, light + .03) if dark else max(.05, light - .03)
        accent = _hex(h, .62, light)
    return {"bg": bg, "ink": ink, "accent": accent, "muted": _hex(h, .10, .62 if dark else .40), "hue_deg": hue,
            "ink_on_bg": round(contrast(ink, bg), 1), "accent_on_bg": round(contrast(accent, bg), 1)}


def _rules(limit_per_cat: int = 6) -> dict:
    p = DATA / "rule-modules.json"
    if not p.is_file():
        return {}
    d = json.loads(p.read_text(encoding="utf8"))
    order = {"error": 0, "warn": 1, "advisory": 2}
    by: dict[str, list] = {}
    for r in sorted(d["rules"], key=lambda r: order.get(r.get("severity", "advisory"), 2)):
        by.setdefault(r["category"], []).append(f"{r['summary']} [{r['source']}]")
    return {k: v[:limit_per_cat] for k, v in by.items()}


def design_brief(intent: dict, directions: int = 3) -> dict:
    missing = {k: v for k, v in REQUIRED.items() if not str(intent.get(k, "")).strip()}
    if missing:
        return {"status": "needs_input", "needs": missing, "optional": OPTIONAL,
                "why": "A brief built on invented facts produces an invented site. Answer these, then call again."}
    core = json.dumps({k: str(intent[k]).strip().lower() for k in sorted(REQUIRED)}, sort_keys=True)
    seed = int(hashlib.sha256(core.encode()).hexdigest(), 16)
    arche = list(ARCHETYPES)
    pairs = [p for p in FONT_PAIRS if p[0].lower() not in BANNED_FONTS and p[1].lower() not in BANNED_FONTS]
    out = []
    for i in range(directions):
        a = arche.pop((seed >> (8 * i)) % len(arche))
        pair = pairs.pop((seed >> (8 * i + 3)) % len(pairs))
        pal = palette((seed >> (8 * i + 5)) % 360 + i * 120, dark=bool((seed >> i) & 1))
        out.append({"id": chr(65 + i), "layout": {"name": a[0], "what": a[1]}, "fonts": {"display": pair[0], "body": pair[1]},
                    "palette": pal, "tokens_css": _tokens(pair, pal)})
    return {"status": "ok", "intent": {k: intent[k] for k in intent}, "directions": out,
            "choose": "Pick ONE direction and say why in one sentence. Do not blend them: blending is how defaults come back.",
            "rejected_defaults": {"fonts": sorted(BANNED_FONTS), "hero": "pill badge + centered headline + two buttons + three identical cards",
                                  "palette": "violet/indigo gradients, cyan-on-dark, glow shadows"},
            "content_rules": [f"The headline states: {intent['job']} (for {intent['audience']}).",
                              f"Show '{intent['one_number']}' once, with its source ({intent['number_source']}). Invent no other number.",
                              f"The first screen must make this path obvious: {intent['demo_path']}.",
                              "Every number, quote and logo goes into facts.json with a source or comes off the page.",
                              "State one real limitation of the product on the page."],
            "enforced_after_build": _rules(), "next": "Build on tokens.css only (no hardcoded colours/fonts), then call gate_page on the running site."}


def _tokens(pair, pal):
    return (f":root{{--font-display:'{pair[0]}',Georgia,serif;--font-body:'{pair[1]}',system-ui,sans-serif;"
            f"--bg:{pal['bg']};--ink:{pal['ink']};--accent:{pal['accent']};--muted:{pal['muted']};"
            f"--step--1:.875rem;--step-0:1.0625rem;--step-1:1.375rem;--step-2:1.875rem;--step-3:2.75rem;--step-4:4.25rem;"
            f"--space-1:.25rem;--space-2:.5rem;--space-3:1rem;--space-4:2rem;--space-5:4rem;--space-6:7rem}}")
