"""Plain-language fixer for AI-written product copy.

Polira's promise applies here: this module NEVER adds a claim, number, name,
feature, quote or fact. It only
  1. swaps a word or phrase for a plainer one from a fixed, published table
     (data/plain_language.json, every row cites its source),
  2. deletes empty material (intensifiers, stock openers/closers, empty
     adjectives in lists, "and more" tails, rhetorical openers, decorative
     emoji, exclamation stacks, repeated ticker text),
  3. rewrites fixed cadence templates by deleting the template words only,
  4. splits long sentences at safe points (only capitalisation changes),
  5. reports (never rewrites) passive voice, unexplained acronyms, cadences it
     could not fix safely and sentences it could not shorten.
Every word in the output is a word of the input or a 'to' word of the table
(tests/test_humanize.py checks this as a property). Text inside quotation
marks, code, URLs, e-mail addresses and domains is never edited, and text a
rule did not touch is returned byte for byte.

This is a rule-based editor, not a trained model.
"""
from __future__ import annotations

import html as _html
import json
import re
from functools import lru_cache
from pathlib import Path

TABLE_PATH = Path(__file__).resolve().parent.parent / "data" / "plain_language.json"
LONG_SENTENCE_WORDS = 25
MIN_SPLIT_SIDE_WORDS = 6
MAX_SPLIT_WORDS = 300
MAX_PASSES = 8

# Internal markers live in the Unicode private-use area. Any private-use
# character in the input is protected (masked) before these are used.
CAP = chr(0xE0FF)   # capitalise the next word
DEL = chr(0xE0FE)   # a deletion happened here; tidy spaces and punctuation around it
CONT = chr(0xE0FD)  # this text continues a sentence begun in an earlier HTML node
PH_OPEN, PH_CLOSE = chr(0xE000), chr(0xE001)
EM, EN = chr(0x2014), chr(0x2013)
RSQ, LSQ, LDQ, RDQ = chr(0x2019), chr(0x2018), chr(0x201C), chr(0x201D)
_PH_RE = re.compile(PH_OPEN + "(..)" + PH_CLOSE, re.S)

WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['" + RSQ + r"][A-Za-z]+)*")
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-'" + RSQ + r"][A-Za-z0-9]+)*|,")
_A = "['" + RSQ + "]"  # apostrophe, straight or curly

# Pictographic emoji; symbols that carry meaning (ratings, ticks, crosses,
# the menu icon) are kept even though they sit in the same Unicode blocks.
_EMOJI_RUN = re.compile("[\U0001F000-\U0001FAFF☀-➿⬅-⬇⬛⬜⭐⭕"
                        "⤴⤵〰〽️‍⃣\U000E0020-\U000E007F]+[ \t]*")
_KEEP_SYMBOLS = set("★☆✓✔✕✖✗✘☑☒✅❌❎⭐"
                    "☰☱☲☳☴☵☶☷")

_PUA = re.compile("[-]+")
_PROTECT = [
    re.compile(r"```[\s\S]{0,20000}?```"),                                          # fenced code
    re.compile(r"`[^`\n]{1,400}`"),                                                  # inline code
    re.compile(r"\b[A-Za-z_][\w.]{0,80}\([^()\n]{0,200}\)"),                         # calls: setup(), f(x)
    re.compile(r"\b(?:https?://|www\.)[^\s<>\"'" + RDQ + r"]{1,2000}"),              # URLs
    re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,8}"),                   # e-mail
    re.compile(r"\b[\w-]{1,63}(?:\.[\w-]{1,63}){0,6}\.[a-z]{2,6}\b(?:/[^\s]{0,500})?"),  # domains, file.ext
    re.compile(r"(?<![\w@#])[@#][\w-]{1,60}"),                                        # @handles, #tags
    re.compile(LDQ + "[^" + RDQ + "]{1,600}" + RDQ),                                 # curly double quotes
    re.compile(r"\"[^\"]{1,600}\""),                                                 # straight double quotes
    re.compile(LSQ + r"[\s\S]{1,600}?" + RSQ + r"(?![A-Za-z])"),                    # curly single quotes
    re.compile(r"(?<![\w'])'(?=[A-Za-z])[^'\n]{1,600}'(?![A-Za-z])"),                # straight single quotes
    re.compile(r"\b(?:e\.g\.|i\.e\.|etc\.|vs\.|approx\.|U\.S\.|U\.K\.|a\.m\.|p\.m\.)"
               r"|\b(?:Dr|Mr|Mrs|Ms|St|Inc|Ltd|Co|Corp|No|Jr|Sr)\.(?=\s)"),
]

_NEG = {"not", "never", "no", "nor", "hardly", "barely"}
_AUX = {"is", "are", "was", "were", "has", "have", "had", "will", "can", "could", "would", "should", "may",
        "might", "must", "does", "did", "do"}
# table verbs that are also nouns; after these words they are nouns ("about leverage") and are left alone
_NOUN_TOO = {"leverage", "attempt", "attempts", "foster"}
_NOUN_CONTEXT = {"the", "a", "an", "some", "more", "any", "no", "of", "about", "have", "has", "had", "with",
                 "without", "gives", "give", "our", "your", "their", "its", "enough", "much", "financial", "first",
                 "every", "each", "this", "that", "for", "high", "low", "less"}
_COPULA = {"is", "are", "was", "were", "be", "been", "being", "becomes", "become", "feels", "seems", "looks"}
_DETS = {"the", "this", "that", "its", "your", "my", "our", "their", "his", "her", "these", "those"}
_STOP_EN = {"the", "a", "an", "and", "or", "to", "of", "in", "for", "with", "on", "is", "are", "you",
            "your", "we", "it", "that", "this", "be", "as", "at", "by", "from", "our", "can", "will", "not"}
_CONJ = {"and", "but", "or", "so", "yet", "then", "nor"}
_PREP = {"to", "of", "in", "on", "at", "for", "with", "by", "from", "as", "than", "about", "into", "when", "if"}
# plain adjectives the table produces; a second one in the same sentence is deleted, not repeated
_ADJ_TO = {"new", "modern", "strong", "smooth", "easy", "easy-to-use", "overall", "careful", "complex", "custom",
           "important", "essential", "clear", "helpful", "fair", "quick", "best", "large", "latest"}
_ABSTRACT = {"craft", "community", "passion", "innovation", "excellence", "quality", "tradition", "creativity",
             "connection", "culture", "heritage", "art", "love", "care", "joy", "purpose", "sustainability",
             "simplicity", "elegance", "authenticity", "trust", "integrity", "wellness", "harmony", "possibility",
             "freedom", "growth", "empowerment", "belonging", "discovery", "imagination", "inspiration"}


# --------------------------------------------------------------------- table

@lru_cache(maxsize=1)
def load_table() -> dict:
    data = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    index: dict = {}  # key: the word (one-word entries) or the first two words (phrases)
    for e in data["entries"]:
        words = tuple(_TOKEN_RE.findall(e["from"].lower()))
        index.setdefault(words[:2] if len(words) > 1 else words[0], []).append((words, e))
    for cands in index.values():
        cands.sort(key=lambda c: -len(c[0]))
    to_words = set()
    for e in data["entries"]:
        to_words.update(w.lower() for w in WORD_RE.findall(e["to"]))
    data["_index"] = index
    data["_adj_like"] = frozenset(_ADJ_TO | set(data["empty_adjectives"]) | {
        e["from"] for e in data["entries"] if " " not in e["from"] and e["to"] in _ADJ_TO | {""}})
    data["_to_words"] = frozenset(to_words)
    data["_intens"] = frozenset(data["intensifiers"])
    data["_empty_adj"] = frozenset(data["empty_adjectives"])
    data["_acronyms"] = frozenset(data["known_acronyms"])
    data["_keep_re"] = re.compile(
        r"(?<![\w-])(?:" + "|".join(re.escape(k).replace(r"\ ", r"\s+") for k in data["keep"]) + r")(?![\w-])",
        re.I)
    return data


def table_to_words() -> frozenset:
    """Lower-case words that the table may introduce (for the no-new-words property)."""
    return load_table()["_to_words"]


def words_of(text: str) -> list[str]:
    return [w.lower().replace(RSQ, "'") for w in WORD_RE.findall(text)]


# ------------------------------------------------------------------ masking

def _slot(slots: list, text: str, raw: bool) -> str:
    i = len(slots)
    slots.append((text, raw))
    return PH_OPEN + chr(0xE100 + i // 1500) + chr(0xE100 + i % 1500) + PH_CLOSE


def _mask(text: str) -> tuple[str, list]:
    slots: list = []
    text = _PUA.sub(lambda m: _slot(slots, m.group(0), True), text)
    for rx in _PROTECT + [load_table()["_keep_re"]]:
        text = rx.sub(lambda m: _slot(slots, m.group(0), False), text)
    return text, slots


def _unmask(text: str, slots: list) -> str:
    cache: dict[int, str] = {}

    def idx(m: re.Match) -> int:
        a, b = m.group(1)
        return (ord(a) - 0xE100) * 1500 + (ord(b) - 0xE100)

    def resolve(i: int) -> str:
        if i not in cache:
            t, raw = slots[i]
            cache[i] = t if raw else _PH_RE.sub(lambda m: resolve(idx(m)), t)
        return cache[i]

    text = text.replace(CAP, "").replace(DEL, "").replace(CONT, "")
    return _PH_RE.sub(lambda m: resolve(idx(m)), text)


# ------------------------------------------------------------------ helpers

def _sentence_start(text: str, i: int) -> bool:
    j = i - 1
    while j >= 0 and text[j] in " \t" + DEL:
        j -= 1
    if j < 0:
        return True
    c = text[j]
    if c in "\n" + CAP + "•·▪►.!?…" or c in _KEEP_SYMBOLS or _EMOJI_RUN.match(c):
        return True  # a tick or star before a word works as a bullet
    if c in "\")" + RDQ + RSQ and j > 0 and text[j - 1] in ".!?":
        return True
    return c in "-*" and (j == 0 or text[j - 1] == "\n")


def _deletable(span: str, at_start: bool) -> bool:
    """A span may be deleted only if it holds no number, name or protected text."""
    if PH_OPEN in span or re.search(r"[0-9$€£%]", span):
        return False
    for k, w in enumerate(WORD_RE.findall(span)):
        if w[0].isupper() and w != "I" and not (k == 0 and at_start):
            return False
    return True


def _cap_word(w: str) -> str:
    if not w or not w[0].islower() or any(c.isupper() for c in w[1:]):
        return w  # iPhone, eBay: keep the brand's own capitals
    return w[0].upper() + w[1:]


def _cap_first(s: str) -> str:
    m = re.match(r"([^A-Za-z]*)([A-Za-z][\w-]*)", s)
    return s if not m else m.group(1) + _cap_word(m.group(2)) + s[m.end():]


class _Log:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def add(self, before: str, after: str, reason: str, rule_id: str, **extra) -> None:
        self.items.append({"before": before, "after": after, "reason": reason, "rule_id": rule_id, **extra})


def _tokens(text: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group(0).lower().replace(RSQ, "'")) for m in _TOKEN_RE.finditer(text)]


def _gap_ok(text: str, end: int, nxt_start: int, nxt_tok: str) -> bool:
    gap = text[end:nxt_start]
    return gap == "" if nxt_tok == "," else (gap != "" and gap.strip(" \t") == "")


def _apply(text: str, edits: list[tuple[int, int, str]]) -> str:
    out, pos = [], 0
    for s, e, r in edits:
        out.append(text[pos:s])
        out.append(r)
        pos = e
    out.append(text[pos:])
    return "".join(out)


# --------------------------------------------------------------- deletions

def _rule_emoji(text: str, log: _Log) -> str:
    """Delete decorative emoji: at a sentence start, at a sentence end, or when nothing else is there."""
    def fn(m: re.Match) -> str:
        run = m.group(0)
        if any(c in _KEEP_SYMBOLS for c in run):
            return run
        at_start = _sentence_start(m.string, m.start())
        at_end = re.match(r"[ \t]*(?:[.!?…]|\n|$)", m.string[m.end():]) is not None
        if not (at_start or at_end):
            return run  # "Tap the icon to open": an emoji inside a sentence may be the thing named
        log.add(run.strip(), "", "decorative emoji carries no information", "delete.emoji")
        return DEL
    return _EMOJI_RUN.sub(fn, text)


_EXCLAIM = re.compile(r"[!?](?:[ \t]?[!?]){1,50}")


def _rule_exclaim(text: str, log: _Log) -> str:
    def fn(m: re.Match) -> str:
        out = "?" if "?" in m.group(0) else "!"
        log.add(m.group(0), out, "stacked exclamation or question marks", "delete.exclaim-stack")
        return out
    return _EXCLAIM.sub(fn, text)


def _rule_ticker(text: str, log: _Log) -> str:
    """Collapse a line that is one short phrase repeated (marquee/ticker text)."""
    lines = text.split("\n")
    for n, line in enumerate(lines):
        toks = line.split()
        if len(toks) < 4 or not all(t.isalpha() for t in toks):
            continue
        for p in range(2, 9):
            if len(toks) % p or len(toks) // p < 2:
                continue
            if all(toks[k] == toks[k % p] for k in range(len(toks))):
                lead = line[: len(line) - len(line.lstrip())]
                new = lead + " ".join(toks[:p])
                log.add(line.strip(), new.strip(), "the same words repeated as a ticker", "delete.repeat")
                lines[n] = new
                break
    return "\n".join(lines)


_OPENERS_COMMA = [
    rf"in today{_A}s (?:[\w-]+ ){{0,2}}(?:world|age|landscape|era|environment|economy|market|climate)",
    r"in (?:an?|this) (?:increasingly [\w-]+|digital|connected|hyper-connected|fast-paced|fast-moving|busy|modern"
    r"|data-driven|noisy|crowded|competitive|rapidly changing|ever-changing|ever-evolving|always-on|AI-driven"
    r"|AI-powered) (?:world|age|landscape|era)",
    r"in the (?:ever-evolving|ever-changing|fast-paced|rapidly evolving|rapidly changing|dynamic|modern) "
    r"(?:world|landscape|realm|field) of [\w -]{1,30}?",
    r"now more than ever", rf"let{_A}s face it", rf"here{_A}s the thing", r"the truth is", r"truth be told",
    r"simply put", r"put simply", r"in conclusion", r"in summary", r"ultimately", r"at its core",
    r"make no mistake", r"the reality is", r"believe it or not", r"spoiler alert", r"in a nutshell",
    r"long story short", r"at the end of the day", r"in short", r"needless to say", r"as a matter of fact",
]
_OPENERS_THAT = [rf"it{_A}s no secret that", r"it is no secret that"]
_OPENER_RE = re.compile(
    r"(?:(?:" + "|".join(_OPENERS_COMMA) + r")[ \t]*[,:" + EM + r"][ \t]*|(?:" + "|".join(_OPENERS_THAT)
    + r")[ \t]+){1,10}", re.I)

_STOCK_SENTENCES = [
    r"the future (?:of [\w -]{1,30} )?is (?:here|now)",
    r"the possibilities are (?:endless|limitless|infinite)",
    r"join the (?:revolution|movement)", r"experience the difference", r"what are you waiting for",
    r"why wait", rf"let{_A}s (?:build|shape|create) the future(?: together)?",
    rf"(?:and )?that{_A}s (?:just|only) the beginning", rf"but (?:that{_A}s|that is) not all",
    rf"the sky{_A}s the limit", r"welcome to the future(?: of [\w-]+)?", r"(?:say )?hello to the future(?: of [\w-]+)?",
    r"unlock (?:the future of [\w-]+(?: [\w-]+)?|your (?:full |true )?potential|new possibilities"
    r"|endless possibilities|a world of possibilities)",
    r"buckle up", rf"let{_A}s dive in", rf"let{_A}s get into it",
    rf"(?:we{_A}ve|we have) got (?:you covered|your back)", rf"you{_A}re in good hands",
]
_STOCK_SENT_RE = re.compile(
    r"(?:" + "|".join(_STOCK_SENTENCES) + r")(?:[ \t]*[.!?…]+[ \t]*|(?=[ \t]*(?:\n|$)))", re.I)

_TAILS = [
    r"unlock(?:ing)? the future of [\w-]+(?: [\w-]+)?", rf"and (?:that{_A}s|it{_A}s) (?:just|only) the beginning",
    r"like never before", r"every step of the way", r"and beyond", r"and everything in between", r"and then some",
]
_TAIL_RE = re.compile(
    r"(?<![ \t])(?:[ \t]*[" + EM + r",][ \t]*|[ \t]+)(?:" + "|".join(_TAILS) + r")(?=[ \t]*(?:[.!?…]|\n|$))",
    re.I)

_RQ = [
    r"ready to", r"tired of", r"sick of", r"struggling (?:with|to)", r"ever wondered", r"ever wish(?:ed)?",
    r"wish you could", r"what if you could", r"are you tired of", r"are you ready to", r"are you struggling",
    r"do you struggle", r"have you ever", r"the best part", r"the result", r"sound familiar",
    r"sounds too good to be true", r"guess what", r"why settle",
]
_RQ_RE = re.compile(r"(?:" + "|".join(_RQ) + r")\b[^.!?\n]{0,120}\?[ \t]+(?=\S)", re.I)


def _rule_stock(text: str, log: _Log) -> str:
    def opener(m: re.Match) -> str:
        if not _sentence_start(m.string, m.start()) or not _deletable(m.group(0), True):
            return m.group(0)
        log.add(m.group(0).strip(), "", "stock opener that says nothing", "delete.stock-opener")
        return (CAP if m.group(0)[0].isupper() else "") + DEL

    def sentence(m: re.Match) -> str:
        if not _sentence_start(m.string, m.start()) or not _deletable(m.group(0), True):
            return m.group(0)
        log.add(m.group(0).strip(), "", "stock sentence that makes no checkable point", "delete.stock-sentence")
        return DEL

    def tail(m: re.Match) -> str:
        if not _deletable(m.group(0), False):
            return m.group(0)
        log.add(m.group(0).strip(" \t," + EM), "", "stock tail that adds no meaning", "delete.stock-tail")
        return DEL

    def rq(m: re.Match) -> str:
        if not _sentence_start(m.string, m.start()) or not _deletable(m.group(0), True):
            return m.group(0)
        log.add(m.group(0).strip(), "", "rhetorical question used as a hook", "delete.rhetorical-question")
        return CAP + DEL

    text = _OPENER_RE.sub(opener, text)
    text = _STOCK_SENT_RE.sub(sentence, text)
    text = _TAIL_RE.sub(tail, text)
    return _RQ_RE.sub(rq, text)


# ----------------------------------------------------------- cadence templates

_X = r"[^.!?\n,;:" + EM + EN + r"]{1,80}?"
_SEP = r"[ \t]*(?:,|;|" + EM + "|" + EN + r"|\.)[ \t]*"
_PRON_NOT = (rf"(?:it|this|that)(?:{_A}s|[ \t]+is)[ \t]+not|(?:it|this|that)[ \t]+isn{_A}t"
             rf"|(?:we|you|they)(?:{_A}re|[ \t]+are)[ \t]+not|(?:we|you|they)[ \t]+aren{_A}t")
_NOT_JUST_PRON = re.compile(
    rf"(?:{_PRON_NOT})[ \t]+(?:just|only|merely|simply)[ \t]+(?P<x>{_X}){_SEP}"
    rf"(?P<y>(?:it|we|you|they)(?:{_A}s|{_A}re|[ \t]+is|[ \t]+are))[ \t]+", re.I)
_NOT_JUST_NAMED = re.compile(
    rf"(?P<subj>(?<![\w-])[A-Z][\w&-]*(?:[ \t]+[A-Z][\w&-]*){{0,2}})[ \t]+(?:isn{_A}t|is[ \t]+not)[ \t]+"
    rf"(?:just|only|merely|simply)[ \t]+(?P<x>{_X}){_SEP}it(?:{_A}s|[ \t]+is)[ \t]+")
_AUX_RE = r"(?:did|do|does|is|are|was|were|has|have|had|can|could|will|would|should)\b"
_NOT_JUST_BUT = re.compile(
    rf"\bnot[ \t]+(?:just|only|merely|simply)[ \t]+(?P<x>(?!{_AUX_RE})[^.!?\n,;:{EM}{EN}]{{1,60}}?),?[ \t]*"
    rf"(?:{EM}[ \t]*)?but[ \t]+(?:also[ \t]+)?(?P<y>[^.!?\n,;:{EM}{EN}]{{1,60}}?)"
    rf"(?=[ \t]*(?:[.!?,;:\n]|$))", re.I)
_CONTRAST = re.compile(r"(?:for[ \t]+)?(?:any\w*|that|this|those|these)\b", re.I)
_PRON_START = re.compile(rf"(?:I|you|we|they|he|she|it|there)(?:{_A}\w+)?\b", re.I)
_WHETHER = re.compile(
    rf"whether[ \t]+(?:you{_A}re|you[ \t]+are|it{_A}s|it[ \t]+is)[ \t]+[^.!?\n;:]{{1,80}}?[ \t]+or[ \t]+"
    rf"[^,.!?\n;:]{{1,60}}?,[ \t]*", re.I)
_NEXT_LEVEL = re.compile(
    r"\btake[ \t]+(?P<d>your|their|our)[ \t]+(?P<x>[\w' -]{1,40}?)[ \t]+to[ \t]+the[ \t]+next[ \t]+level\b", re.I)


def _rule_templates(text: str, log: _Log, allowed: frozenset) -> str:
    def not_just_pron(m: re.Match) -> str:
        if not _deletable(m.group("x"), False):
            return m.group(0)
        y = m.group("y")
        log.add(m.group(0).strip(), y, "'not just X, it's Y' cadence: keep the point, drop the setup",
                "cadence.not-just")
        return (CAP if _sentence_start(m.string, m.start()) else "") + y + " "

    def not_just_named(m: re.Match) -> str:
        if not _deletable(m.group("x"), False):
            return m.group(0)
        out = m.group("subj") + " is "
        log.add(m.group(0).strip(), out.strip(), "'X isn't just A, it's B' cadence: keep the point",
                "cadence.not-just")
        return out

    def not_just_but(m: re.Match) -> str:
        x, y = m.group("x").strip(), m.group("y").strip()
        if ("and" not in allowed or _CONTRAST.match(x) or _PRON_START.match(y) or " and " in f" {y} "
                or x.split()[0].lower() in _PREP | {"once", "twice", "one", "a", "an", "the"}
                or len(x.split()) > 3 or len(y.split()) > 3):
            # contrastive ("not just anyone but ..."), a frequency ("not just once but monthly") or a clause
            return m.group(0)
        out = f"{x} and {y}"
        if m.group(0)[0].isupper() and _sentence_start(m.string, m.start()):
            out = CAP + out
        log.add(m.group(0), out.replace(CAP, ""), "'not just X, but Y' cadence: say 'X and Y'",
                "cadence.not-just-but")
        return out

    def whether(m: re.Match) -> str:
        if not _sentence_start(m.string, m.start()) or not _deletable(m.group(0), True):
            return m.group(0)
        log.add(m.group(0).strip(), "", "'Whether you're A or B' opener: the reader knows who they are",
                "cadence.whether")
        return (CAP if m.group(0)[0].isupper() else "") + DEL

    def next_level(m: re.Match) -> str:
        verb = "Improve" if m.group(0)[0].isupper() else "improve"
        out = f"{verb} {m.group('d')} {m.group('x')}"
        log.add(m.group(0), out, "'take X to the next level' cliche", "cadence.next-level")
        return out

    text = _NOT_JUST_PRON.sub(not_just_pron, text)
    text = _NOT_JUST_NAMED.sub(not_just_named, text)
    text = _NOT_JUST_BUT.sub(not_just_but, text)
    text = _WHETHER.sub(whether, text)
    return _NEXT_LEVEL.sub(next_level, text)


_LIST_RE = re.compile(
    r"(?<![\w-])(?P<items>[A-Za-z][\w-]*(?:,[ \t]+[A-Za-z][\w-]*){1,8})(?P<ox>,?)[ \t]+(?P<cj>and|or|&)[ \t]+"
    r"(?P<last>[A-Za-z][\w-]*)(?![\w-])")


def _rule_tricolon(text: str, log: _Log, flags: list) -> str:
    empty = load_table()["_empty_adj"]

    def fn(m: re.Match) -> str:
        items = [s.strip() for s in m.group("items").split(",")] + [m.group("last")]
        keep = [w for w in items if w.lower() not in empty]
        if len(items) < 3 or len(keep) == len(items):
            return m.group(0)
        start = _sentence_start(m.string, m.start())
        if any(w[0].isupper() and not (k == 0 and start) for k, w in enumerate(items) if w not in keep):
            return m.group(0)  # Title Case or a name: leave it
        if not keep:
            before, after = m.string[max(0, m.start() - 12):m.start()], m.string[m.end():m.end() + 3]
            det = re.search(r"(?:^|[ \t])(?:our|your|the|a|an|this|its|their|my)[ \t]+$", before, re.I)
            if det and re.match(r"[ \t]+[a-z]", after) and not items[0][0].isupper():
                log.add(m.group(0), "", "a list made only of empty praise before a noun", "delete.empty-adjective")
                return DEL  # "our robust, intuitive, and powerful dashboard" -> "our dashboard"
            flags.append({"type": "empty_praise", "text": m.group(0), "rule_id": "flag.empty-praise",
                          "note": "every item in this list is empty praise; rewrite with facts"})
            return m.group(0)
        cj = m.group("cj")
        if len(keep) == 1:
            out = keep[0]
        elif len(keep) == 2:
            out = f"{keep[0]} {cj} {keep[1]}"
        else:
            out = ", ".join(keep[:-1]) + m.group("ox") + f" {cj} {keep[-1]}"
        if items[0][0].isupper():
            out = _cap_first(out)
        log.add(m.group(0), out, "empty adjectives in a list", "delete.empty-adjective")
        return out

    return _LIST_RE.sub(fn, text)


_MORE = r"and[ \t]+(?:so[ \t]+)?(?:much[ \t]+|many[ \t]+|lots[ \t]+|tons[ \t]+|plenty[ \t]+)?more"
_AND_MORE_LIST = re.compile(
    r"(?:^|(?<=[,.!?;:\n" + EM + r"]))(?P<sp>[ \t]*)(?P<a>[^,.!?;:\n" + EM + r"]{1,60}?),[ \t]+"
    r"(?P<b>[^,.!?;:\n" + EM + r"]{1,60}?)(?P<ox>,?)[ \t]+" + _MORE + r"(?=[ \t]*(?:[.!?…\n]|$))", re.I | re.M)
_AND_MORE_ONE = re.compile(
    r"(?<!more)(?<!less)(?<![ \t0-9%$])(?<![0-9%$][ \t]),?[ \t]+" + _MORE + r"(?=[ \t]*(?:[.!?…\n]|$))", re.I)


def _rule_and_more(text: str, log: _Log) -> str:
    def lst(m: re.Match) -> str:
        a, b = m.group("a"), m.group("b")
        if re.search(r"[0-9$%]", a + b):
            return m.group(0)  # "orders of $50, $100 and more" is a real range
        list_like = m.group("ox") or (len(WORD_RE.findall(a)) <= 3 and len(WORD_RE.findall(b)) <= 3)
        out = m.group("sp") + (f"{a} and {b}" if list_like else f"{a}, {b}")
        log.add(m.group(0).strip(), out.strip(), "'and more' tail promises nothing specific", "delete.and-more")
        return out

    def one(m: re.Match) -> str:
        log.add(m.group(0).strip(" ,"), "", "'and more' tail promises nothing specific", "delete.and-more")
        return DEL

    return _AND_MORE_ONE.sub(one, _AND_MORE_LIST.sub(lst, text))


# ------------------------------------------------------------- word tables

def _empty_predicate(text: str, toks: list, i: int, n: int) -> bool:
    """'is world-class.' or 'is (truly) a game-changing experience.': the adjective is the whole claim."""
    j = i - 1
    article = j >= 0 and toks[j][2] in ("a", "an")
    if article:
        j -= 1
    intens = load_table()["_intens"]
    while j >= 0 and toks[j][2] in intens:
        j -= 1
    if j < 0 or not (toks[j][2] in _COPULA or toks[j][2].endswith(("'s", "'re"))):
        return False
    tail = r"[ \t]+[A-Za-z][\w-]*[ \t]*(?:[.!?,;:]|$)" if article else r"[ \t]*(?:[.!?,;:]|$)"
    end = toks[i + n - 1][1]
    return bool(re.match(tail, text[end:end + 80]))


def _sentence_bounds(text: str, i: int) -> tuple[int, int]:
    lo, hi = max(0, i - 2000), min(len(text), i + 2000)  # bounded: 2000 chars without a stop is not prose
    a = max(lo - 1, *(text.rfind(c, lo, i) for c in ".!?\n")) + 1
    ends = [k for k in (text.find(c, i, hi) for c in ".!?\n") if k != -1]
    return a, (min(ends) if ends else hi)


def _rule_table(text: str, log: _Log, ctx: dict) -> str:
    index = load_table()["_index"]
    toks = _tokens(text)
    edits, produced, i = [], {}, 0
    while i < len(toks):
        s0, _, w0 = toks[i]
        hit = None
        if s0 == 0 or text[s0 - 1] not in "-'" + RSQ:
            w1 = toks[i + 1][2] if i + 1 < len(toks) else None
            for words, entry in [*index.get((w0, w1), ()), *index.get(w0, ())]:
                n = len(words)
                if i + n > len(toks):
                    continue
                if all(toks[i + k][2] == words[k] for k in range(n)) and all(
                        _gap_ok(text, toks[i + k][1], toks[i + k + 1][0], toks[i + k + 1][2]) for k in range(n - 1)):
                    hit = (n, entry)
                    break
        if not hit:
            i += 1
            continue
        n, entry = hit
        to = entry["to"]
        if _skip_table_hit(text, toks, i, n, entry, ctx):
            i += n
            continue
        s, e = s0, toks[i + n - 1][1]
        matched = text[s:e]
        # a second identical plain adjective in one sentence is deleted, not repeated ("our new ... new")
        to_words = to.split()
        reason = "plainer word" if to else "empty buzzword, deleted"
        if to_words and to_words[-1] in _ADJ_TO:
            sa, sb = _sentence_bounds(text, s)
            seen = produced.setdefault(sa, set(words_of(text[sa:sb])) - set(words_of(matched)))
            if to_words[-1] in seen:
                to = " ".join(to_words[:-1])
                reason = f"the plain word '{to_words[-1]}' is already in this sentence, so the adjective is deleted"
            seen.add(to_words[-1])
        if matched[0].isupper():
            to = _cap_first(to) if to else CAP + DEL
        elif not to:
            to = DEL
            # "a new, innovative tool": the comma belonged to the deleted adjective
            prev = re.search(r"([A-Za-z][\w-]*),[ \t]+$", text[max(0, s - 40):s])
            if prev and prev.group(1).lower() in load_table()["_adj_like"] and re.match(r"[ \t]+[a-z]", text[e:e + 2]):
                s -= len(prev.group(0)) - len(prev.group(1))
        reason += f" (source: {entry['source']})"
        log.add(matched, to.replace(CAP, "").replace(DEL, ""), reason, "plain.table", source=entry["source"])
        edits.append((s, e, to))
        i += n
    return _apply(text, edits)


def _skip_table_hit(text: str, toks: list, i: int, n: int, entry: dict, ctx: dict) -> bool:
    s0, e0 = toks[i][0], toks[i + n - 1][1]
    matched = text[s0:e0]
    nxt = toks[i + n] if i + n < len(toks) else None
    nxt_raw = text[nxt[0]:nxt[1]] if nxt else ""
    if matched[0].isupper():
        if len(matched) > 1 and matched.isupper():
            return True  # acronym or shouting
        if not _sentence_start(text, s0) or matched.split()[0].lower() in ctx["names"]:
            return True  # a name or Title Case mid-sentence
        if n == 1 and (not nxt or (nxt_raw[:1].isupper() and not nxt_raw.isupper()) or nxt[2] in _AUX):
            return True  # "Pivotal was acquired", "Robust Intelligence", a lone capitalised word
    if n == 1 and toks[i][2] in _NOUN_TOO and i > 0 and toks[i - 1][2] in _NOUN_CONTEXT:
        return True  # "about leverage", "foster" as an adjective
    if not entry["to"] and _empty_predicate(text, toks, i, n):
        return True  # deleting would leave "is." or "it's an experience."
    if entry["from"].startswith(("unlock", "harness")) and (
            not nxt or (nxt_raw[:1].islower() and nxt[2] not in _DETS | {"a", "an"})):
        return True  # "Unlock the power of stress-free living" has no plain verb form; flagged instead
    if i == 0 and ctx.get("prev_article") and entry["to"]:
        need = _needs_an(entry["to"].split()[0])
        if need is not None and need != (ctx["prev_article"] == "an"):
            return True  # the article sits in an earlier HTML node and cannot be fixed here
    return False


def _rule_intensifiers(text: str, log: _Log, ctx: dict) -> str:
    intens = load_table()["_intens"]
    toks = _tokens(text)
    edits = []
    for i, (s, e, w) in enumerate(toks):
        if w not in intens or i + 1 >= len(toks):
            continue
        ns, _, nw = toks[i + 1]
        # "take security seriously and": an adverb before a conjunction or preposition is not an intensifier
        if not _gap_ok(text, e, ns, nw) or not text[ns].islower() or nw in _CONJ or nw in _PREP or nw == "put":
            continue  # "simply put" is an opener: delete it whole or not at all
        if any(t[2] == nw for t in toks[max(0, i - 4):i]):
            continue  # "fast, really fast": the repetition is the point
        if i > 0 and _gap_ok(text, toks[i - 1][1], s, w):
            pw = toks[i - 1][2]
            if pw in _NEG or pw.endswith("n't") or (w == "very" and pw in _DETS):
                continue
        if s > 0 and text[s - 1] in "-'" + RSQ:
            continue
        raw = text[s:e]
        if raw[0].isupper():
            if not _sentence_start(text, s) or w in ctx["names"]:
                continue
            rep = CAP + DEL
        else:
            rep = DEL
        log.add(raw, "", "intensifier adds emphasis, not information", "delete.intensifier")
        edits.append((s, e, rep))
    return _apply(text, edits)


# ------------------------------------------------------ tidy, dashes, splits

_TIDY = re.compile(r"(?P<lp>[ \t]*[,;:" + EM + r"])?(?P<ls>[ \t]*)(?:" + DEL + r"[ \t]*)+(?P<rp>[,;:][ \t]*)?")
_EMPTY_PARENS = re.compile(r"\([ \t]*(?:" + DEL + r"[ \t]*)+\)")
_CAP_RE = re.compile(CAP + r"[ \t" + CAP + r"]*([A-Za-z][\w-]*)?")


def _tidy(text: str) -> str:
    """Fix spaces and punctuation only where a deletion marker sits, then apply capitalisation markers."""
    text = _EMPTY_PARENS.sub(DEL, text)

    def fn(m: re.Match) -> str:
        s, e = m.start(), m.end()
        left = m.string[s - 1] if s else ""
        right = m.string[e] if e < len(m.string) else ""
        lp, rp = m.group("lp") or "", m.group("rp") or ""
        if left in ("", "\n", "(", CAP):
            return ""
        if right in ("", "\n") or right in ".!?…)\"" + RDQ + RSQ:
            return ""
        if left in ".!?…" and not lp:
            return " "
        sep = lp.rstrip() if lp.strip() else rp.strip()
        return (sep + " ") if sep else " "

    text = _TIDY.sub(fn, text)
    text = _CAP_RE.sub(lambda m: _cap_word(m.group(1) or ""), text)
    return text.replace(DEL, "")


_DASH = re.compile(r"(?<=[A-Za-z)%])[ \t]*" + EM + r"[ \t]*(?=[A-Za-z(\"" + LDQ + r"$£€])")
_SEGMENT = re.compile(r"(?:[^.!?…\n]|(?<=\d)\.(?=\d))+(?:[.!?…]+[\"" + RDQ + RSQ + r")]*)?")


def _rule_dashes(text: str, log: _Log) -> str:
    """Replace em-dash flourishes with plain punctuation. En dashes (ranges) are never touched."""
    def seg(m: re.Match) -> str:
        s = m.group(0)
        dashes = list(_DASH.finditer(s))
        if not dashes or len(dashes) > 2 or re.search(r"\d[ \t]*" + EM + "|" + EM + r"[ \t]*\d", s):
            return s
        head = WORD_RE.findall(s[:dashes[0].start()])
        if (len(head) <= 5 and all(w[0].isupper() or w[0].isdigit() for w in head)) or any(
                s[d.end()].isupper() for d in dashes):
            return s  # "Name — tagline" or "Title — Brand": a separator, not a flourish
        if len(dashes) == 2:
            new = _apply(s, [(d.start(), d.end(), ", ") for d in dashes])
            log.add(s.strip(), new.strip(), "paired dashes: commas read more plainly", "punct.dash")
            return new
        d = dashes[0]
        nxt = (WORD_RE.findall(s[d.end():]) or [""])[0].lower()
        rep = ", " if (nxt in _CONJ or ":" in s) else ": "
        new = _apply(s, [(d.start(), d.end(), rep)])
        log.add(s.strip(), new.strip(), "em-dash flourish replaced by plain punctuation", "punct.dash")
        return new

    return _SEGMENT.sub(seg, text)


_SUBJ_PRON = r"(?:I|you|we|they|he|she|it|there)(?:['" + RSQ + r"](?:s|re|ll|ve|d|m))?[ \t]+[a-z]"
_SUBJ_DET = (r"(?:our|your|their|its|the|this|these|those|every|each|my)[ \t]+[a-z][a-z-]*[ \t]+"
             r"(?:(?:is|are|was|were|will|can|could|would|should|may|might|must|has|have|had|does|did)\b"
             r"|[a-z]+ly[ \t]+[a-z]+s\b)")
# split only where a full clause (a subject and a verb) follows, so no fragment is left
_SPLIT_AT = re.compile(
    r";[ \t]+(?=\S)|,[ \t]+(?P<cj>and|but)[ \t]+(?=" + _SUBJ_PRON + "|" + _SUBJ_DET + ")")


def _nwords(s: str) -> int:
    return len(WORD_RE.findall(s)) + s.count(PH_OPEN)


def _split_once(s: str) -> str | None:
    total = _nwords(s)
    best, best_gap = None, None
    one_semicolon = s.count(";") == 1  # several semicolons are a list, not two clauses
    for m in _SPLIT_AT.finditer(s):
        if m.group(0).startswith(";") and not one_semicolon:
            continue
        left, right = _nwords(s[:m.start()]), _nwords(s[m.end():])
        if left < MIN_SPLIT_SIDE_WORDS or right < MIN_SPLIT_SIDE_WORDS:
            continue
        gap = abs(left - total / 2)
        if best_gap is None or gap < best_gap:
            best, best_gap = m, gap
    if not best:
        return None
    rep = ". " + CAP + ("but " if best.group("cj") == "but" else "")
    return s[:best.start()] + rep + s[best.end():]


def _rule_split(text: str, log: _Log) -> str:
    def seg(m: re.Match) -> str:
        s = m.group(0)
        n = _nwords(s)
        # ponytail: each split rescans the sentence (quadratic); >300 words is not prose, so only flag it
        if n <= LONG_SENTENCE_WORDS or n > MAX_SPLIT_WORDS:
            return s
        parts, out = [s], []
        while parts:
            p = parts.pop(0)
            if _nwords(p) > LONG_SENTENCE_WORDS:
                new = _split_once(p)
                if new is not None:
                    a, b = new.split(". " + CAP, 1)
                    parts[:0] = [a + ".", " " + CAP + b]
                    continue
            out.append(p)
        new = "".join(out)
        if new != s:
            log.add(s.strip(), new.replace(CAP, "").strip(), "sentence over 25 words split at a clause boundary",
                    "split.long-sentence")
        return new

    return _SEGMENT.sub(seg, text)


def _needs_an(word: str) -> bool | None:
    w = word.lower()
    if not w:
        return None
    if w[0].isdigit():
        digits = re.match(r"\d+", w).group(0)
        return digits.startswith("8") or digits in ("11", "18")
    if not w[0].isalpha() or w in _STOP_EN or w in _NEG or w in _CONJ:
        return None  # "a" here is a letter or list item ("a, b and c"), not an article
    if len(word) > 1 and word.isupper():
        return word[0] in "AEFHILMNORSX"  # letter names: an MBA, an SSO, a URL
    if w.startswith(("hour", "honest", "honor", "honour", "heir")):
        return True
    if w.startswith(("uni", "use", "usa", "usu", "uti", "ure", "eu", "ewe", "one", "once", "u-")):
        return False
    return w[0] in "aeiou"


_ARTICLE = re.compile(r"(?<![\w-])(a|an|A|An)([ \t]+)([A-Za-z0-9][\w-]*)")


def _article_pairs(text: str) -> set:
    return {(m.group(1).lower(), m.group(3).lower()) for m in _ARTICLE.finditer(text)}


def _rule_articles(text: str, log: _Log, original_pairs: set) -> str:
    def fn(m: re.Match) -> str:
        art, word = m.group(1), m.group(3)
        if (art.lower(), word.lower()) in original_pairs:
            return m.group(0)
        need = _needs_an(word)
        if need is None or need == (art.lower() == "an"):
            return m.group(0)
        new = "an" if need else "a"
        new = new.capitalize() if art[0].isupper() else new
        log.add(f"{art} {word}", f"{new} {word}", "article agrees with the new next word", "grammar.article")
        return new + m.group(2) + word

    return _ARTICLE.sub(fn, text)


# ---------------------------------------------------------------- metrics

def _syllables(word: str) -> int:
    total = 0
    for part in word.split("-"):
        w = re.sub(r"[^a-z]", "", part.lower())
        if not w:
            continue
        if len(w) <= 3:
            total += 1
            continue
        w = re.sub(r"(?:[^laeiouy]es|[^laeiouy]ed|[^laeiouy]e)$", lambda m: m.group(0)[0], w)
        w = re.sub(r"^y", "", w)
        total += max(1, len(re.findall(r"[aeiouy]{1,2}", w)))
    return max(1, total)


_ABBR_DOTS = re.compile(r"\b(?:e\.g|i\.e|etc|vs|approx|Dr|Mr|Mrs|Ms|St|Inc|Ltd|Co|U\.S|U\.K)\.")


def _sentences(text: str) -> list[str]:
    text = _ABBR_DOTS.sub(lambda m: m.group(0).replace(".", ""), text)
    text = re.sub(r"(?<=\d)\.(?=\d)", "", text)
    parts = re.split(r"(?<=[.!?…])[\"" + RDQ + RSQ + r")]*\s+|\n+", text)
    return [p for p in parts if WORD_RE.search(p)]


def readability(text: str) -> dict:
    """Flesch reading ease (Flesch 1948), average words per sentence, sentences over 25 words."""
    sents = _sentences(text)
    words = [w for s in sents for w in re.findall(r"[A-Za-z0-9]+(?:[-'" + RSQ + r"][A-Za-z0-9]+)*", s)]
    if not words:
        return {"flesch": None, "avg_sentence_words": 0.0, "long_sentences": 0, "words": 0, "sentences": 0}
    syl = sum(_syllables(w) for w in words)
    wps = len(words) / len(sents)
    flesch = 206.835 - 1.015 * wps - 84.6 * (syl / len(words))
    long_n = sum(1 for s in sents if len(WORD_RE.findall(s)) > LONG_SENTENCE_WORDS)
    return {"flesch": round(flesch, 1), "avg_sentence_words": round(wps, 1), "long_sentences": long_n,
            "words": len(words), "sentences": len(sents)}


# ------------------------------------------------------------------ flags

_PASSIVE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being)[ \t]+(?:\w+ly[ \t]+)?"
    r"(?P<p>\w{3,}ed|built|made|done|sent|kept|held|found|given|taken|shown|known|seen|told|paid|sold|bought|"
    r"brought|caught|taught|left|lost|met|put|spent|won|written|chosen|driven|forgotten|hidden|stolen|broken|"
    r"spoken|drawn|grown|thrown|worn|torn|led|fed|cut|shut)\b", re.I)
_NOT_PARTICIPLE = {"based", "interested", "excited", "tired", "bored", "pleased", "satisfied", "worried", "used",
                   "supposed", "indeed", "need", "speed", "embed", "proceed", "succeed", "exceed", "advanced",
                   "detailed", "dedicated", "sophisticated", "complicated", "experienced", "talented", "skilled",
                   "qualified", "motivated", "committed", "focused", "red", "bed", "feed", "seed", "shed", "thrilled"}
_ACRONYM = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]{1,5})s?(?![\w-])")
_CADENCE_FLAGS = [
    (re.compile(r"\bnot[ \t]+(?:just|only|merely)\b", re.I), "a 'not just X' construction was left as written"),
    (re.compile(rf"\bwhether[ \t]+(?:you{_A}re|you[ \t]+are)\b", re.I),
     "a 'Whether you're A or B' opener was left because deleting it would drop a name or detail"),
    (re.compile(r"\b(?:got|has|have)[ \t]+you[ \t]+covered\b", re.I), "'we've got you covered' is a stock closer"),
    (re.compile(r"\bmore[ \t]+than[ \t]+(?:just[ \t]+)?an?[ \t]+[\w-]+[ \t]*[;,:" + EM + r"]", re.I),
     "'more than a X; it's a Y' cadence"),
    (re.compile(r"\b(?:unlock|harness)\w*[ \t]+the[ \t]+(?:full[ \t]+)?(?:power|potential)[ \t]+of\b", re.I),
     "'unlock the power of X' left: no plain verb fits here without adding words"),
    (re.compile(r"\ba[ \t]+(?:celebration|testament|tribute|symphony|tapestry)[ \t]+(?:of|to)\b", re.I),
     "'a celebration of ...' is decorative framing"),
]


def _flags(masked: str, slots: list, flags: list) -> list:
    out = list(flags)
    for m in _PASSIVE.finditer(masked):
        if m.group("p").lower() in _NOT_PARTICIPLE:
            continue
        lo, hi = max(0, m.start() - 30), min(len(masked), m.end() + 30)
        out.append({"type": "passive_voice", "text": _unmask(masked[lo:hi], slots).strip(),
                    "match": m.group(0), "rule_id": "flag.passive",
                    "note": "passive voice hides who does what; consider naming the actor"})
    known = load_table()["_acronyms"]
    # "(QBR)" or "QBR (quarterly ...)" explains it; collected in one pass so many acronyms stay linear
    explained = set(re.findall(r"\(([A-Z][A-Z0-9]{1,5})s?\)", masked))
    explained |= set(re.findall(r"(?<![\w-])([A-Z][A-Z0-9]{1,5})s?[ \t]*\(", masked))
    seen = set()
    for m in _ACRONYM.finditer(masked):
        acr = m.group(1)
        if acr in known or acr in seen or acr in explained or sum(c.isalpha() for c in acr) < 2:
            continue
        if len(seen) >= 50:
            break  # enough to make the point; the rest add noise
        seg = masked[max(0, m.start() - 80):m.end() + 80]
        letters = [c for c in seg if c.isalpha()]
        if letters and sum(c.isupper() for c in letters) / len(letters) > 0.6:
            continue  # an all-caps heading, not an acronym
        seen.add(acr)
        out.append({"type": "unexplained_acronym", "text": acr, "rule_id": "flag.acronym",
                    "note": "spell it out the first time it appears"})
    for s in _SEGMENT.findall(masked):
        n = _nwords(s)
        if n > LONG_SENTENCE_WORDS:
            out.append({"type": "long_sentence", "words": n, "text": _unmask(s, slots).strip()[:160],
                        "rule_id": "flag.long-sentence",
                        "note": "no safe split point; consider breaking it up by hand"})
    for rx, note in _CADENCE_FLAGS:
        m = rx.search(masked)
        if m:
            out.append({"type": "cadence", "text": _unmask(m.group(0), slots), "rule_id": "flag.cadence",
                        "note": note})
    for m in _LIST_RE.finditer(masked):
        items = [w.lower() for w in re.split(r",[ \t]+", m.group("items"))] + [m.group("last").lower()]
        if sum(w in _ABSTRACT for w in items) >= 2:
            out.append({"type": "abstract_tricolon", "text": m.group(0), "rule_id": "flag.tricolon",
                        "note": "a three-part list of abstract nouns; say what you actually offer"})
    buzz = re.compile(r"(?<![\w-])(?:seamless\w*|game[- ]changer|revolution\w*|unlock\w*|delve\w*|"
                      r"leverag\w*|cutting-edge|next-gen\w*|empower\w*|supercharg\w*|robust)(?![\w-])", re.I)
    for raw, is_raw in slots:
        if not is_raw and raw[:1] in "\"'" + LDQ + LSQ and buzz.search(raw):
            out.append({"type": "quote_untouched", "text": raw[:160], "rule_id": "flag.quote",
                        "note": "quoted words are someone's words and are never edited"})
    return out


# -------------------------------------------------------------------- API

def _looks_non_english(text: str) -> bool:
    ws = [w.lower() for w in WORD_RE.findall(text)]
    if len(ws) < 12:
        return False
    return sum(w in _STOP_EN for w in ws) / len(ws) < 0.08


def _names(masked: str) -> frozenset:
    """Words written with a capital in mid-sentence: treat them as names everywhere."""
    out = set()
    for m in re.finditer(r"[A-Z][\w-]*", masked):
        if (m.start() == 0 or not masked[m.start() - 1].isalnum()) and not _sentence_start(masked, m.start()):
            out.add(m.group(0).lower())
    return frozenset(out)


def _one_pass(text: str, log: _Log, flags: list, ctx: dict) -> str:
    text = _rule_emoji(text, log)
    text = _rule_exclaim(text, log)
    text = _rule_ticker(text, log)
    text = _rule_stock(text, log)
    text = _rule_templates(text, log, ctx["allowed"])
    text = _rule_tricolon(text, log, flags)
    text = _rule_and_more(text, log)
    text = _rule_table(text, log, ctx)
    text = _rule_intensifiers(text, log, ctx)
    text = _tidy(text)
    text = _rule_dashes(text, log)
    text = _rule_split(text, log)
    text = _tidy(text)
    return _rule_articles(text, log, ctx["pairs"])


def humanize(text: str, *, lang: str = "en") -> dict:
    """Rewrite AI-sounding copy into plain English using only deletions and table swaps.

    Returns {text, changes, readability: {before, after}, flags}. Each change is
    {before, after, reason, rule_id}. Non-English text is returned unchanged.
    """
    return _humanize(text, lang=lang)


def _humanize(text: str, *, lang: str = "en", cont: bool = False, prev_article: str | None = None) -> dict:
    if not isinstance(text, str):
        raise TypeError("humanize expects a str")
    before = readability(text)
    if not (lang or "en").lower().startswith("en") or _looks_non_english(text):
        none = {"flesch": None, "avg_sentence_words": None, "long_sentences": None}
        return {"text": text, "changes": [], "readability": {"before": none, "after": none}, "flags": [],
                "note": "not English (lang=%r); left unchanged, the rules and Flesch score are English-only" % lang}
    core = text.strip()
    if not core:
        return {"text": text, "changes": [], "readability": {"before": before, "after": before}, "flags": []}
    lead, trail = text[: len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    masked, slots = _mask(core)
    if cont:
        masked = CONT + masked
    ctx = {"allowed": frozenset(words_of(core)) | table_to_words(), "pairs": _article_pairs(masked),
           "names": _names(masked), "prev_article": prev_article if cont else None}
    log, flags = _Log(), []
    cur = masked
    for _ in range(MAX_PASSES):
        pass_flags: list = []
        nxt = _one_pass(cur, log, pass_flags, ctx)
        flags = pass_flags
        if nxt == cur:
            break
        cur = nxt
    out = _unmask(cur, slots)
    if WORD_RE.search(core) and not WORD_RE.search(out):
        out, cur, log = core, masked, _Log()  # never delete a whole text; flag it instead
        flags.append({"type": "all_slop", "text": core[:160], "rule_id": "flag.all-slop",
                      "note": "every word here is stock phrasing; rewrite it with a fact"})
    changes = [{**c, "before": _unmask(c["before"], slots).strip(), "after": _unmask(c["after"], slots).strip()}
               for c in log.items]
    if not changes:
        out = core
    result = lead + out + trail
    return {"text": result, "changes": changes,
            "readability": {"before": before, "after": readability(result)},
            "flags": _flags(cur, slots, flags)}


# ------------------------------------------------------------------- HTML

_TAG = re.compile(r"<!--.*?(?:-->|\Z)|<!\[CDATA\[.*?\]\]>|<![^>]*>|<\?[^>]*>"
                  r"|</?([A-Za-z][\w:-]*)(?:[^>=]|=[ \t\r\n\f]*(?:\"[^\"]*\"|'[^']*'|[^\s>]*))*>", re.S)
_RAW_TEXT = {"script", "style", "textarea", "xmp", "iframe", "noembed", "noframes"}
_NO_EDIT = {"code", "pre", "kbd", "samp", "var", "svg", "math", "noscript", "template", "tt"}
_BLOCK = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "td", "th", "tr", "table", "br",
          "section", "article", "header", "footer", "nav", "main", "aside", "blockquote", "figcaption", "figure",
          "button", "label", "option", "select", "title", "dt", "dd", "dl", "form", "hr", "body", "html", "head",
          "summary", "details", "caption", "legend", "fieldset", "address", "img", "input"}
_HTML_LANG = re.compile(r"<html\b[^>]*?\blang\s*=\s*[\"']?([A-Za-z-]+)", re.I)


_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")


def _reescape(text: str, original: str) -> str:
    """Escape an edited text node, writing characters back as the entities the original node used (&nbsp;)."""
    ents: dict[str, str] = {}
    for m in _ENTITY.finditer(original):
        ch = _html.unescape(m.group(0))
        if ch != m.group(0) and ch not in "&<>":
            ents.setdefault(ch, m.group(0))
    out = _html.escape(text, quote=False)
    for ch, ent in ents.items():
        out = out.replace(ch, ent)
    return out


def humanize_html_text_nodes(html: str, *, lang: str | None = None) -> tuple[str, list[dict]]:
    """Apply humanize() to visible text nodes only.

    Tags, attributes, comments and the contents of script/style/code/pre (and
    similar) elements are copied byte for byte. Inline elements do not break a
    sentence: a text node that continues one is not treated as a sentence start.
    Pages whose <html lang> is not English are returned unchanged.
    """
    if lang is None:
        m = _HTML_LANG.search(html)
        lang = m.group(1) if m else "en"
    if not lang.lower().startswith("en"):
        return html, []
    out, changes, pos, depth, n = [], [], 0, 0, len(html)
    run = ""  # visible text since the last block boundary, for sentence context
    while pos < n:
        m = _TAG.search(html, pos) if html.find(">", pos) != -1 else None
        end_text = m.start() if m else n
        chunk = html[pos:end_text]
        if chunk:
            if depth == 0 and chunk.strip() and not re.search(r"<[A-Za-z/!?]", chunk):
                plain = _html.unescape(chunk)
                tail = run.rstrip()
                cont = bool(tail) and tail[-1] not in ".!?…:"
                art = re.search(r"(?:^|\s)(an?)\s*$", run, re.I)
                r = _humanize(plain, lang=lang, cont=cont, prev_article=art.group(1).lower() if art else None)
                if r["text"] != plain:
                    chunk = _reescape(r["text"], chunk)
                    changes.extend(r["changes"])
                run = (run + r["text"])[-200:]  # only the tail is needed for context; keeps this linear
            out.append(chunk)
        if not m:
            break
        tag = m.group(0)
        name = (m.group(1) or "").lower()
        closing, self_closing = tag.startswith("</"), tag.endswith("/>")
        out.append(tag)
        pos = m.end()
        if name in _BLOCK:
            run = ""
        if name in _RAW_TEXT and not closing and not self_closing:
            close = re.compile(r"</" + name + r"\s*>", re.I).search(html, pos)
            stop = close.end() if close else n
            out.append(html[pos:stop])
            pos = stop
        elif name in _NO_EDIT and not self_closing:
            depth = max(0, depth - 1) if closing else depth + 1
    return "".join(out), changes
