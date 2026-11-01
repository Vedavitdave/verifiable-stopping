"""collection_b7 (D-113; same contract as collection_b1-b6): config, lock, reviews, preflight and a scripted 2-run batch through the
real loop with fake tools and a fake model. No Icarus, Yosys or model is used."""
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
import pilot_batch as PB                  # noqa: E402
import run_ace_loop as loop               # noqa: E402
import task_packager as TP                # noqa: E402
from ace import schema                    # noqa: E402
from ace import trajectory as TRAJ        # noqa: E402
from test_language_gate import TELEM, REFLECTION, _norm, _verify   # noqa: E402

SPECS = TP.HERE / "task_specs"
CFG = PB.BATCHES["collection_b7"]
HAVE_INPUTS = CFG.package_dir.exists() and all(
    (TP.ROOT / TP.load_spec(SPECS / f"{t}.json")["provenance"]["local_file"]).is_file() for t in CFG.tasks)
PORT = {'c910_pmp_comp_hit': 'This circuit is the address-matching check for one entry of a memory protection unit. It is purely combinational: the ou', 'jku_alu16_flags': 'This circuit is a 16-bit arithmetic logic unit with a 5-bit status word. It is purely combinational: the outputs depend '}


class ConfigTest(unittest.TestCase):
    def test_config(self):
        self.assertEqual(CFG.tasks, ('c910_pmp_comp_hit', 'jku_alu16_flags'))
        for gone in ("cva5_fp_sticky", "uhd_fixed_to_float", "abr_barrett"):
            self.assertNotIn(gone, CFG.tasks)
        self.assertEqual(CFG.seeds, (0,))
        self.assertEqual(CFG.package_dir.name, "v5_collection_b7_r1")
        b1 = PB.BATCHES["collection_b1"]
        # the same collection contract and policy as collection_b1, so the two pool
        for k in ("package_version", "gate_contract", "language_contract", "checker"):
            self.assertEqual(getattr(CFG, k), getattr(b1, k), k)
        self.assertEqual(CFG.policy, b1.policy)
        self.assertFalse(set(CFG.tasks) & set(b1.tasks))
        projects = {}
        for t in tuple(t for name in ("collection_b1","collection_b2","collection_b3","collection_b4","collection_b5","collection_b6","collection_b7") for t in PB.BATCHES[name].tasks):
            p = TP.load_spec(SPECS / f"{t}.json")["provenance"]["project"]
            projects[p] = projects.get(p, 0) + 1
        self.assertTrue(all(n <= 4 for n in projects.values()), projects)
        self.assertEqual(projects["openc910"], 3)
        self.assertEqual(projects["jku-tt06-16bit-calculator-muehlb"], 1)
        prev = set(t for name in ("collection_b1","collection_b2","collection_b3","collection_b4","collection_b5","collection_b6") for t in PB.BATCHES[name].tasks)
        self.assertFalse(prev & set(CFG.tasks))
        self.assertEqual(PB.BATCHES["collection_b6"].tasks[0], "c910_fadd_close_s0")   # b6 untouched
        for k in ("package_version", "gate_contract", "language_contract", "checker", "policy", "seeds"):
            self.assertEqual(getattr(CFG, k), getattr(PB.BATCHES["collection_b6"], k), k)
        fam = json.loads((SPECS / "source_families.json").read_text())["project_to_family"]
        self.assertEqual(fam["openc910"], "family:thead")
        self.assertEqual(fam["jku-tt06-16bit-calculator-muehlb"], "family:muehlbachler-jku")
        self.assertEqual(PB.BATCHES["collection_b1"].tasks[0], "oc13_qadd")      # b1 untouched
        self.assertEqual(PB.BATCHES["pilot_batch_a"].seeds, (0, 1, 2))

    def test_pbs_script(self):
        t = (TP.ROOT / CFG.pbs_script).read_text()
        self.assertIn("--batch collection_b7", t)
        self.assertNotIn("collection_b1 ", t)
        self.assertIn("for SEED in 0; do", t)
        self.assertNotIn("pilot_batch_a2", t)
        self.assertIn('collection-b7-r[0-9]*', t)
        b1 = (TP.ROOT / PB.BATCHES["collection_b1"].pbs_script).read_text()
        strip = lambda s: [l for l in s.replace("collection_b7", "B").replace("collection-b7", "B")
                           .replace("collection_b1", "B").replace("collection-b1", "B").splitlines()
                           if not l.startswith("#")]
        self.assertEqual(strip(t), strip(b1))          # only comments differ from the b1 runner


@unittest.skipUnless(HAVE_INPUTS, "collection_b7 packages/sources not present here")
class CollectionB7Test(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(PB.use, "pilot_batch_a")
        PB.use("collection_b7")

    def test_lock_matches_the_committed_lock_and_bundle(self):
        lock = PB.make_lock()
        self.assertEqual(PB.load_lock(), lock)
        self.assertTrue(all(t["checker"] == FE.CHECKER_V3 and t["replay_timeout_s"] == 10.0
                            for t in lock["tasks"].values()))
        self.assertEqual(PB.sha256_bytes(PB.bundle_bytes(PB.input_files())), lock["bundle"]["sha256"])
        if CFG.bundle_path.exists():
            self.assertEqual(PB.sha256_file(CFG.bundle_path), lock["bundle"]["sha256"])
        with self.assertRaises(PB.BatchError):
            PB.load_lock(PB.BATCHES["pilot_batch_a2"].lock_path)

    def test_dependency_transfer_and_rebuild(self):
        lock = PB.make_lock()
        self.assertEqual(len(lock["inputs"]), 13)
        self.assertIn("external_sources/source_audit/openc910/b91c90914c19/C910_RTL_FACTORY/gen_rtl/cpu/rtl/cpu_cfig.h", lock["inputs"])
        for tid in CFG.tasks:
            spec = TP.load_spec(SPECS / f"{tid}.json")
            for dep in TP.support_files(spec):
                self.assertEqual(lock["inputs"][dep["local_file"]], dep["sha256"])
        # Reconstruct solely from the transfer's source files and tracked specs.
        target = self.tmp / "transfer_destination"
        PB.unbundle(root=target)
        for tid in CFG.tasks:
            m = TP.build(SPECS / f"{tid}.json", target / "rebuilt", root=target, version="v5")
            self.assertEqual(m["files"], lock["tasks"][tid]["files"])
            self.assertEqual(PB.sha256_file(target / "rebuilt" / f"{tid}_package.json"),
                             lock["tasks"][tid]["manifest_sha256"])

    def test_reviews_bind_to_the_exact_prompts(self):
        lock = PB.make_lock()
        self.assertEqual(PB.check_reviews(lock), {t: ["ai_technical_review"] for t in CFG.tasks})
        revs = [r for r in json.loads(PB.REVIEWS_PATH.read_text())["reviews"] if "collection_b7" in r["approved_for"] and r["task_id"] in CFG.tasks]
        self.assertEqual(len(revs), 2)
        self.assertEqual({r["task_id"]: r["prompt_sha256"] for r in revs},
                         {t: lock["tasks"][t]["prompt_sha256"] for t in CFG.tasks})
        self.assertTrue(all(r["reviewer"] == "Codex (AI model)" for r in revs))
        self.assertTrue(all("NOT independent" in r["limitations"] and r["kind"] == "ai_technical_review" for r in revs))

    def _preflight(self, batch):
        import test_pilot_batch as TPB
        lock = PB.make_lock()
        lock_path = self.tmp / "lock.json"
        lock_path.write_text(PB._dump(lock))
        good = {"constructs": {k: {"verdict": v} for k, v in LC.EXPECTED_PROBE_VERDICTS.items()}}
        pre = PB.preflight(batch, lock_path=lock_path, allow_dirty=True, expected_commit="a" * 40,
                           expect_digest="sha256:abc", env_probe=lambda: TPB.GOOD_ENV,
                           validate_fn=TPB._ok_validate, code_check=lambda: {"ok": True}, probe_fn=lambda: good)
        return pre, lock_path

    def test_preflight_and_argv(self):
        pre, _ = self._preflight(self.tmp / "b")
        self.assertTrue(pre["passed"], pre["problems"])
        self.assertEqual((pre["batch"], pre["gate_contract"], pre["seeds"]), ("collection_b7", FG.GATE_CONTRACT_V4, [0]))
        self.assertIn("language_probe", pre["checks"])
        argv = PB.run_argv(self.tmp / "b", 0)
        self.assertEqual(argv[argv.index("--problems-dir") + 1], str(CFG.package_dir))
        self.assertEqual(argv[1:argv.index("--problems-dir")], list(CFG.tasks))
        with self.assertRaisesRegex(PB.BatchError, "seed 1 is not in"):
            PB.run_seed(self.tmp / "b", 1, expected_commit="a" * 40, code_check=lambda: None)

    def test_scripted_batch(self):
        """Two runs through run_seed: a language violation, then a wrong design (Icarus FAIL,
        counterexample), then the correct design (accept)."""
        batch = self.tmp / "results" / "collection-b7-r0"
        pre, lock_path = self._preflight(batch)
        self.assertTrue(pre["passed"], pre["problems"])
        specs = {t: TP.load_spec(SPECS / f"{t}.json") for t in CFG.tasks}
        correct = {t: next(c for c in s["validation_candidates"] if c["expect"] == "correct")["code"]
                   for t, s in specs.items()}
        wrong = {t: next(c for c in s["validation_candidates"] if c["expect"] == "wrong")["code"]
                 for t, s in specs.items()}
        bad = {t: c.replace("endmodule", "  always @* $display(\"x\");\nendmodule", 1) for t, c in correct.items()}
        queues = {t: [bad[t], wrong[t], correct[t]] for t in CFG.tasks}
        norm_correct = {_norm(c) for c in correct.values()}
        seen_kw = []

        def fake_gen(prompt, temperature, **kw):
            tid = next(t for t, pp in PORT.items() if pp in prompt)
            return queues[tid].pop(0), dict(TELEM)

        def is_correct(p):
            return any(c in _norm(pathlib.Path(p).read_text()) for c in norm_correct)

        def fake_compile(cand, test, ref, sim):
            return _verify("gate_preflight" in str(cand) or is_correct(cand), 512)

        def fake_check(ref, cand, top, ov, outdir, solver, wall, expected_parameters=None, **kw):
            seen_kw.append(kw)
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
            self.assertEqual(PB.run_seed(batch, 0, expected_commit="a" * 40, code_check=lambda: None), 0)
        finally:
            for pt in patches:
                pt.stop()
        self.assertTrue(seen_kw and all(k == {"checker": FE.CHECKER_V3, "replay_timeout_s": 10.0} for k in seen_kw))
        rep = PB.report(batch, lock_path=lock_path)
        self.assertTrue(rep["pipeline_ok"], json.dumps({k: rep[k] for k in
                        ("config_problems", "identity_problems", "errors", "missing_runs", "adapter")}, indent=1))
        t = rep["totals"]
        self.assertEqual((t["runs_expected"], t["runs_recorded"], t["status"]["solved"]), (2, 2, 2))
        self.assertEqual((t["language_rejections"], t["candidates"]), (2, 6))
        self.assertEqual(rep["adapter"]["phase_counts"],
                         {"after_evaluated/label=1": 2, "after_language_reject/label=1": 2})
        self.assertEqual(rep["adapter"]["independent"]["projects"], 2)
        self.assertIn("Seventh collection batch", rep["scope"])
        for tid in CFG.tasks:
            recs = TRAJ.iterations(batch / "seed_0" / tid / "trajectory.jsonl")
            self.assertTrue(all(r["formal_gate"]["contract"] == FG.GATE_CONTRACT_V4 for r in recs))
            self.assertEqual(set(recs[1]["formal_gate"]["formal"]), schema.GATE_FORMAL_REQUIRED_V4)
            term = TRAJ.terminal(batch / "seed_0" / tid / "trajectory.jsonl")
            self.assertEqual(set(term["formal_gate"]), schema.GATE_TERMINAL_REQUIRED_V4)
            self.assertEqual(term["formal_gate"]["checker"], FE.CHECKER_V3)


if __name__ == "__main__":
    unittest.main()
