"""External-RTL task packager (task_packager.py) and package validation (package_validation.py).

Run for every packaged task (mux4to1, gray2bin, bitscan).
- Offline layer: package contents, determinism, immutability, tamper detection, description
  audit, provenance pinning, binary-input scope, and the scripted gated run through the REAL
  loop and adapter, with the verifier and Yosys replaced by deterministic fakes.
- Real-tool layer (skipped where Icarus/Yosys are absent): the full `validate()` for each task.
"""
import json
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import diff_sim as DS                     # noqa: E402
import formal_gate as FG                  # noqa: E402
import package_validation as PV           # noqa: E402
import task_packager as TP                # noqa: E402
from verilog_pipeline import extract_interface, extract_verilog  # noqa: E402

SPECS = TP.HERE / "task_specs"
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
BINARY_SCOPE = "Every input is a binary value (0 or 1, never\nX or Z)"


def _have_source(tid):
    spec = json.loads((SPECS / f"{tid}.json").read_text())
    return (TP.ROOT / spec["provenance"]["local_file"]).is_file()


def _verify_dict(passed, mism, n):
    out = (f"DIFFSIM vectors={n} mismatched_samples={mism} x_ref_samples=0 x_cand_samples=0\n"
           + (f"Hint: Output 'o' has {mism} mismatches. First mismatch occurred at time 0.\n" if mism
              else "Hint: Output 'o' has no mismatches.\n")
           + f"Mismatches: {mism} in {n} samples\nDIFFSIM_DONE\n")
    return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.01, "sim_ran": True,
            "sim_timed_out": False, "sim_output": out, "sim_latency_s": 0.02, "passed": passed,
            "mismatches": mism, "mismatch_total": n}


class _PackageCases:
    TID = None

    def setUp(self):
        if not _have_source(self.TID):
            self.skipTest("gitignored OpenCores source not present")
        self.spec_path = SPECS / f"{self.TID}.json"
        self.spec = TP.load_spec(self.spec_path)
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.pkg = self.tmp / "pkg"
        self.m = TP.build(self.spec_path, self.pkg)
        self.source = (TP.ROOT / self.spec["provenance"]["local_file"]).read_text()

    def read(self, suffix):
        return (self.pkg / f"{self.TID}_{suffix}").read_text()

    def correct(self):
        return next(c for c in self.spec["validation_candidates"] if c["expect"] == "correct")["code"]

    # -- package contents ------------------------------------------------------------
    def test_files_and_hashes(self):
        names = sorted(p.name for p in self.pkg.iterdir())
        self.assertEqual(names, sorted(f"{self.TID}_{s}" for s in
                                       ("prompt.txt", "ref.sv", "test.sv", "gate.json", "package.json")))
        self.assertEqual(TP.verify(self.pkg, self.TID)["files"], self.m["files"])
        self.assertEqual(self.m["provenance"]["source_sha256"],
                         TP.sha256_file(TP.ROOT / self.m["provenance"]["local_file"]))
        self.assertEqual(self.m["package_version"], "v2")
        self.assertEqual(self.m["success_contract"]["gate_contract"], "formal_gate/v1")
        self.assertIn("binary inputs only", self.m["success_contract"]["input_scope"])
        self.assertTrue(self.m["formal_available_at_evaluation"])
        self.assertEqual(self.m["description_audit"]["reviews"]["human_review"]["status"], "pending")

    def test_deterministic_and_immutable(self):
        self.assertEqual(TP.build(self.spec_path, self.tmp / "pkg2")["files"], self.m["files"])
        TP.build(self.spec_path, self.pkg)                     # same content: allowed
        (self.pkg / f"{self.TID}_test.sv").write_text("tampered\n")
        with self.assertRaises(TP.PackageError):
            TP.verify(self.pkg, self.TID)
        with self.assertRaises(TP.PackageError):
            TP.build(self.spec_path, self.pkg)                 # different content: refused

    def test_prompt_interface_scope_and_no_leaks(self):
        p = self.read("prompt.txt")
        self.assertIsNotNone(extract_interface(p))
        for port in self.spec["interface"]:
            w = f" ({port['width']} bits)" if port["width"] > 1 else ""
            self.assertIn(f" - {port['direction']:<6} {port['name']}{w}\n", p)
        self.assertIn(BINARY_SCOPE, p)
        self.assertEqual(p.count("binary value"), 1)
        ports = {q["name"] for q in self.spec["interface"]}
        internal = {i for i in TP.identifiers(self.source) - TP.VERILOG_KEYWORDS - ports if len(i) > 1}
        words = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", p))
        self.assertEqual(internal & words, set())
        self.assertNotIn(self.spec["reference"]["top"], p)
        for leak in ("always", "assign", "endmodule", "<=", "generate"):
            self.assertNotIn(leak, p)
        self.assertTrue(self.m["description_audit"]["automated"]["passed"])

    def test_reference_is_pinned_source_plus_wrapper(self):
        r = self.read("ref.sv")
        core = self.spec["reference"]["core_module_name"]
        self.assertIn(f"module {core}", r)
        self.assertNotIn(f"module {self.spec['reference']['top']} ", r)
        self.assertEqual(len(re.findall(r"\bmodule\s+RefModule\b", r)), 1)
        params = ", ".join(f".{k}({v})" for k, v in sorted(self.spec["reference"]["parameters"].items()))
        self.assertIn(f"{core} #({params}) core (", r)
        self.assertIn(f"module RefModule({TP._ports_decl(TP.interface_of(self.spec))});", r)

    def test_testbench_is_reproducible_and_self_contained(self):
        t = self.read("test.sv")
        vecs, mode, seed = TP.test_vectors(self.spec)
        bits = TP.interface_of(self.spec).input_bits
        expect_mode = "every_input" if (1 << bits) <= 512 else "uniform_random"
        self.assertEqual((mode, len(vecs), seed), (expect_mode, min(512, 1 << bits), TP.test_seed(self.TID)))
        self.assertEqual(self.m["test"]["vectors_sha256"], DS.vectors_sha256(vecs))
        self.assertIn(self.m["test"]["vectors_sha256"], t.splitlines()[0])
        self.assertIn("module tb;", t)
        self.assertNotIn("$readmemb", t)
        self.assertEqual(len(re.findall(rf"vec_mem\[\d+\] = {bits}'b[01]{{{bits}}};", t)), len(vecs))
        self.assertIn("RefModule ref_i", t)
        self.assertIn("TopModule cand_i", t)

    def test_gate_settings_load(self):
        g = FG.TaskGateSpec.load(self.pkg / f"{self.TID}_gate.json", self.pkg / f"{self.TID}_ref.sv")
        self.assertEqual((g.reference_top, g.candidate_top, g.expected_parameters), ("RefModule", "TopModule", {}))

    def test_reference_as_candidate_renames_every_module(self):
        text = FG.reference_as_candidate(self.read("ref.sv"), "RefModule", "TopModule")
        core = self.spec["reference"]["core_module_name"]
        self.assertIn("module TopModule(", text)
        self.assertIn(f"module {core}__selfcheck", text)
        self.assertNotIn("RefModule", text)

    def test_validation_candidates_declared(self):
        cands = self.spec["validation_candidates"]
        self.assertEqual(sum(c["expect"] == "correct" for c in cands), 1)
        self.assertGreaterEqual(sum(c["expect"] == "wrong" for c in cands), 4)
        for c in cands:
            self.assertTrue(extract_verilog(c["code"]).startswith("module TopModule("), c["id"])

    def test_rare_candidate_only_when_test_is_sampled(self):
        vecs, mode, _ = TP.test_vectors(self.spec)
        if mode == "every_input":
            with self.assertRaises(TP.PackageError):
                PV.rare_candidate(self.spec, vecs)
            return
        code, target = PV.rare_candidate(self.spec, vecs)
        self.assertNotIn(target, set(vecs))
        self.assertIn(f"'b{target}", code)
        self.assertIn("module TopModule__base(", code)

    # -- scripted run through the real loop and adapter, fake tools ------------------
    def test_scripted_run_offline(self):
        correct = "".join(self.correct().split())
        n = self.m["test"]["vectors"]
        norm = lambda path: "".join(pathlib.Path(path).read_text().split())  # noqa: E731

        def fake_compile(cand, test, ref, sim):
            text = norm(cand)
            ok = "gate_preflight" in str(cand) or correct in text or "TopModule__base" in text
            return _verify_dict(ok, 0 if ok else 7, n)

        def fake_check(ref, cand, top, overrides, outdir, solver, wall, expected_parameters=None):
            ok = "preflight" in str(outdir) or correct in norm(cand)
            return {"result": "EQUIVALENT" if ok else "COUNTEREXAMPLE", "reason": None, "error": None,
                    "elapsed_s": 0.05, "counterexample": None if ok else {"inputs": {}},
                    "replay": None if ok else {"confirmed": True}, "tool": {}}

        r = PV.scripted_gated_run(self.spec, self.pkg, self.tmp / "work",
                                  compile_fn=fake_compile, checker=fake_check)
        self.assertTrue(r["ok"], r["expectations"])
        if self.m["test"]["mode"] == "every_input":
            self.assertEqual(r["decisions"], ["continue_fail", "accept"])
            self.assertEqual(r["labels"], [1])
        else:
            self.assertEqual(r["decisions"], ["continue_fail", "formal_reject", "accept"])
            self.assertEqual(r["labels"], [1, 1])

    # -- real tools ------------------------------------------------------------------
    @unittest.skipUnless(HAVE_TOOLS, "Icarus/Yosys not installed here; run on the laptop")
    def test_real_tool_validation(self):
        rep = PV.validate(self.spec_path, self.pkg, self.tmp / "validate")
        self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))
        for row in rep["checks"]["candidates"]:
            want = FG.F_EQUIVALENT if row["expect"] == "correct" else FG.F_COUNTEREXAMPLE
            self.assertEqual(row["formal_class"], want, row["id"])


class Mux4to1Test(_PackageCases, unittest.TestCase):
    TID = "oc26_mux4to1"

    def test_mux_specifics(self):
        r = self.read("ref.sv")
        self.assertIn("GNU Lesser General Public License", r)
        self.assertIn("module pkg_oc26_mux4to1_core(e, s, i0, i1, i2, i3, z);", r)
        self.assertNotIn("WID", self.read("prompt.txt"))
        reviews = self.m["description_audit"]["reviews"]["ai_reviews"]
        self.assertEqual(len(reviews), 1)
        self.assertIn("not a human", reviews[0]["reviewer"])


class Gray2binTest(_PackageCases, unittest.TestCase):
    TID = "oc22_gray2bin"

    def test_exhaustive_pinned_test(self):
        self.assertEqual((self.m["test"]["mode"], self.m["test"]["vectors"],
                          self.m["test"]["share_of_input_space"]), ("every_input", 16, 1.0))
        self.assertNotIn("lpm_size", self.read("prompt.txt"))


class BitscanTest(_PackageCases, unittest.TestCase):
    TID = "oc02_bitscan"

    def test_sampled_pinned_test_and_predictions(self):
        self.assertEqual((self.m["test"]["mode"], self.m["test"]["vectors"]), ("uniform_random", 512))
        p = self.read("prompt.txt")
        for leak in ("WIDTH", "in_rev", "out_rev", "bitscan"):
            self.assertNotIn(leak, p)
        rare = [c["id"] for c in self.spec["validation_candidates"]
                if c["expect"] == "wrong" and c["predicted_exposure"]["distinguishing_inputs"] == 1]
        self.assertEqual(rare, ["W2", "W3"])


class SpecRefusalTest(unittest.TestCase):
    def setUp(self):
        if not _have_source("oc26_mux4to1"):
            self.skipTest("gitignored OpenCores source not present")
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.spec = json.loads((SPECS / "oc26_mux4to1.json").read_text())

    def write(self, spec):
        p = self.tmp / "spec.json"
        p.write_text(json.dumps(spec))
        return p

    def test_source_hash_mismatch(self):
        s = dict(self.spec, provenance=dict(self.spec["provenance"], source_sha256="0" * 64))
        with self.assertRaises(TP.PackageError):
            TP.build(self.write(s), self.tmp / "o")

    def test_description_leak_and_code_refused(self):
        for d in ("Use WID bits for each input.", "Use assign z = e ? x : 0;"):
            with self.assertRaises(TP.PackageError):
                TP.build(self.write(dict(self.spec, description=d)), self.tmp / "o")

    def test_verilogeval_like_id_refused(self):
        with self.assertRaises(TP.PackageError):
            TP.load_spec(self.write(dict(self.spec, task_id="prob001_zero")))


if __name__ == "__main__":
    unittest.main()
