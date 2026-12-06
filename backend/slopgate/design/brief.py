"""design_brief: a fresh art direction a coding agent (even a small one) can build a page from.

A brief is a taste genome (genome.py: eight axes of named values) turned into concrete tokens: fonts, a hex palette
fitted to WCAG AA, grid CSS, button CSS, spacing, motion code and finished SVG art, plus the guardrails Polira's own
check_site enforces and the loop: build, check_site with the genome id, apply the surgical delta, stop at three
passes or when clean, ask the user to rate. Which genome a request gets is a Thompson draw (learn.sample_genome)
over rewards from earlier checks and ratings, with an exploration floor and an anti-collapse filter.

The genome id is the whole recipe: decode_id(genome_id) gives the genome, the page and two digits of palette
jitter, so check_site and rate_design can rebuild the exact tokens without storing anything per brief.
"""
from __future__ import annotations

import difflib
import html as _html
import random
import re
import secrets

from ..gate.checks import OVERUSED_FONTS, _dials
from . import genome as G
from .canon import CANON, DEFAULT_HERO, canon, glow_ok, hero, is_muddy
from . import photos
from .color import contrast, fit_lightness, hex_to_rgb, oklch_to_hex
from .directions import SPACING, fluid
from .motifs import motif_svg
from .recipes import ENTRANCES, LAYOUTS, PAGES, RECIPES
from .styles import CATEGORIES, FONTS, STYLES

MAX_CHARS = 12_000
MAX_PASSES = 3
_dials()  # merge the rule modules' overused fonts first, so this list is the same however the app was imported
BANNED_DISPLAY = {"inter", "roboto", "arial", "helvetica", "open sans", "system-ui"} | set(OVERUSED_FONTS)
CREAM_ASK = re.compile(r"\b(cream|paper|parchment|ivory|beige|off-?white|vintage paper)\b", re.I)
THING = {"music": "track", "games": "game", "events": "act", "food": "dish", "finance": "account", "health": "appointment",
         "kids": "activity", "dev": "command", "fashion": "piece", "outdoors": "trip", "sport": "session",
         "creative": "project", "publishing": "story", "science": "mission", "nature": "plant", "luxury": "piece",
         "craft": "piece", "general": "item"}
# Camera-visible subjects photos.topic_query does not cover; the subject noun comes first.
EXTRA_SUBJECTS = {"festival": "festival crowd", "concert": "concert stage", "gig": "concert stage", "vinyl": "vinyl records",
                  "record": "vinyl records", "records": "vinyl records", "cassette": "cassette tape", "cassettes": "cassette tape",
                  "arcade": "arcade cabinet", "console": "game console", "skateboard": "skateboard", "guitar": "guitar",
                  "camera": "film camera", "books": "books", "bookshop": "books", "bookstore": "books", "library": "library",
                  "sneakers": "sneakers", "watch": "wristwatch", "watches": "wristwatch", "wedding": "wedding", "spa": "spa",
                  "ramen": "ramen", "noodle": "ramen", "noodles": "ramen", "studio": "studio", "architecture": "architecture",
                  "solar": "solar panels", "conference": "conference audience"}
SHORT_FALLBACK = {"serif": "Georgia,serif", "sans": "sans-serif", "mono": "monospace", "display": "sans-serif"}
BODY_HI = {"calm": 1.0625, "regular": 1.125, "loud": 1.125}
BANNED_PATTERNS = (
    "cream / warm off-white page ground (unless bg above is one)",
    "an italic accent word in the headline",
    "a small uppercase letter-spaced kicker above the h1",
    "glow blobs; glowing coloured shadows",
    "a primary + ghost pill button pair",
    "a rounded illustration card floating right of the hero",
    "placeholder images: grey boxes, picsum, broken src, empty alt",
    "fonts: " + ", ".join(sorted(f if f == "system-ui" else f.title().replace("Dm ", "DM ")
                                 for f in OVERUSED_FONTS | {"arial", "helvetica", "system-ui"})),
    "three identical feature cards; 01/02/03 labels; invented numbers, logos or quotes")
# Motion judgement in our own words, after Emil Kowalski's animation skills (MIT, github.com/emilkowalski/skills).
MOTION_RULES = (
    "Motion, after Emil Kowalski's animation rules (MIT): animate only to explain an arrival, a state change or where a "
    "thing went. UI 150-300 ms, entrances up to 500 ms.",
    "Ease-out to enter, ease-in-out to move between places; no bounce. Hover/press as CSS transitions so they interrupt.",
    "Move only transform, opacity, clip-path or filter. Never move text someone is reading.",
    "Everything inside prefers-reduced-motion: no-preference; at most one endless loop. Native CSS first; if a library, "
    "Motion (motion.dev) or AutoAnimate; GSAP only from its CDN; no Lottie or Rive.")
# The WCAG failures axe-core still found on harness-built pages (round 5), as finished instructions.
ARIA_RULES = ('ARIA: links/buttons with visible text get no aria-label (or one starting with that exact text); '
              'a div/span with aria-label gets role="img"; every overflow:auto box gets tabindex="0" role="region" '
              'aria-label="...".')
ARIA_SHORT = ('ARIA: no aria-label on a link/button with text; labelled div/span: role="img"; overflow:auto box: '
              'tabindex="0" role="region" aria-label="...".')
OTHER_RULES = (
    "A11y: one h1; header/nav/main/footer; skip link; alt on every img; :focus-visible; 44px targets; body 16px+.",
    ARIA_RULES,
    "Perf: two families, four weights max; width/height on img; hero img eager + fetchpriority=high, rest lazy; <30 KB own JS.",
    "Content: real facts only, no invented numbers, ratings, testimonials, logos or awards. Never copy from Mobbin, Refero, "
    "Awwwards, Dribbble, Aceternity or Animate UI; link, then make your own.")
GLOW_OK_LINE = "glow is this style's own: text-shadow glow on display type and neon accents, but no blurry blobs behind text"
# What the first screen must show, by domain (the dashboard/app/store/portfolio/docs pages override it).
CORE = {"music": "the core music thing: for a player its controls (play/pause, track title, time); for a label the releases; for a festival the dates and tickets", "games": "real product cards with names and prices",
        "events": "the date, the place and the ticket action", "food": "a photo of the real food or drink and the menu or opening hours",
        "finance": "the real numbers the product shows (a balance, a split, a chart)", "health": "the booking action and the services or hours",
        "kids": "what children actually do there: the activity, the ages, when", "dev": "the install command or a real code sample",
        "fashion": "the product, photographed", "outdoors": "a photo of the place and the booking action",
        "sport": "the timetable or session and how to join", "creative": "two or three pieces of the real work",
        "publishing": "real titles or articles", "science": "the real project, data or image",
        "nature": "the plants or products, photographed, with prices if sold", "luxury": "the product or place, photographed",
        "craft": "the pieces, photographed, with prices if sold", "general": "the product itself: a screenshot, its real numbers or the item for sale"}
CORE_PAGE = {"dashboard": "the live numbers and the main chart", "app": "the working interface with its main control",
             "store": "product cards with names, prices and an add action", "portfolio": "two or three pieces of the real work",
             "docs": "the install step and the first code sample"}
# Unstyled requests: the lineages with the strongest affinity for the domain (judges rejected off-brand picks such
# as glass for a bike shop or cottagecore sprigs on a ramen page). Dashboards and apps get product-UI lineages.
UNSTYLED = {"music": ("retro-hifi", "neon", "risograph"), "games": ("pixel", "gaming-hud", "neon"),
            "events": ("neon", "acid", "memphis", "y2k"), "food": ("organic", "mid-century", "editorial", "handmade"),
            "finance": ("fintech", "swiss", "scandinavian"), "health": ("calm-medical", "scandinavian", "organic"),
            "kids": ("playful-kids", "memphis", "claymorphism"), "dev": ("terminal", "blueprint", "swiss"),
            "fashion": ("light-luxury", "dark-luxury", "editorial"), "outdoors": ("organic", "mid-century", "solarpunk"),
            "sport": ("athletic", "brutalist", "swiss"), "creative": ("editorial", "swiss", "light-luxury"),
            "publishing": ("editorial", "newspaper", "dark-academia"), "science": ("space-age", "blueprint", "swiss"),
            "nature": ("botanical", "solarpunk", "organic"), "luxury": ("dark-luxury", "light-luxury", "art-deco"),
            "craft": ("handmade", "risograph", "cottagecore"), "general": ("swiss", "scandinavian", "mid-century", "bauhaus")}
APP_PAGES = ("app", "dashboard", "store")
PHOTO_HERO = ("a real photo of the subject as the hero image (the first under Photos, else from find_images), large in "
              "its own cell beside the headline, whole in a fixed-ratio box; none found: the SVG art there, never an empty box")
# Round 3: pages that spent the first screen on a giant title lost to pages that showed the product at once.
_BAR = "no marketing hero and no big title: a slim top bar with the brand small (the h1 at most 1.75rem)"
APP_FIRST = {
    "dashboard": f"{_BAR}; then the stat tiles and the main chart, fully inside the first 800px, with realistic sample data "
                 "labelled as a demo",
    "app": f"{_BAR}; then the working interface with all its controls (a player: track, play/pause, seek, time) fully "
           "inside the first 800px, with realistic sample data labelled as a demo",
    "store": f"{_BAR} and the cart; one short line of what is sold, then the product grid (cards with the product image "
             "or the style's art at most 12rem tall, real name, price and an add action, three or four per row), its "
             "first row fully inside the first 800px",
}
APP_CSS = ":root body h1{font-size:clamp(1.25rem,1rem + .8vw,1.75rem);margin:0}.hero{min-block-size:0;padding-block:var(--s-4)}"
# A landing page for an app shows the app (streakly lost with a giant title and no product in round 4).
APP_PRODUCT = re.compile(r"\b(app|tracker|tracking|planner|monitor\w*|dashboard)\b", re.I)
APP_LANDING = ("the app's own main screen built in HTML with realistic sample data (its streak grid, stats or chart), "
               "large in its own cell beside the headline; the headline at most 3rem with one sentence and the main "
               "action under it, all inside the first 800px", ".hero h1{font-size:clamp(2rem,1.4rem + 2vw,3rem)}")
# Subjects a camera can see where judges wanted a photo hero and no geometric ornament.
PHOTO_FIRST = re.compile(r"\b(photograph\w*|wedding|portrait|bakery|bakers?|coffee|roaster|florist|restaurant|cafe)\b", re.I)
PHOTOGRAPHER = re.compile(r"\bphotograph(er|y|ers)\b", re.I)
PHOTO_LINEAGES = ("editorial", "light-luxury", "scandinavian")
# Heroes that are a photo: found photos go into the hero; under any other hero they go in the sections below it.
PHOTO_HEROES = (PHOTO_HERO, *(c["hero"][0] for c in CANON.values() if c.get("hero") and "photo" in c["hero"][0]))
UI_LINEAGES = ("fintech", "swiss", "scandinavian", "blueprint")
DEFAULT_WATCH = ("contrast-aa", "focus-visible", "reduced-motion")  # the house tells are already in BANNED_PATTERNS
# Each level trims the brief text further until it fits MAX_CHARS: (motion recipes, traps, moves, watch-out lines, rules)
# (motion recipes, traps, moves, watch-out lines, full rules, hex list line, composition line). The entrance and
# the scroll reveal always survive: check_site expects both.
TRIM = ((4, 3, 2, 6, True, True, True), (3, 2, 2, 4, True, True, True), (2, 1, 1, 3, True, True, True),
        (2, 1, 1, 3, False, True, True), (2, 1, 1, 2, False, False, True), (2, 0, 1, 2, False, False, False),
        (2, 0, 0, 1, False, False, False), (2, 0, 0, 1, False, False, False, False),
        (2, 0, 0, 1, False, False, False, False, True))
# the last three levels also cut the layout notes to the hero's; the last two drop the contrast line (the tokens are
# fitted); the last drops the Genome line and the short motion rule (the recipes carry it), puts the banned list on
# one line and, when found photos fill a photo hero or the hero is the product UI, leaves out the SVG ornament


def lint_rating(score: float, tells: int = 0) -> int:
    """check_site's design score (0-100) minus 10 per house-style tell, as a 1-5 rating."""
    s = (score or 0) - 10 * tells
    return 5 if s >= 95 else 4 if s >= 85 else 3 if s >= 70 else 2 if s >= 50 else 1


# ---------------------------------------------------------------- matching

def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip() + " "


def match_styles(text: str) -> tuple[list[str], list[str]]:
    """(style keys in the order they appear in text, notes about fuzzy reads)."""
    t = _words(text)
    found: dict[str, int] = {}
    for key, st in STYLES.items():
        for w in (key.replace("-", " "), st["name"].lower(), *st["words"]):
            i = t.find(" " + _words(w).strip() + " ")
            if i >= 0:
                found[key] = min(found.get(key, i), i)
    notes = []
    if not found:
        vocab = {w: k for k, st in STYLES.items() for w in (k, *st["words"]) if " " not in w}
        for i, tok in enumerate(t.split()):
            close = difflib.get_close_matches(tok, vocab, n=1, cutoff=0.8)
            if close and vocab[close[0]] not in found:
                found[vocab[close[0]]] = i
                notes.append(f'Read "{tok}" as {STYLES[vocab[close[0]]]["name"]}.')
    return sorted(found, key=lambda k: found[k]), notes


def guess_category(text: str) -> str:
    t = _words(text)
    hits = {c: sum(t.count(f" {w} ") for w in words) for c, (words, _) in CATEGORIES.items()}
    best = max(hits, key=lambda c: hits[c])
    return best if hits[best] else "general"


# ---------------------------------------------------------------- concrete tokens from a genome

def _hue(r: random.Random, ranges) -> float:
    lo, hi = r.choice(ranges)
    return r.uniform(lo, hi) % 360


def _rgba(hx: str, a: float) -> str:
    r, g, b = hex_to_rgb(hx)
    return f"rgb({r} {g} {b}/{a})"


def palette(g: dict, salt: int, cream: bool = False) -> dict:
    """Hex roles fitted to AA for the genome's colour grammar. Deterministic in (genome, salt, cream)."""
    from .house import is_warm_offwhite
    st, cn, (pol, rule, _tex) = STYLES[g["lineage"]], canon(g["lineage"]), g["colour"].split("/")
    r = random.Random(f"palette|{G.genome_index(g)}|{salt}")
    hues, aL0, aC0 = st["acc"]
    hues = cn.get("acc") or hues
    ah, aL, aC = _hue(r, hues), aL0 + r.uniform(-0.04, 0.04), aC0 * r.uniform(0.9, 1.05)
    a2h = (ah + 180) % 360 if rule == "complement" and not cn.get("acc") else _hue(r, cn.get("acc2") or st["acc2"])
    if pol == "drenched":  # a saturated, on-brand ground: deep or bright, never a mid-tone
        dark = cn.get("drench") != "light" and r.random() < 0.6
        L, C, H = (r.uniform(0.24, 0.32) if dark else r.uniform(0.82, 0.88)), max(aC * 0.8, 0.12), ah
    else:
        dark = pol == "dark"
        _, lr, cr, hr = r.choice([v for v in (cn.get("ground") or st["bg"]) if v[0] == pol])
        L, C, H = r.uniform(*lr), r.uniform(*cr), _hue(r, [hr])
        if not dark and not cream and is_warm_offwhite(oklch_to_hex(L, C, H)):
            L, C = max(L, 0.985), 0.0  # off the generated-page cream: clean white, not a mid grey
    if is_muddy(L, C):
        L = 0.22 if dark else 0.93
    bg = oklch_to_hex(L, C, H)
    # panels step away from the ink on a drenched ground (more contrast), toward it on plain grounds (visible layering)
    step = (-0.06 if dark else 0.04) if pol == "drenched" else (0.05 if dark else -0.035)
    surface = oklch_to_hex(min(0.97, L + step), C * 1.1, H)
    line = oklch_to_hex(L + (0.16 if dark else -0.15), max(C, 0.015), H)
    ic, ihr = st.get("ink") or (min(C, 0.02) + 0.01, (H, H))
    ic, ih = (0.05, ah) if rule == "tinted-ink" else (ic, _hue(r, [ihr]))
    grounds = [bg, surface]
    ink = fit_lightness((0.96 if dark else 0.2, ic, ih), grounds, 7.0, lighten=dark)
    muted = fit_lightness((0.8 if dark else 0.45, ic * 0.8, ih), grounds, 4.6, lighten=dark)
    accent = fit_lightness((aL, aC, a2h if pol == "drenched" else ah), grounds, 4.6, lighten=dark)
    accent2 = oklch_to_hex(0.7 if dark else 0.78, max(0.08, aC * 0.75), a2h)
    heading = fit_lightness((0.75 if dark else 0.45, max(0.1, aC), a2h), grounds, 4.6, lighten=dark) if rule == "duotone" else ink
    link = ink if rule == "signal-only" else accent
    if pol == "drenched":
        fill, on_fill = ink, bg
        fill_hover = muted  # muted is fitted to 4.6:1 against bg, and the button label is bg
    else:
        fill = oklch_to_hex(aL, aC, ah)
        dark_label, light_label = oklch_to_hex(0.18, 0.02, ah), "#ffffff"
        on_fill = dark_label if contrast(dark_label, fill) >= contrast(light_label, fill) else light_label
        if contrast(on_fill, fill) < 4.6:
            fill = fit_lightness((aL, aC, ah), [on_fill], 4.6, lighten=on_fill != light_label)
        fill_hover = oklch_to_hex(aL + (0.06 if on_fill != light_label else -0.06), aC, ah)
        if contrast(on_fill, fill_hover) < 4.5:
            fill_hover = fill
    return {"bg": bg, "surface": surface, "ink": ink, "muted": muted, "heading": heading, "link": link, "accent": accent,
            "fill": fill, "fill_hover": fill_hover, "on_fill": on_fill, "accent2": accent2, "line": line, "dark": dark}


def contrast_table(p: dict) -> list[tuple[str, float, float]]:
    """(pair, ratio, WCAG AA minimum) for every text pair the brief's CSS uses (4.5 throughout: an h3 can be small).
    Ink is fitted toward 7:1 (AAA) where the ground allows, but the table states the AA floor it must meet."""
    pairs = [("ink on bg", "ink", "bg", 4.5), ("ink on surface", "ink", "surface", 4.5), ("muted on bg", "muted", "bg", 4.5),
             ("muted on surface", "muted", "surface", 4.5), ("link on bg", "link", "bg", 4.5), ("link on surface", "link", "surface", 4.5),
             ("accent on bg", "accent", "bg", 4.5), ("heading on bg", "heading", "bg", 4.5),
             ("on-fill on fill", "on_fill", "fill", 4.5), ("on-fill on fill-hover", "on_fill", "fill_hover", 4.5)]
    return [(n, round(contrast(p[a], p[b]), 2), mn) for n, a, b, mn in pairs]


def _font_param(name: str) -> str:
    weights = FONTS[name][1]
    return "family=" + name.replace(" ", "+") + (f":wght@{weights}" if weights else "")


def fonts(g: dict) -> dict:
    display, body, ratio, law = G.parse_type(g["type"])
    url = f"https://fonts.googleapis.com/css2?{_font_param(display)}&{_font_param(body)}&display=swap"
    stack = lambda n: f'"{n}",{SHORT_FALLBACK[FONTS[n][0]]}'  # noqa: E731
    mono = STYLES[g["lineage"]]["mono"]
    return {"display": display, "body": body, "mono": mono, "url": url, "ratio": ratio, "law": law,
            "display_weight": (FONTS[display][1] or "400").split(";")[-1],
            "link": ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" '
                     f'href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="{url}">'),
            "stacks": {"display": stack(display), "body": stack(body), "mono": f'"{mono}",monospace'},
            "wide": FONTS[display][2]}


def _fluid(a: float, b: float) -> str:
    """directions.fluid with three decimals and no trailing zeros (same viewport range)."""
    out = fluid(round(a, 3), round(b, 3))
    return re.sub(r"(\d+\.\d*?)0+(?=rem|vw)", r"\1", out).replace(".rem", "rem").replace(".vw", "vw")


def _steps(scale: str, ratio: float, wide: bool) -> list[str]:
    """Fluid type steps anchored at the top: h1 (step 5) is the cap, each step below divides by the ratio."""
    hi_cap = 4.5 if wide else 6.0  # rem; the hero stays at or under 96px
    lo_cap = hi_cap * 0.5
    body_hi = BODY_HI[scale]
    out = [f"--step-n1:{_fluid(0.875, max(0.875, round(body_hi / ratio, 4)))}", f"--step-0:{_fluid(1.0, body_hi)}"]
    for n in range(1, 6):
        hi = max(body_hi * 1.1, hi_cap / ratio ** (5 - n))
        lo = min(max(1.05, lo_cap / ratio ** (5 - n)), hi)
        out.append(f"--step-{n}:{_fluid(lo, hi)}")
    return out


def _texture_css(tex: str, p: dict) -> str:
    if tex == "grain":  # art.grain_url's noise tile, escaped minimally to keep the brief short
        c = "1" if p["dark"] else "0"
        tile = ("%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence "
                "type='fractalNoise' baseFrequency='.8' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 "
                f"{c} 0 0 0 0 {c} 0 0 0 0 {c} 0 0 0 {'.06' if p['dark'] else '.12'} 0'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' "
                "filter='url(%23n)'/%3E%3C/svg%3E")
        return f';background-image:url("data:image/svg+xml,{tile}")'
    if tex == "halftone":
        return f";background-image:radial-gradient({_rgba(p['ink'], 0.09)} 1px,transparent 1.6px);background-size:7px 7px"
    if tex == "fine-grid":
        c = _rgba(p["line"], 0.55)
        return f";background-image:linear-gradient({c} 1px,transparent 1px),linear-gradient(90deg,{c} 1px,transparent 1px);background-size:32px 32px"
    if tex == "scanlines":
        return ";background-image:repeating-linear-gradient(0deg,rgb(0 0 0/.14) 0 1px,transparent 1px 3px)"
    return ""


_SHAPE = re.compile(r"<(?:rect|circle|ellipse|path|line|polyline|polygon)\b[^>]*>")


def compact_svg(svg: str) -> str:
    """Same picture, fewer bytes: drop leading zeros and hoist fill="none" / the common stroke-width into one <g>.
    Only for flat SVGs (no groups, defs or patterns), where inheritance cannot change anything."""
    svg = re.sub(r'="0\.(\d)', r'=".\1', svg)
    if re.search(r"<(?:g|defs|pattern|use|symbol|mask|clipPath|filter|text)\b", svg):
        return svg
    head, _, rest = svg.partition(">")
    body = rest.removesuffix("</svg>")
    shapes = _SHAPE.findall(body)
    if len(shapes) < 6 or not all(" fill=" in s for s in shapes):
        return svg
    widths = [m.group(1) for s in shapes if " stroke=" in s for m in [re.search(r' stroke-width="([^"]+)"', s)] if m]
    if len(widths) != sum(" stroke=" in s for s in shapes):
        return svg
    attrs = ' fill="none"' + (f' stroke-width="{max(set(widths), key=widths.count)}"' if widths else "")
    first = shapes[0]  # the ground rect stays outside the group
    inner = body.replace(first, "", 1)
    inner = re.sub(r' fill="none"', "", inner)
    if widths:
        inner = inner.replace(attrs.split(" fill=\"none\"")[1], "")
    return f"{head}>{first}<g{attrs}>{inner}</g></svg>"


def tokens(g: dict, page_index: int, salt: int, cream: bool = False) -> dict:
    """Everything product-independent a genome id fixes: palette, fonts, CSS blocks, motion recipes, SVG art."""
    st = STYLES[g["lineage"]]
    p, f = palette(g, salt, cream), fonts(g)
    mo, dens, comp, grid = G.MOTIONS[g["motion"]], G.DENSITIES[g["density"]], G.COMPONENTS[g["component"]], G.GRIDS[g["grid"]]
    lh_d, track, lh_b = G.LAWS[f["law"]]
    dur = [min(700, max(150, ms)) for ms in mo["d"]]
    tex = _texture_css(g["colour"].split("/")[2], p)
    texture = f'body::before{{content:"";position:fixed;inset:0;z-index:-1;pointer-events:none{tex}}}' if tex else ""  # check_site's motion-duration rule: 150-700 ms
    colours = ";".join(f"--{k.replace('_', '-')}:{v}" for k, v in p.items() if k != "dark")
    root = (f":root{{color-scheme:{'dark' if p['dark'] else 'light'};{colours};"
            f"--font-display:{f['stacks']['display']};--font-body:{f['stacks']['body']};--font-mono:{f['stacks']['mono']};"
            f"--w-display:{f['display_weight']};{';'.join(_steps(st['scale'], G.RATIOS[f['ratio']], f['wide']))};"
            f"--lh-display:{lh_d};--track-display:{track};--lh-body:{lh_b};"
            + ";".join(f"--s-{k}:{v}" for k, v in SPACING.items() if 2 <= k <= 8)
            + ";" + ";".join(f"{k}:{v}" for k, v in dens["tokens"].items())
            + f";--r-card:{st['radius'][0]};--shadow:{st['depth']};--d-fast:{dur[0]}ms;--d-base:{dur[1]}ms;"
            f"--d-slow:{dur[2]}ms;--e-out:{mo['out']};--e-inout:{mo['inout']}}}")
    base = ("*{box-sizing:border-box}"
            f"body{{margin:0;background-color:var(--bg);color:var(--ink);"
            "font-family:var(--font-body);font-size:var(--step-0);line-height:var(--lh-body);text-wrap:pretty}"
            "h1,h2,h3{font-family:var(--font-display);font-weight:var(--w-display);line-height:var(--lh-display);"
            "letter-spacing:var(--track-display);color:var(--heading);margin:0 0 var(--s-5);text-wrap:balance}"
            "h1{font-size:var(--step-5)}h2{font-size:var(--step-3)}h3{font-size:var(--step-1)}" + texture +
            "section{padding-block:var(--section-pad)}.hero{min-block-size:var(--hero-min);padding-block:clamp(3rem,6vw,6rem) "
            "clamp(4rem,7vw,8rem)}" f"p,li{{max-width:{dens['tokens']['--measure']}}}nav a{{display:inline-flex;align-items:center;"
            "min-height:44px;padding-inline:.5rem}@media (min-width:48rem){.menu-btn{display:none!important}}"
            "body{overflow-x:clip}.g>*{min-inline-size:0}"
            "small,figcaption{font-size:var(--step-n1);color:var(--muted)}a{color:var(--link);text-underline-offset:.2em}"
            "a:hover{color:var(--ink)}:focus-visible{outline:3px solid var(--accent);outline-offset:3px}"
            ".btn{display:inline-flex;align-items:center;min-height:44px;padding:.75em 1.4em;border:0;background:var(--fill);"
            "color:var(--on-fill);font:600 var(--step-0)/1 var(--font-body);text-decoration:none;cursor:pointer;"
            "transition:transform var(--d-fast) var(--e-out),background-color var(--d-fast)}"
            ".btn:hover{background:var(--fill-hover);color:var(--on-fill)}.btn:active{transform:translate3d(0,1px,0)}"
            + comp["css"] +
            "pre{white-space:pre-wrap;overflow-wrap:anywhere;max-inline-size:100%}"
            "header nav{display:flex;flex-wrap:wrap;align-items:center;gap:var(--s-3)}.menu-toggle{display:none}"
            "@media (max-width:48rem){.menu-toggle{display:inline-flex}}.skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem}img,svg{display:block;max-inline-size:100%;block-size:auto}"
            "@media (prefers-reduced-motion:reduce){.btn{transition:none}}@media (prefers-contrast:more){:root{--muted:var(--ink);"
            "--line:currentColor}}@media (forced-colors:active){.btn{border:1px solid}}")
    r = random.Random(f"pick|{G.genome_index(g)}|{salt}")
    sigs = [s for s in st["sigs"] if s[1] not in ENTRANCES or s[1] == mo["entrance"]] or st["sigs"]
    sig_text, sig_recipe = r.choice(sigs)
    scroll = mo["scroll"] if "animation-timeline:view" in RECIPES.get(mo["scroll"] or "", {}).get("css", "") else "scroll-reveal"
    motion = [mo["entrance"]]
    for m in (scroll, sig_recipe if sig_recipe not in ENTRANCES else None, mo["scroll"], mo["hover"]):
        if m and m not in motion and not (RECIPES[m].get("loop") and any(RECIPES[c].get("loop") for c in motion)):
            motion.append(m)
    kind, opts = G.motif_args(g["motif"])
    art_kind = canon(g["lineage"]).get("art", kind)  # a canon may swap in its signature art, or drop art ("")
    art_pal = {"bg": p["bg"], "surface": p["surface"], "ink": p["ink"], "muted": p["muted"], "accent": p["fill"],
               "accent2": p["accent2"], "line": p["line"]}
    return {"genome": g, "page": PAGES[page_index], "salt": salt, "cream": cream, "palette": p, "fonts": f,
            "tokens_css": root, "base_css": base, "grid_css": grid["css"], "grid_note": grid["note"],
            "component_note": comp["note"], "density_note": dens["note"], "motion": motion,
            "signature": (sig_text, sig_recipe), "svg": compact_svg(motif_svg(art_kind, G.genome_index(g) % 99991 + salt, art_pal, opts)) if art_kind else "",
            "hero": hero(g["lineage"])}


# ---------------------------------------------------------------- the brief

def _check(product, style, page, audience) -> None:
    if not isinstance(product, str) or not 2 <= len(product.strip()) <= 300:
        raise ValueError("product: describe the product in 2-300 characters")
    if style is not None and (not isinstance(style, str) or len(style) > 80):
        raise ValueError("style: at most 80 characters")
    if audience is not None and (not isinstance(audience, str) or len(audience) > 200):
        raise ValueError("audience: at most 200 characters")
    if page not in PAGES:
        raise ValueError(f"page: one of {', '.join(PAGES)}")


def decode(genome_id) -> tuple[dict, int, int, bool]:
    """(genome, page index, salt, cream) or ValueError."""
    dec = G.decode_id(genome_id)
    if dec is None or dec[1] >= 2 * len(PAGES):
        raise ValueError("genome_id: not a design_brief genome id; use one an earlier brief returned, or leave it out")
    g, code, salt = dec
    return g, code % len(PAGES), salt, code >= len(PAGES)


def photo_queries(product: str, audience: str | None, style: str) -> list[str]:
    """1-2 Openverse queries (subject noun first), or [] when a camera cannot see the product."""
    text = f"{product} {audience or ''}"
    subject = photos.topic_query(f"<h1>{_html.escape(text)}</h1>")
    if not subject:
        subject = next((EXTRA_SUBJECTS[w] for w in _words(text).split() if w in EXTRA_SUBJECTS), None)
    if not subject:
        return []
    word = (STYLES[style].get("photo") or (None, None))[1]
    return list(dict.fromkeys([subject, f"{subject} {word}" if word else subject]))


def watch_out(findings: list[tuple[str, int]] | None) -> tuple[list[str], bool]:
    """(lines, from_records): the most frequent recorded check_site findings, or a fixed default list."""
    from .house import TELLS
    from .lint import RULES
    msgs = {r["id"]: r["message"] for r in RULES} | {k: v[0] for k, v in TELLS.items()}
    recorded = [(i, n) for i, n in (findings or []) if i in msgs][:6]
    if recorded:
        return [f"{msgs[i]} (in {n} recorded checks)" for i, n in recorded], True
    return [msgs[i] for i in DEFAULT_WATCH if i in msgs], False


def _found_photos(search, queries: list[str]) -> list[dict]:
    """Up to two real photos for the first query, or [] (no search given, nothing found, or network trouble)."""
    if search is None or not queries:
        return []
    try:
        found = search(queries[0], count=3) or []
    except Exception:  # a photo search must never break a brief; the SVG art is the fallback
        return []
    keys = ("url", "width", "height", "credit_html")
    return [{k: ph.get(k) for k in keys} for ph in found if ph.get("url")][:2]


def _hero(page: str, t: dict, queries: list[str], photo_first: bool, app_product: bool = False) -> tuple[str, str]:
    if page in APP_PAGES:
        return APP_FIRST[page], APP_CSS
    if page == "landing" and app_product:
        return APP_LANDING
    if queries and (photo_first or t["hero"][0] == DEFAULT_HERO[0]):
        return PHOTO_HERO, t["hero"][1] if t["hero"][0] == DEFAULT_HERO[0] else DEFAULT_HERO[1]
    return t["hero"]


def design_brief(product: str, style: str | None = None, page: str = "landing", audience: str | None = None,
                 genome_id: str | None = None, ledger=None, *, salt: int | None = None, photo_search=None) -> dict:
    """A complete art direction. The same genome_id (and product) gives the same brief; without one, a fresh draw.
    photo_search(query, count=) (photos.search_photos in the server) puts real photo URLs into the brief."""
    from .learn import sample_genome
    page = page or "landing"
    _check(product, style, page, audience)
    product, notes = product.strip(), []
    cat = guess_category(f"{product} {audience or ''}")
    unstyled = False
    if genome_id:
        g, page_index, salt, cream = decode(genome_id)
        if style or PAGES[page_index] != page:
            notes.append("A genome id fixes every design choice and the page; the style and page arguments were ignored.")
    else:
        matched, notes = match_styles(style or "")
        cream = bool(CREAM_ASK.search(f"{style or ''} {product}"))
        if matched:
            lineages = [matched[0]]
        else:
            unstyled = True
            lineages = list(UI_LINEAGES if page in ("dashboard", "app") else
                            PHOTO_LINEAGES if PHOTOGRAPHER.search(f"{product} {audience or ''}") else
                            UNSTYLED.get(cat, CATEGORIES[cat][1]))
            notes.append((f'"{style.strip()[:40]}" is not a style in the library, so ' if style and style.strip() else "No style named, so ")
                         + f'the lineage comes from the product, which reads as {cat}. Name one of the {len(STYLES)} styles to steer it.')
        if len(matched) >= 2:  # mixing a second style's art and type broke both canons in blind judging
            notes.append(f"Built as {STYLES[matched[0]]['name']}, kept to its canon; "
                         f"{STYLES[matched[1]]['name']} only as far as that canon allows.")
        salt = secrets.randbelow(G.SALT_RANGE) if salt is None else salt % G.SALT_RANGE
        page_index = PAGES.index(page)
        g = sample_genome(random.Random(f"brief|{salt}|{product}|{style}|{page}"), lineages, ledger, cat)
    gid = G.encode_id(g, page_index + (len(PAGES) if cream else 0), salt)
    if ledger is not None and not genome_id:
        ledger.emit(gid, g, cat)
    t = tokens(g, page_index, salt, cream)
    st = STYLES[g["lineage"]]
    sig_text, sig_recipe = t["signature"]
    display, body, ratio, law = G.parse_type(g["type"])
    queries = photo_queries(product, audience, g["lineage"])
    found = _found_photos(photo_search, queries) if PAGES[page_index] not in ("app", "dashboard") else []
    photo_first = unstyled and bool(queries) and bool(PHOTO_FIRST.search(f"{product} {audience or ''}"))
    if photo_first and found:  # a photographable subject with real photos: no geometric ornament at all
        t = {**t, "svg": ""}
    out = {
        "genome_id": gid, "genome": g, "notes": notes, "domain": cat,
        "direction": f"{st['name']}: {g['grid'].replace('-', ' ')}, {g['component'].replace('-', ' ')}, {g['density']} pacing",
        "concept": (f"{st['mood']}. The {PAGES[page_index]} is built as {t['grid_note']}; buttons are {t['component_note']}; "
                    f"pacing is {t['density_note']}." + (f" Pitched at {audience.strip()}." if audience and audience.strip() else "")),
        "signature": _fill(sig_text, _short(product), THING[cat]), "signature_recipe": sig_recipe,
        "palette": {k: v for k, v in t["palette"].items() if k != "dark"}, "dark": t["palette"]["dark"],
        "contrast": contrast_table(t["palette"]), "fonts": t["fonts"], "tokens_css": t["tokens_css"], "base_css": t["base_css"],
        "grid_css": t["grid_css"],
        "layout": {"sections": [(n, note.replace("{hero}", "the product UI itself, with sample data (see Hero)" if PAGES[page_index] in APP_PAGES else t["grid_note"]))
                                for n, note in LAYOUTS[PAGES[page_index]]["sections"]],
                   "moves": st["moves"]},
        "motion": t["motion"], "svg": t["svg"],
        "photos": {"queries": queries, "found": found,
                   "note": (st["photo"] or ("this style leans on the SVG art; photograph only the real product, framed "
                                            "with the style's own border, never in a rounded floating card",))[0]},
        "texture": st["texture"], "traps": st["traps"],
        "banned": tuple(GLOW_OK_LINE if x.startswith("glow blobs") and glow_ok(g["lineage"]) else x for x in BANNED_PATTERNS),
        "canon": canon(g["lineage"]).get("must"),
        "core": CORE_PAGE.get(PAGES[page_index]) or CORE[cat],
        "hero": _hero(PAGES[page_index], t, queries, photo_first,
                      bool(APP_PRODUCT.search(product)) and (unstyled or t["hero"][0] == DEFAULT_HERO[0])),
        "watch_out": watch_out(ledger.top_findings() if ledger is not None else None),
        "axes": {"lineage": g["lineage"], "grid": g["grid"], "type": f"{display} + {body}, {ratio} scale, {law} leading",
                 "colour": g["colour"], "motion": g["motion"], "motif": g["motif"], "component": g["component"],
                 "density": g["density"]},
    }
    for level in TRIM:
        out["text"] = brief_text(out, product, PAGES[page_index], level)
        if len(out["text"]) <= MAX_CHARS:
            break
    out["motion"] = out["motion"][:level[0]]
    return out


def _short(text: str, n: int = 60) -> str:
    """The product as the brief repeats it: whole when short, else cut at a word boundary."""
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(",.;:") + "..."


def _fill(template: str, product: str, thing: str) -> str:
    text = re.sub(r"\b([Aa]) \{thing\}", lambda m: f"{m.group(1)}n {{thing}}" if thing[0] in "aeiou" else m.group(0), template)
    return text.replace("{product}", product).replace("{thing}", thing)


def _recipe_block(rid: str) -> str:
    rec = RECIPES[rid]
    code = f"```css\n{rec['css']}\n```"
    if rec.get("js"):
        code += f"\n```js\n{rec['js']}\n```"
    return f"### {rec['name']} ({rid})\n{rec['use']}\n{code}"


def brief_text(b: dict, product: str, page: str, level=TRIM[0]) -> str:
    n_motion, n_traps, n_moves, n_watch, full_rules, hex_line, composition = level[:7]
    show_contrast = level[7] if len(level) > 7 else True
    lean = len(level) > 8 and level[8]
    short = n_moves == 0
    p, f, lay, ph, ax = b["palette"], b["fonts"], b["layout"], b["photos"], b["axes"]
    watch, recorded = b["watch_out"]
    gid = b["genome_id"]
    photo_hero = b["hero"][0] in PHOTO_HEROES
    found = [] if lean and not photo_hero else (ph.get("found") or [])[:2 if show_contrast else 1]
    use = ("USE the first as the hero image" if photo_hero else
           "Use them in the sections under the hero, never in a narrow cell beside the headline")
    queries = (f"Real photos, already found (free licence). {use}, with its width/height, alt "
               "text and the credit in a figcaption:\n" + "\n".join(
                   f"- {x['url']} {x['width'] or '?'}x{x['height'] or '?'} credit: {x['credit_html']}" for x in found)
               if found else
               f"Call find_images with: {'; '.join(repr(q) for q in ph['queries'])}. One or two photos at most, with "
               "width/height, alt text and the credit_html in a figcaption. Nothing found: use the SVG art, never an empty box."
               if ph["queries"] else "A camera cannot see this product: no photo queries. Use the SVG art and real screenshots.")
    rules = (*MOTION_RULES, *OTHER_RULES) if full_rules else (
        *([] if lean else ["Motion (after Emil Kowalski): explain, do not decorate; 150-300 ms; ease-out; transform/opacity "
                           "only; reduced-motion safe."]),
        "One h1, landmarks, alt text, focus ring, 44px targets; real facts only"
        + ("." if lean else "; never copy from Mobbin, Refero, Awwwards, Dribbble, Aceternity or Animate UI."), ARIA_SHORT)
    parts = [
        f"# Art direction: {b['direction']}",
        f"genome_id {gid} | page {page} | for: {_short(product)}",
        *([] if lean else ["Genome: " + " | ".join(f"{k} {v}" for k, v in ax.items())]),
        *(f"Note: {n}" for n in b["notes"]),
        "## Concept", b["concept"], f"Signature moment: {b['signature']}",
        "## Palette (every text pair is fitted to WCAG AA)",
        " | ".join(f"{k.replace('_', '-')} {v}" for k, v in p.items()) if hex_line else "Hex values: the :root tokens below.",
        "surface: panels; muted: secondary text; heading: h1-h3; fill + on-fill: the one primary button; accent: focus "
        "rings; accent2: decoration only; line: rules. Buttons and links use only fill and link: no other hue for actions.",
        *(["Contrast (ratio >= min): " + "; ".join(f"{n.replace(' on ', '/')} {v}>={m:g}" for n, v, m in b["contrast"])]
          if show_contrast else []),
        "## Fonts",
        f"Display: {f['display']}. Body: {f['body']}. Mono, only if the page shows code: {f['mono']} (add it to the link).",
        f["link"] if hex_line else f'<link rel="stylesheet" href="{f["url"]}">',
        "## Tokens", f"```css\n{b['tokens_css']}\n```",
        "## Base CSS (buttons included)", f"```css\n{b['base_css']}\n```",
        "## Grid (class g on the composition wrapper)", f"```css\n{b['grid_css']}\n```",
        *([f"## Style canon (check this first): {b['canon']}."] if b["canon"] else []),
        f"## Layout for the {page} (in this order)",
        f"First screen (top 900px at 1440 wide): the header, the h1, one sentence, the main action and {b['core']}, all "
        "fully visible. Art sits beside or below the text block, never behind it. Never leave a frame or box empty: each "
        "image slot holds a photo or the SVG art; every panel, card and tile holds real text, numbers or controls. Nav "
        "links in a row on desktop; a .menu-btn only under 48rem. At 390px nothing scrolls sideways (tables in an "
        "overflow-x:auto div). Never a headline alone in empty space.",
        f"## Hero (one large signature piece): {b['hero'][0]}.",
        *([f"```css\n{b['hero'][1]}\n```"] if b["hero"][1] else []),
        *(f"{i}. {n}" + (f": {note}" if not short or n.lower().startswith("hero") else "")
          for i, (n, note) in enumerate(lay["sections"], 1)),
        *(["Composition: " + "; ".join(lay["moves"][:n_moves]) + ". Texture: " + "; ".join(b["texture"][:n_moves]) + "."]
          if composition else []),
        "## Motion (paste as given; each block is reduced-motion safe)",
        *(_recipe_block(m) for m in b["motion"][:n_motion]),
        *(["## Art (inline SVG, the style's own art; place it as the Hero says)", f"```html\n{b['svg']}\n```"]
          if b["svg"] and not (lean and ((found and photo_hero) or b["hero"][1] in (APP_CSS, APP_LANDING[1]))) else []),
        *([] if lean and not found and not ph["queries"] else
          ["## Photos", *([f"Art direction: {ph['note']}."] if show_contrast else []), queries]),
        "## Banned patterns (check_site flags these)",
        *(["; ".join(b["banned"]) + "."] if lean else [f"- {x}" for x in b["banned"]]),
        "## Guardrails", *(f"- Trap: {x}" for x in b["traps"][:n_traps]), *(f"- {x}" for x in rules),
        "## Watch out" + (" (most frequent findings in recorded check_site runs)" if recorded else ""),
        *(f"- {x}" for x in watch[:n_watch]),
        "## Loop",
        f'Build the page; call check_site(html, genome_id="{gid}"); apply exactly the surgical delta, nothing else; repeat '
        f'until clean or {MAX_PASSES} passes; show the user, ask 1-5 stars, send rate_design(genome_id="{gid}", stars). '
        "New direction: design_brief without a genome_id.",
    ]
    return "\n".join(parts)


# ---------------------------------------------------------------- find_images

def find_images(query: str, count: int = 4, search=None) -> dict:
    """Free-licence photos for query (subject noun first). {query, photos: [...], text}. Never raises on network trouble."""
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 100:
        raise ValueError("query: 2-100 characters, subject noun first (e.g. 'bread loaf', not 'fresh bread')")
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 8:
        raise ValueError("count: a whole number from 1 to 8")
    query = query.strip()
    found = (search or photos.search_photos)(query, count=count)
    keys = ("url", "width", "height", "title", "creator", "license", "license_url", "source_url", "credit_html")
    items = [{k: ph.get(k) for k in keys} for ph in found[:count]]
    if not items:
        text = (f'No CC0 or public-domain photos found for "{query}". Try the subject noun alone (the first word must be '
                "the thing in the picture), or use the SVG art from design_brief. Do not use a photo you cannot credit.")
    else:
        text = "\n".join([f'{len(items)} free-licence photos for "{query}" (CC0 / public domain; credit them anyway):',
                          *(f'{i}. {ph["title"]} | {ph["width"]}x{ph["height"]} | {ph["license"]} | {ph["url"]}\n'
                            f'   credit_html: {ph["credit_html"]}' for i, ph in enumerate(items, 1)),
                          'Use: <figure><img src="URL" width="W" height="H" alt="what is in it" loading="lazy"><figcaption>'
                          "credit_html</figcaption></figure>; the hero photo gets loading=\"eager\" fetchpriority=\"high\"."])
    return {"query": query, "photos": items, "text": text}
