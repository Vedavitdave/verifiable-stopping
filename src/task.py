"""Synthetic multi-step information-gathering task.

This stands in for a real agent task (medical diagnosis, KG fact-checking, math)
until the real environment is wired in. Its only job is to have a well-defined
*optimal stopping point* so we can measure whether a stopping policy finds it.

Model of success:
  - There are `n_features` clues; `n_informative` of them actually help.
  - Clues arrive one per step in a fixed (shuffled) order.
  - P(answer correct if you STOP after t clues) rises as informative clues
    accumulate, saturates once all informative clues are seen, then *slightly
    decays* — modelling the 'derailment' effect where extra irrelevant context
    hurts a transformer (a point made in both the CaRT and PRM literature).

The optimal stop point is roughly the first step at which the informative
clues saturate: stopping earlier loses accuracy, stopping later wastes steps
(and mildly hurts via decay).
"""
from __future__ import annotations
import numpy as np


class InfoGatheringTask:
    def __init__(self, n_features=12, n_informative=4, base=0.15, ceiling=0.90,
                 decay=0.015, rng=None):
        self.rng = rng or np.random.default_rng()
        self.n_features = n_features
        self.n_informative = n_informative
        self.base = base
        self.ceiling = ceiling
        self.decay = decay

        informative_ids = set(self.rng.choice(n_features, n_informative, replace=False))
        self.order = self.rng.permutation(n_features)
        # is_informative[t-1] == 1 if the clue revealed at step t is informative
        self.is_informative = np.array(
            [1 if fid in informative_ids else 0 for fid in self.order], dtype=int
        )

    def success_prob(self, t: int) -> float:
        """True P(correct) if the agent stops after observing t clues (t in 0..horizon)."""
        t = max(0, min(t, self.n_features))
        seen_informative = int(self.is_informative[:t].sum())
        frac = seen_informative / self.n_informative
        p = self.base + (self.ceiling - self.base) * frac
        if frac >= 1.0:
            extra = t - self.first_saturation_step()
            p -= self.decay * max(0, extra)
        return float(np.clip(p, 0.0, 1.0))

    def first_saturation_step(self) -> int:
        """First step index (1-based) at which all informative clues have been seen."""
        cum = np.cumsum(self.is_informative)
        if cum[-1] < self.n_informative:
            return self.n_features
        return int(np.argmax(cum >= self.n_informative)) + 1

    def optimal_stop(self, gamma: float) -> int:
        """The discounted-optimal stopping step given full knowledge (reference only)."""
        vals = [(gamma ** t) * self.success_prob(t) for t in range(1, self.n_features + 1)]
        return int(np.argmax(vals)) + 1

    @property
    def horizon(self) -> int:
        return self.n_features
