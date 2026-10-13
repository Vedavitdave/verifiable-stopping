"""Dataset/source identity of trajectory records.

- Default VerilogEval path: records unchanged (golden fixture, test_formal_gate), dataset label
  `verilog-eval-spec-to-rtl`, no task_identity field, no task_identity.json.
- External packaged task (--problems-dir): every context snapshot and the terminal record carry
  `external:<source>/<project>/<task_id>` plus the package manifest hashes; a package that no
  longer matches its manifest is refused before any model call; the adapter refuses a record
  whose identity does not match its manifest task.
"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import default_path_golden as GOLD        # noqa: E402
import package_validation as PV           # noqa: E402
import run_ace_loop as loop               # noqa: E402
import stopping_dataset as SD             # noqa: E402
import task_packager as TP                # noqa: E402
from ace import schema                    # noqa: E402
from ace import trajectory as TRAJ        # noqa: E402

SPECS = TP.HERE / "task_specs"
TID = "oc26_mux4to1"
HAVE_SOURCE = (TP.ROOT / TP.load_spec(SPECS / f"{TID}.json")["provenance"]["local_file"]).is_file()
DEFAULT_DATASET = "verilog-eval-spec-to-rtl"


def _verify(passed, mism=7, n=512):
    out = (f"Hint: Output 'z' has {'no' if passed else mism} mismatches"
           + ("." if passed else ". First mismatch occurred at time 5.")
           + f"\nMismatches: {0 if passed else mism} in {n} samples\n")
    return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.01, "sim_ran": True,
            "sim_timed_out": False, "sim_output": out, "sim_latency_s": 0.02, "passed": passed,
            "mismatches": 0 if passed else mism, "mismatch_total": n}


class DefaultPathIdentityTest(unittest.TestCase):
    def test_default_records_keep_the_verilogeval_label_and_no_identity(self):
        for name, recs in GOLD.all_scenarios().items():
            for r in recs:
                self.assertNotIn("task_identity", r, name)
                for key in ("context_before", "context_after", "context_final"):
                    if key in r:
                        self.assertEqual(r[key]["dataset"], DEFAULT_DATASET, (name, key))

    def test_verilogeval_problem_dir_is_not_external(self):
        self.assertIsNone(loop.external_task_identity("Prob001_zero", loop.PROB_DIR))

    def test_default_run_writes_no_identity_file(self):
        with tempfile.TemporaryDirectory() as d:
            GOLD.run_scenario("pass_first", pathlib.Path(d))
            self.assertFalse((pathlib.Path(d) / "run" / "P" / "task_identity.json").exists())


@unittest.skipUnless(HAVE_SOURCE, "gitignored OpenCores source not present")
class ExternalIdentityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.pkg = self.tmp / "pkg"
        self.manifest = TP.build(SPECS / f"{TID}.json", self.pkg)
        self.spec = TP.load_spec(SPECS / f"{TID}.json")

    def scripted(self):
        correct = "".join(next(c for c in self.spec["validation_candidates"]
                               if c["expect"] == "correct")["code"].split())
        norm = lambda p: "".join(pathlib.Path(p).read_text().split())          # noqa: E731

        def fc(cand, test, ref, sim):
            t = norm(cand)
            return _verify("gate_preflight" in str(cand) or correct in t or "TopModule__base" in t)

        def ck(ref, cand, top, ov, outdir, solver, wall, expected_parameters=None):
            ok = "preflight" in str(outdir) or correct in norm(cand)
            return {"result": "EQUIVALENT" if ok else "COUNTEREXAMPLE", "reason": None, "error": None,
                    "elapsed_s": 0.05, "counterexample": None if ok else {"inputs": {}},
                    "replay": None if ok else {"confirmed": True}, "tool": {}}
        return PV.scripted_gated_run(self.spec, self.pkg, self.tmp / "work", compile_fn=fc, checker=ck)

    def test_records_carry_the_external_identity(self):
        r = self.scripted()
        self.assertTrue(r["ok"], r["expectations"])
        traj = pathlib.Path(r["run_dir"]) / TID / "trajectory.jsonl"
        want = "external:OpenCores/psg16/oc26_mux4to1"
        recs, term = TRAJ.iterations(traj), TRAJ.terminal(traj)
        for rec in recs:
            self.assertEqual(rec["context_before"]["dataset"], want)
            self.assertEqual(rec["context_after"]["dataset"], want)
        self.assertEqual(term["context_final"]["dataset"], want)
        ident = term["task_identity"]
        self.assertEqual(set(ident), schema.TASK_IDENTITY_REQUIRED | schema.TASK_IDENTITY_PACKAGED)
        self.assertEqual(ident["identity_version"], schema.TASK_IDENTITY_VERSION)
        self.assertEqual((ident["dataset"], ident["packaged"], ident["source"], ident["project"]),
                         (want, True, "OpenCores", "psg16"))
        self.assertEqual(ident["manifest_sha256"], TP.sha256_file(self.pkg / f"{TID}_package.json"))
        self.assertEqual(ident["prompt_sha256"], self.manifest["files"][f"{TID}_prompt.txt"])
        missing, unexpected = schema.check(term, schema.TERMINAL_REQUIRED, schema.TERMINAL_OPTIONAL)
        self.assertEqual((missing, unexpected), (set(), set()))
        self.assertEqual(json.loads((traj.parent / "task_identity.json").read_text()), ident)

    def test_tampered_package_refused_before_any_model_call(self):
        (self.pkg / f"{TID}_test.sv").write_text("// changed\n")
        calls = []
        with patch("ace.actions.ask_model", side_effect=lambda *a, **k: calls.append(1)):
            with self.assertRaises(loop.TaskIdentityError):
                loop.run_problem(TID, run_dir=self.tmp / "run", run_id="x", seed=0, temperature=0.0,
                                 coordinator_factory=lambda ctx: None, problems_dir=self.pkg)
        self.assertEqual(calls, [])

    def test_unpackaged_directory_is_labelled_external(self):
        d = self.tmp / "loose"
        d.mkdir()
        ident = loop.external_task_identity("thing", d)
        self.assertEqual((ident["dataset"], ident["packaged"]), ("external:unpackaged/loose/thing", False))

    def test_adapter_checks_identity_against_the_manifest(self):
        r = self.scripted()
        run_dir = pathlib.Path(r["run_dir"])
        task = {"task_id": TID, "project_id": "psg16", "source": "OpenCores",
                "formal_available_at_evaluation": True}
        contract = {"policy_id": "p", "checker_contract_id": "c", "cap": 20,
                    "success_definition": SD.SUCCESS_GATED}
        out = SD.adapt_trajectory(run_dir / TID / "trajectory.jsonl", task, {}, contract, "seed_0")
        self.assertEqual(out["summary"]["dataset"], "external:OpenCores/psg16/oc26_mux4to1")
        with self.assertRaises(SD.AdapterError):
            SD.adapt_trajectory(run_dir / TID / "trajectory.jsonl", dict(task, task_id="oc22_gray2bin"),
                                {}, contract, "seed_0")


if __name__ == "__main__":
    unittest.main()
