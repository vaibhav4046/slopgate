"""Find the promises a page makes about its own behaviour.

Not every sentence is a claim worth testing. These are the kinds a probe can
check in a browser: "it survives a reload", "it sends the email", "these logs are
real". Each claim keeps its exact sentence so a finding can quote it.
"""
from __future__ import annotations

import re

KINDS: dict[str, re.Pattern] = {
    "persistence": re.compile(r"\b(reload(s|ed)?|refresh(es|ed)?|tab close|close the tab|survive[sd]?|restor(e|es|ed)|"
                              r"persist(s|ed)?|across sessions|comes? back)\b", re.I),
    "delivery": re.compile(r"\b(sends?|sent|e-?mails?|emailed|deliver(s|ed)?|notif(y|ies|ied|ication))\b", re.I),
    "realness": re.compile(r"\b(real|live|not faked|proven|genuine|actual)\b", re.I),
    # a measured-sounding number: "~96% deterministic", "10x faster", "10,000+ teams"
    "metric": re.compile(r"~?\d+(?:\.\d+)?\s?%|\b\d+(?:\.\d+)?x\b|\b\d{1,3}(?:,\d{3})+\+?|\b\d+\+\s", re.I),
}
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_MIN, _MAX = 12, 320  # ignore labels and walls of text
_LOG_LINE = re.compile(r"\b\d{2,5}\s?ms\b|\breq[_-][0-9a-z]{3,}", re.I)  # log output, not a promise
_QUOTED = re.compile(r"“[^”]{0,600}”|\"[^\"\n]{0,600}\"")  # testimonial: a customer's words, not the product's promise
_LABEL_END = re.compile(r"[.!?]$")
_SELF = re.compile(r"\b(it|we|our|your|you)\b", re.I)                     # the product talking about itself
_ASIDE = re.compile(r"\b(other|without|every other|instead of)\b", re.I)   # describing the alternative, not itself
_STRONG = {"persistence": re.compile(r"\b(reload|tab close|close the tab|restor\w*|survive\w*)\b", re.I),
           "delivery": re.compile(r"\b(it sends|we send|sends?|e-?mails?)\b", re.I),
           "realness": re.compile(r"\b(not faked|proven|real)\b", re.I),
           "metric": re.compile(r"%|\bx\b|faster|accura\w*|determin\w*|uptime|users|teams", re.I)}


def score(c: dict) -> int:
    """Higher means the sentence is a clearer promise about the product itself."""
    t = c["text"]
    return (2 * min(len(_STRONG[c["kind"]].findall(t)), 3) + 2 * bool(_SELF.search(t)) - 3 * bool(_ASIDE.search(t))
            + (len(t) >= 30))


def best(claims: list[dict], kind: str) -> list[dict]:
    """Claims of one kind, clearest promise first; asides are dropped."""
    return sorted((c for c in claims if c["kind"] == kind and score(c) > 0), key=score, reverse=True)


def sentences(text: str) -> list[str]:
    out = []
    for s in _SPLIT.split(text or ""):
        s = " ".join(s.split())
        if _MIN <= len(s) <= _MAX:
            out.append(s)
    return out


def _is_label(s: str) -> bool:
    """A button or menu label ("Log in with email") is not a promise: no full stop, no 'it/we/you', short."""
    return not _LABEL_END.search(s) and not _SELF.search(s) and len(s.split()) < 6


def extract(text: str, source: str) -> list[dict]:
    """Return [{kind, text, source}] for each sentence that makes a checkable promise."""
    seen: set[tuple[str, str]] = set()
    claims = []
    for s in sentences(_QUOTED.sub("\n", text or "")):
        if _LOG_LINE.search(s) or _is_label(s):
            continue
        for kind, rx in KINDS.items():
            if rx.search(s) and (kind, s) not in seen:
                seen.add((kind, s))
                claims.append({"kind": kind, "text": s, "source": source})
    return claims
