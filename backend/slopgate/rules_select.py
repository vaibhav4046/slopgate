"""Pick the rules a page can actually break, from cheap signals in its HTML.

Sending all 253 catalogue rules to an agent costs tokens on rules about things
the page does not have (no form -> no form-label rule, no animation -> no
easing rules). Here: regex signals over the raw HTML, a keyword topic per rule,
and a rule is kept when any of its topics has its signal on. A rule that names
no topic (copy, type, page semantics...) applies to every page and is always kept.

ponytail: keyword topics, not a learned mapping. A rule about something MISSING
("give every button a hover state") is dropped when its signal is off; the
recall check in benchmarks/eval_gate.py measures how often that costs a rule
the gate really fired.
"""
from __future__ import annotations

import json
import re

from .gate.rules import load_all
from .slop import _visible_text

_I = re.I

# signal name -> (where to look: "html" or "text", pattern)
SIGNALS: dict[str, tuple[str, re.Pattern]] = {
    "has_form": ("html", re.compile(r"<form\b|<input\b|<textarea\b|<select\b", _I)),
    "has_animation": ("html", re.compile(r"@keyframes|\banimation(-name)?\s*:|\btransition\s*:|\.animate\(|gsap|framer-motion|"
                                         r"data-aos|\banimate-|<marquee", _I)),
    "has_gradient": ("html", re.compile(r"gradient\(", _I)),
    "has_shadow": ("html", re.compile(r"(box|text)-shadow\s*:|drop-shadow", _I)),
    "has_blur": ("html", re.compile(r"backdrop-filter|blur\(", _I)),
    "has_dark": ("html", re.compile(r"background(-color)?\s*:\s*#(?:[01][0-9a-f]{2}(?:[0-9a-f]{3})?)\b|color-scheme\s*:\s*dark|"
                                    r"class=\"[^\"]*\bdark\b", _I)),
    "has_img": ("html", re.compile(r"<img\b|<picture\b|<video\b|<iframe\b|background-image|<svg\b", _I)),
    "has_icons": ("html", re.compile(r"<svg\b|<i\s+class|lucide|class=\"[^\"]*\bi(?:c|con)\b|"
                                     r"[\U0001F300-\U0001FAFF☀-➿]")),
    "has_nav": ("html", re.compile(r"<nav\b|role=\"navigation\"|<header\b|position\s*:\s*(sticky|fixed)", _I)),
    "has_dialog": ("html", re.compile(r"<dialog\b|role=\"dialog\"|modal|popover|dropdown|drawer|toast|tooltip", _I)),
    "has_carousel": ("html", re.compile(r"carousel|swiper|slick|slider", _I)),
    "has_data_view": ("html", re.compile(r"<table\b|<canvas\b|dashboard|\bchart\b|\bkpi\b|sidebar", _I)),
    "has_code": ("html", re.compile(r"<pre\b|<code\b|terminal", _I)),
    "has_clip_path": ("html", re.compile(r"clip-path", _I)),
    "has_auth": ("text", re.compile(r"\b(log ?in|sign ?in|sign ?up|password|register)\b", _I)),
    "has_numbers": ("text", re.compile(r"\d+(?:\.\d+)?\s?(?:%|x\b|k\+|\+)|\b\d{1,3}(?:,\d{3})+|\$\d", _I)),
    "has_social_proof": ("text", re.compile(r"testimonial|trusted by|customers|reviews|★|[\"“][^\"”]{20,}[\"”]\s*[—-]", _I)),
    "has_pricing": ("text", re.compile(r"pricing|per month|/mo\b|\$\d", _I)),
    "has_time": ("html", re.compile(r"<time\b|\b\d+\s+(minutes?|hours?|days?)\s+ago\b", _I)),
    "has_design_md": ("html", re.compile(r"design\.md", _I)),
}

# topic -> (signals that switch it on, keywords that put a rule in it)
TOPICS: dict[str, tuple[tuple[str, ...], re.Pattern]] = {
    "motion": (("has_animation",), re.compile(r"animat|transition|keyframe|\beas(e|ing)\b|ease-|bounce|puls|marquee|blink|"
                                              r"parallax|scroll-reveal|fade|spring|auto-rotat|auto-scroll|moves longer|stagger", _I)),
    "color-effects": (("has_gradient", "has_shadow"), re.compile(r"gradient|glow|halo|spotlight|violet|lavender|purple|cyan", _I)),
    "shadow": (("has_shadow",), re.compile(r"shadow", _I)),
    "blur": (("has_blur",), re.compile(r"glassmorph|backdrop|blur|frosted|glass", _I)),
    "dark": (("has_dark",), re.compile(r"dark mode|dark theme|true dark|premium dark|dark just|blue-black|cyan-on-dark", _I)),
    "form": (("has_form",), re.compile(r"\bforms?\b|\bfields?\b|\binputs?\b|paste", _I)),
    "media": (("has_img",), re.compile(r"\bimg\b|image|photo|video|iframe|raster|alt text|\bsvg\b|illustration", _I)),
    "icons": (("has_icons",), re.compile(r"\bicons?\b|emoji|lucide|sparkle", _I)),
    "nav": (("has_nav",), re.compile(r"\bnav\b|navbar|\bmenu|sidebar|skip[- ]to|skip link|sticky", _I)),
    "dialog": (("has_dialog",), re.compile(r"modal|dialog|popover|dropdown|drawer|toast|tooltip", _I)),
    "carousel": (("has_carousel",), re.compile(r"carousel", _I)),
    "data-view": (("has_data_view",), re.compile(r"dashboard|\bkpi\b|\bcharts?\b|\btables?\b|table cells|metric cards", _I)),
    "numbers": (("has_numbers",), re.compile(r"statistic|\bfigures?\b|\bstats?\b|counters?|prices|timers|uptime|percentage|pluralis|"
                                             r"\bcounts\b|changing numbers", _I)),
    "social-proof": (("has_social_proof",), re.compile(r"testimonial|logo bar|customers|avatars?|cast of names", _I)),
    "pricing": (("has_pricing",), re.compile(r"pricing", _I)),
    "code": (("has_code",), re.compile(r"terminal|traffic-light|blinking", _I)),
    "auth": (("has_auth",), re.compile(r"\bauth\b|log ?in|sign ?in|password|verification code", _I)),
    "clip-path": (("has_clip_path",), re.compile(r"clip-path", _I)),
    "time": (("has_time",), re.compile(r"timestamp", _I)),
    "design-md": (("has_design_md",), re.compile(r"design\.md", _I)),
}
_SEV = {"error": 0, "warn": 1, "advisory": 2}


def _rule_text(r: dict) -> str:
    # first sentence of the summary only: later sentences are the fix ("use a leading icon instead"),
    # which would put a rule in a topic it is not about
    first = re.split(r"(?<=[.!?])\s", str(r.get("summary", "")), maxsplit=1)[0]
    return " ".join(str(x) for x in (r.get("id", ""), r.get("name", ""), first, r.get("avoid", "")))


def rule_topics(r: dict) -> list[str]:
    """Topics a rule belongs to. Empty means it applies to every page."""
    t = [name for name, (_, rx) in TOPICS.items() if rx.search(_rule_text(r))]
    if r.get("category") == "motion" and "motion" not in t:
        t.append("motion")
    return t


def detect_signals(html: str) -> dict[str, bool]:
    text = _visible_text(html)
    return {name: bool(rx.search(html if where == "html" else text)) for name, (where, rx) in SIGNALS.items()}


def _counter():
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return (lambda s: len(enc.encode(s))), "tiktoken cl100k_base"
    except Exception:  # not installed, or the encoding file cannot be fetched offline
        return (lambda s: round(len(s) / 4)), "len(text)/4 estimate (tiktoken unavailable)"


def select(html: str, k: int | None = None, rules: list[dict] | None = None) -> dict:
    """Rules the page's signals trigger, plus the token saving versus sending all of them.

    k caps the list (errors first, then rules backed by more live topics)."""
    rules = rules if rules is not None else load_all()["rules"]
    sig = detect_signals(html)
    on = {name for name, (needs, _) in TOPICS.items() if any(sig[s] for s in needs)}
    picked = []
    for r in rules:
        topics = rule_topics(r)
        live = [t for t in topics if t in on]
        if not topics or live:
            picked.append((r, live))
    picked.sort(key=lambda x: (_SEV.get(x[0].get("severity"), 2), -len(x[1])))
    if k is not None:
        picked = picked[:k]
    chosen = [r for r, _ in picked]
    count, how = _counter()
    t_all = count(json.dumps(rules, ensure_ascii=False))
    t_sel = count(json.dumps(chosen, ensure_ascii=False))
    return {"signals": sig, "topics_on": sorted(on), "rules": chosen,
            "stats": {"rules_total": len(rules), "rules_selected": len(chosen), "tokens_all": t_all,
                      "tokens_selected": t_sel, "saved_pct": round(100 * (1 - t_sel / t_all), 1) if t_all else 0.0,
                      "tokenizer": how}}
