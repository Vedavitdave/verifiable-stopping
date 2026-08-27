"""Offline unit tests for run_reflexion_loop.py.

ask_model and compile_and_simulate are monkeypatched throughout, so these tests need
neither Ollama nor iverilog running and never touch the network. The only real file I/O is
writing candidate .v files into a tempdir standing in for results/reflexion/<run_id>/candidates/.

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

import run_reflexion_loop as rrl  # noqa: E402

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


def compile_error_result(msg="syntax error near 'endmodule'"):
    return {
        "compile_ok": False, "compile_output": msg, "compile_latency_s": 0.01,
        "sim_ran": False, "sim_timed_out": False,
        "sim_output": None, "sim_latency_s": None,
        "passed": False, "mismatches": None, "mismatch_total": None,
    }


class ReflexionLoopTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        run_dir = pathlib.Path(self._tmp.name)
        self.candidates_dir = run_dir / "candidates"
        self.candidates_dir.mkdir()
        self.trajectory_path = run_dir / "trajectory.jsonl"
        self.test_path = pathlib.Path("/fake/Prob030_popcount255_test.sv")
        self.ref_path = pathlib.Path("/fake/Prob030_popcount255_ref.sv")

    def run_loop(self, max_trials=5, temperature=0.0, seed=0):
        return rrl.run_problem(
            problem_id="Prob030_popcount255", run_id="testrun", seed=seed,
            max_trials=max_trials, temperature=temperature,
            base_prompt=FAKE_SPEC, test_path=self.test_path, ref_path=self.ref_path,
            candidates_dir=self.candidates_dir, trajectory_path=self.trajectory_path,
        )

    def read_trajectory(self):
        return [json.loads(line) for line in self.trajectory_path.read_text().splitlines()]

    # 1. pass on first trial -----------------------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_pass_on_first_trial(self, mock_ask, mock_verify):
        mock_ask.return_value = ("```systemverilog\nmodule TopModule(input [254:0] in, output [7:0] out);\nendmodule\n```", telemetry("initial_generation"))
        mock_verify.return_value = passing_verify_result()

        records = self.run_loop()

        self.assertEqual(len(records), 1)
        self.assertTrue(records[0]["pass"])
        self.assertEqual(records[0]["termination_reason"], "passed")
        self.assertIsNone(records[0]["reflection"])
        self.assertEqual(mock_ask.call_count, 1, "no reflect/repair call should happen on a first-trial pass")
        logged = self.read_trajectory()
        self.assertEqual(len(logged), 1)
        self.assertEqual(logged[0]["termination_reason"], "passed")

    # 2. compile failure ------------------------------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_compile_failure(self, mock_ask, mock_verify):
        mock_ask.side_effect = [
            ("not valid verilog", telemetry("initial_generation")),
            (GOOD_REFLECTION_TEXT, telemetry("reflect")),
        ]
        mock_verify.return_value = compile_error_result("syntax error near 'endmodule'")

        records = self.run_loop(max_trials=1)

        self.assertEqual(len(records), 1)
        r = records[0]
        self.assertFalse(r["compile_ok"])
        self.assertFalse(r["pass"])
        self.assertIsNone(r["mismatches"])
        self.assertEqual(r["termination_reason"], "max_trials_exhausted")
        self.assertTrue(r["reflection_parse_ok"])
        self.assertIn("syntax error", r["compile_output"])

    # 3. simulation failure (compiles, mismatches > 0) -------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_simulation_failure(self, mock_ask, mock_verify):
        mock_ask.side_effect = [
            ("module TopModule(); endmodule", telemetry("initial_generation")),
            (GOOD_REFLECTION_TEXT, telemetry("reflect")),
        ]
        mock_verify.return_value = failing_sim_result(mismatches=7, total=100)

        records = self.run_loop(max_trials=1)

        self.assertEqual(len(records), 1)
        r = records[0]
        self.assertTrue(r["compile_ok"])
        self.assertTrue(r["sim_ran"])
        self.assertFalse(r["pass"])
        self.assertEqual(r["mismatches"], 7)
        self.assertEqual(r["mismatch_total"], 100)
        self.assertEqual(r["termination_reason"], "max_trials_exhausted")

    # 4. malformed reflection JSON -----------------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_malformed_reflection_json(self, mock_ask, mock_verify):
        garbage = "Well, I think the issue is the carry bit, but I'm not sure how to express that as JSON."
        mock_ask.side_effect = [
            ("module TopModule(); endmodule", telemetry("initial_generation")),
            (garbage, telemetry("reflect")),
        ]
        mock_verify.return_value = failing_sim_result()

        records = self.run_loop(max_trials=1)

        r = records[0]
        self.assertFalse(r["reflection_parse_ok"])
        self.assertEqual(r["reflection_raw"], garbage)
        self.assertEqual(r["reflection"], {k: None for k in rrl.REQUIRED_REFLECTION_KEYS})

    # 5a. empty generation response ------------------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_empty_generation_response(self, mock_ask, mock_verify):
        mock_ask.side_effect = [
            ("", telemetry("initial_generation", out_tokens=0)),
            (GOOD_REFLECTION_TEXT, telemetry("reflect")),
        ]
        mock_verify.return_value = compile_error_result("no input files given")

        records = self.run_loop(max_trials=1)  # must not raise

        self.assertEqual(len(records), 1)
        self.assertFalse(records[0]["pass"])
        written = (self.candidates_dir / "trial_001.v").read_text()
        self.assertEqual(written, "\n")  # extract_verilog("") == "" -> just the trailing newline

    # 5b. empty / non-JSON reflection response -------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_empty_reflection_response(self, mock_ask, mock_verify):
        mock_ask.side_effect = [
            ("module TopModule(); endmodule", telemetry("initial_generation")),
            ("", telemetry("reflect", out_tokens=0)),
        ]
        mock_verify.return_value = failing_sim_result()

        records = self.run_loop(max_trials=1)  # must not raise

        r = records[0]
        self.assertFalse(r["reflection_parse_ok"])
        self.assertEqual(r["reflection_raw"], "(empty response)")

    # 6. five-trial exhaustion ------------------------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_five_trial_exhaustion(self, mock_ask, mock_verify):
        def ask_side_effect(prompt, temperature, seed=None, call_type="generate"):
            if call_type == "reflect":
                return GOOD_REFLECTION_TEXT, telemetry("reflect")
            return "module TopModule(); endmodule", telemetry(call_type)

        mock_ask.side_effect = ask_side_effect
        mock_verify.return_value = failing_sim_result(mismatches=1)

        records = self.run_loop(max_trials=5)

        self.assertEqual(len(records), 5)
        self.assertTrue(all(not r["pass"] for r in records))
        self.assertEqual(records[-1]["termination_reason"], "max_trials_exhausted")
        self.assertTrue(all(r["reflection_parse_ok"] for r in records), "every failing trial should get a reflection")

        call_types = [c.kwargs["call_type"] for c in mock_ask.call_args_list]
        self.assertEqual(
            call_types,
            ["initial_generation", "reflect",
             "repair", "reflect",
             "repair", "reflect",
             "repair", "reflect",
             "repair", "reflect"],
        )
        for n in range(1, 6):
            self.assertTrue((self.candidates_dir / f"trial_{n:03d}.v").exists())

    # never writes into problems/ -------------------------------------------------------
    @patch("run_reflexion_loop.compile_and_simulate")
    @patch("run_reflexion_loop.ask_model")
    def test_never_writes_into_problems_dir(self, mock_ask, mock_verify):
        mock_ask.return_value = ("module TopModule(); endmodule", telemetry("initial_generation"))
        mock_verify.return_value = failing_sim_result()

        before = sorted(p.name for p in rrl.PROB_DIR.iterdir())
        self.run_loop(max_trials=5)
        after = sorted(p.name for p in rrl.PROB_DIR.iterdir())

        self.assertEqual(before, after, "run_problem must not create/modify/delete anything under problems/")


class ExtractInterfaceTestCase(unittest.TestCase):
    def test_parses_ports_from_prompt_text(self):
        interface = rrl.extract_interface(FAKE_SPEC)
        self.assertIsNotNone(interface)
        self.assertIn("input  in  (255 bits)", interface)
        self.assertIn("output out (  8 bits)", interface)
        self.assertIn("TopModule", interface)

    def test_does_not_read_candidate_code(self):
        # extract_interface takes the prompt text, not code -- a wrong-port candidate
        # can't poison its own "exact interface" context.
        wrong_code = "module TopModule(input a, output b);\nendmodule"
        self.assertIsNone(rrl.extract_interface(wrong_code))

    def test_returns_none_for_unrecognized_format(self):
        self.assertIsNone(rrl.extract_interface("no bullet list here"))


class ParseReflectionTestCase(unittest.TestCase):
    def test_well_formed_json(self):
        reflection, ok, raw = rrl.parse_reflection(GOOD_REFLECTION_TEXT)
        self.assertTrue(ok)
        self.assertIsNone(raw)
        self.assertEqual(reflection["failure_category"], "semantic")

    def test_json_in_code_fence(self):
        fenced = f"```json\n{GOOD_REFLECTION_TEXT}\n```"
        reflection, ok, raw = rrl.parse_reflection(fenced)
        self.assertTrue(ok)
        self.assertEqual(reflection["confidence"], 0.6)

    def test_missing_keys_marks_not_ok(self):
        partial = json.dumps({"failure_category": "syntax"})
        reflection, ok, raw = rrl.parse_reflection(partial)
        self.assertFalse(ok)
        self.assertEqual(raw, partial)
        self.assertEqual(reflection["root_cause"], None)


if __name__ == "__main__":
    unittest.main()
