"""Next source wave r5: offline checks, and real-tool package validation where Icarus/Yosys exist.
Run from the repository root:  python3 -m unittest -v work.next_source_wave.test_next_wave_r5"""
import json, pathlib, shutil, sys, tempfile, unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
from verilog_eval_demo import source_audit as SA
from verilog_eval_demo import pilot_batch as PB          # read only: the collection task lists

SPECS = HERE / "specs"
PKG = HERE / "packages_v5"
R5 = ("j80_scancode_translator", "hazard3_onehot_encode", "pulp_divsqrt_iteration", "c906_ifu_pre_decd",
      "c906_fcnvt_xtoh_sh", "jt51_pm", "jt12_eg_step")
GROUPS = {"j80_scancode_translator": "jamieiles", "hazard3_onehot_encode": "wren6991", "pulp_divsqrt_iteration": "pulp-platform",
          "c906_ifu_pre_decd": "openc906", "c906_fcnvt_xtoh_sh": "openc906", "jt51_pm": "jotego", "jt12_eg_step": "jotego"}
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
HAVE_SRC = all((ROOT / json.loads((SPECS / f"{t}.json").read_text())["provenance"]["local_file"]).is_file() for t in R5)

def spec(t): return TP.load_spec(SPECS / f"{t}.json")
def collected():
    out = []
    for name in ("collection_b1", "collection_b2", "collection_b3", "collection_b4"):
        out += list(PB.BATCHES[name].tasks)
    return out

class SelectionTest(unittest.TestCase):
    def test_new_tasks_and_cap(self):
        prev = collected()
        self.assertFalse(set(R5) & set(prev))
        projects = {}
        for t in prev:
            p = TP.load_spec(ROOT / "verilog_eval_demo" / "task_specs" / f"{t}.json")["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        for t in R5:
            p = spec(t)["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        self.assertTrue(all(n <= 4 for n in projects.values()), projects)

    def test_relationship_groups_recorded(self):
        for t in R5:
            self.assertEqual(spec(t)["provenance"]["relationship_group"], GROUPS[t], t)

    def test_no_benchmark_source(self):
        for t in R5:
            pv = spec(t)["provenance"]
            self.assertEqual(pv["source"], "GitHub")
            self.assertNotIn("verilog-eval", pv["project_url"].lower())

class SpecTest(unittest.TestCase):
    def test_candidates(self):
        for t in R5:
            cs = spec(t)["validation_candidates"]
            self.assertEqual([c["expect"] for c in cs], ["correct", "wrong", "wrong", "wrong"], t)
            for c in cs:
                self.assertEqual(LC.scan(c["code"]), [], (t, c["id"]))
                if c["expect"] == "wrong":
                    self.assertGreater(c["predicted_exposure"]["v5_vectors_distinguishing"], 0, (t, c["id"]))

    def test_model_check_recorded(self):
        for t in R5:
            mc = spec(t)["description_audit"]["draft_model_check"]
            self.assertEqual(mc["description_vs_reference_disagreements"], 0, t)

    def test_offline_screen(self):
        res = json.loads((HERE / "r5_offline.json").read_text())
        self.assertEqual(res["summary"]["by_status"], {"eligible_pending_tools": 7})

    @unittest.skipUnless(HAVE_SRC, "r5 sources not pinned here")
    def test_offline_is_reproducible(self):
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for f in ("r5_candidates.json", "r5_pinned.json"):
            shutil.copy(HERE / f, tmp / f)
        with mock.patch.object(SA, "SPEC_DIR", tmp):
            SA.offline("r5")
        self.assertEqual((tmp / "r5_offline.json").read_bytes(), (HERE / "r5_offline.json").read_bytes())

@unittest.skipUnless(HAVE_SRC and PKG.exists(), "r5 sources or packages not present")
class PackageTest(unittest.TestCase):
    def test_packages_rebuild_identically(self):
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for t in R5:
            TP.build(SPECS / f"{t}.json", tmp, version="v5")
            for f in sorted(tmp.glob(f"{t}_*")):
                self.assertEqual(f.read_bytes(), (PKG / f.name).read_bytes(), f.name)

@unittest.skipUnless(HAVE_TOOLS and HAVE_SRC and PKG.exists(), "Icarus/Yosys or r5 packages not present")
class RealToolValidationTest(unittest.TestCase):
    def test_validate_all(self):
        from verilog_eval_demo import package_validation as PV
        tmp = pathlib.Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, tmp)
        for t in R5:
            with self.subTest(t):
                TP.build(SPECS / f"{t}.json", tmp / "pkg", version="v5")
                rep = PV.validate(SPECS / f"{t}.json", tmp / "pkg", tmp / f"val_{t}")
                self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))

if __name__ == "__main__":
    unittest.main()
