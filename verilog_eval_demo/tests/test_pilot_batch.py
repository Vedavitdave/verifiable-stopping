"""Pilot batch A driver (pilot_batch.py): lock, transfer bundle, reviews, environment checks,
preflight, and a complete scripted nine-run batch through the REAL loop, report and dataset
adapter. Model, Icarus and Yosys are replaced by deterministic fakes; nothing is fitted.
"""
import io
import json
import subprocess
import pathlib
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import formal_gate as FG                  # noqa: E402
import package_validation as PV           # noqa: E402
import pilot_batch as PB                  # noqa: E402
import task_packager as TP                # noqa: E402

HAVE_PACKAGES = all((PB.PACKAGE_DIR / f"{t}_package.json").is_file() for t in PB.TASKS) and all(
    (TP.ROOT / TP.load_spec(PB.HERE / "task_specs" / f"{t}.json")["provenance"]["local_file"]).is_file()
    for t in PB.TASKS)
GOOD_ENV = ({"python": "3.11.15", "iverilog": "Icarus Verilog version 13.0 (stable)", "vvp": "x",
             "yosys": "Yosys 0.69+ (git sha1 9f09efcdb)"},
            {"ollama": "0.33.1", "model": PB.MODEL, "model_present": True, "model_digest": "sha256:abc",
             "model_details": {}},
            {"model": PB.MODEL, "num_predict": 2048, "ollama_url": "http://localhost:11434/api/generate"})
TELEM = {"call_type": "scripted", "input_tokens": 300, "output_tokens": 120, "total_duration_ns": 0,
         "eval_duration_ns": 0, "wall_latency_s": 0.5, "done_reason": "stop"}
COMMIT = "a" * 40
REFLECTION = json.dumps({"failure_category": "functional", "observed_problem": "x", "root_cause": "x",
                         "recommended_change": "x", "confidence": 0.5})


def _ok_validate(spec_path, pkg_dir, work):
    return {"summary": {"all_checks_passed": True}}


@unittest.skipUnless(HAVE_PACKAGES, "v2 packages or pinned sources not present")
class LockAndTransferTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.lock = PB.make_lock()
        self.lock_path = self.tmp / "lock.json"
        self.lock_path.write_text(PB._dump(self.lock))

    def test_lock_covers_every_input(self):
        self.assertEqual(len(self.lock["inputs"]), 3 * 5 + 3)       # 5 package files + 1 source per task
        self.assertEqual(self.lock["package_version"], "v2")
        for tid, t in self.lock["tasks"].items():
            self.assertEqual(t["prompt_sha256"], t["files"][f"{tid}_prompt.txt"])
        self.assertEqual(PB.make_lock(), self.lock)                 # deterministic

    def test_bundle_is_deterministic_and_round_trips(self):
        b1, b2 = PB.bundle_bytes(PB.input_files()), PB.bundle_bytes(PB.input_files())
        self.assertEqual(b1, b2)
        self.assertEqual(PB.sha256_bytes(b1), self.lock["bundle"]["sha256"])
        bpath = self.tmp / "bundle.tar"
        bpath.write_bytes(b1)
        dest = self.tmp / "nscc_checkout"
        out = PB.unbundle(bpath, self.lock_path, dest)
        self.assertEqual(out["files_checked"], 18)
        self.assertEqual(PB.unbundle(bpath, self.lock_path, dest)["files_checked"], 18)   # idempotent
        victim = dest / next(iter(self.lock["inputs"]))
        victim.write_text("changed on NSCC\n")
        with self.assertRaises(PB.BatchError):
            PB.unbundle(bpath, self.lock_path, dest)                # never overwrites a differing file

    def test_tampered_bundle_refused(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            info = tarfile.TarInfo("../evil.txt")
            info.size = 3
            tar.addfile(info, io.BytesIO(b"bad"))
        bpath = self.tmp / "bad.tar"
        bpath.write_bytes(buf.getvalue())
        with self.assertRaises(PB.BatchError):
            PB.unbundle(bpath, self.lock_path, self.tmp / "x")

    def test_inputs_and_rebuild_checks(self):
        self.assertEqual(PB.check_inputs(self.lock)["files_checked"], 18)
        self.assertEqual(set(PB.check_rebuild(self.lock, self.tmp / "rb").values()), {"identical"})
        bad = json.loads(json.dumps(self.lock))
        first = next(iter(bad["inputs"]))
        bad["inputs"][first] = "0" * 64
        with self.assertRaises(PB.BatchError):
            PB.check_inputs(bad)

    def test_reviews_bind_to_exact_prompt_bytes(self):
        kinds = PB.check_reviews(self.lock)
        self.assertEqual(set(kinds), set(PB.TASKS))
        self.assertTrue(all(k == ["ai_technical_review"] for k in kinds.values()))
        revs = json.loads(PB.REVIEWS_PATH.read_text())
        self.assertTrue(all("NOT independent human certification" in r["status_note"]
                            for r in revs["reviews"] if r["approved_for"]))
        bad = json.loads(json.dumps(self.lock))
        bad["tasks"]["oc02_bitscan"]["prompt_sha256"] = "f" * 64
        with self.assertRaises(PB.BatchError):
            PB.check_reviews(bad)

    def test_tracked_lock_matches_the_packages(self):
        if not PB.LOCK_PATH.is_file():
            self.skipTest("lock not written yet")
        self.assertEqual(PB.load_lock(), self.lock)


class EnvironmentCheckTest(unittest.TestCase):
    def test_good_environment(self):
        self.assertEqual(PB.check_environment(*GOOD_ENV), [])
        self.assertEqual(PB.check_environment(*GOOD_ENV, expect_digest="sha256:abc"), [])
        self.assertEqual(PB.check_environment(*GOOD_ENV, expect_digest="abc"), [])   # prefix optional

    def test_each_mismatch_is_reported(self):
        tools, oll, harness = (dict(x) for x in GOOD_ENV)
        tools["yosys"] = "Yosys 0.33"
        tools["iverilog"] = "Icarus Verilog version 12.0"
        oll.update(ollama="0.5.0", model_present=False)
        harness.update(model="other", num_predict=None, ollama_url="http://10.0.0.1:11434/api/generate")
        probs = PB.check_environment(tools, oll, harness, expect_digest="sha256:zzz")
        for word in ("yosys", "iverilog", "ollama", "not installed", "digest", "harness model",
                     "num_predict", "Ollama URL"):
            self.assertTrue(any(word in p for p in probs), (word, probs))

    def test_policy_is_the_agreed_one(self):
        p = PB.POLICY
        self.assertEqual((p["termination"], p["termination_n"], p["hard_cap"], p["temperature"],
                          p["reset_after_no_improvement"], p["success_gate"], p["model"], p["num_predict"]),
                         ("fixed", 20, 20, 0.0, 2, "formal", "qwen2.5-coder:7b", 2048))
        argv = PB.run_argv("/b", 1)
        import run_ace_loop
        a = run_ace_loop.parse_args(argv)
        self.assertEqual((a.termination, a.termination_n, a.hard_cap, a.seed, a.success_gate, a.run_id,
                          a.reset_after_no_improvement, a.no_reason_rung, a.temperature),
                         ("fixed", 20, 20, 1, "formal", "seed_1", 2, False, 0.0))
        self.assertEqual(a.problems, list(PB.TASKS))


# ------------------------------------------------------------------ scripted nine-run batch

def _norm(text):
    return "".join(text.split())


@unittest.skipUnless(HAVE_PACKAGES, "v2 packages or pinned sources not present")
class ScriptedBatchTest(unittest.TestCase):
    """Nine runs through the real loop, gate plumbing, report and adapter, with:
    mux4to1 (all seeds) and bitscan seeds 0, 2: wrong -> off-test wrong (formal reject) -> correct;
    gray2bin seeds 0, 1: wrong -> correct; gray2bin seed 2: Yosys UNKNOWN on an Icarus pass
    (gate halt); bitscan seed 1: twenty distinct wrong candidates (hard cap)."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.lock_path = self.tmp / "lock.json"
        self.lock_path.write_text(PB._dump(PB.make_lock()))
        self.specs = {t: TP.load_spec(PB.HERE / "task_specs" / f"{t}.json") for t in PB.TASKS}
        self.correct = {t: next(c for c in s["validation_candidates"] if c["expect"] == "correct")["code"]
                        for t, s in self.specs.items()}
        self.wrong = {t: next(c for c in s["validation_candidates"] if c["expect"] == "wrong")["code"]
                      for t, s in self.specs.items()}
        self.rare = {t: PV.rare_candidate(s, TP.test_vectors(s)[0])[0]
                     for t, s in self.specs.items() if t != "oc22_gray2bin"}

    def script(self, tid, seed):
        if tid == "oc22_gray2bin":
            return [self.correct[tid]] if seed == 2 else [self.wrong[tid], self.correct[tid]]
        if tid == "oc02_bitscan" and seed == 1:
            base = self.wrong[tid].replace("endmodule", "  wire unused_{k};\nendmodule")
            return [base.format(k=k) for k in range(25)]
        return [self.wrong[tid], self.rare[tid], self.correct[tid]]

    def test_nine_runs_report_and_adapter(self):
        batch = self.tmp / "results" / "pilot-a-r0"
        pre = PB.preflight(batch, lock_path=self.lock_path, allow_dirty=True, expected_commit=COMMIT,
                           expect_digest="sha256:abc", env_probe=lambda: GOOD_ENV,
                           validate_fn=_ok_validate, code_check=lambda: {"ok": True})
        self.assertTrue(pre["passed"], pre["problems"])
        with self.assertRaises(FileExistsError):
            PB.preflight(batch, lock_path=self.lock_path, allow_dirty=True, expected_commit=COMMIT,
                         expect_digest="sha256:abc", env_probe=lambda: GOOD_ENV,
                         validate_fn=_ok_validate, code_check=lambda: {"ok": True})

        port = {"oc26_mux4to1": " - input  i0 (4 bits)", "oc22_gray2bin": " - input  gray (4 bits)",
                "oc02_bitscan": " - input  in (16 bits)"}
        queues, state = {}, {"seed": None}

        def fake_gen(prompt, temperature, **kw):
            tid = next(t for t, p in port.items() if p in prompt)
            return queues[tid].pop(0), dict(TELEM)

        def fake_reflect(prompt, temperature, **kw):
            return REFLECTION, dict(TELEM)

        correct = {t: _norm(c) for t, c in self.correct.items()}

        def is_correct(text):
            return any(c in text for c in correct.values())

        def fake_compile(cand, test, ref, sim):
            text = _norm(pathlib.Path(cand).read_text())
            ok = "gate_preflight" in str(cand) or is_correct(text) or "TopModule__base" in text
            n = 16 if "gray2bin" in str(test) else 512
            out = (f"Hint: Output 'o' has {'no' if ok else 9} mismatches"
                   + ("." if ok else ". First mismatch occurred at time 5.")
                   + f"\nMismatches: {0 if ok else 9} in {n} samples\n")
            return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.01, "sim_ran": True,
                    "sim_timed_out": False, "sim_output": out, "sim_latency_s": 0.02, "passed": ok,
                    "mismatches": 0 if ok else 9, "mismatch_total": n}

        def fake_check(ref, cand, top, overrides, outdir, solver, wall, expected_parameters=None):
            text = _norm(pathlib.Path(cand).read_text())
            if "preflight" in str(outdir):
                res = "EQUIVALENT"
            elif "seed_2" in str(outdir) and "oc22_gray2bin" in str(outdir):
                res = "UNKNOWN"
            else:
                res = "EQUIVALENT" if is_correct(text) else "COUNTEREXAMPLE"
            return {"result": res, "reason": "solver_timeout" if res == "UNKNOWN" else None, "error": None,
                    "elapsed_s": 0.05, "counterexample": {"inputs": {}} if res == "COUNTEREXAMPLE" else None,
                    "replay": {"confirmed": True} if res == "COUNTEREXAMPLE" else None, "tool": {}}

        real_gate = FG.FormalGate
        import run_ace_loop
        patches = [patch("ace.actions.ask_model", side_effect=fake_gen),
                   patch("run_escalation_loop.ask_model", side_effect=fake_gen),
                   patch("ace.reflector.ask_model", side_effect=fake_reflect),
                   patch.object(run_ace_loop, "compile_and_simulate", side_effect=fake_compile),
                   patch.object(FG, "FormalGate", lambda spec: real_gate(spec, checker=fake_check))]
        for p in patches:
            p.start()
        try:
            for seed in PB.SEEDS:
                state["seed"] = seed
                for t in PB.TASKS:
                    queues[t] = self.script(t, seed)
                self.assertEqual(PB.run_seed(batch, seed, expected_commit=COMMIT, code_check=lambda: None), 0)
            with self.assertRaises(PB.BatchError):
                PB.run_seed(batch, 0, expected_commit=COMMIT, code_check=lambda: None)   # never appends
            with self.assertRaises(PB.BatchError):                     # not the commit preflight checked
                PB.run_seed(batch, 1, expected_commit="b" * 40, code_check=lambda: None)
        finally:
            for p in patches:
                p.stop()

        rep = PB.report(batch, lock_path=self.lock_path)
        runs = rep["runs"]
        self.assertEqual(len(runs), 9)
        self.assertEqual(rep["missing_runs"], [])
        self.assertEqual(rep["errors"], [])
        self.assertEqual(rep["config_problems"], [])
        st = rep["totals"]["status"]
        self.assertEqual((st["solved"], st["cap"], st["unresolved"], st["interrupted"]), (7, 1, 1, 0))
        self.assertEqual(rep["totals"]["formal_rejections"], 5)
        self.assertEqual(rep["unresolved_runs"], {"seed_2/oc22_gray2bin": "success_gate_unresolved"})
        self.assertEqual(runs["seed_1/oc02_bitscan"]["candidates"], 20)
        self.assertEqual(runs["seed_0/oc26_mux4to1"]["solved_at"], 3)
        self.assertEqual(runs["seed_0/oc26_mux4to1"]["first_icarus_pass_at"], 2)
        self.assertEqual(runs["seed_0/oc22_gray2bin"]["formal_rejections"], 0)
        self.assertGreater(rep["totals"]["tokens"], 0)
        a = rep["adapter"]
        self.assertTrue(a["ok"], a["problems"])
        self.assertEqual(a["disagreement_counts"].get("icarus_pass_formal_counterexample"), 5)
        self.assertEqual(a["censor_reasons"], {"success_gate_unresolved": 1})   # the halted run's one state
        self.assertGreater(int(a["label_counts"]["0"]), 0)
        self.assertGreater(int(a["label_counts"]["1"]), 0)
        self.assertEqual(rep["identity_problems"], [])
        self.assertTrue(rep["pipeline_ok"])
        for f in ("report.json", "report.md", "adapter_dataset.json"):
            self.assertTrue((batch / "report" / f).is_file())
        with self.assertRaises(FileExistsError):
            PB.report(batch, lock_path=self.lock_path)               # reports are immutable too


class CodePinTest(unittest.TestCase):
    """code_integrity on a throwaway git repository: the reviewed commit, tracked and unmodified
    executed files, and no untracked or ignored code that Python or PBS could pick up."""

    def git(self, *a):
        r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=self.repo,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        (self.repo / "verilog_eval_demo" / "ace").mkdir(parents=True)
        (self.repo / "nscc").mkdir()
        (self.repo / "verilog_eval_demo" / "mod.py").write_text("X = 1\n")
        (self.repo / "verilog_eval_demo" / "ace" / "sub.py").write_text("Y = 2\n")
        (self.repo / "nscc" / "run_pilot_batch_a.pbs").write_text("#!/bin/bash\n")
        (self.repo / ".gitignore").write_text("__pycache__/\n*.log\nlocal_*.py\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "reviewed")
        self.head = self.git("rev-parse", "HEAD")
        self.files = ["verilog_eval_demo/mod.py", "verilog_eval_demo/ace/sub.py"]

    def check(self, commit=None, files=None):
        return PB.code_integrity(commit or self.head, self.repo, self.files if files is None else files)

    def test_reviewed_commit_passes(self):
        (self.repo / "verilog_eval_demo" / "__pycache__").mkdir()
        (self.repo / "verilog_eval_demo" / "__pycache__" / "mod.cpython-311.pyc").write_bytes(b"x")
        (self.repo / "run.log").write_text("not code\n")
        out = self.check()
        self.assertEqual((out["head"], out["files_checked"]), (self.head, 3))   # + the PBS script

    def test_wrong_or_abbreviated_commit_refused(self):
        for bad in ("0" * 40, self.head[:12], "", None):
            with self.assertRaises(PB.BatchError):
                PB.code_integrity(bad, self.repo, self.files)
        (self.repo / "verilog_eval_demo" / "mod.py").write_text("X = 3\n")
        self.git("commit", "-q", "-am", "later, unreviewed")
        with self.assertRaises(PB.BatchError):
            self.check(commit=self.head)                           # HEAD moved past the reviewed commit

    def test_modified_tracked_code_refused(self):
        (self.repo / "verilog_eval_demo" / "ace" / "sub.py").write_text("Y = 99\n")
        with self.assertRaises(PB.BatchError):
            self.check()

    def test_untracked_loaded_module_refused(self):
        (self.repo / "verilog_eval_demo" / "new.py").write_text("Z = 0\n")
        with self.assertRaisesRegex(PB.BatchError, "not tracked"):
            self.check(files=self.files + ["verilog_eval_demo/new.py"])

    def test_untracked_code_that_could_shadow_a_module_refused(self):
        (self.repo / "verilog_eval_demo" / "json.py").write_text("raise SystemExit\n")   # never imported by name here
        with self.assertRaisesRegex(PB.BatchError, "untracked or ignored code"):
            self.check()

    def test_ignored_code_refused(self):
        (self.repo / "verilog_eval_demo" / "local_patch.py").write_text("P = 1\n")         # matched by .gitignore
        with self.assertRaisesRegex(PB.BatchError, "untracked or ignored code"):
            self.check()

    def test_sourceless_bytecode_refused(self):
        (self.repo / "verilog_eval_demo" / "ghost.pyc").write_bytes(b"x")
        with self.assertRaisesRegex(PB.BatchError, "untracked or ignored code"):
            self.check()

    def test_loaded_project_files_include_this_driver(self):
        PB.import_batch_modules()
        files = PB.loaded_project_files()
        for f in ("verilog_eval_demo/pilot_batch.py", "verilog_eval_demo/run_ace_loop.py",
                  "verilog_eval_demo/formal_gate.py", "verilog_eval_demo/ace/context.py"):
            self.assertIn(f, files)


@unittest.skipUnless(HAVE_PACKAGES, "v2 packages or pinned sources not present")
class PreflightRefusalTest(unittest.TestCase):
    """Real repository and real git: a commit that is not HEAD fails the preflight, so no seed
    can run. No tools or model are touched (the probes are fakes)."""

    def test_wrong_commit_and_missing_digest(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        lock_path = tmp / "lock.json"
        lock_path.write_text(PB._dump(PB.make_lock()))
        batch = tmp / "b"
        pre = PB.preflight(batch, lock_path=lock_path, allow_dirty=True, expected_commit="0" * 40,
                           expect_digest=None, env_probe=lambda: GOOD_ENV, validate_fn=_ok_validate)
        self.assertFalse(pre["passed"])
        self.assertTrue(any(p.startswith("code:") and "not the reviewed commit" in p for p in pre["problems"]),
                        pre["problems"])
        self.assertIn("model digest not pinned (pass the reviewed digest)", pre["problems"])
        self.assertNotIn("package_validation", pre["checks"])            # stops before validation
        with self.assertRaisesRegex(PB.BatchError, "preflight did not pass"):
            PB.run_seed(batch, 0, expected_commit="0" * 40)


class PbsScriptTest(unittest.TestCase):
    def test_script_parses_and_pins_the_entry_points(self):
        import subprocess
        pbs = PB.ROOT / "nscc" / "run_pilot_batch_a.pbs"
        if not pbs.is_file():
            self.skipTest("PBS script not present")
        self.assertEqual(subprocess.run(["bash", "-n", str(pbs)]).returncode, 0)
        text = pbs.read_text()
        for needle in ("select=1:ncpus=16:ngpus=1:mem=110gb", "git/2.39.2", "ureca-yosys-069",
                       "pilot_batch.py preflight", "pilot_batch.py run", "pilot_batch.py report",
                       "for SEED in 0 1 2", "unset URECA_MODEL URECA_OLLAMA_URL",
                       'EXPECTED_COMMIT="${EXPECTED_COMMIT:?', 'EXPECT_MODEL_DIGEST="${EXPECT_MODEL_DIGEST:?',
                       '[ "$GIT_HEAD" = "$EXPECTED_COMMIT" ]', '--expected-commit "$EXPECTED_COMMIT"'):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
