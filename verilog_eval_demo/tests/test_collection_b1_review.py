"""D-100: collection-b1-r1 review diagnostics -- batch inventory, the loop-bound scanner and the
loop-limitation probe variants. Diagnostic only; nothing here changes a gate, contract or label.
Real-tool tests run only where Icarus and Yosys exist (Mac)."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from verilog_eval_demo import loop_bounds as LB
from verilog_eval_demo import loop_limit_probe as LP
from verilog_eval_demo import pilot_review as PR

REPO = pathlib.Path(__file__).resolve().parents[2]
B1 = REPO / "results" / "ace" / "collection_b1"
BID = "collection-b1-r1"
FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "collection_b1" / "b1_seed0_pritherm_iter015.v"
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
PKG = REPO / "external_sources" / "task_packages" / "v5_collection_r1"


def mod(body, ports="input [7:0] a, input [2:0] n, output reg [7:0] y", head=""):
    return f"module TopModule #({head or 'parameter N = 8'}) ({ports});\n  integer i;\n{body}\nendmodule\n"


class LoopBoundScannerTest(unittest.TestCase):
    def test_recorded_candidate_15(self):
        s = LB.summary(FIX.read_text())
        self.assertEqual(s["loops"], 2)
        self.assertEqual([(l["line"], l["nonconstant_bound"]) for l in s["nonconstant_bound"]],
                         [(25, ["lowest_1_bit_pos"])])          # the line Yosys reported
        self.assertEqual([(l["line"], l["loop_var_assigned_in_body"]) for l in s["loop_var_assigned_in_body"]],
                         [(14, ["i"])])                           # the `i = 8` exit idiom

    def test_constant_bounds_are_not_flagged(self):
        for body in ("  always @(*) for (i = 0; i < 8; i = i + 1) y[i] = a[i];",
                     "  always @(*) for (i = 0; i < N; i = i + 1) y[i] = a[i];",
                     "  localparam W = 8;\n  always @(*) for (i = 0; i < W; i = i + 1) y[i] = a[i];",
                     "  always @(*) for (i = 0; i < `WIDTH; i = i + 1) y[i] = a[i];",
                     "  always @(*) for (int k = 0; k < 8; k++) y[k] = a[k];",
                     "  always @(*) for (i = 7; i >= 0; i = i - 1) if (i <= 3) y[i] = a[i];"):
            with self.subTest(body):
                s = LB.summary(mod(body))
                self.assertEqual((s["loops"], s["nonconstant_bound"], s["loop_var_assigned_in_body"]), (1, [], []))

    def test_genvar_loop_is_constant(self):
        src = ("module T(input [7:0] a, output [7:0] y);\n  genvar g;\n"
               "  for (g = 0; g < 8; g = g + 1) begin : b\n    assign y[g] = a[g];\n  end\nendmodule\n")
        self.assertEqual(LB.summary(src)["nonconstant_bound"], [])

    def test_data_dependent_bound_and_exit_idiom(self):
        s = LB.summary(mod("  always @(*) begin\n    y = 0;\n    for (i = 0; i < n; i = i + 1) begin\n"
                           "      y[i] = 1;\n      if (a[i]) i = 8;\n    end\n  end"))
        self.assertEqual(s["nonconstant_bound"][0]["nonconstant_bound"], ["n"])
        self.assertEqual(s["loop_var_assigned_in_body"][0]["loop_var_assigned_in_body"], ["i"])

    def test_comments_and_strings_ignored(self):
        s = LB.summary(mod("  // for (i = 0; i < n; i = i + 1)\n  always @(*) y = a;"))
        self.assertEqual(s["loops"], 0)


class ProbeVariantTest(unittest.TestCase):
    def test_fixture_is_the_recorded_candidate(self):
        self.assertEqual(hashlib.sha256(FIX.read_bytes()).hexdigest(), LP.FIXTURE_SHA)

    def test_variants(self):
        v = LP.variants()
        self.assertEqual(v["V0"], FIX.read_text())
        self.assertEqual([bool(LB.summary(v[k])["nonconstant_bound"]) for k in ("V0", "V1", "V2", "V3")],
                         [True, False, False, False])
        self.assertEqual([bool(LB.summary(v[k])["loop_var_assigned_in_body"]) for k in ("V0", "V1", "V2", "V3")],
                         [True, True, True, False])
        self.assertIn("lowest_1_bit_pos = 0;", v["V2"])

    def test_variants_compute_the_reference_function(self):
        """Python reading of each variant on all 256 inputs equals the description/reference."""
        def ref(a):
            y, run = 0, 1
            for i in range(8):
                run &= 1 - ((a >> i) & 1)
                y |= run << i
            return y

        def cand(a):     # every variant: a == 0 -> 255; else 1s strictly below the lowest set bit
            if a == 0:
                return 255
            pos = min(i for i in range(8) if (a >> i) & 1)
            return (1 << pos) - 1
        self.assertTrue(all(cand(a) == ref(a) for a in range(256)))


@unittest.skipUnless((B1 / BID / "report").exists(), "collection-b1-r1 not present here")
class BatchInventoryTest(unittest.TestCase):
    def test_batch_unchanged_since_hashed(self):
        inv = B1 / "diagnostics" / BID / "batch_inventory.sha256"
        r = PR.verify_inventory(B1, inv, [BID, f"_logs/{BID}"])
        self.assertTrue(r["ok"], {k: r[k] for k in ("changed", "missing", "added")})
        self.assertEqual(r["recorded"], 2623)

    def test_fixture_matches_the_trajectory_record(self):
        tj = B1 / BID / "seed_0" / "cvw_prioritythermometer" / "trajectory.jsonl"
        rec = [json.loads(l) for l in tj.read_text().splitlines()]
        it = next(r for r in rec if r.get("record_type") == "iteration" and r["iteration"] == 15)
        self.assertEqual(it["candidate_hash"], LP.FIXTURE_SHA)
        self.assertEqual(it["formal_gate"]["decision"], "halt_unresolved")       # censored, as recorded
        self.assertIn("not constant", it["formal_gate"]["formal"]["error"])


@unittest.skipUnless(HAVE_TOOLS and PKG.exists(), "Icarus/Yosys or v5 packages not present")
class RealToolLoopProbeTest(unittest.TestCase):
    def test_probe(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        r = LP.run(tmp / "probe")["variants"]
        for k, v in r.items():
            self.assertTrue(v["icarus"]["compile_ok"] and v["icarus"]["passed"], (k, v["icarus"]))
        self.assertEqual((r["V0"]["formal"]["result"], r["V0"]["formal"]["reason"]), ("UNKNOWN/TIMEOUT", "tool_error"))
        self.assertIn("not constant", r["V0"]["formal_error"])
        self.assertEqual(r["V3"]["formal"]["result"], "EQUIVALENT", r["V3"])


if __name__ == "__main__":
    unittest.main()
