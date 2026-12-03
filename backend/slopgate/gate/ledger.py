"""Facts ledger: every number, quote and logo on a page must trace to a source.

facts.json (in the project) is a list of
  {"value": "2,400 users", "source": "https://... | file:line | `cmd` output", "kind": "number|quote|logo"}
A claim is 'sourced' only if its normalised token appears in a ledger value.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

UNITS = r"(?:users?|customers?|teams?|developers?|devs|stars?|downloads?|reports?|sites?|projects?|companies|countries|" \
        r"hours?|minutes?|seconds?|ms|requests?|repos?|apps?|clients?|members?|bugs?|checks?|tests?|pages?|views?|installs?)"
NUM = re.compile(rf"(?<![\w.])(?!0\d)(\d[\d,]*(?:\.\d+)?)[ \t]*(%|x\b|×|\+|[kKmMbB]\b|[ \t]{UNITS}\b)", re.I)
TRUST = re.compile(r"trusted by|used by|loved by|as seen (?:on|in)|featured in|our customers", re.I)
QUOTE = re.compile(r"""[“"]([^”"\n]{25,220})[”"]\s*[—–-]\s*([A-Z][\w.']*(?: [\w.']+){0,4})(?=[ \t]*(?:$|[,(]))""", re.M)


def _norm(s: str) -> str:
    return re.sub(r"[\s,]", "", s.lower())


def load(path: str | Path | None) -> list[dict] | None:
    if not path or not Path(path).is_file():
        return None
    data = json.loads(Path(path).read_text(encoding="utf8"))
    return data if isinstance(data, list) else data.get("facts", [])


def extract_claims(text: str) -> list[dict]:
    claims = []
    for m in NUM.finditer(text):
        if re.fullmatch(r"(?:19|20)\d\d", m.group(1)):  # a year, not a claim
            continue
        claims.append({"kind": "number", "text": m.group(0).strip(), "key": _norm(m.group(1))})
    for m in QUOTE.finditer(text):
        claims.append({"kind": "quote", "text": f"“{m.group(1)[:60]}…” — {m.group(2)}", "key": _norm(m.group(2))})
    if TRUST.search(text):
        claims.append({"kind": "logo", "text": TRUST.search(text).group(0), "key": "logos"})
    seen, uniq = set(), []
    for c in claims:
        k = (c["kind"], c["key"])
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq


def check(text: str, ledger: list[dict] | None) -> dict:
    """Return {'claims': n, 'unsourced': [...], 'ledger_supplied': bool}."""
    claims = extract_claims(text)
    if ledger is None:
        return {"claims": len(claims), "unsourced": claims, "ledger_supplied": False}
    have = [(_norm(str(x.get("value", ""))), x.get("kind", "number"), bool(x.get("source"))) for x in ledger]
    unsourced = []
    for c in claims:
        ok = any(c["key"] in v and (kind == c["kind"] or c["kind"] == "number") and src for v, kind, src in have)
        if not ok:
            unsourced.append(c)
    return {"claims": len(claims), "unsourced": unsourced, "ledger_supplied": True}
