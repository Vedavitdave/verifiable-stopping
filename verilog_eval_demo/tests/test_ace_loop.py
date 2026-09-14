"""End-to-end harness behaviour with a mocked model and mocked verifier.

Covers the required scenarios: pass, compile failure, simulation failure, repeat
detection, malformed reflection, timeout, and budget exhaustion -- plus the
guarantee that a tool failure does not kill the batch.
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run_ace_loop as loop                        # noqa: E402
from ace import trajectory                         # noqa: E402
from ace import termination as T                   # noqa: E402
from ace.context import AgentContext               # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402

MODULE = "module TopModule(input a, output b); assign b = ~a; endmodule"


def distinct_module(i: int) -> str:
    """A genuinely different module per index. Comment-only variation will NOT do:
    normalize_code strips comments, so those normalise to one hash and the harness
    correctly routes them as duplicates."""
    return (f"module TopModule(input a, output b);\n"
            f"  wire w{i} = a;\n"
            f"  assign b = ~w{i};\n"
            f"endmodule")
REFLECTION_JSON = json.dumps({
    "failure_category": "functional", "observed_problem": "wrong output",
    "root_cause": "inverted", "recommended_change": "flip it", "confidence": 0.7,
})

SIM_FAIL = ("Hint: Output 'b' has 50 mismatches. First mismatch occurred at time 20.\n"
            "Mismatches: 50 in 100 samples\n")


def verify_pass():
    return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.1,
            "sim_ran": True, "sim_timed_out": False, "sim_output": "Mismatches: 0 in 100 samples\n",
            "sim_latency_s": 0.1, "passed": True, "mismatches": 0, "mismatch_total": 100}


def verify_functional(n=50):
    return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.1,
            "sim_ran": True, "sim_timed_out": False, "sim_output": SIM_FAIL,
            "sim_latency_s": 0.1, "passed": False, "mismatches": n, "mismatch_total": 100}


def verify_compile_fail():
    return {"compile_ok": False, "compile_output": "x.v:7: error: syntax error",
            "compile_latency_s": 0.1, "sim_ran": False, "sim_timed_out": False,
            "sim_output": None, "sim_latency_s": None, "passed": False,
            "mismatches": None, "mismatch_total": None}


def verify_timeout():
    return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.1,
            "sim_ran": False, "sim_timed_out": True, "sim_output": None,
            "sim_latency_s": 40.0, "passed": False, "mismatches": None, "mismatch_total": None}


TELEM = {"call_type": "t", "input_tokens": 10, "output_tokens": 20,
         "total_duration_ns": 1, "eval_duration_ns": 1, "wall_latency_s": 0.01,
         "done_reason": "stop"}


class HarnessTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        prompt = self.root / "P_prompt.txt"
        prompt.write_text("Implement a module named TopModule\n - input a\n - output b\n")
        self.paths = (prompt, self.root / "P_test.sv", self.root / "P_ref.sv")
        self.addCleanup(self.tmp.cleanup)

    def _run(self, verify_seq, *, gen_seq=None, reflect_text=REFLECTION_JSON,
             termination=None, hard_cap=20, action_policy=None):
        gen_seq = gen_seq or [distinct_module(i) for i in range(len(verify_seq) + 4)]
        gens, vers = list(gen_seq), list(verify_seq)

        def fake_gen(prompt, temperature, **kw):
            return (gens.pop(0) if gens else MODULE), dict(TELEM)

        def fake_reflect(prompt, temperature, **kw):
            return reflect_text, dict(TELEM)

        def fake_verify(*a, **kw):
            return vers.pop(0) if vers else verify_functional()

        def factory(ctx):
            return Coordinator(ctx, termination=termination or T.Saturation(),
                               action_policy=action_policy or LadderPolicy(),
                               hard_cap=hard_cap)

        with patch.object(loop, "problem_paths", return_value=self.paths), \
             patch.object(loop, "compile_and_simulate", side_effect=fake_verify), \
             patch("ace.actions.ask_model", side_effect=fake_gen), \
             patch("run_escalation_loop.ask_model", side_effect=fake_gen), \
             patch("ace.reflector.ask_model", side_effect=fake_reflect):
            # a fresh dir per call: run_problem deliberately refuses to reuse one
            self._runs = getattr(self, "_runs", 0) + 1
            run_dir = self.root / f"run{self._runs}"
            summary = loop.run_problem(
                "P", run_dir=run_dir, run_id="rid", seed=0, temperature=0.0,
                coordinator_factory=factory)
        traj = run_dir / "P" / "trajectory.jsonl"
        self.raw = trajectory.read_records(traj)
        records = trajectory.iterations(traj)      # terminal event excluded
        self.terminal = trajectory.terminal(traj)
        return summary, records, run_dir


class ScenarioTest(HarnessTestCase):
    def test_pass_stops_immediately(self):
        s, recs, _ = self._run([verify_pass()])
        self.assertTrue(s["solved"])
        self.assertEqual(s["termination_reason"], "verifier_pass")
        self.assertEqual(len(recs), 1)
        self.assertNotIn("reflection", recs[0])          # no reflection after a pass

    def test_compile_failure_is_recorded_and_recovered_from(self):
        s, recs, _ = self._run([verify_compile_fail(), verify_pass()])
        self.assertTrue(s["solved"])
        self.assertFalse(recs[0]["compile_ok"])
        self.assertIn("syntax error", recs[0]["compile_output"])
        self.assertEqual(recs[0]["metric"]["tier_name"], "COMPILE_FAILURE")

    def test_simulation_failure_records_hint_bearing_output(self):
        s, recs, _ = self._run([verify_functional(), verify_pass()])
        self.assertIn("Hint:", recs[0]["sim_output"])
        self.assertEqual(recs[0]["metric"]["tier_name"], "FUNCTIONAL")
        self.assertAlmostEqual(recs[0]["metric"]["mismatch_frac"], 0.5)

    def test_timeout_is_not_treated_as_progress(self):
        s, recs, _ = self._run([verify_functional(50), verify_timeout(), verify_timeout()],
                               termination=T.Saturation(2))
        self.assertFalse(recs[1]["metric"]["frac_comparable"])
        self.assertIn(recs[1]["context_after"]["improvement_from_best"],
                      ("INCOMPARABLE", "WORSE"))

    def test_a_duplicate_never_becomes_an_evaluated_candidate(self):
        """Under action exhaustion a regenerated duplicate is routed, not evaluated."""
        same = MODULE
        s, recs, _ = self._run([verify_functional()] * 4, gen_seq=[same] * 8)
        self.assertEqual(len(recs), 1, "a duplicate was evaluated")
        self.assertEqual(s["termination_reason"], "top_action_exhausted_repeat")
        self.assertTrue(self.terminal["action_exhausted"])

    def test_comment_only_variation_is_treated_as_a_duplicate(self):
        a = MODULE + "\n// one"
        b = MODULE + "\n// two"          # normalises identically to `a`
        s, recs, _ = self._run([verify_functional()] * 4, gen_seq=[a, b, b, b, b, b])
        self.assertEqual(len(recs), 1)
        self.assertTrue(any(x["duplicate"]
                            for x in self.terminal["failed_generation"]["generation_attempts"]))

    def test_malformed_reflection_does_not_crash_and_creates_no_lesson(self):
        s, recs, _ = self._run([verify_functional()] * 3, reflect_text="not json at all")
        self.assertFalse(recs[0]["reflection_parse_ok"])
        self.assertEqual(recs[0]["context_after"]["lessons"], [])
        self.assertGreaterEqual(len(recs), 2)          # the run continued

    def test_budget_exhaustion_via_fixed_policy(self):
        s, recs, _ = self._run([verify_functional()] * 10, termination=T.FixedBudget(3))
        self.assertEqual(len(recs), 3)
        self.assertIn("fixed_budget_exhausted", s["termination_reason"])

    def test_saturation_runs_past_the_legacy_five(self):
        """The whole point of the correction: saturation is not hard-coded to 5."""
        seq = [verify_functional(90 - 5 * i) for i in range(12)]   # improves every time
        s, recs, _ = self._run(seq, termination=T.Saturation(5), hard_cap=20)
        self.assertGreater(len(recs), 5)

    def test_hard_cap_bounds_a_runaway_run(self):
        s, recs, _ = self._run([verify_functional(50 - i) for i in range(40)],
                               termination=T.Saturation(99), hard_cap=6)
        self.assertEqual(len(recs), 6)
        self.assertIn("hard_safety_cap", s["termination_reason"])

    def test_generation_failure_does_not_kill_the_run(self):
        def boom(*a, **kw):
            raise RuntimeError("ollama down")
        with patch.object(loop, "problem_paths", return_value=self.paths), \
             patch("ace.actions.ask_model", side_effect=boom):
            s = loop.run_problem("P", run_dir=self.root / "r2", run_id="r", seed=0,
                                 temperature=0.0,
                                 coordinator_factory=lambda c: Coordinator(c))
        self.assertEqual(s["termination_reason"], "generation_failed")
        self.assertFalse(s["solved"])


class TerminalRecordTest(HarnessTestCase):
    """trajectory.jsonl alone must say why the run ended -- the reward model will be
    trained on trajectories, and a saturated run must be distinguishable from a capped
    one without reading a sibling summary file."""

    def test_terminal_record_is_written(self):
        self._run([verify_pass()])
        self.assertIsNotNone(self.terminal)
        self.assertTrue(self.terminal["terminate"])

    def test_terminal_record_carries_the_reason(self):
        self._run([verify_pass()])
        self.assertEqual(self.terminal["termination_reason"], "verifier_pass")
        self.assertTrue(self.terminal["solved"])

    def test_terminal_reason_distinguishes_saturation_from_cap(self):
        self._run([verify_functional()] * 10, termination=T.Saturation(3), hard_cap=20)
        self.assertIn("saturated", self.terminal["termination_reason"])
        self._run([verify_functional(50 - i) for i in range(40)],
                  termination=T.Saturation(99), hard_cap=4)
        self.assertIn("hard_safety_cap", self.terminal["termination_reason"])

    def test_terminal_record_carries_final_state(self):
        self._run([verify_functional()] * 4, termination=T.FixedBudget(4))
        for k in ("best_metric", "best_candidate_path", "no_improvement_streak",
                  "attempted_candidates", "distinct_normalised_candidates", "context_final"):
            self.assertIn(k, self.terminal)

    def test_iteration_records_have_no_termination_reason(self):
        """By construction: when an iteration record is written the Coordinator chose
        to act, not to stop."""
        _, recs, _ = self._run([verify_functional()] * 3, termination=T.FixedBudget(3))
        self.assertTrue(all(r["termination_reason"] is None for r in recs))


class RecordTypeTest(HarnessTestCase):
    """Terminal events must never be counted as evaluated candidates."""

    def test_every_record_declares_its_type(self):
        self._run([verify_functional()] * 3, termination=T.FixedBudget(3))
        self.assertTrue(all("record_type" in r for r in self.raw))
        self.assertEqual({r["record_type"] for r in self.raw},
                         {"iteration", "termination"})

    def test_exactly_one_terminal_record(self):
        self._run([verify_functional()] * 3, termination=T.FixedBudget(3))
        n = sum(1 for r in self.raw if r["record_type"] == "termination")
        self.assertEqual(n, 1)
        self.assertEqual(self.raw[-1]["record_type"], "termination")

    def test_trial_count_ignores_the_terminal_event(self):
        _, recs, run_dir = self._run([verify_functional()] * 4, termination=T.FixedBudget(4))
        traj = run_dir / "P" / "trajectory.jsonl"
        self.assertEqual(len(self.raw), 5)                    # 4 iterations + terminal
        self.assertEqual(len(recs), 4)
        self.assertEqual(trajectory.candidate_count(traj), 4)

    def test_candidate_count_matches_files_on_disk_not_record_count(self):
        _, recs, run_dir = self._run([verify_functional()] * 4, termination=T.FixedBudget(4))
        traj = run_dir / "P" / "trajectory.jsonl"
        files = sorted((run_dir / "P" / "candidates").glob("iter_*.v"))
        self.assertEqual(len(files), trajectory.candidate_count(traj))
        self.assertNotEqual(len(files), len(self.raw))        # the difference IS the terminal

    def test_terminal_record_has_no_candidate_or_metric(self):
        self._run([verify_functional()] * 2, termination=T.FixedBudget(2))
        for k in ("candidate_path", "metric", "generation_calls"):
            self.assertNotIn(k, self.terminal)

    def test_iter_trials_helper_excludes_terminals_across_a_tree(self):
        _, _, run_dir = self._run([verify_functional()] * 3, termination=T.FixedBudget(3))
        rows = list(trajectory.iter_trials(run_dir))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(r["record_type"] == "iteration" for r in rows))


class LoggingTest(HarnessTestCase):
    REQUIRED = ("problem_id", "run_id", "seed", "iteration", "coordinator_action",
                "coordinator_reason", "coordinator_signals", "context_fields_supplied",
                "candidate_path", "candidate_hash_norm", "compile_ok", "sim_output",
                "verifier_output_bounded", "verifier_output_raw_chars",
                "generation_calls", "context_before", "context_after", "metric")

    def test_every_required_field_is_logged(self):
        _, recs, _ = self._run([verify_functional(), verify_pass()])
        for k in self.REQUIRED:
            self.assertIn(k, recs[0], f"missing log field: {k}")

    def test_raw_output_is_stored_and_bounded_output_is_separate(self):
        _, recs, _ = self._run([verify_functional()])
        self.assertIn("Hint:", recs[0]["sim_output"])                 # raw kept
        self.assertIsNotNone(recs[0]["verifier_output_bounded"])      # bounded is a copy
        self.assertGreater(recs[0]["verifier_output_raw_chars"], 0)

    def test_generation_temperature_recorded_for_every_action(self):
        """reason_then_generate previously logged None here."""
        _, recs, _ = self._run([verify_functional()] * 6, termination=T.FixedBudget(6))
        acted = [r for r in recs if r["coordinator_action"] != "initial_generation"]
        self.assertTrue(acted)
        for r in recs:
            self.assertIsNotNone(r["generation_temperature"],
                                 f"None temperature for {r['coordinator_action']}")

    def test_telemetry_present_for_every_model_call(self):
        _, recs, _ = self._run([verify_functional(), verify_pass()])
        self.assertTrue(recs[0]["generation_calls"])
        for c in recs[0]["generation_calls"]:
            self.assertIn("input_tokens", c)
            self.assertIn("wall_latency_s", c)
        self.assertIn("reflection_call", recs[0])

    def test_context_before_and_after_differ(self):
        _, recs, _ = self._run([verify_functional(), verify_pass()])
        self.assertNotEqual(recs[0]["context_before"], recs[0]["context_after"])
        self.assertIn("context_delta_evaluation", recs[0])

    def test_candidates_are_all_preserved(self):
        _, recs, run_dir = self._run([verify_functional()] * 4, termination=T.FixedBudget(4))
        cands = sorted((run_dir / "P" / "candidates").glob("iter_*.v"))
        self.assertEqual(len(cands), 4)

    def test_run_directory_is_never_overwritten(self):
        """Re-running into an existing run dir must fail loudly, never clobber a trajectory."""
        _, _, run_dir = self._run([verify_pass()])
        with patch.object(loop, "problem_paths", return_value=self.paths), \
             self.assertRaises(FileExistsError):
            loop.run_problem("P", run_dir=run_dir, run_id="rid", seed=0, temperature=0.0,
                             coordinator_factory=lambda c: Coordinator(c))


if __name__ == "__main__":
    unittest.main()
