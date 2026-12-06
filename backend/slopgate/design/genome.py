"""The taste genome: eight design axes, each a list of named values that produce different output tokens.

A genome is one value per axis. Every value here changes what the brief hands the agent (fonts, hex palette, grid
CSS, button CSS, motion code, SVG art, spacing tokens); nothing is a hue slider or a seed. Compatibility rules prune
clashes in two ways: lineage-conditional allowed sets (a value only some lineages may use) and explicit pair bans
between two non-lineage values. compute_taste_space_size() counts the valid genomes exactly (brute force over a
vertex cover of the ban graph, closed-form for the rest); tests cross-check it against full enumeration.

Axes (a-h): lineage, grid, type, colour, motion, motif, component, density.
Value lists are append-only: genome ids index into them.
"""
from __future__ import annotations

import itertools
import random
from fnmatch import fnmatchcase
from math import prod

from .canon import SAFE_GRIDS, canon
from .styles import FONTS, STYLE_KEYS, STYLES

AXES = ("lineage", "grid", "type", "colour", "motion", "motif", "component", "density")


def _set(s: str) -> frozenset:
    return frozenset(s.split())


# ---------------------------------------------------------------- (b) grid topology: real grid CSS per value
# css uses .g (the composition wrapper) and its children; every grid collapses to one column under 48rem.
GRIDS: dict[str, dict] = {
    "asymmetric-bento": {"note": "a 6-column bento: the lead tile (headline + action) spans 4 columns and 2 rows, smaller tiles of different sizes beside it",
                         "css": ".g{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:var(--s-4)}.g>:first-child{grid-column:span 4;grid-row:span 2}.g>:nth-child(2){grid-column:span 2}.g>:nth-child(3){grid-column:span 2}.g>:nth-child(n+4){grid-column:span 3}"},
    "swiss-12": {"note": "a strict 12-column grid with hard alignments: headline over columns 1-9, the art from column 4 to the edge below it",
                 "css": ".g{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));column-gap:var(--s-5);row-gap:var(--s-6)}.g>:first-child{grid-column:1/span 9}.g>:nth-child(2){grid-column:4/-1}.g>:nth-child(n+3){grid-column:span 4}"},
    "poster-split": {"note": "a full-height 50/50 split: type on one half, the art or photo filling the other half edge to edge",
                     "css": ".g{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);min-block-size:92svh;align-items:stretch}.g>:nth-child(2){block-size:100%;overflow:hidden}.g>:nth-child(2)>*{block-size:100%;object-fit:cover}"},
    "horizontal-rail": {"note": "a horizontal scroll-snap rail of panels after a short typographic opener; the first panel is twice as wide",
                        "css": ".g{display:grid;grid-auto-flow:column;grid-auto-columns:min(80vw,34rem);gap:var(--s-5);overflow-x:auto;scroll-snap-type:x mandatory;padding-block-end:var(--s-4)}.g>*{scroll-snap-align:start}.g>:first-child{grid-column:span 2}"},
    "zine-collage": {"note": "a cut-and-paste collage: headline, art and notes overlap on an 8-column grid at small angles",
                     "css": ".g{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));grid-auto-rows:4rem}.g>:nth-child(1){grid-area:1/1/5/6;z-index:1}.g>:nth-child(2){grid-area:3/4/9/9;rotate:-2deg}.g>:nth-child(3){grid-area:6/1/9/4;rotate:1.5deg}"},
    "index-table": {"note": "the opener is a typographic index: numbered rows of the real contents in a ruled table, the headline set above it",
                    "css": ".g{display:grid;grid-template-columns:4rem minmax(0,1fr) auto;border-block-start:2px solid var(--ink)}.g>*{padding-block:var(--s-3);border-block-end:1px solid var(--line)}"},
    "kinetic-grid": {"note": "no classic hero: a square tile grid where the headline is one oversized tile and the rest are live content tiles",
                     "css": ".g{display:grid;grid-template-columns:repeat(auto-fill,minmax(14rem,1fr));gap:0}.g>*{aspect-ratio:1;border:1px solid var(--line);padding:var(--s-5)}.g>:first-child{grid-column:span 2;grid-row:span 2}"},
    "editorial-columns": {"note": "three unequal columns like a magazine spread: marginal notes, the main text, a narrow aside with the art",
                          "css": ".g{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,5fr) minmax(0,3fr);column-gap:var(--s-6)}.g>:first-child{grid-column:1/-1}"},
    "offset-stack": {"note": "blocks stack down the page and alternate sides, each overlapping the one above by a step",
                     "css": ".g{display:grid;grid-template-columns:repeat(12,minmax(0,1fr))}.g>:nth-child(odd){grid-column:1/span 7}.g>:nth-child(even){grid-column:6/-1;margin-block-start:calc(-1*var(--s-7))}"},
    "full-bleed-band": {"note": "content sits in a centred track, but the art and one key section break out as full-bleed bands",
                        "css": ".g{display:grid;grid-template-columns:[full-start] minmax(var(--s-5),1fr) [content-start] minmax(0,72rem) [content-end] minmax(var(--s-5),1fr) [full-end]}.g>*{grid-column:content}.g>.bleed{grid-column:full}"},
    "sidebar-rail": {"note": "a sticky left rail (name, nav, the one action) beside a scrolling canvas",
                     "css": ".g{display:grid;grid-template-columns:17rem minmax(0,1fr);min-block-size:100svh}.g>:first-child{position:sticky;inset-block-start:0;block-size:100svh;overflow:auto}"},
    "stacked-marquee": {"note": "the headline set in huge stacked lines that run off the right edge and crop; content starts right under it",
                        "css": ".g{display:grid;overflow:clip}.g>:first-child :is(h1,h2),.g>:is(h1,h2):first-child{white-space:nowrap;margin-inline-start:-.04em;line-height:.9}.g>:nth-child(n+2){max-inline-size:40rem}"},
    "broadsheet": {"note": "a front page: a 4-column grid, the lead story across 3 columns in two text columns, briefs in the fourth",
                   "css": ".g{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:var(--s-5);border-block:3px double var(--ink)}.g>:first-child{grid-column:span 3;column-count:2;column-gap:var(--s-5)}"},
    "hud-panels": {"note": "a heads-up display: side panels frame a central stage holding the art; status strips top and bottom",
                   "css": ".g{display:grid;grid-template-columns:16rem minmax(0,1fr) 16rem;grid-template-rows:auto minmax(0,1fr) auto;gap:var(--s-3);min-block-size:88svh}.g>.stage{grid-area:2/2}"},
    "masonry-columns": {"note": "an opener line, then a masonry of real items in CSS columns, each item a different height",
                        "css": ".g{column-width:18rem;column-gap:var(--s-5)}.g>*{break-inside:avoid;margin-block-end:var(--s-5)}"},
    "diagonal-bands": {"note": "sections are bands cut on a diagonal so each one leans into the next",
                       "css": ".g>*{clip-path:polygon(0 0,100% 4vw,100% 100%,0 calc(100% - 4vw));padding-block:calc(var(--s-8) + 4vw)}"},
}
for _k, _g in GRIDS.items():
    _g["css"] += "@media (max-width:48rem){.g{display:grid;grid-template-columns:minmax(0,1fr);column-width:auto}.g>*{grid-column:1/-1;grid-row:auto;grid-area:auto;rotate:none}}"

# ---------------------------------------------------------------- (c) typography: pairing x ratio x leading law
RATIOS = {"minor-third": 1.2, "major-third": 1.25, "fourth": 1.333, "fifth": 1.5, "golden": 1.618}
RATIOS_BY_SCALE = {"calm": ("minor-third", "major-third", "fourth"), "regular": ("minor-third", "major-third", "fourth", "fifth"),
                   "loud": ("major-third", "fourth", "fifth", "golden")}
# display line-height, display tracking, body line-height
LAWS = {"tight": (0.95, "-0.025em", 1.5), "even": (1.05, "-0.01em", 1.6), "open": (1.15, "0em", 1.7)}
PAIRINGS: tuple[tuple[str, str], ...] = tuple(dict.fromkeys(p for k in STYLE_KEYS for p in STYLES[k]["fonts"]))

# ---------------------------------------------------------------- (d) colour and surface grammar
POLARITIES = ("light", "dark", "drenched")
ACCENT_RULES = {"single-accent": "one accent for actions, links and focus; everything else is ink and ground",
                "duotone": "headings and large shapes take the second colour (accent2, fitted for large text); accent stays on actions",
                "tinted-ink": "text is tinted toward the accent hue instead of neutral black or white",
                "signal-only": "the accent appears only on the primary action and focus rings; links are ink with an underline",
                "complement": "accent2 sits opposite the accent on the colour wheel, used once per screen as a highlight block"}
TEXTURES = ("none", "grain", "halftone", "fine-grid", "scanlines")
DRENCHED_OK = _set("neon y2k vaporwave memphis acid bauhaus pixel athletic kawaii playful-kids cyberpunk risograph "
                   "art-deco solarpunk mid-century brutalist grunge claymorphism")
TEXTURE_OK = {"halftone": _set("risograph newspaper memphis grunge acid pixel mid-century art-deco handmade y2k bauhaus "
                               "playful-kids athletic vaporwave brutalist"),
              "fine-grid": _set("blueprint swiss fintech terminal brutalist bauhaus gaming-hud space-age cyberpunk pixel "
                                "scandinavian calm-medical glass editorial y2k vaporwave"),
              "scanlines": _set("neon terminal cyberpunk vaporwave gaming-hud pixel retro-hifi acid"),
              "grain": frozenset(STYLE_KEYS) - _set("glass fintech calm-medical terminal gaming-hud pixel y2k")}

# ---------------------------------------------------------------- (e) motion physics (Emil Kowalski's rules, MIT; see brief.MOTION_RULES)
# fast/base/slow ms, ease-out, ease-in-out, entrance recipe, scroll choreography recipe, hover/press recipe
MOTIONS: dict[str, dict] = {
    "crisp": {"d": (120, 180, 320), "out": "cubic-bezier(.23,1,.32,1)", "inout": "cubic-bezier(.77,0,.175,1)",
              "entrance": "stagger-rise", "scroll": "scroll-reveal", "hover": "lift"},
    "silk": {"d": (180, 260, 480), "out": "cubic-bezier(.16,1,.3,1)", "inout": "cubic-bezier(.65,0,.35,1)",
             "entrance": "stagger-rise", "scroll": "unveil", "hover": "underline-grow"},
    "stepped": {"d": (150, 200, 360), "out": "steps(4,end)", "inout": "steps(6,end)",
                "entrance": "stagger-steps", "scroll": "scroll-progress", "hover": "press"},
    "mechanical": {"d": (140, 220, 400), "out": "cubic-bezier(.2,.8,.2,1)", "inout": "cubic-bezier(.4,0,.2,1)",
                   "entrance": "stagger-wipe", "scroll": "scroll-progress", "hover": "underline-grow"},
    "kinetic-scroll": {"d": (160, 240, 520), "out": "cubic-bezier(.22,1,.36,1)", "inout": "cubic-bezier(.65,0,.35,1)",
                       "entrance": "stagger-wipe", "scroll": "unveil", "hover": "lift"},
    "calm-fade": {"d": (200, 300, 600), "out": "cubic-bezier(.25,1,.5,1)", "inout": "cubic-bezier(.45,0,.55,1)",
                  "entrance": "stagger-fade", "scroll": "scroll-reveal", "hover": "underline-grow"},
    "typewriter": {"d": (150, 200, 380), "out": "cubic-bezier(.23,1,.32,1)", "inout": "cubic-bezier(.65,0,.35,1)",
                   "entrance": "type-on", "scroll": "scroll-reveal", "hover": "underline-grow"},
    "warm-up": {"d": (180, 260, 480), "out": "cubic-bezier(.16,1,.3,1)", "inout": "cubic-bezier(.65,0,.35,1)",
                "entrance": "flicker-on", "scroll": "scroll-reveal", "hover": "lift"},
    "glide": {"d": (180, 280, 500), "out": "cubic-bezier(.22,1,.36,1)", "inout": "cubic-bezier(.65,0,.35,1)",
              "entrance": "stagger-rise", "scroll": "view-transition", "hover": "lift"},
}
MOTION_BY_TEMPO = {"snappy": _set("crisp stepped mechanical kinetic-scroll glide"),
                   "smooth": _set("crisp silk kinetic-scroll glide mechanical"),
                   "slow": _set("silk calm-fade glide")}
MOTION_EXTRA = {"typewriter": _set("terminal cyberpunk pixel blueprint retro-hifi gaming-hud newspaper"),
                "warm-up": _set("neon vaporwave cyberpunk y2k acid art-deco"),
                "stepped": _set("pixel terminal gaming-hud retro-hifi memphis playful-kids"),
                "calm-fade": _set("scandinavian calm-medical light-luxury editorial dark-academia botanical")}

# ---------------------------------------------------------------- (f) motif: (kind, options) values from the style library
MOTIFS: tuple[str, ...] = tuple(dict.fromkeys(
    STYLES[k]["motif"][0] + "".join(f"-{o}" for o in sorted(STYLES[k]["motif"][1])) for k in STYLE_KEYS))


def motif_of(style: str) -> str:
    kind, opts = STYLES[style]["motif"]
    return kind + "".join(f"-{o}" for o in sorted(opts))


def motif_args(value: str) -> tuple[str, dict]:
    kind, *opts = value.split("-")
    return kind, {o: True for o in opts}

# ---------------------------------------------------------------- (g) component / affordance idiom: button + link CSS
COMPONENTS: dict[str, dict] = {
    "sharp-architectural": {"note": "square buttons with a 2px ink border; filled primary, nothing rounded",
                            "css": ".btn{border-radius:0;border:2px solid var(--ink);background:var(--fill);color:var(--on-fill)}.btn:hover{background:var(--ink);color:var(--bg)}"},
    "brutalist-border": {"note": "thick ink borders and a hard offset shadow; pressing drops the button into its shadow",
                         "css": ".btn{border-radius:0;border:3px solid var(--ink);box-shadow:5px 5px 0 var(--ink)}.btn:hover{transform:translate3d(-2px,-2px,0);box-shadow:7px 7px 0 var(--ink)}.btn:active{transform:translate3d(5px,5px,0);box-shadow:0 0 0 var(--ink)}"},
    "tactile-switch": {"note": "soft physical keys: a top highlight, a short drop shadow, a pressed state that sinks",
                       "css": ".btn{border-radius:14px;box-shadow:inset 0 1px 0 rgb(255 255 255/.35),0 3px 0 var(--line),0 8px 18px -10px rgb(0 0 0/.4)}.btn:active{transform:translate3d(0,3px,0);box-shadow:inset 0 1px 0 rgb(255 255 255/.2),0 0 0 var(--line)}"},
    "editorial-underline": {"note": "actions read as words: a thick animated underline, one solid button per page at most",
                            "css": ".btn{border-radius:0;background-color:transparent;color:var(--accent);padding-inline:0;text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:.3em}.btn:hover{color:var(--ink);background-color:transparent}"},
    "hairline-outline": {"note": "1px outlined controls that fill on hover; quiet until touched",
                         "css": ".btn{border-radius:4px;border:1px solid currentColor;background:transparent;color:var(--accent)}.btn:hover{background:var(--fill);color:var(--on-fill)}"},
    "pixel-key": {"note": "cartridge keys: square, a stepped 4px shadow, moves in hard steps",
                  "css": ".btn{border-radius:0;border:3px solid var(--ink);box-shadow:4px 4px 0 var(--ink);transition-timing-function:steps(2,end)}.btn:active{transform:translate3d(4px,4px,0);box-shadow:0 0 0 var(--ink)}"},
    "gel-capsule": {"note": "one glossy capsule for the single main action; secondary actions are plain links",
                    "css": ".btn{border-radius:999px;background:linear-gradient(var(--fill-hover),var(--fill));box-shadow:inset 0 1px 0 rgb(255 255 255/.55),0 6px 16px -8px var(--fill)}.btn:hover{filter:brightness(1.05)}"},
    "ledger-tab": {"note": "small precise controls: 6px radius, tabular figures, a hairline focus ring",
                   "css": ".btn{border-radius:6px;font-variant-numeric:tabular-nums;padding-inline:1em;box-shadow:0 1px 0 var(--line)}"},
    "soft-block": {"note": "solid blocks with a 12px radius and no border; depth from colour, not shadow",
                   "css": ".btn{border-radius:12px}.btn:hover{background:var(--fill-hover)}"},
}
COMPONENT_OK = {"pixel-key": _set("pixel gaming-hud terminal retro-hifi memphis playful-kids brutalist kawaii"),
                "gel-capsule": _set("y2k kawaii claymorphism playful-kids glass vaporwave acid"),
                "brutalist-border": _set("brutalist memphis grunge pixel playful-kids acid risograph bauhaus athletic newspaper"),
                "tactile-switch": _set("claymorphism kawaii playful-kids retro-hifi y2k glass organic mid-century solarpunk"),
                "ledger-tab": _set("fintech swiss blueprint terminal newspaper calm-medical scandinavian dark-academia editorial")}

# ---------------------------------------------------------------- (h) density and pacing: spacing tokens
DENSITIES: dict[str, dict] = {
    "airy": {"note": "long breaths between sections; the hero takes most of the first screen",
             "tokens": {"--section-pad": "clamp(5rem,4rem + 6vw,10rem)", "--hero-min": "88svh", "--measure": "62ch", "--gap": "var(--s-7)"}},
    "measured": {"note": "an even cadence; every section about one screen",
                 "tokens": {"--section-pad": "clamp(4rem,3rem + 4vw,7rem)", "--hero-min": "70svh", "--measure": "66ch", "--gap": "var(--s-6)"}},
    "dense": {"note": "information first: tight sections, more on each screen, small gaps",
              "tokens": {"--section-pad": "clamp(2rem,1.5rem + 2vw,3.5rem)", "--hero-min": "auto", "--measure": "72ch", "--gap": "var(--s-4)"}},
    "cinematic": {"note": "full-screen scenes: each section fills the viewport and changes ground",
                  "tokens": {"--section-pad": "clamp(6rem,4rem + 8vw,12rem)", "--hero-min": "100svh", "--measure": "58ch", "--gap": "var(--s-8)"}},
    "staccato": {"note": "short sharp bands alternating tall and short, like a beat",
                 "tokens": {"--section-pad": "clamp(3rem,2rem + 3vw,6rem)", "--hero-min": "64svh", "--measure": "60ch", "--gap": "var(--s-5)"}},
    "long-read": {"note": "one reading column and a calm rhythm; images break out wider than the text",
                  "tokens": {"--section-pad": "clamp(3rem,2.5rem + 3vw,6rem)", "--hero-min": "auto", "--measure": "68ch", "--gap": "var(--s-6)"}},
}
DENSITY_OK = {"long-read": _set("editorial newspaper dark-academia scandinavian light-luxury calm-medical botanical organic handmade risograph swiss cottagecore"),
              "cinematic": _set("neon dark-luxury vaporwave space-age cyberpunk athletic art-deco y2k light-luxury acid editorial solarpunk glass"),
              "dense": _set("terminal fintech newspaper gaming-hud blueprint brutalist swiss pixel cyberpunk dark-academia grunge")}

GRID_OK = {"hud-panels": _set("gaming-hud cyberpunk terminal space-age neon pixel blueprint fintech"),
           "broadsheet": _set("newspaper editorial dark-academia swiss risograph grunge brutalist"),
           "zine-collage": _set("risograph grunge handmade memphis acid y2k kawaii cottagecore playful-kids botanical pixel vaporwave brutalist"),
           "diagonal-bands": _set("athletic memphis acid neon cyberpunk bauhaus playful-kids y2k grunge space-age")}

# ---------------------------------------------------------------- explicit pair bans (non-lineage axes); fnmatch patterns
PAIR_BANS: tuple[tuple[str, str, str, str], ...] = (
    ("grid", "sidebar-rail", "density", "cinematic"), ("grid", "kinetic-grid", "density", "long-read"),
    ("grid", "index-table", "density", "cinematic"), ("grid", "broadsheet", "density", "airy"),
    ("grid", "masonry-columns", "density", "cinematic"), ("grid", "horizontal-rail", "density", "long-read"),
    ("grid", "zine-collage", "component", "ledger-tab"), ("grid", "hud-panels", "component", "editorial-underline"),
    ("grid", "zine-collage", "motif", "guilloche"), ("grid", "broadsheet", "motif", "chrome"),
    ("motion", "calm-fade", "component", "pixel-key"), ("motion", "stepped", "component", "gel-capsule"),
    ("motion", "stepped", "component", "tactile-switch"), ("motion", "warm-up", "colour", "light/*"),
    ("motion", "typewriter", "density", "cinematic"), ("motion", "kinetic-scroll", "density", "dense"),
    ("motif", "grunge", "component", "gel-capsule"), ("motif", "guilloche", "component", "brutalist-border"),
    ("colour", "drenched/*", "density", "long-read"), ("colour", "*/scanlines", "component", "gel-capsule"),
    ("type", "*/fifth/*", "density", "dense"), ("type", "*/golden/*", "density", "dense"), ("type", "*/*/open", "density", "dense"),
)


def type_key(pairing: tuple[str, str], ratio: str, law: str) -> str:
    return f"{pairing[0]}+{pairing[1]}/{ratio}/{law}"


def colour_key(polarity: str, rule: str, texture: str) -> str:
    return f"{polarity}/{rule}/{texture}"


VALUES: dict[str, tuple[str, ...]] = {
    "lineage": STYLE_KEYS, "grid": tuple(GRIDS),
    "type": tuple(type_key(p, r, w) for p in PAIRINGS for r in RATIOS for w in LAWS),
    "colour": tuple(colour_key(p, a, t) for p in POLARITIES for a in ACCENT_RULES for t in TEXTURES),
    "motion": tuple(MOTIONS), "motif": MOTIFS, "component": tuple(COMPONENTS), "density": tuple(DENSITIES),
}


def parse_type(key: str) -> tuple[str, str, str, str]:
    pair, ratio, law = key.split("/")
    display, body = pair.split("+")
    return display, body, ratio, law


# ---------------------------------------------------------------- allowed sets per lineage

def allowed(lineage: str) -> dict[str, tuple[str, ...]]:
    """Every non-lineage axis's values that this lineage may use (before pair bans), inside its canon (canon.py):
    its own fonts and motif only, the canon's grounds, textures, display class, grids and components, and safe grids only."""
    st, cn = STYLES[lineage], canon(lineage)
    pairs = [p for p in st["fonts"] if (not cn.get("display") or FONTS[p[0]][0] == cn["display"])
             and p[0] not in cn.get("no_display", ())]
    types = tuple(type_key(p, r, w) for p in pairs for r in RATIOS_BY_SCALE[st["scale"]] for w in LAWS
                  if not (FONTS[p[0]][2] and w == "tight"))  # wide display faces never get tight tracking
    bases = {b for b, *_ in (cn.get("ground") or st["bg"])}
    pols = [p for p in POLARITIES if p in bases or (p == "drenched" and lineage in DRENCHED_OK)]
    pols = [p for p in pols if p in cn.get("pol", pols)]
    tex = [t for t in TEXTURES if (t == "none" or lineage in TEXTURE_OK[t]) and t in cn.get("tex", TEXTURES)]
    colours = tuple(colour_key(p, a, t) for p in pols for a in ACCENT_RULES for t in tex
                    if not (p == "light" and t == "scanlines"))
    motions = tuple(m for m in MOTIONS if m in MOTION_BY_TEMPO[st["tempo"]] or lineage in MOTION_EXTRA.get(m, ()))
    grids = tuple(g for g in SAFE_GRIDS if lineage in GRID_OK.get(g, (lineage,)) and g in cn.get("grids", SAFE_GRIDS))
    return {"grid": grids, "type": types, "colour": colours, "motion": motions, "motif": (motif_of(lineage),),
            "component": tuple(c for c in COMPONENTS if lineage in COMPONENT_OK.get(c, (lineage,))
                               and c in cn.get("components", COMPONENTS)),
            "density": tuple(d for d in DENSITIES if lineage in DENSITY_OK.get(d, (lineage,)))}


_BAN_CACHE: dict[int, frozenset] = {}


def _ban_set(bans) -> frozenset:
    """The ban patterns expanded once into concrete ((axis, value), (axis, value)) pairs over every known value."""
    key = id(bans)
    if key not in _BAN_CACHE:
        out = set()
        for x, pa, y, pb in bans:
            for a in (v for v in VALUES[x] if fnmatchcase(v, pa)):
                for b in (v for v in VALUES[y] if fnmatchcase(v, pb)):
                    out.add(((x, a), (y, b)))
                    out.add(((y, b), (x, a)))
        _BAN_CACHE[key] = frozenset(out)
    return _BAN_CACHE[key]


def _banned(axis_a: str, a: str, axis_b: str, b: str, bans=PAIR_BANS) -> bool:
    return ((axis_a, a), (axis_b, b)) in _ban_set(bans)


def compatible(axis: str, value: str, chosen: dict[str, str], bans=PAIR_BANS) -> bool:
    return not any(_banned(axis, value, other, v, bans) for other, v in chosen.items() if other != "lineage")


def is_valid(genome: dict, allowed_fn=allowed, bans=PAIR_BANS) -> bool:
    if set(genome) != set(AXES) or genome["lineage"] not in STYLES:
        return False
    ok = allowed_fn(genome["lineage"])
    if any(genome[a] not in ok[a] for a in AXES[1:]):
        return False
    return all(not _banned(a, genome[a], b, genome[b], bans) for a, b in itertools.combinations(AXES[1:], 2))


# ---------------------------------------------------------------- exact count

def _count_lineage(ok: dict[str, tuple], bans) -> int:
    """Valid tuples over the non-lineage axes: brute force over a vertex cover of the ban graph, closed form for the rest."""
    axes = list(ok)
    edges = {(x, y) for x, _, y, _ in bans} | {(y, x) for x, _, y, _ in bans}
    cover: list[str] = []
    left = {e for e in edges if e[0] in axes and e[1] in axes}
    while left:  # greedy vertex cover
        best = max(axes, key=lambda a: sum(a in e for e in left))
        cover.append(best)
        left = {e for e in left if best not in e}
    leaves = [a for a in axes if a not in cover]
    # a leaf's count depends only on the cover axes it shares a ban with: memoise on those values
    adj = {leaf: [c for c in cover if (leaf, c) in edges] for leaf in leaves}
    memo: dict[tuple, int] = {}
    total = 0
    for combo in itertools.product(*(ok[a] for a in cover)):
        chosen = dict(zip(cover, combo))
        if any(_banned(a, chosen[a], b, chosen[b], bans) for a, b in itertools.combinations(cover, 2)):
            continue
        n = 1
        for leaf in leaves:
            key = (leaf, *(chosen[c] for c in adj[leaf]))
            if key not in memo:
                near = {c: chosen[c] for c in adj[leaf]}
                memo[key] = sum(1 for v in ok[leaf] if compatible(leaf, v, near, bans))
            n *= memo[key]
            if not n:
                break
        total += n
    return total


def compute_taste_space_size(lineages=None, allowed_fn=allowed, bans=PAIR_BANS) -> int:
    """The exact number of valid genomes (every axis value named and output-changing; no seeds or jitter counted)."""
    return sum(_count_lineage(allowed_fn(k), bans) for k in (lineages or STYLE_KEYS))


def enumerate_valid(lineages, allowed_fn=allowed, bans=PAIR_BANS):
    """Every valid genome, by full enumeration. Only for small, reduced spaces (tests)."""
    for k in lineages:
        ok = allowed_fn(k)
        for combo in itertools.product(*(ok[a] for a in AXES[1:])):
            g = {"lineage": k, **dict(zip(AXES[1:], combo))}
            if is_valid(g, allowed_fn, bans):
                yield g


# ---------------------------------------------------------------- sampling helpers and ids

def random_genome(rng: random.Random, lineage: str, choose=None, fixed: dict | None = None, narrow=None) -> dict | None:
    """Fill every axis for `lineage`, respecting allowed sets and bans. choose(axis, values, chosen) picks a value;
    default uniform. fixed: axis -> preferred value, used when allowed and compatible. narrow(axis, values) may
    shrink a candidate list (ignored when it would empty it). None if stuck (rare)."""
    ok, chosen = allowed(lineage), {"lineage": lineage}
    for axis in ("grid", "density", "motion", "component", "type", "colour", "motif"):
        cands = [v for v in ok[axis] if compatible(axis, v, chosen)]
        if not cands:
            return None
        cands = (narrow(axis, cands) if narrow else None) or cands
        pref = (fixed or {}).get(axis)
        chosen[axis] = pref if pref in cands else (choose(axis, cands, chosen) if choose else rng.choice(cands))
    return {a: chosen[a] for a in AXES}


def hamming(a: dict, b: dict) -> int:
    return sum(a[x] != b[x] for x in AXES)


def features(g: dict) -> set[str]:
    """Finer axis-value set for Jaccard: type and colour split into their parts."""
    d, b, ratio, law = parse_type(g["type"])
    pol, rule, tex = g["colour"].split("/")
    return {f"lineage={g['lineage']}", f"grid={g['grid']}", f"display={d}", f"body={b}", f"ratio={ratio}", f"law={law}",
            f"polarity={pol}", f"accent={rule}", f"texture={tex}", f"motion={g['motion']}", f"motif={g['motif']}",
            f"component={g['component']}", f"density={g['density']}"}


def jaccard(a: dict, b: dict) -> float:
    fa, fb = features(a), features(b)
    return len(fa & fb) / len(fa | fb)


def value_keys(g: dict) -> list[str]:
    return [f"{a}={g[a]}" for a in AXES]


def pair_keys(g: dict) -> list[str]:
    keys = value_keys(g)
    return [f"{x}|{y}" for x, y in itertools.combinations(keys, 2)]


_B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def _b36(n: int) -> str:
    s = ""
    while True:
        n, r = divmod(n, 36)
        s = _B36[r] + s
        if not n:
            return s


def genome_index(g: dict) -> int:
    idx = 0
    for a in AXES:
        idx = idx * len(VALUES[a]) + VALUES[a].index(g[a])
    return idx


def genome_from_index(idx: int) -> dict | None:
    out = {}
    for a in reversed(AXES):
        idx, r = divmod(idx, len(VALUES[a]))
        out[a] = VALUES[a][r]
    return None if idx else out


SALT_RANGE = 1296  # two base36 digits of palette jitter; NOT counted in the space size


def encode_id(g: dict, page_index: int, salt: int) -> str:
    """genome_id: base36 genome index, page digit, two digits of palette jitter. decode_id reverses it."""
    return f"{_b36(genome_index(g))}-{_B36[page_index]}{_b36(salt % SALT_RANGE).rjust(2, '0')}"


def decode_id(gid) -> tuple[dict, int, int] | None:
    """(genome, page_index, salt) for a genome id, or None when it is not a valid one."""
    if not isinstance(gid, str) or not 5 <= len(gid) <= 40:
        return None
    head, _, tail = gid.strip().lower().partition("-")
    if len(tail) != 3 or not head or any(c not in _B36 for c in head + tail):
        return None
    g = genome_from_index(int(head, 36))
    if g is None or not is_valid(g):
        return None
    return g, _B36.index(tail[0]), int(tail[1:], 36)


def space_factors() -> dict[str, int]:
    """Global value counts per axis (before compatibility pruning), for the docs."""
    return {a: len(VALUES[a]) for a in AXES} | {"unpruned_product": prod(len(VALUES[a]) for a in AXES)}
