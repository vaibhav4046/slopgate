"""Design directions: seven deliberately different, finished design systems.

Each direction is data, not a template: a palette designed in OKLCH and fitted
to WCAG AA, a font pairing with an offline system fallback, a fluid modular
type scale, a 4px spacing scale, radius/border/shadow/motion tokens, a hero
recipe, section-recipe affinities and a little direction-specific CSS.

Why these seven (picked so that two of them never look alike, and none of them
trips Polira's own gate: no overused font, no violet gradient, no glow, no
cream-paper default, no italic-serif hero, no eyebrow chips, no 01/02/03 labels):

  folio      editorial serif on cool paper, oxblood accent      (reads like a long-form magazine)
  grid       Swiss grid, white/black, one signal red             (hard hierarchy, big type, rules)
  graphite   dark neutral, amber accent, display serif           (calm product page, no glow)
  softmono   sage ground, monospace headings, teal accent        (developer-tool warmth)
  bento      tinted tiles of unequal size, terracotta accent     (friendly product page)
  plate      brutalist-lite: ink borders, hard shadows, yellow   (loud but legible)
  atlas      drenched deep green, lime accent, contour art       (committed single-colour brand)
"""
from __future__ import annotations

from .color import contrast, fit_lightness, oklch_to_hex

SERIF = '"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif'
SANS = 'ui-sans-serif,"Helvetica Neue",Helvetica,"Noto Sans",sans-serif'
MONO = 'ui-monospace,SFMono-Regular,Menlo,Consolas,monospace'

FALLBACK = {"serif": SERIF, "sans": SANS, "mono": MONO}

# ---------------------------------------------------------------- the directions
# palette specs are OKLCH (L 0-1, C, hue deg). `tints` are the tile fills used by bento-style sections.

DIRECTIONS: dict[str, dict] = {
    "folio": {
        "label": "Folio", "mood": "editorial, quiet, long-form",
        "fonts": {"display": ("Newsreader", "serif", "wght@400;500;600"),
                  "body": ("Source Sans 3", "sans", "wght@400;500;600")},
        "dark": False,
        "palette": {"bg": (0.985, 0.004, 250), "bg2": (0.955, 0.009, 250), "surface": (1, 0, 0),
                    "ink": (0.22, 0.03, 255), "muted": (0.48, 0.03, 255), "line": (0.86, 0.012, 250),
                    "accent": (0.45, 0.15, 25), "fill": (0.45, 0.15, 25), "soft": (0.90, 0.04, 25),
                    "accent2": (0.50, 0.05, 250), "tints": [(0.955, 0.009, 250), (0.935, 0.02, 25), (0.95, 0.012, 250)]},
        "scale": {"rmin": 1.2, "rmax": 1.25, "bmin": 1.0, "bmax": 1.125},
        "tokens": {"r-card": "2px", "r-btn": "2px", "r-frame": "4px", "bw": "1px", "h-weight": "500",
                   "h-track": "-0.02em", "btn-weight": "600", "wrap": "72rem", "measure": "62ch",
                   "shadow-card": "none", "shadow-frame": "0 1px 0 var(--line), 0 24px 48px -28px rgba(20,28,48,.28)"},
        "motion": {"kind": "editorial rise", "dur": "0.7s", "ease": "cubic-bezier(.16,1,.3,1)", "stagger": "0.08s", "lift": "translate3d(0,-1px,0)",
                   "in": "from{opacity:0;transform:translate3d(0,1rem,0)}to{opacity:1;transform:none}"},
        "hero": ("stack", "split"), "header": "rule", "frame": "plain", "art": "arcs",
        "affinity": {"few_short": ("columns", "rules"), "many_short": ("rules", "columns"), "long": ("rules", "rules")},
        "extra": "",
    },
    "grid": {
        "label": "Grid", "mood": "Swiss, rigorous, high-contrast",
        "fonts": {"display": ("Familjen Grotesk", "sans", "wght@500;600;700"),
                  "body": ("Public Sans", "sans", "wght@400;500;600")},
        "dark": False,
        "palette": {"bg": (0.99, 0, 0), "bg2": (0.955, 0, 0), "surface": (1, 0, 0),
                    "ink": (0.15, 0, 0), "muted": (0.45, 0, 0), "line": (0.15, 0, 0),
                    "accent": (0.52, 0.22, 28), "fill": (0.52, 0.22, 28), "soft": (0.92, 0.05, 28),
                    "accent2": (0.45, 0.17, 245), "tints": [(0.955, 0, 0), (0.92, 0.05, 28), (0.95, 0.03, 245)]},
        "scale": {"rmin": 1.25, "rmax": 1.333, "bmin": 1.0, "bmax": 1.125},
        "tokens": {"r-card": "0", "r-btn": "0", "r-frame": "0", "bw": "1px", "h-weight": "600",
                   "h-track": "-0.03em", "btn-weight": "600", "wrap": "80rem", "measure": "60ch",
                   "shadow-card": "none", "shadow-frame": "none", "rule": "var(--ink)", "rule-w": "2px"},
        "motion": {"kind": "crisp wipe", "dur": "0.45s", "ease": "cubic-bezier(.65,0,.35,1)", "stagger": "0.06s", "lift": "none",
                   "in": "from{clip-path:inset(0 0 100% 0)}to{clip-path:inset(-.5em)}"},
        "hero": ("poster", "stack"), "header": "rule", "frame": "plain", "art": "tiles",
        "affinity": {"few_short": ("columns", "columns"), "many_short": ("index", "columns"), "long": ("rules", "columns")},
        "extra": ".d-grid .hero h1{text-wrap:balance}.d-grid .sec h2{font-size:var(--step-1);text-transform:none}",
    },
    "graphite": {
        "label": "Graphite", "mood": "calm, dark, product-focused",
        "fonts": {"display": ("Instrument Serif", "serif", ""),
                  "body": ("Hanken Grotesk", "sans", "wght@400;500;600")},
        "dark": True,
        "palette": {"bg": (0.17, 0.008, 265), "bg2": (0.205, 0.01, 265), "surface": (0.235, 0.012, 265),
                    "ink": (0.95, 0.006, 265), "muted": (0.72, 0.015, 265), "line": (0.33, 0.015, 265),
                    "accent": (0.82, 0.15, 78), "fill": (0.82, 0.15, 78), "soft": (0.3, 0.04, 78),
                    "accent2": (0.66, 0.15, 28), "tints": [(0.205, 0.01, 265), (0.235, 0.012, 265), (0.26, 0.014, 265)]},
        "scale": {"rmin": 1.2, "rmax": 1.3, "bmin": 1.0, "bmax": 1.125},
        "tokens": {"r-card": "14px", "r-btn": "999px", "r-frame": "14px", "bw": "1px", "h-weight": "400",
                   "h-track": "0", "btn-weight": "600", "wrap": "74rem", "measure": "62ch",
                   "shadow-card": "none", "shadow-frame": "0 0 0 1px var(--line), 0 32px 64px -32px rgba(0,0,0,.6)"},
        "motion": {"kind": "soft focus", "dur": "0.7s", "ease": "cubic-bezier(.16,1,.3,1)", "stagger": "0.09s", "lift": "translate3d(0,-2px,0)",
                   "in": "from{opacity:0;filter:blur(6px);transform:translate3d(0,.5rem,0)}to{opacity:1;filter:none;transform:none}"},
        "hero": ("split", "stack"), "header": "bar", "frame": "chrome", "art": "contours",
        "affinity": {"few_short": ("bento", "columns"), "many_short": ("bento", "index"), "long": ("rules", "rules")},
        "extra": ".d-graphite h1,.d-graphite h2{font-weight:400}.d-graphite .sec h2{font-size:var(--step-3)}",
    },
    "softmono": {
        "label": "Soft Mono", "mood": "technical, friendly, precise",
        "fonts": {"display": ("IBM Plex Mono", "mono", "wght@400;500;600"),
                  "body": ("IBM Plex Sans", "sans", "wght@400;500;600")},
        "dark": False,
        "palette": {"bg": (0.968, 0.012, 165), "bg2": (0.94, 0.02, 165), "surface": (0.99, 0.005, 165),
                    "ink": (0.24, 0.03, 170), "muted": (0.46, 0.04, 170), "line": (0.85, 0.02, 165),
                    "accent": (0.45, 0.11, 170), "fill": (0.45, 0.11, 170), "soft": (0.88, 0.05, 165),
                    "accent2": (0.62, 0.12, 45), "tints": [(0.94, 0.02, 165), (0.925, 0.035, 165), (0.95, 0.025, 200)]},
        "scale": {"rmin": 1.2, "rmax": 1.22, "bmin": 1.0, "bmax": 1.0625},
        "tokens": {"r-card": "8px", "r-btn": "6px", "r-frame": "10px", "bw": "1px", "h-weight": "500",
                   "h-track": "-0.03em", "btn-weight": "500", "wrap": "70rem", "measure": "64ch",
                   "shadow-card": "none", "shadow-frame": "0 20px 40px -28px rgba(20,48,40,.35)"},
        "motion": {"kind": "gentle fade", "dur": "0.5s", "ease": "cubic-bezier(.22,1,.36,1)", "stagger": "0.05s", "lift": "translate3d(0,-1px,0)",
                   "in": "from{opacity:0;transform:translate3d(0,.5rem,0)}to{opacity:1;transform:none}"},
        "hero": ("stack", "split"), "header": "bar", "frame": "chrome", "art": "dots",
        "affinity": {"few_short": ("rules", "bento"), "many_short": ("index", "rules"), "long": ("rules", "rules")},
        "extra": ".d-softmono .sec h2{font-size:var(--step-1)}",
    },
    "bento": {
        "label": "Bento", "mood": "friendly, tiled, tactile",
        "fonts": {"display": ("Bricolage Grotesque", "sans", "wght@500;600;700"),
                  "body": ("Figtree", "sans", "wght@400;500;600")},
        "dark": False,
        "palette": {"bg": (0.965, 0.014, 25), "bg2": (0.94, 0.024, 25), "surface": (0.995, 0.004, 25),
                    "ink": (0.22, 0.02, 30), "muted": (0.46, 0.03, 30), "line": (0.88, 0.02, 25),
                    "accent": (0.5, 0.17, 35), "fill": (0.5, 0.17, 35), "soft": (0.9, 0.06, 35),
                    "accent2": (0.55, 0.1, 150),
                    "tints": [(0.925, 0.05, 150), (0.93, 0.045, 230), (0.935, 0.06, 70), (0.93, 0.05, 350)]},
        "scale": {"rmin": 1.2, "rmax": 1.3, "bmin": 1.0, "bmax": 1.125},
        "tokens": {"r-card": "24px", "r-btn": "999px", "r-frame": "24px", "bw": "0", "h-weight": "600",
                   "h-track": "-0.025em", "btn-weight": "600", "wrap": "72rem", "measure": "58ch",
                   "shadow-card": "0 1px 2px rgba(60,30,20,.06), 0 14px 28px -18px rgba(60,30,20,.22)",
                   "shadow-frame": "0 1px 2px rgba(60,30,20,.08), 0 30px 60px -30px rgba(60,30,20,.35)"},
        "motion": {"kind": "tile pop", "dur": "0.6s", "ease": "cubic-bezier(.16,1,.3,1)", "stagger": "0.06s", "lift": "translate3d(0,-3px,0)",
                   "in": "from{opacity:0;transform:scale(.96)}to{opacity:1;transform:none}"},
        "hero": ("tile", "tile"), "header": "float", "frame": "plain", "art": "blocks",
        "affinity": {"few_short": ("bento", "bento"), "many_short": ("bento", "bento"), "long": ("columns", "rules")},
        "extra": "",
    },
    "plate": {
        "label": "Plate", "mood": "loud, honest, brutalist-lite",
        "fonts": {"display": ("Archivo", "sans", "wght@600;800"),
                  "body": ("Literata", "serif", "wght@400;500;600")},
        "dark": False,
        "palette": {"bg": (0.98, 0, 0), "bg2": (0.93, 0.17, 102), "surface": (1, 0, 0),
                    "ink": (0.14, 0, 0), "muted": (0.42, 0, 0), "line": (0.14, 0, 0),
                    "accent": (0.45, 0.17, 245), "fill": (0.14, 0, 0), "soft": (0.93, 0.17, 102),
                    "accent2": (0.52, 0.2, 28), "tints": [(1, 0, 0), (0.93, 0.17, 102), (0.9, 0.05, 245)]},
        "scale": {"rmin": 1.25, "rmax": 1.333, "bmin": 1.0, "bmax": 1.125},
        "tokens": {"r-card": "0", "r-btn": "0", "r-frame": "0", "bw": "2px", "h-weight": "800",
                   "h-track": "-0.03em", "btn-weight": "700", "wrap": "76rem", "measure": "58ch",
                   "shadow-card": "6px 6px 0 var(--ink)", "shadow-frame": "10px 10px 0 var(--ink)",
                   "rule": "var(--ink)", "rule-w": "2px"},
        "motion": {"kind": "hard slide", "dur": "0.45s", "ease": "cubic-bezier(.25,1,.5,1)", "stagger": "0.05s", "lift": "translate3d(-2px,-2px,0)",
                   "in": "from{opacity:0;transform:translate3d(-1.5rem,0,0)}to{opacity:1;transform:none}"},
        "hero": ("split", "poster"), "header": "rule", "frame": "offset", "art": "plates",
        "affinity": {"few_short": ("bento", "columns"), "many_short": ("bento", "index"), "long": ("rules", "columns")},
        "extra": ".d-plate h1{text-transform:none}.d-plate .btn{border:2px solid var(--ink);box-shadow:3px 3px 0 var(--ink)}.d-plate .btn:hover{box-shadow:5px 5px 0 var(--ink)}.d-plate .btn:active{box-shadow:0 0 0 var(--ink)}",
    },
    "atlas": {
        "label": "Atlas", "mood": "committed, deep green, cartographic",
        "fonts": {"display": ("Young Serif", "serif", ""),
                  "body": ("Albert Sans", "sans", "wght@400;500;600")},
        "dark": True,
        "palette": {"bg": (0.27, 0.055, 160), "bg2": (0.23, 0.05, 160), "surface": (0.31, 0.06, 160),
                    "ink": (0.96, 0.012, 150), "muted": (0.8, 0.04, 155), "line": (0.42, 0.06, 160),
                    "accent": (0.88, 0.19, 125), "fill": (0.88, 0.19, 125), "soft": (0.36, 0.08, 150),
                    "accent2": (0.78, 0.1, 60), "tints": [(0.23, 0.05, 160), (0.31, 0.06, 160), (0.34, 0.07, 155)]},
        "scale": {"rmin": 1.2, "rmax": 1.333, "bmin": 1.0, "bmax": 1.125},
        "tokens": {"r-card": "6px", "r-btn": "6px", "r-frame": "8px", "bw": "1px", "h-weight": "400",
                   "h-track": "0", "btn-weight": "600", "wrap": "74rem", "measure": "60ch",
                   "shadow-card": "none", "shadow-frame": "0 0 0 1px var(--line), 0 30px 60px -30px rgba(0,0,0,.55)"},
        "motion": {"kind": "slow lens", "dur": "0.7s", "ease": "cubic-bezier(.16,1,.3,1)", "stagger": "0.08s", "lift": "scale(1.015)",
                   "in": "from{opacity:0;transform:scale(1.04)}to{opacity:1;transform:none}"},
        "hero": ("poster", "split"), "header": "bar", "frame": "plain", "art": "topo",
        "affinity": {"few_short": ("columns", "rules"), "many_short": ("rules", "index"), "long": ("rules", "columns")},
        "extra": ".d-atlas h1,.d-atlas h2{font-weight:400}",
    },
}

# paper grain behind the content (a quiet texture: white noise on the dark grounds, black on the light ones)
for _k, _g in {"folio": ".05", "graphite": ".07", "softmono": ".04", "atlas": ".07"}.items():
    DIRECTIONS[_k]["tokens"]["grain"] = _g

KEYS = tuple(DIRECTIONS)


# ---------------------------------------------------------------- palette (fitted to WCAG AA)

def _shift(spec, delta: float):
    if isinstance(spec, list):
        return [_shift(s, delta) for s in spec]
    return (spec[0], spec[1], (spec[2] + delta) % 360)


def resolve_style(key: str, art_seed: int, params: dict | None = None) -> dict:
    """The per-build look: palette hue and type pair. Defaults vary with the seed so two sites differ (hue within
    +-18 degrees of the direction's own accent, kept out of the violet band); `params` (a previous build's
    style_params) pins them so a user can carry one look across sites."""
    params, d = params or {}, DIRECTIONS[key]
    hue = params.get("hue")
    if isinstance(hue, bool) or not isinstance(hue, (int, float)) or not 0 <= hue < 360:
        base = d["palette"]["accent"][2]
        jitter = (art_seed * 7919) % 37 - 18
        hue = (base + jitter) % 360
        if 262 <= hue <= 300:
            hue = (base - abs(jitter)) % 360
    tp = params.get("type_pair") if isinstance(params.get("type_pair"), dict) else {}
    fonts = dict(d["fonts"])
    for role in ("display", "body"):
        spec = _FONT_SPECS[role].get(tp.get(role))
        if spec:
            fonts[role] = spec
    return {"hue": round(hue), "fonts": fonts}


def build_palette(key: str, hue: float | None = None) -> dict[str, str]:
    """Resolve the OKLCH spec to hex and fit every text colour to AA on every background it is used on.
    `hue` (degrees) rotates the whole palette so that the accent sits at that hue."""
    d = DIRECTIONS[key]
    p, dark = d["palette"], d["dark"]
    if hue is not None:
        delta = hue - p["accent"][2]
        p = {k: _shift(v, delta) for k, v in p.items()}
    hx = {k: oklch_to_hex(*p[k]) for k in ("bg", "bg2", "surface", "line", "soft", "accent2")}
    tints = [oklch_to_hex(*t) for t in p["tints"]]
    grounds = [hx["bg"], hx["bg2"], hx["surface"], hx["soft"], *tints]
    ink = fit_lightness(p["ink"], grounds, 7.0, lighten=dark)
    muted = fit_lightness(p["muted"], grounds, 4.6, lighten=dark)
    accent = fit_lightness(p["accent"], grounds, 4.6, lighten=dark)
    fill = oklch_to_hex(*p["fill"])
    # label colour on the accent fill: whichever of near-black / white reads better, then fitted
    dark_label, light_label = oklch_to_hex(0.18, 0.02, p["fill"][2]), "#ffffff"
    on_accent = dark_label if contrast(dark_label, fill) >= contrast(light_label, fill) else light_label
    if contrast(on_accent, fill) < 4.6:
        fill = fit_lightness(p["fill"], [on_accent], 4.6, lighten=not (on_accent == light_label))
    hover_spec = (p["accent"][0] + (0.08 if dark else -0.08), p["accent"][1], p["accent"][2])
    link_hover = fit_lightness(hover_spec, grounds, 4.6, lighten=dark)
    # the hover fill must keep its label readable too
    fill_hover_spec = (p["fill"][0] + (-0.06 if not dark else 0.05), p["fill"][1], p["fill"][2])
    fill_hover = oklch_to_hex(*fill_hover_spec)
    if contrast(on_accent, fill_hover) < 4.5:
        fill_hover = fill
    return {"bg": hx["bg"], "bg2": hx["bg2"], "surface": hx["surface"], "ink": ink, "muted": muted,
            "line": hx["line"], "accent": accent, "fill": fill, "fill_hover": fill_hover, "on_accent": on_accent,
            "soft": hx["soft"], "accent2": hx["accent2"], "link_hover": link_hover,
            "tint1": tints[0], "tint2": tints[1], "tint3": tints[2], "tint4": tints[3 % len(tints)]}


def contrast_pairs(key: str, hue: float | None = None) -> list[tuple[str, str, str, float]]:
    """Every (label, foreground, background, minimum ratio) the direction's CSS actually uses."""
    c = build_palette(key, hue)
    grounds = ["bg", "bg2", "surface", "soft", "tint1", "tint2", "tint3", "tint4"]
    pairs = [(f"{fg} on {bg}", c[fg], c[bg], mn) for fg, mn in (("ink", 7.0), ("muted", 4.5), ("accent", 4.5),
                                                                ("link_hover", 4.5)) for bg in grounds]
    pairs += [("on_accent on fill", c["on_accent"], c["fill"], 4.5),
              ("on_accent on fill_hover", c["on_accent"], c["fill_hover"], 4.5)]
    return pairs


# ---------------------------------------------------------------- type scale (fluid clamp)

_VW_MIN, _VW_MAX = 20.0, 90.0  # rem: 320px .. 1440px


def fluid(a: float, b: float) -> str:
    slope = (b - a) / (_VW_MAX - _VW_MIN)
    return f"clamp({a:.4f}rem,{a - slope * _VW_MIN:.4f}rem + {slope * 100:.4f}vw,{b:.4f}rem)"


def type_scale(key: str) -> dict[int, str]:
    s = DIRECTIONS[key]["scale"]
    return {n: fluid(s["bmin"] * s["rmin"] ** n, s["bmax"] * s["rmax"] ** n) for n in range(-1, 7)}


def font_stack(spec: tuple[str, str, str]) -> str:
    return f'"{spec[0]}",{FALLBACK[spec[1]]}'


def google_fonts_url(key: str, style: dict | None = None) -> str:
    fams = []
    fonts = (style or {}).get("fonts") or DIRECTIONS[key]["fonts"]
    for role in ("display", "body"):
        name, _, axes = fonts[role]
        fams.append("family=" + name.replace(" ", "+") + (":" + axes if axes else ""))
    return "https://fonts.googleapis.com/css2?" + "&".join(dict.fromkeys(fams)) + "&display=swap"


_FONT_SPECS = {role: {d["fonts"][role][0]: d["fonts"][role] for d in DIRECTIONS.values()}
               for role in ("display", "body")}

SPACING = {1: "0.25rem", 2: "0.5rem", 3: "0.75rem", 4: "1rem", 5: "1.5rem", 6: "2rem", 7: "3rem", 8: "4rem",
           9: "6rem", 10: "8rem"}  # 4/8 base: 4 8 12 16 24 32 48 64 96 128 px


def tokens_css(key: str, style: dict | None = None) -> str:
    d = DIRECTIONS[key]
    style = style or {}
    c = build_palette(key, style.get("hue"))
    fonts = style.get("fonts") or d["fonts"]
    v = {f"--{k.replace('_', '-')}": val for k, val in c.items()}
    v["--link"] = v["--focus"] = c["accent"]
    v["--f-display"], v["--f-body"] = font_stack(fonts["display"]), font_stack(fonts["body"])
    v["--wash"], v["--ring"] = c["tint1"], c["accent"]  # plain fallbacks; css.BASE upgrades both with color-mix()
    for n, val in type_scale(key).items():
        v[f"--step-{n}"] = val
    for n, val in SPACING.items():
        v[f"--s-{n}"] = val
    v["--rule"], v["--rule-w"] = "var(--line)", "1px"
    for k, val in d["tokens"].items():
        v[f"--{k}"] = val
    for k, val in d["motion"].items():
        if k not in ("in", "kind"):
            v[f"--m-{k}"] = val
    v["--gutter"] = "clamp(1rem,0.4rem + 3vw,2.5rem)"
    return ":root{" + ";".join(f"{k}:{val}" for k, val in v.items()) + ";color-scheme:" + \
        ("dark" if d["dark"] else "light") + "}"


def describe(key: str) -> dict:
    d = DIRECTIONS[key]
    return {"key": key, "label": d["label"], "mood": d["mood"],
            "fonts": {"display": d["fonts"]["display"][0], "body": d["fonts"]["body"][0]}}
