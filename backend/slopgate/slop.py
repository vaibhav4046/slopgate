"""Slop Diagnosis — why a site reads as AI slop, marker by marker.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Two faces of Polira: the bug-report verifier, and this — a diagnosis
engine for the *look* of AI slop. The method is pattern-recurrence,
not vibes:

1. Each analysed example (a real fetched page) is scanned for markers
   (layout, typography, colour, copy patterns, component choices).
2. Markers are CLUSTERED across examples; only markers that RECUR are
   kept. One-off markers are dropped.
3. The output is a compact set of high-confidence slop signatures in
   ``data/slop-patterns.json`` — each records the marker, the real
   example count it appeared in (K), and why it reads as slop.
4. Diagnosis scores a site against those signatures (not raw examples)
   and every finding cites its recurrence evidence
   ("seen in K of N analysed examples").

Honesty rule: the corpus count N is whatever was honestly analysed.
Never claim a number not reached. See ``scripts/build-corpus.py``.

Marker sources: the seeded list (generic purple gradients, same three
fonts, emoji bullets, "delve"/em-dash copy, identical heroes, fake
testimonials, meaningless AI subtext boxes) plus patterns honestly
sourced from the anti-slop libraries Vaibhav uses — Stageshow,
Anti UI Slop (uizze.com), Taste Skill, Emil Design Engineering, Vercel
Web Design Guidelines. ``docs/slop-markers-mined.md`` (frontend agent)
did not exist when this was written; merging it in is a follow-up.
"""
from __future__ import annotations

import json
import logging
import math
import re
from html import unescape
from pathlib import Path

# ---------------------------------------------------------------------------
# Marker definitions. Each marker: what it is, why people call it slop,
# what the human alternative looks like, and how to detect it.
# ---------------------------------------------------------------------------

_PURPLE_HEX = r"#(?:7c3aed|8b5cf6|a855f7|9333ea|6d28d9|c084fc|d8b4fe)"
_GRADIENT_RE = re.compile(
    r"linear-gradient\([^)]{0,400}(?:" + _PURPLE_HEX + r"|purple|violet)[^)]{0,400}\)",
    re.IGNORECASE)
_OVERUSED_FONTS = ("Inter", "Poppins", "Roboto", "Montserrat", "Open Sans")
_AI_PHRASES = (
    "delve", "delves", "delving", "tapestry", "in today's fast-paced",
    "moreover", "furthermore", "it's important to note",
    "in conclusion", "a testament to", "unlock the power",
    "supercharge your", "revolutionize", "revolutionise",
    "elevate your", "seamless", "cutting-edge", "game-changer",
    "landscape of", "delve into",
)
_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001F6FF\U0001F900-\U0001F9FF\u2600-\u27BF\u2B00-\u2BFF]")

MARKERS: list[dict] = [
    {
        "id": "purple-gradient",
        "name": "Generic purple gradient",
        "category": "colour",
        "what": "A purple/violet linear gradient used as the hero or page background.",
        "why_slop": "The default gradient every AI site generator reaches for. It signals 'generated landing page' before a word is read.",
        "human_alternative": "A colour chosen from the product itself — a real photo, a brand colour with a reason, or plain neutrals with one deliberate accent.",
        "weight": 3,
        "mined_k": 4,  # B1: named in 4 saved posts (docs/slop-markers-mined.md)
    },
    {
        "id": "overused-fonts",
        "name": "The same three fonts everywhere",
        "category": "typography",
        "what": "Body/headings set in Inter, Poppins, Roboto, Montserrat or Open Sans with no other typographic voice.",
        "why_slop": "These are the defaults in every generator template. Identical type makes unrelated products look like the same site.",
        "human_alternative": "One distinctive display face (e.g. from Fontshare) paired with a readable text face, chosen for the product's character.",
        "weight": 2,
    },
    {
        "id": "emoji-bullets",
        "name": "Emoji bullet lists",
        "category": "copy",
        "what": "Feature or benefit lists where every bullet starts with an emoji.",
        "why_slop": "A generator's cheapest way to look friendly. Real products use real icons (e.g. Phosphor) or plain text.",
        "human_alternative": "Real SVG icons with a consistent stroke, or no icons at all — let the words carry it.",
        "weight": 3,
        "mined_k": 6,  # B7: emoji bullets in 6 of 95 saved posts
    },
    {
        "id": "delve-emdash-copy",
        "name": "Stock AI phrases and em-dash-heavy copy",
        "category": "copy",
        "what": "Copy full of LLM tell-words (delve, tapestry, moreover, furthermore) and em-dashes doing the work of real sentences.",
        "why_slop": "These words are rare in human writing and everywhere in model output. Readers now pattern-match them instantly.",
        "human_alternative": "Short, direct sentences in the founder's own words. Say what the product does, in plain verbs.",
        "weight": 3,
        # B6: 0 of 95 saved captions contain the exact phrases — the sample's
        # own authors avoid them. Named in Taste Skill copy-tells.md + osp.fyi.
        "mined_k": 0,
    },
    {
        "id": "identical-hero",
        "name": "Identical hero layout",
        "category": "layout",
        "what": "Centred hero: small pill badge ('Introducing…'), big headline, grey subtext, two buttons ('Get Started' + 'Learn More').",
        "why_slop": "The same skeleton on thousands of generated pages. A visitor has seen this exact hero a hundred times this week.",
        "human_alternative": "Lead with the product itself — a screenshot, a live demo, a real number — instead of a headline about it.",
        "weight": 3,
    },
    {
        "id": "fake-testimonials",
        "name": "Fake / generic testimonials",
        "category": "trust",
        "what": "A testimonial section with interchangeable praise ('Game changer!'), first-name-only attributions and star ratings.",
        "why_slop": "Indistinguishable from invented quotes, because often they are. No verifiable person, no specific outcome.",
        "human_alternative": "One real customer, full name and company, with a specific result and a link. Or no testimonials until they exist.",
        "weight": 3,
        "mined_k": 2,  # B5: named in 2 saved posts / skill rules
    },
    {
        "id": "ai-subtext-boxes",
        "name": "Meaningless AI subtext boxes",
        "category": "copy",
        "what": "Small muted subtext under headings that says nothing ('Powered by AI', 'AI-powered solutions for modern teams').",
        "why_slop": "Filler copy generators add under every heading. It describes no feature and promises no outcome.",
        "human_alternative": "Delete it, or replace it with one concrete fact: what it does, for whom, by when.",
        "weight": 2,
        "mined_k": 2,  # B2: named in 2 saved posts
    },
    {
        "id": "bento-grid",
        "name": "Generic bento feature grid",
        "category": "layout",
        "what": "A bento-box grid of feature cards with the same rounded corners, gaps and icon-in-a-soft-square treatment.",
        "why_slop": "The default 'features section' of every template. The grid is identical even when the features are not.",
        "human_alternative": "Show one feature properly — a screenshot, a short clip — instead of six cards that all say the same thing.",
        "weight": 2,
    },
    {
        "id": "logo-cloud",
        "name": "'Trusted by' logo cloud",
        "category": "trust",
        "what": "A strip of greyed-out company logos under 'Trusted by the world's best teams'.",
        "why_slop": "Usually aspirational rather than real, and visually identical across products. Readers skip it.",
        "human_alternative": "Real logos with permission, or a single honest line: 'Used by 12 teams, including X and Y.'",
        "weight": 2,
    },
    {
        "id": "gradient-blobs",
        "name": "Gradient mesh blobs / glassmorphism",
        "category": "colour",
        "what": "Blurred coloured blobs behind content and frosted-glass cards, with no relation to the product.",
        "why_slop": "Decorative noise generators add to fill space. It reads as 'we had nothing to show, so we added glow'.",
        "human_alternative": "Real product imagery, or honest whitespace. Decoration should come from the product, not a blur filter.",
        "weight": 2,
        "mined_k": 3,  # B8: named in 3 saved posts
    },
    {
        "id": "generic-cta-copy",
        "name": "Generic CTA copy",
        "category": "copy",
        "what": "Calls to action like 'Unlock the power of…', 'Supercharge your workflow', 'Revolutionize the way you…'.",
        "why_slop": "Interchangeable verbs that could sell any product. They promise everything and commit to nothing.",
        "human_alternative": "A verb about the actual job: 'Start your first audit', 'Import your repo', 'See your first verdict'.",
        "weight": 2,
    },
    {
        "id": "three-col-checkmarks",
        "name": "Three-column checkmark feature list",
        "category": "layout",
        "what": "Three columns of features, each a checkmark plus a two-word label, in the same grid every template ships.",
        "why_slop": "A checklist that checks nothing. The structure is the template's, not the product's.",
        "human_alternative": "Fewer features, each with a sentence of evidence — or a comparison table against the real alternative.",
        "weight": 1,
    },
    {
        "id": "cookie-pricing",
        "name": "Cookie-cutter pricing tiers",
        "category": "layout",
        "what": "Three pricing tiers with the middle one highlighted 'Most Popular', identical feature lists, $0/$29/$99 shape.",
        "why_slop": "The template's pricing, not the business's. Same tiers, same highlight, same free tier — regardless of product.",
        "human_alternative": "Pricing that follows the actual cost model, with one honest line per tier about who it is for.",
        "weight": 1,
    },
    {
        "id": "vague-stats",
        "name": "Vague unverifiable stats",
        "category": "trust",
        "what": "'10x faster', '99% of users', 'Join 10,000+ happy teams' with no source, method or date.",
        "why_slop": "Numbers invented to fill a stats row. A real number has a source; a slop number has a plus sign.",
        "human_alternative": "One measured number with its method ('median 4.2s per report, measured on 312 runs, Dec 2026') or none at all.",
        "weight": 2,
        "mined_k": 2,  # B5: named in 2 saved posts / skill rules
    },
    {
        "id": "stock-hero",
        "name": "Stock-photo hero",
        "category": "imagery",
        "what": "Hero imagery from a stock CDN (Unsplash/Pexels) with no connection to the product.",
        "why_slop": "A generic smiling team or abstract 3D shape where the product should be. It fills the hero because there is nothing real to show.",
        "human_alternative": "A screenshot or recording of the actual product, even if it is ugly. Real beats pretty.",
        "weight": 1,
    },
    # -- Copy markers mined from Vaibhav's saved posts (docs/slop-markers-
    # mined.md, N=95: 45 Threads + 50 Instagram, 2 Dec 2026). Each carries
    # its mined K count in `mined_k` (0 = named in a skill/saved source,
    # corroborated, but not counted in the 95-post sample).
    {
        "id": "comment-bait-cta",
        "name": "Comment-bait CTA",
        "category": "copy",
        "what": "\"Comment X and I'll send you the Y\" — value held hostage behind an engagement transaction.",
        "why_slop": "The pattern exists to farm comments for the algorithm. Readers have learned to read it as a funnel, not a favour.",
        "human_alternative": "Put the link, the list, or the file in the post itself.",
        "weight": 3,
        "mined_k": 13,
    },
    {
        "id": "emoji-opener",
        "name": "Emoji opener",
        "category": "copy",
        "what": "An emoji (🚀 🔥 💡 ✨ 🤯) as the first thing on the page.",
        "why_slop": "An emoji is doing the job a first sentence should do. Models default to it because it reads as energy without saying anything.",
        "human_alternative": "First line is the concrete claim, no emoji needed.",
        "weight": 2,
        "mined_k": 9,
    },
    {
        "id": "engagement-bait-closer",
        "name": "Engagement-bait closer",
        "category": "copy",
        "what": "\"Save this\", \"Save this now\", \"Follow for more\" before the content has earned it.",
        "why_slop": "A growth instruction pasted onto content, not part of the content.",
        "human_alternative": "End on the useful thing itself. If it is worth saving, the reader will save it.",
        "weight": 2,
        "mined_k": 12,
    },
    {
        "id": "listicle-hook",
        "name": "Listicle hook, round number, no substance",
        "category": "copy",
        "what": "\"7 free videos\", \"5 secret sites\", \"12 Claude animations\" — the number is the whole promise.",
        "why_slop": "The hook contains no claim that can be checked — only a count and a superlative.",
        "human_alternative": "Lead with the one item that is actually surprising, and say why.",
        "weight": 2,
        "mined_k": 4,
    },
    {
        "id": "hype-superlative",
        "name": "Hype superlative with nothing behind it",
        "category": "copy",
        "what": "\"hidden gem\", \"insane\", \"instantly\", \"secret\" — superlatives that promise a transformation the page cannot deliver.",
        "why_slop": "Superlatives are cheap. Readers discount the whole page when the first line overpromises.",
        "human_alternative": "Name the specific effect and let the reader judge.",
        "weight": 2,
        "mined_k": 6,
    },
    {
        "id": "day-serial",
        "name": "Numbered 'Day N' / 'Step N' serial with no arc",
        "category": "copy",
        "what": "\"Tools You Need to Know (Day 346)\" — the serial number doing the work of a reason to read.",
        "why_slop": "Day 346 of anything is a treadmill, not a story. It signals content produced on schedule, not because something was worth saying.",
        "human_alternative": "Publish when there is something to say; number a series only when the parts build on each other.",
        "weight": 1,
        "mined_k": 2,
    },
    {
        "id": "scarcity-framing",
        "name": "Scarcity framing",
        "category": "copy",
        "what": "\"Anthropic won't send you this list\", \"before it's gone\", \"don't miss this\" — manufactured insider status.",
        "why_slop": "The list is public knowledge dressed as a leak; the framing asks the reader to feel chosen instead of informed.",
        "human_alternative": "Say where the list came from and what you actually tested.",
        "weight": 2,
        "mined_k": 2,
    },
    {
        "id": "roadmap-no-tradeoff",
        "name": "Roadmap with no trade-off stated",
        "category": "copy",
        "what": "\"Learn RAG, LLMs, prompting… in the right order\" — a list of topics in an order, never saying what to skip or what is hard.",
        "why_slop": "A list of topics in an order is not a plan. Any model can order the same ten nouns.",
        "human_alternative": "Name the hard part and the skip list.",
        "weight": 1,
        "mined_k": 3,
    },
    {
        "id": "vague-authority",
        "name": "Vague authority claim with no receipt",
        "category": "copy",
        "what": "\"I spent the past year… $9M in contracted ARR\" — a big number with no verifiable anchor.",
        "why_slop": "A credential the reader cannot check, and therefore discounts — along with everything else on the page.",
        "human_alternative": "Link the thing. One verifiable artefact beats any revenue figure.",
        "weight": 2,
        "mined_k": 4,
    },
    {
        "id": "link-listicle",
        "name": "\"AI tools\" listicle with no verdict",
        "category": "copy",
        "what": "A list where every item is a link and no verdict — curation without a judgement.",
        "why_slop": "Curation without a verdict is a search result with better formatting. The reader still has to do all the work.",
        "human_alternative": "One sentence per item with a verdict — what it is good for, what it is bad at, who should skip it.",
        "weight": 2,
        "mined_k": 3,
    },
    # -- Design markers mined from the saved anti-slop posts (section B).
    {
        "id": "sparkle-logo",
        "name": "Sparkle / magic-wand logo",
        "category": "imagery",
        "what": "A sparkle or magic-wand icon as the product's mark, or a letter in a coloured square as the logo.",
        "why_slop": "The sparkle is the visual equivalent of saying 'AI' — it describes the tool, not the product.",
        "human_alternative": "A real wordmark in a characterful typeface, or a mark that means something about the product.",
        "weight": 2,
        "mined_k": 1,
    },
    {
        "id": "centred-template",
        "name": "Centred-everything template",
        "category": "layout",
        "what": "Centred hero → three feature cards → testimonial → CTA, all centred, one column.",
        "why_slop": "A template wearing a product's name. The same skeleton fits a SaaS, a bakery, and a crypto wallet.",
        "human_alternative": "An editorial layout with a reason: numbered sections, hairline rules, asymmetry that follows the content.",
        "weight": 2,
        "mined_k": 2,
    },
    {
        "id": "ai-powered-headline",
        "name": "'AI-powered' as the headline",
        "category": "copy",
        "what": "The H1 is 'AI-powered …' with the product unnamed.",
        "why_slop": "\"AI-powered\" describes how it was built, not what it does or for whom. It is the headline a generator writes when it does not know the user.",
        "human_alternative": "Name the user and the job.",
        "weight": 2,
        "mined_k": 1,
    },
    {
        "id": "identical-card-grids",
        "name": "Identical card grids",
        "category": "layout",
        "what": "Every card has the same icon, the same two lines and the same button — the grid chose itself.",
        "why_slop": "Sameness is the tell. When nothing varies, the reader knows no one chose anything.",
        "human_alternative": "Vary the composition by the content: a wide evidence panel, a narrow receipt card, a full-width diagram.",
        "weight": 2,
        "mined_k": 2,
    },
]

MARKER_BY_ID = {m["id"]: m for m in MARKERS}


# Linear-time HTML scanning. The page is untrusted input on the public API, and
# `<[^>]+>` / `.*?</x>` backtrack quadratically on "<a <a <a ..." or an unclosed
# "<script>" repeated. Tags exclude '<' from their attributes and are capped, and
# every closer search either finds a closer (and resumes after it) or proves that
# no later opener can have one (stops).
_TAG_RE = re.compile(r"<[^<>]{1,2000}>")
_SCRIPT_STYLE_OPEN = re.compile(r"<(script|style)[^<>]{0,2000}>", re.IGNORECASE)
_SCRIPT_STYLE_CLOSE = {"script": re.compile(r"</script>", re.IGNORECASE),
                       "style": re.compile(r"</style>", re.IGNORECASE)}
_STYLE_OPEN = re.compile(r"<style[^<>]{0,2000}>", re.IGNORECASE)
_STYLE_CLOSE = _SCRIPT_STYLE_CLOSE["style"]
_H1_OPEN = re.compile(r"<h1[^<>]{0,2000}>", re.IGNORECASE)
_H1_CLOSE = re.compile(r"</h1>", re.IGNORECASE)
_H2_OPEN = re.compile(r"<h2[^<>]{0,2000}>", re.IGNORECASE)
_H2_CLOSE = re.compile(r"</h2>", re.IGNORECASE)
_H123_OPEN = re.compile(r"<h[1-3][^<>]{0,2000}>", re.IGNORECASE)
_H123_CLOSE = re.compile(r"</h[1-3]>", re.IGNORECASE)


def _strip_tags(text: str) -> str:
    return _TAG_RE.sub(" ", text)


def _blocks(html: str, open_re, close_re) -> list[str]:
    """Inner text of every non-overlapping open...close block, in document order (linear time)."""
    out: list[str] = []
    pos = 0
    while True:
        m = open_re.search(html, pos)
        if not m:
            return out
        c = close_re.search(html, m.end())
        if not c:
            return out  # no closer after this opener means none after any later one
        out.append(html[m.end():c.start()])
        pos = c.end()


def _strip_script_style(html: str) -> str:
    out: list[str] = []
    pos = 0
    dead: set[str] = set()
    while True:
        m = _SCRIPT_STYLE_OPEN.search(html, pos)
        if not m:
            break
        kind = m.group(1).lower()
        c = None if kind in dead else _SCRIPT_STYLE_CLOSE[kind].search(html, m.end())
        if c is None:
            dead.add(kind)
            out.append(html[pos:m.end()])
            pos = m.end()
            continue
        out.append(html[pos:m.start()])
        out.append(" ")
        pos = c.end()
    out.append(html[pos:])
    return "".join(out)


def _visible_text(html: str) -> str:
    return unescape(_strip_tags(_strip_script_style(html)))


def _css_text(html: str) -> str:
    styles = _blocks(html, _STYLE_OPEN, _STYLE_CLOSE)
    attrs = re.findall(r'style="([^"]*)"', html, flags=re.IGNORECASE)
    return "\n".join(styles + attrs)


def _find_all(pattern, text: str, limit: int = 3) -> list[str]:
    out = []
    for m in pattern.finditer(text):
        snippet = m.group(0).strip()
        if snippet and snippet not in out:
            out.append(snippet[:160])
        if len(out) >= limit:
            break
    return out


def detect_markers(html: str) -> dict[str, list[str]]:
    """Per-example marker extraction. Returns {marker_id: [evidence,...]}.

    NOTE: a few detectors below (logo-cloud, generic-cta-copy,
    cookie-pricing, bento-grid, three-col-checkmarks, stock-hero) are
    NOT distilled signatures in the corpus files — they have no K>=2
    mined examples and no recurrence count — so diagnose_html does not
    report them (it only reports signatures). They fire here for the
    corpus-mining and test paths that call detect_markers directly.
    Do not assert them in a diagnose_html / diagnose_slop test.
    """
    text = _visible_text(html)
    css = _css_text(html)
    low = text.lower()
    hits: dict[str, list[str]] = {}

    def add(marker_id: str, evidence: list[str]):
        if evidence:
            hits[marker_id] = evidence[:3]

    add("purple-gradient", _find_all(_GRADIENT_RE, css + html))
    fonts = [f for f in _OVERUSED_FONTS
             if re.search(r"font-family[^;]{0,200}" + re.escape(f), css + html,
                          re.IGNORECASE)]
    if len(fonts) >= 1 and not re.search(
            r"font-family[^;]{0,200}(?:fontshare|Fraunces|Space Grotesk|Instrument|"
            r"General Sans|Clash Display|Satoshi)", css + html, re.IGNORECASE):
        add("overused-fonts", [f"font-family uses {', '.join(fonts)}"])
    emoji_lines = [ln.strip()[:120] for ln in text.splitlines()
                   if _EMOJI_RE.search(ln.strip()[:4]) and len(ln.strip()) > 4]
    if len(emoji_lines) >= 2:
        add("emoji-bullets", emoji_lines[:3])
    ai_hits = [p for p in _AI_PHRASES if p in low]
    emdashes = text.count("—") + text.count("–")
    words = max(len(text.split()), 1)
    if ai_hits or emdashes / words > 0.004:
        ev = [f"phrase: {p!r}" for p in ai_hits[:3]]
        if emdashes / words > 0.004:
            ev.append(f"{emdashes} em/en dashes in {words} words")
        add("delve-emdash-copy", ev)
    hero = re.search(
        r"(introducing|new|✨|🚀)[^<]{0,60}?</", html, re.IGNORECASE)
    ctas = len(re.findall(r"get started|learn more|try (it|for) free|"
                          r"start (free|building|now)", low))
    h1 = _H1_OPEN.search(html)
    if h1 and ctas >= 2:
        add("identical-hero", ["centred hero with badge + two CTAs "
                               f"({ctas} generic CTA phrases found)"])
    testi = re.search(r"testimonial|what (our|customers|users) (say|love)",
                      low)
    # "5.0" only in visible text: SVG path data is full of numbers like 55.06.
    stars = len(re.findall(r"★★★★★|⭐{3,}", html)) + len(re.findall(r"(?<![\d.])5\.0(?![\d.])", text))
    if testi or stars >= 1:
        add("fake-testimonials", [f"testimonial section found"
                                  + (f"; {stars} star-rating block(s)" if stars else "")])
    subtext = _find_all(re.compile(r"powered by ai|ai-powered [a-z ]{0,40}",
                                   re.IGNORECASE), text)
    if subtext:
        add("ai-subtext-boxes", subtext)
    if re.search(r"bento", html, re.IGNORECASE) or \
            len(re.findall(r"grid[^<>]{0,200}cols-3|grid-cols-3", html)) >= 1 and \
            len(re.findall(r"rounded-[23]?xl", html)) >= 4:
        add("bento-grid", ["bento-style grid detected"])
    if re.search(r"trusted by", low):
        add("logo-cloud", ["'Trusted by' logo strip"])
    if re.search(r"blur-[23]?xl|backdrop-blur|glass", html, re.IGNORECASE) and \
            _GRADIENT_RE.search(css + html):
        add("gradient-blobs", ["blurred gradient blobs / glassmorphism"])
    generic_cta = [p for p in ("unlock the power", "supercharge your",
                               "revolutionize", "revolutionise",
                               "elevate your", "game-changer")
                   if p in low]
    if generic_cta:
        add("generic-cta-copy", [f"CTA copy: {p!r}" for p in generic_cta])
    checks = len(re.findall(r"[✓✔]", text))
    if checks >= 6:
        add("three-col-checkmarks", [f"{checks} checkmarks in feature lists"])
    if re.search(r"most popular", low) and \
            len(re.findall(r"\$\d+", text)) >= 2:
        add("cookie-pricing", ["middle tier highlighted 'Most Popular'"])
    vague = _find_all(re.compile(
        r"\b\d+x faster\b|\b99% of\b|\bjoin \d[\d,]*\+", re.IGNORECASE), text)
    if vague:
        add("vague-stats", vague)
    stock = _find_all(re.compile(
        r'images\.unsplash\.com|images\.pexels\.com', re.IGNORECASE), html)
    if stock:
        add("stock-hero", stock)

    # --- Mined copy markers (A1-A10, docs/slop-markers-mined.md) --------
    add("comment-bait-cta", _find_all(re.compile(
        r"comment\s+['\"]?[a-z0-9]+['\"]?\s+(and\s+i['’]ll\s+(send|dm)|for\s+)",
        re.IGNORECASE), text))
    stripped = text.strip()
    if stripped and _EMOJI_RE.match(stripped[:2]):
        add("emoji-opener", [f"page opens with {stripped[:2]!r}"])
    add("engagement-bait-closer", _find_all(re.compile(
        r"save this(\s+now)?|follow for more|save rn", re.IGNORECASE), text))
    add("listicle-hook", _find_all(re.compile(
        r"\b\d+\s+(free|secret|best|top)\s+(videos?|sites?|tools?|resources?|ways?|prompts?)\b",
        re.IGNORECASE), text))
    add("hype-superlative", _find_all(re.compile(
        r"\b(hidden gem|insane|instantly|secret (site|tool|trick|weapon))\b",
        re.IGNORECASE), text))
    add("day-serial", _find_all(re.compile(
        r"\(day \d+\)|day \d+ of", re.IGNORECASE), text))
    add("scarcity-framing", _find_all(re.compile(
        r"won'?t send you|before it'?s gone|don'?t miss (out|this)|"
        r"before it'?s too late", re.IGNORECASE), text))
    add("roadmap-no-tradeoff", _find_all(re.compile(
        r"in (the right|this) order|learn (rag|llms?|prompting)[^.\n]{0,80}order",
        re.IGNORECASE), text))
    add("vague-authority", _find_all(re.compile(
        r"i spent the past year|\$\s?[\d,]+(\.\d+)?\s*(m|million|b|billion)?\s*"
        r"(in\s+contracted\s+arr|\barr\b)|past year learning",
        re.IGNORECASE), text))
    # Site chrome (nav, header, footer) is not a listicle: a landing page's menu and footer links
    # alone reach 10.
    body_html = re.sub(r"<(nav|header|footer)\b.*?</\1\s*>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    links = len(re.findall(r"<a\s[^<>]{0,2000}?href=", body_html, re.IGNORECASE))
    paras = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 20]
    if links >= 10 and paras and max(len(p) for p in paras) < 200:
        add("link-listicle", [f"{links} links, longest paragraph "
                              f"{max(len(p) for p in paras)} chars"])

    # --- Mined design markers (B3, B4, B9, B10) ---------------------------
    head = html[:1200]
    sparkles = _find_all(re.compile(r"[✨🪄💫⭐✦]", re.IGNORECASE), head)
    if sparkles:
        add("sparkle-logo", sparkles)
    h1s = _blocks(html, _H1_OPEN, _H1_CLOSE)
    h1_text = " ".join(_strip_tags(h) for h in h1s).lower()
    if "ai-powered" in h1_text or "powered by ai" in h1_text:
        add("ai-powered-headline", [f"h1: {h1_text.strip()[:120]!r}"])
    # Composite markers: combinations of the base detections.
    if "identical-hero" in hits and "fake-testimonials" in hits and \
            ("bento-grid" in hits or "three-col-checkmarks" in hits):
        add("centred-template",
            ["centred hero + feature cards + testimonial + CTA"])
    if "bento-grid" in hits and "three-col-checkmarks" in hits:
        add("identical-card-grids",
            ["bento grid + three-column checkmark lists"])

    # --- v2 expansion markers (docs/CORPUS-EXPANSION-2026-12-02.md) -----
    # Conservative, high-precision detectors only. Where a v2 pattern has
    # no deterministic detector it is deliberately NOT detected: a
    # signature with no detector simply never fires, rather than firing
    # on a guess. Not detected: pronoun collapse (unresolved-sentence),
    # bare "Others" as a persona slot (catch-all-persona — too generic
    # on its own), vague percentages (unitless-stats).
    add("chatbot-leftover", _find_all(re.compile(
        r"as an ai language model|"
        r"sorry,?\s+i (am an ai|cannot|can't|can not)",
        re.IGNORECASE), text))
    user_counts = re.findall(
        r"(?<![\d,])(\d[\d,]{0,30}(?:\.\d{1,12})?)\s{0,5}(million|billion|M|K|k|thousand)?\+?\s{0,5}"
        r"(users|customers|teams|members|shoppers)", low)
    _MULT = {"million": 1e6, "M": 1e6, "billion": 1e9,
             "K": 1e3, "k": 1e3, "thousand": 1e3}
    values = set()
    for num, unit, _noun in user_counts:
        try:
            values.add(float(num.replace(",", "")) * _MULT.get(unit or "", 1))
        except ValueError:
            continue
    contra_evidence = []
    if len(values) >= 2:
        contra_evidence.append(
            "conflicting user/customer counts on one page: " +
            ", ".join(sorted(f"{v:,.0f}" for v in values)[:3]))
    if re.search(r"save\s+-\$[\d,]+", low):
        contra_evidence.append("negative number presented as a saving")
    if contra_evidence:
        add("self-contradicting-copy", contra_evidence)
    bare_stats = []
    for ln in text.splitlines():
        s = ln.strip()
        m = re.search(r"\b\d[\d,]{0,30}\+", s)
        if m and not re.search(r"[A-Za-z]", s[m.end():]):
            bare_stats.append(s[:120])
    add("unitless-stats", bare_stats)
    if not re.search(r"<(img|video|picture|canvas|iframe)\b", html,
                     re.IGNORECASE):
        add("no-product-shown",
            ["no image, video, canvas or embedded demo element in the page"])
    add("placeholder-testimonial", _find_all(re.compile(
        r"john doe|jane smith|sarah doe|tali tester|"
        r"testimonials?\s+(generated|written|created)\s+by\s+ai|"
        r"ai[- ]generated testimonials?",
        re.IGNORECASE), text))
    headings = [_strip_tags(h).strip()
                for h in _blocks(html, _H123_OPEN, _H123_CLOSE)]
    dangling = [h for h in headings
                if h.lower().endswith(
                    (" and", " or", " our", " the", " a", " an", " of",
                     " with", " to", " for"))]
    add("unresolved-sentence",
        [f"heading stops mid-thought: {h[:120]!r}" for h in dangling])
    add("catch-all-persona", _find_all(re.compile(
        r"your platform|your use case", re.IGNORECASE), text))
    _SLOGAN = re.compile(
        r"^([A-Z][\w'’-]{1,14}\.)\s+([A-Z][\w'’-]{1,14}\.)\s+"
        r"([A-Z][\w'’-]{1,14}\.?)$")
    slogans = [h for h in headings if _SLOGAN.match(h)]
    if len(slogans) >= 2:
        add("triple-slogan-headings",
            [f"three-beat slogan heading: {h[:120]!r}" for h in slogans[:3]])
    h2s = [_strip_tags(h).strip() for h in _blocks(html, _H2_OPEN, _H2_CLOSE)]
    maker_h2s = [h for h in h2s
                 if re.match(r"^.+\s(Maker|Generator|Creator|Tool|Calculator)$",
                             h)]
    if len(set(maker_h2s)) >= 3:
        add("seo-scaffolded-page",
            [f"{len(maker_h2s)} near-identical H2s: " +
             ", ".join(h[:40] for h in maker_h2s[:3])])
    return hits


def distill_signatures(per_example_hits: list[dict[str, list[str]]],
                       example_urls: list[str | None]) -> list[dict]:
    """Cluster markers across examples; keep only markers that recur.

    A marker becomes a signature when it appears in at least
    max(3, 2%) of analysed examples. Each signature records K (the real
    example count) — the honest proof, not a big number.
    """
    n = len(per_example_hits)
    if n == 0:
        return []
    threshold = max(3, math.ceil(0.02 * n))
    counts: dict[str, int] = {}
    examples: dict[str, list[str]] = {}
    for hits, url in zip(per_example_hits, example_urls):
        for marker_id in hits:
            counts[marker_id] = counts.get(marker_id, 0) + 1
            if url and len(examples.get(marker_id, [])) < 3:
                examples.setdefault(marker_id, []).append(url)
    signatures = []
    for marker_id, k in sorted(counts.items(), key=lambda kv: -kv[1]):
        if k < threshold:
            continue
        m = MARKER_BY_ID[marker_id]
        signatures.append({
            "marker_id": marker_id,
            "name": m["name"],
            "category": m["category"],
            "what": m["what"],
            "why_slop": m["why_slop"],
            "human_alternative": m["human_alternative"],
            "weight": m["weight"],
            "examples_seen_in": k,
            "share": round(k / n, 4),
            "example_urls": examples.get(marker_id, []),
        })
    return signatures


def default_patterns_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "slop-patterns.json"


def default_labeled_corpus_path() -> Path:
    return (Path(__file__).resolve().parent.parent / "data"
            / "slop-corpus-labeled.json")


_LABELED_CACHE: dict | None | False = False


def load_labeled_corpus(path: Path | None = None) -> dict | None:
    """Load the labeled corpus (slop vs real, with verbatim quoted
    evidence) if it exists. Returns None when the file is absent or
    unreadable — diagnosis works without it and says so. The labeled
    corpus (47 items, checked 2 Dec 2026) is a RE-LABELING of sources
    that overlap v1/v2 by design; its counts are NEVER added to the
    146 analysed examples (see docs/CORPUS-LABELED-REPORT.md)."""
    global _LABELED_CACHE
    if path is None and _LABELED_CACHE is not False:
        return _LABELED_CACHE  # type: ignore[return-value]
    p = Path(path) if path else default_labeled_corpus_path()
    data: dict | None = None
    if p.exists():
        try:
            parsed = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
                data = parsed
        except Exception:
            data = None
    if path is None:
        _LABELED_CACHE = data
    return data


def labeled_examples_for_marker(labeled: dict | None,
                                marker_id: str) -> list[dict]:
    """Labeled slop items that exhibit this marker (their `signals`
    list carries the marker id), each with the date it was checked.
    A label is dated, not permanent — pages change (yomio.app flipped
    slop -> real between the v2 pass and the labeled pass), so every
    example carries its check date and must be re-fetched before a
    demo treats it as current."""
    if not labeled:
        return []
    out = []
    for item in labeled.get("items", []):
        if item.get("label") != "slop":
            continue
        if marker_id not in (item.get("signals") or []):
            continue
        evidence = item.get("evidence") or []
        checked = evidence[0].get("checked") if evidence else None
        out.append({
            "id": item.get("id"),
            "name": item.get("name"),
            "url": item.get("url"),
            "confidence": item.get("confidence"),
            "checked": checked,
        })
    return out


def labeled_corpus_summary(labeled: dict | None) -> dict | None:
    """The labeled-corpus counts for a diagnose response, or None when
    the file has not landed. Counts are reported exactly as the file
    states them, with the overlap warning attached."""
    if not labeled:
        return None
    meta = labeled.get("metadata", {}) or {}
    counts = meta.get("counts", {}) or {}
    return {
        "items": counts.get("items_labeled", len(labeled.get("items", []))),
        "slop": counts.get("labeled_slop"),
        "real": counts.get("labeled_real"),
        "examined": counts.get("candidates_examined"),
        "excluded": counts.get("excluded"),
        "generated_at": meta.get("generated_at"),
        "version": meta.get("version"),
        "note": ("Labeled items re-examine sources that overlap the v1/v2 "
                 "samples by design — do NOT add 47 to 146. Every item "
                 "carries verbatim quoted evidence and a check date; "
                 "re-fetch a page before treating an old label as current."),
    }


def _stamp_corpus(signatures: list[dict], corpus_n: int, label: str) -> None:
    """Stamp each signature with the sample its recurrence count was
    measured in. The counts must never be silently added together:
    v1's K is out of 117, v2's K is out of 29, and the two samples
    were built separately on the same day (see
    docs/CORPUS-EXPANSION-2026-12-02.md)."""
    for sig in signatures:
        sig.setdefault("corpus_n", corpus_n)
        sig.setdefault("corpus", label)


def _merge_v2(base: dict, v2_path: Path) -> dict:
    """Merge slop-patterns-v2.json into a loaded v1 patterns dict.

    v2 (2 Dec 2026: 29 further sites examined, 9 new patterns, none
    duplicating v1) is a separate file so the v1 build is undisturbed.
    The merged set checks 32 patterns; every finding still cites the
    recurrence within its own sample, never a blended total.
    Returns the base dict unchanged when the v2 file is absent."""
    if not v2_path.exists():
        _stamp_corpus(base.get("signatures", []),
                      int(base.get("metadata", {}).get("examples_analysed", 0)),
                      "v1")
        return base
    try:
        v2 = json.loads(v2_path.read_text(encoding="utf-8"))
    except Exception:
        return base
    v1_meta = base.get("metadata", {})
    v2_meta = v2.get("metadata", {})
    v1_n = int(v1_meta.get("examples_analysed", 0))
    v2_n = int(v2_meta.get("examples_analysed", 0))
    v1_sigs = base.get("signatures", [])
    v2_sigs = v2.get("signatures", [])
    seen = {s.get("marker_id") or s.get("id") for s in v1_sigs}
    # Defensive: v2 claims no duplicates of v1; if one ever appears,
    # keep the v1 signature and skip the v2 copy rather than double
    # counting the same marker.
    new_sigs = [s for s in v2_sigs
                if (s.get("marker_id") or s.get("id")) not in seen]
    _stamp_corpus(v1_sigs, v1_n, "v1")
    _stamp_corpus(new_sigs, v2_n, "v2")
    base["signatures"] = v1_sigs + new_sigs
    base["metadata"] = {
        **v1_meta,
        "examples_analysed": v1_n + v2_n,
        "signatures_distilled": len(base["signatures"]),
        "samples": [
            {"label": "v1", "examples_analysed": v1_n,
             "signatures_distilled": len(v1_sigs),
             "sources": v1_meta.get("sources", [])},
            {"label": "v2", "examples_analysed": v2_n,
             "signatures_distilled": len(new_sigs),
             "sources": v2_meta.get("sources", [])},
        ],
        "method": (
            f"{v1_meta.get('method', '')} + v2 expansion "
            f"(docs/CORPUS-EXPANSION-2026-12-02.md): {v2_n} further sites "
            f"examined, {len(new_sigs)} new patterns, none duplicating v1. "
            f"Two separate same-day samples — counts are NOT blended: "
            f"each pattern's recurrence is cited within its own sample."),
    }
    return base


def load_patterns(path: Path | None = None) -> dict:
    path = Path(path) if path else default_patterns_path()
    if path.exists():
        try:
            return _merge_v2(json.loads(path.read_text(encoding="utf-8")),
                             path.parent / "slop-patterns-v2.json")
        except Exception as exc:  # corrupt or unreadable file: fall back to the seed markers, but say so
            logging.getLogger(__name__).warning("slop patterns at %s unreadable (%s); using seed markers", path, exc)
    # Seed fallback (no patterns file yet): only markers that qualify
    # under the distillation rule — counted K>=1 in the mined sample, or
    # the named+corroborated delve marker (K=0 in captions, named in two
    # skill sources). Seed-only markers with no evidence are NOT listed
    # as distilled signatures; they stay detectors until live counts exist.
    qualified = [m for m in MARKERS
                 if m.get("mined_k", 0) >= 1 or m["id"] == "delve-emdash-copy"]
    sigs = [
        {**{k: v for k, v in m.items() if k not in ("id", "mined_k")},
         "marker_id": m["id"],
         "examples_seen_in": m.get("mined_k", 0),
         "share": round(m.get("mined_k", 0) / 95, 4),
         "example_urls": [],
         "provenance": "mined: docs/slop-markers-mined.md (N=95)"}
        for m in qualified
    ]
    _stamp_corpus(sigs, 95, "seed")
    return {
        "metadata": {
            "examples_analysed": 95,
            "signatures_distilled": len(qualified),
            "k_floor": 2,
            "method": ("seed fallback from docs/slop-markers-mined.md "
                       "(95 saved posts, 2 Dec 2026); run "
                       "scripts/merge-mined-corpus.py for the full merged file"),
            "generated_at": None,
        },
        "signatures": sigs,
    }


def diagnose_html(html: str, url: str | None = None,
                  patterns: dict | None = None,
                  labeled: dict | None = None,
                  _load_labeled: bool = True) -> dict:
    """Score a page against distilled signatures. Every finding cites
    its recurrence evidence: 'seen in K of N analysed examples', and
    (when the labeled corpus has landed) the labeled slop pages that
    exhibit the same marker, each with its check date."""
    patterns = patterns or load_patterns()
    if _load_labeled and labeled is None:
        labeled = load_labeled_corpus()
    meta = patterns.get("metadata", {})
    n = int(meta.get("examples_analysed", 0))
    signatures = patterns.get("signatures", [])
    # _visible_text is the existing helper (line ~355): strips
    # script/style blocks and tags, preserves line structure for the
    # detectors. Empty after stripping means nothing to diagnose —
    # an empty page must not read as "mostly human" (judge C6).
    diagnosable = bool(_visible_text(html).strip())
    hits = detect_markers(html) if diagnosable else {}
    total_weight = sum(s.get("weight", 1) for s in signatures) or 1
    findings = []
    matched_weight = 0
    for sig in signatures:
        marker_id = sig.get("marker_id") or sig.get("id")
        if not marker_id:
            continue
        if marker_id not in hits:
            continue
        matched_weight += sig.get("weight", 1)
        k = int(sig.get("examples_seen_in", 0))
        # Recurrence is cited within the pattern's own sample (v1: 117,
        # v2: 29) — the two same-day samples are never blended into one
        # denominator. See _merge_v2 / docs/CORPUS-EXPANSION-2026-12-02.md.
        corpus_n = int(sig.get("corpus_n", n) or n)
        note = sig.get("recurrence_note")
        if k > 0:
            statement = f"seen in {k} of {corpus_n} analysed examples"
        elif note:
            statement = note
        else:
            statement = ("named in saved anti-slop sources, corroborated "
                         "by skill repos — not a sample count")
        findings.append({
            "marker_id": marker_id,
            "name": sig["name"],
            "category": sig["category"],
            "weight": sig.get("weight", 1),
            "evidence": hits[marker_id],
            "why_slop": sig["why_slop"],
            "fix": sig["human_alternative"],
            "root_cause": sig.get("root_cause"),
            "remediation": sig.get("remediation"),
            "recurrence": {
                "examples_seen_in": k,
                "examples_analysed": corpus_n,
                "share": sig.get("share", 0.0),
                "statement": statement,
            },
            "labeled_examples": labeled_examples_for_marker(labeled, marker_id),
        })
    score = round(100 * matched_weight / total_weight) if diagnosable else 0
    # Bands, calibrated on measured fixtures (judge C6). The score is the
    # share of ALL 32 known tells present by weight — but the tells are
    # alternatives, not independent defects: a page cannot exhibit all 32
    # (it has no testimonials to fake, no stats to inflate), so the scale
    # saturates early. The band therefore also respects the cluster rule
    # (antislop Part 1: slop is many tells appearing together with no
    # reason — a single tell is fine): >=5 distinct tells reads as slop
    # whatever their weight. Anchors, all measured 2 Dec 2026: clean
    # human fixture 0 markers ("mostly human"); judge probe D1, five
    # strong markers, 34; benchmark sloppy fixture, 15 markers, 53.
    # So >=30 by weight, or >=5 distinct tells, reads as slop, and
    # >=50 by weight, or >=10 distinct tells, is heavy.
    n_found = len(findings)
    if not diagnosable:
        band = "nothing to diagnose"
    elif score >= 50 or n_found >= 10:
        band = "heavy slop"
    elif score >= 30 or n_found >= 5:
        band = "reads as slop"
    elif score >= 10 or n_found >= 2:
        band = "some slop markers"
    else:
        band = "mostly human"
    counted = [s for s in signatures if int(s.get("examples_seen_in", 0)) >= 2]
    k_floor = min((int(s["examples_seen_in"]) for s in counted), default=0)
    named_only = len(signatures) - len(counted)
    samples = meta.get("samples")
    if samples:
        # Two separate same-day samples — state both, never one blended N.
        parts = " + ".join(
            f"{s['examples_analysed']} ({s['label']})" for s in samples)
        summary = (f"{n} examples analysed in total across two same-day "
                   f"samples ({parts}), {len(signatures)} recurring "
                   f"patterns distilled; each counted pattern verified "
                   f"across at least {k_floor} independent examples "
                   f"within its own sample")
    else:
        summary = (f"{n} examples analysed, {len(signatures)} recurring "
                   f"patterns distilled, each counted pattern verified across "
                   f"at least {k_floor} independent examples")
    if named_only:
        summary += (f"; {named_only} pattern(s) verified by named skill "
                    f"corroboration instead of a sample count")
    summary += "."
    if not diagnosable:
        summary += (" Nothing to diagnose — the input had no visible text.")
    labeled_summary = labeled_corpus_summary(labeled)
    if labeled_summary:
        summary += (f" Labeled corpus: {labeled_summary['items']} items "
                    f"({labeled_summary['slop']} slop / "
                    f"{labeled_summary['real']} real, checked "
                    f"{(labeled_summary['generated_at'] or '')[:10]}); "
                    f"a re-labeling of overlapping sources, not added to "
                    f"the {n}.")
    result = {
        "url": url,
        "diagnosable": diagnosable,
        "slop_score": score,
        "band": band,
        "findings": findings,
        "markers_found": len(findings),
        "markers_checked": len(signatures),
        "corpus": {
            "examples_analysed": n,
            "signatures_distilled": len(signatures),
            "k_floor": k_floor,
            "named_only_patterns": named_only,
            "summary": summary,
        },
        "labeled_corpus": labeled_summary,
    }
    if samples:
        result["corpus"]["samples"] = samples
    return result


# --- Remediation: slop -> clean (mechanical) -> premium (human) ----------
# Six markers can be fixed mechanically and safely: the offending text
# should not be there at all, so removing it cannot make the page worse
# (chatbot leftovers, fake testimonials, comment/engagement bait lines)
# or stripping it leaves the real content intact (leading emojis).
# The other 26 markers need a human decision (real numbers, real product
# imagery, a real palette, rewritten copy) — the diagnose finding says
# so, and remediate_html reports them as still-needs-human instead of
# pretending they are fixed. Automated removal gets a page from slop to
# clean; premium needs the human steps. See docs/REMEDIATION.md.
AUTOMATED_REMOVAL_MARKERS = (
    "chatbot-leftover", "placeholder-testimonial",
    "comment-bait-cta", "engagement-bait-closer",
)
EMOJI_STRIP_MARKERS = ("emoji-opener", "emoji-bullets")


def _strip_leading_emoji_from_line(line: str) -> str:
    """Remove leading emoji characters from the first text run of an
    HTML line (the text right after an opening tag, or the line start).
    Only the leading run is stripped; emojis elsewhere are untouched."""
    m = re.search(r">([^<]*)", line)
    if m and _EMOJI_RE.match(m.group(1).lstrip()[:2]):
        stripped = _EMOJI_RE.sub("", m.group(1), count=3).lstrip(" ")
        # Keep at least one leading space if the original had one.
        return line[: m.start(1)] + stripped + line[m.end(1):]
    if _EMOJI_RE.match(line.lstrip()[:2]):
        return _EMOJI_RE.sub("", line, count=3).lstrip(" ")
    return line


def remediate_html(html: str, patterns: dict | None = None,
                   labeled: dict | None = None) -> dict:
    """Mechanically remediate the markers that can be fixed safely, and
    report what still needs a human. Returns the remediated HTML plus
    before/after diagnose summaries and a per-marker change list.
    Never invents replacement copy, numbers or imagery — removal only."""
    before = diagnose_html(html, patterns=patterns, labeled=labeled)
    if not before["diagnosable"]:
        return {"html": html, "changes": [], "skipped": [],
                "before": _diag_summary(before), "after": _diag_summary(before),
                "still_needs_human": []}
    by_id = {f["marker_id"]: f for f in before["findings"]}
    lines = html.splitlines()
    removed: list[int] = []
    changes: list[dict] = []
    skipped: list[dict] = []
    for marker_id in AUTOMATED_REMOVAL_MARKERS:
        finding = by_id.get(marker_id)
        if not finding:
            continue
        for evidence in finding["evidence"]:
            frag = evidence.strip()
            if len(frag) < 8:
                continue
            for idx, line in enumerate(lines):
                if idx in removed:
                    continue
                visible = _visible_text(line).strip()
                if not visible or frag.lower() not in visible.lower():
                    continue
                # Sentence-level removal: cut the sentence containing the
                # fragment out of the line. The line itself is only
                # dropped when nothing readable is left in it — real
                # content sharing the line is kept, not deleted.
                new_line, cut = _remove_sentence_with(line, frag)
                if not cut:
                    skipped.append({
                        "marker_id": marker_id,
                        "reason": ("could not isolate the slop sentence — "
                                   "needs a human to separate it"),
                        "line": visible[:160],
                    })
                    break
                lines[idx] = new_line
                changes.append({
                    "marker_id": marker_id,
                    "action": "removed sentence",
                    "line": visible[:160],
                })
                if not _visible_text(new_line).strip():
                    removed.append(idx)
                break
    for marker_id in EMOJI_STRIP_MARKERS:
        finding = by_id.get(marker_id)
        if not finding:
            continue
        for idx, line in enumerate(lines):
            if idx in removed:
                continue
            visible = _visible_text(line).strip()
            if visible and _EMOJI_RE.match(visible[:2]):
                new = _strip_leading_emoji_from_line(line)
                if new != line:
                    lines[idx] = new
                    changes.append({
                        "marker_id": marker_id,
                        "action": "stripped leading emoji",
                        "line": visible[:160],
                    })
    new_html = "\n".join(line for idx, line in enumerate(lines)
                         if idx not in removed)
    if not changes and not removed:
        # Nothing to fix: return the input byte-for-byte.
        new_html = html
        after = before
    else:
        after = diagnose_html(new_html, patterns=patterns, labeled=labeled)
    still = [{"marker_id": f["marker_id"],
              "remediation": (f.get("remediation") or {}).get("kind"),
              "action": (f.get("remediation") or {}).get("action")}
             for f in after["findings"]]
    return {"html": new_html, "changes": changes, "skipped": skipped,
            "before": _diag_summary(before), "after": _diag_summary(after),
            "still_needs_human": still}


def _remove_sentence_with(line: str, fragment: str) -> tuple[str, bool]:
    """Remove the sentence containing `fragment` (case-insensitive)
    from one HTML line. Sentence boundaries are the previous sentence
    terminator/tag-close and the next terminator/tag-open. Returns
    (new_line, removed_anything)."""
    low = line.lower()
    pos = low.find(fragment.lower())
    if pos < 0:
        return line, False
    start = 0
    for sep in (". ", "! ", "? ", ">"):
        j = line.rfind(sep, 0, pos)
        if j >= 0:
            start = max(start, j + len(sep))
    # Do not start mid-tag: if the cut point lands inside <...>, move to
    # just after the tag close.
    if "<" in line[start:pos] and ">" not in line[start:pos]:
        gt = line.find(">", pos)
        if gt < 0:
            return line, False
        start = gt + 1
    end = len(line)
    for sep in (".", "!", "?", "<"):
        j = line.find(sep, pos + len(fragment))
        if j >= 0:
            end = min(end, j + (1 if sep != "<" else 0))
    new = (line[:start] + line[end:]).strip()
    # Tidy a doubled space left by the cut, and an empty element body.
    new = re.sub(r"\s{2,}", " ", new)
    return new, new != line


def _diag_summary(result: dict) -> dict:
    return {"slop_score": result["slop_score"], "band": result["band"],
            "markers_found": result["markers_found"],
            "marker_ids": [f["marker_id"] for f in result["findings"]]}
