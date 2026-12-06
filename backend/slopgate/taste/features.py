"""Deterministic page features for the taste model. Pure: no network, no clock, no randomness.

Input is one HTML string (static HTML plus inline CSS). Output is a flat {name: float} dict.
Nothing here looks at the domain, hosting provider, analytics ids or builder badges: the model
must judge the page, not where it is hosted.

Before anything is measured the page is reduced (see reduce()): script bodies, inline-SVG internals,
comments and base64 data URIs are blanked. None of those are visible copy or page CSS, and they make up
most of the bytes of a modern homepage; the same reduction runs at training time and at runtime.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from slopgate.gate import checks
from slopgate.gate.checks import BUZZ
from slopgate.slop import _AI_PHRASES, _EMOJI_RE, _GRADIENT_RE, _visible_text, detect_markers

checks._dials()  # checks extends OVERUSED_FONTS lazily from rule-modules.json; load it now so the set never depends on call order
OVERUSED_FONTS = frozenset(checks.OVERUSED_FONTS)

# Every marker id detect_markers can emit, in a fixed order (one binary feature each).
MARKER_IDS = (
    "purple-gradient", "overused-fonts", "emoji-bullets", "delve-emdash-copy", "identical-hero",
    "fake-testimonials", "ai-subtext-boxes", "bento-grid", "logo-cloud", "gradient-blobs",
    "generic-cta-copy", "three-col-checkmarks", "cookie-pricing", "vague-stats", "stock-hero",
    "comment-bait-cta", "emoji-opener", "engagement-bait-closer", "listicle-hook", "hype-superlative",
    "day-serial", "scarcity-framing", "roadmap-no-tradeoff", "vague-authority", "link-listicle",
    "sparkle-logo", "ai-powered-headline", "centred-template", "identical-card-grids",
    "chatbot-leftover", "self-contradicting-copy", "unitless-stats", "no-product-shown",
    "placeholder-testimonial", "unresolved-sentence", "catch-all-persona", "triple-slogan-headings",
    "seo-scaffolded-page",
)
FLESCH_WORDS = 3000  # syllables are counted on a prefix sample of this many words (the slow part)
MAX_TEXT_CHARS = 200_000  # copy statistics use at most this much visible text (a landing page has far less)
MIN_WORDS = 80  # below this the static HTML is a script shell: nothing to judge (outside the training data)

# Copy regexes run on lower-cased text (no re.I: much faster on long pages).
_BUZZ_RE = re.compile(r"\b(?:" + "|".join(BUZZ) + r")\b")
_AI_RE = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in _AI_PHRASES) + r")\b")
_SUPERLATIVE = re.compile(
    r"\b(?:the best|best-in-class|fastest|most powerful|ultimate|revolutionary|world'?s (?:first|best|most)|"
    r"unparalleled|unmatched|incredible|amazing|effortless(?:ly)?|instantly|blazing(?:ly)? fast|"
    r"lightning[- ]fast|state[- ]of[- ]the[- ]art|unrivall?ed|perfect)\b|#1\b")
_GENERIC_CTA = re.compile(
    r"\b(?:get started|learn more|try (?:it )?(?:for )?free|start (?:for )?free|sign up (?:for )?free|"
    r"book a demo|request a demo|get early access|join the waitlist|start now|get started for free|"
    r"start your free trial)\b")
_TEMPLATE_PHRASE = re.compile(
    r"\b(?:all-in-one|everything you need|made (?:simple|easy)|in (?:just )?(?:minutes|seconds)|"
    r"no credit card required|trusted by|loved by|built for (?:teams|creators|developers|everyone)|"
    r"take (?:your|it) to the next level|ready to get started|join (?:thousands|millions)|"
    r"why choose us|how it works|key features|powerful features|simple,? transparent pricing|"
    r"frequently asked questions|whether you'?re)\b")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")
_VOWELS = re.compile(r"[aeiouy]+")
_EXCLAIM = re.compile(r"!(?=\s|$)")
# Markup regexes run on lower-cased HTML.
_FONT_DECL = re.compile(r"font-family\s*:\s*([^;}{<>]{1,200})")
_FAMILY = re.compile(r"\s*['\"]?\s*([^'\",]+)")  # first family name, without quotes; stops at a closing quote
_GENERIC_FONTS = {"sans-serif", "serif", "monospace", "system-ui", "-apple-system", "blinkmacsystemfont",
                  "ui-sans-serif", "ui-serif", "ui-monospace", "inherit", "initial", "unset", "cursive",
                  "var", "emoji", "apple color emoji", "segoe ui emoji", "noto color emoji"}
_COLOR = re.compile(r"#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|\b(?:rgba?|hsla?|oklch)\([^)]{1,60}\)")
_TW_VIOLET = re.compile(r"\b(?:from|via|to|bg)-(?:purple|violet|fuchsia|indigo)-\d{2,3}\b")
_IMG = re.compile(r"<img\b[^<>]{0,3000}>")
_ALT = re.compile(r"\balt\s*=\s*([\"'])(.*?)\1", re.DOTALL)
_HEADING = re.compile(r"<h([1-6])\b")
_LINK = re.compile(r"<a\s[^<>]{0,2000}?href=")
_SVG = re.compile(r"<svg\b")
# Reduction
_SCRIPT_BODY = re.compile(r"(<script\b[^<>]{0,2000}>).*?(</script\s*>)", re.IGNORECASE | re.DOTALL)
_SVG_BODY = re.compile(r"(<svg\b[^<>]{0,2000}>).*?(</svg\s*>)", re.IGNORECASE | re.DOTALL)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_DATA_URI = re.compile(r"data:[\w/+.-]{1,60};base64,[A-Za-z0-9+/=]{100,}")


def reduce(html: str) -> str:
    """Blank what is neither visible copy nor page CSS: script bodies, SVG internals, comments, base64 blobs."""
    html = _SCRIPT_BODY.sub(r"\1\2", html)
    html = _SVG_BODY.sub(r"\1\2", html)
    html = _COMMENT.sub("", html)
    return _DATA_URI.sub("data:", html)


def _per100(n: int, words: int) -> float:
    return 100.0 * n / max(words, 1)


def _syllables(word: str) -> int:
    return max(1, len(_VOWELS.findall(word.rstrip("e"))))


def _fonts(low_html: str) -> list[str]:
    """First non-generic family of each font-family declaration."""
    out = []
    for decl in _FONT_DECL.findall(low_html.replace("&quot;", '"')):
        for fam in decl.split(","):
            m = _FAMILY.match(fam)
            name = m.group(1).split("!")[0].strip() if m else ""
            if name and name not in _GENERIC_FONTS and not name.startswith("var(") and not name.startswith("__"):
                out.append(name)
                break
    return out


def _text_features(text: str) -> dict[str, float]:
    text = text[:MAX_TEXT_CHARS]
    low_text = text.lower()
    words = _WORD.findall(low_text)
    nw = len(words)
    lens = [n for n in (len(_WORD.findall(x)) for x in _SENT_SPLIT.split(text)) if n >= 3] or [0]
    mean = sum(lens) / len(lens)
    std = math.sqrt(sum((x - mean) ** 2 for x in lens) / len(lens))
    sample = words[:FLESCH_WORDS]
    syl = sum(_syllables(w) for w in sample)
    flesch = 206.835 - 1.015 * mean - 84.6 * (syl / len(sample)) if nw else 0.0
    tri = list(zip(words, words[1:], words[2:]))
    return {
        "log_words": math.log1p(nw),
        "sent_len_mean": mean,
        "sent_len_std": std,
        "flesch": max(-50.0, min(120.0, flesch)),
        "buzz_per100w": _per100(len(_BUZZ_RE.findall(low_text)), nw),
        "ai_phrase_per100w": _per100(len(_AI_RE.findall(low_text)), nw),
        "superlative_per100w": _per100(len(_SUPERLATIVE.findall(low_text)), nw),
        "generic_cta_per100w": _per100(len(_GENERIC_CTA.findall(low_text)), nw),
        "template_phrase_per100w": _per100(len(_TEMPLATE_PHRASE.findall(low_text)), nw),
        "exclaim_per100w": _per100(len(_EXCLAIM.findall(text)), nw),
        "emoji_per100w": _per100(len(_EMOJI_RE.findall(text)), nw),
        "emdash_per100w": _per100(text.count("—"), nw),
        "unique_trigram_ratio": len(set(tri)) / len(tri) if tri else 1.0,
        "type_token_ratio_500": len(set(words[:500])) / max(min(nw, 500), 1),
    }


def _markup_features(html: str, text: str, nw: int) -> dict[str, float]:
    low = html.lower()  # inline <style> blocks and style="" attributes are inside the HTML itself
    fonts = _fonts(low)
    top = Counter(fonts).most_common(1)
    imgs = _IMG.findall(low)
    with_alt = sum(1 for t in imgs if (m := _ALT.search(t)) and m.group(2).strip())
    levels = [int(x) for x in _HEADING.findall(low)]
    skipped = sum(1 for a, b in zip(levels, levels[1:]) if b > a + 1)
    head = low[:20000]
    return {
        "distinct_fonts": float(len(set(fonts))),
        "primary_font_overused": 1.0 if top and top[0][0] in OVERUSED_FONTS else 0.0,
        "violet_gradient": 1.0 if (_GRADIENT_RE.search(low) or _TW_VIOLET.search(low)) else 0.0,
        "log_distinct_colors": math.log1p(len({c.replace(" ", "") for c in _COLOR.findall(low)})),
        "text_markup_ratio": len(" ".join(text.split())) / max(len(html), 1),
        "h1_count": float(min(levels.count(1), 5)),
        "log_headings": math.log1p(len(levels)),
        "heading_skips": float(min(skipped, 10)),
        "log_images": math.log1p(len(imgs)),
        "alt_coverage": with_alt / len(imgs) if imgs else 1.0,
        "log_svgs": math.log1p(len(_SVG.findall(low))),
        "links_per100w": _per100(len(_LINK.findall(low)), nw),
        "has_meta_description": 1.0 if re.search(r"<meta[^>]{0,300}name=[\"']description", head) else 0.0,
        "has_og_image": 1.0 if re.search(r"<meta[^>]{0,300}property=[\"']og:image", head) else 0.0,
        "has_lang": 1.0 if re.search(r"<html[^>]{0,500}\blang=", head) else 0.0,
    }


def extract(html: str) -> dict[str, float]:
    """All features for one page. Same input -> same output, always."""
    html = reduce(html or "")
    text = _visible_text(html)
    hits = detect_markers(html) if text.strip() else {}
    feats: dict[str, float] = {"n_markers": float(len(hits))}
    feats.update({f"m:{m}": 1.0 if m in hits else 0.0 for m in MARKER_IDS})
    tf = _text_features(text)
    feats.update(tf)
    feats.update(_markup_features(html, text, round(math.expm1(tf["log_words"]))))
    return feats


def word_count(html: str) -> int:
    return len(_WORD.findall(_visible_text(reduce(html or ""))[:MAX_TEXT_CHARS]))
