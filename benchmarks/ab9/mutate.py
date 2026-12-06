"""Defect and control mutations for round 9 (see README.md). Each mutation takes page html and returns the changed html,
or None when the page has no suitable target (counted as not applicable)."""
import re

GIF = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
ICON = '<svg width="16" height="16" viewBox="0 0 16 16"><path d="M2 8h12" stroke="currentColor"/></svg>'

LINK = re.compile(r"(<a\b[^>]*\bhref=[^>]*>)([^<]{2,60})(</a>)", re.I)
BUTTON = re.compile(r"(<button\b[^>]*>)([^<]{2,40})(</button>)", re.I)
H2 = re.compile(r"<h2\b([^>]*)>([^<]+)</h2>", re.I)
PARA = re.compile(r"(<p\b[^>]*>)([^<]{20,})(</p>)", re.I)
MAIN = re.compile(r"<main\b[^>]*>", re.I)
BODY = re.compile(r"<body\b[^>]*>", re.I)


def _sub_first(rx, html, repl):
    m = rx.search(html)
    return None if not m else html[:m.start()] + repl(m) + html[m.end():]


def _insert(html, snippet):
    m = MAIN.search(html) or BODY.search(html)
    return None if not m else html[:m.end()] + snippet + html[m.end():]


def _img(alt):
    a = "" if alt is None else f' alt="{alt}"'
    return f'<img src="{GIF}" width="40" height="40"{a}>'


def _link_text(text):
    return lambda h: _sub_first(LINK, h, lambda m: m.group(1) + text + m.group(3))


def _first_tag_attr(rx_tag, attr):
    rx = re.compile(rx_tag, re.I)
    return lambda h: _sub_first(rx, h, lambda m: m.group(0)[:-1] + f" {attr}>")


def _drop(rx, repl=""):
    r = re.compile(rx, re.I | re.S)
    return lambda h: (r.sub(repl, h, count=1) if r.search(h) else None)


def _label_in_name(h):
    for rx in (LINK, BUTTON):
        m = rx.search(h)
        if m:
            return h[:m.start()] + m.group(1)[:-1] + ' aria-label="Activate this control">' + m.group(2) + m.group(3) + h[m.end():]
    return None


def _heading_skip(h):
    m = H2.search(h)
    return None if not m else h[:m.start()] + f"<h4{m.group(1)}>{m.group(2)}</h4>" + h[m.end():]


def _heading_empty(h):
    m = H2.search(h)
    return None if not m else h[:m.start()] + f"<h2{m.group(1)}></h2>" + h[m.end():]


DEFECTS = {
    "D01 vague-link": _link_text("Click here"),
    "D02 empty-link": _link_text(ICON),
    "D03 alt-filename": lambda h: _insert(h, _img("IMG_4032.jpg")),
    "D04 alt-missing": lambda h: _insert(h, _img(None)),
    "D05 alt-says-image": lambda h: _insert(h, _img("Image of a building")),
    "D06 heading-skip": _heading_skip,
    "D07 heading-empty": _heading_empty,
    "D08 button-unnamed": lambda h: _sub_first(BUTTON, h, lambda m: m.group(1) + m.group(3)),
    "D09 field-unlabelled": lambda h: _insert(h, '<input type="text" name="q">'),
    "D10 field-placeholder-only": lambda h: _insert(h, '<input type="email" placeholder="Email address">'),
    "D11 label-in-name": _label_in_name,
    "D12 no-lang": lambda h: (re.sub(r'(<html\b[^>]*?)\s+lang=("[^"]*"|\'[^\']*\'|\S+)', r"\1", h, count=1, flags=re.I)
                              if re.search(r"<html\b[^>]*\blang=", h, re.I) else None),
    "D13 no-title": _drop(r"<title\b[^>]*>.*?</title>"),
    "D14 tabindex-positive": _first_tag_attr(r"<a\b[^>]*\bhref=[^>]*>", 'tabindex="5"'),
    "D15 hidden-focusable": _first_tag_attr(r"<a\b[^>]*\bhref=[^>]*>", 'aria-hidden="true"'),
}

CONTROLS = {
    "B01 descriptive-link": _link_text("Read the admissions policy"),
    "B02 good-alt": lambda h: _insert(h, _img("Two children planting seeds in a school garden")),
    "B03 labelled-field": lambda h: _insert(h, '<label for="q9">Search the site</label><input id="q9" type="text" name="q">'),
    "B04 reworded-text": lambda h: _sub_first(PARA, h, lambda m: m.group(1) + m.group(2) + " Thank you." + m.group(3)),
}

ALL = {**DEFECTS, **CONTROLS}
