"""Style canon: the hard anchors a named style keeps in every brief, whatever the sampler explores.

Blind judging showed what happens without it: neon came out peach, art deco came out light, swiss came out dark,
because the genome mixed in other styles' fonts, motifs and grounds. A canon pins, per lineage:
  pol      the grounds allowed (light, dark, drenched); drench "light" keeps a drenched ground bright;
  ground   optional OKLCH ground variants (base, L range, C range, hue range) replacing the style's own;
  acc      optional accent hue ranges replacing the style's own (acc2 likewise);
  tex      optional textures allowed;
  display  optional font class the display face must have ("mono", "serif");
  no_display  display faces that are too hard to read for a headline in this style;
  grids    optional grid topologies allowed (always inside SAFE_GRIDS);
  glow     True when glowing type and neon accents are the style (never banned there);
  allow    check_site rules the style's canon breaks on purpose (a poster-scale headline is the style);
  must     what the first screen must show, in words the agent reads;
  hero     (what the one large signature hero piece is, its finished CSS); the second round of judging went to
           pages with one big style-defining piece (a sunburst, glowing chrome type, a poster numeral). The third
           round lost every page whose art sat behind the text, so hero art always sits beside or below the text block;
  components  optional button treatments allowed (playful kids keeps to rounded ones);
  art      an SVG kind from motifs.py that replaces the genome motif as the hero art, or "" for no art.
Exploration (the Thompson draws and EXPLORE_FLOOR) only varies values inside these sets. Every lineage also keeps
its own fonts and its own motif: other styles' fonts and art (the old "twists") are never mixed in.
"""
from __future__ import annotations

D, L = "dark", "light"

# Grid topologies Haiku-class agents build reliably. Dropped after judging: sidebar-rail (text overflow, headline
# collisions), horizontal-rail (core content cut off), index-table (hero as a table), zine-collage, offset-stack and
# hud-panels (overlaps), kinetic-grid (square tiles clip text).
SAFE_GRIDS = ("asymmetric-bento", "swiss-12", "poster-split", "editorial-columns", "full-bleed-band",
              "stacked-marquee", "broadsheet", "masonry-columns", "diagonal-bands")
NEON_TEX = ("none", "scanlines", "fine-grid")
CALM_TEX = ("none", "grain")

# Finished hero CSS, in the brief's own tokens.
# Art in its own row under the text block: never a backdrop behind the words (round 3 judging).
ART_BELOW = (".hero .art{display:block;inline-size:min(100%,56rem);block-size:auto;max-block-size:22rem;"
             "margin:var(--s-5) auto 0}")
GLOW = (".hero h1{font-size:clamp(3.5rem,1rem + 8vw,8rem);line-height:.95;color:var(--heading);text-shadow:0 0 .04em #fff,"
        "0 0 .14em var(--accent),0 0 .4em var(--accent),0 0 .8em var(--accent2)}")
BAND = (".band{display:flex;flex-wrap:wrap;gap:.5rem 2rem;padding:.75rem var(--s-5);border-block:2px solid var(--accent);"
        "font-family:var(--font-display);text-transform:uppercase;letter-spacing:.08em;color:var(--accent)}")
CHROME = (".hero h1{font-size:clamp(3rem,1rem + 7vw,7.5rem);color:var(--heading);text-shadow:0 1px 0 #fff,"
          "0 2px 0 var(--surface),0 4px 0 var(--muted),0 0 .35em var(--accent2)}")
# Neon: chrome-and-glow headline, glowing buttons, a ticker tape of real facts (still under reduced motion).
NEON_H1 = (".hero h1{font-size:clamp(3.5rem,1rem + 8vw,8rem);line-height:.95;color:var(--heading);text-shadow:0 1px 0 #fff,"
           "0 3px 0 var(--muted),0 0 .14em var(--accent),0 0 .4em var(--accent),0 0 .8em var(--accent2)}"
           ".btn{box-shadow:0 0 .5em var(--accent),0 0 1.2em var(--accent)}")
TICKER = (".band{overflow:hidden;white-space:nowrap;padding:.75rem 0;border-block:2px solid var(--accent);"
          "font-family:var(--font-display);text-transform:uppercase;letter-spacing:.08em;color:var(--accent)}"
          ".band>span{display:inline-block;padding-inline-end:3rem;animation:tick 40s linear infinite}"
          "@keyframes tick{to{transform:translate3d(-100%,0,0)}}"
          "@media (prefers-reduced-motion:reduce){.band>span{animation:none}}")
CHAMFER = (".panel{clip-path:polygon(0 0,calc(100% - 1.5rem) 0,100% 1.5rem,100% 100%,1.5rem 100%,0 calc(100% - 1.5rem));"
           "border:1px solid var(--accent);padding:var(--s-5)}")
DECO = (ART_BELOW + ".hero{text-align:center;padding-block:clamp(5rem,10vw,9rem)}.hero h1{text-transform:uppercase;"
        "letter-spacing:.12em;color:var(--accent);font-size:clamp(3.5rem,1rem + 7vw,7rem);font-weight:700;"
        "margin-inline:auto}.hero p{margin-inline:auto}.arch{max-inline-size:56rem;margin-inline:auto;padding:4rem 2rem 2rem;"
        "border:2px solid var(--accent);border-block-end:0;border-radius:50% 50% 0 0/10rem 10rem 0 0}")
PIXEL_H1 = (".hero h1{font-family:var(--font-display);font-size:clamp(2.5rem,1rem + 5vw,5rem);line-height:1.1;"
            "text-shadow:4px 4px 0 var(--accent2)}")
SERIF_H1 = ".hero h1{font-size:clamp(3.5rem,1rem + 7vw,7rem);line-height:1;font-weight:600}"
CHUNKY = (".btn{padding:1rem 2rem;font-size:var(--step-1);font-weight:800;box-shadow:0 6px 0 var(--accent2)}"
          "nav a{font-size:var(--step-0)}")
# The headline spans every column: a narrow grid cell capped the clamp and kept the swiss poster small.
POSTER = (".hero h1{grid-column:1/-1;max-inline-size:none;font-size:clamp(5rem,2rem + 13vw,15rem);line-height:.85;"
          "letter-spacing:-.045em;margin:0}.hero h1 .num{display:block;color:var(--fill)}")
SLAB = (".hero{overflow:clip}.hero h1{grid-column:1/-1;max-inline-size:none;font-size:clamp(5rem,1rem + 15vw,17rem);"
        "line-height:.82;text-transform:uppercase;letter-spacing:-.04em;margin-inline-start:-.05em}"
        ".rule{border:0;border-block-start:6px solid var(--ink);margin:0}")
# Terminal output wraps inside its panel: a clipped line lost in judging.
TERM = "pre{white-space:pre-wrap;overflow-wrap:anywhere;max-inline-size:100%}pre code{white-space:inherit}"
ROUNDED = ".hero .art{border-radius:2rem}.btn{border-radius:999px}" + CHUNKY
BIG_ART = ".hero .art{min-block-size:min(28rem,60svh);inline-size:100%;block-size:100%}"

CANON: dict[str, dict] = {
    "neon": dict(pol=(D,), acc=[(335, 360), (185, 205)], tex=NEON_TEX, glow=True, allow=("hero-size",),
                 no_display=("Monoton",),
                 must="a near-black ground, the display words in a tube font with a text-shadow glow, magenta or cyan "
                      "neon accents, a horizon line or perspective grid",
                 hero=("the product name huge in chrome-and-glow display type on the plain dark ground, glowing buttons; "
                       "the horizon art in its own row under the text block, never behind it; then a .band ticker tape "
                       "(a span of real facts: dates, place, what it is, written twice)", NEON_H1 + ART_BELOW + TICKER)),
    "vaporwave": dict(pol=(D,), ground=[(D, (.2, .26), (.08, .12), (295, 320))], acc=[(330, 355)],
                      acc2=[(190, 205), (55, 75)], tex=NEON_TEX, glow=True, allow=("hero-size",), no_display=("Monoton",),
                      must="a deep purple ground, a pink or magenta accent, the striped sunset sun over a perspective "
                           "grid floor",
                      hero=("the name set wide with the glow on the plain purple ground; the striped-sun art large in "
                            "its own cell beside the text block or its own row under it, never behind the words; then a "
                            ".band of real facts",
                            ART_BELOW + GLOW.replace("line-height:.95", "line-height:.95;letter-spacing:.06em") + BAND)),
    "cyberpunk": dict(pol=(D,), acc=[(190, 205), (330, 355)], acc2=[(330, 355), (190, 205)], tex=NEON_TEX, glow=True,
                      allow=("hero-size",), no_display=("Major Mono Display",),
                      must="a black-blue ground, neon cyan and magenta, chamfered HUD panels and corner brackets",
                      hero=("the headline large in neon display type with the glow, on a fine grid, beside one big "
                            "chamfered .panel holding a terminal readout of the product's real lines", GLOW + CHAMFER + TERM)),
    "y2k": dict(pol=(L, D), glow=True, allow=("hero-size",),
                must="glossy chrome objects, gel pill controls and sparkle stars on flat reading surfaces",
                hero=("the chrome art large beside the headline; the headline with the chrome shadow below", CHROME + BIG_ART)),
    "art-deco": dict(pol=(D,), allow=("hero-size",), ground=[(D, (.12, .16), (.005, .02), (60, 90))], acc=[(78, 92)], acc2=[(78, 92)],
                     tex=("none", "grain"),
                     must="a black ground, gold rules and ornaments, a sunburst and stepped arches, tall geometric "
                          "capitals",
                     hero=("all centred: a div.arch (arch frame) holding the name in bold spaced gold capitals, one "
                           "line of real fact and the action; the sunburst art in its own row below, never behind the words",
                           DECO)),
    "brutalist": dict(pol=(L,), tex=("none", "fine-grid"), allow=("hero-size",), art="",
                      grids=("stacked-marquee", "swiss-12", "full-bleed-band", "broadsheet", "asymmetric-bento"),
                      must="a white or acid-yellow ground, giant heavy type that bleeds off the edge, a raw visible "
                           "grid with thick ink rules, hard offset shadows, no decorative shapes",
                      hero=("the name as giant capitals spanning every column and bleeding off the right edge, an "
                            "hr.rule (6px ink) above and below, the facts in a ruled block under it; no shapes or art",
                            SLAB)),
    "swiss": dict(pol=(L,), acc=[(25, 32)], acc2=[(25, 32)], tex=("none", "fine-grid"), allow=("hero-size",),
                  grids=("swiss-12", "stacked-marquee", "editorial-columns", "asymmetric-bento"),
                  must="a white or paper ground, a huge flush-left grotesk headline, one red accent, a strict "
                       "12-column grid",
                  hero=("a poster: the name set huge flush-left across the full width of the grid (the h1 spans every "
                        "column), its number or last word in a span.num in red on its own line; the facts in ruled "
                        "columns under it", POSTER)),
    "terminal": dict(pol=(D,), display="mono", tex=NEON_TEX, glow=True,
                     must="a near-black ground, monospace everywhere including the headline, a prompt with the "
                          "product's real command and a block cursor",
                     hero=("a terminal session panel beside the mono headline: the prompt, the real install command "
                           "shown whole, then its output; every line wraps inside the panel (white-space:pre-wrap), "
                           "never clipped, truncated or ellipsed", TERM)),
    "dark-academia": dict(pol=(D,), display="serif", tex=("none", "grain"), acc=[(18, 30)], acc2=[(75, 90)],
                          allow=("hero-size",),
                          art="window",
                          must="a deep brown ground, garamond-style serif type, brass or oxblood accents, an engraved "
                               "ornament",
                          hero=("a large serif headline in the ink colour with an oxblood rule under it; the candlelit "
                                "window art large in its own cell beside it", BIG_ART + SERIF_H1)),
    "pixel": dict(must="a pixel display font, flat colour, hard 4px shadows and 8-bit sprites", allow=("hero-size",),
                  hero=("the headline in the pixel display font with a hard 4px shadow, the pixel art beside it; a grid "
                        "of product cards (sprite, name, price) starts in the first screen", BIG_ART + PIXEL_H1)),
    "retro-hifi": dict(grids=("asymmetric-bento", "poster-split", "full-bleed-band", "swiss-12"),
                       must="a deck faceplate: the cassette or VU meter and the real transport controls (play, pause, "
                            "time) fully visible in the first screen",
                       hero=("the deck is the hero: the cassette art large with the transport controls (play, pause, "
                             "stop, time) directly under it, all inside the first screen", BIG_ART)),
    "botanical": dict(must="botanical line art of leaves and stems and a green-led palette",
                      hero=("the botanical art large in its own cell beside the headline", BIG_ART)),
    "playful-kids": dict(pol=(L, "drenched"), drench=L, tex=("none",),
                         components=("soft-block", "tactile-switch", "gel-capsule"),
                         must="a bright ground, bold rounded type, rounded bouncy colourful illustration in two or three "
                              "saturated colours, pill buttons; no hard ink borders, no square boxes",
                         hero=("a full hero: the big rounded headline, chunky colourful pill buttons, the shapes art "
                               "large and rounded beside it, and cards of what children do (activity, ages, when) right "
                               "under it", BIG_ART + ROUNDED)),
    "scandinavian": dict(pol=(L,), tex=CALM_TEX, art="",
                         must="calm light grounds and few colours, but a hero with real content: headline, a sentence, "
                              "the main action and the core thing",
                         hero=("no ornament: one real photo beside the headline, or none; no circles, no graph paper", "")),
    "calm-medical": dict(pol=(L,), tex=CALM_TEX, art="",
                         hero=("no ornament: one real photo beside the headline, or none; no circles, no graph paper", "")),
}
DEFAULT_HERO = ("the SVG art large in its own grid cell (at least 40% of the hero width) beside the headline", BIG_ART)


def canon(lineage: str) -> dict:
    return CANON.get(lineage, {})


def glow_ok(lineage: str) -> bool:
    return bool(canon(lineage).get("glow"))


def allowed_rules(lineage: str) -> set[str]:
    """check_site rules this style breaks on purpose: glow for glowing styles, hero-size for poster headlines."""
    cn = canon(lineage)
    return set(cn.get("allow", ())) | ({"glow-shadow"} if cn.get("glow") else set())


def hero(lineage: str) -> tuple[str, str]:
    return canon(lineage).get("hero") or DEFAULT_HERO


def is_muddy(L_: float, C: float) -> bool:
    """A ground judges read as dirty: mid lightness with little colour (grey-brown, mid grey)."""
    return 0.3 <= L_ <= 0.75 and C < 0.06
