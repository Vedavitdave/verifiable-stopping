"""Reference-versus-candidate differential simulation (diff_sim.py).

Two layers. LogicTest and MockedFlowTest need no EDA tools: stimulus, renaming,
testbench text, output parsing, and how every outcome of the compile/run steps is
classified (subprocess is mocked). ToolTest runs real Icarus on tiny inline modules
and is skipped where iverilog/vvp are not installed. The audit on real modules is
checker_audit.py, not these tests.
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import diff_sim as DS  # noqa: E402

HAVE_ICARUS = all(shutil.which(t) for t in ("iverilog", "vvp"))

IFACE = DS.Interface("m", (DS.Port("a", "input", 2), DS.Port("y", "output", 1)))
MUX_IFACE = DS.Interface("mux4to1", (
    DS.Port("e", "input", 1), DS.Port("s", "input", 2), DS.Port("i0", "input", 4),
    DS.Port("i1", "input", 4), DS.Port("i2", "input", 4), DS.Port("i3", "input", 4),
    DS.Port("z", "output", 4)))

AND2 = "module m(input [1:0] a, output y);\n  assign y = a[0] & a[1];\nendmodule\n"
AND2_REWRITE = "module m(input [1:0] a, output y);\n  assign y = &a;\nendmodule\n"
OR2 = "module m(input [1:0] a, output y);\n  assign y = a[0] | a[1];\nendmodule\n"
XOUT = "module m(input [1:0] a, output y);\n  assign y = 1'bx;\nendmodule\n"
WIDE = "module m(input [2:0] a, output y);\n  assign y = &a;\nendmodule\n"
SYNTAX = "module m(input [1:0] a, output y);\n  assign y = ;\nendmodule\n"


def good_output(n, mism=0, per=None, xref=0, xcand=0):
    per = per if per is not None else {"y": (mism, 0 if mism else -1)}
    lines = [f"DIFFSIM vectors={n} mismatched_samples={mism} x_ref_samples={xref} x_cand_samples={xcand}"]
    lines += [f"DIFFSIM_OUT {k} mismatches={m} first_index={f}" for k, (m, f) in per.items()]
    lines += [f"Mismatches: {mism} in {n} samples", "DIFFSIM_DONE"]
    return "\n".join(lines) + "\n"


class LogicTest(unittest.TestCase):
    def test_random_vectors_are_seeded_and_well_formed(self):
        a = DS.random_vectors(MUX_IFACE, 50, seed=1)
        self.assertEqual(a, DS.random_vectors(MUX_IFACE, 50, seed=1))
        self.assertNotEqual(a, DS.random_vectors(MUX_IFACE, 50, seed=2))
        self.assertTrue(all(len(v) == 19 and set(v) <= {"0", "1"} for v in a))
        for bad in (0, DS.MAX_VECTORS + 1):
            with self.assertRaises(ValueError):
                DS.random_vectors(MUX_IFACE, bad, seed=1)

    def test_exhaustive_vectors_cover_every_input_once(self):
        v = DS.exhaustive_vectors(IFACE)
        self.assertEqual(v, ["00", "01", "10", "11"])
        big = DS.Interface("b", (DS.Port("a", "input", 21), DS.Port("y", "output", 1)))
        with self.assertRaises(ValueError):
            DS.exhaustive_vectors(big)

    def test_directed_vector_follows_declared_input_order(self):
        vals = {"i3": "0000", "s": "10", "e": "1", "i0": "0001", "i1": "0010", "i2": "0100"}
        self.assertEqual(DS.directed_vector(MUX_IFACE, vals), "1" + "10" + "0001" + "0010" + "0100" + "0000")
        with self.assertRaises(ValueError):
            DS.directed_vector(MUX_IFACE, {**vals, "s": "1"})          # wrong width
        with self.assertRaises(ValueError):
            DS.directed_vector(MUX_IFACE, {**vals, "s": "1x"})         # not 2-valued
        with self.assertRaises(ValueError):
            DS.directed_vector(MUX_IFACE, {k: v for k, v in vals.items() if k != "e"})

    def test_rename_top_exactly_once(self):
        src = "module mux4to1(e);\ninput e;\nendmodule\nmodule mux4to1x(f);\nendmodule\n"
        out = DS.rename_top(src, "mux4to1", "mux4to1__ref")
        self.assertIn("module mux4to1__ref(e);", out)
        self.assertIn("module mux4to1x(f);", out)                     # prefix match untouched
        self.assertEqual(out.count("endmodule"), 2)
        for bad in ("module other(e);\nendmodule\n", "module m(a);\nendmodule\nmodule m(b);\nendmodule\n"):
            with self.assertRaises(DS.SimUnknown) as cm:
                DS.rename_top(bad, "mux4to1" if "other" in bad else "m", "x")
            self.assertEqual(cm.exception.reason, "rename_failed")

    def test_testbench_compares_every_output_with_case_inequality(self):
        tb = DS.build_testbench(MUX_IFACE, "mux4to1__ref", "mux4to1__cand", 64)
        self.assertIn('$readmemb("vectors.mem", vec_mem);', tb)
        self.assertIn("reg [18:0] vec_mem [0:63];", tb)
        self.assertIn("{e, s, i0, i1, i2, i3} = vec;", tb)
        self.assertIn("mux4to1__ref ref_i (.e(e), .s(s), .i0(i0), .i1(i1), .i2(i2), .i3(i3), .z(ref_z));", tb)
        self.assertIn("mux4to1__cand cand_i (.e(e), .s(s), .i0(i0), .i1(i1), .i2(i2), .i3(i3), .z(cand_z));", tb)
        self.assertIn("if (ref_z !== cand_z) begin", tb)
        self.assertIn("if (^ref_z === 1'bx) refx = 1'b1;", tb)
        self.assertIn("Mismatches: %0d in %0d samples", tb)
        self.assertIn("DIFFSIM_DONE", tb)

    def test_parse_output_reads_counts(self):
        out = good_output(8, mism=3, per={"y": (3, 2)}, xcand=1)
        got = DS.parse_output(out, IFACE, 8)
        self.assertEqual(got["mismatched_samples"], 3)
        self.assertEqual(got["per_output"], {"y": {"mismatches": 3, "first_index": 2}})
        self.assertEqual((got["x_ref_samples"], got["x_cand_samples"]), (0, 1))
        self.assertIsNone(DS.parse_output(good_output(8), IFACE, 8)["per_output"]["y"]["first_index"])

    def test_parse_output_fails_closed(self):
        bad = [good_output(8).replace("DIFFSIM_DONE", ""),          # did not finish
               good_output(7),                                       # wrong vector count
               good_output(8, mism=0, per={"y": (2, 1)}),            # sample vs output disagree
               good_output(8, mism=1, per={"y": (1, -1)}),           # count without first index
               good_output(8).replace("DIFFSIM_OUT y", "DIFFSIM_OUT q")]  # output line missing
        for out in bad:
            with self.assertRaises(DS.SimUnknown) as cm:
                DS.parse_output(out, IFACE, 8)
            self.assertEqual(cm.exception.reason, "malformed_output")

    def test_port_width_warning_is_detected(self):
        line = "tb.v:7: warning: Port 1 (a) of m__cand expects 3 bits, got 2."
        w = DS.port_width_warnings("noise\n" + line + "\n        : Padding 1 high bits of the port.\n")
        self.assertEqual(len(w), 1)
        self.assertEqual((w[0]["port"], w[0]["module"], w[0]["expects"], w[0]["got"]), ("a", "m__cand", 3, 2))
        self.assertEqual(DS.port_width_warnings("warning: something else entirely"), [])

    def test_icarus13_port_width_wording_regression(self):
        # Exact line emitted by Icarus 13 on the laptop (test_wrong_width_candidate...).
        line = "warning: Port 3 (y) of module candidate expects 2 bit(s), given 1."
        w = DS.port_width_warnings(line)
        self.assertEqual(len(w), 1)
        self.assertEqual((w[0]["port"], w[0]["module"], w[0]["expects"], w[0]["got"]),
                         ("y", "candidate", 2, 1))
        for other in ("warning: Port 2 (a) of m expects 1 bit, got 2.",
                      "warning: Port 2 (a) of m expects 4 bits, given 3."):
            self.assertEqual(len(DS.port_width_warnings(other)), 1, other)

    def test_interface_validation(self):
        for bad in (("1a", "input", 1), ("a", "inout", 1), ("a", "input", 0)):
            with self.assertRaises(ValueError):
                DS.Port(*bad)


class _FakeTools:
    """Stands in for iverilog/vvp. `vvp_out` maps 'selfcheck'/'check' to stdout."""

    def __init__(self, vvp_out, compile_rc=None, compile_err=None, vvp_timeout=False):
        self.vvp_out, self.compile_rc = vvp_out, compile_rc or {}
        self.compile_err, self.vvp_timeout = compile_err or {}, vvp_timeout
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        if cmd[0] == "iverilog" and cmd[1] == "-V":
            return subprocess.CompletedProcess(cmd, 0, "Icarus Verilog version 12.0 (fake)\n", "")
        tag = "selfcheck" if any("selfcheck" in c for c in cmd) else "check"
        if cmd[0] == "iverilog":
            return subprocess.CompletedProcess(cmd, self.compile_rc.get(tag, 0), "", self.compile_err.get(tag, ""))
        if self.vvp_timeout:
            raise subprocess.TimeoutExpired(cmd, 1)
        return subprocess.CompletedProcess(cmd, 0, self.vvp_out[tag], "")


class MockedFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        (self.tmp / "ref.v").write_text(AND2)
        (self.tmp / "cand.v").write_text(OR2)
        self.vecs = DS.exhaustive_vectors(IFACE)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_with(self, fake, iface=IFACE):
        with patch.object(DS.shutil, "which", return_value="/usr/bin/fake"), \
                patch.object(DS.subprocess, "run", fake):
            self.n = getattr(self, "n", 0) + 1                 # fresh workdir per call
            return DS.run_diffsim(self.tmp / "ref.v", self.tmp / "cand.v", iface, self.vecs,
                                  self.tmp / f"w{self.n}", seed=7)

    def test_pass_and_fail(self):
        r = self.run_with(_FakeTools({"selfcheck": good_output(4), "check": good_output(4)}))
        self.assertEqual((r["verdict"], r["reason"], r["seed"], r["vectors"]), (DS.SIM_PASS, None, 7, 4))
        r = self.run_with(_FakeTools({"selfcheck": good_output(4),
                                      "check": good_output(4, 2, {"y": (2, 1)})}))
        self.assertEqual((r["verdict"], r["mismatched_samples"]), (DS.SIM_FAIL, 2))
        self.assertIsNotNone(r["timing_s"]["total"])

    def test_selfcheck_failure_is_unknown_not_fail(self):
        r = self.run_with(_FakeTools({"selfcheck": good_output(4, 1, {"y": (1, 0)}), "check": good_output(4)}))
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "harness_selfcheck_failed"))

    def test_x_on_reference_is_unknown(self):
        r = self.run_with(_FakeTools({"selfcheck": good_output(4, xref=2), "check": good_output(4)}))
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "x_or_z_reference_output"))

    def test_candidate_compile_error_and_interface_mismatch_are_distinct(self):
        r = self.run_with(_FakeTools({"selfcheck": good_output(4)}, compile_rc={"check": 1},
                                     compile_err={"check": "cand.v:2: syntax error"}))
        self.assertEqual(r["verdict"], DS.SIM_COMPILE_ERROR)
        r = self.run_with(_FakeTools({"selfcheck": good_output(4), "check": good_output(4)},
                                     compile_err={"check": "warning: Port 1 (a) of m__cand expects 3 bits, got 2."}))
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "candidate_interface_mismatch"))
        r = self.run_with(_FakeTools({"selfcheck": good_output(4)},
                                     compile_err={"selfcheck": "warning: Port 1 (a) of m__ref expects 3 bits, got 2."}))
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "interface_mismatch"))
        r = self.run_with(_FakeTools({"selfcheck": good_output(4), "check": good_output(4)},
                                     compile_err={"check": "warning: Port 3 (y) of module candidate expects 2 bit(s), given 1."}))
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "candidate_interface_mismatch"))

    def test_timeout_is_unknown(self):
        r = self.run_with(_FakeTools({}, vvp_timeout=True))
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "sim_timeout"))

    def test_missing_tools_and_sequential_designs_are_unknown(self):
        with patch.object(DS.shutil, "which", return_value=None):
            r = DS.run_diffsim(self.tmp / "ref.v", self.tmp / "cand.v", IFACE, self.vecs, self.tmp / "w1")
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "tool_missing"))
        seq = DS.Interface("m", IFACE.ports, combinational=False)
        r = self.run_with(_FakeTools({}), iface=seq)
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "unsupported_design"))

    def test_caller_mistakes_raise(self):
        (self.tmp / "busy").mkdir()
        (self.tmp / "busy" / "x").write_text("x")
        with self.assertRaises(ValueError):
            DS.run_diffsim(self.tmp / "ref.v", self.tmp / "cand.v", IFACE, self.vecs, self.tmp / "busy")
        with self.assertRaises(ValueError):
            DS.run_diffsim(self.tmp / "ref.v", self.tmp / "cand.v", IFACE, ["012"], self.tmp / "w2")


@unittest.skipUnless(HAVE_ICARUS, "iverilog/vvp not installed")
class ToolTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def check(self, ref, cand, vecs=None, iface=IFACE):
        (self.tmp / "ref.v").write_text(ref)
        (self.tmp / "cand.v").write_text(cand)
        w = self.tmp / f"w{len(list(self.tmp.iterdir()))}"
        return DS.run_diffsim(self.tmp / "ref.v", self.tmp / "cand.v", iface,
                              vecs or DS.exhaustive_vectors(iface), w)

    def test_rewrite_passes_exhaustively(self):
        r = self.check(AND2, AND2_REWRITE)
        self.assertEqual((r["verdict"], r["mismatched_samples"]), (DS.SIM_PASS, 0), r)

    def test_and_vs_or_mismatch_count_is_exact(self):
        r = self.check(AND2, OR2)                      # differ on a=01 and a=10
        self.assertEqual((r["verdict"], r["mismatched_samples"]), (DS.SIM_FAIL, 2), r)
        self.assertEqual(r["per_output"]["y"], {"mismatches": 2, "first_index": 1})

    def test_vectors_that_miss_the_difference_pass(self):
        r = self.check(AND2, OR2, vecs=["00", "11"])
        self.assertEqual(r["verdict"], DS.SIM_PASS, r)

    def test_x_reference_is_unknown(self):
        r = self.check(XOUT, AND2)
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "x_or_z_reference_output"), r)

    def test_wrong_width_candidate_is_interface_mismatch(self):
        r = self.check(AND2, WIDE)
        self.assertEqual((r["verdict"], r["reason"]), (DS.SIM_UNKNOWN, "candidate_interface_mismatch"), r)

    def test_syntax_error_candidate(self):
        r = self.check(AND2, SYNTAX)
        self.assertEqual(r["verdict"], DS.SIM_COMPILE_ERROR, r)


if __name__ == "__main__":
    unittest.main()
