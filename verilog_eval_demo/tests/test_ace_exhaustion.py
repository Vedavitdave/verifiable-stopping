"""Action exhaustion: a repeat routes to an unused, meaningfully different action.

Termination happens only when no such implemented action remains, or when the top
action cannot produce a new candidate. A duplicate must never consume an
evaluated-candidate slot -- it is not written, compiled, simulated or reflected on.
"""
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run_ace_loop as loop                            # noqa: E402
from ace import actions as A                           # noqa: E402
from ace import termination as T                       # noqa: E402
from ace import trajectory                             # noqa: E402
from ace.context import AgentContext                   # noqa: E402
from ace.coordinator import (                          # noqa: E402
    TOP_ACTION_EXHAUSTED, Coordinator, LadderPolicy,
)
from tests.test_ace_loop import (                      # noqa: E402
    MODULE, REFLECTION_JSON, TELEM, distinct_module, verify_functional,
)

ALT = "module TopModule(input a, output b); assign b = a & 1'b1; endmodule"


class RouteTest(unittest.TestCase):
    """The routing decision itself, independent of the loop."""

    def setUp(self):
        self.c = Coordinator(AgentContext(problem_id="P", spec="s", interface="i"),
                             action_policy=LadderPolicy())

    def test_repeat_at_rung_zero_escalates(self):
        r = self.c.route_duplicate(retry_already_used=False)
        self.assertEqual(r.kind, "escalate")
        self.assertEqual(self.c.ctx.current_rung, 1)

    def test_repeat_at_rung_one_escalates(self):
        self.c.route_duplicate(retry_already_used=False)          # -> rung 1
        r = self.c.route_duplicate(retry_already_used=False)      # -> rung 2
        self.assertEqual(r.kind, "escalate")
        self.assertEqual(self.c.ctx.current_rung, 2)

    def test_the_diversity_retry_uses_the_rungs_ENTRY_action(self):
        """Option (c): spend the single retry on a meaningfully different action, not
        on repeating the steady action that just failed to diversify."""
        for _ in range(2):
            self.c.route_duplicate(retry_already_used=False)          # climb to rung 2
        r = self.c.route_duplicate(retry_already_used=False)
        self.assertEqual(r.kind, "diversity_retry")
        self.assertEqual(r.action, A.ReasonThenGenerate.name)
        self.assertNotEqual(r.action, A.RepairInPlace.name)

    def test_escalation_routes_name_the_new_rungs_entry_action(self):
        r = self.c.route_duplicate(retry_already_used=False)
        self.assertEqual(r.action, A.ResetResample.name)
        r = self.c.route_duplicate(retry_already_used=False)
        self.assertEqual(r.action, A.ReasonThenGenerate.name)

    def test_first_repeat_at_the_top_rung_triggers_a_diversity_retry(self):
        for _ in range(2):
            self.c.route_duplicate(retry_already_used=False)      # climb to the top
        r = self.c.route_duplicate(retry_already_used=False)
        self.assertEqual(r.kind, "diversity_retry")
        self.assertEqual(self.c.ctx.current_rung, 2)              # did NOT climb further
        self.assertEqual(self.c.ctx.diversity_retries, 1)

    def test_a_second_collision_at_the_top_rung_is_exhaustion(self):
        for _ in range(2):
            self.c.route_duplicate(retry_already_used=False)
        self.c.route_duplicate(retry_already_used=False)           # the retry
        r = self.c.route_duplicate(retry_already_used=True)        # the retry collided
        self.assertEqual(r.kind, "exhausted")
        self.assertTrue(self.c.ctx.action_exhausted)

    def test_every_duplicate_is_counted(self):
        for _ in range(3):
            self.c.route_duplicate(retry_already_used=False)
        self.assertEqual(self.c.ctx.duplicate_generations, 3)

    def test_diversity_retry_bumps_temperature_within_the_cap(self):
        self.assertGreater(A.diversity_temperature(0.0), 0.0)
        self.assertLessEqual(A.diversity_temperature(1.5), A.DIVERSITY_TEMPERATURE_CAP)

    def test_a_diversity_retry_uses_a_different_retry_index_not_a_seed_offset(self):
        """Scheme v2: the retry re-uses the SAME invocation index at retry_index+1."""
        from ace.seeds import SeedBook
        b = SeedBook(base_seed=0, problem_id="P")
        base, _ = b.generation("reason_then_generate", 1, 0)
        retry, _ = b.generation("reason_then_generate", 1, 1)
        self.assertNotEqual(base, retry)

    def test_a_higher_rung_would_be_preferred_over_terminating(self):
        """When a waveform action is added above reasoning, a repeat at reasoning must
        escalate to it rather than exhaust. Simulated by raising the ladder's top."""
        policy = LadderPolicy()
        with patch.object(policy, "max_rung", return_value=3):
            c = Coordinator(AgentContext(spec="s", interface="i"), action_policy=policy)
            for _ in range(3):
                r = c.route_duplicate(retry_already_used=False)
                self.assertEqual(r.kind, "escalate")
            self.assertEqual(c.ctx.current_rung, 3)


class LoopTest(unittest.TestCase):
    """End-to-end through the real loop, with the model and verifier mocked."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "P_prompt.txt").write_text(
            "module named TopModule\n - input a\n - output b\n")
        self.n = {"verify": 0, "reflect": 0}

    def run_loop(self, gen_fn, *, hard_cap=20, n_sat=99):
        def ver(*a, **k):
            self.n["verify"] += 1; return verify_functional(50)

        def refl(p, t, **k):
            self.n["reflect"] += 1; return REFLECTION_JSON, dict(TELEM)

        paths = (self.root / "P_prompt.txt", self.root / "t.sv", self.root / "r.sv")
        with patch.object(loop, "problem_paths", return_value=paths), \
             patch.object(loop, "compile_and_simulate", side_effect=ver), \
             patch("ace.actions.ask_model", side_effect=gen_fn), \
             patch("run_escalation_loop.ask_model", side_effect=gen_fn), \
             patch("ace.reflector.ask_model", side_effect=refl):
            summary = loop.run_problem(
                "P", run_dir=self.root / "run", run_id="r", seed=0, temperature=0.0,
                coordinator_factory=lambda c: Coordinator(
                    c, termination=T.Saturation(n_sat),
                    action_policy=LadderPolicy(), hard_cap=hard_cap))
        traj = self.root / "run" / "P" / "trajectory.jsonl"
        return summary, trajectory.iterations(traj), trajectory.terminal(traj)

    # ---------------------------------------------------------------- scenarios
    def test_a_model_that_never_varies_exhausts_the_ladder(self):
        s, its, term = self.run_loop(lambda p, t, **k: (MODULE, dict(TELEM)))
        self.assertEqual(s["termination_reason"], TOP_ACTION_EXHAUSTED)
        self.assertEqual(len(its), 1, "only the first candidate is genuinely new")
        self.assertTrue(term["action_exhausted"])
        chain = [a["action"] for a in term["failed_generation"]["generation_attempts"]]
        self.assertEqual(chain, ["repair_in_place", "reset_resample",
                                 "reason_then_generate", "reason_then_generate"])
        last = term["failed_generation"]["generation_attempts"][-1]
        self.assertTrue(last["diversity_retry"])
        # option (c): the retry is the ENTRY action at a FRESH invocation index
        self.assertEqual(last["action"], "reason_then_generate")
        self.assertEqual(last["action_invocation_index"], 2)
        self.assertEqual(last["retry_index"], 0)

    def test_the_retry_does_not_repeat_the_steady_action(self):
        """The failure mode option (c) removes: burning the one retry on the action
        that just proved it cannot diversify."""
        i = iter(range(999))

        def gen(p, t, **k):
            # everything collides except a couple of early distinct candidates
            n = next(i)
            return (distinct_module(n) if n < 2 else MODULE), dict(TELEM)
        s, its, term = self.run_loop(gen)
        fg = term.get("failed_generation")
        if fg:
            retries = [a for a in fg["generation_attempts"] if a["diversity_retry"]]
            for a in retries:
                self.assertNotEqual(a["action"], "repair_in_place",
                                    "the retry repeated the steady action")

    def test_a_successful_diversity_retry_continues_with_a_new_candidate(self):
        """Diversify at exactly the seed the top-rung diversity retry will derive, so
        the test targets the retry mechanism rather than call ordering."""
        # option (c): the retry invokes the rung's ENTRY action at a fresh invocation
        # index, so the seed is reason_then_generate invocation 2, retry 0
        from ace.seeds import SeedBook
        book = SeedBook(base_seed=0, problem_id="P")
        retry_seed, _ = book.generation("reason_then_generate", 2, 0, call_type="code")

        def gen(p, t, seed=None, **k):
            return (ALT if seed == retry_seed else MODULE), dict(TELEM)
        s, its, term = self.run_loop(gen)
        self.assertGreaterEqual(len(its), 2, "the retry's novel candidate was not evaluated")
        second = its[1]
        self.assertTrue(any(a["diversity_retry"] and not a["duplicate"]
                            for a in second["generation_attempts"]))
        self.assertGreaterEqual(term["diversity_retries"], 1)

    def test_duplicates_are_not_compiled_simulated_or_reflected_on(self):
        s, its, term = self.run_loop(lambda p, t, **k: (MODULE, dict(TELEM)))
        self.assertEqual(term["duplicate_generations"], 4)
        self.assertEqual(self.n["verify"], len(its), "a duplicate reached the verifier")
        self.assertEqual(self.n["reflect"], len(its), "a duplicate reached the reflector")
        files = sorted((self.root / "run" / "P" / "candidates").glob("iter_*.v"))
        self.assertEqual(len(files), len(its), "a duplicate was written to disk")

    def test_retry_tokens_are_charged_honestly(self):
        s, its, term = self.run_loop(lambda p, t, **k: (MODULE, dict(TELEM)))
        fg = term["failed_generation"]
        # four attempts were made; every one of their calls must be accounted for
        att_calls = [c for a in fg["generation_attempts"] for c in a["calls"]]
        self.assertEqual(len(fg["generation_calls"]), len(att_calls))
        self.assertGreater(sum((c["input_tokens"] or 0) + (c["output_tokens"] or 0)
                               for c in fg["generation_calls"]), 0)

    def test_attempt_records_carry_seed_temperature_and_hashes(self):
        s, its, term = self.run_loop(lambda p, t, **k: (MODULE, dict(TELEM)))
        atts = term["failed_generation"]["generation_attempts"]
        retry = [a for a in atts if a["diversity_retry"]][0]
        base = [a for a in atts if not a["diversity_retry"]][-1]
        self.assertNotEqual(retry["seed"], base["seed"])
        self.assertGreater(retry["temperature"], base["temperature"])
        for a in atts:
            self.assertTrue(a["candidate_hash"] and a["candidate_hash_norm"])
            self.assertIn("route", a)               # every duplicate records its routing

    def test_the_hard_cap_still_applies(self):
        i = iter(range(999))
        s, its, term = self.run_loop(
            lambda p, t, **k: (distinct_module(next(i)), dict(TELEM)), hard_cap=3)
        self.assertEqual(len(its), 3)
        self.assertIn("hard_safety_cap", s["termination_reason"])

    def test_saturation_is_unchanged_for_genuinely_different_candidates(self):
        i = iter(range(999))
        s, its, term = self.run_loop(
            lambda p, t, **k: (distinct_module(next(i)), dict(TELEM)), n_sat=4)
        self.assertIn("saturated", s["termination_reason"])
        self.assertEqual(term["duplicate_generations"], 0)
        self.assertFalse(term["action_exhausted"])


if __name__ == "__main__":
    unittest.main()
