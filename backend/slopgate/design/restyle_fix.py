"""Restyle's override stylesheet: lint-driven classes, reveal neutralising and the WCAG contrast loop."""
from __future__ import annotations

import re
from collections import Counter

from .color import contrast, hex_to_rgb, oklch_to_hex, over, parse_color
from .lint import Doc, _body_text_nodes, _match, _opacity, _prose_nodes, _target_height, _target_nodes, _text_pairs
from .restyle_css import Ctx, to_oklch
from .restyle_dom import _Scan, _apply, _desc, _hidden_mock, _tag

_EASE = "cubic-bezier(.16,1,.3,1)"
_REVEAL = re.compile(r"^(?:in|is-in|visible|is-visible|revealed|is-revealed|in-view|inview|is-inview|appear(?:ed)?|"
                     r"animated?|loaded|seen|on-screen|show(?:n)?|is-shown|active|is-active)$")


def _render(src: str, scan: _Scan, cls: dict, inline: dict, rules: list, colors: dict) -> str:
    edits = []
    for idx in sorted(set(cls) | set(inline) | set(colors)):
        el = scan.els[idx - 1]
        c = sorted(cls.get(idx, ())) + ([f"sg-c{idx}"] if idx in colors else [])
        edits.append((el.start, el.open_end, _tag(el.raw, classes=c, style=inline.get(idx, ""))))
    css = "\n".join(rules + [f".sg-c{i}{{color:{h}!important}}" for i, h in sorted(colors.items())])
    ph = next(e for e in scan.els if e.tag == "style" and e.attrs.get("id") == "slopgate-restyle")
    edits.append((ph.open_end, ph.open_end, css))
    return _apply(src, edits)


def _base_css(ctx: Ctx, pal: dict, style: dict) -> list[str]:
    from .directions import font_stack
    tok = ctx.tok
    demoted = sorted(v[2:] for v in (ctx.head_map or {}).values() if v.startswith("+."))  # decorative h3 -> div.sg-h3
    mimic = [f":where(.{c}){{display:block;margin-block:1em;font-size:{ctx.steps[1 if c == 'sg-h3' else 0]}}}" for c in demoted]
    heads = f"h1,h2,h3{''.join(',.' + c for c in demoted)}"
    type_rules = [f"{heads}{{text-wrap:balance}}"] if ctx.own else [  # "own" keeps the page's own heading type
        f"{heads}{{font-family:{font_stack(style['fonts']['display'])}!important;font-weight:{tok['h-weight']}!important;"
        "text-wrap:balance}", f"h1{{line-height:1.05;letter-spacing:{tok.get('h-track', '-0.02em')}}}"]
    return mimic + [f":root{{color-scheme:{ctx.scheme}}}", *type_rules,
        "h1 em,h1 i,h2 em,h2 i,h3 em{font-style:normal}",
        "p,li{text-wrap:pretty}",
        f":focus-visible{{outline:3px solid {pal['accent']};outline-offset:3px}}",
        f".sg-skip{{position:absolute;left:1rem;top:-6rem;z-index:1000;min-height:2.75rem;padding:.75rem 1rem;"
        f"background:{pal['bg']};color:{pal['ink']}}}.sg-skip:focus{{top:1rem}}",
        ".sg-ico{width:1em;height:1em;display:inline-block;vertical-align:-.125em;flex:none}",
        "@keyframes sg-rise{from{translate:0 .75rem}to{translate:none}}",
        "@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}}",
        "@media (prefers-contrast:more){a{text-decoration-thickness:.14em}}",
        "@media (forced-colors:active){a,button{border:2px solid ButtonText}}",
    ]


def _class_rules(ctx: Ctx, pal: dict) -> dict:
    r = ctx.tok["r-card"]
    return {
        "sg-b": f".sg-b{{font-size:{ctx.steps[0]}!important}}", "sg-t": f".sg-t{{font-size:{ctx.steps[-1]}!important}}",
        "sg-lh": ".sg-lh{line-height:1.6!important}", "sg-hl": ".sg-hl{line-height:1.1!important}",
        "sg-ll": ".sg-ll{max-width:68ch!important}", "sg-llc": ".sg-llc{margin-inline:auto}",
        "sg-mr": ".sg-mr{max-width:65ch!important}", "sg-tap": ".sg-tap{min-height:2.75rem!important}",
        "sg-tapi": ".sg-tapi{display:inline-flex!important;align-items:center;justify-content:center}",
        "sg-tapb": ".sg-tapb{display:flex!important;align-items:center}",
        "sg-tapc": ".sg-tapc{align-content:center}",  # centres the label in the taller box, display untouched
        "sg-sub": f".sg-sub{{font-size:{ctx.steps[4]}!important}}",
        "sg-eb": ".sg-eb{text-transform:none!important;letter-spacing:normal!important;border-radius:0!important;"
                 "background:none!important;border:0!important;box-shadow:none!important;padding-inline:0!important}",
        "sg-card": f".sg-card{{border-radius:{'0' if r == '0' else f'min({r},4px)'}!important;box-shadow:none!important}}",
        "sg-lead": f".sg-lead{{box-shadow:inset 0 3px 0 {pal['accent']}!important;background-color:{pal['soft']}}}",
        "sg-sec": ".sg-sec{padding-block:clamp(4rem,3rem + 4vw,7rem)!important}",
        "sg-ht": ".sg-ht{padding-top:clamp(3rem,2rem + 4vw,6rem)!important}",
        "sg-hb": ".sg-hb{padding-bottom:clamp(3rem,2rem + 4vw,6rem)!important}",
        "sg-st": f"@media (prefers-reduced-motion:no-preference){{.sg-st.sg-st{{animation:sg-rise 600ms {_EASE} both;"
                 "animation-delay:calc(var(--i,0) * 80ms)}}",
        "sg-bt": ".sg-bt{text-transform:none!important;text-align:start!important}",
        "sg-show": ".sg-show{opacity:1!important}", "sg-showt": ".sg-showt{transform:none!important}",
        "sg-o": ".sg-o{opacity:1!important}",
        "sg-solid": f".sg-solid{{background-image:none!important;background-color:{pal['fill']}!important;color:{pal['on_accent']}!important}}",
    }


def _h1_size(ctx: Ctx) -> str:
    from .directions import DIRECTIONS, fluid
    s = DIRECTIONS[ctx.base or ctx.key]["scale"]
    return fluid(s["bmin"] * s["rmin"] ** 5, min(5.75, s["bmax"] * s["rmax"] ** 6))


def _long_lines(d: Doc) -> list:
    """lint's line-length test: prose over 100 characters with no measure of 80ch or less above it."""
    out = []
    for n in d.find("p", "li", "blockquote"):
        if len(n.full_text()) <= 100 or d.hidden(n):
            continue
        lim = None
        for a in [n, *n.ancestors()]:
            if a.tag == "#root":
                break
            mw = d.get(a, "max-width", inherit=False)
            lo = d.length(mw, d.font_px(a)) if mw else None
            if lo:
                ch = lo[1] / (d.font_px(n)[1] * 0.5)
                lim = ch if lim is None else min(lim, ch)
            gtc = d.get(a.parent, "grid-template-columns", inherit=False) or "" if a.parent is not None and a.parent.tag != "#root" else ""
            if len(re.findall(r"\b\d*\.?\d+(?:fr|px|rem|%)|repeat\(|minmax\(|auto-fit|auto-fill", gtc)) >= 2:
                lim = min(lim, 70) if lim else 70
        if lim is None or lim > 80:
            out.append(n)
    return out


def _cardish(d: Doc, n) -> bool:
    rad = d.get(n, "border-radius", inherit=False) or "0"
    ln = d.length(rad.split()[0]) if rad.split() else None
    bw = d.length(d.get(n, "border-top-width", inherit=False) or "0")
    return bool(ln and ln[1] >= 8 and ((d.get(n, "box-shadow", inherit=False) or "none") != "none" or (bw and bw[1] > 0)
                                       or d.get(n, "background-color", inherit=False)))


def _node_fixes(d: Doc, failed: set, ctx: Ctx) -> tuple[dict, dict, Counter, list]:
    """Classes (and --i steps) for the nodes lint flags; each class maps to one override rule."""
    from .lint import _SKIP_TEXT
    from .rules_extra import _hero, _lh_ratio, _sections
    cls, inline, log, extra = {}, {}, Counter(), []

    def add(n, c, count=True):
        cls.setdefault(n.idx, set()).add(c)
        log[c] += count
    h1 = next((n for n in d.find("h1") if not d.hidden(n)), None)
    hero = _hero(d)
    hero_sec = next((a for a in [h1, *h1.ancestors()] if a.tag == "section"), None) if h1 is not None else None
    for n in _body_text_nodes(d) if "body-size" in failed else []:
        if d.font_px(n)[0] < 15.99 and not _hidden_mock(n):
            add(n, "sg-b")
    for n in d.text_nodes() if "min-text-size" in failed else []:
        if d.font_px(n)[0] < 11.99:
            add(n, "sg-t")
    if failed & {"line-height", "fluency-leading"}:
        [add(n, "sg-lh") for n in _prose_nodes(d) if not 1.45 <= _lh_ratio(d, n) <= 1.8]
        [add(n, "sg-hl") for n in d.find("h1", "h2", "h3") if not d.hidden(n) and d.font_px(n)[1] >= 28 and _lh_ratio(d, n) > 1.3]
    for n in _long_lines(d) if "line-length" in failed else []:
        add(n, "sg-ll")
        if d.get(n, "text-align") == "center":
            add(n, "sg-llc", False)
    for n in d.find("p", "li", "blockquote") if "measure-range" in failed else []:
        raw = d.get(n, "max-width", inherit=False)
        ln = d.length(raw, d.font_px(n)) if raw and len(n.full_text()) >= 120 and d.font_px(n)[1] < 26 else None
        if ln and ln[1] / (d.font_px(n)[1] * 0.5) < 45:
            add(n, "sg-mr")
    for n in _target_nodes(d) if "tap-targets" in failed else []:
        h = _target_height(d, n)
        if h is not None and h < 43.5:
            add(n, "sg-tap")
            disp = (d.get(n, "display", inherit=False) or "").strip()
            if _hidden_somewhere(d, n):  # a media query hides it (a mobile menu): a forced display would show it again
                add(n, "sg-tapc", False)
                continue
            if n.tag not in ("button", "input") and disp in ("", "inline", "inline-block"):
                add(n, "sg-tapi", False)
            elif disp in ("block", "list-item"):
                add(n, "sg-tapb", False)
    if "focal-point" in failed and h1 is not None:
        body = next((n for n in d.nodes if n.tag == "body"), None)
        if d.font_px(h1)[1] < 2.5 * (d.font_px(body)[1] if body is not None else 16.0):
            add(h1, "sg-h1")
            extra.append(f".sg-h1{{font-size:{_h1_size(ctx)}!important}}")
        hpx = max(d.font_px(h1)[1], 40.0)
        [add(n, "sg-sub") for n in d.text_nodes() if n.tag not in ("h1", "svg") and not n.is_inside("h1") and d.font_px(n)[1] > 0.85 * hpx]
    if h1 is not None:
        _fit_h1(d, h1, failed, ctx, cls, add, extra)
    if "hero-eyebrow" in failed and h1 is not None and h1.parent is not None and h1.parent.children.index(h1):
        add(h1.parent.children[h1.parent.children.index(h1) - 1], "sg-eb")
    for n in d.nodes if "identical-cards" in failed else []:
        kids = [c for c in n.children if not d.hidden(c) and c.tag not in _SKIP_TEXT]
        if 3 <= len(kids) <= 8 and len({k.tag + str([c.tag for c in k.children]) for k in kids}) == 1 and _cardish(d, kids[0]) \
                and all(20 < len(k.full_text()) < 500 for k in kids):
            [add(k, "sg-card", False) for k in kids]
            add(kids[0], "sg-lead")
    [add(s, "sg-sec") for s in (_sections(d) if "section-rhythm" in failed else []) if s is not hero_sec]
    if "hero-whitespace" in failed and h1 is not None and hero is not None:
        band = h1
        for a in h1.ancestors():
            if a.tag in ("body", "html", "#root") or any(x.tag == "h2" for x in _desc(a)):
                break
            band = a
        add(band, "sg-ht")
        add(hero, "sg-hb", False)
    if "hero-stagger" in failed and hero is not None:
        box = h1.parent if h1 is not None and h1.parent is not None and len(h1.parent.children) >= 2 else hero
        kids = [c for c in box.children if c.tag not in _SKIP_TEXT and not d.hidden(c)
                and "infinite" not in d.declared(c).get("animation", "") + d.declared(c).get("animation-iteration-count", "")][:6]
        for i, c in enumerate(kids if len(kids) >= 2 else []):
            add(c, "sg-st", i == 0)
            inline[c.idx] = f"--i:{i}"
    if "scroll-reveal" in failed and len(_sections(d)) >= 3:
        if hero_sec is not None:
            add(hero_sec, "sg-hero", False)
        extra.append("@media (prefers-reduced-motion:no-preference){@supports (animation-timeline:view()){"
                     ":where(section:not(.sg-hero)) > *{animation:sg-rise linear both;animation-timeline:view();"
                     "animation-range:entry 0% entry 35%}}}")
        log["scroll"] += 1
    for n in d.text_nodes() if "body-text-style" in failed else []:
        if len(n.full_text()) > 80 and ((d.get(n, "text-align") or "") == "justify" or (d.get(n, "text-transform") or "") == "uppercase"):
            add(n, "sg-bt")
    _group_fixes(d, failed, h1, add, extra, log)
    return cls, inline, log, extra


def _fit_h1(d: Doc, h1, failed: set, ctx: Ctx, cls: dict, add, extra: list) -> None:
    """Cap the headline so it wraps to four lines or fewer and the hero's buttons stay in the first screen."""
    from .restyle_fit import above, rule
    from .rules_extra import _lh_ratio
    cur = d.length(_h1_size(ctx)) if "sg-h1" in cls.get(h1.idx, ()) else d.font_px(h1)
    body = next((n for n in d.nodes if n.tag == "body"), None)
    lh = 1.1 if "sg-hl" in cls.get(h1.idx, ()) else max(0.9, _lh_ratio(d, h1))
    size = rule(d, h1, cur, lh, above(d, h1, "hero-whitespace" in failed), d.font_px(body)[1] if body is not None else 16.0)
    if size:
        add(h1, "sg-h1f")
        extra.append(f".sg-h1f.sg-h1f{{font-size:{size}!important}}")
        big = (d.length(size) or (0.0, 0.0))[1]  # text that now rivals the smaller headline steps down (focal point)
        [add(n, "sg-sub") for n in d.text_nodes() if n.tag not in ("h1", "svg") and not n.is_inside("h1")
         and d.font_px(n)[1] > 0.85 * big >= ctx.steps_px[4]]


def _hidden_somewhere(d: Doc, n) -> bool:
    """display:none on the node or an ancestor in some rule: inside a max-width @media, or a mobile-first base rule
    that a min-width @media undoes (lint applies that one, so it sees the desktop state)."""
    from .lint import _parse_selector
    chain = [n, *(a for a in n.ancestors() if a.tag != "#root")]
    for r in d.rules:
        if r.decls.get("display", ("",))[0].strip() != "none":
            continue
        # lint cannot parse :not()/:is(); without them the selector over-matches, which only means "leave display alone"
        parsed = r.parsed or (_parse_selector(re.sub(r":(?:not|is|where)\((?:[^()]|\([^()]*\))*\)", "", r.selector)) or [None])[0]
        if parsed and any(_match(a, parsed) for a in chain):
            return True
    return False


def _group_fixes(d: Doc, failed: set, h1, add, extra: list, log: Counter) -> None:
    """centered-two-cta: left-align the hero on the page's own container edge. gestalt-proximity: a section whose
    top padding is no bigger than the gaps inside its lists gets enough room above it to read as a new group."""
    from .rules_extra import _actions, _inner_gap, _px, _sections
    if "interaction-states" in failed:
        sel = ["button"] + sorted({"." + c for n in _actions(d) for c in n.classes if re.search(r"btn|button|cta", c, re.I)})
        each = lambda st: ",".join(f"{s}:{st}" for s in sel)  # noqa: E731
        extra.append(f"{each('hover')}{{transform:translateY(-1px)}}{each('active')}{{transform:translateY(1px) scale(.98)}}"
                     f"{each('focus-visible')}{{outline:3px solid currentColor;outline-offset:4px}}")
        log["states"] += 1
    if "centered-two-cta" in failed and h1 is not None and h1.parent is not None:
        wrap = h1.parent
        add(wrap, "sg-left")
        widths = [ln[1] for r in d.rules if r.media_ok and "max-width" in r.decls
                  for ln in [d.length(r.decls["max-width"][0])] if ln and ln[1] >= 560]
        pad = "" if d.get(wrap, "max-width", inherit=False) else \
            f";padding-inline:max(1.5rem,calc((100% - {round(max(widths, default=1120))}px) / 2))!important"
        extra.append(f".sg-left{{text-align:start!important{pad}}}"
                     ".sg-left > *{text-align:start!important;margin-inline-start:0!important;justify-content:flex-start!important}")
    if "gestalt-proximity" in failed:
        ok = []
        for s in _sections(d):
            lists = [n for n in _desc(s) if n.tag in ("ul", "ol")]
            outer = _px(d, s, "padding-top")
            if lists and outer is not None and max(_inner_gap(d, x) for x in lists) >= outer:
                add(s, "sg-prox")
            elif outer:
                ok.append((round(outer), d.get(s, "padding-top", inherit=False)))
        common = Counter(px for px, raw in ok if raw).most_common(1)  # reuse the page's own section padding: rhythm stays
        raw = next((r for px, r in ok if common and px == common[0][0] and r), "clamp(2.5rem,1.5rem + 3vw,4rem)")
        extra.append(f".sg-prox{{padding-top:{raw}!important}}")


def _reveals(d: Doc, src: str) -> tuple[list, list]:
    """Elements that start at opacity 0 and wait for a script or an animation to show them."""
    from .restyle_css import _num
    io, show, reset = "IntersectionObserver" in src, [], []
    for r in d.rules:
        op = r.decls.get("opacity")
        if r.state or r.pseudo_el or not r.parsed or not op or _num(op[0]) > 0.05:
            continue
        base = r.selector.strip()
        comps = [x for x in d.rules if x is not r and x.selector.strip().startswith(base) and x.selector.strip() != base
                 and _num(x.decls.get("opacity", ("0",))[0]) >= 0.5]
        if any(x.state or re.search(r":(?:hover|focus|checked|target)|\[(?:aria-expanded|open)", x.selector) for x in comps):
            continue  # shown on interaction (menus, tooltips): leave it
        suffixes = [x.selector.strip()[len(base):] for x in comps]
        named = any(s.startswith(".") and _REVEAL.match(s[1:]) for s in suffixes)
        anim = bool({"animation", "animation-name"} & set(r.decls))
        if anim or named or (io and comps) or re.search(r"reveal|fade|appear|observe", base, re.I):
            nodes = [n for n in d.nodes if _match(n, r.parsed)]
            show += nodes
            reset += nodes if any("transform" in x.decls for x in comps) else []
    return show, reset


def _contrast_fails(d: Doc) -> dict:
    bad = {}
    for n, fg, bg, large in _text_pairs(d):
        need = 3.0 if large else 4.5
        if contrast(tuple(round(c) for c in fg), tuple(round(c) for c in bg)) < need:
            bad.setdefault(n.idx, (n, need, []))[2].append(bg)
    return bad


def _fit(d: Doc, n, need: float, bgs: list, pal: dict) -> tuple[str, bool]:
    """Nearest lightness (same hue and chroma) that reaches `need` on every background; True if opacity must go."""
    raw = d.get(n, "color")
    fg = parse_color(raw) if raw else None
    fg = fg if fg and fg[3] > 0 else parse_color(pal["ink"])
    L, C, h = to_oklch(fg)

    def worst(hx: str, alpha: float) -> float:
        rgb = hex_to_rgb(hx)
        return min(contrast(tuple(round(v) for v in over((*rgb, alpha), bg)), tuple(round(v) for v in bg)) for bg in bgs)
    for margin in (0.15, 0.02):  # mid-tone grounds leave almost no room: settle for a hair over the minimum
        for alpha, flag in ((_opacity(d, n), False), (1.0, True)):
            for step in range(101):
                for L2 in (L + step / 100, L - step / 100):
                    if 0 <= L2 <= 1 and worst(oklch_to_hex(L2, C, h), alpha) >= need + margin:
                        return oklch_to_hex(L2, C, h), flag
    return max((pal["ink"], "#ffffff", "#000000"), key=lambda hx: worst(hx, 1.0)), True


def _overrides(src: str, ctx: Ctx, pal: dict, style: dict) -> tuple[str, Counter]:
    from .lint import lint
    scan = _Scan(src)
    base = _base_css(ctx, pal, style)
    first = _render(src, scan, {}, {}, base, {})
    d = Doc(first)
    if len(scan.els) != len(d.nodes):
        return first, Counter()
    cls, inline, log, extra = _node_fixes(d, {f["id"] for f in lint(first)["failed"]}, ctx)
    show, reset = _reveals(d, src)
    for c, ns in (("sg-show", show), ("sg-showt", reset)):
        for n in ns:
            cls.setdefault(n.idx, set()).add(c)
    log["reveal"] = len(show)
    table = _class_rules(ctx, pal)
    rules, colors, seen = base + extra, {}, {}
    for attempt in range(5):
        used = set().union(*cls.values()) if cls else set()
        out = _render(src, scan, cls, inline, rules + [table[c] for c in table if c in used], colors)
        dd = Doc(out)
        bad = _contrast_fails(dd)
        if not bad or attempt == 4:
            break
        for idx, (n, need, new) in bad.items():
            bgs = seen.setdefault(idx, [])
            bgs += [b for b in new if b not in bgs]  # lint reports one gradient stop at a time
            hx, drop_opacity = _fit(dd, n, need, bgs, pal)
            if drop_opacity and re.search(r"gradient\(", dd.declared(n).get("background-image", "")):
                cls.setdefault(idx, set()).add("sg-solid")  # no one text colour reads on every stop: a solid fill
                colors.pop(idx, None)
                continue
            colors[idx] = hx
            if drop_opacity:
                cls.setdefault(idx, set()).add("sg-o")
    log["contrast"] = len(colors)
    log["solid"] = sum("sg-solid" in c for c in cls.values())
    return out, log
