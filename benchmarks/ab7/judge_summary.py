"""Round 7 blind design judging, each pair judged in both orders. Reads key.json and judge-P?-?.json (no model calls).
Run: python benchmarks/ab7/judge_summary.py"""
import json
from math import comb
from pathlib import Path

D = Path(__file__).resolve().parent
key = json.loads((D / "key.json").read_text(encoding="utf8"))


def sign_p(a, b):
    n = a + b
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2 ** n)


for name, other, judge in (("PY", "axe-loop (Y)", "opus"), ("PX", "asking (X)", "sonnet")):
    v = {}
    for f in sorted(D.glob(f"judge-{name}-*.json")):
        v.update(json.loads(f.read_text(encoding="utf8")))
    arm_wins = {"P": 0, "O": 0, "tie": 0}
    right = 0
    by_req = {}
    for pid, x in v.items():
        w = x["winner"]
        right += w == "right"
        arm = "tie" if w == "tie" else ("P" if key[pid][w] == "P" else "O")
        arm_wins[arm] += 1
        by_req.setdefault(pid.rsplit("-", 1)[0], []).append(arm)
    both_p = sum(1 for r in by_req.values() if r == ["P", "P"])
    both_o = sum(1 for r in by_req.values() if r == ["O", "O"])
    mixed = len(by_req) - both_p - both_o
    print(f"{name} Polira vs {other}, judge {judge}: {len(v)} judgements, Polira {arm_wins['P']}, other {arm_wins['O']}, ties {arm_wins['tie']}; "
          f"right-hand pick {right}/{len(v)}; sign test on judgements p={sign_p(arm_wins['P'], arm_wins['O']):.3f}")
    print(f"   per request (both orders agree): Polira both {both_p}, other both {both_o}, mixed or tie {mixed}; "
          f"sign test on consistent requests p={sign_p(both_p, both_o):.3f}")
