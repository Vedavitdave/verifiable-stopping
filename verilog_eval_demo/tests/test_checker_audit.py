"""Checker feasibility audit runner (checker_audit.py).

No EDA tools needed: verdict classification, input pinning against the committed
records, the summary's counting rules (unknowns kept apart, every disagreement
named, counterexample-directed checks never counted as random evidence), and the
runner's refusals. The audit itself is `checker_audit.py --run-id ...`.
"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import checker_audit as CA          # noqa: E402
import diff_sim as DS               # noqa: E402
import formal_equivalence as FE     # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]


def sim(verdict, n=4, seed=1, mode="random", vs=None, reason=None, mism=None):
    return {"verdict": verdict, "reason": reason, "vectors": n, "seed": seed, "mode": mode,
            "mismatched_samples": mism, "vs_formal": vs,
            "timing_s": {"total": 0.2, "compile": 0.05, "run": 0.05, "selfcheck": 0.1}}


def record(pair, formal, sims, expected=None, exhaustive=None, directed=None):
    expected = expected or formal
    return {"pair_id": pair, "candidate": {"sha256": pair}, "expected": expected,
            "formal": {"result": formal, "reason": "solver_timeout" if formal == FE.UNKNOWN else None,
                       "elapsed_s": 0.1},
            "formal_matches_expected": formal == expected, "random_sims": sims,
            "exhaustive_sim": exhaustive, "cex_directed_sim": directed}


class ClassifyTest(unittest.TestCase):
    def test_full_table(self):
        C = CA.classify
        self.assertEqual(C(DS.SIM_PASS, FE.EQUIVALENT), CA.AGREE_EQUAL)
        self.assertEqual(C(DS.SIM_FAIL, FE.COUNTEREXAMPLE), CA.AGREE_DIFFER)
        self.assertEqual(C(DS.SIM_PASS, FE.COUNTEREXAMPLE), CA.SIM_MISS)
        self.assertEqual(C(DS.SIM_FAIL, FE.EQUIVALENT), CA.SIM_FALSE_ALARM)
        self.assertEqual(C(DS.SIM_COMPILE_ERROR, FE.EQUIVALENT), CA.OTHER)

    def test_unknown_never_becomes_agreement_or_failure(self):
        for s in DS.VERDICTS:
            self.assertEqual(CA.classify(s, FE.UNKNOWN), CA.UNRESOLVED_FORMAL)
        for f in (FE.EQUIVALENT, FE.COUNTEREXAMPLE):
            self.assertEqual(CA.classify(DS.SIM_UNKNOWN, f), CA.UNRESOLVED_SIM)


class LoadPairsTest(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        for name, text in (("ref.v", "module gray2bin; endmodule\n"), ("a.v", "A\n"), ("b.v", "B\n")):
            (self.root / name).write_text(text)
        sha = {n: FE.sha256(self.root / n) for n in ("ref.v", "a.v", "b.v")}
        ref = {"path": "ref.v", "sha256": sha["ref.v"]}
        formal = [{"run": 1, "module": "gray2bin", "top": "gray2bin", "control": "negative",
                   "reference": ref, "candidate": {"path": "a.v", "sha256": sha["a.v"], "kind": "x"},
                   "expected": FE.COUNTEREXAMPLE},
                  {"run": 2, "module": "gray2bin", "top": "gray2bin", "control": "negative",
                   "reference": ref, "candidate": {"path": "a.v", "sha256": sha["a.v"]},
                   "expected": FE.COUNTEREXAMPLE}]
        muts = [{"mutation_id": "M1", "module": "gray2bin", "top": "gray2bin", "decision": "ACCEPTED",
                 "golden": {"path": "ref.v", "sha256_pinned": sha["ref.v"]},
                 "candidate": {"path": "a.v", "sha256": sha["a.v"]}},
                {"mutation_id": "M2", "module": "gray2bin", "top": "gray2bin", "decision": "REJECTED",
                 "golden": {"path": "ref.v", "sha256_pinned": sha["ref.v"]},
                 "candidate": {"path": "b.v", "sha256": sha["b.v"]}}]
        self.fr, self.mr = self.root / "f.jsonl", self.root / "m.jsonl"
        self.fr.write_text("".join(json.dumps(r) + "\n" for r in formal))
        self.mr.write_text("".join(json.dumps(r) + "\n" for r in muts))

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_run1_controls_and_accepted_mutants_only_with_duplicates_marked(self):
        pairs = CA.load_pairs(self.fr, self.mr, self.root)
        self.assertEqual([p["pair_id"] for p in pairs], ["gray2bin:negative", "gray2bin:M1"])
        self.assertIsNone(pairs[0]["same_bytes_as"])
        self.assertEqual(pairs[1]["same_bytes_as"], "gray2bin:negative")
        self.assertEqual(pairs[1]["expected"], FE.COUNTEREXAMPLE)

    def test_changed_file_is_refused(self):
        (self.root / "a.v").write_text("changed\n")
        with self.assertRaises(CA.InputError):
            CA.load_pairs(self.fr, self.mr, self.root)

    @unittest.skipUnless((REPO / "external_sources" / "mutation_poc" / "candidates").is_dir(),
                         "gitignored pilot files not present")
    def test_real_records_give_ten_pairs_eight_distinct(self):
        pairs = CA.load_pairs()
        self.assertEqual(len(pairs), 10)
        self.assertEqual(len({p["candidate"]["sha256"] for p in pairs}), 8)
        self.assertEqual(sum(p["expected"] == FE.COUNTEREXAMPLE for p in pairs), 6)


class SummarizeTest(unittest.TestCase):
    def test_counts_disagreements_and_unknowns_separately(self):
        recs = [
            record("eq", FE.EQUIVALENT, [sim(DS.SIM_PASS, vs=CA.AGREE_EQUAL)],
                   exhaustive=sim(DS.SIM_PASS, n=16, seed=None, mode="exhaustive", vs=CA.AGREE_EQUAL)),
            record("bug", FE.COUNTEREXAMPLE, [sim(DS.SIM_PASS, vs=CA.SIM_MISS),
                                              sim(DS.SIM_UNKNOWN, seed=2, vs=CA.UNRESOLVED_SIM,
                                                  reason="sim_timeout")],
                   directed=sim(DS.SIM_FAIL, n=1, seed=None, mode="cex_directed")),
            record("unk", FE.UNKNOWN, [sim(DS.SIM_FAIL, vs=CA.UNRESOLVED_FORMAL)], expected=FE.COUNTEREXAMPLE),
        ]
        s = CA.summarize(recs, budgets=(4,))
        self.assertEqual(s["random_by_budget"]["4"], {"checks": 4, CA.AGREE_EQUAL: 1, CA.SIM_MISS: 1,
                                                      CA.UNRESOLVED_SIM: 1, CA.UNRESOLVED_FORMAL: 1})
        kinds = {(d["pair_id"], d.get("kind", d["check"])) for d in s["disagreements"]}
        self.assertIn(("bug", CA.SIM_MISS), kinds)
        self.assertIn(("unk", "formal"), kinds)                      # formal != expected is named
        unresolved = {(u["pair_id"], u["reason"]) for u in s["unresolved"]}
        self.assertEqual(unresolved, {("bug", "sim_timeout"), ("unk", "solver_timeout")})
        self.assertEqual(s["cex_directed"], {DS.SIM_FAIL: 1})          # not in random counts
        self.assertEqual(s["formal"], {FE.EQUIVALENT: 1, FE.COUNTEREXAMPLE: 1, FE.UNKNOWN: 1})

    def test_unreproduced_counterexample_is_a_named_disagreement(self):
        recs = [record("bug", FE.COUNTEREXAMPLE, [], directed=sim(DS.SIM_PASS, n=1, seed=None,
                                                                    mode="cex_directed"))]
        s = CA.summarize(recs, budgets=())
        self.assertEqual(s["disagreements"][0]["kind"], "formal_counterexample_not_reproduced_by_diffsim")


class MainRefusalTest(unittest.TestCase):
    def test_refuses_without_tools(self):
        with patch.object(CA.shutil, "which", return_value=None):
            self.assertEqual(CA.main(["--run-id", "never-created"]), 2)
        self.assertFalse((CA.RESULTS_ROOT / "never-created").exists())

    def test_refuses_existing_run_id(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        try:
            (tmp / "taken").mkdir()
            with patch.object(CA.shutil, "which", return_value="/usr/bin/fake"), \
                    patch.object(CA, "RESULTS_ROOT", tmp), patch.object(CA, "WORK_ROOT", tmp / "w"):
                self.assertEqual(CA.main(["--run-id", "taken"]), 2)
            self.assertEqual(list((tmp / "taken").iterdir()), [])
        finally:
            shutil.rmtree(tmp)

    def test_declared_interfaces_match_shipped_widths(self):
        self.assertEqual(CA.INTERFACES["mux4to1"].input_bits, 19)
        self.assertEqual(CA.INTERFACES["gray2bin"].input_bits, 4)
        self.assertTrue(all(i.combinational for i in CA.INTERFACES.values()))


if __name__ == "__main__":
    unittest.main()
