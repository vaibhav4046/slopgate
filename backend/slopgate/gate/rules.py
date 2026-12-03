"""Merge the combined rule modules into one list and mark which ones the gate measures."""
from __future__ import annotations

import json
from pathlib import Path

from .checks import META

DATA = Path(__file__).resolve().parents[2] / "data"
# vercel-labs/agent-skills ships no LICENSE file: we reference its guidelines by name only, copy nothing.
REFERENCE_ONLY = {"id": "web-design-guidelines", "repo": "vercel-labs/agent-skills", "licence": "none found",
                  "note": "Rule names referenced (alt text, labels, lang); no text copied."}


def load_all() -> dict:
    sources, rules = [], []
    p = DATA / "rule-modules.json"
    if p.is_file():
        d = json.loads(p.read_text(encoding="utf8"))
        sources += d["sources"]
        rules += d["rules"]
    q = DATA / "impeccable-rules.json"
    if q.is_file():
        d = json.loads(q.read_text(encoding="utf8"))
        sources.append(d["source"])
        for r in d["rules"]:
            rules.append({**r, "summary": r["summary"], "check": "dom"})
    sources.append(REFERENCE_ONLY)
    implemented = set(META)
    for r in rules:
        short = r["id"].split("/", 1)[-1]
        r["gate_measured"] = short in implemented
    return {"sources": sources, "rules": rules}


def coverage() -> dict:
    a = load_all()
    n = len(a["rules"])
    m = sum(1 for r in a["rules"] if r["gate_measured"])
    return {"rules": n, "gate_measured": m, "brief_or_unmeasured": n - m, "sources": len(a["sources"])}
