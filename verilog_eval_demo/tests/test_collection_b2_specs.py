"""D-102: collection_b2 task specs and v5 packages (6 tasks). Offline checks here; real-tool
package validation runs on the Mac (skipped without Icarus/Yosys)."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
from verilog_eval_demo import formal_equivalence as FE

REPO = pathlib.Path(__file__).resolve().parents[2]
SPECS = REPO / "verilog_eval_demo" / "task_specs"
PKG = REPO / "external_sources" / "task_packages" / "v5_collection_b2_r2"   # D-103: r1 build kept, Hamming refs had stale end labels
B2 = ("ot_ascon_sbox", "present_sbox", "ot_hamming_enc22", "ot_hamming_dec22", "cvw_clmul", "cvw_comparator16")
B1 = ("oc13_qadd", "cvw_aplusbeq0", "cvw_prioritythermometer", "cv32_popcnt", "cv32_ff_one",
      "ot_onehot_enc", "present_permutation", "axis_priority_encoder", "nyuzi_oh_to_idx")
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
HAVE_SRC = all((REPO / TP.load_spec(SPECS / f"{t}.json")["provenance"]["local_file"]).is_file() for t in B2)


def spec(t):
    return TP.load_spec(SPECS / f"{t}.json")


class SpecTest(unittest.TestCase):
    def test_selection_rules(self):
        self.assertFalse(set(B2) & set(B1))                       # no b1 task repeated
        self.assertNotIn("oc13_qadd", B2)                          # clarified qadd is a separate diagnostic
        projects = {}
        for t in B1 + B2:
            p = spec(t)["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        self.assertTrue(all(n <= 4 for n in projects.values()), projects)   # cap across b1 + b2

    def test_candidates(self):
        for t in B2:
            cs = spec(t)["validation_candidates"]
            self.assertEqual([c["expect"] for c in cs], ["correct", "wrong", "wrong", "wrong"], t)
            for c in cs:
                self.assertEqual(LC.scan(c["code"]), [], (t, c["id"]))   # every candidate obeys rtl_language/v1
                if c["expect"] == "wrong":
                    self.assertGreater(c["predicted_exposure"].get("v5_vectors_distinguishing",
                                       c["predicted_exposure"].get("v4_vectors_distinguishing", 0)), 0, (t, c["id"]))

    def test_parameter_configuration_frozen(self):
        s = spec("cvw_comparator16")
        pc = s["parameter_configuration"]
        self.assertEqual(pc["parameters"], s["reference"]["parameters"])
        self.assertEqual(pc["parameters"], {"WIDTH": 16})
        self.assertIn("before any model run", pc["frozen"])
        self.assertTrue(pc["why"])
        for t in B2:
            if t != "cvw_comparator16" and t != "cvw_clmul":
                self.assertEqual(spec(t)["reference"]["parameters"], {}, t)
        self.assertEqual(spec("cvw_clmul")["reference"]["parameters"], {"WIDTH": 32})   # the shipped default

    def test_scope_check_recorded(self):
        for t in B2[1:]:
            self.assertTrue(spec(t)["description_audit"]["scope_check"], t)

    def test_reviews_bind_to_the_prompts(self):
        revs = json.loads((SPECS / "description_reviews.json").read_text())["reviews"]
        for t in B2:
            sha = hashlib.sha256(TP.build_prompt(spec(t), "v5").encode()).hexdigest()
            ok = [r for r in revs if r["task_id"] == t and r["prompt_sha256"] == sha and "collection_b2" in r["approved_for"]]
            self.assertEqual(len(ok), 1, t)
            self.assertIn("NOT independent", ok[0]["limitations"])


@unittest.skipUnless(HAVE_SRC and PKG.exists(), "b2 sources or packages not present")
class PackageTest(unittest.TestCase):
    def test_packages_rebuild_identically(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for t in B2:
            TP.build(SPECS / f"{t}.json", tmp, version="v5")
            for f in sorted(tmp.glob(f"{t}_*")):
                self.assertEqual(f.read_bytes(), (PKG / f.name).read_bytes(), f.name)
            g = json.loads((PKG / f"{t}_gate.json").read_text())
            self.assertEqual(g["checker_version"], FE.CHECKER_V3, t)

    def test_ascon_identical_to_its_validated_package(self):
        r1 = REPO / "external_sources" / "task_packages" / "v5_collection_r1"
        if not (r1 / "ot_ascon_sbox_gate.json").exists():
            self.skipTest("v5_collection_r1 not present here (e.g. a fresh NSCC checkout)")
        for f in sorted(PKG.glob("ot_ascon_sbox_*")):
            self.assertEqual(f.read_bytes(), (r1 / f.name).read_bytes(), f.name)


@unittest.skipUnless(HAVE_TOOLS and HAVE_SRC and PKG.exists(), "Icarus/Yosys or b2 packages not present")
class RealToolValidationTest(unittest.TestCase):
    def test_validate_all(self):
        from verilog_eval_demo import package_validation as PV
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for t in B2:
            with self.subTest(t):
                TP.build(SPECS / f"{t}.json", tmp / "pkg", version="v5")
                rep = PV.validate(SPECS / f"{t}.json", tmp / "pkg", tmp / f"val_{t}")
                self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))


if __name__ == "__main__":
    unittest.main()
