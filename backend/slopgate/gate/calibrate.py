"""Calibrate the legacy marker detector against the 545-site crawl.

Honest framing (also written into the output JSON):
  * Label = 'came from the shitfa.st roast list' (template-slop) vs 'hackathon demo'.
    Hackathon demos are NOT verified human-made; this learns 'looks like a roast-list
    template', not 'is AI-made'.
  * Some legacy markers were mined from roast-list sites, so holdout AUC is optimistic.
  * Winner vs non-winner is measured separately and reported as-is (it was ~chance).
Run: python -m slopgate.gate.calibrate [csv]   (needs scikit-learn; runtime scoring does not)
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
OUT = DATA / "slop-calibration.json"
HYGIENE = ["og_image", "favicon", "meta_description"]


def _rows(path):
    return [r for r in csv.DictReader(open(path, encoding="utf8")) if r["rendered"] == "True"]


def _mk(r):
    return set(filter(None, r["markers"].split(";")))


def score(markers: set[str] | list[str], model: dict | None = None) -> float:
    """P(looks like a roast-list template) from legacy marker ids. Pure python."""
    model = model or json.loads(OUT.read_text(encoding="utf8"))
    z = model["intercept"] + sum(model["weights"].get(m, 0.0) for m in markers)
    return 1 / (1 + math.exp(-z))


def train(csv_path: str) -> dict:
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import precision_recall_fscore_support, roc_auc_score
    from sklearn.model_selection import train_test_split

    rows = _rows(csv_path)
    vocab = sorted({m for r in rows for m in _mk(r)})
    X = np.array([[m in _mk(r) for m in vocab] for r in rows], dtype=float)
    y = np.array([r["set"] == "shitfa-roasted" for r in rows], dtype=int)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, stratify=y, random_state=7)
    clf = LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000).fit(Xtr, ytr)
    p = clf.predict_proba(Xte)[:, 1]
    auc = roc_auc_score(yte, p)
    # threshold: best F1 on TRAIN only, then judged on the frozen holdout
    ptr = clf.predict_proba(Xtr)[:, 1]
    best = max((t / 100 for t in range(10, 91, 2)), key=lambda t: precision_recall_fscore_support(ytr, ptr >= t, average="binary", zero_division=0)[2])
    pr, rc, f1, _ = precision_recall_fscore_support(yte, p >= best, average="binary", zero_division=0)
    # winner vs non-winner on the same markers + hygiene (expected ~chance)
    hk = [r for r in rows if r["set"].startswith("devpost")]
    yw = np.array([r["set"] == "devpost-winner" for r in hk], dtype=int)
    Xw = np.array([[m in _mk(r) for m in vocab] + [r[h] == "True" for h in HYGIENE] + [r["mobile_overflow"] == "True"] for r in hk], dtype=float)
    a, b, c, d = train_test_split(Xw, yw, test_size=0.3, stratify=yw, random_state=7)
    wclf = LogisticRegression(C=0.5, max_iter=2000).fit(a, c)
    win_auc = roc_auc_score(d, wclf.predict_proba(b)[:, 1])
    model = {
        "label": "roast-list template similarity", "intercept": float(clf.intercept_[0]),
        "weights": {m: round(float(w), 3) for m, w in zip(vocab, clf.coef_[0]) if abs(w) > 1e-6},
        "threshold": best,
        "holdout": {"n": int(len(yte)), "positives": int(yte.sum()), "auc": round(float(auc), 3),
                    "precision": round(float(pr), 3), "recall": round(float(rc), 3), "f1": round(float(f1), 3)},
        "winner_vs_nonwinner_holdout_auc": round(float(win_auc), 3),
        "trained_on": {"rows": len(rows), "csv": Path(csv_path).name, "split": "70/30 stratified, seed 7"},
        "caveats": ["Label is roast-list membership, not 'AI-made'.",
                    "Some markers were mined from roast-list sites: holdout AUC is optimistic.",
                    "Winner prediction AUC near 0.5 means these signals do not predict hackathon wins."],
    }
    OUT.write_text(json.dumps(model, indent=1), encoding="utf8")
    return model


if __name__ == "__main__":
    m = train(sys.argv[1] if len(sys.argv) > 1 else str(DATA / "crawl-545-sites.csv"))
    print(json.dumps({k: m[k] for k in ("threshold", "holdout", "winner_vs_nonwinner_holdout_auc")}, indent=1))
