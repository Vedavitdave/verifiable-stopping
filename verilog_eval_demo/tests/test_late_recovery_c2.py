"""Wave C stage C2: configs, seeds, locks identical to C1, runner/deploy shape, a scripted C1+C2 rehearsal through the real
loop (fake model and fake tools) with the combined wave report, and every branch of the frozen wave decision rule.
No Icarus, Yosys or model is used."""
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import late_recovery_c as LRC             # noqa: E402
import pilot_batch as PB                  # noqa: E402
import task_packager as TP                # noqa: E402
import test_late_recovery_c1 as C1T       # noqa: E402

SPECS = TP.HERE / "task_specs"
C1S1, C1S3 = PB.BATCHES["late_recovery_c1_s1"], PB.BATCHES["late_recovery_c1_s3"]
S2, S4 = PB.BATCHES["late_recovery_c2_s2"], PB.BATCHES["late_recovery_c2_s4"]
C1_COMMIT = "2cfc364663880d835d832057442e280c18c16531"
C2_SOLVE_AT = {'cvw_clmul': 10, 'jt12_pg_detune': None, 'jt12_pg_inc': None, 'c906_plic_arb4': None, 'ot_hamming_dec22': 2,
               'serv_rf_if': None, 'cvw_comparator16': 15, 'uhd_float_to_fixed': None, 'c906_booth_code33': None,
               'ot_hamming_enc22': 5}


class ConfigTest(unittest.TestCase):
    def test_next_seed_same_tasks_same_everything_else(self):
        self.assertEqual((S2.seeds, S4.seeds), ((2,), (4,)))
        self.assertEqual(S2.tasks, C1S1.tasks)
        self.assertEqual(S4.tasks, C1S3.tasks)
        for c2, c1 in ((S2, C1S1), (S4, C1S3)):
            for attr in ("policy", "package_version", "gate_contract", "language_contract", "checker", "package_dir"):
                self.assertEqual(getattr(c2, attr), getattr(c1, attr), attr)
            self.assertEqual(c2.policy["hard_cap"], 20)
            self.assertEqual(c2.pbs_script, "nscc/run_late_recovery_c2.pbs")
        sched = LRC.load_schedule()
        for t, v in sched["tasks"].items():
            self.assertEqual(v["c2_seed"], v["c1_seed"] + 1)
            self.assertIn(t, S2.tasks if v["c2_seed"] == 2 else S4.tasks)

    def test_schedule_check_by_stage(self):
        c1_seeds = {t: v["prior_seeds"] + [v["c1_seed"]] for t, v in LRC.load_schedule()["tasks"].items()}
        out = LRC.check_schedule(found=c1_seeds, stage="c2")              # C1 has run: its seeds are allowed
        self.assertEqual((out["stage_checked"], out["c2_runs"]), ("c2", 10))
        self.assertEqual(sorted((r["task"], r["seed"]) for r in out["c2"]),
                         sorted((t, 2 if t in S2.tasks else 4) for t in C1T.ALL))
        with self.assertRaisesRegex(LRC.WaveCError, r"serv_rf_if: wave-C seed\(s\) \[2\] already recorded"):
            LRC.check_schedule(found={"serv_rf_if": [0, 1, 2]}, stage="c2")
        with self.assertRaisesRegex(LRC.WaveCError, "already recorded"):
            LRC.check_schedule(found=c1_seeds, stage="c1")                 # the C1 check now refuses: C1 ran
        with self.assertRaisesRegex(LRC.WaveCError, "unknown stage"):
            LRC.check_schedule(found={}, stage="c3")

    def test_locks_identical_to_c1(self):
        for c2, c1 in ((S2, C1S1), (S4, C1S3)):
            l2 = json.loads(c2.lock_path.read_text()); l1 = json.loads(c1.lock_path.read_text())
            self.assertEqual(l2["tasks"], l1["tasks"])
            self.assertEqual(l2["inputs"], l1["inputs"])
            self.assertEqual(l2["bundle"]["sha256"], l1["bundle"]["sha256"])
            revs = [r for r in json.loads(PB.REVIEWS_PATH.read_text())["reviews"] if c2.name in r["approved_for"]]
            self.assertEqual({r["task_id"]: r["prompt_sha256"] for r in revs}, {t: l2["tasks"][t]["prompt_sha256"] for t in c2.tasks})


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.c2 = (TP.ROOT / "nscc/run_late_recovery_c2.pbs").read_text()
        self.c1 = (TP.ROOT / "nscc/run_late_recovery_c1.pbs").read_text()
        self.run = (TP.ROOT / "deploy/late_recovery_c2/RUN_NSCC.sh.template").read_text()

    def test_runner_differs_from_c1_only_in_stage(self):
        norm = (self.c2.replace("late_recovery_c2_s2:2 late_recovery_c2_s4:4", "late_recovery_c1_s1:1 late_recovery_c1_s3:3")
                .replace("schedule-check --stage c2", "schedule-check").replace("report --stage c2", "report")
                .replace("late_recovery_c2", "late_recovery_c1").replace("late-recovery-c2", "late-recovery-c1").replace("c2_report", "c1_report"))
        strip = lambda t: [x for x in t.splitlines() if x.strip() and not x.startswith("#") and "echo \"C" not in x and "No further" not in x and "No C2" not in x]   # noqa: E731
        self.assertEqual(strip(norm), strip(self.c1))
        self.assertIn("#PBS -l walltime=03:00:00", self.c2)
        self.assertIsNone(re.search(r"^\s*(job_id=\$\()?qsub\b", self.c2, re.M))

    def test_deploy_from_c1_checkout_with_one_claimed_qsub(self):
        r = self.run
        self.assertIn('SOURCE="$HOME/verifiable-stopping-late-recovery-c1"', r)
        self.assertIn('CHECKOUT="$HOME/verifiable-stopping-late-recovery-c2"', r)
        self.assertIn(f"BASE={C1_COMMIT}", r)
        self.assertEqual(r.count("job_id=$(qsub"), 1)
        self.assertLess(r.index('mkdir "$TRANSFER/submission_claim"'), r.index("job_id=$(qsub"))
        self.assertLess(r.index("schedule-check --stage c2"), r.index("job_id=$(qsub"))
        self.assertIn("BATCH_ID=late-recovery-c2-r1", r)
        self.assertIn("dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364", r)
        self.assertNotIn("c1_s", r)
        mt = (TP.ROOT / "deploy/late_recovery_c2/make_transfer.sh").read_text()
        self.assertIn(f"BASE={C1_COMMIT}", mt)
        self.assertIn("BRANCH=late-recovery-c2-launch", mt)


@unittest.skipUnless(C1T.HAVE_INPUTS, "wave-C packages/sources not present here")
class WaveRehearsalTest(C1T.RehearsalTest):
    """Scripted C1 then C2 through run_seed, then the combined wave report."""
    def test_scripted_wave(self):
        c1_stage = self.stage
        for cfg in (C1T.S1, C1T.S3):
            pre, lock = self._preflight(cfg); self.assertTrue(pre["passed"], pre["problems"])
            self._scripted_run(cfg, cfg.seeds[0], lock)
        self.stage = self.results / "ace" / "late_recovery_c2" / "late-recovery-c2-r0"
        inv = self.tmp / "c2_prior.json"; inv.write_text(json.dumps(LRC.results_inventory(self.results)))
        locks = {}
        for cfg in (S2, S4):                                           # both C2 preflights before any C2 run
            pre, locks[cfg.name] = self._preflight(cfg); self.assertTrue(pre["passed"], pre["problems"])
        with patch.object(C1T, "SOLVE_AT", C2_SOLVE_AT):
            for cfg in (S2, S4):
                self._scripted_run(cfg, cfg.seeds[0], locks[cfg.name])
        c2 = LRC.stage_report(self.stage, stage="c2", inventory_before=inv, results=self.results)
        self.assertTrue(c2["ok"], c2["problems"])
        self.assertEqual({r["task"]: r["first_verified_success_at"] for r in c2["runs"]}, C2_SOLVE_AT)
        self.assertEqual({r["task"]: r["seed"] for r in c2["runs"]}, {t: 2 if t in S2.tasks else 4 for t in C1T.ALL})
        w = LRC.wave_report(c1_stage, self.stage, c2_inventory_before=inv, results=self.results)
        self.assertTrue(w["ok"], w["problems"])
        self.assertEqual(w["runs"], 20)
        self.assertEqual(w["runs_reaching_attempt_9"], 15)
        self.assertEqual(w["late_success_count_denominator_runs_reaching_9"], "6/15")
        self.assertEqual(w["late_success_tasks"], ['cvw_clmul', 'cvw_comparator16', 'jt12_pg_inc', 'ot_hamming_enc22'])
        self.assertEqual(w["tasks_late_in_both_stages"], ['cvw_clmul', 'cvw_comparator16'])
        self.assertEqual(w["decision"], "expand")
        self.assertTrue(w["c2_prior_results"]["unchanged"])
        # a C2 run directory recorded under the wrong seed is caught, and the wave then gives no decision
        bad = self.stage / S2.name / "seed_1" / "cvw_clmul"; bad.mkdir(parents=True)
        shutil.copy(self.stage / S2.name / "seed_2" / "cvw_clmul" / "trajectory.jsonl", bad / "trajectory.jsonl")
        w2 = LRC.wave_report(c1_stage, self.stage, c2_inventory_before=inv, results=self.results)
        self.assertEqual(w2["decision"], "no_decision")


class DecisionRuleTest(unittest.TestCase):
    """Every branch of the frozen wave rule, on synthetic stage reports."""
    def _stage(self, stage, late=(), ok=True, unresolved=()):
        sched = LRC.load_schedule(); runs = []
        for t, v in sched["tasks"].items():
            at = 12 if t in late else None
            runs.append({"task": t, "family": v["family"], "seed": v[f"{stage}_seed"], "status": "solved" if at else ("unresolved" if t in unresolved else "cap"),
                         "candidates": at or (13 if t in unresolved else 20), "first_verified_success_at": at, "reached_attempt_9": True,
                         "late_success": bool(at)})
        return {"runs": runs, "problems": [] if ok else ["x"], "ok": ok, "prior_results": None}

    def _wave(self, c1, c2):
        with patch.object(LRC, "stage_report", side_effect=lambda root, stage, **k: c1 if stage == "c1" else c2):
            return LRC.wave_report("c1", "c2")

    def test_branches(self):
        w = self._wave(self._stage("c1", unresolved=("serv_rf_if",)), self._stage("c2"))
        self.assertEqual((w["decision"], w["late_success_count_denominator_runs_reaching_9"], w["runs_reaching_attempt_9"]), ("end", "0/20", 20))
        self.assertEqual(w["censored_runs"], ["serv_rf_if/seed_1"])
        self.assertEqual(len(w["families_reaching_attempt_9"]), 6)
        self.assertEqual(self._wave(self._stage("c1", late=("cvw_clmul",)), self._stage("c2", late=("cvw_clmul",)))["decision"], "replicate")
        self.assertEqual(self._wave(self._stage("c1", late=("cvw_clmul",)), self._stage("c2", late=("serv_rf_if",)))["decision"], "expand")
        self.assertEqual(self._wave(self._stage("c1", late=("cvw_clmul", "ot_hamming_enc22")), self._stage("c2", ok=False))["decision"], "no_decision")


if __name__ == "__main__":
    unittest.main()
