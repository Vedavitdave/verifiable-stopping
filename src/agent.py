"""Mock agent — a stand-in for the real Qwen agent until it is wired in.

At each step t it exposes the signals a stopping policy might consult:

  confidence          : DELIBERATELY MISCALIBRATED. It is a saturating function
                        of dialogue LENGTH, not of true information sufficiency.
                        This reproduces the exact spurious cue CaRT warns about
                        ("terminate when the conversation is long"). A good
                        stopping policy must NOT be fooled by it.
  answer              : an integer 'answer id' that keeps changing while info is
                        being gathered and stabilises once informative clues
                        saturate (a proxy for trajectory-stability / ES-CoT).
  true_success_prob   : ground-truth P(correct if stopped now). Available ONLY in
                        simulation (used by the oracle upper bound); a deployed
                        agent does NOT have this.

Later phases replace MockAgent with a real Qwen rollout while keeping this
interface, so the harness and policies stay unchanged.
"""
from __future__ import annotations
import numpy as np


class MockAgent:
    def __init__(self, task, rng=None):
        self.task = task
        self.rng = rng or np.random.default_rng()

    def confidence(self, t: int) -> float:
        # saturating in LENGTH — a spurious cue, on purpose
        return float(1.0 - np.exp(-0.35 * t))

    def answer(self, t: int) -> int:
        sat = self.task.first_saturation_step()
        return int(min(t, sat))  # stops changing once informative clues saturate

    def true_success_prob(self, t: int) -> float:
        return self.task.success_prob(t)

    def step_signals(self, t: int) -> dict:
        """The common per-step checkpoint record the whole project logs (Stage-2 schema)."""
        return {
            "step": t,
            "confidence": self.confidence(t),
            "answer": self.answer(t),
            "true_success_prob": self.true_success_prob(t),
            "value_estimate": None,   # filled by a value-based policy / P1 model
            "verifier_score": None,   # filled once the verifier (P2/P4) exists
        }
