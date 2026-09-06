"""Coordinator decisions: what it picks, why, and the two rules no policy overrides."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ace import actions as A                      # noqa: E402
from ace import termination as T                  # noqa: E402
from ace.context import AgentContext              # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402
from ace.metrics import metric_from_verify        # noqa: E402
from ace.seeds import SeedBook                    # noqa: E402
from tests.test_ace_context import compile_fail, functional, passing  # noqa: E402


def coord(**kw):
    ctx = AgentContext(problem_id="P", spec="s", interface="i")
    return Coordinator(ctx, **kw)


def feed(c, verify, *, action="repair_in_place", h=None):
    c.ctx.iteration += 1
    return c.observe_evaluation(
        action=action, candidate=f"c{c.ctx.iteration}", candidate_path=f"c{c.ctx.iteration}.v",
        verify_result=verify, metric=metric_from_verify(verify),
        hash_norm=h or f"h{c.ctx.iteration}", hash_exact=h or f"h{c.ctx.iteration}",
    )


class FirstMoveTest(unittest.TestCase):
    def test_no_candidate_yet_generates(self):
        d = coord().decide()
        self.assertEqual(d.action, A.InitialGeneration.name)
        self.assertFalse(d.terminate)


class UniversalRulesTest(unittest.TestCase):
    def test_pass_always_stops_even_under_a_permissive_policy(self):
        c = coord(termination=T.FixedBudget(999), hard_cap=999)
        feed(c, passing())
        d = c.decide()
        self.assertTrue(d.terminate)
        self.assertEqual(d.termination_reason, "verifier_pass")

    def test_hard_cap_always_stops_even_under_a_permissive_policy(self):
        c = coord(termination=T.FixedBudget(999), hard_cap=3)
        for _ in range(3):
            feed(c, functional(50))
        d = c.decide()
        self.assertTrue(d.terminate)
        self.assertIn("hard_safety_cap", d.termination_reason)

    def test_hard_cap_is_configurable(self):
        c = coord(termination=T.FixedBudget(999), hard_cap=2)
        feed(c, functional(50)); feed(c, functional(50))
        self.assertTrue(c.decide().terminate)


class TerminationPolicyTest(unittest.TestCase):
    def test_saturation_stops_after_n_non_improving(self):
        c = coord(termination=T.Saturation(3))
        feed(c, functional(50))                    # sets best
        for _ in range(2):
            feed(c, functional(50))
            self.assertFalse(c.decide().terminate)
        feed(c, functional(50))                    # streak hits 3
        d = c.decide()
        self.assertTrue(d.terminate)
        self.assertIn("saturated", d.termination_reason)

    def test_saturation_default_is_five(self):
        self.assertEqual(T.build("saturation").n, 5)

    def test_improvement_resets_saturation(self):
        c = coord(termination=T.Saturation(3))
        feed(c, functional(50))
        feed(c, functional(50)); feed(c, functional(50))
        feed(c, functional(10))                    # improvement resets the streak
        self.assertFalse(c.decide().terminate)
        self.assertEqual(c.ctx.no_improvement_streak, 0)

    def test_fixed_budget_is_available_as_legacy(self):
        c = coord(termination=T.FixedBudget(5))
        for _ in range(5):
            feed(c, functional(50))
        d = c.decide()
        self.assertTrue(d.terminate)
        self.assertIn("fixed_budget_exhausted", d.termination_reason)

    def test_stop_on_repeat_policy(self):
        c = coord(termination=T.StopOnRepeat())
        feed(c, functional(50), h="same")
        self.assertFalse(c.decide().terminate)
        feed(c, functional(50), h="same")
        d = c.decide()
        self.assertTrue(d.terminate)
        self.assertEqual(d.termination_reason, "normalised_candidate_repeat")

    def test_learned_policy_is_reserved_not_implemented(self):
        with self.assertRaises(NotImplementedError):
            T.build("learned").should_stop(AgentContext())

    def test_unknown_policy_rejected(self):
        with self.assertRaises(KeyError):
            T.build("wishful")


class ActionSelectionTest(unittest.TestCase):
    def test_default_is_repair_in_place(self):
        c = coord()
        feed(c, functional(50))
        d = c.decide()
        self.assertEqual(d.action, A.RepairInPlace.name)
        self.assertIn("repair", d.reason)

    def test_repeat_triggers_fresh_start(self):
        c = coord()
        feed(c, functional(50), h="same")
        feed(c, functional(50), h="same")
        self.assertEqual(c.ctx.current_rung, 1)          # escalated on the repeat
        d = c.decide()
        self.assertEqual(d.action, A.ResetResample.name)  # rung 1's entry action
        self.assertEqual(d.rung, 1)
        self.assertTrue(d.signals["normalized_repeat"])

    def test_failed_fresh_start_escalates_to_reasoning(self):
        """Rung 1 -> rung 2, and the rung is read from the context, not the action."""
        c = coord()
        feed(c, functional(50), h="same")
        feed(c, functional(50), h="same")                 # -> rung 1
        feed(c, functional(50), h="same", action=A.ResetResample.name)  # reset failed
        self.assertEqual(c.ctx.current_rung, 2)
        d = c.decide()
        self.assertEqual(d.action, A.ReasonThenGenerate.name)
        self.assertEqual(d.rung, 2)

    def test_stagnation_triggers_fresh_start(self):
        c = coord(action_policy=LadderPolicy(reset_after_no_improvement=2))
        feed(c, functional(50))
        feed(c, functional(50)); feed(c, functional(50))
        self.assertEqual(c.ctx.current_rung, 1)
        self.assertEqual(c.decide().action, A.ResetResample.name)

    def test_reason_rung_can_be_disabled(self):
        """With the reason rung off, rung 1 is the top: the ladder caps there and the
        run continues repairing rather than climbing or re-resetting."""
        c = coord(action_policy=LadderPolicy(allow_reason_rung=False))
        feed(c, functional(50), h="s")
        feed(c, functional(50), h="s")                    # -> rung 1, entry pending
        self.assertEqual(c.decide().action, A.ResetResample.name)
        feed(c, functional(50), h="s", action=A.ResetResample.name)
        self.assertEqual(c.ctx.current_rung, 1)           # capped below rung 2
        self.assertEqual(c.decide().action, A.RepairInPlace.name)
        self.assertEqual(c.decide().rung, 1)

    def test_decisions_are_inspectable(self):
        c = coord()
        feed(c, compile_fail())
        log = c.decide().to_log()
        for k in ("coordinator_action", "coordinator_reason", "terminate",
                  "coordinator_signals"):
            self.assertIn(k, log)
        self.assertIn("primary_failure_signature", log["coordinator_signals"])

    def test_config_reports_registered_and_implemented_actions(self):
        cfg = coord().config()
        self.assertIn("waveform_window", cfg["registered_actions"])
        self.assertNotIn("waveform_window", cfg["implemented_actions"])


class WaveformExtensionPointTest(unittest.TestCase):
    def test_registered_but_unimplemented(self):
        a = A.get("waveform_window")
        self.assertFalse(a.implemented)
        self.assertFalse(a.applicable(AgentContext()))
        with self.assertRaises(NotImplementedError):
            a.run(AgentContext(), seeds=SeedBook(base_seed=0, problem_id="P"),
                  invocation_index=1, retry_index=0, temperature=0.0)

    def test_coordinator_never_selects_it_in_this_phase(self):
        c = coord()
        for i in range(10):
            feed(c, functional(50 - i), h=f"h{i}")
            self.assertNotEqual(c.decide().action, "waveform_window")

    def test_rung_is_logged_separately_from_the_action(self):
        c = coord()
        feed(c, functional(50))
        log = c.decide().to_log()
        self.assertIn("current_rung", log)
        self.assertIn("coordinator_action", log)


if __name__ == "__main__":
    unittest.main()
