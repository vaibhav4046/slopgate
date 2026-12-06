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
import random

from .directions import KEYS

EPSILON = 0.15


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
