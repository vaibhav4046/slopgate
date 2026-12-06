"""Positional HTML editing for restyle: element offsets numbered like lint's parser, and offset-based edits."""
from __future__ import annotations

import html as htmlmod
import re
from html.parser import HTMLParser

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class _El:
    __slots__ = ("idx", "tag", "start", "open_end", "end", "attrs", "parent", "raw")

    def __init__(self, idx, tag, start, raw, attrs, parent):
        self.idx, self.tag, self.start, self.raw, self.attrs, self.parent = idx, tag, start, raw, attrs, parent
        self.open_end = self.end = start + len(raw)


class _Scan(HTMLParser):
    """Start/end offsets of every element and text run, numbered like lint's parser (node N == element N)."""

    def __init__(self, src: str):
        super().__init__(convert_charrefs=False)
        self.src, self.els, self.stack, self.texts = src, [], [], []
        self._lines = [0] + [m.end() for m in re.finditer("\n", src)]
        self.feed(src)
        self.close()
        for el in self.stack:
            el.end = len(src)

    def _off(self) -> int:
        ln, col = self.getpos()
        return self._lines[ln - 1] + col

    def handle_starttag(self, tag, attrs):
        if len(self.els) >= 6000 or len(self.stack) + 1 > 120:
            return
        start = self._off()
        if tag in ("p", "li") and self.stack and self.stack[-1].tag == tag:
            self.stack.pop().end = start
        el = _El(len(self.els) + 1, tag, start, self.get_starttag_text() or "", {k: v or "" for k, v in attrs},
                 self.stack[-1] if self.stack else None)
        self.els.append(el)
        if tag not in _VOID:
            self.stack.append(el)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID and self.stack and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        start = self._off()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].tag == tag:
                for el in self.stack[i + 1:]:
                    el.end = start
                self.stack[i].end = self.src.find(">", start) + 1 or len(self.src)
                del self.stack[i:]
                return

    def _text(self, raw_len: int):
        if self.stack and self.stack[-1].tag not in ("script", "style"):
            start = self._off()
            self.texts.append((start, start + raw_len, self.stack[-1]))

    def handle_data(self, data):
        self._text(len(data))

    def handle_charref(self, name):
        self._text(len(name) + 2 + (self.src[self._off() + len(name) + 2:][:1] == ";"))

    def handle_entityref(self, name):
        self._text(len(name) + 1 + (self.src[self._off() + len(name) + 1:][:1] == ";"))


def _anc(el: _El):
    el = el.parent
    while el is not None:
        yield el
        el = el.parent


def _apply(src: str, edits: list) -> str:
    """edits: (start, end, text). Zero-width inserts keep their order; an edit inside an earlier removal is dropped."""
    out, pos = [], 0
    for s, e, t, _ in sorted(((s, e, t, i) for i, (s, e, t) in enumerate(edits)), key=lambda x: (x[0], x[1] > x[0], x[3])):
        if s < pos:
            continue
        out.append(src[pos:s])
        out.append(t)
        pos = e
    out.append(src[pos:])
    return "".join(out)


def _attr_rx(name: str) -> re.Pattern:
    return re.compile(r"(\s" + re.escape(name) + r"\s*=\s*)(\"([^\"]*)\"|'([^']*)'|([^\s>\"']+))", re.I)


def _tag(raw: str, classes=(), attrs: dict | None = None, style: str = "", rename: str = "") -> str:
    out = raw
    if rename:
        out = re.sub(r"^<\w+", "<" + rename, out)
    for name, val, join in [("class", " ".join(classes), " ")] * bool(classes) + [("style", style, ";")] * bool(style) + \
            [(k, v, None) for k, v in (attrs or {}).items()]:
        m = _attr_rx(name).search(out)
        if m:
            old = htmlmod.unescape(next((g for g in m.groups()[2:] if g is not None), ""))
            new = ((old.rstrip("; ") + join + val).strip(join + " ") if old.strip() else val) if join else val
            out = out[:m.start(2)] + '"' + htmlmod.escape(new, quote=True) + '"' + out[m.end(2):]
        else:
            at = re.search(r"\s*/?>$", out)
            out = out[:at.start()] + f' {name}="{htmlmod.escape(val, quote=True)}"' + out[at.start():]
    return out


def _desc(n):
    for c in n.children:
        yield c
        yield from _desc(c)


def _hidden_mock(n) -> bool:
    return any(a.attrs.get("aria-hidden") == "true" for a in [n, *n.ancestors()])
