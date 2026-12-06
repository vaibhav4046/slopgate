"""Taste judge: an L2 logistic regression that scores how much a page resembles the labelled slop pages
versus the labelled respected product pages. Pure Python at runtime (no numpy, no network).

It is a statistical resemblance score on static-HTML features, not a judgment of beauty or creativity.
See docs/TASTE-MODEL.md for the data, labels, metrics and limits.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from slopgate.taste.features import MIN_WORDS, extract

MODEL_PATH = Path(__file__).resolve().parents[2] / "data" / "taste" / "model.json"
TOP_REASONS = 5


@lru_cache(maxsize=1)
def load_model(path: str | None = None) -> dict:
    m = json.loads(Path(path or MODEL_PATH).read_text(encoding="utf8"))
    if not m.get("features") or "bias" not in m:
        raise ValueError(f"taste model at {path or MODEL_PATH} has no features/bias")
    return m


def predict_features(feats: dict[str, float], model: dict | None = None) -> tuple[float, list[dict]]:
    """p_slop and per-feature contributions (logit units, + = toward slop) for an extracted feature dict."""
    m = model or load_model()
    clip = m["clip"]
    contribs = []
    logit = m["bias"]
    for f in m["features"]:
        value = float(feats.get(f["name"], 0.0))
        z = max(-clip, min(clip, (value - f["mean"]) / f["std"]))
        effect = f["weight"] * z
        logit += effect
        contribs.append({"feature": f["name"], "value": round(value, 4), "effect": round(effect, 4)})
    p = 1.0 / (1.0 + math.exp(-logit)) if logit > -700 else 0.0
    contribs.sort(key=lambda c: (-abs(c["effect"]), c["feature"]))
    return p, contribs


def taste_score(html: str) -> dict:
    """Score one HTML page. 100 = resembles the crafted set, 0 = resembles the slop set.

    top_reasons: largest contributions; effect > 0 pushes toward slop, < 0 toward crafted.
    in_domain is False when the static HTML has fewer than MIN_WORDS words (script shell): the
    model never saw such pages, so treat the score as meaningless there.
    """
    if not isinstance(html, str):
        raise TypeError("taste_score expects an HTML string")
    m = load_model()
    feats = extract(html)
    p, contribs = predict_features(feats, m)
    return {
        "p_slop": round(p, 4),
        "score": int(round(100 * (1 - p))),
        "top_reasons": contribs[:TOP_REASONS],
        "in_domain": round(math.expm1(feats["log_words"])) >= MIN_WORDS,
        "model": {"version": m["version"], "n_train": m["n_train"], "auc_heldout": m["metrics"]["heldout"]["auc"]},
    }
