"""Which serious/critical axe rules fail on each side in round 6, and on how many pages. Reads data-r6/ only.
Run: python benchmarks/ab/rules_r6.py"""
import json
from collections import Counter
from pathlib import Path

D = Path(__file__).resolve().parent / "data-r6"
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]
SERIOUS = {"serious", "critical"}
for side, name in (("A", "Haiku alone"), ("X", "Haiku asked for WCAG AA"), ("P", "Haiku with Polira")):
    pages, nodes = Counter(), Counter()
    for rid in ids:
        ax = json.loads((D / "runs" / rid / side / "axe.json").read_text(encoding="utf8"))
        for v in {v["id"]: v for items in ax.values() for v in items}.values():
            if v.get("impact") in SERIOUS:
                pages[v["id"]] += 1
                nodes[v["id"]] += v["nodes"]
    print(f"{side} ({name}):", ", ".join(f"{r} {pages[r]} pages/{nodes[r]} elements" for r, _ in pages.most_common()) or "none")
