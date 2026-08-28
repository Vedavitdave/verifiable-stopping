"""Offline unit tests for run_escalation_loop.py.

ask_model and compile_and_simulate are monkeypatched throughout, so these tests need
neither Ollama nor iverilog running and never touch the network. The only real file I/O is
writing candidate .v files into a tempdir standing in for
results/escalation/<arm>/<problem_id>/candidates/.

Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 -m unittest discover -s tests -p "test_*.py" -v
"""
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run_escalation_loop as rel  # noqa: E402

FAKE_SPEC = (
    "\nI would like you to implement a module named TopModule with the following\n"
    "interface. All input and output ports are one bit unless otherwise\n"
    "specified.\n\n"
    " - input  in  (255 bits)\n"
    " - output out (  8 bits)\n\n"
    "The module should implement a population count circuit.\n"
)

GOOD_REFLECTION_TEXT = json.dumps({
    "failure_category": "semantic",
    "observed_problem": "output is off by one",
    "root_cause": "adder missing carry-in",
    "recommended_change": "add carry-in to the final sum",
    "confidence": 0.6,
})


def telemetry(call_type, out_tokens=5):
    return {
        "call_type": call_type,
        "input_tokens": 42,
        "output_tokens": out_tokens,
        "total_duration_ns": 123456,
        "eval_duration_ns": 65432,
        "wall_latency_s": 0.01,
    }


def passing_verify_result():
    return {
        "compile_ok": True, "compile_output": "", "compile_latency_s": 0.01,
        "sim_ran": True, "sim_timed_out": False,
        "sim_output": "Mismatches: 0 in 100 samples", "sim_latency_s": 0.02,
        "passed": True, "mismatches": 0, "mismatch_total": 100,
    }


def failing_sim_result(mismatches=3, total=100):
    return {
        "compile_ok": True, "compile_output": "", "compile_latency_s": 0.01,
        "sim_ran": True, "sim_timed_out": False,
        "sim_output": f"Mismatches: {mismatches} in {total} samples", "sim_latency_s": 0.02,
        "passed": False, "mismatches": mismatches, "mismatch_total": total,
    }


class EscalationLoopTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        run_dir = pathlib.Path(self._tmp.name)
        self.candidates_dir = run_dir / "candidates"
        self.candidates_dir.mkdir()
        self.trajectory_path = run_dir / "trajectory.jsonl"
        self.test_path = pathlib.Path("/fake/Prob030_popcount255_test.sv")
        self.ref_path = pathlib.Path("/fake/Prob030_popcount255_ref.sv")

    def run_loop(self, arm, max_trials=5, temperature=0.0, seed=0):
        return rel.run_problem_arm(
            problem_id="Prob030_popcount255", run_id="testrun", arm=arm, seed=seed,
            max_trials=max_trials, temperature=temperature,
            base_prompt=FAKE_SPEC, test_path=self.test_path, ref_path=self.ref_path,
            candidates_dir=self.candidates_dir, trajectory_path=self.trajectory_path,
        )

    def read_trajectory(self):
        return [json.loads(line) for line in self.trajectory_path.read_text().splitlines()]

    # 1. pass on trial 1, for every arm -----------------------------------------------
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_pass_on_first_trial(self, mock_ask, mock_verify):
        for arm in rel.ARMS:
            with self.subTest(arm=arm):
                self.trajectory_path.write_text("")  # reset between arms
                mock_ask.reset_mock()
                mock_ask.return_value = ("module TopModule(); endmodule", telemetry("initial_generation"))
                mock_verify.return_value = passing_verify_result()

                records = self.run_loop(arm)

                self.assertEqual(len(records), 1)
                r = records[0]
                self.assertTrue(r["pass"])
                self.assertEqual(r["termination_reason"], "passed")
                self.assertEqual(r["arm"], arm)
                self.assertEqual(r["rung"], 0)
                self.assertFalse(r["cycle_detected"])
                self.assertIsNone(r["escalation_trigger"])
                self.assertIsNone(r["reflection"])
                self.assertEqual(mock_ask.call_count, 1, "no reflect/repair call on a first-trial pass")
                logged = self.read_trajectory()
                self.assertEqual(len(logged), 1)
                self.assertEqual(logged[0]["termination_reason"], "passed")

    # 2. cycle (repeated candidate hash) triggers escalation ----------------------------
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_cycle_triggers_escalation(self, mock_ask, mock_verify):
        # Every generation-type call returns the SAME code, so trial 2 already repeats
        # trial 1's candidate hash -- this must trigger an escalation to rung 1 (RESET)
        # via the "repeated_candidate_hash" trigger, before consecutive-failure counting
        # would even reach 2.
        same_code = "module TopModule(); // always identical\nendmodule"

        def ask_side_effect(prompt, temperature, seed=None, call_type="generate"):
            if call_type == "reflect":
                return GOOD_REFLECTION_TEXT, telemetry("reflect")
            return same_code, telemetry(call_type)

        mock_ask.side_effect = ask_side_effect
        mock_verify.return_value = failing_sim_result()

        records = self.run_loop("escalate", max_trials=3)

        self.assertEqual(len(records), 3)
        t1, t2, t3 = records

        self.assertEqual(t1["rung"], 0)
        self.assertFalse(t1["cycle_detected"])
        self.assertIsNone(t1["escalation_trigger"])

        self.assertEqual(t2["rung"], 0)  # generated while still at rung 0
        self.assertTrue(t2["cycle_detected"], "trial 2 regenerated trial 1's exact candidate")
        self.assertEqual(t2["escalation_trigger"], "repeated_candidate_hash")

        self.assertEqual(t3["rung"], 1)  # escalated to RESET after trial 2
        self.assertEqual(t3["termination_reason"], "max_trials_exhausted")

        call_types = [c.kwargs["call_type"] for c in mock_ask.call_args_list]
        self.assertEqual(
            call_types,
            ["initial_generation", "reflect", "repair", "reflect", "reset_regenerate", "reflect"],
        )

    # two consecutive failures (no hash repeat) also escalates, from trial 1 onward ----
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_two_consecutive_failures_triggers_escalation(self, mock_ask, mock_verify):
        counter = {"n": 0}

        def ask_side_effect(prompt, temperature, seed=None, call_type="generate"):
            if call_type == "reflect":
                return GOOD_REFLECTION_TEXT, telemetry("reflect")
            counter["n"] += 1
            return f"module TopModule(); // v{counter['n']}\nendmodule", telemetry(call_type)

        mock_ask.side_effect = ask_side_effect
        mock_verify.return_value = failing_sim_result()

        records = self.run_loop("escalate", max_trials=3)
        t1, t2, t3 = records

        self.assertFalse(t2["cycle_detected"])  # distinct code each time -- no hash repeat
        self.assertEqual(t2["escalation_trigger"], "two_consecutive_failures")
        self.assertEqual(t3["rung"], 1)

    # 3. memory arm includes prior attempts, not just the latest one --------------------
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_memory_arm_includes_prior_attempts(self, mock_ask, mock_verify):
        counter = {"n": 0}

        def ask_side_effect(prompt, temperature, seed=None, call_type="generate"):
            if call_type == "reflect":
                return GOOD_REFLECTION_TEXT, telemetry("reflect")
            counter["n"] += 1
            return f"module TopModule(); // MARKER_{counter['n']}\nendmodule", telemetry(call_type)

        mock_ask.side_effect = ask_side_effect
        mock_verify.return_value = failing_sim_result()

        self.run_loop("memory", max_trials=3)

        # call index 4 (0-based) is trial 3's generation call -- built from history
        # containing both trial 1 and trial 2's (failed) attempts.
        prompt_for_trial3 = mock_ask.call_args_list[4].args[0]
        self.assertIn("Previous failed attempts", prompt_for_trial3)
        self.assertIn("MARKER_1", prompt_for_trial3, "trial 1's attempt must appear as prior history")
        self.assertIn("MARKER_2", prompt_for_trial3, "trial 2's attempt is the most-recent RTL shown")

        # the very first repair prompt (trial 2's), by contrast, has no prior attempts yet
        prompt_for_trial2 = mock_ask.call_args_list[2].args[0]
        self.assertIn("none yet", prompt_for_trial2)

    # arm "latest" is byte-identical to run_reflexion_loop.build_repair_prompt ----------
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_latest_arm_matches_reflexion_repair_prompt(self, mock_ask, mock_verify):
        from run_reflexion_loop import build_repair_prompt
        from verilog_pipeline import extract_interface

        mock_ask.side_effect = [
            ("module TopModule(); endmodule", telemetry("initial_generation")),
            (GOOD_REFLECTION_TEXT, telemetry("reflect")),
        ]
        mock_verify.return_value = failing_sim_result()

        self.run_loop("latest", max_trials=1)

        prompt_used = mock_ask.call_args_list[0].args[0]  # only the initial gen call happens
        self.assertIn(FAKE_SPEC.strip(), prompt_used)
        # Directly confirm the repair-prompt BUILDER used by arm "latest" is the same
        # function object as run_reflexion_loop's -- not a re-implementation.
        self.assertIs(rel.build_repair_prompt, build_repair_prompt)

    # 4. budget exhaustion (5 evaluated candidates, all fail) ---------------------------
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_five_trial_budget_exhaustion(self, mock_ask, mock_verify):
        def ask_side_effect(prompt, temperature, seed=None, call_type="generate"):
            if call_type == "reflect":
                return GOOD_REFLECTION_TEXT, telemetry("reflect")
            return "module TopModule(); endmodule", telemetry(call_type)

        mock_ask.side_effect = ask_side_effect
        mock_verify.return_value = failing_sim_result(mismatches=1)

        for arm in rel.ARMS:
            with self.subTest(arm=arm):
                self.trajectory_path.write_text("")
                mock_ask.reset_mock()
                mock_ask.side_effect = ask_side_effect

                records = self.run_loop(arm, max_trials=5)

                self.assertEqual(len(records), 5, f"budget is 5 EVALUATED CANDIDATES regardless of arm ({arm})")
                self.assertTrue(all(not r["pass"] for r in records))
                self.assertEqual(records[-1]["termination_reason"], "max_trials_exhausted")
                if arm == "escalate":
                    # rung 2 costs 2 calls/trial (reasoning + code), so >=10 once it's
                    # reached -- the candidate budget is what's fixed, not the call count.
                    self.assertGreaterEqual(mock_ask.call_count, 10)
                else:
                    self.assertEqual(mock_ask.call_count, 10, "5 generation + 5 reflect calls")
                for n in range(1, 6):
                    self.assertTrue((self.candidates_dir / f"trial_{n:03d}.v").exists())

    # never writes into problems/ -------------------------------------------------------
    @patch("run_escalation_loop.compile_and_simulate")
    @patch("run_escalation_loop.ask_model")
    def test_never_writes_into_problems_dir(self, mock_ask, mock_verify):
        mock_ask.return_value = ("module TopModule(); endmodule", telemetry("initial_generation"))
        mock_verify.return_value = failing_sim_result()

        before = sorted(p.name for p in rel.PROB_DIR.iterdir())
        self.run_loop("escalate", max_trials=5)
        after = sorted(p.name for p in rel.PROB_DIR.iterdir())

        self.assertEqual(before, after)


class CandidateHashTestCase(unittest.TestCase):
    def test_deterministic_and_whitespace_insensitive(self):
        h1 = rel.candidate_hash("module TopModule(); endmodule")
        h2 = rel.candidate_hash("module TopModule(); endmodule\n\n  ")
        h3 = rel.candidate_hash("module TopModule();\nendmodule")
        self.assertEqual(h1, h2)
        self.assertNotEqual(h1, h3)

    def test_empty_code_hashes_consistently(self):
        self.assertEqual(rel.candidate_hash(""), rel.candidate_hash(None))


class BuildMemoryRepairPromptTestCase(unittest.TestCase):
    def test_caps_history_length(self):
        history = [
            {"trial": i, "code": f"code_{i}", "hash": f"hash{i}" * 8,
             "verifier_output": f"out_{i}", "reflection": {"root_cause": f"cause_{i}", "recommended_change": f"fix_{i}"}}
            for i in range(1, 8)  # 7 prior attempts before the current (8th) one
        ]
        history.append({"trial": 8, "code": "code_8", "hash": "h8" * 8,
                         "verifier_output": "out_8", "reflection": {"root_cause": "c8", "recommended_change": "f8"}})

        prompt = rel.build_memory_repair_prompt("SPEC", "IFACE", history)

        # only the most recent MEMORY_CAP prior attempts should appear
        for i in range(1, 8 - rel.MEMORY_CAP):
            self.assertNotIn(f"code_{i}", prompt)
        for i in range(8 - rel.MEMORY_CAP, 8):
            self.assertIn(f"code_{i}", prompt)
        self.assertIn("code_8", prompt)  # the "most recent" section


if __name__ == "__main__":
    unittest.main()
