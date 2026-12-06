"""Restyle's look choice: variation 0 keeps the page's own colours ("own"), variation 1+ re-themes in a fitting order.

Variation 0, "Your colours": the page keeps its palette and its light or dark ground. Only text colours that fail
WCAG AA move, in lightness only (restyle_fix._fit). Fonts on lint's overused list (or a browser-default-only stack)
are swapped for a face of the same kind, serif for serif and sans for sans, from the short list below; every other
font stays. Everything else restyle fixes (sizes, tap targets, measure, motion, icons, eyebrows, cards, claims)
still runs.

Variation v >= 1 is a full re-theme. The seven directions are ranked by closeness to the page: the same light or
dark ground first (4 points), then an accent on the same warm or cool side (2), then a display face of the same
kind (1), with hue distance breaking ties (up to 0.5). The bandit feedback in `weights` moves a direction by
2 * (posterior mean - 0.5), with the posterior from design.learn._posterior, so a direction rated well climbs about
one place and one rated badly drops. The cycle is ["own", closest, next, ...]: variation v takes entry v mod 8, so
no direction repeats until all seven have been used. direction_key or style_params still pin a direction exactly.
"""
from __future__ import annotations

import html as htmlmod
import re
from urllib.parse import parse_qs, urlsplit

from ..gate.checks import DEFAULT_STACKS
from .color import contrast, fit_lightness, oklch_to_hex, parse_color
from .directions import DIRECTIONS, KEYS
from .learn import _posterior
from .lint import Doc, _overused, _split_top
from .restyle_css import _looks_stack, colors_in, first_family, font_role, hue_families, to_oklch

OWN = {"key": "own", "label": "Your colours", "mood": "your own palette and type, cleaned up"}
SVG_ATTRS = ("fill", "stroke", "stop-color", "flood-color", "lighting-color", "color")

# replacement faces: (kind, Google Fonts axes). All are variable fonts, so the page's own weights still resolve;
# none is on lint's overused list. Young Serif and Instrument Serif are left out: one weight each, and Young Serif
# sets much wider than the faces it would replace.
FACES = {
    "Newsreader": ("serif", "ital,wght@0,200..800;1,200..800"),
    "Literata": ("serif", "ital,wght@0,200..900;1,200..900"),
    "Bricolage Grotesque": ("sans", "wght@200..800"),
    "Familjen Grotesk": ("sans", "ital,wght@0,400..700;1,400..700"),
    "Archivo": ("sans", "ital,wght@0,100..900;1,100..900"),
    "Public Sans": ("sans", "ital,wght@0,100..900;1,100..900"),
    "Source Sans 3": ("sans", "ital,wght@0,200..900;1,200..900"),
    "Hanken Grotesk": ("sans", "ital,wght@0,100..900;1,100..900"),
    "Figtree": ("sans", "ital,wght@0,300..900;1,300..900"),
    "Albert Sans": ("sans", "ital,wght@0,100..900;1,100..900"),
    "IBM Plex Mono": ("mono", "ital,wght@0,400;0,500;0,600;0,700;1,400"),
}
_CURATED = {
    ("display", "serif"): ("Newsreader", "Literata"),
    ("body", "serif"): ("Literata", "Newsreader"),
    ("display", "sans"): ("Bricolage Grotesque", "Familjen Grotesk", "Archivo"),
    ("body", "sans"): ("Public Sans", "Source Sans 3", "Hanken Grotesk", "Figtree", "Albert Sans"),
    ("display", "mono"): ("IBM Plex Mono",), ("body", "mono"): ("IBM Plex Mono",),
}
_GENERIC = {"serif", "sans-serif", "monospace", "system-ui", "ui-sans-serif", "ui-serif", "ui-monospace", "cursive"}
_WHITE, _BLACK = (255.0, 255.0, 255.0, 1.0), (0.0, 0.0, 0.0, 1.0)


# ---------------------------------------------------------------- reading the page

def page_color(d: Doc, prop: str, default: tuple) -> tuple:
    for tag in ("body", "html"):
        n = next((x for x in d.nodes if x.tag == tag), None)
        raw = d.get(n, prop, inherit=prop == "color") if n is not None else None
        c = parse_color(raw) if raw else None
        if c and c[3] > 0.5:
            return c
    return default


def page_stacks(d: Doc) -> list[str]:
    """Every font stack the page declares (font-family, inline styles, custom properties that hold a stack)."""
    stacks = re.findall(r"font-family\s*:\s*([^;{}]+)", d.css_raw + " " + " ".join(n.attrs.get("style", "") for n in d.nodes))
    return stacks + [m.group(2) for m in re.finditer(r"(--[\w-]+)\s*:\s*([^;{}]+)", d.css_raw) if _looks_stack(m.group(1), m.group(2))]


def stack_kind(stack: str) -> str:
    s = stack.lower()
    if re.search(r"mono|courier|consolas|menlo", s):
        return "mono"
    return "serif" if re.search(r"(?<!sans-)\bserif\b|georgia|garamond|times|playfair|merriweather|lora\b|fraunces", s) else "sans"


def source_look(d: Doc) -> dict:
    """What the page looks like now: its colours, ground, ink, accent and display-face kind."""
    inline = " ".join(f"x:{n.attrs[a]};" for n in d.nodes for a in ("style", *SVG_ATTRS) if n.attrs.get(a))
    uses = colors_in(d.css_raw + "\n" + inline)
    bg, ink = page_color(d, "background-color", _WHITE), page_color(d, "color", _BLACK)
    bgL, inkL = to_oklch(bg)[0], to_oklch(ink)[0]
    bg_bin = int(((to_oklch(bg)[2] + 15) % 360) // 30)
    fams = [ref for f, ref in hue_families(uses) if not (f == bg_bin and abs(ref[0] - bgL) < 0.1)]  # skip a tinted ground
    head = next((n for n in d.nodes if n.tag == "h1"), None) or next((n for n in d.nodes if n.tag == "body"), None)
    fam = (d.get(head, "font-family") if head is not None else None) or ""
    return {"uses": uses, "bg": bg, "ink": ink, "dark": bgL < 0.5 if abs(bgL - inkL) >= 0.25 else inkL > 0.6,
            "accent": fams[0] if fams else None, "accent2": fams[1] if len(fams) > 1 else None,
            "hue": fams[0][2] if fams else None, "kind": stack_kind(fam)}


# ---------------------------------------------------------------- variation order

def _warm(h: float) -> bool:
    return h < 110 or h >= 330


def rank(look: dict, weights: dict | None) -> list[str]:
    """Direction keys, closest to the page first (see the module docstring for the score)."""
    weights = weights if isinstance(weights, dict) else {}

    def score(k: str) -> float:
        d, hue = DIRECTIONS[k], look["hue"]
        acc = d["palette"]["accent"][2]
        s = 4.0 * (d["dark"] == look["dark"]) + 1.0 * (d["fonts"]["display"][1] == look["kind"])
        if hue is not None:
            gap = abs((acc - hue + 180) % 360 - 180)
            s += 2.0 * (_warm(acc) == _warm(hue)) + 0.5 * (1 - gap / 180)
        a, b = _posterior(weights.get(k) if isinstance(weights.get(k), dict) else None)
        return s + 2.0 * (a / (a + b) - 0.5)
    return sorted(KEYS, key=lambda k: (-score(k), k))


def pick_key(look: dict, weights: dict | None, variation: int) -> str:
    cycle = ["own", *rank(look, weights)]
    return cycle[max(0, int(variation)) % len(cycle)]


# ---------------------------------------------------------------- "own": palette and fonts

def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in c[:3])


def own_palette(look: dict) -> dict:
    """The page's own colours under the keys the override sheet and the assets use, text colours fitted to AA."""
    bg, ink, dark = _hex(look["bg"]), _hex(look["ink"]), look["dark"]
    bL, (iL, iC, ih) = to_oklch(look["bg"])[0], to_oklch(look["ink"])
    acc = look["accent"] or (iL, iC, ih)
    accent = fit_lightness(acc, [bg], 4.6, lighten=dark)
    fill = oklch_to_hex(*acc)
    dark_label, light_label = oklch_to_hex(0.18, 0.02, acc[2]), "#ffffff"
    on_accent = dark_label if contrast(dark_label, fill) >= contrast(light_label, fill) else light_label
    if contrast(on_accent, fill) < 4.6:
        fill = fit_lightness(acc, [on_accent], 4.6, lighten=on_accent != light_label)
    muted = fit_lightness((iL + 0.35 * (bL - iL), iC, ih), [bg], 4.6, lighten=dark)
    soft = oklch_to_hex(min(1.0, max(0.0, bL + (0.06 if dark else -0.04))), min(0.04, acc[1]), acc[2])
    acc2 = oklch_to_hex(*look["accent2"]) if look["accent2"] else accent
    return {"bg": bg, "bg2": soft, "surface": bg, "ink": ink, "muted": muted, "line": muted, "accent": accent,
            "fill": fill, "fill_hover": fill, "on_accent": on_accent, "soft": soft, "accent2": acc2, "link_hover": accent,
            "tint1": soft, "tint2": soft, "tint3": soft, "tint4": soft}


def own_fonts(d: Doc, fix: set, seed: int) -> tuple[dict, dict]:
    """(family map, style fonts). Swaps overused faces (or browser defaults when that is all the page has) for the
    same kind of face; when lint counts more than two families, the extra ones take the display or text face.
    Map values are (name, kind, axes) or, for a folded-in family, (name, kind, "", "merged")."""
    over, defaults_only = _overused(), "default-font-stack" in fix
    stacks = page_stacks(d)
    names = {first_family(s): s.split(",")[0].strip().strip("\"'") for s in stacks}
    kinds = {first_family(s): stack_kind(s) for s in stacks}
    taken = set(names)
    fam_of = {}
    for tag in ("body", "h1"):
        n = next((x for x in d.nodes if x.tag == tag), None)
        raw = (d.get(n, "font-family") if n is not None else None) or ""
        fam_of[tag] = first_family(raw)
        if fam_of[tag]:
            names.setdefault(fam_of[tag], raw.split(",")[0].strip().strip("\"'"))
            kinds.setdefault(fam_of[tag], stack_kind(raw))
    fam_of["h1"] = fam_of["h1"] or fam_of["body"]
    fmap: dict[str, tuple] = {}
    for f in names:
        swap = f in over or (defaults_only and (f in DEFAULT_STACKS or f in _GENERIC))
        if not swap or f.startswith("var("):
            continue
        role = "display" if font_role(f, fam_of["body"]) == "display" else "body"
        used = {v[0] for v in fmap.values()}
        opts = [n for n in _CURATED[(role, kinds[f])] if n.lower() not in taken and n not in used]
        if opts:
            name = opts[seed % len(opts)]
            fmap[f] = (name, kinds[f], FACES[name][1])

    def spec(f: str) -> tuple:
        return fmap.get(f) or (names.get(f, f or "system-ui"), kinds.get(f, "sans"), "")
    if "font-count" in fix:  # lint allows two families: fold the others into the display or the text face
        for f in names:
            if f not in (fam_of["h1"], fam_of["body"]) and f not in _GENERIC and not f.startswith("var("):
                to = spec(fam_of["h1"] if font_role(f, fam_of["body"]) == "display" else fam_of["body"])
                fmap[f] = (to[0], to[1], "", "merged")
    return fmap, {"display": spec(fam_of["h1"]), "body": spec(fam_of["body"])}


def own_font_url(d: Doc, fmap: dict) -> str | None:
    """One Google Fonts link: the page's own families minus the swapped ones, plus the replacements."""
    hrefs = [n.attrs.get("href", "") for n in d.nodes if n.tag == "link" and "fonts.googleapis.com/css" in n.attrs.get("href", "")]
    hrefs += re.findall(r"@import\s+(?:url\()?\s*[\"']?([^\"')\s;]*fonts\.googleapis\.com/css[^\"')\s;]*)", d.css_raw)
    fams = []
    for h in hrefs:
        h = htmlmod.unescape(h)
        for v in parse_qs(urlsplit(h).query).get("family", []):
            for part in (_split_top(v, "|") if "/css2" not in h else [v]):
                name, _, axes = part.partition(":")
                if not name.strip() or name.strip().lower() in fmap:
                    continue
                if "/css2" not in h and axes:  # css v1 "400,700italic" -> css2 weights
                    w = [x for x in axes.split(",") if x.isdigit()]
                    axes = "wght@" + ";".join(w) if w else ""
                fams.append(name.strip().replace(" ", "+") + (":" + axes if axes else ""))
    fams += [s[0].replace(" ", "+") + ":" + s[2] for s in fmap.values() if len(s) == 3]
    if not fams:
        return None
    return "https://fonts.googleapis.com/css2?" + "&".join("family=" + f for f in dict.fromkeys(fams)) + "&display=swap"
