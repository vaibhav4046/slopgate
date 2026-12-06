"""Lint rules, part two: modern web platform with fallbacks, CSS-only motion craft, and visual-perception rules.

Same contract as lint.py (return None = does not apply, [] = pass, [evidence...] = fail). Every `fix` is meant to be
pasted as is: a property and value, or a snippet, never advice. Sources are public guidance only (MDN, web.dev,
WCAG 2.2, the Laws of UX collection, Nielsen Norman Group articles, the original psychology papers); the rules are
the author's distillation, no model was trained on any of it. Perception rules are estimates from declared CSS:
there is no layout engine here, so "one dominant element" and "left edges" are proxied by declared sizes and widths.
"""
from __future__ import annotations

import re

from .color import hue_of, parse_color
from .lint import (RULES, Doc, Node, _blocks, _decl_list, _descendants, _prose_nodes, _short, _split_top, _target_height,
                   _walk_blocks, rule)

_OWN = r"[^{}]*"


def _css(d: Doc) -> str | None:
    return d.css_raw if d.css_raw.strip() else None


def _px(d: Doc, n: Node, prop: str) -> float | None:
    raw = d.get(n, prop, inherit=False)
    ln = d.length(raw, d.font_px(n)) if raw else None
    return ln[1] if ln else None


def _sections(d: Doc) -> list[Node]:
    return [n for n in d.find("section") if not d.hidden(n)]


def _hero(d: Doc) -> Node | None:
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    if not h1:
        return None
    for a in h1[0].ancestors():
        if a.tag == "section":
            return a
    return h1[0].parent if h1[0].parent is not None and h1[0].parent.tag != "#root" else None


def _is_action(d: Doc, n: Node) -> bool:
    if n.tag == "button":
        return True
    if n.tag != "a" or not n.attrs.get("href", "").strip() or n.attrs["href"].startswith("#") or n.is_inside("nav", "header", "footer"):
        return False
    return any(re.search(r"btn|button|cta", c, re.I) for c in n.classes) or any(k.startswith("padding") for k in d.declared(n))


def _actions(d: Doc, root: Node | None = None) -> list[Node]:
    return [n for n in (_descendants(root) if root is not None else d.nodes) if not d.hidden(n) and _is_action(d, n)]


# ================================================================ modern platform, with fallbacks

def _walk(css: str):
    """(at-rule chain, selector-or-at-prelude, body) for every style rule and leaf at-rule."""
    return _walk_blocks(css, ())


def _in_supports(chain) -> bool:
    return any(c.lower().startswith("@supports") for c in chain)


@rule("fallback-supports", 4, "A modern-only feature (scroll-driven animation, view transitions, @starting-style, subgrid, :has()) is not behind @supports.",
      "Wrap it: `@supports (animation-timeline: view()) { ... }` (use `@supports selector(:has(a))` for :has, `@supports (grid-template-rows: subgrid)` for subgrid, "
      "`@supports (view-transition-name: none)` for view transitions) and keep the plain static rule outside the block.",
      "MDN: @supports / feature queries; web.dev progressive enhancement")
def _fb_supports(d: Doc):
    css = _css(d)
    if not css:
        return None
    used, ev = False, []
    for chain, sel, body in _walk(css):
        text = (sel or "") + "{" + (body or "")
        feat = (":has(" in (sel or "") and not (sel or "").startswith("@")) or "animation-timeline" in text or "subgrid" in text \
            or (sel or "").startswith("@view-transition") or "view-transition-name" in text \
            or any(c.lower().startswith("@starting-style") for c in chain)
        if feat:
            used = True
            if not _in_supports(chain):
                ev.append(_short(sel or "", 50))
    return ev[:4] if used else None


@rule("fallback-color", 3, "color-mix() or light-dark() is used with no plain colour declared before it.",
      "Declare the plain colour first, then the modern one: `background: #f4f1ea; background: color-mix(in oklch, var(--accent) 12%, var(--bg));` "
      "(for custom properties, define the plain value on :root and override it inside `@supports (color: color-mix(in oklch, red, blue)) { :root { ... } }`).",
      "MDN: color-mix(), light-dark(); CSS Color Level 5")
def _fb_color(d: Doc):
    css = _css(d)
    if not css:
        return None
    used, ev = False, []
    for chain, sel, body in _walk(css):
        if sel is None or sel.startswith("@"):
            continue
        seen: set[str] = set()
        for prop, val, _ in _decl_list(body):
            if re.search(r"color-mix\(|light-dark\(", val):
                used = True
                if prop not in seen and not _in_supports(chain):
                    ev.append(f"{_short(sel, 30)} {prop}")
            seen.add(prop)
    return ev[:4] if used else None


@rule("fallback-container", 3, "A @container rule has no plain base rule for the same selector.",
      "Give the selector a normal rule outside @container and let @container only enlarge it: "
      "`.card p { font-size: 1rem; } @container (min-width: 26rem) { .card p { font-size: 1.25rem; } }` and set `container-type: inline-size` on the card's parent.",
      "MDN: CSS container queries; web.dev container queries")
def _fb_container(d: Doc):
    css = _css(d)
    if not css:
        return None
    base, inside = set(), []
    for chain, sel, body in _walk(css):
        if sel is None or sel.startswith("@"):
            continue
        names = [re.sub(r"\s+", " ", s.strip()) for s in _split_top(sel, ",")]
        if any(c.lower().startswith("@container") for c in chain):
            inside += names
        else:
            base.update(names)
    if not inside:
        return None
    return [s for s in inside if s not in base][:4]


@rule("logical-props", 2, "Physical left/right spacing (margin-left, padding-right, border-left...) instead of logical properties.",
      "Replace margin-left/right with margin-inline-start/end, padding-left/right with padding-inline-start/end, border-left/right with "
      "border-inline-start/end (or use the shorthand `margin-inline`, `padding-inline`), and text-align:left with text-align:start.",
      "MDN: CSS logical properties; W3C CSS Logical Properties Level 1")
def _logical(d: Doc):
    css = _css(d)
    if not css:
        return None
    ev = []
    for chain, sel, body in _walk(css):
        if sel and not sel.startswith("@"):
            for m in re.finditer(r"(?:^|[;{\s])((?:margin|padding|border)-(?:left|right)[\w-]*|text-align)\s*:\s*([^;]*)", body):
                if m.group(1) == "text-align" and m.group(2).strip().lower() not in ("left", "right"):
                    continue
                ev.append(f"{_short(sel, 28)} {m.group(1)}")
    return ev[:5]


@rule("text-wrap-pretty", 1, "Body paragraphs are not set with text-wrap: pretty (orphans and ragged last lines).",
      "Add `p, li { text-wrap: pretty; }` (headings keep `text-wrap: balance`).", "MDN: text-wrap; Chrome for Developers: text-wrap: pretty")
def _pretty(d: Doc):
    if not _css(d) or not d.find("p"):
        return None
    ok = any(r.decls.get("text-wrap", ("",))[0].strip() == "pretty" for r in d.rules)
    return [] if ok else ["no text-wrap: pretty"]


@rule("content-visibility", 2, "A very long page (12+ sections) renders every section up front.",
      "Add `main > section { content-visibility: auto; contain-intrinsic-size: auto 28rem; }` so off-screen sections are skipped until needed.",
      "web.dev: content-visibility")
def _cv(d: Doc):
    # Below ~12 sections the saving is small, and skipped sections stay blank in full-page screenshots and previews.
    if not _css(d) or len(_sections(d)) < 12:
        return None
    ok = any(r.decls.get("content-visibility", ("",))[0].strip() == "auto" for r in d.rules)
    return [] if ok else [f"{len(_sections(d))} sections, none with content-visibility: auto"]


@rule("contrast-forced-colors", 2, "No support for high-contrast preferences (prefers-contrast, forced-colors).",
      "Add `@media (prefers-contrast: more) { :root { --line: currentColor; } a { text-decoration-thickness: .14em; } } "
      "@media (forced-colors: active) { .btn { border: 2px solid ButtonText; } }` (replace .btn with your button class).",
      "WCAG 1.4.11 / 1.4.6; MDN: prefers-contrast, forced-colors")
def _hc(d: Doc):
    css = _css(d)
    if not css:
        return None
    miss = [m for m, rx in (("prefers-contrast", r"@media" + _OWN + "prefers-contrast"), ("forced-colors", r"@media" + _OWN + "forced-colors"))
            if not re.search(rx, css)]
    return [f"no @media ({m})" for m in miss]


# ================================================================ motion craft

def _times(val: str) -> list[float]:
    return [float(a) * (1000 if u == "s" else 1) for a, u in re.findall(r"(?<![\w.-])(\d*\.?\d+)(ms|s)\b", val)]


@rule("motion-duration", 3, "Transitions or animations outside 150-700 ms.",
      "Set every transition/animation duration between 150ms and 700ms, e.g. `transition: transform 200ms cubic-bezier(.16,1,.3,1);` "
      "(ambient loops with `infinite` and scroll-driven animations are exempt).",
      "NN/g animation duration guidance (about 100-500 ms for UI, widened to 700 ms for long ease-out entrances); Material motion")
def _dur(d: Doc):
    seen, ev = 0, []
    for r in d.rules:
        for prop in ("transition", "animation", "transition-duration", "animation-duration"):
            if prop not in r.decls:
                continue
            val = d.resolve(d.top, r.decls[prop][0])
            if "infinite" in val or "timeline" in val:
                continue
            for part in _split_top(val, ","):
                t = _times(part)
                if not t:
                    continue
                seen += 1
                if not 150 <= t[0] <= 700:
                    ev.append(f"{_short(r.selector, 26)} {prop}: {t[0]:g}ms")
    return ev[:4] if seen else None


@rule("keyframes-compositor", 3, "@keyframes animate properties that cost layout or paint (not transform, opacity, clip-path, filter).",
      "Rewrite the keyframes to change only `transform` (translate3d/scale), `opacity`, `clip-path` or `filter`; replace top/left/width/height/margin/color/box-shadow steps with transform.",
      "web.dev: high-performance CSS animations; Impeccable layout-transition")
def _kf(d: Doc):
    if not d.keyframes:
        return None
    ok = ("transform", "opacity", "clip-path", "filter", "translate", "scale", "rotate", "stroke-dashoffset", "visibility",
          "animation-timing-function", "offset-distance")
    ev = []
    for name, body in d.keyframes.items():
        for _, inner in _blocks(body):
            for prop in re.findall(r"(?:^|;)\s*([a-z-]+)\s*:", inner or ""):
                if prop not in ok:
                    ev.append(f"@keyframes {name}: {prop}")
    return sorted(set(ev))[:4]


@rule("hero-stagger", 2, "The hero appears all at once: no staggered entrance.",
      "Give each hero child its own step, `style=\"--i:0\"`, `style=\"--i:1\"`... and add `.rv { animation: rise 600ms cubic-bezier(.16,1,.3,1) both; "
      "animation-delay: calc(var(--i, 0) * 70ms); } @keyframes rise { from { opacity: 0; transform: translate3d(0,1rem,0); } to { opacity: 1; transform: none; } }` "
      "inside `@media (prefers-reduced-motion: no-preference)`.",
      "Material Design: choreography and stagger; Disney, The Illusion of Life (follow-through and overlap)")
def _stagger(d: Doc):
    hero = _hero(d)
    if hero is None or not _css(d):
        return None
    steps = set()
    for n in [hero, *_descendants(hero)]:
        m = re.search(r"--i\s*:\s*(\d+)|animation-delay\s*:\s*([\d.]+m?s)", n.attrs.get("style", ""))
        if m:
            steps.add(m.group(1) or m.group(2))
    return [] if len(steps) >= 2 and "animation-delay" in d.css_raw else ["hero children share one entrance moment"]


@rule("scroll-reveal", 2, "Sections have no scroll-driven reveal.",
      "Add `@media (prefers-reduced-motion: no-preference) { @supports (animation-timeline: view()) { main section > * { animation: rise linear forwards; "
      "animation-timeline: view(); animation-range: entry 0% entry 40%; } } }` with `@keyframes rise { from { transform: translate3d(0,1rem,0); } }`: move only, do not fade, because text that is partly transparent below the fold fails colour contrast checks such as axe. Use `forwards`, not `both`: with `both` every section below the fold is invisible in full-page screenshots, print and link previews.",
      "MDN: CSS scroll-driven animations (animation-timeline: view())")
def _reveal(d: Doc):
    if not _css(d) or len(_sections(d)) < 3:
        return None
    return [] if re.search(r"animation-timeline\s*:\s*(view|scroll)\(", d.css_raw) else ["no animation-timeline: view()"]


@rule("interaction-states", 3, "Buttons lack designed hover, active or focus states.",
      "Add `.btn:hover { transform: translateY(-1px); } .btn:active { transform: translateY(1px) scale(.98); } .btn:focus-visible { outline: 3px solid currentColor; outline-offset: 4px; }` "
      "(replace .btn with your button class).",
      "WCAG 2.4.7; Nielsen heuristic 1 (visibility of system status); Apple HIG feedback")
def _states(d: Doc):
    acts = _actions(d)
    if not acts or not _css(d):
        return None
    cls = {c for n in acts for c in n.classes if re.search(r"btn|button|cta", c, re.I)}
    sels = [r.selector for r in d.rules]
    miss = []
    for state in ("hover", "active", "focus-visible"):
        hit = any(f":{state}" in s and (any("." + c in s for c in cls) or re.search(r"(^|[\s>+~,])button\b", s) or (state == "focus-visible" and s.startswith(":focus-visible")))
                  for s in sels)
        if not hit:
            miss.append(f"no :{state} style on buttons")
    return miss


# ================================================================ visual perception

def _inner_gap(d: Doc, lst: Node) -> float:
    vals = [0.0]
    raw = d.get(lst, "row-gap", inherit=False) or (_split_top(d.get(lst, "gap", inherit=False) or "", " ") or [""])[0]
    ln = d.length(raw, d.font_px(lst)) if raw else None
    vals.append(ln[1] if ln else 0.0)
    for li in lst.children:
        for p in ("padding-top", "padding-bottom", "margin-top", "margin-bottom"):
            vals.append(_px(d, li, p) or 0.0)
    return max(vals)


@rule("gestalt-proximity", 3, "Spacing inside a group is as large as the spacing between groups, so items do not read as grouped.",
      "Make the gap between items smaller than the section padding: item gap `gap: 1.5rem` (24px) inside, section `padding-block: clamp(4rem, 7vw, 8rem)` between.",
      "Gestalt law of proximity (Wertheimer 1923); NN/g Gestalt principles")
def _prox(d: Doc):
    ev, seen = [], 0
    for s in _sections(d):
        outer = _px(d, s, "padding-top")
        lists = [n for n in _descendants(s) if n.tag in ("ul", "ol")]
        if not lists or outer is None:
            continue
        seen += 1
        inner = max(_inner_gap(d, lst) for lst in lists)
        if inner >= outer:
            ev.append(f"items {inner:.0f}px apart, section padding {outer:.0f}px")
    return ev[:3] if seen else None


@rule("focal-point", 3, "No single dominant element: the h1 is under 2.5x body size, or another text block rivals it.",
      "Set `h1 { font-size: clamp(2.75rem, 1rem + 6vw, 6rem); line-height: 1.05; }` and keep body at `font-size: 1rem`; no other text above 85% of the h1 size.",
      "NN/g visual hierarchy and focal point; Refactoring UI (hierarchy through size)")
def _focal(d: Doc):
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    if not h1:
        return None
    h = d.font_px(h1[0])[1]
    bodies = d.find("body")
    b = d.font_px(bodies[0])[1] if bodies else 16.0  # the page's base text size
    ev = [] if h / b >= 2.5 else [f"h1 is {h / b:.1f}x body"]
    rivals = [n for n in d.text_nodes() if n.tag not in ("h1", "svg") and d.font_px(n)[1] > 0.85 * h and not n.is_inside("h1")]
    return ev + [f"{n.tag} text as large as the h1" for n in rivals[:1]]


def _lh_ratio(d: Doc, n: Node) -> float:
    raw = d.get(n, "line-height")
    px = d.font_px(n)[1]
    if not raw or raw == "normal":
        return 1.2
    if re.fullmatch(r"\d*\.?\d+", raw):
        return float(raw)
    if raw.endswith("%"):
        return float(raw[:-1]) / 100
    ln = d.length(raw, d.font_px(n))
    return ln[1] / px if ln else 1.5


@rule("fluency-leading", 2, "Line-height does not follow type size: large headings too loose, body copy too tight or too loose.",
      "Headings 28px and up: `line-height: 1.1`; body copy: `line-height: 1.6` (keep between 1.45 and 1.8).",
      "Processing fluency (Reber and Schwarz 1999); Bringhurst, Elements of Typographic Style; WCAG 1.4.12")
def _leading(d: Doc):
    heads = [n for n in d.find("h1", "h2", "h3") if not d.hidden(n) and n.full_text()]
    prose = _prose_nodes(d)
    if not heads and not prose:
        return None
    ev = [f"{n.tag} at {_lh_ratio(d, n):.2f}" for n in heads if d.font_px(n)[1] >= 28 and _lh_ratio(d, n) > 1.3]
    ev += [f"{_short(n.text, 20)} at {_lh_ratio(d, n):.2f}" for n in prose if not 1.45 <= _lh_ratio(d, n) <= 1.8][:3]
    return ev[:4]


@rule("measure-range", 3, "Paragraph measure is narrower than 45 characters per line.",
      "Set `p { max-width: 65ch; }` (anything from 45ch to 75ch is comfortable).",
      "Processing fluency; Bringhurst 45-75 characters; Baymard line-length study")
def _measure(d: Doc):
    paras = [n for n in d.find("p", "li", "blockquote") if len(n.full_text()) >= 120 and not d.hidden(n) and d.font_px(n)[1] < 26]
    if not paras:
        return None
    ev = []
    for n in paras:
        raw = d.get(n, "max-width", inherit=False)
        ln = d.length(raw, d.font_px(n)) if raw else None
        if ln and ln[1] / (d.font_px(n)[1] * 0.5) < 45:
            ev.append(f"{_short(n.full_text(), 24)} ~{ln[1] / (d.font_px(n)[1] * 0.5):.0f}ch")
    return ev[:3]


def _chromatic(rgb) -> bool:
    return max(rgb[:3]) - min(rgb[:3]) >= 0.14 * 255


@rule("von-restorff", 3, "More than one accent colour is used for buttons, so no single action stands out.",
      "Use one chromatic fill for the primary action (`background: var(--accent)`) and make every other button ghost (`background: transparent; border: 1px solid currentColor`).",
      "Von Restorff isolation effect (1933); Laws of UX")
def _restorff(d: Doc):
    acts = _actions(d)
    if not acts:
        return None
    fills = set()
    for n in acts:
        c = parse_color(d.get(n, "background-color", inherit=False) or "")
        if c and c[3] > 0.5 and _chromatic(c):
            fills.add("#%02x%02x%02x" % tuple(int(v) for v in c[:3]))
    return [f"{len(fills)} accent fills: {', '.join(sorted(fills))}"] if len(fills) > 1 else []


@rule("hicks-law", 3, "More than two actions compete in the hero.",
      "Delete every <a> and <button> in the hero <section> except two: <a class=\"btn btn--primary\" href=\"...\"> and <a class=\"btn btn--ghost\" href=\"...\">; move the others into <nav aria-label=\"Primary\"> in the header.",
      "Hick's law (Hick 1952, Hyman 1953); Laws of UX")
def _hick(d: Doc):
    hero = _hero(d)
    if hero is None:
        return None
    n = [a for a in _descendants(hero) if a.tag in ("a", "button") and not a.is_inside("nav", "header", "footer") and not d.hidden(a)]
    return [f"{len(n)} actions in the hero"] if len(n) > 2 else []


@rule("fitts-primary", 3, "The primary action is smaller than 44px, or smaller than a secondary action.",
      "Give the primary button `min-height: 2.75rem; padding-inline: 1.5rem; font-size: 1rem;` and put it first in the hero; secondary buttons must not be larger.",
      "Fitts's law (Fitts 1954); WCAG 2.5.8; Laws of UX")
def _fitts(d: Doc):
    hero = _hero(d)
    acts = _actions(d, hero) if hero is not None else []
    if not acts:
        return None
    hs = [_target_height(d, a) or 0 for a in acts]
    fs = [d.font_px(a)[1] for a in acts]
    ev = []
    if hs[0] < 43.5:
        ev.append(f"primary ~{hs[0]:.0f}px high")
    if any(h > hs[0] + 0.5 for h in hs[1:]) or any(f > fs[0] + 0.5 for f in fs[1:]):
        ev.append("a secondary action is larger than the primary")
    return ev


@rule("palette-proportion", 2, "Too many accent hue families for a 60-30-10 palette (one dominant ground, a secondary surface, a small accent).",
      "On :root keep one ground (--bg), one secondary surface (--bg2) and at most two accent hues (--accent, --accent2); alias every other chromatic variable to one of them, e.g. --tint3: var(--bg2);",
      "60-30-10 rule (interior-design folk rule used in UI guides; no formal study), checked as hue families")
def _prop(d: Doc):
    cols = []
    for v in d.vars_of(d.top).values():
        c = parse_color(d.resolve(d.top, v))
        if c and c[3] > 0.5 and _chromatic(c) and 0.10 < sum(c[:3]) / 765 < 0.96:
            cols.append(hue_of(c)[0])
    if not cols:
        return None
    cols.sort()
    gaps = [(cols[(i + 1) % len(cols)] - cols[i]) % 360 for i in range(len(cols))]
    families = sum(1 for g in gaps if g > 30) if len(cols) > 1 else 1
    families = families or 1
    return [f"{families} accent hue families"] if families > 3 else []


@rule("section-rhythm", 2, "Section spacing has no rhythm: more than two different vertical paddings.",
      "Give every `section` the same `padding-block: clamp(4rem, 7vw, 8rem)` (the hero may differ).",
      "Swiss grid and baseline rhythm (Müller-Brockmann); Material 8dp grid")
def _rhythm(d: Doc):
    secs = _sections(d)
    if len(secs) < 3:
        return None
    vals = {round(_px(d, s, "padding-top") or 0) for s in secs}
    return [f"{len(vals)} different section paddings: {sorted(vals)}"] if len(vals) > 2 else []


@rule("hero-whitespace", 2, "The hero is cramped: little room above the headline or below the hero.",
      "Give the hero `padding-block: clamp(3rem, 6vw, 6rem) clamp(4rem, 7vw, 8rem);`.",
      "Whitespace and breathing room (Lidwell et al., Universal Principles of Design)")
def _white(d: Doc):
    hero = _hero(d)
    if hero is None or not _css(d):
        return None
    h1 = next(n for n in d.find("h1") if not d.hidden(n))
    top = sum((_px(d, a, "padding-top") or 0) + (_px(d, a, "margin-top") or 0) for a in [h1, *h1.ancestors()] if a.tag not in ("#root", "html"))
    bottom = _px(d, hero, "padding-bottom") or 0
    ev = []
    if top < 48:
        ev.append(f"{top:.0f}px above the h1")
    if bottom < 48:
        ev.append(f"{bottom:.0f}px below the hero")
    return ev


@rule("grid-alignment", 2, "More than two different container widths, so left edges wander (aesthetic-usability: alignment reads as order).",
      "Use one page container (`.wrap { max-width: 72rem; margin-inline: auto; padding-inline: 1.5rem; }`) for header, sections and footer, and at most one narrower measure container.",
      "Aesthetic-usability effect (Kurosu and Kashimura 1995); NN/g; Swiss grid")
def _align(d: Doc):
    widths = set()
    for r in d.rules:
        raw = r.decls.get("max-width", ("",))[0]
        if raw and r.media_ok:
            ln = d.length(d.resolve(d.top, raw))
            if ln and ln[1] >= 560 and "ch" not in raw:
                widths.add(round(ln[1]))
    if not widths:
        return None
    return [f"container widths: {sorted(widths)}"] if len(widths) > 2 else []


# ================================================================ exact fixes for the first 47 rules
# check_site hands these to coding agents (small models included), so each one is a property and value or a
# markup change to paste, not advice. They replace the shorter `fix` text the rules were declared with.

FIXES = {
    "lang-attr": '<html lang="en"> (use the page language code, for example lang="ja" for Japanese).',
    "viewport-meta": '<meta name="viewport" content="width=device-width,initial-scale=1"> inside <head>; delete user-scalable=no and maximum-scale=1.',
    "page-title": "<title>ProductName: what it does</title> inside <head>, with the real product name and a one-line description.",
    "meta-description": '<meta name="description" content="One sentence: what it does and for whom."> inside <head>, with real words.',
    "single-h1": "Keep exactly one <h1> (the product statement) and change every other <h1> to <h2>.",
    "heading-order": "Change a heading that skips a level to the next level down: an <h3> straight after the <h1> becomes <h2>.",
    "landmarks": '<body><header>...</header><main id="main">...</main><footer>...</footer></body> (one of each, as direct children of body).',
    "skip-link": '<a class="skip" href="#main">Skip to content</a> as the first child of <body>, plus .skip{position:absolute;top:-6rem}.skip:focus{top:1rem} and <main id="main">.',
    "nav-labels": '<nav aria-label="Primary"> for the header menu and <nav aria-label="Footer"> for the footer menu.',
    "img-alt": '<img src="..." alt="a short phrase saying what the picture shows"> (use alt="" only for pure decoration; never a file name).',
    "img-dimensions": '<img src="..." width="1200" height="800"> with the real pixel size, and img{max-width:100%;height:auto}.',
    "link-purpose": '<a href="/docs/setup">Read the setup guide</a>: name the destination or action; delete "click here" and "read more".',
    "real-links": '<a href="https://real.example/path">Label</a> with the real URL, or <button type="button">Label</button> for an action; delete href="#". For an in-page link, add the id it points to (id="pricing" on the section).',
    "form-labels": '<label for="email">Email</label><input id="email" name="email" type="email"> and <button type="submit">Send</button>.',
    "contrast-aa": "Set the failing text to a colour with at least 4.5:1 against its background, for example color:#1f2937 on a white background, or color:#ffffff on background:#1f2937.",
    "ai-palette": "Delete the violet/purple linear-gradient and use one solid accent: background:#b3261e; (one hue, no gradient stops in violet).",
    "gradient-text": "Delete background-clip:text and -webkit-text-fill-color:transparent from the heading and set color:#111827;",
    "side-stripe": "Delete border-left:4px solid ... on the card and use border:1px solid #e5e7eb; instead.",
    "glow-shadow": "Replace the coloured glow with box-shadow:0 1px 2px rgba(0,0,0,.12); (or box-shadow:none).",
    "body-size": "body{font-size:1rem;} and make sure no p, li or td is set below 1rem.",
    "min-text-size": "Set every text size to at least font-size:.75rem; (12px) and body copy to 1rem.",
    "line-length": "p{max-width:65ch;}",
    "line-height": "body{line-height:1.6;}",
    "type-hierarchy": "h1{font-size:clamp(2.75rem,1rem + 6vw,6rem);line-height:1.05;} body{font-size:1rem;}",
    "type-scale": ":root{--step-0:1rem;--step-1:1.25rem;--step-2:1.563rem;--step-3:1.953rem;--step-4:2.441rem;--step-5:3.052rem;} and use only font-size:var(--step-N).",
    "spacing-scale": ":root{--s-1:.25rem;--s-2:.5rem;--s-3:.75rem;--s-4:1rem;--s-5:1.5rem;--s-6:2rem;--s-7:3rem;--s-8:4rem;} and use only these values in margin, padding and gap.",
    "font-count": "Keep two font-family declarations: --f-display for h1-h3 and --f-body for everything else; delete the others.",
    "overused-font": 'Replace the font with another: h1,h2{font-family:"Newsreader",Georgia,serif} body{font-family:"Source Sans 3",ui-sans-serif,sans-serif}.',
    "default-font-stack": 'body{font-family:"Source Sans 3",ui-sans-serif,"Helvetica Neue",sans-serif} and add <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Sans+3&display=swap">.',
    "font-fallback": 'End every font-family list with a generic family: font-family:"Newsreader",Georgia,serif;',
    "font-display": "Add &display=swap to the Google Fonts URL, or font-display:swap; inside every @font-face.",
    "hero-size": "h1{font-size:min(5rem,12vw);letter-spacing:-0.02em;}",
    "heading-balance": "h1,h2,h3{text-wrap:balance;}",
    "body-text-style": "p{text-align:start;text-transform:none;}",
    "tap-targets": ".btn,nav a,button{min-height:2.75rem;padding-inline:1rem;} (replace .btn with your button class).",
    "focus-visible": ":focus-visible{outline:3px solid #b3261e;outline-offset:3px;} and delete every outline:none.",
    "reduced-motion": "@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}",
    "no-fixed-widths": "Replace width:960px with width:100%;max-width:60rem; (and min-width:600px with min-width:0).",
    "identical-cards": "Make the first card larger: li:first-child{grid-column:span 2;font-size:1.5rem}; style the rest as a ruled list: li{border-top:1px solid #ddd;padding-block:1rem;border-radius:0;box-shadow:none}.",
    "hero-eyebrow": "Delete the small uppercase label or pill element that sits directly above the <h1>.",
    "centered-two-cta": ".hero{text-align:start} .actions{justify-content:flex-start} (or keep a single primary button).",
    "bounce-easing": "transition-timing-function:cubic-bezier(.16,1,.3,1); (delete every bounce, elastic or spring easing).",
    "layout-animation": "Replace transition:all .3s with transition:transform .2s cubic-bezier(.16,1,.3,1),opacity .2s; and move with transform:translate3d(0,-2px,0).",
    "placeholder-copy": "Delete every element whose text contains `lorem ipsum`, `John Doe` or `TODO` (for example <p>Lorem ipsum...</p>), or replace its text with the real sentence.",
    "buzzwords": "Rewrite each flagged phrase as <verb> <object>: for example 'Matches bank lines to invoices'; delete the buzzword.",
    "emoji-icons": 'Delete the emoji bullets; use <svg aria-hidden="true">...</svg> icons or ul{list-style:disc}.',
}
for _r in RULES:
    if _r["id"] in FIXES:
        _r["fix"] = FIXES[_r["id"]]
