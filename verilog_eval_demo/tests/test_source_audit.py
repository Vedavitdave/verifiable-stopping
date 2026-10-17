"""D-95: bounded source audit, the first collection task specs, and fit readiness. Offline."""
import json
import pathlib
import tempfile
import unittest

from verilog_eval_demo import source_audit as SA
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import language_contract as LC
from verilog_eval_demo import fit_readiness as FR

REPO = pathlib.Path(__file__).resolve().parents[2]
SPECS = REPO / "verilog_eval_demo" / "task_specs"
PKG = REPO / "external_sources" / "task_packages" / "v4_collection_r1"
FIRST10 = ("oc13_qadd", "cvw_aplusbeq0", "cvw_prioritythermometer", "cv32_popcnt", "cv32_ff_one",
           "ot_onehot_enc", "ot_ascon_sbox", "present_permutation", "axis_priority_encoder", "nyuzi_oh_to_idx")
PINNED = all(SA.pinned_path(SA.load(), c).exists() for c in SA.load()["candidates"])


class RegistryTest(unittest.TestCase):
    def test_declared_list(self):
        d = SA.load()
        self.assertEqual(len(d["candidates"]), 43)
        self.assertEqual(len({c["id"] for c in d["candidates"]}), 43)
        for c in d["candidates"]:
            if c["repo"]:
                self.assertRegex(d["repos"][c["repo"]]["commit"], r"^[0-9a-f]{40}$")

    def test_logic_lines_and_license(self):
        self.assertEqual(SA.logic_lines("`timescale 1ns/1ps\n// c\nmodule m;\n\n  assign a = b; /* x\n y */\nendmodule\n"), 3)
        self.assertTrue(SA.license_header("// SPDX-License-Identifier: Apache-2.0\nmodule m; endmodule"))
        self.assertEqual(SA.license_header("// Copyright 2020 someone\nmodule m; endmodule"), [])


@unittest.skipUnless(PINNED, "pinned sources not present (run source_audit.py pin)")
class OfflineAuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            cls.res = SA.offline()

    def test_counts_are_honest(self):
        s = self.res["summary"]
        self.assertEqual(s["screened"], 43)
        self.assertEqual(s["by_status"], {"excluded": 14, "eligible_pending_tools": 18,
                                          "parameter_configured": 5, "packager_blocked": 6})
        self.assertEqual((s["eligible_tasks"], s["eligible_projects"]), (18, 11))
        self.assertEqual(s["shortfall"], {"tasks": 22, "projects": 1})
        self.assertEqual(s["projects_over_cap_4"], [])

    def test_no_benchmark_overlap_hit(self):
        for r in self.res["rows"]:
            self.assertEqual(r["overlap"]["normalised_hash_matches"], [], r["id"])
            self.assertLess(r["overlap"]["top_token_similarity"][0][0], SA.SIM_EXCLUDE, r["id"])

    def test_wired_or_reference_is_excluded(self):
        row = next(r for r in self.res["rows"] if r["id"] == "OC-01")
        self.assertEqual(row["status"], "excluded")


class FirstTenSpecsTest(unittest.TestCase):
    def test_specs(self):
        projects = set()
        for t in FIRST10:
            spec = TP.load_spec(SPECS / f"{t}.json")
            projects.add(spec["provenance"]["project"])
            src = REPO / spec["provenance"]["local_file"]
            p1 = next(c for c in spec["validation_candidates"] if c["expect"] == "correct")
            self.assertEqual(LC.scan(p1["code"]), [], t)
            self.assertTrue(p1["code"].startswith("module TopModule("), t)
            w1 = next(c for c in spec["validation_candidates"] if c["expect"] == "wrong")
            self.assertGreater(w1["predicted_exposure"]["v4_vectors_distinguishing"], 0, t)
            if src.exists():
                self.assertTrue(TP.audit_description(spec, src.read_text())["passed"], t)
        self.assertEqual(len(projects), 7)

    @unittest.skipUnless(PKG.exists() and PINNED, "collection packages not built here")
    def test_packages_rebuild_identically(self):
        with tempfile.TemporaryDirectory() as d:
            for t in FIRST10:
                m = TP.build(SPECS / f"{t}.json", d, version="v4")
                for name in m["files"]:
                    self.assertEqual((pathlib.Path(d) / name).read_bytes(), (PKG / name).read_bytes(), name)
                self.assertEqual(TP.verify(PKG, t)["files"], m["files"])


def _row(run, i, label, project, source="GitHub", phase="after_evaluated", group=None, w=1.0):
    return {"run_id": run, "state_index": i, "label": label, "project_id": project, "source": source,
            "task_id": project + "_t", "weight": w, "diagnostics": {"phase": phase, "duplicate_group": group}}


class FitReadinessTest(unittest.TestCase):
    def data(self, rows, contracts=("formal_gate/v3",)):
        return {"schema": "stopping_dataset/v5", "rows": rows, "gate_contracts": list(contracts),
                "contract_pooling": None, "censored_states": 0}

    def ready_rows(self):
        rows = []
        for p in range(6):
            src = "GitHub" if p % 2 else "OpenCores"
            for s in range(2):
                rows.append(_row(f"p{p}/s{s}/pos", 1, 1, f"p{p}", src))
                rows.append(_row(f"p{p}/s{s}/neg", 1, 0, f"p{p}", src))
        return rows

    def test_ready(self):
        r = FR.readiness(self.data(self.ready_rows()))
        self.assertTrue(r["scopes"]["all_states"]["ready"], r["scopes"]["all_states"]["checks"])

    def test_scope_changes_coverage(self):
        rows = self.ready_rows()
        for x in rows:
            x["diagnostics"]["phase"] = "after_language_reject"
        r = FR.readiness(self.data(rows))
        self.assertTrue(r["scopes"]["all_states"]["ready"])
        self.assertFalse(r["scopes"]["after_evaluated"]["ready"])
        self.assertEqual(r["scopes"]["after_evaluated"]["counts"]["labelled_states"], 0)

    def test_one_negative_project_is_not_enough(self):
        rows = [x for x in self.ready_rows() if x["label"] == 1 or x["project_id"] == "p0"]
        r = FR.readiness(self.data(rows))
        self.assertFalse(r["scopes"]["all_states"]["checks"]["R3_both_outcomes"])

    def test_pooled_contracts_refused(self):
        r = FR.readiness(self.data(self.ready_rows(), ("formal_gate/v2", "formal_gate/v3")))
        self.assertFalse(r["scopes"]["all_states"]["checks"]["R1_one_contract"])

    def test_duplicates_share_weight(self):
        rows = [_row("a", 1, 1, "p", group="dup-001"), _row("b", 1, 0, "p", group="dup-001"), _row("c", 1, 1, "p")]
        w = FR.dedupe_weights(rows)
        self.assertEqual((w[("a", 1)], w[("b", 1)], w[("c", 1)]), (0.5, 0.5, 1.0))

    def test_needs_v5(self):
        with self.assertRaises(ValueError):
            FR.readiness({"schema": "stopping_dataset/v4", "rows": []})


if __name__ == "__main__":
    unittest.main()
