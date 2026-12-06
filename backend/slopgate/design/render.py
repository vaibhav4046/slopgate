"""Compose a finished page from extracted content and a design direction.

Content contract: every visible word comes from the source page. The only
fixed strings the engine ever adds are CHROME_TEXT (one skip link), FACT_LABELS
("Who it is for", shown only with a phrase the source gave), the honest
NEEDS_HEADING block of what the source did not say (shown only when the facts
are thin; see content.NEEDS) and the ARIA_LABELS (landmark names for assistive
tech). No stats, logos, quotes, prices or headings are made up; decoration is
geometry only.
"""
from __future__ import annotations

import html as htmlmod
import re
from statistics import mean
from urllib.parse import quote

from . import art, brands, css
from .content import NEEDS_HEADING, _cap, page_needs
from .directions import DIRECTIONS, build_palette, describe, google_fonts_url, resolve_style, tokens_css

CHROME_TEXT = ("Skip to content",)
FACT_LABELS = ("Who it is for",)  # the one label on the hero fact row; its value is the source's own phrase
ARIA_LABELS = ("Primary", "Footer")
PLACEHOLDER_NAME = "Untitled product"
_SEQUENCE = re.compile(r"\b(how|steps?|process|workflow|works?|setup|set up|install|getting started)\b", re.I)
_BENTO = {2: [4, 2], 3: [4, 2, 6], 4: [4, 2, 2, 4], 5: [4, 2, 2, 2, 2], 6: [4, 2, 2, 2, 2, 6],
          7: [4, 2, 2, 2, 2, 3, 3], 8: [4, 2, 2, 2, 2, 2, 2, 2]}
_TONES = [1, 2, 0, 3, 4, 5, 0, 6]
_MAX_BUTTON_LABEL = 36
_MAX_NAV_LABEL = 22


def _e(s: str) -> str:
    return htmlmod.escape(s, quote=True)


def _decor(svg: str) -> str:
    """Make a labelled mark decorative (the brand name beside it already says it)."""
    return re.sub(r' role="img" aria-label="[^"]*"', ' aria-hidden="true" focusable="false"', svg, count=1)


# ---------------------------------------------------------------- content planning

def _plan(content: dict) -> dict:
    """Decide what goes where without altering the extracted content."""
    name = None if content["name"] == PLACEHOLDER_NAME else content["name"]
    headline = content["headline"] or None
    sections = []
    for i, s in enumerate(content["sections"]):
        sec = {"i": i, "title": s["title"], "items": list(s["items"]),
               "heads": list(s.get("heads") or [""] * len(s["items"]))}
        sec.update({k: s[k] for k in ("kicker", "ordered") if s.get(k)})
        sections.append(sec)
    lede = None
    for s in sections:
        # promote the first real sentence to the hero, unless that would strip a section of its only text
        # (or a step list of its first step)
        steps = s.get("ordered") or (s["title"] and _SEQUENCE.search(s["title"]))
        if s["items"] and not s["heads"][0] and len(s["items"][0]) <= 240 and not steps \
                and (s["title"] is None or len(s["items"]) > 1):
            lede = s["items"].pop(0)
            s["heads"].pop(0)
            break
    for s in sections:  # one plain sentence over a list whose other items all have headings is the section's intro
        if s["title"] and len(s["items"]) >= 3 and not s["heads"][0] and all(s["heads"][1:]):
            s["intro"] = s["items"].pop(0)
            s["heads"].pop(0)
    sections = [s for s in sections if s["items"]]
    h1 = headline or name
    if not h1 and lede:
        h1, lede = lede, None
    present = {f"#sec-{s['i']}" for s in sections}
    links = [(t, u) for t, u in content["links"] if not u.startswith("#sec-") or u in present]
    buttons = [(t, u) for t, u in links if len(t) <= _MAX_BUTTON_LABEL][:2]
    rest = [(t, u) for t, u in links if (t, u) not in buttons]
    nav = [(t, u) for t, u in rest if len(t) <= _MAX_NAV_LABEL][:3]
    aud = content.get("audience")
    return {"name": name, "h1": h1, "lede": lede, "sections": sections, "buttons": buttons, "nav": nav,
            "links": links, "audience": _cap(aud) if aud else None}


def _pick_recipe(sec: dict, idx: int, affinity: dict) -> str:
    items = sec["items"]
    n, lens = len(items), [len(i) for i in items]
    if n == 1:
        return "statement" if lens[0] <= 110 else "rules"
    if (sec.get("ordered") or (sec["title"] and _SEQUENCE.search(sec["title"]))) and 2 <= n <= 6:
        return "flow"
    kind = "long" if max(lens) > 220 or mean(lens) > 160 else "few_short" if n <= 3 else "many_short"
    recipe = affinity[kind][idx % 2]
    if recipe == "bento" and not 2 <= n <= 8:
        recipe = "index" if mean(lens) <= 140 else "rules"
    if recipe == "columns" and n > 6:
        recipe = "index" if mean(lens) <= 140 else "rules"
    if recipe == "index" and mean(lens) > 140:
        recipe = "rules"
    return recipe


# ---------------------------------------------------------------- html parts

def _h2(sec: dict, idx: int) -> str:
    return f'<h2 id="s{idx}">{_e(sec["title"])}</h2>' if sec["title"] else ""


def _items(sec: dict) -> list[str]:
    """Item text, each led by its own heading when the source gave one."""
    return [(f'<strong class="hd">{_e(h)}</strong>' if h else "") + _e(i)
            for i, h in zip(sec["items"], sec.get("heads") or [""] * len(sec["items"]))]


def _section(sec: dict, idx: int, recipe: str, band: bool, pal: dict, seed: int, claim) -> str:
    h2, its = _h2(sec, idx), _items(sec)
    marks = [brands.row(claim(i)) for i in sec["items"]]  # a real logo row for each brand this text names
    li = lambda k, extra="": f"<li{extra}><p>{its[k]}</p>{marks[k]}</li>"  # noqa: E731
    cls = "sec" + (" sec--band" if band else "")
    label = f' aria-labelledby="s{idx}"' if sec["title"] else ""
    h2 = (f'<div class="kick">{_e(sec["kicker"])}</div>' if sec.get("kicker") and h2 else "") + h2
    h2 += f'<p class="sec__lede">{_e(sec["intro"])}</p>' if sec.get("intro") and h2 else ""
    head = f'<div class="sec__head">{h2}</div>' if h2 else ""
    if recipe == "statement":
        size = "st--l" if len(sec["items"][0]) <= 60 else "st--m"
        body = f'{head}<p class="statement {size}">{its[0]}</p>{marks[0]}'
    elif recipe in ("columns", "index"):
        body = head + f'<ul class="{"cols" if recipe == "columns" else "ix"}">' + "".join(li(k) for k in range(len(its))) + "</ul>"
    elif recipe == "bento":
        spans = _BENTO[len(its)]
        tiles = []
        for k in range(len(its)):
            cls_k = f"s{spans[k]} t{_TONES[k]}" + (" lead" if k == 0 else "")
            pip = art.pip_svg(pal, seed) if k == 0 else ""
            tiles.append(f'<li class="{cls_k.replace(" t0", "")}">{pip}<p>{its[k]}</p>{marks[k]}</li>')
        body = head + '<ul class="bn">' + "".join(tiles) + "</ul>"
    elif recipe == "flow":  # ordered steps drawn as numbered nodes joined by connectors (numbers are CSS counters)
        lens = [len(i) for i in sec["items"]]
        vert = " flow--v" if len(its) > 4 and mean(lens) > 90 or max(lens) > 200 else ""
        body = head + f'<ol class="flow{vert}" style="--n:{len(its)}">' + "".join(li(k) for k in range(len(its))) + "</ol>"
    else:  # rules
        long_ = "" if mean(len(i) for i in sec["items"]) <= 160 else " rl--long"
        bare = ("" if h2 else " rl--bare") + " rl--ruled"
        head_ = f'<div class="rl__head">{h2}</div>' if h2 else ""
        body = f'<div class="rl{long_}{bare}">{head_}<ul class="rl__items">' + "".join(li(k) for k in range(len(its))) + "</ul></div>"
    return f'<section class="{cls}" id="sec-{sec["i"]}"{label}><div class="wrap">{body}</div></section>'


def _button(label: str, url: str, kind: str) -> str:
    rel = ' rel="noopener"' if url.startswith("http") else ""
    return f'<a class="btn btn--{kind}" href="{_e(url)}"{rel}>{_e(label)}</a>'


def _actions(buttons, extra_cls: str = "") -> str:
    if not buttons:
        return ""
    return f'<p class="actions{extra_cls}">' + "".join(
        _button(t, u, "primary" if i == 0 else "ghost") for i, (t, u) in enumerate(buttons)) + "</p>"


def _frame(visual: dict, style: str) -> str:
    w, h = visual.get("w") or 0, visual.get("h") or 0
    dims = f' width="{w}" height="{h}"' if w and h else ""
    unk = "" if dims else " shot--unk"
    bar = '<div class="frame__bar" aria-hidden="true"><span></span><span></span><span></span></div>' if style == "chrome" else ""
    cls = "frame" + (" frame--offset" if style == "offset" else "")
    return (f'<figure class="{cls}">{bar}<img class="shot{unk}" src="{_e(visual["src"])}" alt="{_e(visual["alt"])}"{dims} '
            f'decoding="async"></figure>')


def _h1_class(text: str) -> str:
    n = len(text.split())
    return "h1--xl" if n <= 5 else "h1--l"


def _hero(plan: dict, content: dict, d: dict, recipe: str, pal: dict, seed: int, claim) -> str:
    h1 = (f'<h1 class="rv {_h1_class(plan["h1"])}" style="--i:0">{_e(plan["h1"])}</h1>' if plan["h1"] else "")
    lede = f'<p class="lede rv" style="--i:1">{_e(plan["lede"])}</p>' if plan["lede"] else ""
    lede += brands.row(claim(plan["h1"] or "", plan["lede"] or "")).replace('class="bm"', 'class="bm rv" style="--i:2"')
    if plan["audience"]:
        lede += f'<dl class="facts rv" style="--i:2"><div><dt>{FACT_LABELS[0]}</dt><dd>{_e(plan["audience"])}</dd></div></dl>'
    actions = _actions(plan["buttons"]).replace('class="actions"', 'class="actions rv" style="--i:3"')
    visual = content["visual"]
    sq = recipe in ("split", "tile")
    media = (_frame(visual, d["frame"]) if visual
             else f'<div class="art-wrap{" art-wrap--sq" if sq else ""}">{art.art_svg(d["art"], seed, pal, wide=not sq, live=True)}</div>')
    copy = f'<div class="hero__copy">{h1}{lede}{actions}</div>'
    if recipe == "poster":
        inner = f'{h1}<div class="hero__lower">{lede}{actions}</div><div class="hero__art rv" style="--i:4">{media}</div>'
    elif recipe == "tile" and visual:  # copy + ornament side by side, the real picture full width underneath
        side = art.art_svg(d["art"], seed, pal, wide=False, live=True)
        inner = (f'{copy}<div class="hero__art rv" style="--i:4"><div class="art-wrap art-wrap--sq">{side}</div></div>'
                 f'<div class="hero__art hero__art--wide rv" style="--i:5">{media}</div>')
    else:  # stack | split | tile without a picture
        inner = f'{copy}<div class="hero__art rv" style="--i:4">{media}</div>'
    wrapper = "hero__in" if recipe in ("split", "tile") else "hero__stack"
    return f'<section class="hero hero--{recipe}"><div class="wrap"><div class="{wrapper}">{inner}</div></div></section>'


def _brand(name: str | None, mark: str) -> str:
    return f'<div class="brand">{mark}{f"<span>{_e(name)}</span>" if name else ""}</div>'


def _nav(links, label: str) -> str:
    if not links:
        return ""
    items = "".join(f'<li><a href="{_e(u)}"{" rel=noopener" if u.startswith("http") else ""}>{_e(t)}</a></li>' for t, u in links)
    return f'<nav aria-label="{label}"><ul>{items}</ul></nav>'


# ---------------------------------------------------------------- page

def render(content: dict, key: str, seed: int = 0, style: dict | None = None) -> tuple[str, dict]:
    """Return (html, info). info = {"hero": recipe, "sections": [recipe, ...], "key": key}.
    `style` = directions.resolve_style(...) ({"hue", "fonts"}); defaults to the seed's own."""
    from ..rebuild import mark_svg

    style = style or resolve_style(key, seed)
    d, pal = DIRECTIONS[key], build_palette(key, style["hue"])
    used: set[str] = set()

    def claim(*texts: str) -> list[dict]:
        """Brands these texts name that no earlier text has shown yet (each logo appears once per page)."""
        fresh = [b for b in brands.find(list(texts)) if b["slug"] not in used][: max(0, brands.MAX_MARKS - len(used))]
        used.update(b["slug"] for b in fresh)
        return fresh
    plan = _plan(content)
    name = plan["name"]
    hero_opts = d["hero"]
    recipe = hero_opts[seed % len(hero_opts)]
    mark_name = name or "mark"
    mark = _decor(mark_svg(mark_name, pal["accent"], pal["ink"], 32))
    favicon = "data:image/svg+xml," + quote(mark_svg(mark_name, pal["accent"], pal["ink"], 64))

    recipes = [_pick_recipe(s, i, d["affinity"]) for i, s in enumerate(plan["sections"])]
    hero = _hero(plan, content, d, recipe, pal, seed, claim)  # first, so the hero gets first call on a brand logo
    sections = "".join(_section(s, i, r, i % 2 == 1, pal, seed, claim)
                       for i, (s, r) in enumerate(zip(plan["sections"], recipes)))

    needs = page_needs(content)
    if needs:  # thin source: say what is missing instead of padding the page
        sections += _section({"i": "needs", "title": NEEDS_HEADING, "items": needs, "heads": [""] * len(needs)},
                             len(plan["sections"]), "rules", len(plan["sections"]) % 2 == 1, pal, seed, claim)
    closing = ""
    if plan["buttons"] and name:
        closing = (f'<section class="closing"><div class="wrap"><div class="closing__in"><div><p class="closing__name">{_e(name)}</p>'
                   f'{_actions(plan["buttons"][:1])}</div>{art.ornament_svg(seed, pal["on_accent"])}</div></div></section>')  # primary action only: the ghost link points at a section right above
    header = (f'<header class="hdr hdr--{d["header"]}"><div class="wrap"><div class="site">{_brand(name, mark)}'
              f'{_nav(plan["nav"], "Primary")}</div></div></header>')
    shown = set(plan["buttons"]) | set(plan["nav"])  # a link already in the header or a button is not repeated
    footer = (f'<footer class="foot"><div class="wrap">{_brand(name, mark)}'
              f'{_nav([l for l in plan["links"] if l not in shown], "Footer")}</div></footer>')

    h1_text = plan["h1"] or ""
    desc = h1_text or name or ""
    title = _e(name) + (": " + _e(h1_text.rstrip(".")) if name and h1_text and h1_text.rstrip(".") != name else "") \
        if name else _e(h1_text.rstrip("."))
    og = content["og_image"] or "og.png"
    scheme = "dark" if d["dark"] else "light"
    page = f"""<!doctype html>
<html lang="{content['lang']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="{_e(desc)}">
<meta name="color-scheme" content="{scheme}"><meta name="theme-color" content="{pal['bg']}">
<meta property="og:title" content="{_e(name or h1_text)}"><meta property="og:description" content="{_e(desc)}">
<meta property="og:image" content="{_e(og)}"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/svg+xml" href="{favicon}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{google_fonts_url(key, style)}">
<style>{tokens_css(key, style)}
{css.stylesheet(d, art.grain_url(d["dark"]))}{d['extra']}</style></head>
<body class="d-{key}">
<a class="skip" href="#main">{CHROME_TEXT[0]}</a>
{header}
<main id="main">{hero}{sections}{closing}</main>
{footer}
</body></html>"""
    return page, {"key": key, "hero": recipe, "sections": recipes, **describe(key)}
