"""Choosing a design direction from user feedback: a small bandit, not model training.

Algorithm (all of it; ~25 lines below):

  1. Each direction is an arm. User feedback for an arm is (n, sum): how many
     ratings it got and their sum, ratings 1-5. mean = sum / n.
  2. A rating is mapped to a Bernoulli-style outcome p = (mean - 1) / 4 in 0..1,
     so an arm's posterior is Beta(1 + n*p, 1 + n*(1 - p)). With no feedback
     that is Beta(1, 1), the uniform distribution: every arm is equally likely.
  3. Thompson sampling: draw one number from every arm's Beta and take the
     largest. Arms with a higher mean rating win more often (exploit); arms
     with few ratings have wide posteriors and still win sometimes (explore).
  4. On top of that, with probability EPSILON the draw is replaced by a uniform
     pick, so a direction that got one unlucky rating is never starved.
  5. Re-roll: variation v runs this draw for steps 0..v. At step v the last
     (K - 1) picks are excluded, so a re-roll never repeats the previous
     direction and cycles through all K directions before repeating one.

The random stream for a step is seeded with sha256(f"{rng_seed}|{name}|{step}"),
so the result is a pure function of (name, weights, variation, rng_seed).
"""
from __future__ import annotations

import hashlib
import json
import random
import time
from collections import deque
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

from . import genome as G
from .directions import KEYS

EPSILON = 0.15  # the page-rebuild directions; the genome sampler below has its own, higher floor


def _rng(rng_seed, name: str, step: int) -> random.Random:
    return random.Random(int(hashlib.sha256(f"{rng_seed}|{name}|{step}".encode()).hexdigest(), 16))


def _posterior(stat: dict | None) -> tuple[float, float]:
    n = max(0, int((stat or {}).get("n", 0) or 0))
    if not n:
        return 1.0, 1.0
    mean = min(5.0, max(1.0, float(stat["sum"]) / n))
    p = (mean - 1) / 4
    return 1 + n * p, 1 + n * (1 - p)


def _draw(rng: random.Random, weights: dict, candidates: list[str]) -> str:
    if rng.random() < EPSILON:
        return rng.choice(candidates)
    samples = {k: rng.betavariate(*_posterior(weights.get(k))) for k in candidates}
    return max(candidates, key=lambda k: (samples[k], k))


def pick_direction(name: str, weights: dict | None = None, variation: int = 0, rng_seed=0) -> str:
    """Return a direction key. Deterministic in its inputs (see module docstring)."""
    weights = weights or {}
    picks: list[str] = []
    for step in range(max(0, int(variation)) + 1):
        recent = picks[-(len(KEYS) - 1):] if step else []
        candidates = [k for k in KEYS if k not in recent]
        picks.append(_draw(_rng(rng_seed, name, step), weights, candidates))
    return picks[-1]


# ================================================================ taste genomes (design_brief)
# Two loops. Inner: check_site logs each pass's finding count per genome id. Outer: every check score and every
# star rating becomes a 1-5 reward for each axis value of the genome, each co-occurring value pair (synergy) and
# each value within the product's domain. Sampling is Thompson draws over those Beta posteriors, with:
#   - an exploration floor: each axis is drawn uniformly with probability EXPLORE_FLOOR;
#   - diversity decay: no arm counts more than N_CAP observations, so a winner never becomes a certainty;
#   - anti-collapse: of K bandit-guided candidates, ones within MIN_HAMMING axes of any of the last HISTORY
#     genomes are rejected, and the least similar survivor (Jaccard over axis-value features) is emitted;
#   - hard negative priors: values that produce the generated-page house look start with pseudo low ratings.
EXPLORE_FLOOR = 0.20
HISTORY = 24
MIN_HAMMING = 3
CANDIDATES = 8
N_CAP = 40
STAR_WEIGHT = 3  # a human rating counts three times a check score
# Blind LLM-judge verdicts (scripts/seed_ledger_from_judging.py): one verdict is one observation, a third of a
# human star rating. A win is rating 5, a loss 1, a tie 3 (half a win). They are not human ratings.
JUDGE_WEIGHT = 1
JUDGE_SOURCE = "blind-llm-judge"
SEED_PATH = Path(__file__).resolve().parents[2] / "data" / "taste-seed.json"
_REWARD_KINDS = ("g", "g2", "gd")


def seed_path() -> str | None:
    """SLOPGATE_TASTE_SEED_PATH, default data/taste-seed.json; "off" disables the seed."""
    from ..config import env
    value = env("TASTE_SEED_PATH")
    if value and value.lower() in ("off", "none", "0"):
        return None
    return value or str(SEED_PATH)
# (axis, value pattern, pseudo-observations at rating 1): the house look's ingredients start demoted
HARD_NEGATIVE = (("type", "Instrument Serif+*", 3), ("type", "Playfair Display+*", 2), ("type", "Cormorant Garamond+*", 1),
                 ("colour", "light/single-accent/grain", 3), ("colour", "light/*/grain", 1),
                 ("component", "soft-block", 2), ("component", "gel-capsule", 1), ("motif", "glass", 2), ("motif", "blobs", 1))


@lru_cache(maxsize=None)
def _prior(axis: str, value: str) -> int:
    return sum(n for a, pat, n in HARD_NEGATIVE if a == axis and fnmatchcase(value, pat))


def _seed_would_lift_house_look(key: str, n: int, total: float) -> bool:
    """LLM-judge seed rows may not raise a value the anti-slop priors demote (e.g. motif=blobs): a page can win
    a blind vote for other reasons, and the house look must stay demoted. Losses on those values still load."""
    kind, _, rest = key.partition(":")
    if kind == "gd":
        rest = rest.partition(":")[2]
    if kind not in ("g", "gd") or "=" not in rest or n <= 0:
        return False
    axis, _, value = rest.partition("=")
    return _prior(axis, value) > 0 and total / n > 3.0


def _capped(stat: dict | None) -> dict | None:
    if not stat or stat.get("n", 0) <= N_CAP:
        return stat
    k = N_CAP / stat["n"]
    return {"n": N_CAP, "sum": stat["sum"] * k}


class TasteLedger:
    """Rewards, pass logs and recent history for genomes. Aggregates live in memory; when a store is given
    (FeedbackStore: the feedback table in production, memory or a JSON file locally) every row is also written
    there, and the ledger reloads its aggregates from it at start."""

    def __init__(self, store=None, seed=None):
        self.store = store
        self.agg: dict[str, list[float]] = {}
        self.history: deque = deque(maxlen=HISTORY)
        self.emitted: set[str] = set()
        self.domains: dict[str, str] = {}
        self.passes: dict[str, list[int]] = {}
        self.rated: dict[str, int] = {}
        self.found: dict[str, int] = {}
        self.judged: dict[str, int] = {}
        self.seed: dict | None = None
        self._seed_path = seed
        self._synced = time.monotonic()
        if store is not None:
            try:
                for key, s in store.stats().items():
                    self._load(key, int(s["n"]), float(s["sum"]))
            except Exception:  # noqa: BLE001 - a broken store means "start empty", never a crash
                pass
        # The seed is a low-weight prior held in memory only: it is added on top of the stored rewards at start
        # and never written to the store, so it cannot be double-counted across restarts. Real rewards keep
        # accumulating on top of it (a verdict weighs a third of a star rating).
        if seed:
            self.seed = self._load_seed(seed)

    def sync(self, min_gap: float = 2.0) -> bool:
        """Re-read the store: on serverless hosting another instance may have issued a brief, rated it or logged a
        check pass since this one started. Throttled to one read per min_gap seconds; a store that fails keeps
        what this instance already knows. True when it re-read."""
        if self.store is None or time.monotonic() - self._synced < min_gap:
            return False
        self._synced = time.monotonic()
        try:
            rows = list(self.store.stats().items())
        except Exception:  # noqa: BLE001 - keep what we have
            return False
        self.agg, self.emitted, self.passes = {}, set(), {}
        self.rated, self.found, self.judged = {}, {}, {}
        for key, st in rows:
            self._load(key, int(st["n"]), float(st["sum"]))
        if self._seed_path:
            self.seed = self._load_seed(self._seed_path)
        return True

    def _load_seed(self, path) -> dict | None:
        """Load a taste-seed.json (scripts/seed_ledger_from_judging.py) into memory. Missing or broken: None."""
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            rows = [(k, int(v[0]), float(v[1])) for k, v in data["stats"].items()
                    if k.partition(":")[0] in (*_REWARD_KINDS, "gjudge")]
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            return None
        for key, n, total in rows:
            if _seed_would_lift_house_look(key, n, total):
                continue
            self._load(key, n, total)
        return {"source": data.get("source"), "verdicts": data.get("verdicts"),
                "weight_per_verdict": data.get("weight_per_verdict")}

    def _load(self, key: str, n: int, total: float) -> None:
        kind, _, rest = key.partition(":")
        if kind in ("g", "g2", "gd"):
            slot = self.agg.setdefault(key, [0, 0.0])
            slot[0] += n
            slot[1] += total
        elif kind == "gemit":
            self.emitted.add(rest)
        elif kind == "gfind":
            self.found[rest] = self.found.get(rest, 0) + n
        elif kind == "grate":
            self.rated[rest] = self.rated.get(rest, 0) + n
        elif kind == "gjudge":
            self.judged[rest] = self.judged.get(rest, 0) + n
        elif kind == "gpass":
            gid, _, tail = rest.partition(":")
            k, _, f = tail.partition(":")
            if k.isdigit() and f.isdigit():
                lst = self.passes.setdefault(gid, [])
                lst.extend([-1] * (int(k) + 1 - len(lst)))
                lst[int(k)] = int(f)

    def _write(self, build_id: str, rows: list[tuple[str, int]]) -> None:
        for key, rating in rows:
            self._load(key, 1, rating)
        if self.store is not None:
            from .. import builds
            if hasattr(self.store, "add_many"):
                self.store.add_many(builds.now_iso(), build_id, rows)
            else:
                for key, rating in rows:
                    self.store.add(builds.now_iso(), build_id, key, rating)

    # ---- events
    def emit(self, gid: str, genome: dict, domain: str | None = None) -> None:
        self.history.append(genome)
        if domain:
            self.domains[gid] = domain
        self._write(gid, [(f"gemit:{gid}", 1)])

    def reward(self, gid: str, genome: dict, rating: int, weight: int = 1, domain: str | None = None) -> None:
        rating = max(1, min(5, int(rating)))
        domain = domain or self.domains.get(gid)
        keys = [f"g:{k}" for k in G.value_keys(genome)] + [f"g2:{k}" for k in G.pair_keys(genome)]
        keys += [f"gd:{domain}:{k}" for k in G.value_keys(genome)] if domain else []
        self._write(gid, [(k, rating) for k in keys for _ in range(weight)])

    def rate(self, gid: str, genome: dict, stars: int) -> None:
        self.reward(gid, genome, stars, STAR_WEIGHT)
        self._write(gid, [(f"grate:{gid}", max(1, min(5, int(stars))))])

    def record_judged(self, genome: dict, domain: str | None, won: bool | None, source: str = JUDGE_SOURCE) -> None:
        """One blind judge verdict on a page built from `genome`: won True/False, None for a tie. Weighted
        JUDGE_WEIGHT; its rows carry build id `judge:{source}` and one `gjudge:{source}` row, never `grate`."""
        rating = 3 if won is None else 5 if won else 1
        tag = f"judge:{source}"
        self.reward(tag, genome, rating, JUDGE_WEIGHT, domain)
        self._write(tag, [(f"gjudge:{source}", rating)])

    def log_pass(self, gid: str, findings: int) -> int:
        """Record one check_site pass; returns its number (0 for the first check of this genome)."""
        n = len(self.passes.get(gid, []))
        self._write(gid, [(f"gpass:{gid}:{n}:{max(0, int(findings))}", 1)])
        return n

    def record_findings(self, gid: str, rule_ids: list[str]) -> None:
        if rule_ids:
            self._write(gid, [(f"gfind:{r}", 1) for r in dict.fromkeys(rule_ids)])

    def top_findings(self, n: int = 6) -> list[tuple[str, int]]:
        return sorted(self.found.items(), key=lambda x: (-x[1], x[0]))[:n]

    # ---- reading
    def stat(self, key: str) -> dict | None:
        s = self.agg.get(key)
        return {"n": s[0], "sum": s[1]} if s else None

    def value_stat(self, axis: str, value: str) -> dict | None:
        """Posterior input for one value: its record plus its hard negative prior, capped (diversity decay)."""
        s = self.stat(f"g:{axis}={value}") or {"n": 0, "sum": 0.0}
        pn = _prior(axis, value)
        s = {"n": s["n"] + pn, "sum": s["sum"] + pn}
        return _capped(s) if s["n"] else None

    def mean(self, key: str) -> float | None:
        s = self.agg.get(key)
        return s[1] / s[0] if s and s[0] else None

    def summary(self) -> dict:
        firsts = [p[0] for p in self.passes.values() if p and p[0] >= 0]
        lasts = [p[-1] for p in self.passes.values() if p and p[-1] >= 0]
        pairs = sorted(((k[3:], v[0], v[1] / v[0]) for k, v in self.agg.items() if k.startswith("g2:") and v[0] >= 3),
                       key=lambda x: (-x[2], -x[1], x[0]))[:5]
        return {"space_size": space_size(), "builds": len(self.emitted), "checked": len(self.passes),
                "rated": len(self.rated), "judged": sum(self.judged.values()), "seed": self.seed,
                "checks_total": sum(len(p) for p in self.passes.values()),
                "findings_first_pass_mean": round(sum(firsts) / len(firsts), 2) if firsts else None,
                "findings_last_pass_mean": round(sum(lasts) / len(lasts), 2) if lasts else None,
                "top_synergies": [{"pair": k, "n": n, "mean_rating": round(m, 2)} for k, n, m in pairs],
                "explore_floor": EXPLORE_FLOOR, "history": HISTORY, "min_hamming": MIN_HAMMING}


@lru_cache(maxsize=1)
def space_size() -> int:
    return G.compute_taste_space_size()


def _chooser(rng: random.Random, ledger: TasteLedger | None, domain: str | None):
    def stat_of(axis: str, v: str) -> dict | None:
        if ledger is not None:
            return ledger.value_stat(axis, v)
        pn = _prior(axis, v)
        return {"n": pn, "sum": float(pn)} if pn else None

    def score(axis: str, v: str, chosen: dict) -> float:
        s = rng.betavariate(*_posterior(stat_of(axis, v)))
        if ledger is None:
            return s
        if domain:
            d = _capped(ledger.stat(f"gd:{domain}:{axis}={v}"))
            if d:
                s += 0.5 * (rng.betavariate(*_posterior(d)) - 0.5)
        for other, ov in chosen.items():
            a, b = sorted([f"{axis}={v}", f"{other}={ov}"], key=lambda k: G.AXES.index(k.split("=")[0]))
            p = _capped(ledger.stat(f"g2:{a}|{b}"))
            if p:
                s += 0.25 * (rng.betavariate(*_posterior(p)) - 0.5)
        return s

    def choose(axis: str, values: list[str], chosen: dict) -> str:
        if rng.random() < EXPLORE_FLOOR:
            return rng.choice(values)
        scores = {v: score(axis, v, chosen) for v in values}
        return max(values, key=lambda v: (scores[v], v))
    return choose


def sample_genome(rng: random.Random, lineages: list[str], ledger: TasteLedger | None = None, domain: str | None = None,
                  fixed: dict | None = None, narrow=None) -> dict:
    """One genome: K Thompson-guided candidates, anti-collapse filter against recent history, least similar wins."""
    choose = _chooser(rng, ledger, domain)
    history = list(ledger.history) if ledger else []
    cands: list[dict] = []
    for _ in range(CANDIDATES * 4):
        lineage = choose("lineage", list(lineages), {})
        g = G.random_genome(rng, lineage, choose, fixed, narrow)
        if g and g not in cands:
            cands.append(g)
        if len(cands) >= CANDIDATES:
            break
    if not cands:
        raise ValueError("no valid genome for these constraints")
    far = [g for g in cands if all(G.hamming(g, h) >= MIN_HAMMING for h in history)] or cands
    return min(far, key=lambda g: max((G.jaccard(g, h) for h in history), default=0.0))
