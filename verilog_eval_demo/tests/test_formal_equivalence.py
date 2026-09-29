"""Structured-result contract of the reusable formal verifier (formal_equivalence.py).

Two layers. ContractTest needs no EDA tools: verdict-line classification, the
signal-table parser, result properties, caller-error handling, and fail-closed
behaviour when a tool is missing. ToolTest runs the real Yosys + Icarus flow on
tiny inline modules (never the gitignored OpenCores files) and is skipped where
the tools are not installed. The three-control validation on real modules is
formal_poc.py, not these tests.
"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import formal_equivalence as FE  # noqa: E402

HAVE_TOOLS = all(shutil.which(t) for t in ("yosys", "iverilog", "vvp"))

AND2 = "module m(input [1:0] a, output y);\n  assign y = a[0] & a[1];\nendmodule\n"
AND2_REWRITE = "module m(input [1:0] a, output y);\n  assign y = &a;\nendmodule\n"
OR2 = "module m(input [1:0] a, output y);\n  assign y = a[0] | a[1];\nendmodule\n"
AND3 = "module m(input [2:0] a, output y);\n  assign y = &a;\nendmodule\n"
LATCH = "module m(input [1:0] a, output reg y);\n  always @* if (a[0]) y = a[1];\nendmodule\n"
SYNTAX = "module m(input [1:0] a, output y);\n  assign y = ;\nendmodule\n"
NO_OUTPUT = "module m(input a);\nendmodule\n"
PAND = "module m #(parameter W=2) (input [W-1:0] a, output y);\n  assign y = &a;\nendmodule\n"
PAND_REWRITE = ("module m #(parameter W=2) (input [W-1:0] a, output y);\n"
                "  assign y = ~|(~a);\nendmodule\n")
POR = "module m #(parameter W=2) (input [W-1:0] a, output y);\n  assign y = |a;\nendmodule\n"
PAND_EXTRA = ("module m #(parameter W=2, parameter K=0) (input [W-1:0] a, output y);\n"
              "  assign y = &a;\nendmodule\n")

SAT_CEX_LOG = """\
SAT proof finished - model found: FAIL!

  Signal Name                 Dec        Hex          Bin
  -------------------- ---------- ---------- ------------
  \\in_a                         1          1           01
  \\gold_y                        0          0            0
  \\gate_y                        1          1            1

End of script.
"""

# Fields every consumer may rely on, whatever the outcome.
CONTRACT_FIELDS = {
    "result", "reason", "error", "top", "reference", "candidate", "parameter_overrides",
    "expected_parameters", "tool", "timeout_s", "output_dir", "commands", "interface",
    "candidate_interface", "interface_match", "params_elaborated", "cell_types",
    "output_bits_compared", "counterexample", "replay", "elapsed_s",
}


def _result(**kw):
    base = dict(result=FE.UNKNOWN, reason="tool_error", error="x", top="m",
                reference={"path": "r", "sha256": None}, candidate={"path": "c", "sha256": None},
                parameter_overrides={}, expected_parameters=None,
                tool={"yosys": None, "iverilog": None, "flow": FE.FLOW},
                timeout_s={"solver": 60, "wall": 120}, output_dir="o")
    base.update(kw)
    return FE.EquivalenceResult(**base)


class ContractTest(unittest.TestCase):
    def test_classify_each_verdict_line(self):
        self.assertEqual(FE.classify_sat_log(FE.MARK_EQ), FE.EQUIVALENT)
        self.assertEqual(FE.classify_sat_log(FE.MARK_CEX), FE.COUNTEREXAMPLE)
        with self.assertRaises(FE.Unresolved) as cm:
            FE.classify_sat_log(FE.MARK_TIMEOUT)
        self.assertEqual(cm.exception.reason, "solver_timeout")

    def test_classify_fails_closed_on_zero_or_conflicting_verdicts(self):
        for log in ("", "some unrelated output", FE.MARK_EQ + "\n" + FE.MARK_CEX):
            with self.assertRaises(FE.Unresolved) as cm:
                FE.classify_sat_log(log)
            self.assertEqual(cm.exception.reason, "tool_error")

    def test_parse_sat_table(self):
        self.assertEqual(FE.parse_sat_table(SAT_CEX_LOG),
                         {"in_a": "01", "gold_y": "0", "gate_y": "1"})

    def test_reason_codes_are_closed(self):
        with self.assertRaises(ValueError):
            FE.Unresolved("made_up_reason", "detail")

    def test_unknown_is_never_equivalent_or_a_counterexample(self):
        r = _result()
        self.assertFalse(r.is_equivalent)
        self.assertFalse(r.is_confirmed_counterexample)

    def test_counterexample_needs_confirmed_replay(self):
        self.assertFalse(_result(result=FE.COUNTEREXAMPLE, replay=None).is_confirmed_counterexample)
        self.assertFalse(_result(result=FE.COUNTEREXAMPLE,
                                 replay={"confirmed": False}).is_confirmed_counterexample)
        self.assertTrue(_result(result=FE.COUNTEREXAMPLE,
                                replay={"confirmed": True}).is_confirmed_counterexample)

    def test_to_dict_carries_the_contract_and_is_json(self):
        d = _result().to_dict()
        self.assertEqual(set(d), CONTRACT_FIELDS)
        json.dumps(d)

    def test_bad_overrides_are_caller_errors(self):
        with tempfile.TemporaryDirectory() as t:
            for bad in ({"W": "8"}, {"W": True}, {"1W": 8}, {"W;x": 8}):
                with self.assertRaises(ValueError):
                    FE.check_equivalence("r.v", "c.v", "m", bad, pathlib.Path(t) / "o")

    def test_nonempty_output_dir_is_a_caller_error(self):
        with tempfile.TemporaryDirectory() as t:
            (pathlib.Path(t) / "stale.json").write_text("{}")
            with self.assertRaises(ValueError):
                FE.check_equivalence("r.v", "c.v", "m", None, t)

    def test_missing_tool_fails_closed(self):
        with tempfile.TemporaryDirectory() as t:
            ref = pathlib.Path(t) / "ref.v"
            ref.write_text(AND2)
            with patch.object(FE, "tool_versions", side_effect=FileNotFoundError("yosys")):
                r = FE.check_equivalence(ref, ref, "m", None, pathlib.Path(t) / "o")
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "tool_error"))
        self.assertFalse(r.is_equivalent)


@unittest.skipUnless(HAVE_TOOLS, "yosys/iverilog/vvp not installed")
class ToolTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.n = 0

    def tearDown(self):
        self._tmp.cleanup()

    def check(self, ref_src, cand_src, overrides=None, **kw):
        self.n += 1
        ref, cand = self.tmp / f"ref{self.n}.v", self.tmp / f"cand{self.n}.v"
        ref.write_text(ref_src)
        cand.write_text(cand_src)
        r = FE.check_equivalence(ref, cand, "m", overrides, self.tmp / f"out{self.n}", **kw)
        # Contract invariants that hold for every outcome.
        self.assertIn(r.result, FE.RESULTS)
        self.assertEqual(set(r.to_dict()), CONTRACT_FIELDS)
        json.dumps(r.to_dict())
        if r.result == FE.UNKNOWN:
            self.assertIn(r.reason, FE.REASON_CODES)
            self.assertTrue(r.error)
            self.assertFalse(r.is_equivalent)
        else:
            self.assertIsNone(r.reason)
            self.assertTrue(r.interface_match)
            self.assertEqual(r.output_bits_compared, FE.output_bits(r.interface))
        return r

    def test_identical_is_equivalent(self):
        r = self.check(AND2, AND2)
        self.assertEqual(r.result, FE.EQUIVALENT)
        self.assertTrue(r.is_equivalent)
        self.assertEqual(r.reference["sha256"], r.candidate["sha256"])
        self.assertEqual(r.output_bits_compared, 1)
        self.assertTrue(r.tool["yosys"].startswith("Yosys"))
        self.assertTrue(r.tool["iverilog"].startswith("Icarus Verilog"))
        self.assertEqual([c["cmd"] for c in r.commands],
                         ["yosys -s reference_elab.ys", "yosys -s candidate_elab.ys",
                          "yosys -s formal.ys"])
        self.assertIsNone(r.counterexample)

    def test_structural_rewrite_is_equivalent(self):
        r = self.check(AND2, AND2_REWRITE)
        self.assertEqual(r.result, FE.EQUIVALENT)
        self.assertNotEqual(r.reference["sha256"], r.candidate["sha256"])

    def test_different_function_gives_replayed_counterexample(self):
        r = self.check(AND2, OR2)
        self.assertEqual(r.result, FE.COUNTEREXAMPLE)
        self.assertTrue(r.is_confirmed_counterexample)
        self.assertFalse(r.is_equivalent)
        self.assertEqual(set(r.counterexample["inputs"]), {"a"})
        self.assertEqual(r.replay["reference_outputs"], r.counterexample["yosys_gold_outputs"])
        self.assertEqual(r.replay["candidate_outputs"], r.counterexample["yosys_gate_outputs"])
        self.assertNotEqual(r.replay["reference_outputs"], r.replay["candidate_outputs"])

    def test_interface_mismatch(self):
        r = self.check(AND2, AND3)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "interface_mismatch"))
        self.assertFalse(r.interface_match)
        self.assertIsNone(r.output_bits_compared)

    def test_latch_is_a_scope_violation(self):
        r = self.check(LATCH, LATCH)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "scope_violation"))

    def test_syntax_error_is_a_tool_error(self):
        r = self.check(AND2, SYNTAX)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "tool_error"))

    def test_no_outputs_trips_the_vacuity_guard(self):
        r = self.check(NO_OUTPUT, NO_OUTPUT)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "vacuity_guard"))

    def test_overrides_apply_to_both_sides_and_the_replay(self):
        r = self.check(PAND, PAND_REWRITE, {"W": 5})
        self.assertEqual(r.result, FE.EQUIVALENT)
        self.assertEqual(r.params_elaborated, {"reference": {"W": 5}, "candidate": {"W": 5}})
        self.assertEqual(r.interface["a"]["width"], 5)
        r = self.check(PAND, POR, {"W": 5})
        self.assertEqual(r.result, FE.COUNTEREXAMPLE)
        self.assertTrue(r.is_confirmed_counterexample)
        self.assertEqual(len(r.counterexample["inputs"]["a"]), 5)

    def test_unknown_override_name_fails_closed(self):
        r = self.check(PAND, PAND, {"NOPE": 1})
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "tool_error"))

    def test_expected_parameters_are_enforced(self):
        self.assertEqual(self.check(PAND, PAND, expected_parameters={"W": 2}).result, FE.EQUIVALENT)
        r = self.check(PAND, PAND, expected_parameters={"W": 3})
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "parameter_mismatch"))

    def test_differing_parameter_sets_mismatch(self):
        r = self.check(PAND, PAND_EXTRA)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "parameter_mismatch"))

    def test_exhausted_wall_budget(self):
        r = self.check(AND2, AND2, wall_timeout_s=0)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "wall_timeout"))

    def test_unreproduced_counterexample_is_not_reported_as_one(self):
        # Replay that sees no difference: the verifier must refuse to call it a counterexample.
        with patch.object(FE, "simulate", return_value={"y": "0"}):
            r = self.check(AND2, OR2)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "replay_mismatch"))
        self.assertIsNotNone(r.counterexample)
        self.assertFalse(r.replay["confirmed"])
        self.assertFalse(r.is_confirmed_counterexample)


if __name__ == "__main__":
    unittest.main()
