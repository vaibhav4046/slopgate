"""The grown set: the locked test rows stay out of training, and the published numbers rebuild."""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "backend" / "data" / "taste"
sys.path.insert(0, str(ROOT / "scripts"))
import taste_eval  # noqa: E402
import taste_expand  # noqa: E402

ROWS = json.loads((DATA / "dataset-v2.json").read_text(encoding="utf8"))["rows"]


def test_old_rows_are_unchanged_and_new_rows_split_by_host_hash():
    old = json.loads((DATA / "dataset.json").read_text(encoding="utf8"))["rows"]
    assert [{k: v for k, v in r.items() if k != "cohort"} for r in ROWS if r["cohort"] == "v1"] == old
    new = [r for r in ROWS if r["cohort"] == "v2"]
    assert new and all(r["split"] == taste_expand.split_of(r["name"]) for r in new)


def test_no_host_is_in_both_train_and_locked_test():
    hosts = {s: {taste_expand.host_of(r["url"]) for r in ROWS if r["split"] == s} for s in ("train", "test")}
    assert hosts["test"] and not hosts["train"] & hosts["test"]


def test_model_v2_was_fitted_on_training_rows_only():
    """The stored standardisation means are exactly the training-row means, so no locked row went into them."""
    model = json.loads((DATA / "model-v2.json").read_text(encoding="utf8"))
    train = [r for r in ROWS if r["split"] == "train"]
    assert model["n_train"] == len(train)
    for f in model["features"]:
        assert abs(statistics.fmean(r["features"][f["name"]] for r in train) - f["mean"]) < 1e-5, f["name"]


def test_eval_command_rebuilds_the_committed_numbers():
    assert taste_eval.run() == json.loads((DATA / "locked-eval.json").read_text(encoding="utf8"))
