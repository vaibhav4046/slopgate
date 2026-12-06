"""The judge-verdict seed: loader, source tagging, weight, fallbacks, and that the sampler still explores."""
import itertools
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

from slopgate.design import brief as B
from slopgate.design import genome as G
from slopgate.design import learn as L

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import seed_ledger_from_judging as S  # noqa: E402

def _genome():
    rng = random.Random(1)
    return G.random_genome(rng, "swiss")


class RowStore:
    """Captures rows the way FeedbackStore.add_many receives them."""

    def __init__(self, stats=None):
        self.rows, self._stats = [], stats or {}

    def add_many(self, created_at, build_id, rows):
        self.rows += [(build_id, k, r) for k, r in rows]

    def stats(self):
        return self._stats


def test_judged_rows_are_source_tagged_and_never_star_ratings():
    store = RowStore()
    ledger = L.TasteLedger(store)
    ledger.record_judged(_genome(), "finance", True)
    assert {b for b, _, _ in store.rows} == {"judge:blind-llm-judge"}
    keys = [k for _, k, _ in store.rows]
    assert "gjudge:blind-llm-judge" in keys and not any(k.startswith("grate:") for k in keys)
    assert ledger.judged == {"blind-llm-judge": 1} and ledger.rated == {}
    assert ledger.summary()["judged"] == 1


def test_a_verdict_weighs_a_third_of_a_star_rating():
    g = _genome()
    judged, rated = L.TasteLedger(), L.TasteLedger()
    judged.record_judged(g, None, True)
    rated.rate("x", g, 5)
    key = f"g:grid={g['grid']}"
    assert judged.stat(key) == {"n": L.JUDGE_WEIGHT, "sum": 5.0 * L.JUDGE_WEIGHT}
    assert rated.stat(key)["n"] == L.STAR_WEIGHT == 3 * L.JUDGE_WEIGHT
    loss, tie = L.TasteLedger(), L.TasteLedger()
    loss.record_judged(g, None, False)
    tie.record_judged(g, None, None)
    assert loss.mean(key) == 1 and tie.mean(key) == 3


def _seed_file(tmp_path, ledger):
    path = tmp_path / "seed.json"
    S.write_seed(ledger, {"verdicts": 2}, path, "half")
    return path


def test_seed_loads_as_a_prior_into_an_empty_ledger(tmp_path):
    g, src = _genome(), L.TasteLedger()
    src.record_judged(g, "finance", True)
    src.record_judged(g, "finance", False)
    path = _seed_file(tmp_path, src)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["source"] == "blind-llm-judge" and data["weight_per_verdict"] == L.JUDGE_WEIGHT
    ledger = L.TasteLedger(seed=path)
    key = f"g:lineage={g['lineage']}"
    assert ledger.stat(key) == src.stat(key) == {"n": 2, "sum": 6.0}
    assert ledger.seed == {"source": "blind-llm-judge", "verdicts": 2, "weight_per_verdict": 1}
    assert ledger.judged == {"blind-llm-judge": 2} and ledger.rated == {}


def test_seed_is_a_prior_on_top_of_real_rewards_and_never_written_to_the_store(tmp_path):
    g = _genome()
    src = L.TasteLedger()
    src.record_judged(g, None, True)
    path = _seed_file(tmp_path, src)
    key = f"g:lineage={g['lineage']}"
    store = RowStore({key: {"n": 3, "sum": 15.0}})
    ledger = L.TasteLedger(store, seed=path)
    assert ledger.seed is not None and ledger.judged == {"blind-llm-judge": 1}
    assert ledger.stat(key) == {"n": 4, "sum": 20.0}  # 3 real observations + 1 seed verdict
    assert store.rows == []  # nothing from the seed reaches the store


def test_missing_or_broken_seed_falls_back_to_an_empty_ledger(tmp_path):
    for path in (tmp_path / "nope.json", tmp_path / "bad.json"):
        if path.name == "bad.json":
            path.write_text("{not json", encoding="utf-8")
        ledger = L.TasteLedger(seed=path)
        assert ledger.seed is None and ledger.agg == {}
    rng = random.Random(3)
    assert L.sample_genome(rng, ["swiss"], L.TasteLedger(seed=tmp_path / "nope.json"))


def test_seed_path_env_and_off(monkeypatch):
    monkeypatch.delenv("SLOPGATE_TASTE_SEED_PATH", raising=False)
    assert L.seed_path() == str(L.SEED_PATH)
    monkeypatch.setenv("SLOPGATE_TASTE_SEED_PATH", "off")
    assert L.seed_path() is None


def test_parse_genome_reads_the_brief_line():
    text = ("genome_id x\nGenome: lineage organic | grid masonry-columns | type Hanken Grotesk + Figtree, minor-third "
            "scale, even leading | colour light/complement/none | motion glide | motif botanical | "
            "component tactile-switch | density airy\n")
    g = S.parse_genome(text)
    assert g["type"] == "Hanken Grotesk+Figtree/minor-third/even" and g["density"] == "airy" and list(g) == list(G.AXES)
    assert S.parse_genome(text.replace(" | density airy", "")) is None


def _entropy(counts):
    n = sum(counts.values())
    return -sum(c / n * math.log(c / n) for c in counts.values())


def test_shipped_seed_keeps_the_exploration_floor_and_anti_collapse():
    if not L.SEED_PATH.exists():
        return
    ledger = L.TasteLedger(seed=L.SEED_PATH)
    assert ledger.seed and ledger.seed["source"] == "blind-llm-judge" and L.EXPLORE_FLOOR >= 0.20
    rng = random.Random(9)
    grids = Counter(L.sample_genome(rng, ["swiss"], ledger)["grid"] for _ in range(400))
    k = len(G.allowed("swiss")["grid"])
    assert _entropy(grids) >= 0.9 * L.EXPLORE_FLOOR * math.log(k)
    seen = [B.design_brief("Build a landing page for a small sourdough bakery", ledger=ledger, salt=i)["genome"]
            for i in range(24)]
    close = sum(1 for a, c in itertools.combinations(seen, 2) if G.hamming(a, c) < L.MIN_HAMMING)
    assert close <= 2 and len({tuple(g.values()) for g in seen}) == 24


def test_seed_never_lifts_a_demoted_house_look_value(tmp_path):
    path = tmp_path / "seed.json"
    path.write_text(json.dumps({"source": "blind-llm-judge", "verdicts": 3, "weight_per_verdict": 1, "stats": {
        "g:motif=blobs": [10, 45.0],       # mostly wins: must not load
        "g:motif=glass": [10, 12.0],       # mostly losses: loads, keeps it demoted
        "g:motif=arcs": [10, 45.0],        # not a house-look value: loads
        "gd:food:motif=blobs": [4, 18.0],  # domain row for a demoted value: must not load
    }}), encoding="utf-8")
    led = L.TasteLedger(seed=path)
    assert led.stat("g:motif=blobs") is None
    assert led.stat("gd:food:motif=blobs") is None
    assert led.stat("g:motif=glass")["n"] == 10
    assert led.stat("g:motif=arcs")["n"] == 10
