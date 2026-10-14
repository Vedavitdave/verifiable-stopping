"""Restricted-language pilot contract (rtl_language/v1) and formal_gate/v2 (D-90).

- scanner: token-level, comments/strings/escaped identifiers respected, keywords vs identifiers,
  system names, delays vs parameter lists; never edits the candidate;
- the gate inside the REAL loop (Icarus/Yosys/model replaced by fakes): a violation consumes an
  attempt, gets the factual notice, is not simulated or proved, is never success or progress,
  and is never treated as a functional failure or a disagreement; unexplained tool errors stay
  unresolved; formal_gate/v1 runs (package v2) are unchanged;
- adapter: v1 and v2 records, language features, censoring and labels;
- packager v3 and pilot_batch_a2 (lock, pending reviews, language probe check, scripted batch).
Real-tool layer (skipped without Icarus/Yosys): validate() on all three v3 packages.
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

import formal_gate as FG                  # noqa: E402
import language_contract as LC            # noqa: E402
import package_validation as PV           # noqa: E402
import pilot_batch as PB                  # noqa: E402
import run_ace_loop as loop               # noqa: E402
import stopping_dataset as SD             # noqa: E402
import task_packager as TP                # noqa: E402
from ace import schema                    # noqa: E402
from ace import trajectory as TRAJ        # noqa: E402

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "language_contract"
SPECS = TP.HERE / "task_specs"
TASKS = ("oc26_mux4to1", "oc22_gray2bin", "oc02_bitscan")
HAVE_SOURCES = all((TP.ROOT / TP.load_spec(SPECS / f"{t}.json")["provenance"]["local_file"]).is_file()
                   for t in TASKS)
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
TELEM = {"call_type": "scripted", "input_tokens": 200, "output_tokens": 80, "total_duration_ns": 0,
         "eval_duration_ns": 0, "wall_latency_s": 0.1, "done_reason": "stop"}
REFLECTION = json.dumps({"failure_category": "functional", "observed_problem": "x", "root_cause": "x",
                         "recommended_change": "x", "confidence": 0.5})


def constructs(src):
    return [(v.construct, v.kind, v.line) for v in LC.scan(src)]


# ------------------------------------------------------------------ scanner

class ScannerTest(unittest.TestCase):
    def test_each_prohibited_construct(self):
        for kw in ("break", "continue", "return", "while"):
            self.assertEqual(constructs(f"always @* begin {kw}; end"), [(kw, LC.KIND_FRONTEND, 1)])
        for kw in ("initial", "fork", "join", "join_any", "join_none", "wait", "force", "release"):
            self.assertEqual(constructs(f"x {kw} y"), [(kw, LC.KIND_POLICY, 1)])
        for name in ("$display", "$clog2", "$finish", "$signed"):
            self.assertEqual(constructs(f"assign y = {name}(a);"), [(name, LC.KIND_SYSTEM, 1)])
        self.assertEqual(constructs("always @* #5 y = a;"), [("#", LC.KIND_POLICY, 1)])
        self.assertEqual(constructs("assign #(1) y = a;"), [("#", LC.KIND_POLICY, 1)])
        self.assertEqual(constructs("##2 y = a;"), [("##", LC.KIND_POLICY, 1)])
        self.assertEqual(constructs("and #(1, 2) g (y, a, b);"), [("#", LC.KIND_POLICY, 1)])

    def test_comments_and_strings_are_ignored(self):
        src = ('// break continue $display initial\n'
               '/* while (1) return;\n   #5 fork join */\n'
               'wire w; // $clog2\n'
               'localparam string S = "break \\" $display while #3";\n')
        self.assertEqual(constructs(src), [])

    def test_identifiers_are_not_keywords(self):
        src = ("reg break_count, my_return, whiley, initial_value, a$b, waiting, joined;\n"
               "wire \\break , \\$display , \\initial ;\n")
        self.assertEqual(constructs(src), [])

    def test_parameters_attributes_and_sensitivity(self):
        src = ("module TopModule #(parameter W = 4) (input [W-1:0] a, output [W-1:0] y);\n"
               "  (* keep = 1 *) wire t;\n"
               "  sub #(.W(W)) u (.a(a));\n"
               "  always @(*) y = a;\n"
               "  always @ (*) y = a;\n"
               "  assign z = 16'hbeef + 8'sd3 + 'b1;\n"
               "endmodule\n")
        self.assertEqual(constructs(src), [])

    def test_lines_columns_and_order(self):
        src = "module m;\n  initial $display(1);\n  always @* begin break; end\nendmodule\n"
        got = [(v.construct, v.line, v.col) for v in LC.scan(src)]
        self.assertEqual(got, [("initial", 2, 3), ("$display", 2, 11), ("break", 3, 19)])

    def test_real_pilot_candidates_and_probes(self):
        expected = {"pilot_a_r1/seed0_iter004_break.v": [("break", 13)],
                    "pilot_a_r1/seed1_iter002_break.v": [("break", 11)],
                    "pilot_a_r1/seed2_iter002_break.v": [("break", 10)],
                    "pilot_a_r1/seeds012_iter001_clog2.v": [("$clog2", 5)],
                    "probe/break.v": [("break", 5)], "probe/continue.v": [("continue", 5)],
                    "probe/function_return.v": [("return", 7)], "probe/while_loop.v": [("while", 5)],
                    "probe/initial_block.v": [("initial", 2)], "probe/system_task.v": [("$display", 3)],
                    "bitscan_nobreak_control.v": []}
        for rel, want in expected.items():
            self.assertEqual([(v.construct, v.line) for v in LC.scan((FIX / rel).read_text())], want, rel)
        for name in ("always_comb_logic", "casez", "function_plain", "generate_for",
                     "int_loop_increment", "unique_case"):
            self.assertEqual(LC.scan((FIX / "probe" / f"{name}.v").read_text()), [], name)

    def test_frontend_list_matches_the_frozen_probe(self):
        icarus_only = {k for k, v in LC.EXPECTED_PROBE_VERDICTS.items() if v == "icarus_only"}
        self.assertEqual(icarus_only, {"break", "continue", "function_return", "while_loop"})
        rep = PB.ROOT / "results" / "language_contract"
        for name, sha in LC.PROBE_REPORTS.items():
            p = rep / name
            if p.is_file():
                self.assertEqual(PB.sha256_file(p), sha, name)
                got = {k: v["verdict"] for k, v in json.loads(p.read_text())["constructs"].items()}
                self.assertEqual(got, LC.EXPECTED_PROBE_VERDICTS, name)

    def test_notice_is_factual_and_versioned(self):
        n = LC.notice(LC.scan("always @* begin break; end"))
        self.assertIn("pilot restriction", n)
        self.assertIn("not a finding that the Verilog is invalid", n)
        self.assertIn("line 1: break (frontend unsupported)", n)
        self.assertIn("counts as one attempt", n)
        self.assertNotIn("instead", n.lower())                     # no implementation hint
        self.assertEqual(LC.NOTICE_SHA256, PB.sha256_bytes(LC.NOTICE_TEMPLATE.encode()))

    def test_scan_never_edits(self):
        src = (FIX / "pilot_a_r1" / "seed0_iter004_break.v").read_text()
        before = src
        LC.scan(src)
        self.assertEqual(src, before)
        self.assertEqual(LC.describe()["permitted"],
                         "not prohibited by this contract; no guarantee of tool support")


# ------------------------------------------------------------------ gate in the real loop

def _verify(ok, n):
    out = (f"Hint: Output 'o' has {'no' if ok else 9} mismatches"
           + ("." if ok else ". First mismatch occurred at time 5.")
           + f"\nMismatches: {0 if ok else 9} in {n} samples\n")
    return {"compile_ok": True, "compile_output": "", "compile_latency_s": 0.01, "sim_ran": True,
            "sim_timed_out": False, "sim_output": out, "sim_latency_s": 0.02, "passed": ok,
            "mismatches": 0 if ok else 9, "mismatch_total": n}


def _norm(s):
    return "".join(s.split())


@unittest.skipUnless(HAVE_SOURCES, "pinned OpenCores sources not present")
class GateV2LoopTest(unittest.TestCase):
    TID = "oc02_bitscan"

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.spec = TP.load_spec(SPECS / f"{self.TID}.json")
        self.correct = next(c for c in self.spec["validation_candidates"] if c["expect"] == "correct")["code"]
        self.wrong = next(c for c in self.spec["validation_candidates"] if c["expect"] == "wrong")["code"]
        self.compiled, self.checked = [], []

    def run_task(self, version, script, unknown_for=None):
        pkg = self.tmp / f"pkg_{version}"
        TP.build(SPECS / f"{self.TID}.json", pkg, version=version)
        gens = list(script)
        correct = _norm(self.correct)

        def fake_compile(cand, test, ref, sim):
            text = _norm(pathlib.Path(cand).read_text())
            self.compiled.append(pathlib.Path(cand).name)
            ok = "gate_preflight" in str(cand) or correct in text or (unknown_for and unknown_for in text)
            return _verify(bool(ok), 512)

        def fake_check(ref, cand, top, ov, outdir, solver, wall, expected_parameters=None):
            text = _norm(pathlib.Path(cand).read_text())
            self.checked.append(str(outdir))
            if "preflight" in str(outdir):
                res, reason, err = "EQUIVALENT", None, None
            elif unknown_for and unknown_for in text:
                res, reason, err = FG.FE.UNKNOWN, "tool_error", "elaboration of candidate failed: ERROR: Can't resolve task name `\\foo'."
            else:
                res = "EQUIVALENT" if correct in text else "COUNTEREXAMPLE"
                reason, err = None, None
            return {"result": res, "reason": reason, "error": err, "elapsed_s": 0.05,
                    "counterexample": {"inputs": {}} if res == "COUNTEREXAMPLE" else None,
                    "replay": {"confirmed": True} if res == "COUNTEREXAMPLE" else None, "tool": {}}

        from ace import termination as T
        from ace.coordinator import Coordinator, LadderPolicy
        gate = FG.FormalGate(FG.TaskGateSpec.load(pkg / f"{self.TID}_gate.json", pkg / f"{self.TID}_ref.sv"),
                             checker=fake_check)
        with patch("ace.actions.ask_model", side_effect=lambda *a, **k: (gens.pop(0), dict(TELEM))), \
             patch("run_escalation_loop.ask_model", side_effect=lambda *a, **k: (gens.pop(0), dict(TELEM))), \
             patch("ace.reflector.ask_model", side_effect=lambda *a, **k: (REFLECTION, dict(TELEM))), \
             patch.object(loop, "compile_and_simulate", side_effect=fake_compile):
            loop.run_problem(self.TID, run_dir=self.tmp / f"run_{version}", run_id="r", seed=0,
                             temperature=0.0, problems_dir=pkg, success_gate=gate,
                             coordinator_factory=lambda ctx: Coordinator(
                                 ctx, termination=T.FixedBudget(20), action_policy=LadderPolicy(), hard_cap=20))
        traj = self.tmp / f"run_{version}" / self.TID / "trajectory.jsonl"
        return traj, TRAJ.iterations(traj), TRAJ.terminal(traj)

    def adapt(self, traj):
        task = {"task_id": self.TID, "project_id": "priority_encoder", "source": "OpenCores",
                "formal_available_at_evaluation": True}
        contract = {"policy_id": "p", "checker_contract_id": "c", "cap": 20, "success_definition": SD.SUCCESS_GATED}
        return SD.adapt_trajectory(traj, task, {}, contract, "seed_0")

    def test_language_violation_consumes_an_attempt_and_is_not_progress(self):
        real = (FIX / "pilot_a_r1" / "seed0_iter004_break.v").read_text()
        traj, recs, term = self.run_task("v3", [real, self.wrong, self.correct])
        self.assertEqual([r["formal_gate"]["decision"] for r in recs],
                         [FG.LANGUAGE_REJECT, FG.CONTINUE_FAIL, FG.ACCEPT])
        r1 = recs[0]
        # never rewritten, never simulated, never proved
        self.assertEqual((traj.parent / r1["candidate_path"].split("/", 1)[1]).read_text(), real)
        self.assertEqual(r1["candidate_hash"], PB.sha256_bytes(real.encode()))
        self.assertNotIn("iter_001.v", self.compiled)
        self.assertFalse(any("iter_001_formal" in c for c in self.checked))
        self.assertEqual((r1["compile_ok"], r1["sim_ran"], r1["pass"], r1["sim_pass"]), (False, False, False, False))
        g = r1["formal_gate"]
        self.assertIsNone(g["formal"])
        self.assertIsNone(g["icarus_metric"])
        self.assertFalse(g["notice_applied"])                          # the FORMAL notice was not shown
        self.assertEqual([(v["construct"], v["line"]) for v in g["language"]["violations"]], [("break", 13)])
        self.assertEqual(r1["verifier_output_bounded"], g["language"]["notice_text"])
        self.assertTrue(r1["verifier_output_bounded"].startswith("LANGUAGE CHECK (pilot restriction)"))
        # not progress
        ctx = r1["context_after"]
        self.assertEqual((ctx["improvement_from_best"], ctx["no_improvement_streak"],
                          ctx["best_candidate_path"]), ("LANGUAGE_REJECT", 1, None))
        self.assertEqual(ctx["primary_failure_signature"], "language_reject")
        # records follow formal_gate/v2
        self.assertEqual({r["formal_gate"]["contract"] for r in recs} | {term["formal_gate"]["contract"]},
                         {FG.GATE_CONTRACT_V2})
        for r in recs:
            self.assertEqual(set(r["formal_gate"]), schema.GATE_ITERATION_REQUIRED_V2)
        self.assertEqual(set(g["language"]), schema.GATE_LANGUAGE_REQUIRED)
        self.assertIsNone(recs[1]["formal_gate"]["language"])
        self.assertEqual(set(term["formal_gate"]), schema.GATE_TERMINAL_REQUIRED_V2)
        self.assertEqual(term["formal_gate"]["decisions"],
                         {FG.LANGUAGE_REJECT: 1, FG.CONTINUE_FAIL: 1, FG.ACCEPT: 1})
        self.assertEqual(schema.check(term, schema.TERMINAL_REQUIRED, schema.TERMINAL_OPTIONAL), (set(), set()))
        # adapter: an ordinary decision state, labelled only by the later proven success
        out = self.adapt(traj)
        rows, s = out["rows"], out["summary"]
        self.assertEqual([r["label"] for r in rows], [1, 1])
        f1 = rows[0]["features"]
        self.assertEqual((f1["language_reject_last"], f1["language_rejects_so_far"],
                          f1["compile_failures_so_far"], f1["formal_reject_last"]), (1, 1, 0, 0))
        self.assertEqual(rows[1]["features"]["language_reject_last"], 0)
        self.assertEqual((s["gate_contract"], s["language_rejects"]), (FG.GATE_CONTRACT_V2, 1))
        self.assertEqual(s["formal_audit"]["disagreements"], [])
        self.assertEqual(s["formal_audit"]["counts"].get(SD.FORMAL_NOT_RUN_LANGUAGE), 1)

    def test_language_reject_at_the_cap_is_not_a_proven_failure_label(self):
        bad = [self.correct.replace("endmodule", f"  initial begin end // {k}\n  wire u{k};\nendmodule")
               for k in range(25)]
        traj, recs, term = self.run_task("v3", bad)
        self.assertEqual(len(recs), 20)
        self.assertTrue(all(r["formal_gate"]["decision"] == FG.LANGUAGE_REJECT for r in recs))
        self.assertEqual(self.compiled, ["reference_as_candidate.v"])          # only the preflight
        out = self.adapt(traj)
        self.assertEqual(out["summary"]["terminal_class"], "cap")
        self.assertEqual(out["summary"]["formal_audit"]["disagreements"], [])
        self.assertEqual(out["summary"]["language_rejects"], 20)
        # labels come from the run outcome (no proven success within the cap), never from a
        # checker verdict on these candidates; no counterexample is recorded for any of them
        self.assertTrue(all(r["label"] == 0 for r in out["rows"]))
        self.assertTrue(all(r["formal_gate"]["formal"] is None for r in recs))

    def test_unexplained_tool_error_stays_unresolved(self):
        odd = self.correct.replace("endmodule", "  wire foo_marker;\nendmodule")
        traj, recs, term = self.run_task("v3", [odd], unknown_for="foo_marker")
        self.assertEqual([r["formal_gate"]["decision"] for r in recs], [FG.HALT_UNRESOLVED])
        self.assertIsNone(recs[0]["formal_gate"]["language"])
        self.assertEqual(term["termination_reason"], FG.TERMINATION_UNRESOLVED)
        self.assertTrue(all(r["label"] is None for r in self.adapt(traj)["rows"]))

    def test_v1_gate_is_unchanged_for_package_v2(self):
        real = (FIX / "pilot_a_r1" / "seed0_iter004_break.v").read_text()
        traj, recs, term = self.run_task("v2", [real, self.correct])
        self.assertIn("iter_001.v", self.compiled)                     # v1: simulated as before
        self.assertEqual({r["formal_gate"]["contract"] for r in recs}, {FG.GATE_CONTRACT_VERSION})
        for r in recs:
            self.assertEqual(set(r["formal_gate"]), schema.GATE_ITERATION_REQUIRED)
        self.assertEqual(set(term["formal_gate"]), schema.GATE_TERMINAL_REQUIRED)
        f = self.adapt(traj)["rows"][0]["features"]
        self.assertIsNone(f["language_reject_last"])
        self.assertIsNone(f["language_rejects_so_far"])

    def test_cli_refuses_mixed_language_contracts(self):
        d = self.tmp / "mixed"
        TP.build(SPECS / "oc02_bitscan.json", d, version="v3")
        TP.build(SPECS / "oc22_gray2bin.json", d, version="v2")
        rc = loop.main(["--problems", "oc02_bitscan", "oc22_gray2bin", "--problems-dir", str(d),
                        "--success-gate", "formal", "--out-root", str(self.tmp / "o"), "--run-id", "x",
                        "--dry-run"])
        self.assertEqual(rc, 2)
        rc = loop.main(["--problems", "oc02_bitscan", "--problems-dir", str(d), "--success-gate", "formal",
                        "--out-root", str(self.tmp / "o"), "--run-id", "x", "--dry-run"])
        self.assertEqual(rc, 0)


# ------------------------------------------------------------------ packager v3

@unittest.skipUnless(HAVE_SOURCES, "pinned OpenCores sources not present")
class PackagerV3Test(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_v3_is_v2_plus_the_restriction_and_v2_is_unchanged(self):
        for tid in TASKS:
            m2 = TP.build(SPECS / f"{tid}.json", self.tmp / "v2")
            m3 = TP.build(SPECS / f"{tid}.json", self.tmp / "v3", version="v3")
            p2 = (self.tmp / "v2" / f"{tid}_prompt.txt").read_text()
            p3 = (self.tmp / "v3" / f"{tid}_prompt.txt").read_text()
            self.assertEqual(p3, p2.replace(TP.PROMPT_HEAD, TP.PROMPT_HEAD + LC.PROMPT_RESTRICTION + "\n", 1))
            self.assertEqual((m2["package_version"], m3["package_version"]), ("v2", "v3"))
            self.assertNotIn("language_contract", m2)
            self.assertNotIn("language_contract", m2["gate"])
            self.assertEqual(m3["gate"]["language_contract"], LC.CONTRACT_VERSION)
            self.assertEqual(m3["success_contract"]["gate_contract"], FG.GATE_CONTRACT_V2)
            installed = TP.package_root("v2") / f"{tid}_package.json"
            if installed.is_file():                                     # pilot_batch_a's packages
                self.assertEqual((self.tmp / "v2" / f"{tid}_package.json").read_bytes(), installed.read_bytes())

    def test_correct_validation_candidates_are_permitted(self):
        for tid in TASKS:
            spec = TP.load_spec(SPECS / f"{tid}.json")
            for c in spec["validation_candidates"]:
                if c["expect"] == "correct":
                    self.assertEqual(LC.scan(c["code"]), [], tid)


@unittest.skipUnless(HAVE_SOURCES and HAVE_TOOLS, "Icarus/Yosys not installed here; run on the laptop")
class PackagerV3RealToolTest(unittest.TestCase):
    def test_validate_all_v3_packages(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for tid in TASKS:
            with self.subTest(tid):
                TP.build(SPECS / f"{tid}.json", tmp / "pkg", version="v3")
                rep = PV.validate(SPECS / f"{tid}.json", tmp / "pkg", tmp / f"validate_{tid}")
                self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))
                s = rep["checks"]["scripted_gated_run"]
                self.assertEqual(s["language_reject_step"], "exercised")


# ------------------------------------------------------------------ pilot_batch_a2

@unittest.skipUnless(HAVE_SOURCES and all((TP.package_root("v3") / f"{t}_package.json").is_file() for t in TASKS),
                     "v3 packages not built here")
class BatchA2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addCleanup(PB.use, "pilot_batch_a")
        PB.use("pilot_batch_a2")

    def test_config_lock_and_bundle(self):
        c = PB.CFG
        self.assertEqual((c.package_version, c.gate_contract, c.language_contract),
                         ("v3", FG.GATE_CONTRACT_V2, LC.CONTRACT_VERSION))
        self.assertIn("formal-gate-v2+rtl_language-v1", c.policy["policy_id"])
        lock = PB.make_lock()
        self.assertEqual(lock["batch"], "pilot_batch_a2")
        self.assertEqual(lock["package_version"], "v3")
        self.assertTrue(all(t["language_contract"] == LC.CONTRACT_VERSION for t in lock["tasks"].values()))
        if c.lock_path.is_file():
            self.assertEqual(PB.load_lock(), lock)
        with self.assertRaises(PB.BatchError):
            PB.load_lock(PB.BATCHES["pilot_batch_a"].lock_path)           # batch A's lock is not A2's
        self.assertEqual(PB.sha256_bytes(PB.bundle_bytes(PB.input_files())), lock["bundle"]["sha256"])
        a_lock = json.loads(PB.BATCHES["pilot_batch_a"].lock_path.read_text())
        self.assertNotEqual({t["prompt_sha256"] for t in a_lock["tasks"].values()},
                            {t["prompt_sha256"] for t in lock["tasks"].values()})

    def test_reviews_bind_to_the_exact_v3_prompts(self):
        lock = PB.make_lock()
        self.assertEqual(PB.check_reviews(lock), {t: ["ai_technical_review"] for t in TASKS})
        revs = json.loads(PB.REVIEWS_PATH.read_text())["reviews"]
        a2 = [r for r in revs if "pilot_batch_a2" in r["approved_for"]]
        self.assertEqual(len(a2), 3)
        self.assertTrue(all(r["reviewer"] == "Codex (AI model)" and
                            "NOT independent human certification" in r["status_note"] for r in a2))
        self.assertEqual({r["prompt_sha256"] for r in a2}, {t["prompt_sha256"] for t in lock["tasks"].values()})
        bad = json.loads(json.dumps(lock))
        bad["tasks"]["oc02_bitscan"]["prompt_sha256"] = "0" * 64
        with self.assertRaisesRegex(PB.BatchError, "no approving review"):
            PB.check_reviews(bad)
        # batch A's v2 approvals do not carry over to A2's v3 prompts, nor the reverse
        a_lock = json.loads(PB.BATCHES["pilot_batch_a"].lock_path.read_text())
        self.assertFalse({r["prompt_sha256"] for r in a2} & {t["prompt_sha256"] for t in a_lock["tasks"].values()})

    def test_language_probe_check(self):
        good = {"constructs": {k: {"verdict": v} for k, v in LC.EXPECTED_PROBE_VERDICTS.items()}}
        self.assertTrue(PB.check_language_probe(lambda: good)["verdicts_match"])
        bad = json.loads(json.dumps(good))
        bad["constructs"]["break"]["verdict"] = "both"
        with self.assertRaisesRegex(PB.BatchError, "differs from the frozen contract"):
            PB.check_language_probe(lambda: bad)

    def test_preflight_and_one_scripted_seed(self):
        import test_pilot_batch as TPB
        lock = PB.make_lock()
        lock_path = self.tmp / "lock.json"
        lock_path.write_text(PB._dump(lock))
        reviews = self.tmp / "reviews.json"
        reviews.write_text(json.dumps({"reviews": [
            {"task_id": t, "prompt_sha256": v["prompt_sha256"], "verdict": "approved",
             "approved_for": ["pilot_batch_a2"], "kind": "test_fixture"} for t, v in lock["tasks"].items()]}))
        good = {"constructs": {k: {"verdict": v} for k, v in LC.EXPECTED_PROBE_VERDICTS.items()}}
        batch = self.tmp / "b"
        pre = PB.preflight(batch, lock_path=lock_path, reviews_path=reviews, allow_dirty=True,
                           expected_commit="a" * 40, expect_digest="sha256:abc",
                           env_probe=lambda: TPB.GOOD_ENV, validate_fn=TPB._ok_validate,
                           code_check=lambda: {"ok": True}, probe_fn=lambda: good)
        self.assertTrue(pre["passed"], pre["problems"])
        self.assertEqual((pre["batch"], pre["gate_contract"]), ("pilot_batch_a2", FG.GATE_CONTRACT_V2))
        argv = PB.run_argv(batch, 0)
        self.assertEqual(argv[argv.index("--problems-dir") + 1], str(TP.package_root("v3")))
        PB.use("pilot_batch_a")
        with self.assertRaisesRegex(PB.BatchError, "preflight was for pilot_batch_a2"):
            PB.run_seed(batch, 0, expected_commit="a" * 40, code_check=lambda: None)

    def test_scripted_batch_report_counts_language_rejects(self):
        """Three seeds x three tasks through run_seed (real loop, fake tools): every run starts
        with a language violation and then submits the correct design."""
        import test_pilot_batch as TPB
        lock = PB.make_lock()
        lock_path = self.tmp / "lock.json"
        lock_path.write_text(PB._dump(lock))
        reviews = self.tmp / "reviews.json"
        reviews.write_text(json.dumps({"reviews": [
            {"task_id": t, "prompt_sha256": v["prompt_sha256"], "verdict": "approved",
             "approved_for": ["pilot_batch_a2"], "kind": "test_fixture"} for t, v in lock["tasks"].items()]}))
        good = {"constructs": {k: {"verdict": v} for k, v in LC.EXPECTED_PROBE_VERDICTS.items()}}
        batch = self.tmp / "results" / "pilot-a2-r0"
        pre = PB.preflight(batch, lock_path=lock_path, reviews_path=reviews, allow_dirty=True,
                           expected_commit="a" * 40, expect_digest="sha256:abc",
                           env_probe=lambda: TPB.GOOD_ENV, validate_fn=TPB._ok_validate,
                           code_check=lambda: {"ok": True}, probe_fn=lambda: good)
        self.assertTrue(pre["passed"], pre["problems"])
        specs = {t: TP.load_spec(SPECS / f"{t}.json") for t in TASKS}
        correct = {t: next(c for c in s["validation_candidates"] if c["expect"] == "correct")["code"]
                   for t, s in specs.items()}
        bad = {t: c.replace("endmodule", "  always @* $display(\"x\");\nendmodule", 1) for t, c in correct.items()}
        port = {"oc26_mux4to1": " - input  i0 (4 bits)", "oc22_gray2bin": " - input  gray (4 bits)",
                "oc02_bitscan": " - input  in (16 bits)"}
        queues = {}
        norm_correct = {t: _norm(c) for t, c in correct.items()}

        def fake_gen(prompt, temperature, **kw):
            tid = next(t for t, pp in port.items() if pp in prompt)
            return queues[tid].pop(0), dict(TELEM)

        def is_correct(text):
            return any(c in text for c in norm_correct.values())

        def fake_compile(cand, test, ref, sim):
            ok = "gate_preflight" in str(cand) or is_correct(_norm(pathlib.Path(cand).read_text()))
            return _verify(bool(ok), 16 if "gray2bin" in str(test) else 512)

        def fake_check(ref, cand, top, ov, outdir, solver, wall, expected_parameters=None):
            ok = "preflight" in str(outdir) or is_correct(_norm(pathlib.Path(cand).read_text()))
            return {"result": "EQUIVALENT" if ok else "COUNTEREXAMPLE", "reason": None, "error": None,
                    "elapsed_s": 0.05, "counterexample": None if ok else {"inputs": {}},
                    "replay": None if ok else {"confirmed": True}, "tool": {}}

        real_gate = FG.FormalGate
        patches = [patch("ace.actions.ask_model", side_effect=fake_gen),
                   patch("run_escalation_loop.ask_model", side_effect=fake_gen),
                   patch("ace.reflector.ask_model", side_effect=lambda *a, **k: (REFLECTION, dict(TELEM))),
                   patch.object(loop, "compile_and_simulate", side_effect=fake_compile),
                   patch.object(FG, "FormalGate", lambda spec: real_gate(spec, checker=fake_check))]
        for pt in patches:
            pt.start()
        try:
            for seed in PB.SEEDS:
                for t in TASKS:
                    queues[t] = [bad[t], correct[t]]
                self.assertEqual(PB.run_seed(batch, seed, expected_commit="a" * 40, code_check=lambda: None), 0)
        finally:
            for pt in patches:
                pt.stop()
        rep = PB.report(batch, lock_path=lock_path)
        self.assertTrue(rep["pipeline_ok"], json.dumps({k: rep[k] for k in
                        ("config_problems", "identity_problems", "errors", "missing_runs", "adapter")}, indent=1))
        self.assertEqual(rep["totals"]["status"]["solved"], 9)
        self.assertEqual((rep["totals"]["language_rejections"], rep["totals"]["runs_with_language_rejection"]), (9, 9))
        self.assertEqual(rep["totals"]["formal_rejections"], 0)
        self.assertTrue(all(o["language_constructs"] == ["$display"] and o["compile_failures"] == 0
                            for o in rep["runs"].values()))
        self.assertEqual(rep["adapter"]["disagreement_counts"], {})
        self.assertEqual(rep["adapter"]["label_counts"], {"0": 0, "1": 9})
        md = (batch / "report" / "report.md").read_text()
        self.assertIn("language rejections (pilot restriction, not functional failures)", md)


if __name__ == "__main__":
    unittest.main()
