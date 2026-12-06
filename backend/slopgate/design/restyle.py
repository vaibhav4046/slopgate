"""Restyle in place: keep a page's own markup and words, re-theme it to a design direction, fix what lint flags.

Unlike rebuild_html (which lays the page's statements out again from scratch) this keeps the original DOM: every
section, button, link, form and inline SVG stays where it was, and every word on the page is one the source had.
It does four things to it:

1. removes unsourced claims only (fake testimonials, made-up counts, "trusted by" logo rows, product superlatives);
2. re-themes it: the direction's fonts, its palette (colours remapped in OKLCH, contrast order kept), type scale
   and radii are written into the page's own CSS (design/restyle_css.py);
3. fixes what the design linter flags with minimal DOM edits (lang, landmarks, skip link, heading order, emoji ->
   drawn icons) and one appended override stylesheet (<style id="slopgate-restyle">);
4. never hides content: no element starts at opacity 0, nothing waits for JavaScript (the hosted preview runs with
   script-src 'none'); <script> tags are kept as they were.

Element indices: _Scan numbers start tags exactly like lint's parser, so lint.Doc node N is _Scan element N.
"""
from __future__ import annotations

import html as htmlmod
import re
from collections import Counter

from ..gate.ledger import TRUST
from .content import _FACT, _MODIFIERS, _PLACE, _QUOTE, NEEDS, _banned, _why_dropped, extract
from .lint import Doc
from .restyle_css import ColorMap, Ctx, KeepColors, first_family, rewrite_css, rewrite_inline
from .restyle_dom import _Scan, _anc, _apply, _attr_rx, _desc, _hidden_mock, _tag
from .restyle_fix import _overrides
from .restyle_own import OWN, SVG_ATTRS, own_font_url, own_fonts, own_palette, page_stacks, pick_key, rank, source_look

_KEEP = {"a", "button", "form", "input", "select", "textarea", "label", "h1", "nav", "header", "footer", "main"}
_SKIP_IN = ("nav", "header", "footer", "form", "svg", "head", "script", "style", "template", "title", "noscript")
_META = {"svg", "head", "script", "style", "template", "title", "noscript", "textarea", "option"}
_CONTAINER = {"section", "main", "body", "html", "article", "#root"}
_STATNUM = re.compile(r"\d[\d,.]*\s*(?:\+|[km]\b|%|★|x\b)|★|\b\d\.\d\s*(?:/\s*5|stars?|rating)|\b\d{1,3}(?:,\d{3})+\b", re.I)
_JOIN = re.compile(r"\bjoin(?:ed)?\s+(?:over|more than)\s+\d", re.I)
_SUP = re.compile(r"\b(?:the (?:best|only|leading|ultimate|#1|number one|most (?:powerful|advanced|trusted|popular|loved))\b|"
                  r"#1\b|number one\b|world'?s (?:best|first|leading|most)\b|industry[- ]leading|top[- ]rated|award[- ]winning|10x\b)",
                  re.I)
_PRODUCT = re.compile(r"\b(?:app|tool|platform|software|service|solution|product|way|choice|we|our)\b", re.I)
_BRAG = re.compile(r"\bin the (?:world|country|universe|business|industry)\b|\bever\b|\banywhere\b", re.I)
_SENT = re.compile(r"[^.!?]+(?:[.!?]+[\"”’)]*|$)\s*")
_EMO = re.compile("[\U0001F000-\U0001FAFF☀-➿⭐][️‍\U0001F3FB-\U0001F3FF\U0001F000-\U0001FAFF☀-➿]*")
CHROME_TEXT = ("Skip to content",)  # same fixed string the rebuild renderer may add (render.CHROME_TEXT)

_ICONS = {
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    "star": '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.8z" fill="currentColor"/>',
    "cross": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
    "bolt": '<path d="M13 2.5L5 13.5h6l-1 8 8-11h-6z" fill="currentColor"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2" fill="currentColor"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" fill="none" stroke="currentColor" stroke-width="2"/>',
    "arrow": '<path d="M6 18L18 6M9 6h9v9" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>',
    "home": '<path d="M4 11l8-7 8 7v9h-5.5v-6h-5v6H4z" fill="currentColor"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15zM10 20.5h4" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>',
    "door": '<rect x="6" y="3" width="12" height="18" rx="1" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="14.5" cy="12" r="1.3" fill="currentColor"/>',
    "pin": '<path d="M12 21s-6.5-6.2-6.5-11a6.5 6.5 0 0 1 13 0c0 4.8-6.5 11-6.5 11z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="10" r="2.2" fill="currentColor"/>',
    "clock": '<circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 7.5V12l3 2" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
    "calendar": '<rect x="4" y="5.5" width="16" height="14.5" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4" stroke="currentColor" stroke-width="2"/>',
    "chat": '<path d="M4 5.5h16v10H10l-4.5 4v-4H4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
    "chart": '<path d="M5 20V12M10 20V6M15 20v-9M20 20V9" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>',
    "paw": '<ellipse cx="12" cy="16" rx="4.2" ry="3.6" fill="currentColor"/><circle cx="6.5" cy="10.5" r="2" fill="currentColor"/><circle cx="17.5" cy="10.5" r="2" fill="currentColor"/><circle cx="9.5" cy="6.5" r="2" fill="currentColor"/><circle cx="14.5" cy="6.5" r="2" fill="currentColor"/>',
    "heart": '<path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.6 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z" fill="currentColor"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6" fill="none" stroke="currentColor" stroke-width="2"/><path d="M15 15l5 5" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>',
    "shield": '<path d="M12 3l7 3v5.5c0 4.5-3 7.8-7 9.5-4-1.7-7-5-7-9.5V6z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
    "coin": '<circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 7v10M9.5 9.5h4a1.5 1.5 0 0 1 0 3h-3a1.5 1.5 0 0 0 0 3h4" fill="none" stroke="currentColor" stroke-width="1.8"/>',
    "phone": '<rect x="7" y="3" width="10" height="18" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M11 17.5h2" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
    "dots": '<circle cx="7" cy="12" r="2.2" fill="currentColor"/><circle cx="12" cy="7" r="2.2" fill="currentColor"/><circle cx="17" cy="12" r="2.2" fill="currentColor"/>',
    "ring": '<circle cx="12" cy="12" r="6.5" fill="none" stroke="currentColor" stroke-width="2.4"/>',
    "diamond": '<path d="M12 4l8 8-8 8-8-8z" fill="currentColor"/>',
    "square": '<rect x="5.5" y="5.5" width="13" height="13" rx="1.5" fill="none" stroke="currentColor" stroke-width="2.4"/>',
    "bars": '<path d="M5 7h14M5 12h10M5 17h12" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>',
}
_EMOJI_ICON = {c: k for k, cs in {
    "check": "✓✔☑✅", "star": "★⭐🌟", "cross": "✗✘❌❎", "bolt": "⚡", "lock": "🔒🔐🔑", "arrow": "🚀➡↗📤",
    "home": "🏠🏡🏘", "bell": "🔔", "door": "🚪", "pin": "📍🗺🧭", "clock": "⏰⏱⌛⏳🕐🕑🕒🕓🕔🕕🕖🕗🕘🕙🕚🕛",
    "calendar": "📅📆🗓", "chat": "💬🗨📣📢", "chart": "📊📈📉", "paw": "🐾🐕🐶🦮🐩", "heart": "❤♥💖💚💙🧡💛💜",
    "search": "🔍🔎", "shield": "🛡", "coin": "💰💵💳💲", "phone": "📱📲", "dots": "✨",
}.items() for c in cs}
_ABSTRACT = ("ring", "diamond", "square", "bars", "dots")


# ---------------------------------------------------------------- claims

def _protected(n) -> bool:
    return n.tag in _KEEP or any(c.tag in _KEEP for c in _desc(n))


def _logoish(c) -> bool:
    t = c.full_text()
    if c.tag in ("img", "svg", "picture"):
        return True
    if not t:
        return any(x.tag in ("img", "svg") for x in _desc(c))
    return len(t.split()) <= 3 and not any(x.tag in ("p", "h2", "h3", "h4") for x in _desc(c))


def _climb(n, ok) -> object:
    cur = n
    while cur.parent is not None and cur.parent.tag not in _CONTAINER and not _protected(cur.parent) and ok(cur, cur.parent):
        cur = cur.parent
    return cur


def _superlative(t: str, name: str) -> bool:
    """A best/#1/leading claim about the product itself (not "the best time to visit"); facts and places stay."""
    return bool(_SUP.search(t) and (_PRODUCT.search(t) or _BRAG.search(t) or (name and name.lower() in t.lower()))
                and not (_FACT.search(t) or _PLACE.search(t)))


def _claims(d: Doc, name: str = "") -> dict:
    """{node idx: (reason, text)} for whole elements that are unsourced claims."""
    body = [n for n in d.nodes if n.is_inside("body") and not n.is_inside(*_SKIP_IN) and n.tag not in _SKIP_IN
            and not _hidden_mock(n)]
    picks: dict[int, tuple[str, str]] = {}
    quotes = {id(n) for n in body if n.tag == "blockquote" or (len(n.full_text()) <= 400 and (
        _QUOTE.search(n.full_text()) or (re.search("[“”]", n.full_text()) and re.search(r"[—–]\s*[A-Z]", n.full_text()))))}
    for n in body:
        if id(n) in quotes and not any(id(c) in quotes for c in _desc(n)):
            top = _climb(n, lambda c, p: len(p.full_text()) <= len(c.full_text()) + 80)
            if not _protected(top):
                picks[top.idx] = ("unattributed testimonial", top.full_text())
    for n in body:
        own = re.sub(r"\s+", " ", n.text).strip()
        if own and TRUST.search(own) and len(n.full_text().split()) <= 14 and not (_FACT.search(own) or _PLACE.search(own)):
            p = n.parent
            sibs = [c for c in p.children if c is not n and c.tag not in ("script", "style")]
            if sibs and p.tag not in _CONTAINER and not _protected(p) and all(_logoish(c) for c in sibs):
                picks[p.idx] = ('"trusted by" logo row with no source', p.full_text())
            elif not _protected(n):
                picks[n.idx] = ("unsourced stat or social proof", n.full_text())
    banned = _banned()
    stats = {id(n) for n in body if 0 < len(n.full_text().split()) <= 8 and _STATNUM.search(n.full_text())
             and not (_FACT.search(n.full_text()) or _PLACE.search(n.full_text()))
             and _why_dropped(n.full_text(), banned) == "unsourced stat or social proof"}
    for n in body:
        if id(n) in stats and not any(id(c) in stats for c in _desc(n)):
            top = _climb(n, lambda c, p: len(p.full_text().split()) <= 8 and len(_STATNUM.findall(p.full_text())) == 1)
            if not _protected(top):
                picks.setdefault(top.idx, ("unsourced stat or social proof", top.full_text()))
    for n in body:  # a block that is nothing but one superlative sentence
        t = re.sub(r"\s+", " ", n.full_text()).strip()
        if n.tag in ("p", "li", "small", "span", "strong", "figcaption") and t and len(_SENT.findall(t)) == 1 \
                and len(t.split()) <= 20 and _superlative(t, name) and not _protected(n) \
                and not any(a.idx in picks for a in [n, *n.ancestors()]):
            picks[n.idx] = ("unproven superlative", t)
    return _prune(d, picks)


def _prune(d: Doc, picks: dict) -> dict:
    """Containers left with nothing but removed children (or only a heading) go too."""
    gone = lambda n: any(a.idx in picks for a in [n, *n.ancestors()])  # noqa: E731
    changed = True
    while changed:
        changed = False
        for idx in list(picks):
            p = d.nodes[idx - 1].parent
            if p is None or p.tag in _CONTAINER - {"section", "article"} or _protected(p) or p.idx in picks:
                continue
            left = [n for n in _desc(p) if n.text.strip() and not gone(n)]
            if all(n.tag in ("h2", "h3", "h4") or n.is_inside("h2", "h3", "h4") for n in left) and \
                    (p.tag in ("section", "article") or not left):
                picks[p.idx] = (picks[idx][0], p.full_text())
                changed = True
    return {i: v for i, v in picks.items() if not any(a.idx in picks for a in d.nodes[i - 1].ancestors())}


def _text_edits(src: str, scan: _Scan, d: Doc, gone: list, name: str, removed: list) -> tuple[list, int]:
    """Sentence-level claim removal, hype-word deletion and emoji -> drawn icons, inside text runs."""
    edits, words, icons = [], Counter(), 0
    for s, e, el in scan.texts:
        tags = {el.tag, *(a.tag for a in _anc(el))}
        if any(a <= s < b for a, b in gone) or tags & _META:
            continue
        node = d.nodes[el.idx - 1] if el.idx <= len(d.nodes) else None
        raw = src[s:e]
        if raw.startswith("&"):
            ch = htmlmod.unescape(raw)
            if _EMO.fullmatch(ch) and not _sole(node, ch):
                edits.append((s, e, _icon(ch)))
                icons += 1
            continue
        if node is not None and not _hidden_mock(node) and not tags & set(_SKIP_IN):
            edits += _sentence_edits(raw, s, node, name, removed)
            for m in _MODIFIERS.finditer(raw):
                if _attributive(raw, m, name):
                    edits.append((s + m.start(), s + m.end(), ""))
                    words[m.group(0).strip().lower()] += 1
        for m in _EMO.finditer(raw):
            if not _sole(node, m.group(0)):
                edits.append((s + m.start(), s + m.end(), "".join(_icon(c) for c in m.group(0) if c in "★⭐")
                                                         or _icon(m.group(0))))
                icons += 1
    removed += [{"text": w, "reason": f"unproven superlative (hype word deleted {n}x; the sentence stays)"} for w, n in words.items()]
    return edits, icons


def _sole(node, emoji: str) -> bool:
    """An emoji that is a link's or button's whole name stays (an aria-hidden icon would leave it nameless)."""
    if node is None:
        return False
    host = next((a for a in [node, *node.ancestors()] if a.tag in ("a", "button", "label", "option", "textarea")), None)
    return host is not None and not _EMO.sub("", host.full_text()).strip()


def _attributive(raw: str, m: re.Match, name: str) -> bool:
    after = raw[m.end():m.end() + 1]
    prev = re.search(r"(\S+)\s*$", raw[:m.start()])
    if not after.isalpha() or not prev or m.group(0).strip().lower() in name.lower():
        return False
    pw = prev.group(1).lower()
    if pw[-1] in ".!?:,;" or pw in ("is", "are", "be", "was", "were", "feels", "looks", "stays", "so", "very", "more",
                                    "most", "and", "or", "but", "&amp;"):
        return False
    return pw not in ("a", "an") or (pw == "an") == (after.lower() in "aeiou")


def _sentence_edits(raw: str, s: int, node, name: str, removed: list) -> list:
    if node.tag not in ("p", "li", "dd", "span", "div", "figcaption", "small", "strong", "em", "h2", "h3", "h4"):
        return []
    sents = [m for m in _SENT.finditer(raw) if m.group(0).strip()]
    out = []
    for m in sents:
        t = m.group(0).strip()
        fact = _FACT.search(t) or _PLACE.search(t)
        why = ("unsourced stat or social proof" if (TRUST.search(t) or _JOIN.search(t)) and not fact else
               "unproven superlative" if _superlative(t, name) else None)
        if why and len(sents) > 1 and sum(len(x.group(0).split()) >= 3 for x in sents if x is not m) >= 1:
            out.append((s + m.start(), s + m.end(), ""))
            removed.append({"text": t, "reason": why})
    return out


def _icon(ch: str) -> str:
    base = ch.replace("️", "")[:1]
    kind = _EMOJI_ICON.get(base) or _ABSTRACT[ord(base) % len(_ABSTRACT)]
    return (f'<svg class="sg-ico" viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" focusable="false">'
            f'{_ICONS[kind]}</svg>')


# ---------------------------------------------------------------- structure: head, landmarks, headings

def _is_banner(n) -> bool:
    return n.tag in ("nav", "header") or bool(re.search(r"\b(?:nav|navbar|header|topbar|masthead|site-head)\b",
                                                           n.attrs.get("class", "") + " " + n.attrs.get("id", ""), re.I))


def _is_footer(n) -> bool:
    return n.tag == "footer" or bool(re.search(r"\b(?:footer|site-foot)\b", n.attrs.get("class", "") + " " + n.attrs.get("id", ""), re.I))


def _content_kids(body):
    cont = body
    while True:
        kids = [c for c in cont.children if c.tag not in ("script", "style", "noscript", "template", "link", "meta")]
        if len(kids) == 1 and kids[0].tag == "div" and kids[0].children:
            cont = kids[0]
            continue
        return kids


def _description(d: Doc, content: dict) -> str:
    banned = _banned()
    h1 = next((n for n in d.find("h1") if not d.hidden(n)), None)
    for p in d.find("p"):
        if h1 is not None and p.idx < h1.idx or p.is_inside("nav", "footer", "form") or _hidden_mock(p):
            continue
        first = _SENT.match(p.full_text() + " ")
        t = first.group(0).strip() if first else ""
        if 8 <= len(t.split()) <= 40 and _why_dropped(t, banned) is None and not _MODIFIERS.search(t):
            return t
    return (content.get("headline") or (h1.full_text() if h1 is not None else "")).strip()


def _structure(src: str, scan: _Scan, d: Doc, fix: set, content: dict, font_url: str, gone_idx: set):
    """Head tags, landmarks, skip link and heading levels. Returns (edits, notes, CSS heading-selector map)."""
    els, nodes, tags, notes, edits = scan.els, d.nodes, {}, [], []
    first = {t: next((e for e in els if e.tag == t), None) for t in ("html", "head", "body")}
    if first["html"] is not None and not first["html"].attrs.get("lang", "").strip():
        tags.setdefault(first["html"].idx, {"attrs": {}})["attrs"]["lang"] = content.get("lang") or "en"
        notes.append("lang")
    metas, bits = [e for e in els if e.tag == "meta"], []
    vp = next((e for e in metas if e.attrs.get("name", "").lower() == "viewport"), None)
    if vp is None or "viewport-meta" in fix:  # missing, or it blocks zoom
        if vp is None:
            bits.append('<meta name="viewport" content="width=device-width,initial-scale=1">')
        else:
            tags.setdefault(vp.idx, {"attrs": {}})["attrs"]["content"] = "width=device-width,initial-scale=1"
        notes.append("viewport")
    if not any(e.attrs.get("name", "").lower() == "description" and e.attrs.get("content", "").strip() for e in metas):
        desc = _description(d, content)
        if desc:
            bits.append(f'<meta name="description" content="{htmlmod.escape(desc)}">')
            notes.append("description")
    if not any(e.attrs.get("property", "").lower() == "og:image" for e in metas):
        bits.append('<meta property="og:image" content="og.svg">')
        notes.append("og")
    links = [e for e in els if e.tag == "link" and "fonts.googleapis.com/css" in e.attrs.get("href", "")] if font_url else []
    for e in links:
        tags.setdefault(e.idx, {"attrs": {}})["attrs"]["href"] = font_url
    if font_url and not links:
        bits.append('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" '
                    f'href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="{htmlmod.escape(font_url)}">')
    bits.append('<style id="slopgate-restyle"></style>')
    at = src.lower().find("</head>")
    edits.append((at if at >= 0 else (first["body"].start if first["body"] else 0),) * 2 + ("".join(bits),))
    marks, target = _landmarks(d, els, nodes, tags, gone_idx, notes)
    if "skip-link" in fix and first["body"] is not None and target:
        edits.append((first["body"].open_end, first["body"].open_end, f'<a class="sg-skip" href="#{target}">{CHROME_TEXT[0]}</a>'))
        notes.append("skip")
    edits += marks
    head_map = _headings(src, d, els, fix, tags, edits, notes)
    edits += [(els[i - 1].start, els[i - 1].open_end, _tag(els[i - 1].raw, **kw)) for i, kw in tags.items()]
    return edits, notes, head_map


def _landmarks(d: Doc, els: list, nodes: list, tags: dict, gone_idx: set, notes: list):
    mains = [n for n in nodes if n.tag == "main" or n.attrs.get("role") == "main"]
    body = next((n for n in nodes if n.tag == "body"), None)
    if len(mains) == 1:
        if not mains[0].attrs.get("id"):
            tags.setdefault(mains[0].idx, {"attrs": {}})["attrs"]["id"] = "main"
        return [], mains[0].attrs.get("id") or "main"
    if mains or body is None:
        return [], None
    kids = [k for k in _content_kids(body) if k.idx not in gone_idx]
    i, j = 0, len(kids)
    while i < j and _is_banner(kids[i]):
        i += 1
    while j > i and _is_footer(kids[j - 1]):
        j -= 1
    if i >= j:
        return [], None
    if i == 0 and j - i >= 2 and any(x.tag == "h1" for x in [kids[0], *_desc(kids[0])]) \
            and not any(n.tag == "header" or n.attrs.get("role") == "banner" for n in nodes):
        i = 1  # no nav: the hero that holds the h1 is the page's header
    contents = ' style="display:contents"' if re.search(r"body\s*>", d.css_raw) or \
        (d.get(body, "display", inherit=False) or "") in ("flex", "grid") else ""
    out = []
    if i and not any(n.tag == "header" or n.attrs.get("role") == "banner" for n in nodes):
        out += [(els[kids[0].idx - 1].start, els[kids[0].idx - 1].start, '<header style="display:contents">'),
                (els[kids[i - 1].idx - 1].end, els[kids[i - 1].idx - 1].end, "</header>")]
    out += [(els[kids[i].idx - 1].start, els[kids[i].idx - 1].start, f'<main id="main"{contents}>'),
            (els[kids[j - 1].idx - 1].end, els[kids[j - 1].idx - 1].end, "</main>")]
    if j < len(kids) and not any(n.tag == "footer" or n.attrs.get("role") == "contentinfo" for n in nodes):
        out += [(els[kids[j].idx - 1].start, els[kids[j].idx - 1].start, '<footer style="display:contents">'),
                (els[kids[-1].idx - 1].end, els[kids[-1].idx - 1].end, "</footer>")]
    notes.append("main")
    return out, "main"


def _headings(src: str, d: Doc, els: list, fix: set, tags: dict, edits: list, notes: list) -> dict:
    """h1 then h3 with no h2 anywhere: move every heading below h1 up one level (and their CSS selectors)."""
    hs = [n for n in d.nodes if re.fullmatch(r"h[1-6]", n.tag) and n.is_inside("body")]
    levels = {int(n.tag[1]) for n in hs}
    if "heading-order" in fix and 2 in levels:
        return _mock_headings(src, d, els, hs, tags, edits, notes)
    if "heading-order" not in fix or 1 not in levels or 2 in levels or 3 not in levels:
        return {}
    for n in hs:
        k = int(n.tag[1])
        if k >= 3:
            el = els[n.idx - 1]
            tags.setdefault(n.idx, {"attrs": {}})["rename"] = f"h{k - 1}"
            close = src.rfind("</", el.start, el.end)
            if close > el.start and re.match(rf"</h{k}\s*>", src[close:el.end], re.I):
                edits.append((close, el.end, f"</h{k - 1}>"))
    notes.append("headings")
    return {"h2": "h2.sg-was-h2", **{f"h{k}": f"h{k - 1}" for k in range(3, 7) if k in levels}}


def _mock_headings(src: str, d: Doc, els: list, hs: list, tags: dict, edits: list, notes: list) -> dict:
    """The page has a real outline; a heading that skips a level inside an aria-hidden mockup is decoration, so it
    becomes a <div class="sg-hN"> (screen readers never saw it). "+" in the map: CSS selectors get a .sg-hN copy."""
    out, prev = {}, 0
    for n in (n for n in hs if not d.hidden(n)):
        k = int(n.tag[1])
        if prev and k - prev > 1 and _hidden_mock(n):
            el = els[n.idx - 1]
            tags.setdefault(n.idx, {"attrs": {}}).update(rename="div", classes=(f"sg-h{k}",))
            close = src.rfind("</", el.start, el.end)
            if close > el.start and re.match(rf"</h{k}\s*>", src[close:el.end], re.I):
                edits.append((close, el.end, "</div>"))
            out[f"h{k}"] = f"+.sg-h{k}"
            continue
        prev = k
    if out:
        notes.append("mock-headings")
    return out


# ---------------------------------------------------------------- CSS pass

def _set(raw: str, name: str, fn) -> str:
    m = _attr_rx(name).search(raw)
    if not m:
        return raw
    old = htmlmod.unescape(next((g for g in m.groups()[2:] if g is not None), ""))
    new = fn(old)
    return raw if new == old else raw[:m.start(2)] + '"' + htmlmod.escape(new.replace('"', "'"), quote=False) + '"' + raw[m.end(2):]


def _css_pass(src: str, ctx: Ctx) -> str:
    scan, edits = _Scan(src), []
    for el in scan.els:
        if el.tag == "style" and el.attrs.get("id") != "slopgate-restyle":
            close = src.lower().rfind("</style", el.open_end, el.end)
            b = close if close >= 0 else el.end
            edits.append((el.open_end, b, rewrite_css(src[el.open_end:b], ctx)))
        new = _set(el.raw, "style", lambda v: rewrite_inline(v, ctx))
        if el.tag == "svg" or any(a.tag == "svg" for a in _anc(el)):
            for name in SVG_ATTRS:
                new = _set(new, name, lambda v: ctx.cmap.value(v, "fill"))
        if el.tag == "meta" and el.attrs.get("name", "").lower() == "theme-color":
            new = _set(new, "content", lambda v: ctx.cmap.value(v, "color"))
        if el.tag == "meta" and el.attrs.get("name", "").lower() == "color-scheme":
            new = _set(new, "content", lambda v: ctx.scheme)
        if new != el.raw:
            edits.append((el.start, el.open_end, new))
    return _apply(src, edits)


def _widths(d: Doc) -> dict:
    """More than two container widths: fold each extra one into the nearer of the widest and the most used."""
    cnt = Counter()
    for r in d.rules:
        raw = r.decls.get("max-width", ("",))[0]
        ln = d.length(raw) if raw and r.media_ok and "var(" not in raw and "ch" not in raw else None
        if ln and ln[1] >= 560:
            cnt[round(ln[1])] += 1
    if len(cnt) <= 2:
        return {}
    big = max(cnt)
    second = max((w for w in cnt if w != big), key=lambda w: (cnt[w], w))
    return {w: f"{min((big, second), key=lambda k: abs(k - w))}px" for w in cnt if w not in (big, second)}


def _context(d: Doc, key: str, style: dict, pal: dict, fix: set, head_map: dict, look: dict, fmap: dict, base: str) -> Ctx:
    from .directions import DIRECTIONS, font_stack
    body = next((n for n in d.nodes if n.tag == "body"), None)
    fam = d.get(body, "font-family") if body is not None else None
    own = key == "own"
    cmap = KeepColors() if own else ColorMap(look["uses"], look["bg"], look["ink"], pal)
    weights = [] if own else [int(w) for w in re.findall(r"\d{3}", style["fonts"]["display"][2])] or [400]
    renames = {k: f"sg-lift{i}" for i, k in enumerate(d.keyframes) if re.search(r"bounce|elastic|spring", k, re.I)} \
        if "bounce-easing" in fix else {}
    dark = look["dark"] if own else DIRECTIONS[key]["dark"]
    return Ctx(cmap, key, {} if own else {r: font_stack(style["fonts"][r]) for r in ("display", "body")},
               first_family(fam) if fam else None, weights, fix, head_map=head_map,
               widths=_widths(d) if "grid-alignment" in fix else {},
               root_vars={k: cmap.value(v, k) for k, v in d.vars_of(d.top).items()}, renames=renames,
               scheme="dark" if dark else "light", base=base if own else "", font_map=fmap)


# ---------------------------------------------------------------- report

def _orig_fonts(d: Doc) -> dict:
    return {first_family(s): s.split(",")[0].strip().strip("\"'") for s in page_stacks(d)}


def _fixed(ctx: Ctx, d0: Doc, style: dict, label: str, notes: list, icons: int, olog: Counter) -> list[str]:
    disp, body, c = style["fonts"]["display"][0], style["fonts"]["body"][0], ctx.log
    names = _orig_fonts(d0)
    old = [names.get(f, f) for f in sorted(ctx.fonts_seen)]
    head = [w for w, k in (("lang", "lang"), ("a zoomable viewport", "viewport"), ("a meta description", "description"),
                                ("a share-image tag (og.svg)", "og")) if k in notes]
    if ctx.own:
        fm = ctx.font_map
        swap = [f for f in sorted(ctx.fonts_seen) if len(fm.get(f, ())) == 3]
        fold = [f for f in sorted(ctx.fonts_seen) if len(fm.get(f, ())) == 4]
        lines = [f"Swapped the overused {'/'.join(names.get(f, f) for f in swap)} for "
                 f"{'/'.join(dict.fromkeys(fm[f][0] for f in swap))} (the same kind of face)" if swap
                 else "Kept your fonts (none is on the overused list)",
                 "Kept your colours and your " + ctx.scheme + " background; only text that failed contrast was changed"]
        lines += [f"Set {names.get(f, f)} text in {fm[f][0]}, so the page uses two font families" for f in fold]
    else:
        lines = [f"Swapped {'/'.join(old)} for {disp}/{body}" if old else f"Set headings in {disp} and text in {body}",
                 f"Re-coloured {len(ctx.cmap.cache)} colours to the {label} palette, keeping their light-to-dark order"]
    scale = "a modular type scale" if ctx.own else f"the {label} type scale"
    table = [
        (c["sizes"], f"Snapped {c['sizes']} font sizes to {scale}"),
        (c["radii"], f"Set {c['radii']} corner radii to the {label} radius tokens"),
        (c["dark_mode"], f"Dropped the page's separate dark-mode colours (contrast is now fixed for one {ctx.scheme} scheme)"),
        (icons, f"Replaced {icons} emoji icons with drawn icons"),
        (olog["sg-b"], "Raised body text to 16px"), (olog["sg-t"], f"Raised {olog['sg-t']} tiny labels to 12px"),
        (olog["sg-tap"], f"Made {olog['sg-tap']} buttons and links at least 44px tall"),
        (olog["sg-lh"] + olog["sg-hl"], "Set body line-height to 1.6 and large headings to 1.1"),
        (olog["sg-ll"] + olog["sg-mr"], "Kept paragraphs between 45 and 70 characters per line"),
        (olog["sg-h1"] + olog["sg-sub"], "Made the headline the largest text on the page"),
        (olog["sg-h1f"], "Sized the headline to wrap to four lines at most, keeping the hero buttons in the first screen"),
        (olog["sg-eb"], "Toned down the label above the headline (text kept; no capitals, tracking or pill)"),
        (olog["sg-lead"], f"Varied {olog['sg-lead']} rows of identical cards: square corners, the first card leads"),
        (olog["sg-sec"], "Gave every section the same vertical rhythm"),
        (olog["sg-ht"], "Gave the hero room above the headline and below"),
        (olog["sg-st"], "Added a staggered hero entrance (movement only: nothing starts hidden)"),
        (olog["scroll"], "Added a scroll reveal behind @supports (movement only)"),
        (olog["reveal"] + c["fade_in"], "Removed fade-ins that started at opacity 0 (content no longer waits for JavaScript)"),
        (olog["contrast"], f"Fixed {olog['contrast']} text colours to reach WCAG AA contrast"),
        (olog["solid"], f"Gave {olog['solid']} gradient buttons a solid fill so their label stays readable"),
        (c["durations"], "Kept animation and transition durations within 150-700 ms"),
        (c["loops"], f"Stopped {c['loops']} extra endless animations"), (c["easing"], "Replaced bouncy easing with an ease-out"),
        (c["transitions"] + c["keyframes"], "Animations move transform and opacity only (no layout properties)"),
        (c["logical"], "Moved left/right spacing to logical properties"), (c["spacing"], "Snapped spacing to a 4px grid"),
        (c["containers"], "Aligned the page to two container widths"),
        (c["widths"], "Replaced fixed pixel widths with min(100%, width)"),
        (c["fallbacks"], "Added plain colour fallbacks before color-mix()"),
        (c["glow"], "Replaced coloured glow shadows with a neutral shadow"), (c["gradtext"], "Gradient text is now one solid colour"),
        (c["blobs"], "Softened the translucent colour glow behind the hero"),
        (c["focus"], "Mouse focus stays quiet; keyboard focus is always visible"),
        (olog["states"], "Buttons now have hover, pressed and keyboard-focus states"),
        (head, f"Added {', '.join(head)} in <head>"),
        ("main" in notes or "skip" in notes, "Added a main landmark and a skip link"),
        ("headings" in notes, "Renumbered headings so no level is skipped"),
        ("mock-headings" in notes, "Decorative headings inside the hidden mockup are now plain blocks (same look, no skipped level)"),
        (olog["sg-left"], "Left-aligned the hero on the page's own container edge (it was centred over two buttons)"),
        (olog["sg-prox"], f"Gave {olog['sg-prox']} sections more room above them so their lists read as one group"),
        (True, "Added visible keyboard focus, a reduced-motion switch and high-contrast support"),
    ]
    return [re.sub(r"\b(1 (?:\w+ )??\w+?)s\b(?! and)", r"\1", t) for t in lines + [text for n, text in table if n]]


def _needs(d: Doc, content: dict, removed: list, after: dict, notes: list, own: bool = False) -> list[str]:
    out = []
    if not content.get("visual"):
        out.append(NEEDS["visual"])
    dead = sorted({re.sub(r"\s+", " ", n.full_text())[:30] or "(no text)" for n in d.find("a")
                   if "href" in n.attrs and re.fullmatch(r"#|\s*|javascript:.*", n.attrs["href"].strip(), re.I)})
    if dead:
        out.append(f'{len(dead)} links go nowhere (href="#"): {", ".join(dead[:6])}. Add the real addresses; restyle never invents them.')
    claims = [r for r in removed if not r["reason"].startswith("unproven superlative (hype")]
    if claims:
        out.append(f"Removed {len(claims)} claims with no source (testimonials, counts, logo rows). If one is real, "
                   "put it back with its source: a named customer, a link or a date.")
    buzz = next((f["evidence"] for f in after["failed"] if f["id"] == "buzzwords"), None)
    if buzz:
        out.append(f"The copy still uses generic phrases ({', '.join(buzz[:4])}): rewrite them in your own words; restyle does not write copy.")
    if any("alt" not in n.attrs for n in d.find("img")):
        out.append("Some images have no alt text: describe what each one shows.")
    if "og" in notes:
        out.append(NEEDS["og"])
    left = {f["id"] for f in after["failed"]} & {"ai-palette", "gradient-text", "glow-shadow"}
    if own and left:
        out.append(f"Your colours were kept, and the linter still reads them as generated ({', '.join(sorted(left))}). "
                   "Try variation 1 for a full re-theme in the closest direction.")
    return out


def restyle_html(html: str, source_url: str | None = None, *, direction_key: str | None = None,
                 variation: int = 0, weights: dict | None = None, style_params: dict | None = None) -> dict:
    """Restyle `html` in place. Returns the same keys as rebuild_html plus mode="restyle".

    Look choice (restyle_own.py): variation 0 is "own", the page's own colours with overused fonts swapped;
    variation v >= 1 re-themes to the v-th direction ranked by closeness to the page, nudged by the bandit
    `weights`. direction_key or style_params["direction_key"] ("own" or a direction key) pin it.
    """
    from ..rebuild import _seed, logo_svg, mark_svg, og_svg
    from ..slop import diagnose_html
    from . import DIRECTIONS, build_palette
    from .directions import google_fonts_url, resolve_style
    from .lint import RULES, lint

    html = html or ""
    sp = style_params if isinstance(style_params, dict) else {}
    content = extract(html, source_url)
    seed = _seed(content["name"] + html[:2000])
    if variation == 0 and isinstance(sp.get("variation"), int) and 0 <= sp["variation"] < 1000:
        variation = sp["variation"]
    before = lint(html)
    fix = {f["id"] for f in before["failed"]}
    d0, scan0 = Doc(html), _Scan(html)
    look = source_look(d0)
    wanted = direction_key or sp.get("direction_key")
    key = wanted if wanted in DIRECTIONS or wanted == "own" else pick_key(look, weights, variation)
    art_seed = sp["art_seed"] if isinstance(sp.get("art_seed"), int) and 0 <= sp["art_seed"] < 10**6 else seed % 997 + variation
    if key == "own":
        fmap, fonts = own_fonts(d0, fix, seed)
        style, pal, dmeta = {"hue": round(look["hue"] or 0), "fonts": fonts}, own_palette(look), OWN
        font_url, base = own_font_url(d0, fmap), rank(look, weights)[0]
    else:
        fmap, base = {}, ""
        style = resolve_style(key, art_seed, sp)
        pal, dmeta = build_palette(key, style["hue"]), DIRECTIONS[key]
        font_url = google_fonts_url(key, style)
    display = style["fonts"]["display"][0]

    aligned = len(scan0.els) == len(d0.nodes)
    claims = _claims(d0, content["name"]) if aligned else {}
    removed = [{"text": re.sub(r"\s+", " ", t).strip()[:200], "reason": r} for _, (r, t) in sorted(claims.items())]
    gone = [(scan0.els[i - 1].start, scan0.els[i - 1].end) for i in sorted(claims)]
    tedits, icons = _text_edits(html, scan0, d0, gone, content["name"], removed) if aligned else ([], 0)
    sedits, notes, head_map = _structure(html, scan0, d0, fix, content, font_url, set(claims))
    ctx = _context(d0, key, style, pal, fix, head_map, look, fmap, base)
    page, olog = _overrides(_css_pass(_apply(html, [(a, b, "") for a, b in gone] + tedits + sedits), ctx), ctx, pal, style)
    after = lint(page)
    d1 = Doc(page)

    def summary(h):
        dg = diagnose_html(h)
        return {"slop_score": dg.get("slop_score"), "markers": sorted({f["marker_id"] for f in dg.get("findings", [])})}

    def side(r):
        return {"score": r["score"], "failed": [{k: f[k] for k in ("id", "message", "fix")} for f in r["failed"]]}

    return {
        "mode": "restyle",
        "name": content["name"], "layout": "original", "variation": variation,
        "sections": [re.sub(r"\s+", " ", n.full_text())[:80] for n in d1.find("h2") if n.full_text()][:12],
        "direction": {"key": key, "label": dmeta["label"], "mood": dmeta["mood"],
                      "fonts": {"display": display, "body": style["fonts"]["body"][0]},
                      "palette": {k: pal[k] for k in ("bg", "ink", "accent", "muted")}},
        "design": {"before": side(before), "after": side(after), "rules_total": len(RULES)},
        "html": page,
        "assets": {"logo.svg": logo_svg(content["name"], pal["accent"], pal["ink"], display),
                   "mark.svg": mark_svg(content["name"], pal["accent"], pal["ink"], 64),
                   "og.svg": og_svg(content["name"], content["headline"] or content["name"], pal, display)},
        "kept": {"headline": content["headline"], "sections": content["sections"], "links": content["links"],
                 "visual": content["visual"], "audience": content["audience"], "rewritten": content["rewritten"]},
        "removed": removed,
        "fixed": _fixed(ctx, d0, style, dmeta["label"], notes, icons, olog),
        "needs_human": _needs(d1, content, removed, after, notes, key == "own"),
        "before": summary(html), "after": summary(page),
        "style_params": {"direction_key": key, "variation": variation, "art_seed": art_seed, "hue": style["hue"],
                         "type_pair": {"display": display, "body": style["fonts"]["body"][0]}},
    }
