"""Empty or placeholder image frames, and hero art pushed below the first screen.

Round 3 blind judging lost five pages to the same thing: an empty dashed box, an empty panel or an empty terminal
where the hero picture should be, or the art sitting under a mostly empty hero. These are static checks over the HTML
(no layout engine), so "below the first screen" is a structural guess: the hero block holds no image while the page
has one further down.
"""
from __future__ import annotations

import re

_STRIP = re.compile(r"<(script|style|template)\b.*?</\1>", re.I | re.S)
_STYLE = re.compile(r"<style\b[^>]*>(.*?)</style>", re.I | re.S)
_MEDIA = re.compile(r"<(img|svg|picture|video|canvas|iframe|object)\b", re.I)
_IMG = re.compile(r"<img\b([^>]*)>", re.I)
_SRC = re.compile(r"""\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)
_SRCSET = re.compile(r"\bsrcset\s*=", re.I)
_FAKE_HOST = re.compile(r"placehold|placeholder|dummyimage|picsum\.photos|fakeimg|lorempixel|via\.placeholder", re.I)
_FIGURE = re.compile(r"<figure\b[^>]*>(.*?)</figure>", re.I | re.S)
_FRAME = r"(?:art|panel|frame|media|photo|visual|image|img|thumb|picture|terminal|screen|console|preview|window)"
_TOKEN = r"(?<![\w-])(?:[\w-]+-)?" + _FRAME + r"(?:-[\w-]+)?(?![\w-])"  # art, hero-art, photo-frame; not cart
_EMPTY_EL = re.compile(r"<(div|figure|span|section|aside|pre|picture)\b([^>]*\bclass\s*=\s*[\"'][^\"']*?"
                       + _TOKEN + r"[^\"']*[\"'][^>]*)>\s*(?:<!--.*?-->\s*)*</\1>", re.I | re.S)
_EMPTY_PRE = re.compile(r"<pre\b[^>]*>\s*(?:<code\b[^>]*>\s*</code>\s*)?</pre>", re.I)
_TEXT = re.compile(r"\b(?:image|photo|picture|img|hero image)\s+placeholder\b|\bplaceholder\s+(?:image|photo|picture)\b"
                   r"|\[\s*(?:image|photo|picture)\s*\]", re.I)
_CSS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_DASHED = re.compile(r"\bborder(?:-[a-z-]+)?\s*:[^;]*\bdashed\b", re.I)
_FRAME_SEL = re.compile(r"\b(?:figure|img|hero)\b|[.#]" + _TOKEN, re.I)
_INLINE_DASHED = re.compile(r"<(\w+)\b[^>]*\bstyle\s*=\s*[\"'][^\"']*\bborder[^\"']*\bdashed\b[^>]*>", re.I)
_HERO_OPEN = re.compile(r"<(?:section|header|div|main)\b[^>]*\bclass\s*=\s*[\"'][^\"']*\bhero\b[^\"']*[\"'][^>]*>", re.I)
_SECTION_OPEN = re.compile(r"<section\b", re.I)
_SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script>", re.I | re.S)
_ID = re.compile(r"""\bid\s*=\s*["']?([\w-]+)""", re.I)
_CLASS = re.compile(r"""\bclass\s*=\s*["']([^"']*)["']""", re.I)
_LIVE = re.compile(r"""\brole\s*=\s*["']?(?:tabpanel|status|log|region|img)\b|\baria-live\b""", re.I)
_PAINTED = re.compile(r"\bbackground(?:-image|-color)?\s*:\s*(?!none|transparent|initial|inherit)[^;]+", re.I)
_NOT_A_FRAME = re.compile(r"<(?:blockquote|pre|code|table|ul|ol|dl|p)\b", re.I)
_HERO_CONTENT = re.compile(r"<(?:img|svg|picture|video|canvas|iframe|object|pre)\b", re.I)
_LATER_ART = re.compile(r"<(?:img|picture|video)\b|<svg\b[^>]*\bclass\s*=\s*[\"'][^\"']*\bart\b", re.I)

EMPTY_DO = ("Put a real photo (a find_images URL with width, height, alt and credit) or the brief's SVG art into this "
            "frame, or delete the frame. Never ship an empty, dashed or placeholder box.")
BELOW_DO = ("Move the image or art into the hero, beside or below the headline, so it shows in the first 900px; the "
            "hero must not be text alone with the picture further down.")


def _snip(text: str, n: int = 90) -> str:
    return re.sub(r"\s+", " ", text).strip()[:n]


def _filled_elsewhere(open_tag: str, scripts: str, css: str) -> bool:
    """An empty element that is still not an empty frame: a script fills it (its id is in a script, or it is a live or
    tab panel), or CSS paints it (a class of it has a background), which is how CSS-drawn art is built."""
    if _LIVE.search(open_tag):
        return True
    ident = _ID.search(open_tag)
    if ident and ident.group(1) in scripts:
        return True
    classes = (_CLASS.search(open_tag) or [None, ""])[1].split()
    for sel, decl in _CSS_RULE.findall(css):
        if _PAINTED.search(decl) and any(re.search(r"\." + re.escape(c) + r"(?![\w-])", sel) for c in classes):
            return True
    return False


def _empty_frames(html: str) -> list[str]:
    body = _STRIP.sub(" ", html)
    scripts = " ".join(_SCRIPT.findall(html))
    css = " ".join(_STYLE.findall(html))
    where: list[str] = []
    for m in _IMG.finditer(body):
        attrs = m.group(1)
        src = _SRC.search(attrs)
        value = next((g for g in src.groups() if g is not None), "").strip() if src else ""
        if (not value and not _SRCSET.search(attrs)) or value == "#" or _FAKE_HOST.search(value):
            where.append(_snip(m.group(0)))
    for m in _FIGURE.finditer(body):
        if not _MEDIA.search(m.group(1)) and not _NOT_A_FRAME.search(m.group(1)) \
                and not _filled_elsewhere(m.group(0)[:m.group(0).index(">") + 1], scripts, css):
            where.append(_snip(m.group(0)))
    for m in (*_EMPTY_EL.finditer(body), *_EMPTY_PRE.finditer(body)):
        if not _filled_elsewhere(m.group(0)[:m.group(0).index(">") + 1], scripts, css):
            where.append(_snip(m.group(0)))
    where += [f'text "{_snip(m.group(0), 40)}"' for m in _TEXT.finditer(re.sub(r"<[^>]+>", " ", body))]
    for sel, decl in _CSS_RULE.findall(css):
        if _DASHED.search(decl) and _FRAME_SEL.search(sel):
            where.append(f"css {_snip(sel, 60)} {{border: dashed}}")
    where += [_snip(m.group(0)) for m in _INLINE_DASHED.finditer(body) if m.group(1).lower() not in ("hr", "input")]
    return list(dict.fromkeys(where))


def _hero_art_below(html: str) -> str | None:
    body = _STRIP.sub(" ", html)
    hero = _HERO_OPEN.search(body)
    if not hero:
        return None
    nxt = _SECTION_OPEN.search(body, hero.end())
    block = body[hero.start():nxt.start() if nxt else len(body)]
    if _HERO_CONTENT.search(block) or not nxt or not _LATER_ART.search(body, nxt.start()):
        return None
    return _snip(hero.group(0))


_BUTTON = re.compile(r"<button\b([^>]*)>(.*?)</button>", re.I | re.S)
_MEDIA_BLOCK = re.compile(r"@media([^{]*)\{((?:[^{}]*\{[^{}]*\})*)[^{}]*\}", re.I)
_NAV = re.compile(r"<(nav|header)\b.*?</\1>", re.I | re.S)
_DISPLAY = re.compile(r"\bdisplay\s*:\s*([\w-]+)", re.I)
MENU_DO = ("Hide the Menu button on desktop: @media (min-width:48rem){.menu-btn{display:none}}, shown only under 48rem; "
           "keep it out of any rule that sets display on button or [class*=btn].")


def _toggle_names(attrs: str, text: str) -> list[str] | None:
    """Selectors naming a nav toggle button (Menu text, or aria-controls + aria-expanded with a menu-ish name), else None."""
    names = [f".{c}" for c in (_CLASS.search(attrs) or [None, ""])[1].split()]
    names += [f"#{m.group(1)}" for m in [_ID.search(attrs)] if m]
    label = re.sub(r"<[^>]+>|\s+", "", text).lower()
    menuish = re.search(r"menu|burger|nav-?toggle", " ".join(names), re.I)
    is_toggle = label in ("menu", "\u2630", "\u2261") or (
        re.search(r"aria-controls", attrs, re.I) and re.search(r"aria-expanded", attrs, re.I) and menuish)
    return names if is_toggle and names else None


def _shown_on_desktop(names: list[str], css: str) -> bool:
    """Static guess: the last display rule naming the toggle outside max-width queries, and no min-width hide."""
    classes = " ".join(n[1:] for n in names if n.startswith("."))
    subs = [v for v in re.findall(r"""\[class\*=["']?([\w-]+)""", css) if v in classes]  # [class*=btn] hits menu-btn
    own = re.compile("|".join(re.escape(n) + r"(?![\w-])" for n in names), re.I)
    attr = re.compile(r"""(?<!:where\()\[class\*=["']?(?:""" + "|".join(map(re.escape, subs)) + ")", re.I) if subs else None

    def hit(sel: str) -> bool:  # a :where() rule has no specificity, so it never beats the page's own .menu-btn
        return bool(own.search(sel) or (attr and attr.search(sel) and not sel.lstrip().startswith(":where(")))

    state = "shown"
    for query, block in _MEDIA_BLOCK.findall(css):
        if re.search(r"min-width", query, re.I):
            for sel, decl in _CSS_RULE.findall(block):
                d = _DISPLAY.search(decl)
                if d and d.group(1).lower() == "none" and hit(sel):
                    return False
    for sel, decl in _CSS_RULE.findall(_MEDIA_BLOCK.sub(" ", css)):
        d = _DISPLAY.search(decl)
        if d and hit(sel):
            state = "hidden" if d.group(1).lower() == "none" else "shown"
    return state == "shown"


def _menu_beside_nav(html: str) -> str | None:
    """A Menu toggle that stays visible at desktop width next to a nav that already shows its links (round 4)."""
    body = _STRIP.sub(" ", html)
    if not any(len(re.findall(r"<a\b", n.group(0), re.I)) >= 3 for n in _NAV.finditer(body)):
        return None
    css = " ".join(_STYLE.findall(html))
    for m in _BUTTON.finditer(body):
        names = _toggle_names(m.group(1), m.group(2))
        if names and _shown_on_desktop(names, css):
            return _snip(m.group(0))
    return None


def frame_findings(html: str) -> list[dict]:
    """[{rule, where, do, css}] for empty or placeholder image frames and for hero art likely below the first screen."""
    html = html or ""
    out = []
    empty = _empty_frames(html)
    if empty:
        out.append({"rule": "empty-frame", "where": "; ".join(empty[:2]), "do": EMPTY_DO, "css": None})
    below = _hero_art_below(html)
    if below:
        out.append({"rule": "hero-art-below-fold", "where": below, "do": BELOW_DO, "css": None})
    menu = _menu_beside_nav(html)
    if menu:
        out.append({"rule": "menu-beside-nav", "where": menu, "do": MENU_DO,
                    "css": "@media (min-width:48rem){.menu-btn{display:none!important}}"})
    return out


def frame_failed(html: str) -> list[dict]:
    """The same findings in the {id, message, fix} shape of failed design checks."""
    names = {"empty-frame": "Empty or placeholder image frame", "hero-art-below-fold": "Hero art likely below the first 900px",
             "menu-beside-nav": "Menu button visible beside the desktop nav links"}
    return [{"id": f["rule"], "message": f"{names[f['rule']]}: {f['where']}", "fix": f["do"]} for f in frame_findings(html)]
