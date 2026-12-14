"""Wave C stage C1: schedule, seeds, configs, lock, reviews, runner/deploy shape, a scripted 10-run rehearsal through the
real loop (fake model and fake tools) with the combined C1 report, prior-results protection, and the C2 diversity gate.
No Icarus, Yosys or model is used."""
import copy
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import formal_equivalence as FE           # noqa: E402
import formal_gate as FG                  # noqa: E402
import language_contract as LC            # noqa: E402
import late_recovery_c as LRC             # noqa: E402
import pilot_batch as PB                  # noqa: E402
import run_ace_loop as loop               # noqa: E402
import task_packager as TP                # noqa: E402
from ace import trajectory as TRAJ        # noqa: E402
from test_language_gate import TELEM, REFLECTION, _norm, _verify   # noqa: E402

SPECS = TP.HERE / "task_specs"
S1, S3 = PB.BATCHES["late_recovery_c1_s1"], PB.BATCHES["late_recovery_c1_s3"]
SEED1 = ('cvw_clmul', 'jt12_pg_detune', 'jt12_pg_inc', 'c906_plic_arb4', 'ot_hamming_dec22', 'serv_rf_if')
SEED3 = ('cvw_comparator16', 'uhd_float_to_fixed', 'c906_booth_code33', 'ot_hamming_enc22')
ALL = SEED1 + SEED3
HAVE_INPUTS = S1.package_dir.exists() and all(
    (TP.ROOT / TP.load_spec(SPECS / f"{t}.json")["provenance"]["local_file"]).is_file() for t in ALL)
PORT = {t: TP.load_spec(SPECS / f"{t}.json")["description"][:100] for t in ALL}
# Scripted outcomes: attempt of the correct candidate (None = never: runs to the 20-attempt cap).
SOLVE_AT = {'cvw_clmul': 11, 'jt12_pg_detune': None, 'jt12_pg_inc': 9, 'c906_plic_arb4': 8, 'ot_hamming_dec22': 1,
            'serv_rf_if': None, 'cvw_comparator16': 20, 'uhd_float_to_fixed': 3, 'c906_booth_code33': None,
            'ot_hamming_enc22': 12}


class ScheduleTest(unittest.TestCase):
    def test_first_new_seed_per_task(self):
        sched = LRC.load_schedule()
        self.assertEqual((S1.seeds, S3.seeds), ((1,), (3,)))
        self.assertEqual(S1.tasks, SEED1)
        self.assertEqual(S3.tasks, SEED3)
        self.assertEqual(sorted(sched["tasks"]), sorted(ALL))
        for t, v in sched["tasks"].items():
            self.assertEqual(v["prior_seeds"], [0] if t in SEED1 else [0, 1, 2])
            self.assertEqual((v["c1_seed"], v["c2_seed"]), (1, 2) if t in SEED1 else (3, 4))
            self.assertEqual(sorted(int(s) for s in v["prior_runs"]), v["prior_seeds"])

    def test_each_pair_once_and_never_a_prior_seed(self):
        out = LRC.check_schedule(found={}, stage="c1")
        self.assertEqual((out["c1_runs"], out["c2_runs"]), (10, 10))
        pairs = [(r["task"], r["seed"]) for r in out["c1"]]
        self.assertEqual(len(pairs), len(set(pairs)))
        self.assertEqual(sorted(t for t, _ in pairs), sorted(ALL))
        with self.assertRaisesRegex(LRC.WaveCError, r"cvw_clmul: wave-C seed\(s\) \[1\] already recorded"):
            LRC.check_schedule(found={"cvw_clmul": [0, 1]})
        with self.assertRaisesRegex(LRC.WaveCError, "not in the schedule's prior seeds"):
            LRC.check_schedule(found={"serv_rf_if": [0, 7]})
        bad = LRC.load_schedule(); bad["tasks"]["serv_rf_if"]["c1_seed"] = 0
        with self.assertRaises(LRC.WaveCError):
            LRC.check_schedule(bad, found={})

    def test_policy_and_contract_unchanged_from_b7(self):
        b7 = PB.BATCHES["collection_b7"]
        for cfg in (S1, S3):
            self.assertEqual(cfg.policy, b7.policy)
            self.assertEqual(cfg.policy["hard_cap"], 20)
            self.assertEqual(cfg.policy["termination_n"], 20)
            self.assertEqual(cfg.policy["temperature"], 0.0)
            self.assertEqual((cfg.package_version, cfg.gate_contract, cfg.language_contract, cfg.checker),
                             ("v5", "formal_gate/v4", "rtl_language/v1", FE.CHECKER_V3))
            self.assertEqual(cfg.pbs_script, "nscc/run_late_recovery_c1.pbs")
        for c2 in ("late_recovery_c2_s2", "late_recovery_c2_s4"):      # C2, if registered, never uses the C1 runner
            if c2 in PB.BATCHES:
                self.assertEqual(PB.BATCHES[c2].pbs_script, "nscc/run_late_recovery_c2.pbs")

    def test_new_seeds_change_derived_seeds(self):
        from ace.seeds import SeedBook
        for t in ALL:
            used = LRC.load_schedule()["tasks"][t]["prior_seeds"] + [LRC.load_schedule()["tasks"][t]["c1_seed"]]
            for action in ('initial_generation', 'repair_in_place', 'reset_resample', 'reason_then_generate'):
                self.assertEqual(len({SeedBook(s, t).generation(action, 1)[0] for s in used}), len(used))


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.pbs = (TP.ROOT / "nscc/run_late_recovery_c1.pbs").read_text()
        self.run = (TP.ROOT / "deploy/late_recovery_c1/RUN_NSCC.sh.template").read_text()

    def test_both_preflights_before_any_run_and_no_c2(self):
        p = self.pbs
        self.assertLess(p.index("schedule-check"), p.index("--batch \"$SUB\" preflight"))
        self.assertLess(p.index("inventory --out"), p.index("--batch \"$SUB\" preflight"))
        self.assertLess(p.index("--batch \"$SUB\" preflight"), p.index("--batch \"$SUB\" run"))
        self.assertLess(p.index("--batch \"$SUB\" run"), p.index("late_recovery_c.py report"))
        self.assertIn('SUBS="late_recovery_c1_s1:1 late_recovery_c1_s3:3"', p)
        self.assertIn("#PBS -l walltime=03:00:00", p)
        self.assertIn("#PBS -l select=1:ncpus=16:ngpus=1:mem=110gb", p)
        import re
        self.assertIsNone(re.search(r"^\s*(job_id=\$\()?qsub\b", p, re.M))      # the job never submits anything
        for text in (p, self.run):
            self.assertNotIn("late_recovery_c2", text)
            self.assertNotIn("c2_s", text)

    def test_runner_environment_unchanged_from_stage_b(self):
        import subprocess
        b = subprocess.run(["git", "show", "49caac0ce9e8e630dffeac38a46dce09765360f2:nscc/run_late_recovery_b.pbs"],
                           cwd=TP.ROOT, capture_output=True, text=True).stdout
        cut = lambda t: t[t.index("# --- 0. git"):t.index("# --- 2.")]              # noqa: E731
        self.assertEqual(cut(self.pbs), cut(b))

    def test_single_claimed_submission(self):
        r = self.run
        self.assertIn('CHECKOUT="$HOME/verifiable-stopping-late-recovery-c1"', r)
        self.assertIn('SOURCE="$HOME/verifiable-stopping-late-recovery-b"', r)
        self.assertIn("BASE=49caac0ce9e8e630dffeac38a46dce09765360f2", r)
        self.assertEqual(r.count("job_id=$(qsub"), 1)
        self.assertLess(r.index('mkdir "$TRANSFER/submission_claim"'), r.index("job_id=$(qsub"))
        self.assertLess(r.index("schedule-check"), r.index("job_id=$(qsub"))
        self.assertIn("BATCH_ID=late-recovery-c1-r1", r)
        self.assertIn("dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364", r)


@unittest.skipUnless(HAVE_INPUTS, "wave-C packages/sources not present here")
class LockTest(unittest.TestCase):
    def tearDown(self):
        PB.use("pilot_batch_a")

    def test_locks_equal_committed_and_original_collection_entries(self):
        orig = {}
        for b in ("collection_b2", "collection_b4", "collection_b6"):
            orig.update(json.loads((SPECS / f"{b}.lock.json").read_text())["tasks"])
        for cfg in (S1, S3):
            PB.use(cfg.name)
            lock = PB.make_lock()
            self.assertEqual(PB.load_lock(), lock)
            self.assertEqual(PB.sha256_bytes(PB.bundle_bytes(PB.input_files())), lock["bundle"]["sha256"])
            if cfg.bundle_path.exists():
                self.assertEqual(PB.sha256_file(cfg.bundle_path), lock["bundle"]["sha256"])
            for t, v in lock["tasks"].items():
                self.assertEqual({k: v[k] for k in orig[t]}, orig[t], t)
            self.assertEqual({t: ["ai_technical_review"] for t in cfg.tasks}, PB.check_reviews(lock))


@unittest.skipUnless(HAVE_INPUTS, "wave-C packages/sources not present here")
class RehearsalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(PB.use, "pilot_batch_a")
        self.results = self.tmp / "results"
        prior = self.results / "ace" / "collection_b4" / "collection-b4-r1" / "seed_0" / "serv_rf_if"
        prior.mkdir(parents=True)
        (prior / "trajectory.jsonl").write_text('{"record_type": "iteration", "base_seed": 0}\n')
        (self.results / "notes.txt").write_text("earlier result\n")
        self.stage = self.results / "ace" / "late_recovery_c1" / "late-recovery-c1-r0"

    def _preflight(self, cfg):
        import test_pilot_batch as TPB
        PB.use(cfg.name)
        lock_path = self.tmp / f"{cfg.name}.lock.json"
        lock_path.write_text(PB._dump(PB.make_lock()))
        good = {"constructs": {k: {"verdict": v} for k, v in LC.EXPECTED_PROBE_VERDICTS.items()}}
        pre = PB.preflight(self.stage / cfg.name, lock_path=lock_path, allow_dirty=True, expected_commit="a" * 40,
                           expect_digest="sha256:abc", env_probe=lambda: TPB.GOOD_ENV,
                           validate_fn=TPB._ok_validate, code_check=lambda: {"ok": True}, probe_fn=lambda: good)
        return pre, lock_path

    def _scripted_run(self, cfg, seed, lock_path):
        specs = {t: TP.load_spec(SPECS / f"{t}.json") for t in cfg.tasks}
        correct = {t: next(c for c in s["validation_candidates"] if c["expect"] == "correct")["code"] for t, s in specs.items()}
        wrong = {t: next(c for c in s["validation_candidates"] if c["expect"] == "wrong")["code"] for t, s in specs.items()}
        calls = {t: 0 for t in cfg.tasks}
        norm_correct = {_norm(c) for c in correct.values()}

        def fake_gen(prompt, temperature, **kw):
            tid = next(t for t, pp in PORT.items() if pp in prompt)
            if kw.get("call_type") == "l2_reasoning":          # reason-then-generate: the reasoning half
                return "Reasoning: compare against the specification.", dict(TELEM)
            calls[tid] += 1
            if SOLVE_AT[tid] is not None and calls[tid] >= SOLVE_AT[tid]:
                return correct[tid], dict(TELEM)
            # a distinct wrong design per call (distinct normalized content, so never a duplicate)
            return wrong[tid].replace("endmodule", f"  wire unused_{calls[tid]}_w;\nendmodule", 1), dict(TELEM)

        def is_correct(p):
            return any(c in _norm(pathlib.Path(p).read_text()) for c in norm_correct)

        def fake_compile(cand, test, ref, sim):
            return _verify("gate_preflight" in str(cand) or is_correct(cand), 512)

        def fake_check(ref, cand, top, ov, outdir, solver, wall, expected_parameters=None, **kw):
            ok = "preflight" in str(outdir) or is_correct(cand)
            return {"result": "EQUIVALENT" if ok else "COUNTEREXAMPLE", "reason": None, "error": None,
                    "elapsed_s": 0.05, "counterexample": None if ok else {"inputs": {}},
                    "replay": None if ok else {"confirmed": True}, "tool": {},
                    "checker": kw.get("checker"), "structure": {"candidate": {"decisive": []}}}

        real_gate = FG.FormalGate
        patches = [patch("ace.actions.ask_model", side_effect=fake_gen),
                   patch("run_escalation_loop.ask_model", side_effect=fake_gen),
                   patch("ace.reflector.ask_model", side_effect=lambda *a, **k: (REFLECTION, dict(TELEM))),
                   patch.object(loop, "compile_and_simulate", side_effect=fake_compile),
                   patch.object(FG, "FormalGate", lambda spec: real_gate(spec, checker=fake_check))]
        for pt in patches:
            pt.start()
        try:
            PB.use(cfg.name)
            self.assertEqual(PB.run_seed(self.stage / cfg.name, seed, expected_commit="a" * 40, code_check=lambda: None), 0)
            with self.assertRaisesRegex(PB.BatchError, "already exists"):
                PB.run_seed(self.stage / cfg.name, seed, expected_commit="a" * 40, code_check=lambda: None)
        finally:
            for pt in patches:
                pt.stop()
        rep = PB.report(self.stage / cfg.name, lock_path=lock_path)
        self.assertTrue(rep["pipeline_ok"], json.dumps({k: rep[k] for k in
                        ("config_problems", "identity_problems", "errors", "missing_runs", "adapter")}, indent=1))
        return rep

    def test_scripted_c1_and_combined_report(self):
        inv_path = self.tmp / "prior_results_before.json"
        before = LRC.results_inventory(self.results)
        inv_path.write_text(json.dumps(before))
        self.assertEqual(len(before), 2)
        locks = {}
        for cfg in (S1, S3):                                    # both preflights before any run
            pre, locks[cfg.name] = self._preflight(cfg)
            self.assertTrue(pre["passed"], pre["problems"])
            self.assertEqual(pre["seeds"], list(cfg.seeds))
        for cfg in (S1, S3):
            self._scripted_run(cfg, cfg.seeds[0], locks[cfg.name])
        rep = LRC.stage_report(self.stage, inventory_before=inv_path, results=self.results)
        self.assertTrue(rep["ok"], rep["problems"])
        runs = {r["task"]: r for r in rep["runs"]}
        self.assertEqual(len(runs), 10)
        for t, want in SOLVE_AT.items():
            r = runs[t]
            self.assertEqual(r["seed"], 1 if t in SEED1 else 3)
            self.assertEqual(r["first_verified_success_at"], want, t)
            self.assertEqual(r["candidates"], want or 20, t)
            self.assertEqual(r["status"], "solved" if want else "cap", t)
            self.assertEqual(r["late_success"], want is not None and 9 <= want <= 20, t)
            recs = TRAJ.iterations(self.stage / (S1.name if t in SEED1 else S3.name) / f"seed_{r['seed']}" / t / "trajectory.jsonl")
            self.assertTrue(all(x["base_seed"] == r["seed"] for x in recs))
        self.assertEqual(rep["reached_attempt_9"]["runs"], 7)
        self.assertEqual(rep["late_successes"]["tasks"], ['cvw_clmul', 'cvw_comparator16', 'jt12_pg_inc', 'ot_hamming_enc22'])
        self.assertEqual(rep["late_successes"]["families"], ['cvw', 'family:jotego', 'opentitan'])
        self.assertEqual(rep["early_successes"]["tasks"], ['c906_plic_arb4', 'ot_hamming_dec22', 'uhd_float_to_fixed'])
        self.assertEqual(rep["late_success_count_denominator_runs_reaching_9"], "4/7")
        self.assertEqual(rep["totals"]["first_success_by_attempt"]["9"], 1)
        self.assertEqual(rep["totals"]["first_success_by_attempt"]["20"], 1)
        self.assertEqual(rep["totals"]["first_success_by_attempt"]["8"], 1)
        self.assertTrue(rep["prior_results"]["unchanged"])
        LRC.write_report(rep, self.stage / "c1_report")
        with self.assertRaises(FileExistsError):
            LRC.write_report(rep, self.stage / "c1_report")
        # tampering with an earlier result or recording an unscheduled run is caught
        (self.results / "notes.txt").write_text("changed\n")
        extra = self.stage / S1.name / "seed_2" / "cvw_clmul"
        extra.mkdir(parents=True)
        shutil.copy(self.stage / S1.name / "seed_1" / "cvw_clmul" / "trajectory.jsonl", extra / "trajectory.jsonl")
        bad = LRC.stage_report(self.stage, inventory_before=inv_path, results=self.results)
        self.assertFalse(bad["ok"])
        self.assertTrue(any("prior results changed" in p for p in bad["problems"]))
        self.assertTrue(any("unscheduled runs" in p for p in bad["problems"]))

    def test_missing_run_is_reported(self):
        inv_path = self.tmp / "inv.json"; inv_path.write_text(json.dumps(LRC.results_inventory(self.results)))
        rep = LRC.stage_report(self.stage, inventory_before=inv_path, results=self.results)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["totals"]["runs_scheduled"], 10)
        self.assertEqual(rep["totals"]["runs_recorded"], 0)


class GateTest(unittest.TestCase):
    """C2 diversity gate on synthetic histories with real candidate files."""
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def _write(self, run_dir, task, seed, codes):
        from run_escalation_loop import candidate_hash
        d = run_dir / task
        (d / "candidates").mkdir(parents=True)
        lines = []
        for i, c in enumerate(codes, 1):
            (d / "candidates" / f"iter_{i:03d}.v").write_text(c)
            lines.append(json.dumps({"record_type": "iteration", "iteration": i, "base_seed": seed,
                                     "candidate_path": f"{task}/candidates/iter_{i:03d}.v", "candidate_hash": candidate_hash(c)}))
        (d / "trajectory.jsonl").write_text("\n".join(lines) + "\n")

    def test_gate(self):
        sched = LRC.load_schedule()
        stage, prior = self.tmp / "stage", self.tmp / "prior"
        base = [f"module m; wire w{i}; endmodule" for i in range(20)]
        for sub, task, seed in LRC.stage_pairs(sched, "c1"):
            n = 2 if task == "ot_hamming_dec22" else 20                  # one too-short run: not comparable
            new = list(base[:n])
            if task not in ("cvw_clmul", "serv_rf_if"):                   # two tasks repeat every earlier run
                new[1] = "module m; wire changed; endmodule"
            self._write(stage / sub / f"seed_{seed}", task, seed, new)
            for ps, rel in sched["tasks"][task]["prior_runs"].items():
                # comments/whitespace differences alone are NOT divergence
                self._write(prior / rel, task, int(ps), [c.replace("module m;", "module m; // seed " + ps + "\n") for c in base])
        g = LRC.divergence_gate(stage, sched=sched, prior_root=prior)
        self.assertEqual(g["comparable_tasks"], 9)
        self.assertEqual(g["diverging_tasks"], 7)
        self.assertFalse(g["tasks"]["ot_hamming_dec22"]["comparable"])
        self.assertFalse(g["tasks"]["cvw_clmul"]["diverges"])
        self.assertEqual(g["tasks"]["cvw_comparator16"]["vs_prior_seed"]["2"]["differing_shared_attempts"], [2])
        self.assertEqual(g["verdict"], "pass")
        self.assertEqual(LRC.divergence_gate(stage, sched=sched, prior_root=prior, operational_ok=False)["verdict"], "fail")
        # candidate bytes must match the recorded hash
        f = stage / "late_recovery_c1_s1" / "seed_1" / "cvw_clmul" / "candidates" / "iter_001.v"
        f.write_text(f.read_text() + "\n// edited")
        with self.assertRaisesRegex(LRC.WaveCError, "differs from the recorded hash"):
            LRC.divergence_gate(stage, sched=sched, prior_root=prior)

    def test_not_evaluable_with_few_comparable_tasks(self):
        sched = LRC.load_schedule()
        stage, prior = self.tmp / "stage", self.tmp / "prior"
        for sub, task, seed in LRC.stage_pairs(sched, "c1"):
            self._write(stage / sub / f"seed_{seed}", task, seed, ["module a; endmodule", "module b; endmodule"])
            for ps, rel in sched["tasks"][task]["prior_runs"].items():
                self._write(prior / rel, task, int(ps), ["module a; endmodule", "module c; endmodule", "module d; endmodule"])
        self.assertEqual(LRC.divergence_gate(stage, sched=sched, prior_root=prior)["verdict"], "not_evaluable_review_required")


if __name__ == "__main__":
    unittest.main()
