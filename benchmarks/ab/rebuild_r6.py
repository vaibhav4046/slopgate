"""Rebuild the round-6 table from the committed raw data in data-r6/ (no network, no model calls).

Reads runs/<id>/<side>/{axe,run}.json and the two blind judges' verdicts + unblinding key, and prints the
numbers quoted in docs/AB-RESULTS.md (round 6). Sides: A = Haiku alone, X = Haiku asked for WCAG AA,
P = Haiku with Polira, same ask. Run: python benchmarks/ab/rebuild_r6.py
"""
import json
import statistics as st
from pathlib import Path

D = Path(__file__).resolve().parent / "data-r6"
SERIOUS = {"serious", "critical"}
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]


def failing(side: str, rid: str):
    """(failing elements on serious/critical rules, True when any such rule fails)."""
    ax = json.loads((D / "runs" / rid / side / "axe.json").read_text(encoding="utf8"))
    # Same rule as axe_measure.py: a rule counts once per page (the mobile result replaces the desktop one).
    by_rule = {v["id"]: v for items in ax.values() for v in items}
    bad = [v for v in by_rule.values() if v.get("impact") in SERIOUS]
    return sum(v["nodes"] for v in bad), bool(bad)


def run(side: str, rid: str) -> dict:
    return json.loads((D / "runs" / rid / side / "run.json").read_text(encoding="utf8"))


print(f"{'side':5}{'clean pages':>12}{'fail elems/page':>17}{'cost USD/page':>15}{'sec/page':>10}")
for side in "AXP":
    rows = [failing(side, i) for i in ids]
    runs = [run(side, i) for i in ids]
    clean = sum(1 for _, bad in rows if not bad)
    print(f"{side:5}{clean:>9} /{len(ids)}{st.mean(n for n, _ in rows):>17.2f}"
          f"{st.mean(r['total_cost_usd'] for r in runs):>15.4f}{st.mean(r['duration_ms'] for r in runs) / 1000:>10.1f}")

key = json.loads((D / "key-r6.json").read_text(encoding="utf8"))
for judge in ("opus", "sonnet"):
    verdicts = json.loads((D / f"judge-r6-{judge}.json").read_text(encoding="utf8"))
    wins = {"P": 0, "X": 0}
    for rid, v in verdicts.items():
        wins[key[rid][v["winner"]]] += 1
    print(f"blind judge {judge}: P {wins['P']} / X {wins['X']}")
