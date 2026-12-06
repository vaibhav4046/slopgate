"""Round 7 table from runs/<id>/<X|Y|P>/{axe.json,run.json}. No network, no model calls.

Measure first:  AB_DIR=benchmarks/ab7 AXE_JS=web/node_modules/axe-core/axe.min.js python benchmarks/ab/axe_measure.py X Y P
Then:           python benchmarks/ab7/summarize.py
Same counting rule as round 6 (benchmarks/ab/rebuild_r6.py): a rule counts once per page, the mobile result replaces
the desktop one, only serious and critical rules count. A page is clean when no such rule fails.
"""
import json
import statistics as st
from collections import Counter
from math import comb
from pathlib import Path

D = Path(__file__).resolve().parent
SERIOUS = {"serious", "critical"}
NAMES = {"X": "Haiku asked for WCAG AA", "Y": "Haiku + axe-core in a loop", "P": "Haiku + Polira",
         "Q": "Haiku + Polira, after fix*"}  # *Q re-ran the same 24 requests after a code fix: not held-out
ARMS = "XYPQ" if all((D / "runs" / i / "Q" / "axe.json").exists() for i in [l.split("	")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]) else "XYP"
ids = [l.split("\t")[0] for l in (D / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]


def failing(side: str, rid: str):
    f = D / "runs" / rid / side / "axe.json"
    if not f.exists():
        return None
    ax = json.loads(f.read_text(encoding="utf8"))
    by_rule = {v["id"]: v for items in ax.values() for v in items}
    return {k: v["nodes"] for k, v in by_rule.items() if v.get("impact") in SERIOUS}


def run(side: str, rid: str):
    f = D / "runs" / rid / side / "run.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else None


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact sign test on the discordant pairs (b = only the first arm clean, c = only the second)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


res = {s: {i: failing(s, i) for i in ids} for s in ARMS}
usable = [i for i in ids if all(res[s][i] is not None for s in ARMS)]
print(f"{len(usable)} of {len(ids)} requests have all three arms measured\n")
print(f"{'arm':28}{'clean':>9}{'fail elems/page':>17}{'cost USD/page':>15}{'sec/page':>10}")
for s in ARMS:
    rows = [res[s][i] for i in usable]
    runs = [run(s, i) for i in usable]
    clean = sum(1 for r in rows if not r)
    cost = st.mean(r["total_cost_usd"] for r in runs if r)
    secs = st.mean(r["duration_ms"] for r in runs if r) / 1000
    print(f"{s + ' ' + NAMES[s]:28}{clean:>6} /{len(usable)}{st.mean(sum(r.values()) for r in rows):>17.2f}{cost:>15.4f}{secs:>10.1f}")
print()
for a, b in (("P", "X"), ("P", "Y"), ("Y", "X")) + ((("Q", "Y"), ("Q", "X")) if "Q" in ARMS else ()):
    only_a = sum(1 for i in usable if not res[a][i] and res[b][i])
    only_b = sum(1 for i in usable if res[a][i] and not res[b][i])
    print(f"{a} vs {b}: only {a} clean on {only_a} pages, only {b} clean on {only_b} pages, exact two-sided p = {mcnemar_exact(only_a, only_b):.3f}")
print()
for s in ARMS:
    pages, nodes = Counter(), Counter()
    for i in usable:
        for r, n in (res[s][i] or {}).items():
            pages[r] += 1
            nodes[r] += n
    print(f"{s}:", ", ".join(f"{r} {pages[r]} pages/{nodes[r]} elements" for r, _ in pages.most_common()) or "no failures")


# Impeccable (pbakaus/impeccable), an outside design detector. Polira's own design lint overlaps with it, so a low count is partly agreement.
print()
for s in ARMS:
    counts = []
    for i in usable:
        f = D / "runs" / i / s / "impeccable.json"
        if f.exists():
            j = json.loads(f.read_text(encoding="utf8"))
            counts.append(len(j) if isinstance(j, list) else len(j.get("findings") or j.get("issues") or []))
    if counts:
        print(f"{s} Impeccable findings per page: {sum(counts) / len(counts):.2f} ({sum(1 for c in counts if c)} of {len(counts)} pages with any)")


# Second engine (HTML_CodeSniffer via pa11y, htmlcs_run.mjs): pages with zero errors, and clean on both engines.
print()
hc = {s: {i: json.loads((D / "runs" / i / s / "htmlcs.json").read_text(encoding="utf8"))["errors"]
          for i in usable if (D / "runs" / i / s / "htmlcs.json").exists()} for s in ARMS}
for s in ARMS:
    if len(hc[s]) == len(usable):
        both = sum(1 for i in usable if hc[s][i] == 0 and not res[s][i])
        print(f"{s} HTML_CodeSniffer: {sum(1 for i in usable if hc[s][i] == 0)} of {len(usable)} pages with no errors; "
              f"{both} clean on axe and HTML_CodeSniffer")
