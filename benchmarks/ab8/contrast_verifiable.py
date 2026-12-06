"""Recompute the round 7/8 'contrast axe-core could fully verify' comparison and the confounders judges raised.

Reads runs/<id>/<arm>/axe-incomplete.json (benchmarks/axe_incomplete.py) and index.html for both ab7 and ab8.
Prints, per round and arm: pages with no unverifiable contrast, page size, needs-review elements per KB, share of pages
that use a CSS gradient; exact two-sided sign tests (McNemar on discordant pages) for P against each other arm; and the same
excluding the requests that carry a style word (only Polira's design_brief received that word; X/Y/Z did not).
Run: python benchmarks/ab8/contrast_verifiable.py
"""
import json
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def exact_p(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)


def load(rnd):
    d = ROOT / rnd
    rows = [l.split("\t") for l in (d / "prompts.tsv").read_text(encoding="utf8").splitlines() if l.strip()]
    ids = [r[0] for r in rows]
    styled = {r[0] for r in rows if len(r) > 2 and r[2].strip()}
    arms = [a for a in "XYPQZ" if all((d / "runs" / i / a / "axe-incomplete.json").exists() for i in ids)]
    data = {}
    for a in arms:
        for i in ids:
            inc = json.loads((d / "runs" / i / a / "axe-incomplete.json").read_text(encoding="utf8"))["contrast_incomplete_nodes"]
            html = (d / "runs" / i / a / "index.html").read_text(encoding="utf8", errors="replace")
            data[(a, i)] = (inc, len(html.encode("utf8")), "gradient(" in html)
    return ids, styled, arms, data


def report(rnd, ids, styled, arms, data):
    print(f"== {rnd}: {len(ids)} requests, {len(styled)} carry a style word")
    for a in arms:
        ok = sum(1 for i in ids if data[(a, i)][0] == 0)
        kb = sum(data[(a, i)][1] for i in ids) / 1024
        nodes = sum(data[(a, i)][0] for i in ids)
        grad = sum(1 for i in ids if data[(a, i)][2])
        print(f"  {a}: {ok}/{len(ids)} pages fully verifiable | {kb / len(ids):.1f} KB a page | {nodes / kb:.3f} needs-review per KB | {grad} pages use a gradient")
    for other in arms:
        if other == "P" or "P" not in arms:
            continue
        for label, sel in (("all", ids), ("no style word", [i for i in ids if i not in styled])):
            b = sum(1 for i in sel if data[("P", i)][0] == 0 and data[(other, i)][0] != 0)
            c = sum(1 for i in sel if data[("P", i)][0] != 0 and data[(other, i)][0] == 0)
            print(f"  P vs {other} ({label}, n={len(sel)}): P-only {b}, {other}-only {c}, exact p = {exact_p(b, c):.3f}")
    grads = [(data[(a, i)][2], data[(a, i)][0] != 0) for a in arms for i in ids]
    g_unv = sum(1 for g, u in grads if g and u)
    g_all = sum(1 for g, u in grads if g)
    n_unv = sum(1 for g, u in grads if not g and u)
    n_all = sum(1 for g, u in grads if not g)
    print(f"  pages with a gradient: {g_unv}/{g_all} have unverifiable contrast; without: {n_unv}/{n_all}")


for rnd in ("ab7", "ab8"):
    ids, styled, arms, data = load(rnd)
    report(rnd, ids, styled, arms, data)
