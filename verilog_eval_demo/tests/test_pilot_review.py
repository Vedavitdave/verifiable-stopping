"""Tests for the read-only pilot review (D-93) and the replay-timeout probe's testbench builder.
No model, Icarus or Yosys is run."""
import json
import pathlib
import tempfile
import unittest

from verilog_eval_demo import pilot_review as PR
from verilog_eval_demo import replay_timeout_probe as RP

REPO = pathlib.Path(__file__).resolve().parents[2]
A2 = REPO / "results" / "ace" / "pilot_batch_a2"

SELF_DRIVEN = """module TopModule(input [15:0] in, output [15:0] out);
assign out = 16'b0;   // initialise
assign out[1] = (in[1] == 1'b1) ? 1'b1 : out[1];
assign out[0] = (in[0] == 1'b1) ? 1'b1 : out[0];
endmodule"""

CLEAN = """module TopModule(input [15:0] in, output [15:0] out);
wire [15:0] msb_pos;
assign msb_pos = in[1] ? 16'd1 : 16'd0;   // out is not read here
assign out = (msb_pos != 16'd0) ? 1 << msb_pos : 16'b0;
endmodule"""

RECORDED_TB = """module tb;
  reg [15:0] in;
  wire [15:0] out;
  TopModule dut(.in(in), .out(out));
  initial begin
    in = 16'b0000000000000101;
    #1;
    $display("OUT out=%b", out);
    $finish;
  end
endmodule
"""


def cand(i, kind, decision=None, constructs=(), h=None):
    return {"iteration": i, "hash": h or f"h{i}", "kind": kind, "decision": decision or
            {"language_reject": "language_reject", "compile_failure": "not_run"}.get(kind),
            "constructs": list(constructs), "violations": len(constructs)}


class StructureTest(unittest.TestCase):
    def test_multiply_driven_self_referential_output(self):
        s = PR.structure(SELF_DRIVEN)
        self.assertEqual(s["multiply_driven"], ["out"])
        self.assertEqual(s["self_referential"], ["out"])
        self.assertEqual(s["assigned_nets"], {"out": 3})

    def test_clean_candidate(self):
        s = PR.structure(CLEAN)
        self.assertEqual((s["multiply_driven"], s["self_referential"]), ([], []))

    def test_comments_do_not_count(self):
        s = PR.structure("module m(output o); // assign o = o;\nassign o = 1'b0;\nendmodule")
        self.assertEqual(s["assigned_nets"], {"o": 1})
        self.assertEqual(s["self_referential"], [])


class LanguageAndRepairTest(unittest.TestCase):
    SEQ = {"s0/t": [cand(1, "language_reject", constructs=["break"], h="x"),
                    cand(2, "language_reject", constructs=["break"]),
                    cand(3, "compile_failure"),
                    cand(4, "evaluated", "continue_fail"),
                    cand(5, "evaluated", "accept")],
           "s1/t": [cand(1, "language_reject", constructs=["break"], h="x"),
                    cand(2, "evaluated", "accept")]}

    def test_language_counts(self):
        a = PR.language_analysis(self.SEQ)
        self.assertEqual(a["records"], 3)
        self.assertEqual(a["distinct_candidates"], 2)
        self.assertEqual(a["next_after_reject"], {"language_reject": 1, "compile_failure": 1, "evaluated": 1})
        self.assertEqual(a["next_reject_repeats_a_construct"], 1)
        self.assertEqual(a["per_run"]["s0/t"]["first_evaluated_iteration"], 4)
        self.assertIn("x", "".join(a["shared_across_runs"]))

    def test_repair_is_separate_from_compatibility(self):
        r = PR.repair_analysis(self.SEQ)
        self.assertTrue(r["per_run"]["s0/t"]["repaired_after_functional_failure"])
        self.assertFalse(r["per_run"]["s1/t"]["repaired_after_functional_failure"])
        self.assertTrue(r["per_run"]["s1/t"]["first_evaluated_accepted"])
        self.assertEqual(r["evaluated_candidates"], 3)


class InventoryAndCoverageTest(unittest.TestCase):
    def test_inventory_detects_change(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "b").mkdir()
            (root / "b" / "f.txt").write_text("a")
            inv = root / "inv"
            inv.write_text("".join(f"{h}  {p}\n" for p, h in PR.hash_tree(root, ["b"]).items()))
            self.assertTrue(PR.verify_inventory(root, inv, ["b"])["ok"])
            (root / "b" / "f.txt").write_text("b")
            self.assertEqual(PR.verify_inventory(root, inv, ["b"])["changed"], ["b/f.txt"])

    def test_bitscan_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            t = pathlib.Path(d) / "oc02_bitscan_test.sv"
            t.write_text("    vec_mem[0] = 4'b1000;\n    vec_mem[1] = 4'b0110;\n")
            c = PR.coverage(pathlib.Path(d))["oc02_bitscan"]
            self.assertEqual((c["input_bits"], c["vectors"], c["exhaustive"]), (4, 2, False))
            self.assertEqual(c["output_bits_never_set"], [0, 1])
            self.assertFalse(c["zero_input_sampled"])

    def test_bitscan_model(self):
        self.assertEqual([PR.bitscan_model(x) for x in (0, 1, 5, 0x802C)], [0, 1, 4, 0x8000])


class ReplayProbeTbTest(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(RP.variant_tb(RECORDED_TB, "as_recorded"), RECORDED_TB)
        x = RP.variant_tb(RECORDED_TB, "settle_x_first")
        self.assertLess(x.index("#1;"), x.index("in = 16'b0000000000000101;"))
        z = RP.variant_tb(RECORDED_TB, "settle_zero_first")
        self.assertLess(z.index("in = 0;"), z.index("in = 16'b0000000000000101;"))
        self.assertEqual(z.count("#1;"), 2)

    def test_unexpected_shape_is_refused(self):
        with self.assertRaises(ValueError):
            RP.variant_tb("module tb; endmodule", "as_recorded")


@unittest.skipUnless((A2 / "pilot-a2-r1" / "report" / "adapter_dataset.json").exists(), "pilot-a2-r1 not present")
class PilotA2R1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = PR.review(A2, "pilot-a2-r1")

    def test_inventory_unchanged(self):
        self.assertTrue(self.r["inventory_before"]["ok"])
        self.assertTrue(self.r["inventory_after"]["ok"])
        self.assertEqual(self.r["inventory_after"]["recorded"], 1206)

    def test_counts(self):
        self.assertEqual(self.r["candidates"], {"language_reject": 31, "evaluated": 22, "compile_failure": 5})
        self.assertEqual(self.r["language"]["distinct_candidates"], 27)
        self.assertEqual(self.r["labels"]["labels"], {1: 30, 0: 19})

    def test_timeouts_were_candidate_replay(self):
        u = self.r["formal_cost"]["unknown"]
        self.assertEqual([(x["iteration"], x["reason"]) for x in u], [(7, "wall_timeout"), (8, "wall_timeout")])
        for x in u:
            self.assertEqual(x["artifacts"]["first_missing_step"], "replay_candidate_vvp.log")
            self.assertLess(x["artifacts"]["yosys_formal_script_s"], 1.0)
            self.assertEqual(x["elaboration"]["TopModule"]["constant_outputs"], ["out"])
            self.assertEqual(x["structure"]["multiply_driven"], ["out"])
            self.assertEqual(x["decision"], "continue_fail")      # unknown stayed unknown; no halt

    def test_label_audit(self):
        L = self.r["labels"]
        self.assertEqual(L["independent"]["runs_with_negative_rows"], ["seed_1/oc02_bitscan"])
        self.assertEqual(len(L["independent"]["runs_without_rows"]), 3)
        self.assertEqual(len(L["icarus_only_diagnostic_differs_from_label"]), 10)
        self.assertEqual(self.r["bitscan_model_vs_recorded_gold"]["mismatches"], [])

    def test_coverage_gap_explains_formal_rejects(self):
        c = self.r["coverage"]["oc02_bitscan"]
        self.assertEqual(c["output_bits_never_set"], [0, 1, 2, 3, 4])
        self.assertFalse(c["zero_input_sampled"])


if __name__ == "__main__":
    unittest.main()
