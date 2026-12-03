#!/usr/bin/env python3
"""Merge the mined slop corpus into the engine's pattern set.

Fresh code written during the 1-7 Dec 2026 Zyrelyx sprint.

Inputs:
1. docs/slop-markers-mined.md — the frontend agent's mined corpus:
   N=95 saved posts (45 Threads + 50 Instagram, 2 Dec 2026), M=20
   patterns (10 copy + 10 design), verification rule K>=2 or named in a
   saved anti-slop source AND corroborated by a skill repo. The counts
   below are transcribed from that doc (section noted per marker).
2. backend/data/slop-corpus.json — live examples analysed by
   scripts/build-corpus.py, if any (0 when the crawl could not fetch).

Output: backend/data/slop-patterns.json — distilled signatures only.
A marker becomes a signature when it qualifies under the rule:
counted K>=2 across the combined examples, or named+corroborated
(sparkle-logo, ai-powered-headline: K=1 but named in a saved post AND
a skill repo; delve-emdash-copy: K=0 in captions but named in two
skill sources). Seed-only engine markers with no evidence stay
detectors only — they enter the pattern set when live counts promote
them (live K >= max(3, 2% of live N)).

Honesty: N = 95 (mined) + live examples actually analysed. The script
prints the exact numbers; never inflate them.

Usage: python scripts/merge-mined-corpus.py [--corpus backend/data/slop-corpus.json]
                                            [--out backend/data/slop-patterns.json]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from slopgate.slop import MARKER_BY_ID, MARKERS  # noqa: E402

MINED_N = 95

# marker_id -> (K in the 95-post sample, provenance note, doc section)
MINED: dict[str, tuple[int, str, str]] = {
    "comment-bait-cta": (13, "13 of 95 saved posts", "A1"),
    "emoji-opener": (9, "9 of 95 saved posts", "A2"),
    "engagement-bait-closer": (12, "12 of 95 saved posts", "A3"),
    "listicle-hook": (4, "4 of 95 with the exact hook shape", "A4"),
    "hype-superlative": (6, "strong form 2 of 95; phrasing in 6", "A5"),
    "day-serial": (2, "2 of 95 saved posts", "A6"),
    "scarcity-framing": (2, "1 exact form + 1 phrasing in 95", "A7"),
    "roadmap-no-tradeoff": (3, "3 of 95 saved posts", "A8"),
    "vague-authority": (4, "1 exact form + 3 more unverifiable claims", "A9"),
    "link-listicle": (3, "3 of 95 saved posts", "A10"),
    "purple-gradient": (4, "named in 4 saved posts", "B1"),
    "ai-subtext-boxes": (2, "named in 2 saved posts", "B2"),
    "sparkle-logo": (1, "named in Stageshow fault list + saved post", "B3"),
    "centred-template": (2, "named in 2 saved posts", "B4"),
    "vague-stats": (2, "named in 2 saved posts / skill rules", "B5"),
    "fake-testimonials": (2, "named in 2 saved posts / skill rules", "B5"),
    "delve-emdash-copy": (0, "0 of 95 captions contain the exact phrases; "
                          "named in Taste Skill copy-tells.md + osp.fyi", "B6"),
    "emoji-bullets": (6, "emoji bullets in 6 of 95 saved posts", "B7"),
    "gradient-blobs": (3, "named in 3 saved posts", "B8"),
    "ai-powered-headline": (1, "named in 1 saved post; 0 of 95 lead with it", "B9"),
    "identical-card-grids": (2, "named in both skills", "B10"),
}

# Named+corroborated markers that qualify despite K<2.
NAMED_QUALIFIES = {"sparkle-logo", "ai-powered-headline", "delve-emdash-copy"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="backend/data/slop-corpus.json")
    ap.add_argument("--out", default="backend/data/slop-patterns.json")
    args = ap.parse_args()

    # Cross-check the transcribed table against the engine's mined_k.
    for marker_id, (k, _note, _sec) in MINED.items():
        engine_k = MARKER_BY_ID.get(marker_id, {}).get("mined_k")
        if engine_k is not None and engine_k != k:
            print(f"WARNING: mined table K={k} != engine mined_k={engine_k} "
                  f"for {marker_id}")

    live_n = 0
    live_counts: dict[str, int] = {}
    live_urls: dict[str, list[str]] = {}
    corpus_path = Path(args.corpus)
    if corpus_path.exists():
        try:
            corpus = json.loads(corpus_path.read_text())
            live_n = int(corpus.get("metadata", {}).get("examples_analysed", 0))
            live_counts = corpus.get("marker_totals", {}) or {}
            for ex in corpus.get("examples", []):
                for mid in ex.get("markers", []):
                    if len(live_urls.get(mid, [])) < 3 and ex.get("url"):
                        live_urls.setdefault(mid, []).append(ex["url"])
        except Exception as exc:
            print(f"WARNING: could not read live corpus ({exc}); using mined only")

    n = MINED_N + live_n
    live_threshold = max(3, math.ceil(0.02 * live_n)) if live_n else None

    signatures = []
    for m in MARKERS:
        mid = m["id"]
        mined_k, note, section = MINED.get(mid, (0, "", ""))
        live_k = int(live_counts.get(mid, 0))
        k = mined_k + live_k
        qualifies = (
            k >= 2
            or mid in NAMED_QUALIFIES
            or (live_threshold is not None and live_k >= live_threshold
                and mid not in MINED)
        )
        if not qualifies:
            continue
        signatures.append({
            "marker_id": mid,
            "name": m["name"],
            "category": m["category"],
            "what": m["what"],
            "why_slop": m["why_slop"],
            "human_alternative": m["human_alternative"],
            "weight": m["weight"],
            "examples_seen_in": k,
            "mined_k": mined_k,
            "live_k": live_k,
            "share": round(k / n, 4) if n else 0.0,
            "example_urls": live_urls.get(mid, []),
            "provenance": (f"mined: docs/slop-markers-mined.md §{section} "
                           f"({note})" if section else
                           "live crawl only (promoted by recurrence)"),
            "recurrence_note": (note if k == 0 else None),
        })
    signatures.sort(key=lambda s: -s["examples_seen_in"])
    counted = [s for s in signatures if s["examples_seen_in"] >= 2]
    # K floor = the smallest counted K (the distillation rule's bar).
    # Named+corroborated signatures with K<2 are reported separately.
    k_floor = min((s["examples_seen_in"] for s in counted), default=0)
    out = {
        "metadata": {
            "examples_analysed": n,
            "mined_examples": MINED_N,
            "live_examples": live_n,
            "signatures_distilled": len(signatures),
            "k_floor": k_floor,
            "method": ("mined corpus (95 saved posts, docs/slop-markers-"
                       "mined.md) + live crawl counts; a marker is distilled "
                       "when counted K>=2 or named in a saved anti-slop "
                       "source AND corroborated by a skill repo"),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "sources": ["docs/slop-markers-mined.md (N=95)",
                        "scripts/build-corpus.py live crawl "
                        f"(N={live_n})"],
        },
        "signatures": signatures,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2))
    print(f"RESULT: {n} examples analysed ({MINED_N} mined + {live_n} live), "
          f"{len(signatures)} recurring patterns distilled, "
          f"K floor {k_floor} (counted patterns).")
    for s in signatures:
        print(f"  - {s['marker_id']}: K={s['examples_seen_in']} "
              f"(mined {s['mined_k']} + live {s['live_k']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
