"""D-103: module renaming keeps SystemVerilog end labels consistent (packaging, gate reference copy,
reference-as-candidate self-check), and validation reports failures instead of crashing.
Old package versions stay byte-for-byte."""
import json
import pathlib
import re
import shutil
import tempfile
import unittest
from unittest import mock

from verilog_eval_demo import diff_sim as DS
from verilog_eval_demo import formal_gate as FG
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import package_validation as PV

REPO = pathlib.Path(__file__).resolve().parents[2]
PKGS = REPO / "external_sources" / "task_packages"
SPECS = REPO / "verilog_eval_demo" / "task_specs"
VE = REPO / "verilog_eval_demo" / "problems"


def old_rename(text, top, new):           # the pre-D-103 behaviour, for byte-identity checks
    return re.sub(r"\bmodule(\s+)" + re.escape(top) + r"\b", lambda m: "module" + m.group(1) + new, text)


class RenameTest(unittest.TestCase):
    def test_labelled_ending(self):
        src = "module foo (input a, output b);\n  assign b = a;\nendmodule : foo\n"
        self.assertEqual(DS.rename_top(src, "foo", "bar"),
                         "module bar (input a, output b);\n  assign b = a;\nendmodule : bar\n")

    def test_label_spacing_variants(self):
        for end in ("endmodule:foo", "endmodule :foo", "endmodule\t:  foo", "endmodule\n: foo"):
            out = DS.rename_top(f"module foo(input a);\n{end}\n", "foo", "bar")
            self.assertEqual(out, f"module bar(input a);\n{end.replace('foo', 'bar')}\n", end)

    def test_unlabelled_is_byte_identical(self):
        src = "module foo(input a, output b);\n  assign b = a; // endmodule : foo\nendmodule\n"
        self.assertEqual(DS.rename_top(src, "foo", "bar"), old_rename(src, "foo", "bar"))

    def test_label_in_comment_or_string_untouched(self):
        src = ('module foo(input a);\n  initial $display("endmodule : foo");\n'
               "  /* endmodule : foo */\nendmodule // : foo\n")
        out = DS.rename_top(src, "foo", "bar")
        self.assertEqual(out, old_rename(src, "foo", "bar"))
        self.assertIn('"endmodule : foo"', out)
        self.assertIn("/* endmodule : foo */", out)

    def test_only_the_renamed_modules_label(self):
        src = ("module helper(input x, output y); assign y = x; endmodule : helper\n"
               "module foo(input a, output b); helper h(a, b); endmodule : foo\n"
               "module other(); endmodule : other\n")
        out = DS.rename_top(src, "foo", "bar")
        self.assertIn("endmodule : helper", out)
        self.assertIn("endmodule : other", out)
        self.assertIn("module bar(", out)
        self.assertIn("endmodule : bar", out)
        self.assertNotIn("endmodule : foo", out)

    def test_mismatched_upstream_label_left_alone(self):
        src = "module foo(input a);\nendmodule : something_else\n"
        self.assertEqual(DS.rename_top(src, "foo", "bar"), old_rename(src, "foo", "bar"))

    def test_identifier_prefix_not_matched(self):
        src = "module foo(input a);\nendmodule : foo_x\n"
        self.assertEqual(DS.rename_top(src, "foo", "bar"), old_rename(src, "foo", "bar"))

    def test_count_rule_unchanged(self):
        with self.assertRaises(DS.SimUnknown):
            DS.rename_top("module foo(); endmodule\nmodule foo(); endmodule\n", "foo", "bar")
        with self.assertRaises(DS.SimUnknown):
            DS.rename_top("module baz(); endmodule\n", "foo", "bar")

    @unittest.skipUnless(VE.exists(), "VerilogEval problems not present")
    def test_verilogeval_path_byte_identical(self):
        n = 0
        for p in sorted(VE.glob("*_ref.sv")):
            t = p.read_text(errors="replace")
            if len(re.findall(r"\bmodule\s+RefModule\b", t)) == 1:
                self.assertEqual(DS.rename_top(t, "RefModule", "R"), old_rename(t, "RefModule", "R"), p.name)
                n += 1
        self.assertGreater(n, 100)


class SelfCheckTest(unittest.TestCase):
    def test_reference_as_candidate_with_labels(self):
        ref = ("module core_x (input [3:0] a, output [3:0] y);\n  assign y = a;\nendmodule : core_x\n"
               "module RefModule(input [3:0] a, output [3:0] y);\n  core_x c (.a(a), .y(y));\nendmodule : RefModule\n")
        out = FG.reference_as_candidate(ref, "RefModule", "TopModule")
        self.assertIn("module core_x__selfcheck", out)
        self.assertIn("endmodule : core_x__selfcheck", out)
        self.assertIn("module TopModule(", out)
        self.assertIn("endmodule : TopModule", out)
        self.assertNotIn("endmodule : RefModule", out)

    def test_reference_as_candidate_unlabelled_unchanged(self):
        ref = ("module core_x (input a, output y); assign y = a; endmodule\n"
               "module RefModule(input a, output y); core_x c (.a(a), .y(y)); endmodule\n")
        old = re.sub(r"\bcore_x\b", "core_x__selfcheck", ref)
        old = re.sub(r"\bmodule(\s+)RefModule\b", lambda m: "module" + m.group(1) + "TopModule", old)
        self.assertEqual(FG.reference_as_candidate(ref, "RefModule", "TopModule"), old)

    def test_gate_reference_copy(self):
        with tempfile.TemporaryDirectory() as d:
            ref = pathlib.Path(d) / "r.sv"
            ref.write_text("module RefModule(input a, output b); assign b = a; endmodule : RefModule\n")
            g = FG.FormalGate(FG.TaskGateSpec(reference_path=ref))
            text = g._reference_copy(pathlib.Path(d) / "w").read_text()
        self.assertIn("module TopModule(", text)
        self.assertIn("endmodule : TopModule", text)


class PackageVersionTest(unittest.TestCase):
    @unittest.skipUnless((PKGS / "v5_collection_b2_r2").exists(), "b2 r2 packages not present")
    def test_hamming_packages_fixed_and_recorded(self):
        for t in ("ot_hamming_enc22", "ot_hamming_dec22"):
            ref = (PKGS / "v5_collection_b2_r2" / f"{t}_ref.sv").read_text()
            self.assertIn(f"endmodule : pkg_{t}_core", ref)
            self.assertNotIn("endmodule : prim_secded", ref)
            m = json.loads((PKGS / "v5_collection_b2_r2" / f"{t}_package.json").read_text())
            self.assertEqual(m["module_rename"]["rule"], "module_rename/v2")
            self.assertEqual(m["package_version"], "v5")
        # the failed first build is kept, not overwritten (only where it exists: Mac/VM, not NSCC)
        first = PKGS / "v5_collection_b2" / "ot_hamming_enc22_ref.sv"
        if first.exists():
            self.assertIn("endmodule : prim_secded_hamming_22_16_enc", first.read_text())

    @unittest.skipUnless(PKGS.exists(), "packages not present")
    def test_every_earlier_package_rebuilds_byte_identically(self):
        """Every package directory (except the first b2 build, whose two Hamming packages were never
        valid) rebuilds byte-for-byte with today's packager; no manifest gains module_rename."""
        n = 0
        for d in sorted(p for p in PKGS.iterdir() if p.is_dir() and p.name not in ("v1", "v5_collection_b2", "v5_collection_b2_r2")):
            for man in sorted(d.glob("*_package.json")):
                # Preserved failed B3 build: its SHA wrapper used the wrong source
                # port. The corrected spec intentionally cannot rebuild these bytes.
                if d.name == "v5_collection_b3" and man.name == "secworks_sha256_k_package.json":
                    broken = (d / "secworks_sha256_k_ref.sv").read_text()
                    self.assertIn(".K_val(K_val)", broken)
                    continue
                m = json.loads(man.read_text())
                spec = SPECS / m["spec"]["file"]
                if not (REPO / m["provenance"]["local_file"]).is_file():
                    continue
                with tempfile.TemporaryDirectory() as tmp:
                    TP.build(spec, tmp, version=m["package_version"])
                    for f in sorted(pathlib.Path(tmp).iterdir()):
                        self.assertEqual(f.read_bytes(), (d / f.name).read_bytes(), f"{d.name}/{f.name}")
                        n += 1
                self.assertNotIn("module_rename", m)
        if n == 0:
            self.skipTest("no earlier package directories with pinned sources here")
        for t in ("ot_ascon_sbox", "present_sbox", "cvw_clmul", "cvw_comparator16"):
            for f in sorted((PKGS / "v5_collection_b2").glob(f"{t}_*")):     # empty where absent
                self.assertEqual(f.read_bytes(), (PKGS / "v5_collection_b2_r2" / f.name).read_bytes(), f.name)


class ValidationRobustnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_broken_package_gives_a_report(self):
        (self.tmp / "pkg").mkdir()
        rep = PV.validate(SPECS / "cvw_clmul.json", self.tmp / "pkg", self.tmp / "work")
        self.assertFalse(rep["summary"]["all_checks_passed"])
        self.assertEqual(rep["summary"]["stage_errors"], ["integrity"])
        self.assertIn("error", rep["checks"]["integrity"])

    @unittest.skipUnless((PKGS / "v5_collection_b2_r2" / "cvw_clmul_ref.sv").exists(), "b2 r2 packages not present")
    def test_stage_exceptions_are_recorded(self):
        boom = RuntimeError("simulated tool crash")
        with mock.patch.object(PV, "compile_and_simulate", side_effect=boom), \
                mock.patch.object(PV, "scripted_gated_run", side_effect=boom), \
                mock.patch.object(FG.FormalGate, "preflight", side_effect=FG.GateError("preflight failed: x")), \
                mock.patch.object(FG.FormalGate, "check", return_value={"result": "UNKNOWN/TIMEOUT", "reason": "tool_error"}):
            rep = PV.validate(SPECS / "cvw_clmul.json", PKGS / "v5_collection_b2_r2", self.tmp / "work")
        s = rep["summary"]
        self.assertFalse(s["all_checks_passed"])
        self.assertIn("reference_self", s["stage_errors"])
        self.assertIn("scripted_gated_run", s["stage_errors"])
        self.assertTrue(all(f"candidate {c}" in s["stage_errors"] for c in ("P1", "W1", "W2", "W3")))
        self.assertIn("simulated tool crash", rep["checks"]["scripted_gated_run"]["error"])
        json.dumps(rep)                                       # the report is serialisable


if __name__ == "__main__":
    unittest.main()
