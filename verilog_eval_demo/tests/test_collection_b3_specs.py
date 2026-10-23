"""D-105: source audit r3, the nettype_restore/v1 wrapper rule, and the four collection_b3 task
specs and v5 packages. Offline checks here; real-tool package validation runs on the Mac
(skipped without Icarus/Yosys)."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
from verilog_eval_demo import formal_equivalence as FE
from verilog_eval_demo import source_audit as SA

REPO = pathlib.Path(__file__).resolve().parents[2]
SPECS = REPO / "verilog_eval_demo" / "task_specs"
PKG = REPO / "external_sources" / "task_packages" / "v5_collection_b3_r2"
B3 = ("nyuzi_reciprocal_rom", "secworks_sha256_k", "zipcpu_iscachable", "caliptra_axi_addr")
B2 = ("ot_ascon_sbox", "present_sbox", "ot_hamming_enc22", "ot_hamming_dec22", "cvw_clmul", "cvw_comparator16")
B1 = ("oc13_qadd", "cvw_aplusbeq0", "cvw_prioritythermometer", "cv32_popcnt", "cv32_ff_one",
      "ot_onehot_enc", "present_permutation", "axis_priority_encoder", "nyuzi_oh_to_idx")
NETTYPE_NONE = {"secworks_sha256_k", "zipcpu_iscachable"}          # sources that leave `default_nettype none in force
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
HAVE_SRC = all((REPO / TP.load_spec(SPECS / f"{t}.json")["provenance"]["local_file"]).is_file() for t in B3)


def spec(t):
    return TP.load_spec(SPECS / f"{t}.json")


class NettypeRuleTest(unittest.TestCase):
    def test_detection(self):
        f = TP.leaves_nettype_none
        self.assertTrue(f("`default_nettype none\nmodule m; endmodule\n"))
        self.assertFalse(f("module m; endmodule\n"))
        self.assertFalse(f("`default_nettype none\nmodule m; endmodule\n`default_nettype wire\n"))
        self.assertFalse(f("`default_nettype none\nmodule m; endmodule\n`resetall\n"))      # `resetall restores wire
        self.assertTrue(f("`resetall\n`default_nettype none\nmodule m; endmodule\n"))
        self.assertFalse(f("// `default_nettype none\nmodule m; endmodule\n"))            # comments do not count
        self.assertFalse(f('module m; initial $display("`default_nettype none"); endmodule\n'))

    def test_rule_recorded_only_where_it_applies(self):
        for t in B3:
            m = json.loads((PKG / f"{t}_package.json").read_text()) if PKG.exists() else None
            if m is None:
                self.skipTest("b3 packages not present")
            self.assertEqual(m.get("wrapper_rule", {}).get("rule"),
                             "nettype_restore/v1" if t in NETTYPE_NONE else None, t)
            ref = (PKG / f"{t}_ref.sv").read_text()
            self.assertEqual(ref.endswith("`default_nettype wire\n"), t in NETTYPE_NONE, t)


class R3AuditTest(unittest.TestCase):
    def test_summary(self):
        s = json.loads((SA.SPEC_DIR / "r3_offline.json").read_text())["summary"]
        self.assertEqual(s["by_status"], {"eligible_pending_tools": 6, "excluded": 4})
        self.assertEqual(s["projects_over_cap_4"], [])

    def test_earlier_audits_unchanged(self):
        self.assertEqual(hashlib.sha256((SA.SPEC_DIR / "r1_offline.json").read_bytes()).hexdigest()[:12], "46e30e8f3952")

    @unittest.skipUnless(all(SA.pinned_path(SA.load("r3"), c).is_file() for c in SA.load("r3")["candidates"]),
                         "r3 sources not pinned here")
    def test_offline_is_reproducible(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for f in ("r3_candidates.json", "r3_pinned.json"):
            shutil.copy(SA.SPEC_DIR / f, tmp / f)
        with mock.patch.object(SA, "SPEC_DIR", tmp):
            SA.offline("r3")
        self.assertEqual((tmp / "r3_offline.json").read_bytes(), (SA.SPEC_DIR / "r3_offline.json").read_bytes())


class SpecTest(unittest.TestCase):
    def test_selection_rules(self):
        self.assertFalse(set(B3) & (set(B1) | set(B2)))
        projects = {}
        for t in B1 + B2 + B3:
            p = spec(t)["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        self.assertTrue(all(n <= 4 for n in projects.values()), projects)       # cap across b1 + b2 + b3
        new = {spec(t)["provenance"]["project"] for t in B3} - {spec(t)["provenance"]["project"] for t in B1 + B2}
        self.assertEqual(new, {"secworks", "zipcpu", "caliptra-rtl"})

    def test_no_evaluation_benchmark_source(self):
        for t in B3:
            pv = spec(t)["provenance"]
            self.assertEqual(pv["source"], "GitHub", t)
            self.assertNotIn("verilog-eval", pv["project_url"].lower(), t)

    def test_candidates(self):
        for t in B3:
            cs = spec(t)["validation_candidates"]
            self.assertEqual([c["expect"] for c in cs], ["correct", "wrong", "wrong", "wrong"], t)
            for c in cs:
                self.assertEqual(LC.scan(c["code"]), [], (t, c["id"]))
                if c["expect"] == "wrong":
                    self.assertGreater(c["predicted_exposure"]["v5_vectors_distinguishing"], 0, (t, c["id"]))

    def test_parameter_configuration_frozen(self):
        s = spec("zipcpu_iscachable")
        pc = s["parameter_configuration"]
        self.assertEqual(pc["parameters"], s["reference"]["parameters"])
        self.assertIn("before any model run", pc["frozen"])
        for k in ("SDRAM", "BKRAM", "FLASH"):
            base, mask = (int(pc["parameters"][f"{k}_{x}"].split("'h")[1], 16) for x in ("ADDR", "MASK"))
            self.assertNotEqual(base, 0)
            self.assertEqual(base & ~mask & 0xFFFFFFFF, 0, k)            # base aligned to its mask
        self.assertEqual(spec("caliptra_axi_addr")["reference"]["parameters"], {"AW": 32, "DW": 32})
        for t in ("nyuzi_reciprocal_rom", "secworks_sha256_k"):
            self.assertEqual(spec(t)["reference"]["parameters"], {}, t)

    def test_scope_check_recorded(self):
        for t in B3:
            self.assertTrue(spec(t)["description_audit"]["scope_check"], t)

    def test_reviews_bind_to_the_prompts(self):
        revs = json.loads((SPECS / "description_reviews.json").read_text())["reviews"]
        for t in B3:
            sha = hashlib.sha256(TP.build_prompt(spec(t), "v5").encode()).hexdigest()
            ok = [r for r in revs if r["task_id"] == t and r["prompt_sha256"] == sha and "collection_b3" in r["approved_for"]]
            self.assertEqual(len(ok), 1, t)
            self.assertIn("NOT independent", ok[0]["limitations"])


@unittest.skipUnless(HAVE_SRC and PKG.exists(), "b3 sources or packages not present")
class PackageTest(unittest.TestCase):
    def test_packages_rebuild_identically(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for t in B3:
            TP.build(SPECS / f"{t}.json", tmp, version="v5")
            for f in sorted(tmp.glob(f"{t}_*")):
                self.assertEqual(f.read_bytes(), (PKG / f.name).read_bytes(), f.name)
            g = json.loads((PKG / f"{t}_gate.json").read_text())
            self.assertEqual(g["checker_version"], FE.CHECKER_V3, t)


@unittest.skipUnless(HAVE_TOOLS and HAVE_SRC and PKG.exists(), "Icarus/Yosys or b3 packages not present")
class RealToolValidationTest(unittest.TestCase):
    def test_validate_all(self):
        from verilog_eval_demo import package_validation as PV
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for t in B3:
            with self.subTest(t):
                TP.build(SPECS / f"{t}.json", tmp / "pkg", version="v5")
                rep = PV.validate(SPECS / f"{t}.json", tmp / "pkg", tmp / f"val_{t}")
                self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))


if __name__ == "__main__":
    unittest.main()
