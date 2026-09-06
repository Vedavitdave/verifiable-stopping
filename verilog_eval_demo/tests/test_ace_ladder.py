"""The deterministic ladder is MONOTONIC.

The first live validation run exposed a memoryless policy oscillating
reset_resample -> reason_then_generate -> reset_resample, because it keyed on
`latest_action`. Escalation state now lives in the context and never decreases.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ace import actions as A                          # noqa: E402
from ace import termination as T                      # noqa: E402
from ace.context import AgentContext                  # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy # noqa: E402
from ace.metrics import metric_from_verify            # noqa: E402
from tests.test_ace_context import compile_fail, functional, passing  # noqa: E402


def coord(**kw):
    kw.setdefault("termination", T.Saturation(99))     # keep runs alive for the test
    kw.setdefault("hard_cap", 99)
    return Coordinator(AgentContext(problem_id="P", spec="s", interface="i"), **kw)


def step(c, verify, *, h=None):
    """One full cycle: decide -> (pretend to act) -> observe. Returns the decision."""
    d = c.decide()
    c.ctx.iteration += 1
    it = c.ctx.iteration
    c.observe_evaluation(
        action=d.action, candidate=f"c{it}", candidate_path=f"c{it}.v",
        verify_result=verify, metric=metric_from_verify(verify),
        hash_norm=h or f"h{it}", hash_exact=h or f"h{it}",
    )
    return d


class MonotonicityTest(unittest.TestCase):
    def test_rung_never_decreases_over_a_long_run(self):
        c = coord()
        rungs = []
        step(c, functional(50))                        # initial_generation
        for i in range(25):
            d = step(c, functional(50), h=f"x{i}")     # never improves -> escalates
            rungs.append(d.rung)
        self.assertEqual(rungs, sorted(rungs), f"rung decreased: {rungs}")
        self.assertEqual(c.ctx.current_rung, 2)
        self.assertEqual(c.ctx.highest_rung_reached, 2)

    def test_rung_never_decreases_even_when_a_later_candidate_improves(self):
        """An improvement resets the streak but must NOT walk the rung back."""
        c = coord()
        step(c, functional(50))
        for _ in range(4):
            step(c, functional(50))                    # climb to rung 2
        self.assertEqual(c.ctx.current_rung, 2)
        rung_before = c.ctx.current_rung
        step(c, functional(5))                         # big improvement
        self.assertEqual(c.ctx.no_improvement_streak, 0)
        self.assertGreaterEqual(c.ctx.current_rung, rung_before)
        self.assertEqual(c.decide().rung, 2)

    def test_never_returns_to_rung_zero(self):
        c = coord()
        step(c, functional(50))
        step(c, functional(50)); step(c, functional(50))
        self.assertGreaterEqual(c.ctx.current_rung, 1)
        for _ in range(6):
            step(c, functional(1))                     # improving every time
            self.assertGreaterEqual(c.ctx.current_rung, 1)


class RungEntryTest(unittest.TestCase):
    def test_entering_rung_one_runs_reset_once_then_repairs(self):
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=2))
        step(c, functional(50))                        # it1 initial
        step(c, functional(50))                        # it2 repair, streak 1
        d = step(c, functional(50))                    # it3 repair, streak 2 -> escalate
        self.assertEqual(d.action, A.RepairInPlace.name)
        self.assertEqual(c.ctx.current_rung, 1)

        d = step(c, functional(50))                    # it4: ENTERS rung 1
        self.assertEqual(d.action, A.ResetResample.name)
        self.assertEqual(d.rung, 1)

    def test_reset_is_not_repeated_merely_for_staying_at_rung_one(self):
        """The bug being prevented: reset re-firing every turn while at rung 1."""
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=99,
                                             escalate_on_repeat=False))
        step(c, functional(50))
        c.ctx.current_rung = 1                          # sit at rung 1
        c.ctx.pending_rung_entry = True
        d = step(c, functional(40))                     # entry: reset (and it improves)
        self.assertEqual(d.action, A.ResetResample.name)
        for _ in range(4):                              # no further escalation trigger
            d = step(c, functional(30))
            self.assertEqual(d.action, A.RepairInPlace.name)
            self.assertEqual(d.rung, 1)

    def test_repair_after_reset_is_logged_at_rung_one(self):
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=99,
                                             escalate_on_repeat=False))
        step(c, functional(50))
        c.ctx.current_rung = 1; c.ctx.pending_rung_entry = True
        step(c, functional(40))                         # the reset
        d = step(c, functional(35))
        self.assertEqual(d.action, A.RepairInPlace.name)
        self.assertEqual(d.rung, 1)
        self.assertEqual(d.signals["current_rung"], 1)

    def test_rung_two_persists_after_a_failed_reason_then_generate(self):
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=2))
        step(c, functional(50))
        for _ in range(5):
            step(c, functional(50))
        self.assertEqual(c.ctx.current_rung, 2)
        seen = [step(c, functional(50)).rung for _ in range(6)]
        self.assertEqual(seen, [2] * 6, f"rung fell back: {seen}")
        self.assertNotIn(A.ResetResample.name,
                         [r["action"] for r in c.ctx.iteration_records[-6:]])

    def test_top_rung_does_not_rerun_its_costly_entry_action(self):
        """reason_then_generate runs ONCE on entry. Re-running it every turn would
        spend the whole budget on a strategy that already failed."""
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=2))
        step(c, functional(50))
        for _ in range(5):
            step(c, functional(50))
        self.assertEqual(c.ctx.current_rung, 2)
        acts = [step(c, functional(50)).action for _ in range(6)]
        self.assertEqual(acts, [A.RepairInPlace.name] * 6, f"got {acts}")
        self.assertNotIn(A.ResetResample.name, acts)
        n_reason = sum(1 for r in c.ctx.iteration_records
                       if r["action"] == A.ReasonThenGenerate.name)
        self.assertEqual(n_reason, 1, "rung-2 entry action ran more than once")

    def test_repeat_escalates_the_same_way_stagnation_does(self):
        c = coord()
        step(c, functional(50), h="same")
        step(c, functional(50), h="same")               # repeat -> escalate
        self.assertEqual(c.ctx.current_rung, 1)
        self.assertTrue(c.ctx.pending_rung_entry)

    def test_reason_rung_can_be_capped_off(self):
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=1,
                                             allow_reason_rung=False))
        step(c, functional(50))
        for _ in range(8):
            step(c, functional(50))
        self.assertEqual(c.ctx.current_rung, 1)
        self.assertEqual(c.ctx.highest_rung_reached, 1)


class DecideIsPureTest(unittest.TestCase):
    def test_calling_decide_twice_does_not_advance_the_rung(self):
        """Escalation is a consequence of an EVALUATION, not of asking what to do."""
        c = coord()
        step(c, functional(50)); step(c, functional(50)); step(c, functional(50))
        before = (c.ctx.current_rung, c.ctx.pending_rung_entry)
        for _ in range(5):
            c.decide()
        self.assertEqual((c.ctx.current_rung, c.ctx.pending_rung_entry), before)


if __name__ == "__main__":
    unittest.main()
