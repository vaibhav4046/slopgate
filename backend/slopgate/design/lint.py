"""Static design-quality linter: HTML + inline CSS in, a 0-100 score and a fix list out. No browser.

Honest scope: these 47 rules were written by the author of this repo after reading public design guidance
(WCAG 2.2, the installed Impeccable plugin's anti-pattern registry and rules, the ui-ux-pro-max skill's quick
reference, Polira's own gate/checks.py and web/DESIGN-SYSTEM.md; see docs/DESIGN-ENGINE.md for what came
from where). Nothing was trained on them. The linter reads the page's own <style> blocks and style="" attributes
with a small cascade (selectors, specificity, var(), inheritance); it does NOT fetch external stylesheets and
does not lay anything out, so geometry rules are estimates from declared values. Rules that do not apply to a
page (no images, no forms, no motion) are left out of the score instead of being counted as free passes.

The same function scores the input page (before) and the rebuilt page (after), so the gap is reproducible.
"""
from __future__ import annotations

from urllib.parse import unquote
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from ..gate.checks import BUZZ, DEFAULT_STACKS, OVERUSED_FONTS, PLACEHOLDER, _dials
from .color import hue_of, over, parse_color, contrast as _ratio
from .safe_html import feed

_MAX_HTML = 2_000_000
_MAX_NODES = 6000
_MAX_DEPTH = 120
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
_SKIP_TEXT = {"script", "style", "svg", "noscript", "template", "head", "title"}
_GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-serif", "ui-sans-serif",
            "ui-monospace", "ui-rounded", "math", "emoji", "fangsong"}
_INHERITED = {"color", "font-size", "font-family", "font-weight", "line-height", "text-align", "text-transform",
              "letter-spacing", "visibility", "font-style"}
_UA_SIZE = {"h1": 2.0, "h2": 1.5, "h3": 1.17, "h4": 1.0, "h5": 0.83, "h6": 0.67, "small": 0.83, "sub": 0.83, "sup": 0.83}
_KEYWORD_PX = {"xx-small": 9, "x-small": 10, "small": 13, "medium": 16, "large": 18, "x-large": 24, "xx-large": 32}
_STATE_PSEUDOS = {"hover", "active", "focus", "focus-visible", "focus-within", "visited", "link", "checked", "disabled",
                  "enabled", "target", "placeholder-shown", "any-link", "read-only", "invalid", "valid", "required",
                  "optional", "indeterminate", "autofill", "open"}
_PSEUDO_ELEMENTS = {"before", "after", "first-line", "first-letter", "placeholder", "selection", "marker", "backdrop"}


# ================================================================ DOM


class Node:
    __slots__ = ("tag", "attrs", "parent", "children", "text", "idx", "classes")

    def __init__(self, tag: str, attrs: dict, parent: "Node | None", idx: int):
        self.tag, self.attrs, self.parent, self.children, self.text, self.idx = tag, attrs, parent, [], "", idx
        self.classes = set(attrs.get("class", "").split())

    def ancestors(self):
        n = self.parent
        while n is not None:
            yield n
            n = n.parent

    def is_inside(self, *tags: str) -> bool:
        return any(a.tag in tags for a in self.ancestors())

    def full_text(self) -> str:
        return re.sub(r"\s+", " ", self.text + " " + " ".join(c.full_text() for c in self.children if c.tag not in _SKIP_TEXT)).strip()


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None, 0)
        self.nodes: list[Node] = []
        self.stack = [self.root]
        self.styles: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag, attrs):
        if len(self.nodes) >= _MAX_NODES or len(self.stack) > _MAX_DEPTH:
            return
        top = self.stack[-1]
        if tag in ("p", "li") and top.tag == tag:  # implied end tag
            self.stack.pop()
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.stack[-1], len(self.nodes) + 1)
        self.stack[-1].children.append(node)
        self.nodes.append(node)
        if tag not in _VOID:
            self.stack.append(node)
        self._in_style = tag == "style"

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID and len(self.stack) > 1 and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self._in_style:
            self.styles.append(data)
        elif self.stack[-1].tag not in ("script",):
            self.stack[-1].text += data


# ================================================================ CSS


@dataclass
class Rule:
    selector: str
    parsed: list | None
    spec: tuple
    decls: dict
    order: int
    media_ok: bool
    state: bool = False
    pseudo_el: bool = False
    raw_decls: list = field(default_factory=list)


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def _split_top(s: str, sep: str) -> list[str]:
    out, depth, quote, cur = [], 0, "", []
    for ch in s:
        if quote:
            cur.append(ch)
            quote = "" if ch == quote else quote
        elif ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch in "([":
            depth += 1
            cur.append(ch)
        elif ch in ")]":
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == sep and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def _blocks(css: str):
    """Yield (prelude, body) for each top-level block; body is None for a ;-terminated at-rule."""
    i, n = 0, len(css)
    while i < n:
        j = i
        while j < n and css[j] not in "{;":
            j += 1
        if j >= n:
            return
        prelude = css[i:j].strip()
        if css[j] == ";":
            if prelude:
                yield prelude, None
            i = j + 1
            continue
        depth, k = 1, j + 1
        while k < n and depth:
            depth += (css[k] == "{") - (css[k] == "}")
            k += 1
        yield prelude, css[j + 1:k - 1]
        i = k


def _walk_blocks(css: str, chain: tuple = ()):
    """(at-rule chain, selector-or-at-prelude, body) for every style rule and leaf at-rule, nested at-rules included."""
    for prelude, body in _blocks(css):
        if body is None:
            continue
        if prelude.startswith("@"):
            if prelude.lower().startswith(("@media", "@supports", "@container", "@layer", "@scope", "@starting-style")):
                yield from _walk_blocks(body, chain + (prelude,))
            else:
                yield chain + (prelude,), prelude, body
        else:
            yield chain, prelude, body


def _decl_list(body: str) -> list[tuple[str, str, bool]]:
    out = []
    for part in _split_top(body, ";"):
        if ":" not in part:
            continue
        prop, _, val = part.partition(":")
        prop, val = prop.strip().lower(), val.strip()
        imp = bool(re.search(r"!\s*important\s*$", val, re.I))
        val = re.sub(r"!\s*important\s*$", "", val, flags=re.I).strip()
        if prop and val:
            out.append((prop, val, imp))
    return out


_GRAD = re.compile(r"(?:repeating-)?(?:linear|radial|conic)-gradient\(", re.I)


def _expand(prop: str, val: str) -> list[tuple[str, str]]:
    """Shorthand -> longhands (only the ones the rules read)."""
    if prop == "background":
        if _GRAD.search(val):
            return [("background-image", val)]
        col = [t for t in _split_top(val, " ") if parse_color(t) is not None]
        if col:
            return [("background-color", col[0])]
        return [("background-color", val)] if "var(" in val else []
    if prop == "font":
        size = re.search(r"(?:^|\s)((?:\d*\.?\d+(?:px|rem|em|pt|%))|clamp\([^)]*\)|var\([^)]*\))(?:\s*/\s*([\d.]+(?:px|rem|em)?))?\s+(.+)$", val)
        out = []
        if size:
            out += [("font-size", size.group(1)), ("font-family", size.group(3))]
            if size.group(2):
                out.append(("line-height", size.group(2)))
        w = re.search(r"\b([1-9]00|bold|bolder)\b", val)
        if w:
            out.append(("font-weight", w.group(1)))
        return out
    m = re.fullmatch(r"(margin|padding)-(block|inline)(?:-(start|end))?", prop)
    if m:  # logical longhands/shorthands -> the physical ones the rules read
        kind, axis, end = m.groups()
        parts = [p for p in _split_top(val.strip(), " ") if p]
        if not parts:
            return []
        lo, hi = ("top", "bottom") if axis == "block" else ("left", "right")
        if end:
            return [(f"{kind}-{lo if end == 'start' else hi}", parts[0])]
        return [(f"{kind}-{lo}", parts[0]), (f"{kind}-{hi}", parts[-1])]
    if prop in ("margin", "padding"):
        parts = [p for p in _split_top(val.strip(), " ") if p]
        if not 1 <= len(parts) <= 4:
            return []
        n = len(parts)
        t, r_, b, l_ = ((parts[0],) * 4 if n == 1 else (parts[0], parts[1], parts[0], parts[1]) if n == 2
                        else (parts[0], parts[1], parts[2], parts[1]) if n == 3 else tuple(parts))
        return [(f"{prop}-top", t), (f"{prop}-right", r_), (f"{prop}-bottom", b), (f"{prop}-left", l_)]
    if prop == "border" or re.fullmatch(r"border-(?:top|right|bottom|left)", prop):
        sides = ["top", "right", "bottom", "left"] if prop == "border" else [prop.split("-")[1]]
        w = re.search(r"(?:^|\s)(\d*\.?\d+(?:px|rem|em)|thin|medium|thick)(?=\s|$)", val)
        c = [t for t in _split_top(val, " ") if parse_color(t) is not None]
        out = []
        for s in sides:
            if w:
                out.append((f"border-{s}-width", w.group(1)))
            if c:
                out.append((f"border-{s}-color", c[0]))
            if re.search(r"\bnone\b|\bhidden\b", val):
                out.append((f"border-{s}-width", "0"))
        return out
    return [(prop, val)]


def _parse_selector(sel: str):
    """-> (compounds right-to-left [(combinator, compound)], specificity, state, pseudo_el) or None if unsupported."""
    sel = sel.strip()
    if not sel or any(t in sel for t in (":not(", ":is(", ":where(", ":has(", ":nth", ":only", ":empty", "|")):
        return None
    toks = re.split(r"\s*[>+~]\s*|\s+", sel)
    combs = [m.group(0).strip() or " " for m in re.finditer(r"\s*[>+~]\s*|\s+", sel)]
    compounds, a, b, c, state, pseudo_el = [], 0, 0, 0, False, False
    for tok in toks:
        m = re.findall(r"(\*|[a-zA-Z][\w-]*)|#([\w-]+)|\.([\w-]+)|\[([^\]]+)\]|::?([\w-]+)(\([^)]*\))?", tok)
        if not m and tok:
            return None
        comp = {"tag": None, "id": None, "classes": [], "attrs": [], "pseudos": []}
        for tag, id_, cls, attr, pseudo, _arg in m:
            if tag and tag != "*":
                comp["tag"] = tag.lower()
                c += 1
            elif id_:
                comp["id"] = id_
                a += 1
            elif cls:
                comp["classes"].append(cls)
                b += 1
            elif attr:
                am = re.match(r"\s*([\w-]+)\s*(?:([~|^$*]?=)\s*[\"']?([^\"']*)[\"']?)?", attr)
                comp["attrs"].append((am.group(1).lower(), am.group(2), am.group(3)))
                b += 1
            elif pseudo:
                p = pseudo.lower()
                if p in _PSEUDO_ELEMENTS:
                    pseudo_el = True
                elif p in _STATE_PSEUDOS:
                    state = True
                    b += 1
                elif p in ("root", "first-child", "last-child", "first-of-type", "last-of-type"):
                    comp["pseudos"].append(p)
                    b += 1
                else:
                    return None
        compounds.append(comp)
    if len(compounds) != len(combs) + 1:
        return None
    pairs = [(combs[i - 1] if i else None, compounds[i]) for i in range(len(compounds))]
    return list(reversed(pairs)), (a, b, c), state, pseudo_el


def _match_compound(node: Node, comp: dict) -> bool:
    if comp["tag"] and node.tag != comp["tag"]:
        return False
    if comp["id"] and node.attrs.get("id") != comp["id"]:
        return False
    if any(c not in node.classes for c in comp["classes"]):
        return False
    for name, op, val in comp["attrs"]:
        have = node.attrs.get(name)
        if have is None:
            return False
        if op == "=" and have != val or op == "^=" and not have.startswith(val or "") or \
                op == "$=" and not have.endswith(val or "") or op == "*=" and (val or "") not in have or \
                op == "~=" and (val or "") not in have.split():
            return False
    sibs = [s for s in node.parent.children] if node.parent else [node]
    for p in comp["pseudos"]:
        if p == "root" and node.tag != "html" or p == "first-child" and sibs[0] is not node or \
                p == "last-child" and sibs[-1] is not node:
            return False
        if p in ("first-of-type", "last-of-type"):
            same = [s for s in sibs if s.tag == node.tag]
            if (same[0] if p == "first-of-type" else same[-1]) is not node:
                return False
    return True


def _match(node: Node, pairs: list, i: int = 0) -> bool:
    comb, comp = pairs[i]
    if not _match_compound(node, comp):
        return False
    if i == len(pairs) - 1:
        return True
    nxt_comb = pairs[i][0]  # combinator joining this compound to the one on its left
    if nxt_comb == ">":
        return node.parent is not None and node.parent.tag != "#root" and _match(node.parent, pairs, i + 1)
    if nxt_comb == " ":
        return any(_match(a, pairs, i + 1) for a in node.ancestors() if a.tag != "#root")
    if nxt_comb in "+~" and node.parent:
        sibs = node.parent.children
        k = sibs.index(node)
        cands = [sibs[k - 1]] if nxt_comb == "+" and k else sibs[:k] if nxt_comb == "~" else []
        return any(_match(s, pairs, i + 1) for s in cands)
    return False


def _media_ok(cond: str) -> bool:
    c = cond.lower()
    if any(t in c for t in ("print", "prefers-", "hover:", "orientation", "max-width", "max-height", "dark", "forced", "speech")):
        return False
    m = re.search(r"min-width\s*:\s*([\d.]+)(px|rem|em)", c)
    if m:
        px = float(m.group(1)) * (1 if m.group(2) == "px" else 16)
        return px <= 1440
    return True


class Doc:
    def __init__(self, html: str):
        html = html[:_MAX_HTML]
        b = _Builder()
        feed(b, html, lambda: len(b.nodes) >= _MAX_NODES)
        self.html, self.root, self.nodes = html, b.root, b.nodes
        self.top = next((n for n in b.nodes if n.tag == "html"), b.root)
        self.css_raw = _strip_comments("\n".join(b.styles))
        self.rules: list[Rule] = []
        self.keyframes: dict[str, str] = {}
        self.font_faces: list[str] = []
        self._order = 0
        self._parse_css(self.css_raw, True)
        self._memo: dict = {}
        self.head_links = [n for n in self.nodes if n.tag == "link"]
        self.by_key: dict[str, list[Rule]] = {}
        for r in self.rules:
            if r.parsed and not r.state and not r.pseudo_el and r.media_ok:
                comp = r.parsed[0][1]
                key = "#" + comp["id"] if comp["id"] else "." + comp["classes"][0] if comp["classes"] else \
                    comp["tag"] or "*"
                self.by_key.setdefault(key, []).append(r)
        self.hidden_cache: dict[int, bool] = {}

    # ---- css
    def _parse_css(self, css: str, media_ok: bool):
        for prelude, body in _blocks(css):
            if body is None:
                continue
            low = prelude.lower()
            if low.startswith("@media"):
                self._parse_css(body, media_ok and _media_ok(prelude[6:]))
            elif low.startswith(("@supports", "@layer", "@container", "@scope")):
                self._parse_css(body, media_ok)
            elif low.startswith("@keyframes") or low.startswith("@-webkit-keyframes"):
                self.keyframes[prelude.split()[-1]] = body
            elif low.startswith("@font-face"):
                self.font_faces.append(body)
            elif low.startswith("@"):
                continue
            else:
                raw = _decl_list(body)
                for sel in _split_top(prelude, ","):
                    parsed = _parse_selector(sel)
                    self._order += 1
                    decls: dict = {}
                    for prop, val, imp in raw:
                        for p2, v2 in _expand(prop, val):
                            decls[p2] = (v2, imp)
                    self.rules.append(Rule(sel.strip(), parsed[0] if parsed else None, parsed[1] if parsed else (0, 0, 0),
                                           decls, self._order, media_ok, parsed[2] if parsed else False,
                                           parsed[3] if parsed else False, raw))

    # ---- cascade
    def declared(self, node: Node) -> dict:
        """Winning declarations for the node (raw values, var() unresolved)."""
        if id(node) in self._memo:
            return self._memo[id(node)]
        keys = {"*"} | {node.tag} | {"." + c for c in node.classes} | ({"#" + node.attrs["id"]} if node.attrs.get("id") else set())
        cands = [r for k in keys for r in self.by_key.get(k, ()) if _match(node, r.parsed)]
        cands.sort(key=lambda r: (r.spec, r.order))
        out: dict = {}
        imp: set = set()
        for r in cands:
            for p, (v, i) in r.decls.items():
                if p in imp and not i:
                    continue
                out[p] = v
                if i:
                    imp.add(p)
        for p, v, i in _decl_list(node.attrs.get("style", "")):
            for p2, v2 in _expand(p, v):
                if p2 not in imp or i:
                    out[p2] = v2
        self._memo[id(node)] = out
        return out

    def vars_of(self, node: Node) -> dict:
        k = ("vars", id(node))
        if k in self._memo:
            return self._memo[k]
        v = dict(self.vars_of(node.parent)) if node.parent is not None and node.parent.tag != "#root" else {}
        v.update({p: val for p, val in self.declared(node).items() if p.startswith("--")})
        self._memo[k] = v
        return v

    def resolve(self, node: Node, value: str) -> str:
        v = self.vars_of(node)
        for _ in range(6):
            if "var(" not in value:
                break
            value = re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\)[^()]*)*))?\)",
                           lambda m: v.get(m.group(1), m.group(2) if m.group(2) is not None else "").strip(), value)
        return value

    def get(self, node: Node, prop: str, inherit: bool | None = None) -> str | None:
        inherit = prop in _INHERITED if inherit is None else inherit
        n = node
        while n is not None and n.tag != "#root":
            d = self.declared(n)
            if prop in d and d[prop].lower() not in ("inherit", "unset") or (prop in d and not inherit):
                return self.resolve(n, d[prop]) if d.get(prop) else None
            if not inherit:
                return None
            n = n.parent
        return None

    # ---- lengths
    def font_px(self, node: Node) -> tuple[float, float]:
        k = ("fs", id(node))
        if k in self._memo:
            return self._memo[k]
        par = self.font_px(node.parent) if node.parent is not None and node.parent.tag != "#root" else (16.0, 16.0)
        raw = self.declared(node).get("font-size")
        res = (par[0] * _UA_SIZE.get(node.tag, 1.0), par[1] * _UA_SIZE.get(node.tag, 1.0))
        if raw:
            r = self.length(self.resolve(node, raw), par)
            if r:
                res = r
        self._memo[k] = res
        return res

    def length(self, value: str, base: tuple[float, float] = (16.0, 16.0)) -> tuple[float, float] | None:
        """Resolve a CSS length to (min px at 320px viewport, max px at 1440px viewport). None if not computable."""
        v = (value or "").strip().lower()
        if not v:
            return None
        if v in _KEYWORD_PX:
            return float(_KEYWORD_PX[v]), float(_KEYWORD_PX[v])
        if v == "0":
            return 0.0, 0.0
        m = re.fullmatch(r"(-?\d*\.?\d+)(px|rem|em|pt|vw|ch|ex)?", v)
        if m and m.group(2):
            n, u = float(m.group(1)), m.group(2)
            if u == "px":
                return n, n
            if u == "rem":
                return n * 16, n * 16
            if u == "em":
                return n * base[0], n * base[1]
            if u == "pt":
                return n * 4 / 3, n * 4 / 3
            if u == "vw":
                return n * 3.2, n * 14.4
            if u in ("ch", "ex"):
                return n * base[0] * 0.5, n * base[1] * 0.5
        if v.startswith("clamp("):
            args = _split_top(v[6:-1], ",")
            if len(args) == 3:
                lo, hi = self.length(args[0], base), self.length(args[2], base)
                if lo and hi:
                    return lo[0], hi[1]
        if v.startswith(("min(", "max(")):
            args = [self.length(a, base) for a in _split_top(v[4:-1], ",")]
            if all(args):
                f = min if v.startswith("min") else max
                return f(a[0] for a in args), f(a[1] for a in args)
        return None

    # ---- visibility, text
    def hidden(self, node: Node) -> bool:
        k = id(node)
        if k in self.hidden_cache:
            return self.hidden_cache[k]
        d = self.declared(node)
        h = ("hidden" in node.attrs or (d.get("display") or "").strip().lower() == "none"
             or (d.get("visibility") or "").strip().lower() == "hidden"
             or (node.parent is not None and node.parent.tag != "#root" and self.hidden(node.parent)))
        self.hidden_cache[k] = h
        return h

    def text_nodes(self) -> list[Node]:
        return [n for n in self.nodes if n.text.strip() and n.tag not in _SKIP_TEXT and not n.is_inside(*_SKIP_TEXT)
                and not self.hidden(n)]

    def visible_text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(n.text for n in self.text_nodes())).strip()

    def find(self, *tags: str) -> list[Node]:
        return [n for n in self.nodes if n.tag in tags]


# ================================================================ rules

RULES: list[dict] = []


def rule(id_: str, weight: int, message: str, fix: str, source: str):
    def deco(fn):
        RULES.append({"id": id_, "weight": weight, "message": message, "fix": fix, "source": source, "fn": fn})
        return fn
    return deco


def _short(s: str, n: int = 60) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


# ---- document hygiene

@rule("lang-attr", 3, "<html> has no lang attribute.", "Add lang=\"en\" (or the page language) to <html>.", "WCAG 3.1.1")
def _lang(d: Doc):
    h = d.find("html")
    return [] if h and h[0].attrs.get("lang", "").strip() else ["<html> has no lang"]


@rule("viewport-meta", 4, "No responsive viewport meta, or zoom is disabled.",
      "Add <meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"> and never set user-scalable=no.", "WCAG 1.4.4 / Impeccable adapt")
def _viewport(d: Doc):
    m = [n.attrs.get("content", "").lower() for n in d.find("meta") if n.attrs.get("name", "").lower() == "viewport"]
    if not m or "width=device-width" not in m[0]:
        return ["missing width=device-width viewport"]
    return ["zoom disabled"] if re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b", m[0]) else []


@rule("page-title", 3, "Empty or missing <title>.", "Give the page a specific <title>.", "WCAG 2.4.2")
def _title(d: Doc):
    t = d.find("title")
    return [] if t and t[0].text.strip() else ["no <title> text"]


@rule("meta-description", 2, "No meta description.", "Add a one-sentence <meta name=\"description\">.", "Polira gate/checks.py")
def _metadesc(d: Doc):
    return [] if any(n.attrs.get("name", "").lower() == "description" and n.attrs.get("content", "").strip()
                     for n in d.find("meta")) else ["no description"]


@rule("single-h1", 5, "The page does not have exactly one <h1>.", "Use one <h1> that states what the product is.", "WCAG 1.3.1 / gate missing-h1")
def _h1(d: Doc):
    n = len([h for h in d.find("h1") if not d.hidden(h)])
    return [] if n == 1 else [f"{n} h1 elements"]


@rule("heading-order", 3, "Heading levels skip (for example h1 then h3).", "Step down one level at a time: h1, h2, h3.", "WCAG 1.3.1 / Impeccable skipped-heading")
def _hord(d: Doc):
    hs = [int(n.tag[1]) for n in d.nodes if re.fullmatch(r"h[1-6]", n.tag) and not d.hidden(n)]
    if not hs:
        return None
    bad = [f"h{a} then h{b}" for a, b in zip(hs, hs[1:]) if b - a > 1]
    return bad[:3]


@rule("landmarks", 4, "Missing page landmarks (one <main>, a <header> and a <footer>).",
      "Wrap the page in <header>, one <main> and <footer>.", "WCAG 1.3.1 / 2.4.1")
def _landmarks(d: Doc):
    missing = []
    mains = [n for n in d.nodes if n.tag == "main" or n.attrs.get("role") == "main"]
    if len(mains) != 1:
        missing.append(f"{len(mains)} main landmarks")
    if not any(n.tag == "header" or n.attrs.get("role") == "banner" for n in d.nodes):
        missing.append("no header")
    if not any(n.tag == "footer" or n.attrs.get("role") == "contentinfo" for n in d.nodes):
        missing.append("no footer")
    return missing


@rule("skip-link", 2, "No skip-to-content link as the first focusable element.",
      "Start <body> with <a href=\"#main\">Skip to content</a> that targets the <main id>.", "WCAG 2.4.1")
def _skip(d: Doc):
    first = [n for n in d.nodes if n.tag in ("a", "button", "input", "select", "textarea") and not d.hidden(n)][:1]
    ids = {n.attrs.get("id") for n in d.nodes}
    ok = bool(first and first[0].tag == "a" and first[0].attrs.get("href", "").startswith("#")
              and first[0].attrs["href"][1:] in ids and first[0].attrs["href"] != "#")
    return [] if ok else ["first focusable element is not a skip link"]


@rule("nav-labels", 1, "More than one <nav> without distinguishing labels.", "Give each <nav> an aria-label.", "WCAG 2.4.1 / ARIA APG")
def _navlabels(d: Doc):
    navs = d.find("nav")
    if len(navs) < 2:
        return None
    return [] if all(n.attrs.get("aria-label") or n.attrs.get("aria-labelledby") for n in navs) else ["unlabelled nav"]


# ---- content a11y

def _alt_bad(alt: str) -> bool:
    return bool(re.search(r"\.(png|jpe?g|gif|webp|svg)$", alt.strip(), re.I)) or alt.strip().lower() in ("image", "photo", "picture", "img")


@rule("img-alt", 5, "Images without alt text (or with a filename as alt).",
      "Describe meaningful images in alt; use alt=\"\" for decoration.", "WCAG 1.1.1")
def _alt(d: Doc):
    imgs = d.find("img")
    svgs = [n for n in d.find("svg") if n.attrs.get("role") == "img" and not (n.attrs.get("aria-label") or n.attrs.get("aria-labelledby"))
            and not any(c.tag == "title" for c in n.children)]
    if not imgs and not svgs:
        return None
    bad = [f"img {_short(n.attrs.get('src', ''), 40)}" for n in imgs if "alt" not in n.attrs or _alt_bad(n.attrs["alt"])]
    return bad + ["svg role=img without a name"] * bool(svgs)


@rule("img-dimensions", 3, "Images reserve no space, so the page jumps as they load.",
      "Set width and height attributes (or CSS aspect-ratio) on every <img>.", "Core Web Vitals CLS / ui-ux-pro-max")
def _dims(d: Doc):
    imgs = d.find("img")
    if not imgs:
        return None
    bad = []
    for n in imgs:
        st = d.declared(n)
        attrs = bool(re.fullmatch(r"\d+(px)?", n.attrs.get("width", "").strip()) and re.fullmatch(r"\d+(px)?", n.attrs.get("height", "").strip()))
        css = "aspect-ratio" in st or ("width" in st and "height" in st and "auto" not in st["height"])
        if not attrs and not css:
            bad.append(_short(n.attrs.get("src", "img"), 40))
    return bad


_VAGUE_LINK = {"click here", "here", "read more", "more", "learn more", "link", "this", "click", "go", "more info"}


def _acc_name(d: Doc, n: Node) -> str:
    if n.attrs.get("aria-label"):
        return n.attrs["aria-label"].strip()
    t = n.full_text()
    if t:
        return t
    stack = list(n.children)
    while stack:
        c = stack.pop()
        if c.tag == "img" and c.attrs.get("alt", "").strip():
            return c.attrs["alt"].strip()
        if c.tag == "title" and c.text.strip():
            return c.text.strip()
        if c.attrs.get("aria-label"):
            return c.attrs["aria-label"].strip()
        stack.extend(c.children)
    return ""


@rule("link-purpose", 3, "Links with no accessible name or a vague one (\"click here\").",
      "Name links by their destination or action, e.g. \"Read the setup guide\".", "WCAG 2.4.4 / Impeccable")
def _purpose(d: Doc):
    links = [n for n in d.find("a") if "href" in n.attrs and not d.hidden(n)]
    if not links:
        return None
    bad = []
    for n in links:
        nm = _acc_name(d, n)
        if not nm:
            bad.append(f"empty link {_short(n.attrs['href'], 30)}")
        elif nm.lower().strip(" .!") in _VAGUE_LINK:
            bad.append(f"vague link text: {nm}")
    return bad[:8]


@rule("real-links", 4, "Links that go nowhere (href=\"#\", empty, javascript: or an in-page #id that does not exist).",
      "Link to a real URL, use a <button> for an action, or add the id the link points to.", "Polira gate stub-link")
def _real(d: Doc):
    links = [n for n in d.find("a") if "href" in n.attrs and not d.hidden(n)]
    if not links:
        return None
    ids = {n.attrs["id"] for n in d.nodes if n.attrs.get("id")} | {n.attrs["name"] for n in d.find("a") if n.attrs.get("name")}

    def dead(href: str) -> bool:
        href = href.strip()
        if re.fullmatch(r"#|\s*|javascript:.*", href, re.I):
            return True
        frag = unquote(href[1:]) if href.startswith("#") else ""
        if frag.startswith(":~:"):  # a text fragment targets text, not an id
            return False
        return bool(frag) and frag.lower() != "top" and frag not in ids  # "#top" scrolls to the top by the HTML spec

    return [f"{_short(_acc_name(d, n) or '(empty)', 24)} -> {n.attrs['href'] or '(empty)'}" for n in links
            if dead(n.attrs["href"])][:8]


@rule("form-labels", 3, "Form controls or buttons without an accessible name.",
      "Give every input a <label for> and every button visible text or an aria-label.", "WCAG 1.3.1 / 4.1.2")
def _forms(d: Doc):
    labels_for = {n.attrs.get("for") for n in d.find("label")}
    ctrls = [n for n in d.find("input", "select", "textarea") if n.attrs.get("type", "text").lower() not in ("hidden", "submit", "button", "reset", "image")]
    btns = d.find("button")
    if not ctrls and not btns:
        return None
    bad = [f"unlabelled {n.tag}" for n in ctrls if not (n.attrs.get("aria-label") or n.attrs.get("aria-labelledby")
                                                         or (n.attrs.get("id") and n.attrs["id"] in labels_for) or n.is_inside("label"))]
    bad += ["button without a name" for n in btns if not _acc_name(d, n) and not n.attrs.get("aria-labelledby")]
    return bad[:6]


# ---- ARIA naming (the failures axe-core still found on harness-built pages, round 5)
# Each evidence line names the element and the exact edit, so a small model can apply it without judgement.

_NAME_FROM_CONTENT = {"button", "checkbox", "gridcell", "link", "menuitem", "menuitemcheckbox", "menuitemradio", "option",
                      "radio", "searchbox", "switch", "tab", "treeitem"}
# Roles that forbid aria-label/aria-labelledby (ARIA 1.2), plus tags whose implicit role is generic or one of them.
_NO_NAME_ROLES = {"caption", "code", "deletion", "emphasis", "generic", "insertion", "paragraph", "presentation", "none",
                  "strong", "subscript", "superscript", "mark", "time"}
_NO_NAME_TAGS = {"div", "span", "p", "b", "i", "u", "s", "em", "strong", "small", "code", "sub", "sup", "del", "ins",
                 "mark", "pre", "bdi", "bdo", "data", "q", "samp", "kbd", "var", "time"}
_KEEP_ROLE = {"ul", "ol", "dl", "menu", "table", "tbody", "nav", "main", "aside", "section", "form", "figure", "article"}
_FOCUSABLE = {"a", "button", "input", "select", "textarea", "summary", "iframe", "audio", "video"}


def _tag_src(d: Doc, n: Node) -> str:
    """The element's opening tag as written in the source (first match), so a fix can be a literal replace."""
    for keys in (("id", "class", "aria-label", "href", "style"), ("id", "class", "href"), ("id", "class")):
        look = "".join(rf"(?=[^>]*\s{re.escape(k)}\s*=\s*[\"']?{re.escape(n.attrs[k])}[\"'\s/>])" for k in keys
                       if n.attrs.get(k))
        m = re.search(rf"<{n.tag}\b{look}[^>]*>", d.html, re.I)
        if m:
            return m.group(0)
    return f"<{n.tag}>"


def _role(n: Node) -> str:
    return (n.attrs.get("role") or "").strip().lower().split(" ")[0]


def _visible_text(d: Doc, n: Node) -> str:
    """Text a sighted user sees inside n (aria-hidden text counts: it is on screen; display:none text does not)."""
    out = [n.text]
    for c in n.children:
        if c.tag not in _SKIP_TEXT and not d.hidden(c):
            out.append(_visible_text(d, c))
    return re.sub(r"\s+", " ", " ".join(out)).strip()


def _curate(s: str) -> str:
    """axe-core's comparison form: lower case, punctuation, symbols and emoji dropped, whitespace collapsed."""
    import unicodedata
    s = "".join(ch if unicodedata.category(ch)[0] in "LN" or ch.isspace() else "" for ch in s.lower())
    return re.sub(r"\s+", " ", s).strip()


def _label_text(d: Doc, n: Node) -> str:
    if n.attrs.get("aria-labelledby"):
        by_id = {x.attrs.get("id"): x for x in d.nodes if x.attrs.get("id")}
        return " ".join(by_id[i].full_text() for i in n.attrs["aria-labelledby"].split() if i in by_id)
    return n.attrs.get("aria-label", "")


def _js_filled(d: Doc, n: Node) -> bool:
    """An empty element a script looks up by id: its content (often buttons) only exists after render, so skip it."""
    if n.children or n.text.strip() or not n.attrs.get("id"):
        return False
    if "scripts" not in d._memo:
        d._memo["scripts"] = " ".join(re.findall(r"<script\b[^>]*>(.*?)</script>", d.html, re.S | re.I))
    return bool(re.search(rf"[\"'#]{re.escape(n.attrs['id'])}[\"'\s]", d._memo["scripts"]))


def _add_attrs(tag: str, attrs: dict) -> str:
    """The opening tag with the attributes it does not already have appended."""
    extra = "".join(f' {k}="{v}"' for k, v in attrs.items() if not re.search(rf"\s{k}\s*=", tag, re.I))
    return tag[:-1].rstrip("/ ") + extra + ">"


def _focusable(n: Node) -> bool:
    ti = n.attrs.get("tabindex", "").strip()
    if ti:
        return not ti.startswith("-")
    if "disabled" in n.attrs or (n.tag == "input" and n.attrs.get("type", "").lower() == "hidden"):
        return False
    if n.tag == "a":
        return "href" in n.attrs
    if n.tag in ("audio", "video"):
        return "controls" in n.attrs
    return n.tag in _FOCUSABLE or n.attrs.get("contenteditable", "").lower() in ("", "true") and "contenteditable" in n.attrs


_SCROLLS = re.compile(r"\b(auto|scroll|overlay)\b", re.I)
_OVERFLOW = ("overflow", "overflow-x", "overflow-y", "overflow-inline", "overflow-block")


def _scroll_label(d: Doc, n: Node) -> str:
    for c in _descendants(n):
        if c.tag == "caption" and c.full_text():
            return _short(c.full_text(), 40)
    if n.tag in ("pre", "code") or any(c.tag in ("pre", "code") for c in _descendants(n)):
        return "Code sample"
    if n.tag in ("ul", "ol", "dl", "menu"):
        return "Scrollable list"
    return "Scrollable table" if n.tag == "table" or any(c.tag == "table" for c in _descendants(n)) else "Scrollable content"


def _locatable(n: Node) -> bool:
    """True when _tag_src can find this exact tag (a bare <div> would match the first div on the page)."""
    return any(n.attrs.get(k) for k in ("id", "class", "aria-label", "href", "style"))


def _drop_attr(tag: str, attr: str) -> str:
    return re.sub(rf"\s{attr}\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", tag, count=1, flags=re.I)


def _label_edits(d: Doc):
    """None if no link/button carries aria-label(ledby); else [(old tag, new tag, evidence)] for each mismatch."""
    cands = [n for n in d.nodes if (n.attrs.get("aria-label", "").strip() or n.attrs.get("aria-labelledby"))
             and not d.hidden(n) and (_role(n) in _NAME_FROM_CONTENT if _role(n) else
                                      n.tag in ("button", "summary") or (n.tag == "a" and "href" in n.attrs))]
    if not cands:
        return None
    out = []
    for n in cands:
        seen, name = _curate(_visible_text(d, n)), _curate(_label_text(d, n))
        # whole words, as axe 4.14 does: "REW" is not in "Rewind 10 seconds"; icon-only or one glyph is not judged
        if len(seen) < 2 or not name or re.search(rf"(?<!\w){re.escape(seen)}(?!\w)", name):
            continue
        attr = "aria-labelledby" if n.attrs.get("aria-labelledby") else "aria-label"
        old = _tag_src(d, n)
        out.append((old, _drop_attr(old, attr) if _locatable(n) else None,
                    f'{old} shows "{_short(_visible_text(d, n), 30)}" but {attr}="{_short(n.attrs[attr], 40)}": '
                    f'delete {attr}="{n.attrs[attr]}" from this tag'))
    return out


def _scroll_edits(d: Doc):
    # ponytail: no layout here, so any element that MAY scroll is checked (axe only flags boxes whose content really
    # overflows). Media-query rules count too: axe runs at phone width, where table wrappers do scroll.
    boxes = []
    for r in d.rules:
        if r.parsed and not r.state and not r.pseudo_el and any(_SCROLLS.search(r.decls.get(p, ("",))[0]) for p in _OVERFLOW):
            boxes += [n for n in d.nodes if n not in boxes and _match(n, r.parsed)]
    boxes += [n for n in d.nodes if n not in boxes and any(p in _OVERFLOW and _SCROLLS.search(v)
                                                           for p, v, _i in _decl_list(n.attrs.get("style", "")))]
    # a box a script fills is still checked: extra tabindex on a box that ends up holding buttons costs nothing
    boxes = [n for n in boxes if n.tag not in ("html", "body") and not d.hidden(n)]
    if not boxes:
        return None
    out = []
    for n in boxes:
        if _focusable(n) or any(_focusable(c) for c in _descendants(n)):
            continue
        old = _tag_src(d, n)
        named = n.attrs.get("aria-label") or n.attrs.get("aria-labelledby")
        role = {} if n.tag in _KEEP_ROLE else {"role": "region"}  # role=region on an <ol> breaks its list items
        new = _add_attrs(old, {"tabindex": "0", **role, **({} if named else {"aria-label": _scroll_label(d, n)})})
        out.append((old, new if _locatable(n) else None, f"{old} scrolls with nothing focusable: change it to {new}"))
    return out


def _aria_name_edits(d: Doc):
    named = [n for n in d.nodes if (n.attrs.get("aria-label", "").strip() or n.attrs.get("aria-labelledby", "").strip())
             and n.attrs.get("aria-hidden") != "true" and not d.hidden(n)]
    if not named:
        return None
    out = []
    for n in named:
        role = _role(n)
        if not (role in _NO_NAME_ROLES if role else n.tag in _NO_NAME_TAGS or (n.tag == "a" and "href" not in n.attrs)):
            continue
        if _visible_text(d, n) or _js_filled(d, n):  # text inside is still read out: axe says "needs review", not fail
            continue
        old, attr = _tag_src(d, n), "aria-label" if n.attrs.get("aria-label", "").strip() else "aria-labelledby"
        new = _add_attrs(_drop_attr(old, "role"), {"role": "img"})
        out.append((old, new if _locatable(n) else None, f"{old} has {attr} but no role that allows a name: change it to {new}"))
    return out


A11Y_EDITS = {"label-in-name": _label_edits, "scrollable-focusable": _scroll_edits, "aria-naming-prohibited": _aria_name_edits}


def a11y_edits(d: Doc, rule_id: str) -> list[list[str]]:
    """[old tag, new tag] pairs that fix rule_id on this page, for a literal find-and-replace (check_site's delta)."""
    fn = A11Y_EDITS.get(rule_id)
    seen, out = set(), []
    for old, new, _ev in (fn(d) or []) if fn else []:
        if new and old not in seen and old in d.html:
            seen.add(old)
            out.append([old, new])
    return out


def _evidence(edits) -> list[str] | None:
    return None if edits is None else [e for _o, _n, e in edits][:8]


@rule("label-in-name", 5, "A link or button has an aria-label that does not contain its visible text, so voice-control "
      "users who say what they see cannot activate it.",
      "Delete the aria-label so the visible text is the name: <a href=\"/\" aria-label=\"Acme home\">Acme</a> becomes "
      "<a href=\"/\">Acme</a> (or start the aria-label with the exact visible text).",
      "WCAG 2.5.3 Label in Name / axe label-content-name-mismatch")
def _label_in_name(d: Doc):
    return _evidence(_label_edits(d))


@rule("scrollable-focusable", 4, "A scrolling box (overflow auto or scroll) holds nothing focusable, so keyboard users "
      "cannot scroll it.", 'Add tabindex="0" role="region" aria-label="<what it holds>" to the scrolling element.',
      "WCAG 2.1.1 Keyboard / axe scrollable-region-focusable")
def _scrollable(d: Doc):
    return _evidence(_scroll_edits(d))


@rule("aria-naming-prohibited", 4, "aria-label or aria-labelledby on an element that cannot be named (a div, span or p "
      "with no role), so screen readers ignore the label and announce nothing.",
      '<div class="dots" aria-label="Roast: dark" role="img">: add role="img" (a picture of a value), or delete the '
      'aria-label and put the words in visible text.',
      "WCAG 4.1.2 Name, Role, Value / axe aria-prohibited-attr")
def _aria_prohibited(d: Doc):
    return _evidence(_aria_name_edits(d))


# ---- colour and contrast

def _bg_candidates(d: Doc, n: Node):
    """Possible background colours behind a node (solid layers composited; gradient stops listed)."""
    layers = []
    for a in [n, *n.ancestors()]:
        if a.tag == "#root":
            break
        st = d.declared(a)
        img = d.resolve(a, st.get("background-image", "")) if "background-image" in st else ""
        col = parse_color(d.resolve(a, st["background-color"])) if st.get("background-color") else None
        thin = re.search(r"(?:^|[/\s])0*[0-8](?:\.\d+)?px\b", (img.split("/", 1)[1] if "/" in img else "")
                         + " " + st.get("background-size", ""))
        if _GRAD.search(img) and not thin:  # a gradient sized a few px tall is an underline or rule, not a ground
            stops = [parse_color(c) for c in re.findall(r"#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?|oklch)\([^)]*\)", img)]
            stops = [s for s in stops if s]
            if stops:
                # the gradient paints over this element's own background-color, which paints over its parent
                under = _bg_candidates(d, a.parent)[0] if a.parent is not None and a.parent.tag != "#root" else (255.0, 255.0, 255.0)
                if col and col[3] > 0:
                    under = over(col, under)
                grounds = [over(s, under) for s in stops]
                if "transparent" in img.lower() or any(s[3] < 0.99 for s in stops):
                    grounds.append(under)  # a see-through stop (grid lines, fades) shows the ground itself
                out = []
                for g in grounds:
                    for c in reversed(layers):
                        g = over(c, g)
                    out.append(g)
                return out
        if col and col[3] > 0:
            layers.append(col)
            if col[3] >= 0.99:
                break
    base = (255.0, 255.0, 255.0)
    for c in reversed(layers):
        base = over(c, base)
    return [base]


def _opacity(d: Doc, n: Node) -> float:
    o = 1.0
    for a in [n, *n.ancestors()]:
        if a.tag == "#root":
            break
        try:
            o *= float(d.resolve(a, d.declared(a).get("opacity", "1")))
        except ValueError:
            pass
    return o


def _text_pairs(d: Doc):
    for n in d.text_nodes():
        st = d.declared(n)
        if "text" in (st.get("background-clip", "") + st.get("-webkit-background-clip", "")).lower():
            continue
        raw = d.get(n, "color")
        if n.tag == "a" and "href" in n.attrs and "color" not in d.declared(n):
            raw = "#0000ee"  # the browser's own link colour beats the inherited text colour
        fg = parse_color(raw) if raw else (0, 0, 0, 1.0)
        if fg is None or fg[3] == 0:
            continue
        if n.tag in ("option", "optgroup") or not re.search(r"[^\W_]", n.text):
            continue  # OS-drawn list items; glyph-only text ("&", "|◀") that axe does not judge either
        op = _opacity(d, n)
        if op < 0.1:  # a scroll-reveal start state (opacity:0 until JS adds a class): judge the revealed text
            op = 1.0
        px_lo, px_hi = d.font_px(n)
        weight = d.get(n, "font-weight") or "400"
        bold = weight in ("bold", "bolder") or (weight.isdigit() and int(weight) >= 700)
        for bg in _bg_candidates(d, n):
            eff = over((fg[0], fg[1], fg[2], fg[3] * op), bg)
            yield n, eff, bg, (px_lo >= 24 or (px_lo >= 18.66 and bold))


@rule("contrast-aa", 8, "Text that fails WCAG AA contrast (4.5:1, or 3:1 for large text).",
      "Darken the text or lighten the background until the pair reaches 4.5:1 (3:1 at 24px+).", "WCAG 1.4.3 / Impeccable low-contrast")
def _contrast(d: Doc):
    if not d.text_nodes():
        return None
    by_node: dict = {}
    for n, fg, bg, large in _text_pairs(d):
        fg, bg = tuple(round(c) for c in fg), tuple(round(c) for c in bg)
        by_node.setdefault(n.idx, (n, large, []))[2].append((fg, bg, _ratio(fg, bg)))
    bad, seen = [], set()
    for n, large, pairs in by_node.values():
        need = 3.0 if large else 4.5
        # ponytail: over a gradient (several candidate grounds) fail only when every stop fails; axe calls a gradient
        # "needs review", and one passing stop usually means the text sits on that end.
        if all(r < need for _f, _b, r in pairs):
            fg, bg, r = min(pairs, key=lambda p: p[2])
            if (fg, bg) not in seen:
                seen.add((fg, bg))
                bad.append(f"\"{_short(n.text, 24)}\" {_hex(fg)} on {_hex(bg)} is {r:.1f}:1, needs {need:g}:1: "
                           f"set color:{_passing(fg, bg, need)}")
    return bad[:8]


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(x) for x in c[:3])


def _passing(fg, bg, need: float) -> str:
    """The closest colour to fg (mixed toward black or white) that reaches `need` on bg."""
    best = None
    for target in ((0, 0, 0), (255, 255, 255)):
        for step in range(1, 21):
            t = step / 20
            c = tuple(round(f + (g - f) * t) for f, g in zip(fg[:3], target))
            if _ratio(c, bg) >= need + 0.1:
                best = min(best or (t, c), (t, c))
                break
    return _hex(best[1] if best else ((0, 0, 0) if _ratio((0, 0, 0), bg) > _ratio((255, 255, 255), bg) else (255, 255, 255)))


@rule("ai-palette", 4, "Violet/purple gradient: the most recognisable generated-page palette.",
      "Pick a palette with a reason (OKLCH, one accent); keep violet out of gradients.", "Impeccable ai-color-palette / gate")
def _palette(d: Doc):
    ev = []
    for m in re.finditer(r"(?:linear|radial|conic)-gradient\(([^;{}]*)\)", d.css_raw + " ".join(n.attrs.get("style", "") for n in d.nodes), re.I):
        body = m.group(1)
        if re.search(r"purple|violet|indigo", body, re.I):
            ev.append(_short(body, 50))
            continue
        for c in re.findall(r"#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?|oklch)\([^)]*\)", body):
            p = parse_color(c)
            if p and p[3] > 0.3:
                h, s = hue_of(p)
                if 255 <= h <= 295 and s > 0.35:
                    ev.append(_short(body, 50))
                    break
    return ev[:3]


@rule("gradient-text", 3, "Gradient-filled text.", "Use one solid text colour; emphasise with weight or size.", "Impeccable gradient-text")
def _gradtext(d: Doc):
    ev = [r.selector for r in d.rules if r.decls.get("background-clip", ("",))[0] == "text" or
          r.decls.get("-webkit-background-clip", ("",))[0] == "text"]
    return ev[:3]


@rule("side-stripe", 3, "Thick coloured side border on a rounded card or callout.",
      "Use a full hairline border, a background tint or a leading icon instead of a side stripe.", "Impeccable side-tab")
def _stripe(d: Doc):
    ev = []
    for r in d.rules:
        for side in ("left", "right"):
            w = r.decls.get(f"border-{side}-width")
            c = r.decls.get(f"border-{side}-color")
            if w and c:
                lo = d.length(w[0])
                if lo and lo[1] >= 3 and parse_color(c[0]) and (r.decls.get("border-radius") or re.search(r"card|callout|alert|note|quote|tab", r.selector, re.I)):
                    ev.append(r.selector)
    return ev[:3]


@rule("glow-shadow", 3, "Coloured glow shadows (blurred, saturated, offset-free).",
      "Use a neutral, low-opacity shadow with a small offset, or none.", "Impeccable dark-glow / gate glowShadows")
def _glow(d: Doc):
    ev = []
    for r in d.rules:
        sh = r.decls.get("box-shadow")
        if not sh:
            continue
        for one in _split_top(sh[0], ","):
            col = [parse_color(t) for t in re.findall(r"#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?|oklch)\([^)]*\)", one)]
            nums = [float(x) for x in re.findall(r"(-?\d*\.?\d+)px", one)]
            if col and col[0] and len(nums) >= 3 and nums[2] >= 20 and abs(nums[0]) <= 2 and abs(nums[1]) <= 8 and \
                    hue_of(col[0])[1] > 0.5 and col[0][3] > 0.15:
                ev.append(r.selector)
    return ev[:3]


# ---- typography

def _body_text_nodes(d: Doc):
    return [n for n in d.text_nodes() if len(n.full_text()) >= 40 and n.tag in ("p", "li", "div", "span", "td", "dd", "blockquote", "a")]


def _prose_nodes(d: Doc):
    """Body copy proper: display-size statements (over 26px) are headlines in disguise and follow heading rules."""
    ns = _body_text_nodes(d)
    return [n for n in ns if d.font_px(n)[1] <= 26]


@rule("body-size", 4, "Body text is smaller than 16px.", "Set body copy to at least 1rem (16px); use clamp() to grow it.", "WCAG 1.4.4 / ui-ux-pro-max")
def _bodysize(d: Doc):
    ns = _body_text_nodes(d)
    if not ns:
        return None
    small = [(n, d.font_px(n)[0]) for n in ns if d.font_px(n)[0] < 15.99]
    return [f"{_short(n.text, 24)} at {px:.0f}px" for n, px in small[:6]]


@rule("min-text-size", 3, "Text smaller than 12px.", "Nothing below 12px; keep labels at 12px or more.", "Impeccable tiny-text / ui-ux-pro-max")
def _mintext(d: Doc):
    ns = d.text_nodes()
    if not ns:
        return None
    return [f"{_short(n.text, 24)} at {d.font_px(n)[0]:.0f}px" for n in ns if d.font_px(n)[0] < 11.99][:6]


@rule("line-length", 4, "Paragraphs run past about 75 characters per line.", "Cap prose at max-width: 65ch-75ch.", "Impeccable line-length")
def _linelen(d: Doc):
    paras = [n for n in d.find("p", "li", "blockquote") if len(n.full_text()) > 100 and not d.hidden(n)]
    if not paras:
        return None
    bad = []
    for n in paras:
        lim = None
        for a in [n, *n.ancestors()]:
            if a.tag == "#root":
                break
            mw = d.get(a, "max-width", inherit=False)
            if mw:
                lo = d.length(mw, d.font_px(a))
                if lo:
                    px = lo[1]
                    ch = px / (d.font_px(n)[1] * 0.5)
                    lim = ch if lim is None else min(lim, ch)
            par = a.parent
            if par is not None and par.tag != "#root":
                gtc = d.get(par, "grid-template-columns", inherit=False) or ""
                if gtc and len(re.findall(r"\b\d*\.?\d+(?:fr|px|rem|%)|repeat\(|minmax\(|auto-fit|auto-fill", gtc)) >= 2:
                    lim = min(lim, 70) if lim else 70
        if lim is None or lim > 80:
            bad.append(_short(n.full_text(), 36))
    return bad[:5]


@rule("line-height", 3, "Body line-height under 1.4.", "Set line-height 1.5 to 1.7 on body copy.", "WCAG 1.4.12 / ui-ux-pro-max")
def _lh(d: Doc):
    ns = _prose_nodes(d)
    if not ns:
        return None
    bad = []
    for n in ns:
        raw = d.get(n, "line-height")
        px = d.font_px(n)[0]
        if not raw or raw == "normal":
            ratio = 1.2
        elif re.fullmatch(r"\d*\.?\d+", raw):
            ratio = float(raw)
        elif raw.endswith("%"):
            ratio = float(raw[:-1]) / 100
        else:
            ln = d.length(raw, d.font_px(n))
            ratio = (ln[0] / px) if ln else 1.5
        if ratio < 1.4:
            bad.append(f"{_short(n.text, 24)} at {ratio:.2f}")
    return bad[:4]


def _sizes_used(d: Doc) -> list[tuple[str, float]]:
    out = {}
    for r in d.rules:
        if "font-size" in r.decls:
            raw = r.decls["font-size"][0]
            out[raw] = None
    for n in d.nodes:
        for p, v, _ in _decl_list(n.attrs.get("style", "")):
            if p == "font-size":
                out[v] = None
    res = []
    for raw in out:
        v = raw
        if "var(" in v:
            v = d.resolve(d.top, v)
            # custom properties live on :root in generated pages; try every declared value otherwise
            if "var(" in v or not v:
                res.append((raw, -1.0))
                continue
        ln = d.length(v)
        res.append((raw, ln[1] if ln else -1.0))
    return res


@rule("type-hierarchy", 4, "Headline is not clearly larger than body text (less than 2.2x).",
      "Give the h1 a size at least 2.2x body, with a modular scale between them.", "Impeccable flat-type-hierarchy / gate")
def _hier(d: Doc):
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    body = _prose_nodes(d)
    if not h1 or not body:
        return None
    body_px = sorted(d.font_px(n)[1] for n in body)[len(body) // 2]
    r = d.font_px(h1[0])[1] / body_px
    return [] if r >= 2.2 else [f"h1 is {r:.1f}x body"]


@rule("type-scale", 4, "Font sizes are unsystematic: too many, or near-duplicates (15px next to 16px).",
      "Pick one modular scale (1.2 to 1.333) and use only its steps, ideally as CSS variables.", "Impeccable flat-type-hierarchy / ui-ux-pro-max")
def _scale(d: Doc):
    used = _sizes_used(d)
    if not used:
        return None
    ev = []
    if len(used) > 10:
        ev.append(f"{len(used)} different font-size values")
    px = sorted({round(p, 1) for _, p in used if p > 0})
    ev += [f"{a:g}px and {b:g}px" for a, b in zip(px, px[1:]) if b / a < 1.08 and b - a > 0.01 and b < 80][:3]
    return ev


_SPACING_PROPS = re.compile(r"^(margin|padding)-(top|right|bottom|left)$|^(row-|column-)?gap$|^(top|right|bottom|left)$")


@rule("spacing-scale", 4, "Spacing values are off a 4px grid.", "Use a 4/8px spacing scale (4, 8, 12, 16, 24, 32, 48, 64...) via variables.",
      "ui-ux-pro-max (4/8dp rhythm) / Impeccable layout")
def _spacing(d: Doc):
    vals = []
    for r in d.rules:
        for p, (v, _) in r.decls.items():
            if _SPACING_PROPS.match(p) and "var(" not in v and "calc" not in v and "clamp" not in v:
                for tok in v.split():
                    ln = d.length(tok) if re.fullmatch(r"-?\d*\.?\d+(px|rem)", tok) else None
                    if ln and ln[0] == ln[1] and ln[0] > 0:
                        vals.append((p, tok, ln[0]))
    if len(vals) < 4:
        return None
    off = [f"{p}:{t}" for p, t, px in vals if abs(px / 4 - round(px / 4)) > 0.01 and px > 2]
    return off[:6] if len(off) / len(vals) > 0.1 else []


@rule("font-count", 3, "More than two font families.", "Use at most two families: one display, one text.", "Impeccable typeset (cap on families)")
def _fcount(d: Doc):
    fams = _families(d)
    if not fams:
        return None
    return [", ".join(sorted(fams))] if len(fams) > 2 else []


def _stacks(d: Doc) -> list[str]:
    out = []
    for r in d.rules:
        if "font-family" in r.decls:
            out.append(r.decls["font-family"][0])
    for n in d.nodes:
        for p, v, _ in _decl_list(n.attrs.get("style", "")):
            if p == "font-family":
                out.append(v)
    resolved = []
    for s in out:
        s = d.resolve(d.top, s) if "var(" in s else s
        resolved.append(s)
    return [s for s in resolved if s and "var(" not in s]


def _first_family(stack: str) -> str:
    return _split_top(stack, ",")[0].strip().strip("\"'").lower()


def _families(d: Doc) -> set[str]:
    return {f for f in (_first_family(s) for s in _stacks(d)) if f and f not in _GENERIC and f not in ("inherit", "initial")}


def _overused() -> set[str]:
    _dials()
    return {f.lower() for f in OVERUSED_FONTS}


@rule("overused-font", 4, "Uses a font that generated pages default to (Inter, Roboto, Poppins, Space Grotesk...).",
      "Pick a face with character and a reason; pair a display face with a text face.", "Impeccable overused-font / gate overused-font")
def _overfont(d: Doc):
    stacks = _stacks(d)
    if not stacks:
        return None
    over_ = _overused()
    return sorted({f for f in (_first_family(s) for s in stacks) if f in over_})


@rule("default-font-stack", 3, "Only browser-default fonts: no typographic decision was made.",
      "Declare real font families with a system fallback.", "gate default-font-stack")
def _defstack(d: Doc):
    if not d.text_nodes():
        return None
    stacks = _stacks(d)
    firsts = {_first_family(s) for s in stacks}
    if not stacks:
        return ["no font-family declared"]
    return [] if any(f not in DEFAULT_STACKS and f not in _GENERIC for f in firsts) else sorted(firsts)


@rule("font-fallback", 2, "A font stack does not end in a generic family.", "End every font-family list with serif, sans-serif or monospace.", "web.dev font best practices")
def _fallback(d: Doc):
    stacks = _stacks(d)
    if not stacks:
        return None
    return [_short(s, 50) for s in stacks if _split_top(s, ",")[-1].strip().strip("\"'").lower() not in _GENERIC
            and not s.strip().lower() in ("inherit", "initial")][:3]


@rule("font-display", 2, "Web fonts load without font-display: swap (invisible text while loading).",
      "Add display=swap to the Google Fonts URL or font-display: swap to @font-face.", "web.dev font-display")
def _fdisplay(d: Doc):
    links = [n.attrs.get("href", "") for n in d.head_links if "fonts.googleapis.com/css" in n.attrs.get("href", "")]
    faces = d.font_faces
    if not links and not faces:
        return None
    return [f"{_short(h, 40)} lacks display=swap" for h in links if "display=swap" not in h] + \
           ["@font-face without font-display" for f in faces if "font-display" not in f]


@rule("hero-size", 2, "Headline is oversized (over 96px) or its letters are crushed together.",
      "Cap display type at 6rem and keep letter-spacing at -0.04em or looser.", "Impeccable oversized-h1 / extreme-negative-tracking")
def _hero(d: Doc):
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    if not h1:
        return None
    n = h1[0]
    ev = []
    if d.font_px(n)[1] > 96.5:
        ev.append(f"h1 up to {d.font_px(n)[1]:.0f}px")
    ls = d.get(n, "letter-spacing")
    if ls:
        ln = d.length(ls, d.font_px(n))
        if ln and ln[1] / d.font_px(n)[1] < -0.04:
            ev.append(f"letter-spacing {ls}")
    return ev


@rule("heading-balance", 1, "Headings are not balanced (ragged last lines).", "Add text-wrap: balance to h1-h3.", "Impeccable typeset")
def _balance(d: Doc):
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    if not h1:
        return None
    return [] if (d.get(h1[0], "text-wrap", inherit=True) or "").strip() in ("balance", "pretty") else ["h1 without text-wrap"]


@rule("body-text-style", 2, "Justified or all-caps body text.", "Left-align prose; reserve uppercase for short labels.", "Impeccable justified-text / all-caps-body")
def _bodystyle(d: Doc):
    ns = [n for n in d.text_nodes() if len(n.full_text()) > 80]
    if not ns:
        return None
    bad = []
    for n in ns:
        if (d.get(n, "text-align") or "") == "justify":
            bad.append("justified: " + _short(n.text, 24))
        if (d.get(n, "text-transform") or "") == "uppercase":
            bad.append("uppercase: " + _short(n.text, 24))
    return bad[:3]


# ---- layout, touch, focus, motion

def _target_nodes(d: Doc) -> list[Node]:
    out = []
    for n in d.nodes:
        if d.hidden(n):
            continue
        if n.tag == "button" or n.attrs.get("role") == "button" or (n.tag == "input" and n.attrs.get("type", "") in ("submit", "button")):
            out.append(n)
        elif n.tag == "a" and "href" in n.attrs:
            st = d.declared(n)
            if n.is_inside("nav", "header", "footer") or any(re.search(r"btn|button|cta", c, re.I) for c in n.classes) \
                    or any(k.startswith("padding") for k in st):
                out.append(n)
    return out


def _target_height(d: Doc, n: Node) -> float | None:
    st = d.declared(n)
    fs = d.font_px(n)[0]
    best = 0.0
    for prop in ("min-height", "height"):
        if prop in st:
            ln = d.length(d.resolve(n, st[prop]), (fs, fs))
            if ln:
                best = max(best, ln[0])
    pad = 0.0
    for side in ("top", "bottom"):
        v = d.get(n, f"padding-{side}", inherit=False)
        ln = d.length(v, (fs, fs)) if v else None
        pad += ln[0] if ln else 0.0
    raw = d.get(n, "line-height")
    lh = (float(raw) * fs if raw and re.fullmatch(r"\d*\.?\d+", raw) else (d.length(raw, (fs, fs)) or (fs * 1.2,))[0] if raw and raw != "normal" else fs * 1.2)
    return max(best, lh + pad)


@rule("tap-targets", 4, "Buttons and navigation links shorter than 44px.", "Give every control min-height: 44px (2.75rem) with comfortable padding.",
      "WCAG 2.5.8 / Apple HIG / ui-ux-pro-max (44x44)")
def _taps(d: Doc):
    ts = _target_nodes(d)
    if not ts:
        return None
    bad = []
    for n in ts:
        h = _target_height(d, n)
        if h is not None and h < 43.5:
            bad.append(f"{_short(_acc_name(d, n) or n.tag, 20)} ~{h:.0f}px")
    return bad[:6]


@rule("focus-visible", 5, "No visible keyboard focus style (or outlines are removed).",
      "Add :focus-visible { outline: 3px solid <accent>; outline-offset: 3px } and never remove outlines without a replacement.",
      "WCAG 2.4.7 / ui-ux-pro-max")
def _focus(d: Doc):
    if not d.find("a", "button", "input", "select", "textarea"):
        return None
    good = bad = False
    for r in d.rules:
        if ":focus" not in r.selector:
            continue
        o = r.decls.get("outline", ("",))[0].lower() + " " + r.decls.get("outline-style", ("",))[0].lower() + " " + r.decls.get("outline-width", ("",))[0]
        has_ring = (o.strip() and not re.search(r"\bnone\b|(^|\s)0(px)?(\s|$)", o)) or "box-shadow" in r.decls or "border-color" in r.decls
        if has_ring:
            good = True
        elif re.search(r"\bnone\b|(^|\s)0(px)?(\s|$)", o) and ":focus-visible" not in r.selector:
            bad = True
    for r in d.rules:
        if r.decls.get("outline", ("",))[0].lower() in ("none", "0") and ":focus" not in r.selector:
            bad = bad or r.selector.strip() in ("*", "a", "button", "input", "a:active")
    if good and not bad:
        return []
    return ["outline removed with no replacement"] if bad else ["no :focus-visible style"]


@rule("reduced-motion", 4, "Animations ignore prefers-reduced-motion.", "Wrap motion in, or switch it off with, @media (prefers-reduced-motion: reduce).",
      "WCAG 2.3.3 / Impeccable animate")
def _rm(d: Doc):
    css = d.css_raw
    moves = bool(re.search(r"@keyframes|animation\s*:|animation-name|transition\s*:|scroll-behavior\s*:\s*smooth", css)) or \
        any(re.search(r"animation|transition", n.attrs.get("style", "")) for n in d.nodes)
    if not moves:
        return None
    return [] if "prefers-reduced-motion" in css else ["motion with no reduced-motion handling"]


@rule("no-fixed-widths", 4, "Fixed pixel widths wider than a phone (sideways scroll).", "Use max-width, %, fr or min() instead of width in px.",
      "WCAG 1.4.10 reflow / gate mobile-overflow")
def _fixed(d: Doc):
    ev = []
    for r in d.rules:
        for p in ("width", "min-width"):
            if p in r.decls:
                v = d.resolve(d.top, r.decls[p][0])
                m = re.fullmatch(r"\s*(\d*\.?\d+)(px|rem)\s*", v)
                if m and float(m.group(1)) * (16 if m.group(2) == "rem" else 1) > 480 and r.selector not in ("html", "body") and r.media_ok:
                    ev.append(f"{r.selector} {p}:{v}")
    for n in d.nodes:
        for p, v, _ in _decl_list(n.attrs.get("style", "")):
            m = re.fullmatch(r"(\d+)px", v)
            if p in ("width", "min-width") and m and int(m.group(1)) > 480:
                ev.append(f"inline {p}:{v}")
    return ev[:5]


@rule("identical-cards", 3, "Three or more identical rounded cards in a row (the generated feature-grid).",
      "Vary size and content shape: one lead tile, ruled columns or a list instead of equal cards.", "Impeccable identical card grids / gate identicalCardGrids")
def _cards(d: Doc):
    def sig(n: Node):
        return n.tag + "[" + ",".join(c.tag for c in n.children) + "]"

    def cardish(n: Node):
        rad = d.get(n, "border-radius", inherit=False) or "0"
        ln = d.length(rad.split()[0]) if rad.split() else None
        shadow = (d.get(n, "box-shadow", inherit=False) or "none") != "none"
        bw = d.get(n, "border-top-width", inherit=False) or "0"
        bwl = d.length(bw)
        return bool(ln and ln[1] >= 8 and (shadow or (bwl and bwl[1] > 0) or d.get(n, "background-color", inherit=False)))
    found = []
    for n in d.nodes:
        kids = [c for c in n.children if not d.hidden(c) and c.tag not in _SKIP_TEXT]
        if 3 <= len(kids) <= 8 and len({sig(k) for k in kids}) == 1 and cardish(kids[0]) and \
                all(20 < len(k.full_text()) < 500 for k in kids):
            found.append(f"{len(kids)} x {sig(kids[0])}")
    return found[:2] if found else ([] if d.nodes else None)


@rule("hero-eyebrow", 2, "Tiny uppercase label or pill above the headline.", "Drop the eyebrow; let the headline carry the message.",
      "Impeccable hero-eyebrow-chip / gate")
def _eyebrow(d: Doc):
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    if not h1 or h1[0].parent is None:
        return None
    sibs = h1[0].parent.children
    k = sibs.index(h1[0])
    if not k:
        return []
    prev = sibs[k - 1]
    t = prev.full_text()
    if t and len(t) < 40:
        tt = d.get(prev, "text-transform") or ""
        ls = d.get(prev, "letter-spacing") or ""
        rad = d.length(d.get(prev, "border-radius", inherit=False) or "0") or (0, 0)
        small = d.font_px(prev)[1] <= 15.5
        if small and (tt == "uppercase" or (ls and (d.length(ls, d.font_px(prev)) or (0, 0))[1] > 1) or rad[1] >= 12):
            return [_short(t, 30)]
    return []


@rule("centered-two-cta", 2, "Centred hero with exactly two call-to-action buttons.", "Left-align the hero or change the action structure.",
      "gate centered-two-cta-hero")
def _two(d: Doc):
    h1 = [n for n in d.find("h1") if not d.hidden(n)]
    if not h1 or h1[0].parent is None or h1[0].parent.tag == "#root":
        return None
    wrap = h1[0].parent
    btns = [n for n in _descendants(wrap) if n.tag in ("a", "button") and (any(re.search(r"btn|button|cta", c, re.I) for c in n.classes)
                                                                              or any(k.startswith("padding") for k in d.declared(n)))]
    return ["centred hero with two buttons"] if d.get(h1[0], "text-align") == "center" and len(btns) == 2 else []


def _descendants(n: Node):
    for c in n.children:
        yield c
        yield from _descendants(c)


@rule("infinite-motion", 2, "More than one endless animation, or an endless one that moves anything but transform/opacity.",
      "Keep at most one ambient loop, on one decorative element, transform only: `animation: drift 30s ease-in-out infinite alternate` "
      "with `@keyframes drift{to{transform:translate3d(1%,-1%,0)}}`. Delete every other `infinite`; animate entrances once.",
      "Impeccable marquee / pulsing-dot / gate; coordinator brief: one ambient loop on screen")
def _inf(d: Doc):
    loops = []
    for r in d.rules:
        a = r.decls.get("animation", ("",))[0] + " " + r.decls.get("animation-iteration-count", ("",))[0]
        if "infinite" in a and not re.search(r"spin|rotate|load|spinner", a, re.I):
            name = next((w for w in re.split(r"[\s,]+", a) if w in d.keyframes), None)
            loops.append((r.selector, name))
    ev = [f"{sel} (loop {i + 1})" for i, (sel, _) in enumerate(loops) if i >= 1]
    for sel, name in loops:
        if name and re.search(r"(?:^|[{;\s])(?!transform|opacity|filter|clip-path|stroke-dashoffset|translate|scale|rotate)[a-z-]+\s*:", re.sub(r"[a-z0-9%]+\{", "{", d.keyframes[name])):
            ev.append(f"{sel} animates more than transform/opacity")
    return ev[:3] if d.rules else None


@rule("bounce-easing", 2, "Bounce or elastic easing.", "Ease out with an exponential curve, e.g. cubic-bezier(.16,1,.3,1).", "Impeccable bounce-easing")
def _bounce(d: Doc):
    ev = []
    for m in re.finditer(r"cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", d.css_raw):
        y1, y2 = float(m.group(2)), float(m.group(4))
        if y1 < -0.01 or y1 > 1.01 or y2 < -0.01 or y2 > 1.01:
            ev.append(m.group(0))
    ev += re.findall(r"\b(?:bounce|elastic|spring)\w*", d.css_raw, re.I)[:2]
    return ev[:3] if d.css_raw else None


@rule("layout-animation", 2, "Animating layout properties (width, height, margin, top, left, or transition: all).",
      "Animate transform and opacity only.", "Impeccable layout-transition / ui-ux-pro-max")
def _layoutanim(d: Doc):
    ev = []
    for r in d.rules:
        t = r.decls.get("transition", ("",))[0] + " " + r.decls.get("transition-property", ("",))[0]
        if re.search(r"\ball\b|\b(width|height|top|left|right|bottom|margin|padding)\b", t):
            ev.append(f"{r.selector} {_short(t, 30)}")
    for name, body in d.keyframes.items():
        if re.search(r"(?:^|[{;\s])(width|height|top|left|right|bottom|margin[\w-]*|padding[\w-]*)\s*:", body):
            ev.append(f"@keyframes {name}")
    return ev[:4] if d.rules or d.keyframes else None


# ---- copy

@rule("placeholder-copy", 3, "Placeholder or unfinished copy (lorem ipsum, John Doe, TODO).", "Replace it with real text or remove the block.",
      "Polira gate placeholder-text")
def _placeholder(d: Doc):
    t = d.visible_text()
    if not t:
        return None
    m = PLACEHOLDER.search(t)
    return [m.group(0)] if m else []


@rule("buzzwords", 3, "Generic marketing phrases (seamless, supercharge, empower...).", "Say what the product literally does, with a concrete verb and noun.",
      "Impeccable marketing-buzzword / gate")
def _buzz(d: Doc):
    t = d.visible_text().lower()
    if not t:
        return None
    return sorted({b for b in BUZZ if re.search(b, t)})[:6]


@rule("emoji-icons", 2, "Emoji used as icons or bullets.", "Use drawn icons or none.", "gate / slop.py emoji-bullets")
def _emoji(d: Doc):
    rx = re.compile("[\U0001F000-\U0001FAFF☀-➿⭐✨]")
    hits = [n.text.strip()[:20] for n in d.text_nodes() if rx.match(n.text.strip()[:2] or " ")]
    return hits[:3] if len(hits) >= 2 else ([] if d.text_nodes() else None)


# ================================================================ scoring


def lint(html: str) -> dict:
    """Score `html` against RULES. Returns score (0-100), failed [{id, message, fix, weight, evidence}], passed ids, n/a ids."""
    doc = Doc(html or "")
    failed, passed, skipped = [], [], []
    for r in RULES:
        try:
            ev = r["fn"](doc)
        except Exception as e:  # a lint rule must never take the rebuild down; surface it as a skipped rule
            skipped.append(f"{r['id']} (error: {type(e).__name__})")
            continue
        if ev is None:
            skipped.append(r["id"])
        elif ev:
            failed.append({"id": r["id"], "message": r["message"], "fix": r["fix"], "weight": r["weight"],
                           "source": r["source"], "evidence": [str(x) for x in ev][:6]})
        else:
            passed.append(r["id"])
    total = sum(x["weight"] for x in RULES if x["id"] in passed) + sum(f["weight"] for f in failed)
    got = sum(x["weight"] for x in RULES if x["id"] in passed)
    return {"score": round(100 * got / total) if total else 0, "failed": sorted(failed, key=lambda f: -f["weight"]),
            "passed": passed, "not_applicable": skipped, "rules_total": len(RULES), "external_stylesheets": len(
                [n for n in doc.head_links if "stylesheet" in n.attrs.get("rel", "") and "fonts.googleapis" not in n.attrs.get("href", "")])}


def lint_html(html: str) -> dict:
    """Standalone entry point (no render needed): {score, failed: [{id, message, fix}], rules_total}."""
    r = lint(html)
    return {"score": r["score"], "failed": [{k: f[k] for k in ("id", "message", "fix")} for f in r["failed"]],
            "rules_total": r["rules_total"]}


from . import rules_extra  # noqa: E402,F401  (registers the modern-platform, motion and perception rules)
