"""Termination policies -- selectable, so later experiments can compare them.

The loop ALWAYS enforces two things before consulting a policy, so no policy can
disable them:

    1. stop immediately on verifier PASS
    2. stop at the hard safety cap (default 20 evaluated candidates)

Everything else is the policy's call.

    fixed          legacy: stop after N evaluated candidates (N=5 reproduces the
                   budget that produced the 6,313-record corpus)
    stop_on_repeat stop the moment a normalised candidate hash repeats -- the free
                   baseline the learned policy has to beat
    saturation     DEFAULT: stop after N consecutive candidates with no measurable
                   improvement (N=5). "No measurable improvement" includes EQUAL and
                   INCOMPARABLE: an unknown is never counted as progress.
    learned        reserved; raises until a model is trained
    gbt            OPT-IN provisional development candidate (ace/gbt_live.py): pinned
                   history-only GBT, stop iff predicted chance of later success < 0.2.
                   Never the default; needs the run directory to read its own prefix.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol

HARD_CAP_DEFAULT = 20
SATURATION_N_DEFAULT = 5
LEGACY_FIXED_N = 5


@dataclass(frozen=True)
class TerminationDecision:
    stop: bool
    reason: Optional[str] = None

    @staticmethod
    def go() -> "TerminationDecision":
        return TerminationDecision(False, None)


class TerminationPolicy(Protocol):
    name: str
    def should_stop(self, ctx) -> TerminationDecision: ...
    def config(self) -> dict: ...


class FixedBudget:
    """Legacy/baseline only. Kept so the old fixed-5 arm stays expressible."""
    name = "fixed"

    def __init__(self, n: int = LEGACY_FIXED_N):
        self.n = n

    def should_stop(self, ctx) -> TerminationDecision:
        if ctx.iteration >= self.n:
            return TerminationDecision(True, f"fixed_budget_exhausted(n={self.n})")
        return TerminationDecision.go()

    def config(self) -> dict:
        return {"policy": self.name, "n": self.n}


class StopOnRepeat:
    """Stop as soon as the model regenerates a candidate it already tried."""
    name = "stop_on_repeat"

    def should_stop(self, ctx) -> TerminationDecision:
        if ctx.normalized_repeat:
            return TerminationDecision(True, "normalised_candidate_repeat")
        return TerminationDecision.go()

    def config(self) -> dict:
        return {"policy": self.name}


class Saturation:
    """Collect until the run stops making measurable progress.

    This is what 'data collection until saturation' means operationally: not a fixed
    trial count, but N consecutive EVALUATED candidates that fail to improve on the
    best structured outcome seen so far.
    """
    name = "saturation"

    def __init__(self, n_no_improvement: int = SATURATION_N_DEFAULT):
        self.n = n_no_improvement

    def should_stop(self, ctx) -> TerminationDecision:
        if ctx.no_improvement_streak >= self.n:
            return TerminationDecision(
                True, f"saturated(no_improvement_streak={ctx.no_improvement_streak}>=n={self.n})")
        return TerminationDecision.go()

    def config(self) -> dict:
        return {"policy": self.name, "n_no_improvement": self.n}


class LearnedPolicy:
    """Reserved slot. The reward model is NOT part of this phase."""
    name = "learned"

    def should_stop(self, ctx) -> TerminationDecision:
        raise NotImplementedError(
            "the learned termination policy is not built yet; this slot exists so the "
            "harness does not need changing when it is")

    def config(self) -> dict:
        return {"policy": self.name, "implemented": False}


def build(name: str, *, n: Optional[int] = None, trajectory_root=None) -> TerminationPolicy:
    if name == "fixed":
        return FixedBudget(n if n is not None else LEGACY_FIXED_N)
    if name == "stop_on_repeat":
        return StopOnRepeat()
    if name == "saturation":
        return Saturation(n if n is not None else SATURATION_N_DEFAULT)
    if name == "learned":
        return LearnedPolicy()
    if name == "gbt":
        if n is not None:
            raise ValueError("the gbt policy takes no --termination-n; its cutoff is pinned")
        from ace.gbt_live import GbtStopping      # imported only when explicitly selected
        return GbtStopping(trajectory_root=trajectory_root)
    raise KeyError(f"unknown termination policy {name!r}; "
                   "choose from fixed|stop_on_repeat|saturation|learned|gbt")


POLICY_NAMES = ("saturation", "fixed", "stop_on_repeat", "learned", "gbt")
