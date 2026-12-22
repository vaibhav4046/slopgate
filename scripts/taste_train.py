"""Train the taste model (L2 logistic regression, numpy) on backend/data/taste/dataset.json.

- Features: every feature in the dataset that is not constant on the training split.
- Standardise with training mean/std, clip z to +-CLIP (the runtime does the same).
- Balanced class weights; lambda picked by 5-fold CV log-loss (a proper score: rewards ranking AND calibration) on the
  training split only (folds stratified by source set). Picking by AUC alone drove lambda to the edge of the grid and
  squeezed every probability toward 0.5.
- Final fit on the whole training split, scored once on the held-out test split.
- Baseline on the same split: the rule-based slop_score of slopgate.slop.diagnose_html.
- Cross-check: if scikit-learn is importable, the same objective is fitted with it and the weights compared.
Writes backend/data/taste/model.json. Usage: python scripts/taste_train.py [dataset.json model.json]
Fitting, standardisation and lambda selection read only rows with split == "train".
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "backend" / "data" / "taste"
CLIP = 5.0
LAMBDAS = (0.003, 0.01, 0.03, 0.1, 0.3, 1.0, 3.0, 10.0)
BOOT = 2000  # bootstrap resamples for held-out confidence intervals (fixed seed)
FOLDS = 5
SLOP_BANDS = ("reads as slop", "heavy slop")


def auc(y: np.ndarray, s: np.ndarray) -> float:
    """Mann-Whitney AUC with tie handling (average ranks)."""
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s))
    ss = s[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and ss[j + 1] == ss[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    pos = y == 1
    n1, n0 = pos.sum(), (~pos).sum()
    return float((ranks[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def standardise(Xtr: np.ndarray, X: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu, sd = Xtr.mean(0), Xtr.std(0)
    sd[sd == 0] = 1.0
    return np.clip((X - mu) / sd, -CLIP, CLIP), mu, sd


def weights_for(y: np.ndarray) -> np.ndarray:
    n, n1 = len(y), y.sum()
    return np.where(y == 1, n / (2 * n1), n / (2 * (n - n1)))


def fit(Z: np.ndarray, y: np.ndarray, lam: float) -> tuple[np.ndarray, float]:
    """Newton's method on mean weighted log-loss + lam/2 * ||w||^2 (bias unpenalised)."""
    n, d = Z.shape
    A = np.hstack([Z, np.ones((n, 1))])
    sw = weights_for(y)
    theta = np.zeros(d + 1)
    pen = np.full(d + 1, lam)
    pen[-1] = 0.0
    for _ in range(100):
        p = 1 / (1 + np.exp(-A @ theta))
        g = A.T @ (sw * (p - y)) / n + pen * theta
        H = (A * (sw * p * (1 - p))[:, None]).T @ A / n + np.diag(pen) + 1e-9 * np.eye(d + 1)
        step = np.linalg.solve(H, g)
        theta -= step
        if np.abs(step).max() < 1e-10:
            break
    return theta[:-1], float(theta[-1])


def predict(Z: np.ndarray, w: np.ndarray, b: float) -> np.ndarray:
    return 1 / (1 + np.exp(-(Z @ w + b)))


def scores(y: np.ndarray, p: np.ndarray, thr: float = 0.5) -> dict:
    yhat = (p >= thr).astype(int)
    tp, fp = int(((yhat == 1) & (y == 1)).sum()), int(((yhat == 1) & (y == 0)).sum())
    fn, tn = int(((yhat == 0) & (y == 1)).sum()), int(((yhat == 0) & (y == 0)).sum())
    return {"n": len(y), "accuracy": round((tp + tn) / len(y), 4),
            "precision_slop": round(tp / (tp + fp), 4) if tp + fp else None,
            "recall_slop": round(tp / (tp + fn), 4) if tp + fn else None,
            "auc": round(auc(y, p), 4),
            "confusion": {"slop_as_slop": tp, "slop_as_crafted": fn, "crafted_as_slop": fp, "crafted_as_crafted": tn}}


def calibration(y: np.ndarray, p: np.ndarray, bins: int = 5) -> dict:
    eps = 1e-12
    edges = np.linspace(0, 1, bins + 1)
    table = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & ((p < hi) if hi < 1 else (p <= hi))
        if m.any():
            table.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": int(m.sum()), "mean_p_slop": round(float(p[m].mean()), 3),
                          "observed_slop_rate": round(float(y[m].mean()), 3)})
    return {"brier": round(float(((p - y) ** 2).mean()), 4),
            "log_loss": round(float(-(y * np.log(p + eps) + (1 - y) * np.log(1 - p + eps)).mean()), 4),
            "reliability": table}


def balanced_accuracy(y: np.ndarray, yhat: np.ndarray) -> float:
    return float(((yhat[y == 1] == 1).mean() + (yhat[y == 0] == 0).mean()) / 2)


def bootstrap(y: np.ndarray, p_model: np.ndarray, s_base: np.ndarray) -> dict:
    """95% percentile intervals for held-out AUC of the model, the baseline, and their paired difference."""
    rng = np.random.default_rng(0)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    m, b = [], []
    for _ in range(BOOT):
        i = np.concatenate([rng.choice(pos, len(pos)), rng.choice(neg, len(neg))])  # resample within each class
        m.append(auc(y[i], p_model[i]))
        b.append(auc(y[i], s_base[i]))
    m, b = np.array(m), np.array(b)
    d = m - b
    ci = lambda v: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
    return {"resamples": BOOT, "model_auc_ci95": ci(m), "baseline_auc_ci95": ci(b),
            "model_minus_baseline_ci95": ci(d), "share_of_resamples_model_better": round(float((d > 0).mean()), 4)}


def folds_for(rows: list[dict]) -> np.ndarray:
    """Fold id per training row, round-robin within each source set (rows arrive in a fixed, url-sorted order)."""
    f, seen = np.zeros(len(rows), int), {}
    for i, r in enumerate(rows):
        k = seen[r["source_set"]] = seen.get(r["source_set"], -1) + 1
        f[i] = k % FOLDS
    return f


def cv(X: np.ndarray, y: np.ndarray, fold: np.ndarray, lam: float) -> dict:
    per = []
    for k in range(FOLDS):
        tr, va = fold != k, fold == k
        Ztr, mu, sd = standardise(X[tr], X[tr])
        Zva = np.clip((X[va] - mu) / sd, -CLIP, CLIP)
        w, b = fit(Ztr, y[tr], lam)
        p = predict(Zva, w, b)
        per.append({**scores(y[va], p), "log_loss": calibration(y[va], p)["log_loss"]})
    out = {}
    for m in ("accuracy", "precision_slop", "recall_slop", "auc", "log_loss"):
        v = np.array([s[m] for s in per if s[m] is not None], float)
        out[m] = {"mean": round(float(v.mean()), 4), "sd": round(float(v.std()), 4)}
    return out


def main(dataset: Path = DATA / "dataset.json", out: Path = DATA / "model.json") -> dict:
    ds = json.loads(Path(dataset).read_text(encoding="utf8"))
    train = [r for r in ds["rows"] if r["split"] == "train"]
    test = [r for r in ds["rows"] if r["split"] == "test"]
    sanity = [r for r in ds["rows"] if r["split"] == "sanity"]
    all_names = sorted(train[0]["features"])
    Xall = np.array([[r["features"][n] for n in all_names] for r in train], float)
    keep = [i for i in range(len(all_names)) if Xall[:, i].std() > 0]
    names = [all_names[i] for i in keep]
    mat = lambda rs: np.array([[r["features"][n] for n in names] for r in rs], float)
    Xtr, Xte, Xsa = mat(train), mat(test), mat(sanity)
    ytr = np.array([r["label"] == "slop" for r in train], int)
    yte = np.array([r["label"] == "slop" for r in test], int)

    fold = folds_for(train)
    grid = {lam: cv(Xtr, ytr, fold, lam) for lam in LAMBDAS}
    lam = min(LAMBDAS, key=lambda l: (grid[l]["log_loss"]["mean"], -l))  # ties -> stronger regularisation
    Ztr, mu, sd = standardise(Xtr, Xtr)
    w, b = fit(Ztr, ytr, lam)
    z = lambda X: np.clip((X - mu) / sd, -CLIP, CLIP)
    pte = predict(z(Xte), w, b)
    held = {**scores(yte, pte), "calibration": calibration(yte, pte)}
    per_set = {}
    for s in sorted({r["source_set"] for r in test}):
        m = np.array([r["source_set"] == s for r in test])
        per_set[s] = {"n": int(m.sum()), "accuracy": round(float(((pte[m] >= .5) == yte[m]).mean()), 4)}
    held["per_source_set"] = per_set

    # Baseline: the existing rule-based score on the same held-out split.
    btr = np.array([r["baseline_slop_score"] for r in train], float)
    bte = np.array([r["baseline_slop_score"] for r in test], float)
    thr = max(sorted(set(btr)), key=lambda t: (balanced_accuracy(ytr, (btr >= t).astype(int)), -t))
    base = {"auc_of_slop_score": round(auc(yte, bte), 4),
            "documented_band_rule": {"rule": "band in reads-as-slop/heavy-slop => slop",
                                     **scores(yte, np.array([r["baseline_band"] in SLOP_BANDS for r in test], float))},
            "best_train_threshold": {"rule": f"slop_score >= {thr:g} (threshold chosen on the training split by balanced accuracy)",
                                     **scores(yte, (bte >= thr).astype(float))}}
    for k in ("documented_band_rule", "best_train_threshold"):
        base[k].pop("auc")  # a hard 0/1 rule has no meaningful ranking AUC; see auc_of_slop_score

    single = sorted(((round(auc(yte, Xte[:, i]), 4), n) for i, n in enumerate(names)),
                    key=lambda t: -abs(t[0] - 0.5))[:8]
    order = np.argsort(-np.abs(w))
    top = [{"feature": names[i], "weight": round(float(w[i]), 4),
            "direction": "toward slop" if w[i] > 0 else "toward crafted"} for i in order[:15]]
    psa = predict(z(Xsa), w, b) if len(sanity) else np.array([])

    check = None
    try:
        from sklearn.linear_model import LogisticRegression
        lr = LogisticRegression(C=1 / (len(ytr) * lam), max_iter=10000, tol=1e-10)
        lr.fit(Ztr, ytr, sample_weight=weights_for(ytr))
        check = {"sklearn_max_abs_weight_diff": float(np.abs(lr.coef_[0] - w).max()),
                 "sklearn_heldout_auc": round(auc(yte, lr.predict_proba(z(Xte))[:, 1]), 4)}
    except ImportError:
        pass

    model = {
        "version": f"taste-lr-{ds['version']}.{time.strftime('%Y%m%d', time.gmtime())}",
        "kind": "L2 logistic regression, balanced class weights, standardised + clipped features",
        "date": time.strftime("%Y-%m-%d", time.gmtime()), "dataset_built": ds["built"],
        "n_train": len(train), "n_test": len(test),
        "class_counts": {"train_slop": int(ytr.sum()), "train_crafted": int(len(ytr) - ytr.sum()),
                         "test_slop": int(yte.sum()), "test_crafted": int(len(yte) - yte.sum())},
        "lambda": lam, "clip": CLIP, "bias": round(b, 6),
        "features": [{"name": n, "mean": round(float(mu[i]), 6), "std": round(float(sd[i]), 6),
                      "weight": round(float(w[i]), 6)} for i, n in enumerate(names)],
        "dropped_constant_features": [n for n in all_names if n not in names],
        "metrics": {"cv5_train": grid[lam], "cv_grid_auc": {str(l): grid[l]["auc"] for l in LAMBDAS},
                    "cv_grid_log_loss": {str(l): grid[l]["log_loss"] for l in LAMBDAS},
                    "heldout": held, "heldout_auc_bootstrap": bootstrap(yte, pte, bte), "baseline_heldout": base, "single_feature_auc_heldout": single,
                    "fictional_fixtures_p_slop": {r["name"]: round(float(p), 3) for r, p in zip(sanity, psa)},
                    "sklearn_crosscheck": check},
        "top_features": top,
    }
    Path(out).write_text(json.dumps(model, indent=1), encoding="utf8")
    return model


if __name__ == "__main__":
    m = main(*map(Path, sys.argv[1:3]))
    print(json.dumps({k: m[k] for k in ("version", "n_train", "n_test", "class_counts", "lambda")}))
    print(json.dumps(m["metrics"], indent=1))
    print(json.dumps(m["top_features"], indent=1))
    sys.exit(0)
