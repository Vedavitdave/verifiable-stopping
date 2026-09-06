"""Structured ranking: PASS > compiled functional > compile failure, and the
deliberate refusal to order things that are not comparable."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ace.metrics import (  # noqa: E402
    Comparison, Metric, Tier, better_of, compare, is_improvement, metric_from_verify,
)


def vr(**kw):
    base = {"compile_ok": True, "sim_ran": True, "sim_timed_out": False,
            "passed": False, "mismatches": None, "mismatch_total": None}
    base.update(kw)
    return base


class MetricConstructionTest(unittest.TestCase):
    def test_compile_failure(self):
        m = metric_from_verify(vr(compile_ok=False, sim_ran=False))
        self.assertIs(m.tier, Tier.COMPILE_FAILURE)
        self.assertFalse(m.frac_comparable)

    def test_pass(self):
        m = metric_from_verify(vr(passed=True, mismatches=0, mismatch_total=100))
        self.assertIs(m.tier, Tier.PASS)

    def test_functional_fraction(self):
        m = metric_from_verify(vr(mismatches=25, mismatch_total=100))
        self.assertIs(m.tier, Tier.FUNCTIONAL)
        self.assertAlmostEqual(m.mismatch_frac, 0.25)
        self.assertTrue(m.frac_comparable)

    def test_timeout_is_functional_but_not_comparable(self):
        m = metric_from_verify(vr(sim_timed_out=True, mismatches=5, mismatch_total=10))
        self.assertIs(m.tier, Tier.FUNCTIONAL)
        self.assertFalse(m.frac_comparable)

    def test_missing_denominator_not_comparable(self):
        m = metric_from_verify(vr(mismatches=5, mismatch_total=None))
        self.assertFalse(m.frac_comparable)


class OrderingTest(unittest.TestCase):
    CF = Metric(Tier.COMPILE_FAILURE)
    F50 = Metric(Tier.FUNCTIONAL, 0.5, 100, 50)
    F20 = Metric(Tier.FUNCTIONAL, 0.2, 100, 20)
    F20_OTHER_TB = Metric(Tier.FUNCTIONAL, 0.2, 200, 40)
    P = Metric(Tier.PASS, 0.0, 100, 0)

    def test_tier_order(self):
        self.assertIs(compare(self.F50, self.CF), Comparison.BETTER)
        self.assertIs(compare(self.P, self.F20), Comparison.BETTER)
        self.assertIs(compare(self.CF, self.P), Comparison.WORSE)

    def test_compile_to_compile_is_incomparable(self):
        """A different compile error is not a better compile error."""
        self.assertIs(compare(self.CF, self.CF), Comparison.INCOMPARABLE)

    def test_fraction_order_within_same_denominator(self):
        self.assertIs(compare(self.F20, self.F50), Comparison.BETTER)
        self.assertIs(compare(self.F50, self.F20), Comparison.WORSE)
        self.assertIs(compare(self.F20, self.F20), Comparison.EQUAL)

    def test_different_denominators_never_compared(self):
        """Raw counts across different testbench totals must not be ordered."""
        self.assertIs(compare(self.F20_OTHER_TB, self.F20), Comparison.INCOMPARABLE)

    def test_none_is_incomparable(self):
        self.assertIs(compare(None, self.F20), Comparison.INCOMPARABLE)
        self.assertIs(compare(self.F20, None), Comparison.INCOMPARABLE)

    def test_is_improvement_rejects_equal_and_incomparable(self):
        self.assertTrue(is_improvement(self.F20, self.F50))
        self.assertFalse(is_improvement(self.F20, self.F20))            # EQUAL
        self.assertFalse(is_improvement(self.CF, self.CF))              # INCOMPARABLE
        self.assertFalse(is_improvement(self.F20_OTHER_TB, self.F20))   # INCOMPARABLE

    def test_better_of_keeps_incumbent_when_incomparable(self):
        self.assertIs(better_of(self.F20, self.F20_OTHER_TB), self.F20)
        self.assertIs(better_of(self.F50, self.F20), self.F20)
        self.assertIs(better_of(None, self.CF), self.CF)


if __name__ == "__main__":
    unittest.main()
