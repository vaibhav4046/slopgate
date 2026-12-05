"""Slop to product: rebuild a slop landing page around what it actually says.

Input: the HTML of a generated-looking page. Output: a new page that keeps
only the page's own concrete statements (verbatim clauses), drops the hype,
unsourced stats, fake testimonials, fake logo rows and dead links, and sets
them in a designed layout with an original SVG mark, favicon and share card.

It never invents copy, numbers, quotes or logos: every sentence on the new
page is a clause of the old one (tests enforce this). What it cannot fix
without a human (no concrete description, no product visual) is reported in
``needs_human`` instead of being filled with made-up text.
"""
from __future__ import annotations

import hashlib
import html as htmlmod
import re
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlparse

from .gate.brief import BANNED_FONTS, FONT_PAIRS, _tokens, palette
from .gate.checks import BUZZ, CADENCE, NOT_X_ITS_Y, PLACEHOLDER, _dials
from .gate.ledger import NUM as CLAIM_NUM, QUOTE as CLAIM_QUOTE, TRUST as CLAIM_TRUST

# ---------------------------------------------------------------- extraction

_SKIP = {"script", "style", "svg", "noscript", "template", "head"}
_BLOCK = {"h1", "h2", "h3", "h4", "p", "li", "blockquote", "figcaption", "dd", "dt", "td", "div"}
# Nav, buttons and forms are UI, not statements about the product.
_SKIP_TEXT = {"nav", "button", "form", "select", "label"}


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self.blocks: list[tuple[str, str]] = []  # (tag, text) in document order
        self.links: list[tuple[str, str]] = []   # (href, text)
        self.images: list[dict] = []
        self._stack: list[str] = []
        self._skip = 0
        self._buf: list[str] | None = None
        self._buf_tag = ""
        self._link: list | None = None
        self._in_title = False
        self.lang = ""

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "html" and not self.lang:
            self.lang = a.get("lang", "").strip()
        if tag == "br" and self._buf is not None:
            self._buf.append(" ")
        if (tag in _SKIP and tag != "head") or tag in _SKIP_TEXT:
            self._skip += 1
            return
        if tag == "title" and self._skip == 0 and not self.title:  # not an <svg><title>, first one only
            self._in_title = True
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key:
                self.meta[key] = a.get("content", "")
        elif tag == "img":
            self.images.append({"src": a.get("src", ""), "alt": a.get("alt", ""),
                                "w": _int(a.get("width")), "h": _int(a.get("height"))})
        elif tag == "a":
            self._link = [a.get("href", ""), []]
        if tag in _BLOCK and self._skip == 0:
            self._flush()
            self._buf, self._buf_tag = [], tag

    def handle_endtag(self, tag):
        if (tag in _SKIP and tag != "head") or tag in _SKIP_TEXT:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._link is not None:
            self.links.append((self._link[0], _clean_ws("".join(self._link[1]))))
            self._link = None
        if tag == self._buf_tag:
            self._flush()

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._link is not None:
            self._link[1].append(data)
        if self._skip:
            return
        if self._buf is not None:
            self._buf.append(data)

    def _flush(self):
        if self._buf is not None:
            text = _clean_ws("".join(self._buf))
            if text:
                self.blocks.append((self._buf_tag, text))
        self._buf, self._buf_tag = None, ""


def _int(v):
    try:
        return int(str(v).rstrip("px"))
    except (TypeError, ValueError):
        return 0


def _clean_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- filtering

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⭐✨️‍]+")
_STAT = re.compile(r"\d[\d,.]*\s*(?:\+|%|k\b|m\b|x\b|★|stars?\b)|\b(?:users|customers|teams|companies|uptime|"
                   r"rating|reviews|downloads|trusted by|loved by|join(?:ed)? (?:over|more than))\b", re.I)
_QUOTE = re.compile(r"[“\"].{8,300}?[”\"]\s*[—–-]\s*\w")
_SUPERLATIVE = re.compile(r"(?<!\w)(?:the (?:most|best|only|leading|ultimate|first)\b|#1\b|number one|world'?s|"
                          r"industry[- ]leading|top[- ]rated|award[- ]winning|all[- ]in[- ]one|intuitive|effortless(?:ly)?|"
                          r"powerful|magic(?:al)?|10x)", re.I)
_FILLER_TAIL = re.compile(r"(?:,?\s*and (?:more|beyond|everything in between|so much more|much more)|"
                          r"like never before)\s*[.!]*$", re.I)
# A sentence ends at .!? unless the next word is lowercase ("the U.S. and Canada")
# or the dot belongs to a title ("Dr. Smith").
_CLAUSE_SPLIT = re.compile(r"\s+[—–]\s+|;\s+|(?<=[.!?])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bSt\.)"
                           r"(?<!\bMrs\.)(?<!\bvs\.)(?<!\bNo\.)(?<!\bInc\.)(?<!\bLtd\.)\s+(?![a-z])")
_GENERIC = re.compile(r"^(?:get started|sign up|learn more|watch demo|book a demo|try (?:it )?free|"
                      r"start (?:your )?free trial|contact us|all rights reserved|privacy|terms)\b", re.I)


def _banned() -> list[re.Pattern]:
    words = list(BUZZ) + [p for p in _dials().get("copy_banned_phrases", []) if len(p) > 3]
    return [re.compile(r"\b" + w.lower() + r"\b") for w in words]


# Cookie keys, tracker ids, template tokens, escaped markup, hashes: not copy.
_MACHINE = re.compile(r"[<>{}]|#\w+#|\b\w*_\w*_\w*\b|\S{28,}|\b(?=\w*\d)(?=\w*[a-z])\w{20,}\b")


def _why_dropped(clause: str, banned: list[re.Pattern], min_words: int = 3) -> str | None:
    low = clause.lower()
    if _MACHINE.search(clause):
        return "machine text (code, ids, tokens), not copy"
    if PLACEHOLDER.search(clause):
        return "placeholder copy"
    if _QUOTE.search(clause) or CLAIM_QUOTE.search(clause) or clause[:1] in "“\"" or "“" in clause or "”" in clause:
        return "unattributed testimonial"
    if _STAT.search(clause) or CLAIM_NUM.search(clause) or CLAIM_TRUST.search(clause):
        return "unsourced stat or social proof"
    if _SUPERLATIVE.search(clause):
        return "unproven superlative"
    for p in banned:
        if p.search(low):
            return f"generic marketing phrase ({p.pattern.strip(chr(92) + 'b')})"
    if CADENCE.search(clause) or NOT_X_ITS_Y.search(clause):
        return "AI punchline cadence"
    if _GENERIC.match(clause):
        return "generic call to action"
    if _FILLER_TAIL.search(clause):
        return "filler ending (\"and more\")"
    words = re.findall(r"[^\W\d_]{2,}", clause)  # letters in any script
    if len(words) >= 6 and len({w.lower() for w in words}) * 2 <= len(words):
        return "repeated words, not a sentence"
    # Scripts written without spaces (Japanese, Chinese) are one "word": count characters instead.
    if len(words) < min_words and len(re.findall(r"[^\W\d_a-zA-Z]", clause)) < 6:
        return "too short to say anything"
    return None


_MAX_SECTIONS = 6
_MAX_CLAUSE = 400  # also bounds regex work per clause on 2 MB inputs


def clean_clauses(text: str, banned: list[re.Pattern], min_words: int = 3) -> tuple[list[str], list[dict]]:
    """Split text into clauses; keep the concrete ones verbatim (trimmed)."""
    kept, dropped = [], []
    prev_dropped = False
    for raw in _CLAUSE_SPLIT.split(_EMOJI.sub("", text)):
        clause = raw.strip(" ,.!—–-")
        if not clause:
            continue
        if len(clause) > _MAX_CLAUSE:
            why = "too long to be one checkable claim"
        elif prev_dropped and clause[:1].islower():
            why = "rest of a removed sentence"  # "Acme Inc. makes..." must not become "Makes..."
        else:
            why = _why_dropped(clause, banned, min_words)
        prev_dropped = bool(why)
        (dropped.append({"text": raw.strip(), "reason": why}) if why else kept.append(clause))
    return kept, dropped


def _sentence(c: str) -> str:
    if c.split()[0].islower():  # not "iOS", "eBay", "npm-check" stays as written apart from the capital
        c = c[0].upper() + c[1:]
    return c if c[-1] in ".!?" else c + "."


# ---------------------------------------------------------------- logo

def _seed(name: str) -> int:
    return int(hashlib.sha256(name.strip().lower().encode()).hexdigest(), 16)


def mark_svg(name: str, accent: str, ink: str, size: int = 64) -> str:
    """Original geometric symbol, deterministic from the name. No letters,
    so it reads at 16 px and never collides with a font licence."""
    s = _seed(name)
    kind = s % 6
    a, k = accent, ink
    shapes = [
        # split disc: a circle with an offset vertical cut
        f'<circle cx="32" cy="32" r="26" fill="{a}"/><rect x="{30 + s % 8}" y="4" width="6" height="56" fill="{k}"/>',
        # stepped bars, lengths from the seed
        "".join(f'<rect x="8" y="{10 + i * 16}" width="{24 + ((s >> (i * 4)) % 5) * 6}" height="11" rx="2" '
                f'fill="{a if i != 1 else k}"/>' for i in range(3)),
        # notched square: rounded square with one quarter disc removed
        f'<path d="M8 8h48v{24 + s % 8}a{24 - s % 8} {24 - s % 8} 0 0 0-{24 - s % 8} {24 - s % 8}H8z" fill="{a}"/>'
        f'<circle cx="52" cy="52" r="6" fill="{k}"/>',
        # interlocked rings
        f'<circle cx="25" cy="32" r="15" fill="none" stroke="{a}" stroke-width="7"/>'
        f'<circle cx="39" cy="32" r="15" fill="none" stroke="{k}" stroke-width="7"/>',
        # chevron stack
        f'<path d="M10 22l22 16 22-16" fill="none" stroke="{a}" stroke-width="8" stroke-linejoin="round"/>'
        f'<path d="M10 40l22 16 22-16" fill="none" stroke="{k}" stroke-width="8" stroke-linejoin="round"/>',
        # quartered tile: one quadrant set apart
        "".join(f'<rect x="{8 + (i % 2) * 26}" y="{8 + (i // 2) * 26}" width="22" height="22" rx="{4 + s % 4}" '
                f'fill="{k if i == s % 4 else a}"/>' for i in range(4)),
    ]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="{size}" height="{size}" '
            f'role="img" aria-label="{htmlmod.escape(name)} mark">{shapes[kind]}</svg>')


def logo_svg(name: str, accent: str, ink: str, display_font: str) -> str:
    mark = mark_svg(name, accent, ink, 64)
    inner = mark[mark.index(">") + 1:-len("</svg>")]
    width = 84 + int(len(name) * 26)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 64" width="{width}" height="64" '
            f'role="img" aria-label="{htmlmod.escape(name)}"><g>{inner}</g>'
            f'<text x="78" y="43" font-family="\'{display_font}\', Georgia, serif" font-size="34" font-weight="600" '
            f'fill="{ink}">{htmlmod.escape(name)}</text></svg>')


def og_svg(name: str, headline: str, pal: dict, display_font: str) -> str:
    mark = mark_svg(name, pal["accent"], pal["ink"], 64)
    inner = mark[mark.index(">") + 1:-len("</svg>")]
    lines, line = [], ""
    for w in headline.split():
        if len(line) + len(w) > 30:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    lines = (lines + [line])[:3]
    text = "".join(f'<tspan x="80" dy="{0 if i == 0 else 76}">{htmlmod.escape(t)}</tspan>' for i, t in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630">'
            f'<rect width="1200" height="630" fill="{pal["bg"]}"/><g transform="translate(80 80) scale(1.25)">{inner}</g>'
            f'<text x="80" y="300" font-family="\'{display_font}\', Georgia, serif" font-size="64" font-weight="600" '
            f'fill="{pal["ink"]}">{text}</text>'
            f'<text x="80" y="560" font-family="Georgia, serif" font-size="30" fill="{pal["accent"]}">'
            f'{htmlmod.escape(name)}</text></svg>')


# ---------------------------------------------------------------- content model

def _name(p: _Page, source_url: str | None) -> str:
    host = urlparse(source_url or "").hostname or ""
    label = host.removeprefix("www.").split(".")[0] if host else ""
    segs = [_EMOJI.sub("", x).strip() for x in re.split(r"\s+[|–—:·-]\s+", p.title.strip())]
    short = [x for x in segs if x and len(x.split()) <= 3 and len(x) <= 30]
    for cand in [p.meta.get("og:site_name", "").strip()] + [x for x in short if label and label in x.lower()] + short[:1]:
        if cand and len(cand.split()) <= 4 and len(cand) <= 40:
            return cand
    return label.capitalize() if label else "Untitled product"


_MAX_BLOCKS = 3000


def extract(html: str, source_url: str | None = None) -> dict:
    p = _Page()
    p.feed(html)
    p.close()
    # A real page has a few hundred text blocks; a tag-dense 300 KB input would
    # otherwise run the clause cleaner tens of thousands of times (CPU DoS).
    p.blocks = p.blocks[:_MAX_BLOCKS]
    p.links = p.links[:_MAX_BLOCKS]
    banned = _banned()
    name = _name(p, source_url)
    removed: list[dict] = []

    def take(text, min_words=3):
        kept, dropped = clean_clauses(text, banned, min_words)
        removed.extend(dropped)
        return kept

    # headline: the h1, the meta description, then the first paragraph
    headline = None
    for src in [t for tag, t in p.blocks if tag == "h1"] + [p.meta.get("description", ""),
                                                           p.meta.get("og:description", "")] + \
               [t for tag, t in p.blocks if tag == "p"][:2]:
        for c in take(src):
            if 3 <= len(c.split()) <= 16 and c.lower() != name.lower():
                headline = c
                break
        if headline:
            break

    # sections: an h2/h3 heading owns the paragraphs and list items after it
    sections, cur = [], None
    for tag, text in p.blocks:
        if tag == "h1":
            continue
        if tag in ("h2", "h3", "h4"):
            heads = take(text, min_words=1)  # "Pricing" is a fine heading
            cur = {"title": heads[0] if heads else None, "items": []}
            sections.append(cur)
            continue
        kept = [c for c in take(text) if c != headline]
        if kept:
            if cur is None:
                cur = {"title": None, "items": []}
                sections.append(cur)
            cur["items"].append(" ".join(_sentence(c) for c in kept))
    sections = [s for s in sections if s["items"]]
    seen, dedup = set(), []
    for s in sections:
        s["items"] = [i for i in s["items"] if not (i.lower() in seen or seen.add(i.lower()))]
        if s["items"]:
            dedup.append(s)

    links, dead = [], []
    for href, text in p.links:
        h = href.strip()
        if not h or h.startswith(("#", "javascript:")) or h == "/":
            dead.append({"text": text or h or "(empty)", "reason": "dead link (href goes nowhere)"})
            continue
        url = urljoin(source_url, h) if source_url else h
        if urlparse(url).scheme not in ("http", "https", "mailto"):
            continue
        label = text if text and not _why_dropped(text, banned) or text.lower() in ("docs", "pricing", "github", "blog") \
            else None
        if label and all(u != url for _, u in links):
            links.append((label, url))
    removed.extend(dead)

    visual = None
    for im in p.images:
        src = urljoin(source_url, im["src"]) if source_url else im["src"]
        big = max(im["w"], im["h"]) >= 400 or (not im["w"] and "logo" not in src.lower() and "icon" not in src.lower())
        if urlparse(src).scheme == "https" and big:
            visual = {"src": src, "alt": im["alt"].strip() or name}
            break

    for s in dedup[_MAX_SECTIONS:]:
        removed.append({"text": s["title"] or s["items"][0][:80],
                        "reason": f"section left out: the rebuilt page holds {_MAX_SECTIONS} sections"})
    return {"name": name, "headline": headline, "sections": dedup[:_MAX_SECTIONS], "links": links[:8], "visual": visual,
            "og_image": p.meta.get("og:image") if urlparse(p.meta.get("og:image", "")).scheme == "https" else None,
            "removed": removed, "lang": p.lang if re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", p.lang) else "en"}


# ---------------------------------------------------------------- render

def _direction(name: str) -> dict:
    s = _seed(name)
    pairs = [x for x in FONT_PAIRS if x[0].lower() not in BANNED_FONTS and x[1].lower() not in BANNED_FONTS]
    pair = pairs[s % len(pairs)]
    pal = palette((s >> 9) % 360, dark=bool((s >> 3) & 1))
    return {"fonts": pair, "palette": pal, "tokens_css": _tokens(pair, pal)}


_CSS = """*{box-sizing:border-box}h1,h2,h3,p,li,a{overflow-wrap:anywhere}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:var(--step-0)/1.6 var(--font-body)}
a{color:var(--accent);text-underline-offset:.2em}:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.bar{display:flex;align-items:center;gap:.75rem;max-width:72rem;margin:0 auto;padding:1.25rem}
.bar strong{font:600 var(--step-1)/1 var(--font-display)}
.bar svg{width:2rem;height:2rem;flex:none}
h1{font:600 var(--step-3)/1.08 var(--font-display);margin:0 0 var(--space-3);overflow-wrap:anywhere;max-width:22ch}
h2{font:600 var(--step-1)/1.25 var(--font-display);margin:0 0 var(--space-2)}
p{margin:0 0 var(--space-3);max-width:62ch}
.meta{color:var(--muted);font-size:var(--step--1)}
img{max-width:100%;height:auto;display:block;border-radius:6px}main>*{min-width:0}
footer{max-width:72rem;margin:0 auto;padding:var(--space-4) 1.25rem;border-top:1px solid var(--muted)}
footer ul{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;gap:.5rem 1.5rem}
"""

_LAYOUT_CSS = {
    # big statement left, ruled list of what it does right
    "statement": """main{max-width:72rem;margin:0 auto;padding:var(--space-4) 1.25rem var(--space-5);display:grid;grid-template-columns:minmax(0,1fr);gap:var(--space-5)}
@media(min-width:60rem){main{grid-template-columns:minmax(0,5fr) minmax(0,7fr);column-gap:var(--space-6);align-items:start}}
section{border-top:2px solid var(--ink);padding-top:var(--space-3);margin-bottom:var(--space-4)}""",
    # one readable column, section titles hang in the margin on wide screens
    "document": """main{max-width:46rem;margin:0 auto;padding:var(--space-5) 1.25rem}
section{margin-top:var(--space-5)}
@media(min-width:70rem){section{display:grid;grid-template-columns:12rem minmax(0,1fr);gap:var(--space-4)}
section h2{font-size:var(--step-0);color:var(--muted);text-transform:uppercase;letter-spacing:.06em}}""",
    # the product picture leads, copy runs beside it
    "product-first": """main{max-width:76rem;margin:0 auto;padding:var(--space-4) 1.25rem var(--space-5);display:grid;grid-template-columns:minmax(0,1fr);gap:var(--space-4)}
@media(min-width:60rem){main{grid-template-columns:minmax(0,7fr) minmax(0,5fr);align-items:start}}
section{margin-bottom:var(--space-4)}""",
}


def _e(s: str) -> str:
    return htmlmod.escape(s, quote=True)


def render(content: dict, direction: dict) -> tuple[str, str]:
    name, pal = content["name"], direction["palette"]
    display, body = direction["fonts"]
    layout = "product-first" if content["visual"] else ("statement", "document")[_seed(name) % 2]
    mark = mark_svg(name, pal["accent"], pal["ink"], 32)
    favicon = "data:image/svg+xml," + quote(mark_svg(name, pal["accent"], pal["ink"], 64))
    headline = _sentence(content["headline"]) if content["headline"] else name
    desc = headline if content["headline"] else f"{name}."
    secs = "".join(
        "<section>" + (f"<h2>{_e(_sentence(s['title']).rstrip('.'))}</h2>" if s["title"] else "")
        + "<div>" + "".join(f"<p>{_e(i)}</p>" for i in s["items"]) + "</div></section>"
        for s in content["sections"])
    visual = (f'<figure style="margin:0"><img src="{_e(content["visual"]["src"])}" alt="{_e(content["visual"]["alt"])}" '
              f'loading="eager"></figure>' if content["visual"] else "")
    links = "".join(f'<li><a href="{_e(u)}"{" rel=noopener" if u.startswith("http") else ""}>{_e(t)}</a></li>'
                    for t, u in content["links"])
    fonts_q = "&".join("family=" + quote(f).replace("%20", "+") + ":wght@400;600" for f in (display, body))
    byline = f"<p class=meta>{_e(name)}</p>" if content["headline"] else ""
    intro = f"<div><h1>{_e(headline)}</h1>{byline}</div>"
    main = (f"{visual}<div>{intro}{secs}</div>" if layout == "product-first"
            else f"{intro}<div>{secs}</div>" if layout == "statement" else f"{intro}{secs}")
    og = content["og_image"] or "og.png"
    page = f"""<!doctype html>
<html lang="{content['lang']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(name) + (": " + _e(headline.rstrip('.')) if content["headline"] else "")}</title>
<meta name="description" content="{_e(desc)}">
<meta property="og:title" content="{_e(name)}"><meta property="og:description" content="{_e(desc)}">
<meta property="og:image" content="{_e(og)}"><meta name="twitter:card" content="summary_large_image">
<link rel="icon" type="image/svg+xml" href="{favicon}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{fonts_q}&display=swap">
<style>{direction['tokens_css']}
{_CSS}{_LAYOUT_CSS[layout]}</style></head>
<body><header class="bar">{mark}<strong>{_e(name)}</strong></header>
<main>{main}</main>
{f'<footer><ul>{links}</ul></footer>' if links else ''}
</body></html>"""
    return page, layout


# ---------------------------------------------------------------- entry point

def rebuild_html(html: str, source_url: str | None = None) -> dict:
    """Return the rebuilt page, its brand assets, and an honest change log."""
    from .slop import diagnose_html

    content = extract(html, source_url)
    direction = _direction(content["name"])
    page, layout = render(content, direction)
    pal, display = direction["palette"], direction["fonts"][0]
    needs = []
    if content["name"] == "Untitled product":
        needs.append("No product name found: \"Untitled product\" is a placeholder, replace it.")
    if not content["headline"]:
        needs.append("No concrete one-line description survived the cleanup: write what it does, for whom, in one sentence.")
    if not content["sections"]:
        needs.append("No concrete feature text survived: describe the 2-3 things it actually does.")
    if not content["visual"]:
        needs.append("No product screenshot or demo on the page: add one real screenshot.")
    if not content["og_image"]:
        needs.append("Share card: export og.svg (included) to og.png and host it next to the page.")

    def summary(h):
        d = diagnose_html(h)
        return {"slop_score": d.get("slop_score"), "markers": sorted({f["marker_id"] for f in d.get("findings", [])})}

    return {
        "name": content["name"], "layout": layout,
        "direction": {"fonts": {"display": display, "body": direction["fonts"][1]},
                      "palette": {k: pal[k] for k in ("bg", "ink", "accent", "muted")}},
        "html": page,
        "assets": {"logo.svg": logo_svg(content["name"], pal["accent"], pal["ink"], display),
                   "mark.svg": mark_svg(content["name"], pal["accent"], pal["ink"], 64),
                   "og.svg": og_svg(content["name"], content["headline"] or content["name"], pal, display)},
        "kept": {"headline": content["headline"], "sections": content["sections"], "links": content["links"],
                 "visual": content["visual"]},
        "removed": content["removed"],
        "fixed": ["lang, viewport, title, meta description, og tags and favicon set",
                  "dead links (href=\"#\" / empty) removed", "one h1, no skipped heading levels",
                  "contrast checked to WCAG AA (palette)", "no fixed widths: no sideways scroll",
                  "images get alt text"],
        "needs_human": needs,
        "before": summary(html), "after": summary(page),
    }
