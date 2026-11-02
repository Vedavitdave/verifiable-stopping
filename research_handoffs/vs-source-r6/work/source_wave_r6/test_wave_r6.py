"""Source wave r6: offline checks, and real-tool package validation where Icarus/Yosys exist.
Run from the repository root (the four support_files/v1 tasks need the vs-multifile packager patch applied):
  python3 -m unittest -v work/source_wave_r6/test_wave_r6.py"""
import json, pathlib, shutil, sys, tempfile, unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
from verilog_eval_demo import source_audit as SA
from verilog_eval_demo import pilot_batch as PB          # read only: the collected task lists

SPECS = HERE / "specs"
PKG = HERE / "packages_v5"
R6 = ("c910_fadd_close_s0", "c910_decd_special", "abr_barrett", "cva5_fp_special", "abr_decompress", "abr_decompose_r1",
      "abr_norm_check", "hazard3_shift_barrel", "uhd_float_to_fixed", "uhd_cic_dec_shifter")
MULTI = ("abr_decompress", "abr_decompose_r1", "abr_norm_check", "hazard3_shift_barrel")
GROUPS = {"c910_fadd_close_s0": "family:thead", "c910_decd_special": "family:thead", "abr_barrett": "family:adams-bridge",
          "cva5_fp_special": "family:cva5-sfu", "abr_decompress": "family:adams-bridge", "abr_decompose_r1": "family:adams-bridge",
          "abr_norm_check": "family:adams-bridge", "hazard3_shift_barrel": "family:wren6991",
          "uhd_float_to_fixed": "family:ettus", "uhd_cic_dec_shifter": "family:ettus"}
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
HAVE_PATCH = hasattr(TP, "SUPPORT_RULE")
def spec(t): return TP.load_spec(SPECS / f"{t}.json")
HAVE_SRC = all((ROOT / spec(t)["provenance"]["local_file"]).is_file() for t in R6)
def buildable(t): return HAVE_PATCH or t not in MULTI

def collected():
    out = []
    for name in ("collection_b1", "collection_b2", "collection_b3", "collection_b4", "collection_b5"):
        out += list(PB.BATCHES[name].tasks)
    return out

class SelectionTest(unittest.TestCase):
    def test_new_tasks_and_project_cap(self):
        prev = collected()
        self.assertFalse(set(R6) & set(prev))
        self.assertNotIn("j80_jump_test", R6)
        projects = {}
        for t in prev:
            p = TP.load_spec(ROOT / "verilog_eval_demo" / "task_specs" / f"{t}.json")["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        for t in R6:
            p = spec(t)["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        self.assertTrue(all(n <= 4 for n in projects.values()), projects)

    def test_relationship_groups_recorded(self):
        for t in R6:
            self.assertEqual(spec(t)["provenance"]["relationship_group"], GROUPS[t], t)

    def test_no_benchmark_source(self):
        for t in R6:
            pv = spec(t)["provenance"]
            self.assertEqual(pv["source"], "GitHub")
            for bad in ("verilog-eval", "verilogeval", "cvdp", "resbench"):
                self.assertNotIn(bad, pv["project_url"].lower())

class SpecTest(unittest.TestCase):
    def test_controls(self):
        for t in R6:
            cs = spec(t)["validation_candidates"]
            self.assertEqual([c["expect"] for c in cs], ["correct", "wrong", "wrong", "wrong"], t)
            sim_caught = 0
            for c in cs:
                self.assertEqual(LC.scan(c["code"]), [], (t, c["id"]))
                if c["expect"] == "wrong":
                    n = c["predicted_exposure"]["v5_vectors_distinguishing"]
                    sim_caught += n > 0
                    if n == 0:
                        self.assertIn("expected_outcome", c["predicted_exposure"], (t, c["id"]))
            self.assertGreaterEqual(sim_caught, 1, t)

    def test_model_check_recorded(self):
        for t in R6:
            mc = spec(t)["description_audit"]["draft_model_check"]
            self.assertEqual(mc["description_vs_reference_disagreements"], 0, t)

    def test_offline_screen(self):
        res = json.loads((HERE / "r6_offline.json").read_text())
        self.assertEqual(res["summary"]["by_status"], {"eligible_pending_tools": 10})

    @unittest.skipUnless(HAVE_SRC, "r6 sources not pinned here")
    def test_offline_is_reproducible(self):
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for f in ("r6_candidates.json", "r6_pinned.json"):
            shutil.copy(HERE / f, tmp / f)
        with mock.patch.object(SA, "SPEC_DIR", tmp):
            SA.offline("r6")
        self.assertEqual((tmp / "r6_offline.json").read_bytes(), (HERE / "r6_offline.json").read_bytes())

    def test_support_entries(self):
        for t in R6:
            sup = spec(t)["reference"].get("support_files") or []
            self.assertEqual(bool(sup), t in MULTI, t)
            self.assertLessEqual(len(sup), 3)
            for e in sup:
                self.assertTrue(e["license_evidence"])

@unittest.skipUnless(HAVE_SRC and PKG.exists(), "r6 sources or packages not present")
class PackageTest(unittest.TestCase):
    def test_packages_rebuild_identically(self):
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for t in R6:
            if not buildable(t):
                continue
            TP.build(SPECS / f"{t}.json", tmp, version="v5")
            files = sorted(tmp.glob(f"{t}_*"))
            self.assertEqual(len(files), 5, t)
            for f in files:
                self.assertEqual(f.read_bytes(), (PKG / f.name).read_bytes(), f.name)

    def test_prompts_carry_no_reference_identifiers(self):
        for t in R6:
            s = spec(t)
            texts = [(ROOT / s["provenance"]["local_file"]).read_text()] + \
                    [(ROOT / e["local_file"]).read_text() for e in s["reference"].get("support_files") or []]
            self.assertTrue(TP.audit_description(s, "\n".join(texts))["passed"], t)

@unittest.skipUnless(HAVE_TOOLS and HAVE_SRC and HAVE_PATCH, "Icarus/Yosys, r6 sources or the support_files/v1 patch not present")
class RealToolValidationTest(unittest.TestCase):
    def test_validate_all(self):
        from verilog_eval_demo import package_validation as PV
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for t in R6:
            with self.subTest(t):
                TP.build(SPECS / f"{t}.json", tmp / "pkg", version="v5")
                rep = PV.validate(SPECS / f"{t}.json", tmp / "pkg", tmp / f"val_{t}")
                self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))

if __name__ == "__main__":
    unittest.main()
