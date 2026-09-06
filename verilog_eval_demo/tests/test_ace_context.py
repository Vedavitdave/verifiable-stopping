"""Context creation, evolution, bounded growth, and the hypothesis/confirmed/refuted
lifecycle that stops stale diagnoses being presented as fact."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ace.context import (  # noqa: E402
    CONFIRMED_LESSON_CAP, RECENT_SIGNATURE_WINDOW, REFUTED_LESSON_CAP,
    AgentContext, SCHEMA_VERSION, failure_signature,
)
from ace.metrics import Tier, metric_from_verify  # noqa: E402

SIM = ("Hint: Output 'q' has {n} mismatches. First mismatch occurred at time 20.\n"
       "Hint: Total mismatched samples is {n} out of 100 samples\n\n"
       "Simulation finished at 500 ps\nMismatches: {n} in 100 samples\n")


def functional(n, total=100):
    return {"compile_ok": True, "compile_output": "", "sim_ran": True, "sim_timed_out": False,
            "sim_output": SIM.format(n=n), "passed": False,
            "mismatches": n, "mismatch_total": total}


def compile_fail(msg="x.v:12: error: bad"):
    return {"compile_ok": False, "compile_output": msg, "sim_ran": False,
            "sim_timed_out": False, "sim_output": None, "passed": False,
            "mismatches": None, "mismatch_total": None}


def passing():
    return {"compile_ok": True, "compile_output": "", "sim_ran": True, "sim_timed_out": False,
            "sim_output": "Mismatches: 0 in 100 samples\n", "passed": True,
            "mismatches": 0, "mismatch_total": 100}


def fresh():
    return AgentContext(problem_id="P", run_id="r", spec="spec", interface="iface")


def feed(ctx, verify, *, action="repair_in_place", h=None):
    ctx.iteration += 1
    return ctx.record_evaluation(
        action=action, candidate=f"code{ctx.iteration}",
        candidate_path=f"c{ctx.iteration}.v", verify_result=verify,
        metric=metric_from_verify(verify), hash_norm=h or f"h{ctx.iteration}",
        hash_exact=h or f"h{ctx.iteration}",
    )


class CreationTest(unittest.TestCase):
    def test_versioned(self):
        self.assertEqual(fresh().schema_version, SCHEMA_VERSION)

    def test_starts_empty(self):
        c = fresh()
        self.assertIsNone(c.best_metric)
        self.assertEqual(c.no_improvement_streak, 0)
        self.assertEqual(c.iteration_records, [])


class EvolutionTest(unittest.TestCase):
    def test_first_evaluation_sets_best(self):
        c = fresh()
        feed(c, functional(50))
        self.assertEqual(c.best_metric.mismatch_frac, 0.5)
        self.assertEqual(c.best_candidate_path, "c1.v")
        self.assertEqual(c.no_improvement_streak, 0)

    def test_improvement_resets_streak_and_moves_best(self):
        c = fresh()
        feed(c, functional(50)); feed(c, functional(90)); feed(c, functional(20))
        self.assertEqual(c.best_metric.mismatch_frac, 0.2)
        self.assertEqual(c.best_candidate_path, "c3.v")
        self.assertEqual(c.no_improvement_streak, 0)

    def test_no_improvement_increments_streak(self):
        c = fresh()
        feed(c, functional(50))
        for _ in range(3):
            feed(c, functional(50))
        self.assertEqual(c.no_improvement_streak, 3)

    def test_incomparable_counts_as_no_improvement_not_progress(self):
        """Two compile failures are incomparable; that must NOT read as progress."""
        c = fresh()
        feed(c, compile_fail("a.v:1: error: one"))
        feed(c, compile_fail("a.v:2: error: two"))
        self.assertEqual(c.no_improvement_streak, 1)
        self.assertEqual(c.improvement_from_best, "INCOMPARABLE")

    def test_compile_failure_to_compile_success_is_improvement(self):
        c = fresh()
        feed(c, compile_fail())
        feed(c, functional(99))
        self.assertEqual(c.no_improvement_streak, 0)
        self.assertIs(c.best_metric.tier, Tier.FUNCTIONAL)

    def test_functional_to_pass_is_improvement(self):
        c = fresh()
        feed(c, functional(50)); feed(c, passing())
        self.assertIs(c.best_metric.tier, Tier.PASS)
        self.assertTrue(c.passed)

    def test_repeat_detection_and_no_change_streak(self):
        c = fresh()
        feed(c, functional(50), h="same")
        self.assertFalse(c.normalized_repeat)
        feed(c, functional(50), h="same")
        self.assertTrue(c.normalized_repeat)
        self.assertEqual(c.no_change_streak, 1)
        feed(c, functional(50), h="same")
        self.assertEqual(c.no_change_streak, 2)
        feed(c, functional(50), h="different")
        self.assertEqual(c.no_change_streak, 0)

    def test_delta_is_inspectable(self):
        c = fresh()
        d = feed(c, functional(50)).to_dict()
        self.assertIn("retained", d)
        self.assertIn("dropped", d)
        self.assertIn("notes", d)
        self.assertTrue(any("improved" in n for n in d["notes"]))


class SignatureTest(unittest.TestCase):
    def test_functional_signature_uses_sample_index_not_picoseconds(self):
        sig = failure_signature(functional(50))
        self.assertTrue(sig.startswith("func:q:"))
        self.assertIn("s3-10", sig)          # t=20 at ~5ps/sample -> sample 4

    def test_compile_signature(self):
        self.assertTrue(failure_signature(compile_fail()).startswith("compile:line=12"))

    def test_pass_signature(self):
        self.assertEqual(failure_signature(passing()), "pass")


class LessonLifecycleTest(unittest.TestCase):
    def test_reflection_enters_as_hypothesis_not_fact(self):
        c = fresh()
        feed(c, functional(50))
        c.add_reflection({"root_cause": "wrong shift direction"})
        self.assertEqual(c.lessons[-1].status, "hypothesis")
        self.assertEqual(c.confirmed_lessons(), [])
        self.assertIsNotNone(c.to_prompt_context()["open_hypothesis"])

    def test_hypothesis_confirmed_by_improvement(self):
        c = fresh()
        feed(c, functional(50))
        c.add_reflection({"recommended_change": "shift right"})
        feed(c, functional(20))
        self.assertEqual(c.lessons[-1].status, "confirmed")
        self.assertIn("shift right", c.to_prompt_context()["confirmed_lessons"])

    def test_hypothesis_refuted_when_signature_persists(self):
        c = fresh()
        feed(c, functional(50))
        c.add_reflection({"recommended_change": "blame line 11"})
        feed(c, functional(50))
        self.assertEqual(c.lessons[-1].status, "refuted")
        self.assertEqual(c.to_prompt_context()["confirmed_lessons"], [])
        self.assertIn("blame line 11", c.to_prompt_context()["dead_ends"])

    def test_malformed_reflection_creates_no_lesson(self):
        c = fresh()
        feed(c, functional(50))
        before = len(c.lessons)
        c.add_reflection(None)
        c.add_reflection({})
        c.add_reflection({"root_cause": "   "})
        self.assertEqual(len(c.lessons), before)


class BoundedGrowthTest(unittest.TestCase):
    """Old reflections must not accumulate without bound in what the model sees."""

    def test_prompt_context_stays_bounded_over_20_iterations(self):
        c = fresh()
        for i in range(20):
            feed(c, functional(50 + (i % 3)))
            c.add_reflection({"recommended_change": f"idea {i}"})
        pc = c.to_prompt_context()
        self.assertLessEqual(len(pc["confirmed_lessons"]), CONFIRMED_LESSON_CAP)
        self.assertLessEqual(len(pc["dead_ends"]), REFUTED_LESSON_CAP)
        self.assertLessEqual(len(pc["attempted_hashes"]), 10)
        self.assertLessEqual(len(c.recent_signatures), RECENT_SIGNATURE_WINDOW)

    def test_full_history_is_still_retained_on_disk(self):
        """Bounding the PROMPT must not bound the RECORD."""
        c = fresh()
        for i in range(20):
            feed(c, functional(50))
        self.assertEqual(len(c.iteration_records), 20)
        self.assertEqual(c.to_log()["iteration_record_count"], 20)
        self.assertEqual(len(c.seen_norm_hashes), 20)

    def test_prompt_context_never_contains_every_failed_candidate(self):
        c = fresh()
        for i in range(20):
            feed(c, functional(50))
        pc = c.to_prompt_context()
        self.assertNotIn("iteration_records", pc)
        self.assertEqual(pc["latest_candidate"], "code20")


if __name__ == "__main__":
    unittest.main()
