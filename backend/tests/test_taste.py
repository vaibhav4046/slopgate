"""Taste model: feature extraction, runtime scorer, shipped weights, and a pinned held-out AUC."""
import json
import time
from pathlib import Path

import pytest
from slopgate.taste import MODEL_PATH, load_model, predict_features, taste_score
from slopgate.taste.features import MARKER_IDS, extract

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "backend" / "data" / "taste" / "dataset.json"
FICTIONAL = ROOT / "examples" / "slop-to-premium" / "before" / "zenflow.html"

HAND = """<!doctype html><html lang="en"><head><meta name="description" content="x">
<style>body{font-family:"Inter",sans-serif;color:#111111} .hero{background:linear-gradient(90deg,#7c3aed,#c084fc)}</style>
</head><body><h1>Unlock the power of notes!</h1><h3>Skipped a level</h3>
<p>Get started today. Learn more about the most powerful, seamless tool!</p>
<img src="a.png" alt=""><img src="b.png" alt="A chart of weekly sign-ups"></body></html>"""


def test_hand_fixture_features():
    f = extract(HAND)
    assert f["h1_count"] == 1 and f["heading_skips"] == 1
    assert f["alt_coverage"] == 0.5 and f["has_lang"] == 1 and f["has_meta_description"] == 1 and f["has_og_image"] == 0
    assert f["violet_gradient"] == 1 and f["primary_font_overused"] == 1 and f["distinct_fonts"] == 1
    assert f["m:purple-gradient"] == 1 and f["m:identical-hero"] == 1
    assert f["buzz_per100w"] > 0 and f["generic_cta_per100w"] > 0 and f["superlative_per100w"] > 0
    assert f["exclaim_per100w"] > 0
    assert f["n_markers"] == sum(f[f"m:{m}"] for m in MARKER_IDS)


def test_fictional_slop_fixture_features():
    f = extract(FICTIONAL.read_text(encoding="utf8"))
    assert f["n_markers"] >= 3
    assert 0 < f["text_markup_ratio"] < 1


def test_empty_and_plain_inputs():
    for html in ("", "<html></html>", "just words"):
        f = extract(html)
        assert all(isinstance(v, float) for v in f.values())
        assert f["n_markers"] == 0 or html == "just words"


def test_deterministic():
    html = FICTIONAL.read_text(encoding="utf8")
    assert extract(html) == extract(html)
    assert taste_score(html) == taste_score(html)


@pytest.mark.parametrize("html", ["", HAND, "<p>" + "word " * 50000 + "</p>", "<div>" * 20000],
                         ids=["empty", "hand", "huge-text", "deep-nesting"])
def test_bounds_and_shape(html):
    r = taste_score(html)
    assert 0.0 <= r["p_slop"] <= 1.0 and isinstance(r["score"], int) and 0 <= r["score"] <= 100
    assert len(r["top_reasons"]) == 5 and all({"feature", "value", "effect"} <= set(x) for x in r["top_reasons"])
    assert set(r["model"]) == {"version", "n_train", "auc_heldout"}


def test_rejects_non_string():
    with pytest.raises(TypeError):
        taste_score(None)


def test_shipped_model_loads_and_matches_extractor():
    m = load_model()
    assert MODEL_PATH.is_file() and m["n_train"] >= 100
    names = set(extract(HAND))
    assert {f["name"] for f in m["features"]} <= names
    assert all(f["std"] > 0 for f in m["features"])
    assert 0.5 < m["metrics"]["heldout"]["auc"] <= 1.0


def test_heldout_auc_regression():
    """Re-score the stored held-out features with the shipped weights; AUC must not fall below the reported one - 0.02."""
    ds = json.loads(DATASET.read_text(encoding="utf8"))
    test = [r for r in ds["rows"] if r["split"] == "test"]
    pos = [predict_features(r["features"])[0] for r in test if r["label"] == "slop"]
    neg = [predict_features(r["features"])[0] for r in test if r["label"] == "crafted"]
    pairs = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    auc = pairs / (len(pos) * len(neg))
    assert auc >= load_model()["metrics"]["heldout"]["auc"] - 0.02


def test_no_train_test_overlap_and_no_raw_html_stored():
    ds = json.loads(DATASET.read_text(encoding="utf8"))
    urls = {s: {r["url"] for r in ds["rows"] if r["split"] == s} for s in ("train", "test")}
    assert not urls["train"] & urls["test"]
    assert all(set(r) <= {"name", "url", "label", "source_set", "fetch_date", "split", "baseline_slop_score",
                          "baseline_band", "features"} for r in ds["rows"])


def test_speed_on_500kb_page():
    """Guard against pathological slow-downs. This page is 500 KB of dense visible copy (a worst case: real 500 KB
    homepages are mostly script and are measured in docs/TASTE-MODEL.md); the bound is loose so a busy box does not flake."""
    block = FICTIONAL.read_text(encoding="utf8")
    html = block * (500_000 // len(block) + 1)
    taste_score(html)  # warm caches
    t = time.perf_counter()
    taste_score(html)
    assert time.perf_counter() - t < 1.5
