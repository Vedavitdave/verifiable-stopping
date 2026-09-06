"""Structured outcome ranking for candidate comparison.

WHY A TIER AND NOT A NUMBER
---------------------------
A single scalar that mixes compile errors with functional mismatch counts is
meaningless: "3 compile errors" and "3 mismatches" are not points on one axis,
and mismatch COUNTS are not comparable across testbenches with different sample
totals. So ranking is structured:

    PASS  >  compiled functional result  >  compile failure

and within compiled functional results we compare the mismatch FRACTION, and
only when both denominators are present, non-zero and equal. Anything else is
INCOMPARABLE, which the caller must treat as "no measurable improvement" rather
than inventing progress.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from enum import IntEnum
from typing import Any, Optional


class Tier(IntEnum):
    """Coarse outcome class. Higher is strictly better, always comparable."""
    COMPILE_FAILURE = 0
    FUNCTIONAL = 1          # compiled and ran (or timed out) but did not pass
    PASS = 2


class Comparison(IntEnum):
    WORSE = -1
    EQUAL = 0
    BETTER = 1
    INCOMPARABLE = 2        # deliberately NOT an ordering


@dataclass(frozen=True)
class Metric:
    """The outcome of one evaluated candidate, in comparable form."""
    tier: Tier
    mismatch_frac: Optional[float] = None
    sample_total: Optional[int] = None
    mismatches: Optional[int] = None
    sim_timed_out: bool = False

    @property
    def frac_comparable(self) -> bool:
        """True only when the fraction is meaningful for THIS candidate.

        A timeout produces no trustworthy count even when some output was seen,
        and a zero/absent denominator cannot form a fraction.
        """
        return (
            self.tier is Tier.FUNCTIONAL
            and not self.sim_timed_out
            and self.sample_total is not None
            and self.sample_total > 0
            and self.mismatch_frac is not None
        )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["tier"] = int(self.tier)
        d["tier_name"] = self.tier.name
        d["frac_comparable"] = self.frac_comparable
        return d


def metric_from_verify(verify_result: dict) -> Metric:
    """Build a Metric from verilog_pipeline.compile_and_simulate()'s dict.

    Uses only keys that function actually returns, so the two cannot drift apart
    silently: compile_ok, sim_ran, sim_timed_out, passed, mismatches, mismatch_total.
    """
    if not verify_result.get("compile_ok"):
        return Metric(tier=Tier.COMPILE_FAILURE)

    if verify_result.get("passed"):
        return Metric(tier=Tier.PASS, mismatch_frac=0.0,
                      sample_total=verify_result.get("mismatch_total"),
                      mismatches=verify_result.get("mismatches"))

    mis = verify_result.get("mismatches")
    tot = verify_result.get("mismatch_total")
    frac = (mis / tot) if (mis is not None and tot) else None
    return Metric(
        tier=Tier.FUNCTIONAL,
        mismatch_frac=frac,
        sample_total=tot,
        mismatches=mis,
        sim_timed_out=bool(verify_result.get("sim_timed_out")),
    )


def compare(new: Optional[Metric], ref: Optional[Metric]) -> Comparison:
    """Order `new` against `ref`. INCOMPARABLE is a real answer, not a failure."""
    if new is None or ref is None:
        return Comparison.INCOMPARABLE

    if new.tier != ref.tier:
        return Comparison.BETTER if new.tier > ref.tier else Comparison.WORSE

    if new.tier is Tier.PASS:
        return Comparison.EQUAL

    # Two compile failures carry no ordering: "different error" is not "better".
    if new.tier is Tier.COMPILE_FAILURE:
        return Comparison.INCOMPARABLE

    # Two functional results. Fractions only, and only against the same denominator
    # -- a different sample_total means a different testbench shape.
    if not (new.frac_comparable and ref.frac_comparable):
        return Comparison.INCOMPARABLE
    if new.sample_total != ref.sample_total:
        return Comparison.INCOMPARABLE

    if new.mismatch_frac < ref.mismatch_frac:
        return Comparison.BETTER
    if new.mismatch_frac > ref.mismatch_frac:
        return Comparison.WORSE
    return Comparison.EQUAL


def is_improvement(new: Optional[Metric], ref: Optional[Metric]) -> bool:
    """Strict improvement. INCOMPARABLE and EQUAL are both 'no measurable
    improvement' -- never invent progress out of an unknown."""
    return compare(new, ref) is Comparison.BETTER


def better_of(a: Optional[Metric], b: Optional[Metric]) -> Optional[Metric]:
    """Pick the better of two metrics; on INCOMPARABLE keep the incumbent `a`."""
    if a is None:
        return b
    if b is None:
        return a
    return b if compare(b, a) is Comparison.BETTER else a
