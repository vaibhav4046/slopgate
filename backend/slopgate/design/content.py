"""What a page actually says: split the source into statements, keep the real ones, strip the claims.

The rebuild never invents copy. This module decides what survives of the source text:

* a sentence that states what the product does, who it is for, a feature, a step, a price, a limit, an hour or a place
  is kept, verbatim or with only claim words deleted ("seamlessly", "and more", a trailing "the best ...");
* unsourced stats, social proof, testimonials, fake logos, placeholder text, counters, demo read-outs, dead links,
  CTAs and mock-UI widgets are dropped and reported in ``removed`` with a reason;
* every rewrite (a deletion) is reported in ``rewritten`` so a reader can compare before and after.

``extract`` returns the content model the renderer lays out (see ``slopgate.design.render``).
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from ..gate.checks import BUZZ, CADENCE, NOT_X_ITS_Y, PLACEHOLDER, _dials
from ..gate.ledger import NUM as CLAIM_NUM, QUOTE as CLAIM_QUOTE, TRUST as CLAIM_TRUST
from .safe_html import feed

# ---------------------------------------------------------------- parsing

_VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
_SKIP = {"script", "style", "svg", "noscript", "template", "head"}
_BLOCK = {"h1", "h2", "h3", "h4", "p", "li", "blockquote", "figcaption", "dd", "dt", "td", "div", "summary"}
_SUB_HEADS = ("h3", "h4", "summary")
_ALL_HEADS = ("h1", "h2", "h3", "h4", "summary")
# Nav, buttons and forms are UI, not statements about the product (an accordion button is a question: kept).
_SKIP_TEXT = {"nav", "button", "form", "select", "label"}
_GAP_TAGS = {"span", "time", "small"}  # inline boxes that sit apart on screen: keep their words apart
_MOCK = re.compile(r"\b(?:example|demo|mock-?up|sample|illustration)\b", re.I)
_IGNORE_IDS = {"top", "main", "content", "root", "app", "page", "__next", "__nuxt", "body"}
_LEAD = "\x00"  # marks the end of a leading <strong>/<b> label inside a block
_MAX_STACK = 400
_MAX_BLOCKS = 3000
_MAX_LABEL = 60
_MAX_CLAUSE = 400  # also bounds regex work per clause on 2 MB inputs
MAX_SECTIONS = 8

def _int(v):
    try:
        return int(str(v).rstrip("px"))
    except (TypeError, ValueError):
        return 0


def _clean_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _has_class(cls: str, *names: str) -> bool:
    for tok in cls.lower().split():
        if tok in names or any(tok.startswith(n + "-") or tok.endswith("-" + n) for n in names):
            return True
    return False


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self.blocks: list[tuple[str, str]] = []  # (tag, text) in document order
        self.lead: dict[int, str] = {}           # block index -> its leading <strong> label
        self.ids: dict[int, str] = {}            # block index -> nearest enclosing element id
        self.cls: dict[int, str] = {}            # block index -> class of the block element
        self.links: list[tuple[str, str]] = []   # (href, text)
        self.link_meta: list[dict] = []          # parallel: {"cta": bool, "region": str}
        self.brands: list[str] = []              # logo / home-link texts, in document order
        self.images: list[dict] = []
        self.mock_text: list[str] = []           # text of example widgets (dropped)
        self.link_rows: list[str] = []           # blocks that were only links (dropped as text)
        self.ordered: set[int] = set()           # indexes into blocks that were <li> of an <ol>
        self.lang = ""
        self._tags: list[tuple[str, str, str]] = []  # open elements: (tag, own id, nearest id up the stack)
        self._region = {"nav": 0, "header": 0, "footer": 0}
        self._skip = 0
        self._buf: list[str] | None = None
        self._buf_tag = ""
        self._buf_id = ""
        self._buf_cls = ""
        self._chars = 0
        self._link_chars = 0
        self._link: dict | None = None
        self._lead_at: int | None = None
        self._lead_tag = ""
        self._in_title = False
        self._ol = 0
        self._btn: list[bool] = []
        self._mock_tag = ""
        self._mock_depth = 0
        self._mock_buf: list[str] = []

    # -- helpers
    def _gap(self):
        if self._buf and not self._buf[-1][-1:].isspace() and self._buf[-1][-1:] not in "([{$£€":
            self._buf.append(" ")

    def _open_block(self, tag, a):
        self._flush()
        self._buf, self._buf_tag, self._chars, self._link_chars = [], tag, 0, 0
        self._buf_cls = a.get("class", "")
        self._buf_id = self._tags[-1][2] if self._tags else ""

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if self._mock_tag:
            if tag == self._mock_tag and tag not in _VOID:
                self._mock_depth += 1
            return
        if tag == "html" and not self.lang:
            self.lang = a.get("lang", "").strip()
        if tag not in _VOID and tag not in ("html", "body", "head") and (
                a.get("aria-hidden") == "true" or _MOCK.search(a.get("aria-label", ""))):
            self._flush()
            self._mock_tag, self._mock_depth, self._mock_buf = tag, 1, []
            return
        if tag not in _VOID and len(self._tags) < _MAX_STACK:
            self._tags.append((tag, a.get("id", ""), a.get("id", "") or (self._tags[-1][2] if self._tags else "")))
        if tag in self._region:
            self._region[tag] += 1
        if tag == "br" and self._buf is not None:
            self._buf.append(" ")
        accordion = tag == "button" and ("aria-expanded" in a or "aria-controls" in a) and self._skip == 0
        if tag == "button":
            self._btn.append(accordion)
        if accordion:
            self._open_block("summary", a)
            return
        if (tag in _SKIP and tag != "head") or tag in _SKIP_TEXT:
            self._skip += 1
            return
        if tag == "ol":
            self._ol += 1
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
            region = next((r for r in ("nav", "footer", "header") if self._region[r]), "body")
            self._link = {"href": a.get("href", ""), "buf": [], "cta": _has_class(a.get("class", ""), "btn", "button", "cta"),
                          "region": region, "cls": a.get("class", ""), "aria": a.get("aria-label", "")}
        if self._skip == 0 and self._buf is not None:
            if tag in _GAP_TAGS:
                self._gap()
            elif tag in ("strong", "b") and self._lead_at is None and not "".join(self._buf).strip():
                self._lead_at, self._lead_tag = len(self._buf), tag
        if tag in _BLOCK and self._skip == 0:
            self._open_block(tag, a)

    def handle_endtag(self, tag):
        if self._mock_tag:
            if tag == self._mock_tag:
                self._mock_depth -= 1
                if self._mock_depth <= 0:
                    text = _clean_ws(" ".join(self._mock_buf))
                    if text:
                        self.mock_text.append(text)
                    self._mock_tag = ""
            return
        for i in range(len(self._tags) - 1, -1, -1):
            if self._tags[i][0] == tag:
                del self._tags[i:]
                break
        if tag in self._region:
            self._region[tag] = max(0, self._region[tag] - 1)
        if tag == "button":
            if self._btn and self._btn.pop():
                self._flush()
                return
        if (tag in _SKIP and tag != "head") or tag in _SKIP_TEXT:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "ol":
            self._ol = max(0, self._ol - 1)
        if tag == "title":
            self._in_title = False
        elif tag == "a" and self._link is not None:
            self._end_link()
        if self._skip == 0 and self._buf is not None:
            if tag in _GAP_TAGS:
                self._gap()
            elif tag == self._lead_tag and self._lead_at is not None:
                self._buf.append(_LEAD)
                self._lead_at, self._lead_tag = None, ""
        if tag == self._buf_tag:
            self._flush()

    def handle_data(self, data):
        if self._mock_tag:
            self._mock_buf.append(data)
            return
        if self._in_title:
            self.title += data
            return
        n = len(data.strip())
        if self._link is not None:
            self._link["buf"].append(data)
            if self._link["cta"]:
                return  # a button's label is a link, not a sentence of the page
        if self._skip:
            return
        if self._buf is not None:
            self._chars += n
            self._link_chars += n if self._link is not None else 0
            self._buf.append(data)

    def _end_link(self):
        ln, self._link = self._link, None
        text = _clean_ws("".join(ln["buf"]))
        self.links.append((ln["href"], text))
        self.link_meta.append({"cta": ln["cta"], "region": ln["region"]})
        m = re.match(r"^(.{2,40}?)\s+(?:home|homepage)$", ln["aria"], re.I)
        brandish = _has_class(ln["cls"], "logo", "brand", "wordmark", "site-title", "site-name") or m or (
            ln["region"] == "header" and not self.brands and not ln["cta"])
        cand = text if text else (m.group(1) if m else "")
        if brandish and cand and len(cand.split()) <= 3 and not re.search(r"\d", cand):
            self.brands.append(cand)

    def _flush(self):
        if self._buf is None:
            return
        raw, tag = "".join(self._buf), self._buf_tag
        link_only = bool(self._link_chars) and self._link_chars >= self._chars
        bid, bcls = self._buf_id, self._buf_cls
        self._buf, self._buf_tag, self._lead_at, self._lead_tag = None, "", None, ""
        lead = ""
        if _LEAD in raw:
            head, _, rest = raw.partition(_LEAD)
            head, rest = _clean_ws(head), _clean_ws(rest.replace(_LEAD, " "))
            if head and rest and not rest[0].islower() and len(head.split()) <= 8:
                lead, raw = head, rest
            else:
                raw = head + " " + rest
        text = re.sub(r"\s+([,.;:!?)])", r"\1", _clean_ws(raw.replace(_LEAD, " ")))
        if not text:
            return
        if link_only and tag not in ("h1", "h2", "h3", "h4") and len(text.split()) < 6:
            self.link_rows.append(text)  # a row of links, not a statement
            return
        if tag == "li" and self._ol:
            self.ordered.add(len(self.blocks))
        bi = len(self.blocks)
        self.blocks.append((tag, text))
        if lead:
            self.lead[bi] = lead
        self.ids[bi], self.cls[bi] = bid, bcls


# ---------------------------------------------------------------- filtering

_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⭐✨️‍]+")
_SOCIAL = re.compile(r"\d[\d,.]*\s*(?:\+|k\b|m\b|%|x\b)|★|\b\d(?:\.\d)?\s*(?:average\s+)?(?:rating|stars?)\b|\buptime\b|"
                     r"\b(?:trusted by|loved by|used by|join(?:ed)? (?:over|more than)|as seen (?:on|in)|featured in|"
                     r"our customers)\b", re.I)
# Short statements that are facts, not decoration: money, plan limits, hours, measures, "no X" policies.
_FACT = re.compile(
    r"[$€£¥₹]\s?\d|\b\d[\d,.]*\s?(?:usd|eur|gbp|dollars?|euros?|pounds?)\b|\bfree\b|"
    r"\bper\s+(?:[a-z]+\s+)?(?:month|year|week|day|hour|seat|user|member|walk|project|mo|yr|booking|order)\b|"
    r"/\s?(?:mo|month|yr|year|seat|user|walk|week)\b|\bbilled\b|\bincluded?\b|\bincludes\b|\bunlimited\b|"
    r"\b(?:up to|limited to|at most|no more than|maximum of|max)\s+(?:[a-z]+\s+)?\d|"
    r"\b\d{1,2}:\d{2}\b|\b\d{1,2}\s?(?:am|pm)\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|"
    r"\b\d+(?:\.\d+)?\s?(?:km|mi|miles?|kg|lbs?|cm|gb|mb|tb|mins?|minutes?|hours?|hrs?|seconds?|days?|weeks?|months?|years?)\b|"
    r"^(?:no|zero|without)\s+[a-z]+|\b(?:no|without)\s+(?:hidden fees|subscription|contract|credit card|setup fee)\b", re.I)
_PLACE = re.compile(r"\b(?:in|at|near|across|around|within|serving|based in)\s+(?:the\s+)?[A-Z][\w'-]+")
_LOGO_ROW = re.compile(r"^(?:[A-Z][\w.&'-]*)(?:\s+[A-Z][\w.&'-]*){2,}$")  # "Acme Globex Initech": names only
_COUNTER = re.compile(r"^\s*\d{1,3}\s*[.)]?\s*$")
_ZERO_READOUT = re.compile(r"^(?=.*\d)(?!.*[1-9])[\d\s.,:a-z%]{1,24}$", re.I)
_QUOTE = re.compile(r"[“\"].{8,300}?[”\"]\s*[—–-]\s*\w")
_SUPERLATIVE = re.compile(r"(?<!\w)(?:the (?:most|best|only|leading|ultimate|first)\b|#1\b|number one|world'?s|"
                          r"industry[- ]leading|top[- ]rated|award[- ]winning|all[- ]in[- ]one|intuitive|effortless(?:ly)?|"
                          r"powerful|magic(?:al)?|10x)", re.I)
_FILLER_TAIL = re.compile(r"(?:,?\s*and (?:more|beyond|everything in between|so much more|much more)|"
                          r"like never before)\s*[.!]*$", re.I)
_CLAIM_EXTRA = re.compile(r"\b(?:just works|bank[- ]level|military[- ]grade|lightning[- ]fast|blazing[- ]fast)\b", re.I)
# A sentence ends at .!? unless the next word is lowercase ("the U.S. and Canada")
# or the dot belongs to a title ("Dr. Smith").
_CLAUSE_SPLIT = re.compile(r"\s+[—–]\s+|;\s+|(?<=[.!?])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bSt\.)"
                           r"(?<!\bMrs\.)(?<!\bvs\.)(?<!\bNo\.)(?<!\bInc\.)(?<!\bLtd\.)\s+(?![a-z])")
_GENERIC = re.compile(r"^(?:get started|sign up|learn more|watch demo|book a demo|try (?:it )?free|"
                      r"start (?:your )?free trial|contact us|all rights reserved|privacy|terms)\b", re.I)
_COPYRIGHT = re.compile(r"^(?:©|\(c\)|copyright\b)", re.I)
_ADDRESS = re.compile(r"^(?:\S+@\S+\.\S+|https?://\S+|www\.\S+)$", re.I)
ADDRESS_REASON = "contact address (kept as a link, not as a sentence)"
# Cookie keys, tracker ids, template tokens, escaped markup, hashes: not copy.
_MACHINE = re.compile(r"[<>{}]|#\w+#|\b\w*_\w*_\w*\b|\S{28,}|\b(?=\w*\d)(?=\w*[a-z])\w{20,}\b")
# Adjectives and adverbs that carry no information: deleting them leaves a plainer, still-true sentence.
_MODIFIERS = re.compile(r"(?<![\w-])(?:seamless(?:ly)?|effortless(?:ly)?|robust|powerful|intuitive|cutting[- ]edge|"
                        r"next[- ]gen(?:eration)?|state[- ]of[- ]the[- ]art|enterprise[- ]grade|world[- ]class|"
                        r"best[- ]in[- ]class|all[- ]in[- ]one|revolutionary|innovative|game[- ]changing)(?![\w-])\s*", re.I)
_DANGLING = {"a", "an", "the", "and", "or", "but", "to", "of", "for", "with", "in", "on", "at", "by", "as", "so", "then",
             "that", "which", "who", "while", "from", "into", "is", "are", "was", "were", "be", "its", "your", "our",
             "their", "also", "just", "having", "being", "will", "can", "now"}
_EMPTY_WORDS = _DANGLING | {"platform", "solution", "tool", "tools", "app", "product", "software", "service", "system",
                            "experience", "way", "world", "future", "work", "everything", "thing", "things", "anything",
                            "something", "we", "you", "it", "this", "these", "those", "they", "all", "every", "each"}
_NOT_A_START = _DANGLING | {"not", "plus", "even", "more", "it", "they", "we", "you", "this", "these", "than", "if", "when"}
_HYPE_REASONS = ("unproven superlative", "filler ending", "generic marketing phrase")
_AUDIENCE = re.compile(r"\b(?:empower(?:s|ing)?|enables?|helps?|lets?|allows?|built for|made for|designed for)\s+"
                       r"(?P<aud>[^,;.!?]+?)(?:\s+to\s+.+)?[.!]*$", re.I)


def _banned() -> list[re.Pattern]:
    words = list(BUZZ) + [p for p in _dials().get("copy_banned_phrases", []) if len(p) > 3]
    out = []
    for w in words:
        w = w.lower()
        suffix = r"(?:s|es|d|ed|ing)?" if re.fullmatch(r"[a-z]+", w) else ""
        out.append(re.compile(r"\b" + w + suffix + r"\b"))
    return out


def _banned_name(p: re.Pattern) -> str:
    return re.sub(r"^\\b|\(\?:s\|es\|d\|ed\|ing\)\?\\b$|\\b$", "", p.pattern)


def _why_dropped(clause: str, banned: list[re.Pattern], min_words: int = 3) -> str | None:
    low = clause.lower()
    if _MACHINE.search(clause):
        return "machine text (code, ids, tokens), not copy"
    if PLACEHOLDER.search(clause):
        return "placeholder copy"
    if _QUOTE.search(clause) or CLAIM_QUOTE.search(clause) or clause[:1] in "“\"" or "“" in clause or "”" in clause:
        return "unattributed testimonial"
    if _COUNTER.match(clause):
        return "counter or index number, not copy"
    if _ZERO_READOUT.match(clause) and len(clause) <= 24:
        return "placeholder read-out (all zeros)"
    if _ADDRESS.match(clause):
        return ADDRESS_REASON
    if min_words >= 3 and _LOGO_ROW.match(clause):
        return "logo row (company names with no statement)"
    if _COPYRIGHT.match(clause):
        return "copyright line (the footer names the product)"
    if _SOCIAL.search(clause) or CLAIM_TRUST.search(clause):
        return "unsourced stat or social proof"
    num = CLAIM_NUM.search(clause)
    small = bool(num) and num.group(2)[:1].isspace() and float(num.group(1).replace(",", "")) < 100  # "3 projects"
    fact = bool(_FACT.search(clause) or _PLACE.search(clause) or small)
    if not fact and num:
        return "unsourced stat or social proof"
    if _SUPERLATIVE.search(clause):
        return "unproven superlative"
    for p in banned:
        if p.search(low):
            return f"generic marketing phrase ({_banned_name(p)})"
    if _CLAIM_EXTRA.search(clause):
        return "generic marketing phrase (" + _CLAIM_EXTRA.search(clause).group(0).lower() + ")"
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
    if not fact and len(words) < min_words and len(re.findall(r"[^\W\d_a-zA-Z]", clause)) < 6:
        return "too short to say anything"
    return None


def _cap(c: str) -> str:
    return c[0].upper() + c[1:] if c and c.split()[0].islower() else c  # "iOS", "eBay" stay as written


def _sentence(c: str) -> str:
    c = _cap(c)
    return c if c[-1] in ".!?" else c + "."


def _content_words(s: str) -> int:
    return sum(1 for w in re.findall(r"[^\W\d_]{2,}", s.lower()) if w not in _EMPTY_WORDS)


def _trim_dangling(s: str) -> str:
    words = s.strip(" ,;:-—–").split()
    while words and words[-1].lower().strip(",;:") in _DANGLING:
        words.pop()
    return " ".join(words).strip(" ,;:-—–")


def _plainer(clause: str, banned: list[re.Pattern], min_words: int) -> str | None:
    """Delete the claim from a hyped clause and keep what is left, when what is left still says something.

    Only deletions: a filler tail, hype adjectives/adverbs, or everything from the first claim phrase onward
    (cut back to a clean word boundary). Returns None when nothing worth keeping remains."""
    c = _FILLER_TAIL.sub("", clause).strip(" ,;—–-")
    c = _cap(re.sub(r"\s{2,}", " ", _MODIFIERS.sub("", c)).strip(" ,"))
    if c and _why_dropped(c, banned, min_words) is None and c != clause:
        return c
    starts = [m.start() for m in (_SUPERLATIVE.search(c), _CLAIM_EXTRA.search(c)) if m]
    starts += [m.start() for p in banned for m in [p.search(c.lower())] if m]
    if not starts:
        return None
    cut = _trim_dangling(c[:min(starts)])
    if len(cut.split()) >= 4 and _content_words(cut) >= 3 and _why_dropped(cut, banned, min_words) is None:
        return cut
    return None


def _independent(clause: str) -> bool:
    """A lowercase fragment after a dash that is a sentence by itself ("log a batch and compare it to the last")."""
    words = clause.split()
    w = words[0].lower() if words else ""
    if len(words) < 4 or w in _NOT_A_START or not w.isalpha():
        return False
    return not (w.endswith("s") and not w.endswith("ss")) and not w.endswith(("ing", "ed"))  # a bare verb, not "makes ..."


def clean_clauses(text: str, banned: list[re.Pattern], min_words: int = 3,
                  rewrites: list | None = None) -> tuple[list[str], list[dict]]:
    """Split text into clauses; keep the concrete ones (verbatim, or with claim words deleted)."""
    kept, dropped = [], []
    prev_dropped = False
    for raw in _CLAUSE_SPLIT.split(_EMOJI.sub("", text)):
        clause = raw.strip(" ,.!—–-")
        if not clause:
            continue
        if len(clause) > _MAX_CLAUSE:
            why = "too long to be one checkable claim"
        elif prev_dropped and clause[:1].islower() and not _independent(clause):
            why = "rest of a removed sentence"  # "Acme Inc. makes..." must not become "Makes..."
        else:
            why = _why_dropped(clause, banned, min_words)
        if why and why.split(" (")[0] in _HYPE_REASONS:
            plain = _plainer(clause, banned, min_words)
            if plain:
                (rewrites.append({"from": clause, "to": plain, "removed": why}) if rewrites is not None else None)
                why, clause = None, plain
        prev_dropped = bool(why)
        (dropped.append({"text": raw.strip(), "reason": why}) if why else kept.append(clause))
    return kept, dropped


def _audience(text: str, banned: list[re.Pattern]) -> str | None:
    """Who a hyped sentence is for ("... empowers night-shift nurses to seamlessly ..."): the phrase, verbatim."""
    m = _AUDIENCE.search(text.strip())
    if not m:
        return None
    aud = m.group("aud").strip(" ,")
    if not 2 <= len(aud.split()) <= 10 or _why_dropped(aud, banned, 2) is not None:
        return None
    return aud


# ---------------------------------------------------------------- content model

def _name(p: _Page, source_url: str | None) -> str:
    host = urlparse(source_url or "").hostname or ""
    label = host.removeprefix("www.").split(".")[0] if host else ""
    segs = [_EMOJI.sub("", x).strip() for x in re.split(r"\s*[|–—·•]\s*|\s+-\s+|:\s+", p.title.strip())]
    short = [x for x in segs if x and len(x.split()) <= 3 and len(x) <= 30]
    site = p.meta.get("og:site_name", "").strip()
    if site and len(site.split()) <= 4 and len(site) <= 40:
        return site
    for b in p.brands:  # the logo text names the product; prefer the title spelling of it
        for s in segs:
            if s and (s.lower() == b.lower() or s.lower().startswith(b.lower() + " ")):
                return s if len(s.split()) <= 3 else b
    for cand in [x for x in short if label and label in x.lower()]:
        return cand
    if p.brands:
        return p.brands[0]
    if short:
        return short[0]
    return label.capitalize() if label else "Untitled product"


def _link_label(text: str, banned: list[re.Pattern]) -> str | None:
    """A link's own words, kept when they are not hype or a stat. One word is fine ("Docs"), and so is a
    plain call to action: unlike a sentence, a button label is not a claim, and the page needs a real way in."""
    if not text or len(text) > _MAX_LABEL or not re.search(r"[^\W\d_]", text):
        return None
    why = _why_dropped(text, banned, min_words=1)
    return text if why in (None, "generic call to action", ADDRESS_REASON) else None


def _is_label(text: str) -> bool:
    return (1 <= len(text.split()) <= 4 and len(text) <= 32 and text[:1].isalpha() and not re.search(r"[.!?:;\d]$|\d", text))


def _resolve_links(p: _Page, source_url, banned, idmap, name) -> tuple[list, list]:
    links, dead, seen = [], [], set()
    order = sorted(range(len(p.links)), key=lambda i: (not p.link_meta[i]["cta"], i))  # buttons lead
    for i in order:
        href, text = p.links[i]
        h = href.strip()
        if len(h) > 1 and h.startswith("#") and h[1:] in idmap:
            url = f"#sec-{idmap[h[1:]]}"
        elif not h or h.startswith(("#", "javascript:")) or h == "/":
            if text.strip(" .").lower() != name.lower():
                dead.append({"text": text or h or "(empty)", "reason": "dead link (href goes nowhere)"})
            continue
        else:
            url = urljoin(source_url, h) if source_url else h
            if urlparse(url).scheme not in ("http", "https", "mailto"):
                continue
        label = _link_label(text, banned)
        if label and url not in seen:
            seen.add(url)
            links.append((label, url))
    return links, dead


def _uniq(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        k = tuple(sorted(r.items()))
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def extract(html: str, source_url: str | None = None) -> dict:
    p = _Page()
    feed(p, html, lambda: len(p.blocks) >= _MAX_BLOCKS)
    # A real page has a few hundred text blocks; a tag-dense 300 KB input would
    # otherwise run the clause cleaner tens of thousands of times (CPU DoS).
    p.blocks = p.blocks[:_MAX_BLOCKS]
    p.links = p.links[:_MAX_BLOCKS]
    p.link_meta = p.link_meta[:_MAX_BLOCKS]
    banned = _banned()
    name = _name(p, source_url)
    removed: list[dict] = [{"text": t, "reason": "example UI (an illustration of the product, not a statement)"}
                           for t in p.mock_text[:20]]
    rewritten: list[dict] = []
    found = {"audience": None}

    def take(text, min_words=3):
        kept, dropped = clean_clauses(text, banned, min_words, rewritten)
        for d in dropped:
            if found["audience"] is None and d["reason"].split(" (")[0] in _HYPE_REASONS:
                found["audience"] = _audience(d["text"], banned)
            if d["text"].strip(" .").lower() != name.lower():  # the product name is never junk
                removed.append(d)
        return kept

    def title_of(text):
        got = take(text, min_words=1)  # "Pricing" is a fine heading
        return ". ".join(got) if got else None

    headline = None
    for src in [t for tag, t in p.blocks if tag == "h1"] + [p.meta.get("description", ""),
                                                            p.meta.get("og:description", "")] + \
               [t for tag, t in p.blocks if tag == "p"][:2]:
        for c in take(src):
            if 3 <= len(c.split()) <= 16 and c.lower() != name.lower():
                headline = _cap(c)
                break
        if headline:
            break

    # sections: an h2 heading owns the blocks after it; h3/h4/summary under an h2 are grouped inside it as titled items
    sections: list[dict] = []
    cur, gi, label = None, None, None  # current section, open sub-heading item, eyebrow waiting for its heading
    nblocks = len(p.blocks)
    eyebrow = ("eyebrow", "kicker", "overline", "section-label")

    def new_section(title, lvl, bid, kicker=None):
        s = {"title": title, "items": [], "heads": [], "_o": 0, "_ids": {bid} if bid else set(), "_lvl": lvl,
             "_prev": None, "kicker": kicker}
        sections.append(s)
        return s

    def add_item(text, head=""):
        cur["items"].append(text)
        cur["heads"].append(head)
        return len(cur["items"]) - 1

    for bi, (tag, text) in enumerate(p.blocks):
        bid = p.ids.get(bi, "")
        nxt = p.blocks[bi + 1][0] if bi + 1 < nblocks else ""
        if tag == "h1":
            label = None
            continue
        if tag in ("h2", "h3", "h4", "summary"):
            title = title_of(text)
            kicker, label = label, None
            if title is None:  # the heading was a claim: the eyebrow above it names the section instead
                title, kicker = kicker, None
            if tag != "h2" and cur is not None and (cur["_lvl"] == 2 or (cur["_lvl"] == 3 and tag != "h3")):
                cur["_ids"].add(bid) if bid else None
                if kicker:
                    removed.append({"text": kicker, "reason": "eyebrow label above a sub-heading (the heading names the item)"})
                gi = add_item("", title) if title else None  # a group: the heading leads, its blocks follow
                continue
            cur, gi = new_section(title, 2 if tag == "h2" else 3, bid, kicker if title else None), None
            continue
        cls = p.cls.get(bi, "")
        if nxt == "h1" and _has_class(cls, *eyebrow) and re.match(r"for\s+\S", text, re.I) and len(text.split()) <= 6:
            aud = text[4:].strip(" .")  # an eyebrow "For freelancers" says who the product is for
            if found["audience"] is None and _why_dropped(aud, banned, 1) is None:
                found["audience"] = aud
            continue
        # a short list item before a heading is content (a plan limit like "Five team seats"), never an eyebrow
        if nxt != "h1" and _is_label(text) and (_has_class(cls, *eyebrow) or (nxt in ("h2", "h3", "h4") and tag != "li")):
            got = take(text, min_words=1)
            if got and nxt in ("h2", "h3", "h4"):
                label = got[0]  # the eyebrow above the next heading becomes its kicker
            elif got:
                cur, gi = new_section(got[0], 2, bid), None  # a label that names the blocks after it
            continue
        lead = p.lead.get(bi, "")
        kept = [c for c in take(text) if c != headline]
        lead_kept = take(lead, min_words=1) if lead else []
        if lead_kept and not kept:
            kept, lead_kept = lead_kept, []
        if not kept:
            continue
        if cur is None:
            cur, gi = new_section(None, 3, bid), None
        cur["_ids"].add(bid) if bid else None
        body = " ".join(_sentence(c) for c in kept)
        if lead_kept:  # "<strong>Route on a map</strong> The path draws ..." is a titled item
            add_item(body, ". ".join(lead_kept))
            cur["_prev"], gi = None, None
        else:
            prev = cur["_prev"]
            if gi is not None:
                cur["items"][gi] = (cur["items"][gi] + " " + body).strip()
            elif prev and kept[0][:1].islower() and prev[0] == len(cur["items"]) - 1 and len(prev[1]) <= 24 \
                    and prev[1][-1:] not in ".!?:":  # "$9" + "per walk, billed when you book"
                rest = " ".join([kept[0] if kept[0][-1:] in ".!?" else kept[0] + "."] + [_sentence(c) for c in kept[1:]])
                cur["items"][prev[0]] = cur["items"][prev[0]].rstrip(".") + " " + rest  # keeps "per walk" lowercase
            else:
                add_item(body)
            cur["_prev"] = (len(cur["items"]) - 1, kept[-1])
        cur["_o"] += bi in p.ordered

    final, idsets, seen = [], [], set()
    for s in sections:
        items, heads = [], []
        for text, head in zip(s["items"], s["heads"]):
            if not text:
                if len(head.split()) < 3:  # a bare label with nothing under it says nothing ("AI-powered")
                    removed.append({"text": head, "reason": "bare label with nothing under it"})
                    continue
                text, head = head, ""
            if text and not (text.lower() in seen or seen.add(text.lower())):
                items.append(text)
                heads.append(head)
        if not items:
            continue
        out = {"title": s["title"], "items": items}
        if any(heads):
            out["heads"] = heads
        if s["kicker"]:
            out["kicker"] = s["kicker"]
        if s["_o"] == len(items) >= 2:  # "ordered" only when every item came from an <ol>
            out["ordered"] = True
        final.append(out)
        idsets.append(s["_ids"] - _IGNORE_IDS)

    for s in final[MAX_SECTIONS:]:
        removed.append({"text": s["title"] or s["items"][0][:80],
                        "reason": f"section left out: the rebuilt page holds {MAX_SECTIONS} sections"})
    final = final[:MAX_SECTIONS]
    idmap: dict[str, int] = {}
    for i, ids in enumerate(idsets[:MAX_SECTIONS]):
        for x in ids:
            idmap.setdefault(x, i)
    links, dead = _resolve_links(p, source_url, banned, idmap, name)
    removed.extend(dead)

    visual = None
    for im in p.images:
        src = urljoin(source_url, im["src"]) if source_url else im["src"]
        big = max(im["w"], im["h"]) >= 400 or (not im["w"] and "logo" not in src.lower() and "icon" not in src.lower())
        if urlparse(src).scheme == "https" and big:
            visual = {"src": src, "alt": im["alt"].strip() or name, "w": im["w"], "h": im["h"]}
            break

    removed = _uniq(removed)
    return {"name": name, "headline": headline, "sections": final, "links": links[:8], "visual": visual,
            "audience": found["audience"], "rewritten": _uniq(rewritten),
            "og_image": p.meta.get("og:image") if urlparse(p.meta.get("og:image", "")).scheme == "https" else None,
            "removed": removed, "lang": p.lang if re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", p.lang) else "en"}


# ---------------------------------------------------------------- what is still missing

# The only sentences the engine ever writes itself: an honest list of what the source did not give it.
NEEDS = {
    "name": "No product name found: the page shows only the mark. Add the product name.",
    "headline": "No concrete one-line description survived the cleanup: write what it does, for whom, in one sentence.",
    "sections": "No concrete feature text survived: describe the 2-3 things it actually does.",
    "visual": "No product screenshot or demo on the page: add one real screenshot.",
    "links": "No working link survived: add the real way in (sign-up, download or docs URL).",
    "og": "Share card: export og.svg (included) to og.png and host it next to the page.",
}
NEEDS_TEXT = tuple(NEEDS.values())
NEEDS_HEADING = "What we still need from you"
_ON_PAGE = ("name", "headline", "sections", "visual", "links")  # the share-card step is for the operator, not the page
THIN_BELOW = 4  # fewer kept statements than this and the page says so


def missing(content: dict) -> list[str]:
    """Keys of NEEDS the source did not satisfy, in a fixed order."""
    lack = {"name": content["name"] == "Untitled product", "headline": not content["headline"],
            "sections": not content["sections"], "visual": not content["visual"], "links": not content["links"],
            "og": not content.get("og_image")}
    return [k for k in NEEDS if lack[k]]


def is_thin(content: dict) -> bool:
    n = bool(content["headline"]) + bool(content.get("audience")) + sum(len(s["items"]) for s in content["sections"])
    return n < THIN_BELOW


def page_needs(content: dict) -> list[str]:
    """What the rebuilt page itself lists under NEEDS_HEADING: only when the facts are thin."""
    return [NEEDS[k] for k in missing(content) if k in _ON_PAGE] if is_thin(content) else []
