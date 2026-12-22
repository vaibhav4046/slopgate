"""Score the locked test set: model v1 (196 pages), model v2 (grown set) and the rule baseline.

The locked set is every row with split "test" in backend/data/taste/dataset-v2.json: the 47 held-out rows of
dataset.json plus the new pages whose host hashes into the test bucket (taste_expand.split_of). Neither model is
fitted or tuned on any of them. Intervals are 95% percentile bootstrap, resampled within each class, fixed seed.

Usage: python scripts/taste_eval.py   (standard library only) -> prints and writes locked-eval.json
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from slopgate.taste import load_model, predict_features  # noqa: E402

DATA = ROOT / "backend" / "data" / "taste"
BOOT, SEED, FAILURES = 2000, 0, 10
SLOP_BANDS = ("reads as slop", "heavy slop")


def auc(y: list[int], s: list[float]) -> float:
    """Mann-Whitney AUC; ties get the average rank."""
    order = sorted(range(len(s)), key=s.__getitem__)
    rank_sum, i = 0.0, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and s[order[j + 1]] == s[order[i]]:
            j += 1
        rank_sum += sum(y[order[k]] for k in range(i, j + 1)) * ((i + j) / 2 + 1)
        i = j + 1
    n1 = sum(y)
    return (rank_sum - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))


def accuracy(y: list[int], yhat: list[int]) -> float:
    return sum(a == b for a, b in zip(y, yhat)) / len(y)


def balanced(y: list[int], yhat: list[int]) -> float:
    n1 = sum(y)
    return (sum(h for t, h in zip(y, yhat) if t) / n1 + sum(1 - h for t, h in zip(y, yhat) if not t) / (len(y) - n1)) / 2


def resamples(y: list[int]) -> list[list[int]]:
    rng = random.Random(SEED)
    pos, neg = [i for i, t in enumerate(y) if t], [i for i, t in enumerate(y) if not t]
    return [rng.choices(pos, k=len(pos)) + rng.choices(neg, k=len(neg)) for _ in range(BOOT)]


def ci(values: list[float]) -> list[float]:
    v = sorted(values)
    return [round(v[int(0.025 * (len(v) - 1))], 3), round(v[round(0.975 * (len(v) - 1))], 3)]


def report(y: list[int], score: list[float], yhat: list[int], boots: list[list[int]]) -> dict:
    pick = lambda v, i: [v[k] for k in i]
    tp = sum(t and h for t, h in zip(y, yhat))
    fp = sum((not t) and h for t, h in zip(y, yhat))
    return {"auc": round(auc(y, score), 3), "auc_ci95": ci([auc(pick(y, i), pick(score, i)) for i in boots]),
            "accuracy": round(accuracy(y, yhat), 3), "accuracy_ci95": ci([accuracy(pick(y, i), pick(yhat, i)) for i in boots]),
            "balanced_accuracy": round(balanced(y, yhat), 3),
            "balanced_accuracy_ci95": ci([balanced(pick(y, i), pick(yhat, i)) for i in boots]),
            "confusion": {"slop_as_slop": tp, "slop_as_crafted": sum(y) - tp,
                          "crafted_as_slop": fp, "crafted_as_crafted": len(y) - sum(y) - fp}}


def best_threshold(train: list[dict]) -> float:
    """Baseline threshold on slop_score, chosen on training rows only (balanced accuracy, ties -> lowest)."""
    y = [int(r["label"] == "slop") for r in train]
    s = [r["baseline_slop_score"] for r in train]
    return max(sorted(set(s)), key=lambda t: (balanced(y, [int(v >= t) for v in s]), -t))


def evaluate(rows: list[dict], models: dict[str, dict], threshold: float) -> dict:
    y = [int(r["label"] == "slop") for r in rows]
    boots = resamples(y)
    probs = {name: [predict_features(r["features"], m)[0] for r in rows] for name, m in models.items()}
    out = {"n": len(y), "slop": sum(y), "crafted": len(y) - sum(y),
           "always_crafted_accuracy": round(1 - sum(y) / len(y), 3)}
    for name, p in probs.items():
        out[name] = report(y, p, [int(v >= 0.5) for v in p], boots)
    base = [r["baseline_slop_score"] for r in rows]
    out["baseline_band_rule"] = report(y, base, [int(r["baseline_band"] in SLOP_BANDS) for r in rows], boots)
    out[f"baseline_score_ge_{threshold:g}"] = report(y, base, [int(v >= threshold) for v in base], boots)
    for a, b in (("v2", "v1"), ("v2", "baseline")):
        pa, pb = probs[a], probs.get(b, base)
        diff = [auc([y[k] for k in i], [pa[k] for k in i]) - auc([y[k] for k in i], [pb[k] for k in i]) for i in boots]
        out[f"auc_{a}_minus_{b}"] = {"value": round(auc(y, pa) - auc(y, pb), 3), "ci95": ci(diff)}
    return out


def false_alarms(rows: list[dict], models: dict[str, dict], threshold: float) -> dict:
    """For a subset with no slop page (AUC is undefined): the share of crafted pages wrongly called slop."""
    n = len(rows)
    out = {"n": n, "slop": sum(r["label"] == "slop" for r in rows)}
    for name, m in models.items():
        out[f"{name}_false_alarms"] = sum(predict_features(r["features"], m)[0] >= 0.5 for r in rows)
    out["baseline_band_rule_false_alarms"] = sum(r["baseline_band"] in SLOP_BANDS for r in rows)
    out[f"baseline_score_ge_{threshold:g}_false_alarms"] = sum(r["baseline_slop_score"] >= threshold for r in rows)
    return out


def failures(rows: list[dict], model: dict, n: int = FAILURES) -> list[dict]:
    """The n most confident wrong answers of the model."""
    wrong = []
    for r in rows:
        p, reasons = predict_features(r["features"], model)
        if (p >= 0.5) != (r["label"] == "slop"):
            wrong.append({"url": r["url"], "label": r["label"], "p_slop": round(p, 3),
                          "top_reasons": [f"{c['feature']} {c['effect']:+.2f}" for c in reasons[:3]]})
    return sorted(wrong, key=lambda w: (-abs(w["p_slop"] - 0.5), w["url"]))[:n]


def run() -> dict:
    rows = json.loads((DATA / "dataset-v2.json").read_text(encoding="utf8"))["rows"]
    train = [r for r in rows if r["split"] == "train"]
    locked = [r for r in rows if r["split"] == "test"]
    models = {"v1": load_model(), "v2": load_model(str(DATA / "model-v2.json"))}
    threshold = best_threshold(train)
    return {"locked": evaluate(locked, models, threshold),
            "locked_old_47": evaluate([r for r in locked if r["cohort"] == "v1"], models, threshold),
            "locked_new": false_alarms([r for r in locked if r["cohort"] == "v2"], models, threshold),
            "v2_failures": failures(locked, models["v2"])}


if __name__ == "__main__":
    result = run()
    (DATA / "locked-eval.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf8")
    for part in ("locked", "locked_old_47"):
        d = result[part]
        print(f"\n== {part}: n={d['n']} (slop {d['slop']}, crafted {d['crafted']}); "
              f"'always crafted' accuracy {d['always_crafted_accuracy']}")
        for name, m in d.items():
            if isinstance(m, dict) and "auc" in m:
                c = m["confusion"]
                print(f"{name:22} AUC {m['auc']:.3f} {m['auc_ci95']}  acc {m['accuracy']:.3f} {m['accuracy_ci95']}  "
                      f"bal-acc {m['balanced_accuracy']:.3f} {m['balanced_accuracy_ci95']}  "
                      f"slop caught {c['slop_as_slop']}/{d['slop']}, false alarms {c['crafted_as_slop']}/{d['crafted']}")
        for name, m in d.items():
            if name.startswith("auc_"):
                print(f"{name:22} {m['value']:+.3f} {m['ci95']}")
    print(f"\n== locked_new (new pages only): {result['locked_new']}")
    print(f"\n== v2 failures (most confident first)")
    for f in result["v2_failures"]:
        print(f"{f['label']:7} p_slop {f['p_slop']:.3f}  {f['url']}  [{', '.join(f['top_reasons'])}]")
