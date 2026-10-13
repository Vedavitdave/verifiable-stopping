"""GBT arm scaffold (gbt_stopping.py): arms, variance audit, refusal of censored or
non-numeric rows. Fitting itself needs scikit-learn, which is not installed; that test
is skipped until a separate install decision.
"""
import importlib.util
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import gbt_stopping as GS                                            # noqa: E402
from test_stopping_dataset import AdapterCase, CAP, manifest, step             # noqa: E402

HAVE_SKLEARN = importlib.util.find_spec("sklearn") is not None


class GbtScaffoldTest(AdapterCase):
    def test_variance_audit_flags_constant_features(self):
        d = self.build("t_v", [step(frac=0.1 * (i % 4)) for i in range(CAP)])
        a = GS.variance_audit(d)
        self.assertTrue(a["sim_mismatch_fraction"]["varies"])
        self.assertFalse(a["formal_unknown_last"]["varies"])       # always 0 here
        self.assertFalse(a["formal_cex_output_bit_fraction"]["varies"])
        self.assertEqual(a["candidate_index"]["of"], CAP - 1)

    def test_main_arms_exclude_formal_and_formal_subset_is_flag_based(self):
        self.assertEqual(GS.MAIN_ARMS, ("history", "history_sim"))
        self.assertTrue(all(not set(GS.ARMS[a]) & set(GS.SD.FORMAL) for a in GS.MAIN_ARMS))
        self.assertTrue(set(GS.ARMS["history"]) < set(GS.ARMS["history_sim"]) < set(GS.ARMS["history_sim_formal"]))
        yes = self.build("t_y", [step() for _ in range(CAP)])
        no = self.build("t_n", [step() for _ in range(CAP)], man=manifest("t_n", formal_ok=False))
        rows = {"rows": yes["rows"] + no["rows"]}
        self.assertEqual(len(GS.labelled(rows)), 2 * (CAP - 1))
        self.assertEqual({r["task_id"] for r in GS.labelled(rows, formal_subset=True)}, {"t_y"})

    def test_censored_rows_never_fitted_and_audit_label_never_used(self):
        d = self.build("t_c", [step() for _ in range(5)], terminal=None)
        self.assertEqual(GS.labelled(d), [])
        d = self.build("t_fp", [step(), step("pass", formal="COUNTEREXAMPLE")], terminal="verifier_pass")
        self.assertEqual([r["label"] for r in GS.labelled(d)], [1])     # simulation label

    def test_non_numeric_feature_refused(self):
        d = self.build("t_n2", [step() for _ in range(CAP)])
        d["rows"][0]["features"]["current_rung"] = "two"
        with self.assertRaises(ValueError):
            GS.labelled(d)

    @unittest.skipUnless(HAVE_SKLEARN, "scikit-learn not installed (installing it is a separate decision)")
    def test_evaluate_runs_on_three_projects(self):
        rows = []
        for p in ("p1", "p2", "p3"):
            for k in range(4):
                rows += [dict(r, project_id=p, task_id=f"{p}{k}") for r in
                         self.build(f"{p}_{k}", [step(frac=0.3)] + ([step("pass")] if k % 2 else
                                    [step() for _ in range(CAP - 1)]),
                                    terminal="verifier_pass" if k % 2 else "hard_safety_cap(20)")["rows"]]
        out = GS.evaluate({"rows": rows})
        self.assertEqual(len(out["main"]["folds"]), 6)
        self.assertEqual(len(out["formal_subset"]["folds"]), 9)


if __name__ == "__main__":
    unittest.main()
