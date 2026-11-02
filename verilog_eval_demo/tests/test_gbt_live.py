"""Opt-in live GBT stopping policy: scripted model + scripted checker through the REAL loop.

Live-versus-replay agreement here means: the same scripted outputs, run (a) live with
--termination gbt and (b) as a fixed-20 full-budget reference, then cut offline with the reviewed
replay adapter at the same cutoff, give the same stop, the same tokens and the same per-state
scores. Both use scripted model/checker outputs -- this is NOT evidence about real generations.
"""
import copy
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))

import run_ace_loop as loop                                   # noqa: E402
import stopping_eval as SE                                    # noqa: E402
from ace import termination as T                              # noqa: E402
from ace import trajectory                                    # noqa: E402
from ace import gbt_live as GL                                # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy         # noqa: E402
from test_ace_loop import (REFLECTION_JSON, distinct_module, verify_compile_fail,  # noqa: E402
                           verify_functional, verify_pass)

REPO = GL.REPO
GEN = {"call_type": "generate", "input_tokens": 1500, "output_tokens": 600, "total_duration_ns": 1,
       "eval_duration_ns": 1, "wall_latency_s": 0.01, "done_reason": "stop"}
REF = {"call_type": "reflect", "input_tokens": 900, "output_tokens": 120, "total_duration_ns": 1,
       "eval_duration_ns": 1, "wall_latency_s": 0.01, "done_reason": "stop"}
CAP = 20

SCRIPTS = {
    "never_solved": lambda: [verify_functional(50 - (i % 5)) for i in range(40)],
    "early_pass": lambda: [verify_functional(40), verify_compile_fail(), verify_pass()],
    "late_pass": lambda: [verify_functional(30)] * 12 + [verify_pass()],
    "mixed_compile": lambda: [verify_compile_fail(), verify_functional(60), verify_compile_fail(),
                              verify_functional(20)] * 6,
    "near_miss": lambda: [verify_functional(5)] + [verify_functional(70)] * 30,
}


class LiveHarness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        prompt = self.root / "P_prompt.txt"
        prompt.write_text("Implement a module named TopModule\n - input a\n - output b\n")
        self.paths = (prompt, self.root / "P_test.sv", self.root / "P_ref.sv")
        self.n = 0

    def run_script(self, verify_seq, termination_factory, gen_seq=None):
        """Real run_problem with scripted model/checker. termination_factory(run_dir) -> policy."""
        vers = list(verify_seq)
        gens = list(gen_seq or [distinct_module(i) for i in range(len(vers) + 30)])

        def fake_gen(prompt, temperature, **kw):
            return (gens.pop(0) if gens else distinct_module(999)), dict(GEN)

        def fake_reflect(prompt, temperature, **kw):
            return REFLECTION_JSON, dict(REF)

        def fake_verify(*a, **kw):
            return vers.pop(0) if vers else verify_functional()

        self.n += 1
        run_dir = self.root / f"run{self.n}"
        policy = termination_factory(run_dir)

        def factory(ctx):
            return Coordinator(ctx, termination=policy, action_policy=LadderPolicy(), hard_cap=CAP)

        with patch.object(loop, "problem_paths", return_value=self.paths), \
             patch.object(loop, "compile_and_simulate", side_effect=fake_verify), \
             patch("ace.actions.ask_model", side_effect=fake_gen), \
             patch("run_escalation_loop.ask_model", side_effect=fake_gen), \
             patch("ace.reflector.ask_model", side_effect=fake_reflect):
            loop.run_problem("P", run_dir=run_dir, run_id="rid", seed=0, temperature=0.0,
                             coordinator_factory=factory)
        traj = run_dir / "P" / "trajectory.jsonl"
        log = run_dir / "P" / GL.DECISION_LOG
        rows = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
        return run_dir, traj, rows

    @staticmethod
    def gbt(run_dir, **kw):
        return GL.GbtStopping(trajectory_root=run_dir, **kw)

    @staticmethod
    def full_budget(run_dir):
        return T.build("fixed", n=CAP)


def replay_scores(traj):
    """The reviewed OFFLINE path: replay adapter features + TextPredictor on a full-budget history."""
    A = GL._load_adapter(REPO)
    pred = A.TextPredictor("history", (REPO / GL.PINNED["model"]).parent)
    recs = A.B.TR.iterations(traj); codes = []; out = {}
    for i, r in enumerate(recs):
        codes.append(A.B.code_for(traj, r))
        if r.get("pass"):
            continue
        out[r["iteration"]] = pred.predict(A.features(recs[:i + 1], CAP, codes))
    return out


class LiveVersusReplay(LiveHarness):
    def test_live_equals_replay_of_full_budget_reference(self):
        stopped_somewhere = False
        for name, script in SCRIPTS.items():
            with self.subTest(name):
                _, live_traj, rows = self.run_script(script(), self.gbt)
                _, ref_traj, _ = self.run_script(script(), self.full_budget)
                scores = replay_scores(ref_traj)
                decisions = [r for r in rows if r["kind"] == "decision"]
                # same per-state scores and inputs
                for r in decisions:
                    self.assertEqual(r["probability"], scores[r["iteration"]], (name, r["iteration"]))
                live = SE.load_problem(live_traj)
                cut = SE.replay_problem(SE.load_problem(ref_traj),
                                        SE.Rule("gbt", lambda prefix: scores[prefix[-1].iteration] < GL.PINNED["cutoff"]))
                self.assertEqual((live.solved, len(live.candidates), live.total_tokens),
                                 (cut.solved, cut.stop_iteration, cut.tokens), name)
                # identical ladder, actions, seeds and code up to the live stop
                lr, rr = trajectory.iterations(live_traj), trajectory.iterations(ref_traj)
                for a, b in zip(lr, rr):
                    for k in ("coordinator_action", "current_rung", "generation_seed", "candidate_hash_norm",
                              "generation_temperature", "seed_scheme_version"):
                        self.assertEqual(a.get(k), b.get(k), (name, a["iteration"], k))
                stopped_somewhere |= live.terminal_reason.startswith("gbt_score_below_cutoff")
        self.assertTrue(stopped_somewhere, "no script exercised a GBT stop")

    def test_logged_inputs_use_only_prefix_and_ignore_later_attempts(self):
        _, traj, rows = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        A = GL._load_adapter(REPO)
        recs = A.B.TR.iterations(traj)
        for r in (x for x in rows if x["kind"] == "decision"):
            i = r["iteration"]
            changed = copy.deepcopy(recs)
            for later in changed[i:]:
                later["pass"] = True; later["generation_calls"] = [dict(GEN, input_tokens=10**6)]
            codes = [A.B.code_for(traj, x) for x in changed[:i]]
            self.assertEqual(A.features(changed[:i], CAP, codes), r["features"])

    def test_reflection_tokens_are_charged_before_the_decision(self):
        _, traj, rows = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        recs = trajectory.iterations(traj)
        for r in (x for x in rows if x["kind"] == "decision"):
            rec = recs[r["iteration"] - 1]
            self.assertTrue(rec.get("reflection_call"))
            paid = sum(c["input_tokens"] + c["output_tokens"] for c in rec["generation_calls"] + [rec["reflection_call"]])
            self.assertEqual(r["features"]["last_step_tokens"], paid)


class PassPriorityAndCap(LiveHarness):
    def test_pass_first_never_consults_gbt(self):
        _, traj, rows = self.run_script([verify_pass()], self.gbt)
        self.assertEqual(rows, [])
        self.assertEqual(trajectory.terminal(traj)["termination_reason"], "verifier_pass")

    def test_pass_wins_even_where_gbt_would_have_stopped(self):
        # Find the first live GBT stop on a never-solved script, then make that attempt pass.
        _, traj, rows = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        stop_at = len(trajectory.iterations(traj))
        self.assertTrue(trajectory.terminal(traj)["termination_reason"].startswith("gbt_score_below_cutoff"))
        seq = SCRIPTS["never_solved"]()[:stop_at - 1] + [verify_pass()]
        _, traj2, rows2 = self.run_script(seq, self.gbt)
        self.assertEqual(trajectory.terminal(traj2)["termination_reason"], "verifier_pass")
        self.assertNotIn(stop_at, [r["iteration"] for r in rows2])      # passing candidate never scored

    def test_hard_cap_precedes_gbt(self):
        policy_calls = []
        class Spy(GL.GbtStopping):
            def should_stop(self, ctx):
                policy_calls.append(ctx.iteration); return T.TerminationDecision.go()
        _, traj, _ = self.run_script(SCRIPTS["never_solved"](), lambda d: Spy(trajectory_root=d))
        self.assertEqual(trajectory.terminal(traj)["termination_reason"], f"hard_safety_cap({CAP})")
        self.assertNotIn(CAP, policy_calls)

    def test_reconsult_inside_an_iteration_reuses_the_decision(self):
        # Duplicate generations force the escalation route, which calls decide() mid-iteration.
        gens = [distinct_module(0), distinct_module(0), distinct_module(1), distinct_module(1),
                distinct_module(2)] + [distinct_module(i) for i in range(3, 40)]
        _, traj, rows = self.run_script([verify_functional(50)] * 30, self.gbt, gen_seq=gens)
        kinds = [r["kind"] for r in rows]
        self.assertIn("reconsult_same_state", kinds)
        decided = [r["iteration"] for r in rows if r["kind"] == "decision"]
        self.assertEqual(len(decided), len(set(decided)))          # each state scored once


class MissingInputs(LiveHarness):
    def test_missing_telemetry_and_code_are_missing_not_zero(self):
        run_dir, traj, _ = self.run_script(SCRIPTS["never_solved"](), self.full_budget)
        recs = trajectory.read_records(traj)
        it = [r for r in recs if r.get("record_type") == "iteration"][:3]
        for c in it[1]["generation_calls"]:
            c.pop("done_reason")                       # old-style telemetry
        live_dir = self.root / "missing"; (live_dir / "P").mkdir(parents=True)
        shutil.copytree(run_dir / "P" / "candidates", live_dir / "P" / "candidates")
        (live_dir / it[2]["candidate_path"]).unlink()      # candidate source unavailable
        (live_dir / "P" / "trajectory.jsonl").write_text("".join(json.dumps(r) + "\n" for r in it))
        policy = self.gbt(live_dir)
        ctx = type("C", (), {"problem_id": "P", "iteration": 3, "hard_cap": CAP})()
        d = policy.should_stop(ctx)
        row = [json.loads(l) for l in (live_dir / "P" / GL.DECISION_LOG).read_text().splitlines()][-1]
        self.assertEqual(row["kind"], "decision")
        self.assertIsNone(row["features"]["truncated_generations_so_far"])
        self.assertIsNone(row["features"]["candidate_lines"])
        self.assertIn("candidate_lines", row["inputs_missing"])
        self.assertIsInstance(d.stop, bool)

    def test_future_record_is_refused(self):
        run_dir, traj, _ = self.run_script(SCRIPTS["never_solved"](), self.full_budget)
        policy = self.gbt(run_dir)
        ctx = type("C", (), {"problem_id": "P", "iteration": 3, "hard_cap": CAP})()
        with self.assertRaises(GL.FutureRecordError):
            policy.should_stop(ctx)

    def test_decision_error_continues_by_default_and_raises_on_request(self):
        run_dir, traj, _ = self.run_script(SCRIPTS["never_solved"](), self.full_budget)
        recs = trajectory.read_records(traj)
        it = [r for r in recs if r.get("record_type") == "iteration"][:2]
        it[1]["candidate_hash"] = "0" * 64              # candidate file no longer matches its record
        d2 = self.root / "bad"; (d2 / "P").mkdir(parents=True)
        shutil.copytree(run_dir / "P" / "candidates", d2 / "P" / "candidates")
        (d2 / "P" / "trajectory.jsonl").write_text("".join(json.dumps(r) + "\n" for r in it))
        ctx = type("C", (), {"problem_id": "P", "iteration": 2, "hard_cap": CAP})()
        self.assertFalse(self.gbt(d2).should_stop(ctx).stop)
        row = [json.loads(l) for l in (d2 / "P" / GL.DECISION_LOG).read_text().splitlines()][-1]
        self.assertEqual(row["kind"], "error")
        with self.assertRaises(ValueError):
            self.gbt(d2, on_error="raise").should_stop(ctx)

    def test_wrong_cap_is_refused(self):
        run_dir, _, _ = self.run_script([verify_functional(50)] * 3, self.full_budget)
        ctx = type("C", (), {"problem_id": "P", "iteration": 3, "hard_cap": 6})()
        with self.assertRaises(GL.GbtStoppingError):
            self.gbt(run_dir).should_stop(ctx)


class InvalidArtifacts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.d = pathlib.Path(self.tmp.name)

    def test_tampered_model_refused_before_loading(self):
        bad = self.d / "history.joblib"
        data = bytearray((REPO / GL.PINNED["model"]).read_bytes()); data[-1] ^= 1; bad.write_bytes(bytes(data))
        with patch("joblib.load", side_effect=AssertionError("must not unpickle")):
            with self.assertRaisesRegex(GL.GbtStoppingError, "sha256"):
                GL.GbtStopping(model_path=bad)

    def test_missing_model_refused(self):
        with self.assertRaisesRegex(GL.GbtStoppingError, "missing"):
            GL.GbtStopping(model_path=self.d / "history.joblib")

    def _artifact(self, **changes):
        import joblib
        obj = joblib.load(REPO / GL.PINNED["model"]); obj.update(changes)
        p = self.d / "history.joblib"; joblib.dump(obj, p)
        return p, hashlib.sha256(p.read_bytes()).hexdigest()

    def test_wrong_contract_refused(self):
        p, h = self._artifact(feature_contract="reduced_numeric_inputs/v1")
        with self.assertRaises(GL.GbtStoppingError):
            GL.GbtStopping(model_path=p, expected_sha256=h)

    def test_wrong_feature_order_refused(self):
        import joblib
        names = list(joblib.load(REPO / GL.PINNED["model"])["feature_names"]); names[0], names[1] = names[1], names[0]
        p, h = self._artifact(feature_names=names)
        with self.assertRaises(GL.GbtStoppingError):
            GL.GbtStopping(model_path=p, expected_sha256=h)

    def test_candidate_settings_must_match_pins(self):
        cand = json.loads((REPO / GL.PINNED["candidate_json"]).read_text())
        for key, val in (("cutoff", 0.1), ("model_sha256", "0" * 64), ("features", 23)):
            c = dict(cand, **{key: val}); f = self.d / "candidate.json"; f.write_text(json.dumps(c))
            with self.subTest(key), self.assertRaises(GL.GbtStoppingError):
                GL.GbtStopping(candidate_json=f)

    def test_changed_adapter_code_refused(self):
        pins = json.loads(GL.ADAPTER_PINS_FILE.read_text())
        rel = "work/benchmark_bridge/replay.py"
        fake = self.d / "repo"; (fake / rel).parent.mkdir(parents=True)
        (fake / rel).write_text("# changed\n")
        for other in pins["adapter_files"]:
            if other != rel:
                (fake / other).parent.mkdir(parents=True, exist_ok=True); shutil.copy(REPO / other, fake / other)
        with self.assertRaisesRegex(GL.GbtStoppingError, "changed"):
            GL._load_adapter(fake)


class DefaultUnchanged(unittest.TestCase):
    def test_default_policy_and_existing_policies(self):
        self.assertEqual(loop.parse_args([]).termination, "saturation")
        self.assertIsInstance(T.build("saturation"), T.Saturation)
        self.assertEqual(T.build("fixed", n=20).config(), {"policy": "fixed", "n": 20})
        self.assertNotIn("ace.gbt_live_never", sys.modules)

    def test_cli_guards(self):
        self.assertEqual(loop.main(["--problems", "Prob005_notgate", "--termination", "gbt", "--hard-cap", "10",
                                    "--dry-run"]), 2)
        self.assertEqual(loop.main(["--problems", "Prob005_notgate", "--termination", "gbt",
                                    "--success-gate", "formal", "--dry-run"]), 2)
        with self.assertRaises(ValueError):
            T.build("gbt", n=5)

    def test_dry_run_records_pinned_controller(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = loop.main(["--problems", "Prob005_notgate", "--termination", "gbt", "--dry-run",
                            "--out-root", tempfile.mkdtemp()])
        self.assertEqual(rc, 0)
        self.assertIn(GL.PINNED["model_sha256"], buf.getvalue())


class SmokeCheckScript(LiveHarness):
    """The NSCC smoke checker, exercised on scripted live and reference runs."""
    def _check(self, live_dir, ref_dir=None):
        sys.path.insert(0, str(REPO / "work/live_gbt_controller"))
        import smoke_check
        cfg = {"termination": GL.GbtStopping(trajectory_root=live_dir).config(), "hard_cap": CAP, "problems": ["P"]}
        (live_dir / "config.json").write_text(json.dumps(cfg))
        return smoke_check.check(live_dir, ref_dir, expected_tasks=["P"])

    def test_smoke_check_passes_on_a_clean_live_run(self):
        live_dir, _, _ = self.run_script(SCRIPTS["late_pass"](), self.gbt)
        ref_dir, _, _ = self.run_script(SCRIPTS["late_pass"](), self.full_budget)
        rep = self._check(live_dir, ref_dir)
        self.assertTrue(rep["passed"], rep["issues"])
        self.assertIsNone(rep["problems"]["P"]["reference"]["first_candidate_divergence"])

    def test_smoke_check_rejects_missing_task(self):
        live_dir = self.root / "empty"; live_dir.mkdir()
        self.assertFalse(self._check(live_dir)["passed"])

    def test_smoke_check_rejects_duplicate_decisions(self):
        live_dir, _, _ = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        p = live_dir / "P" / GL.DECISION_LOG
        rows = p.read_text().splitlines()
        p.write_text("\n".join(rows + [rows[0]]) + "\n")
        self.assertFalse(self._check(live_dir)["passed"])

    def test_smoke_check_rejects_tampered_stop_boolean(self):
        live_dir, _, _ = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        p = live_dir / "P" / GL.DECISION_LOG
        rows = [json.loads(x) for x in p.read_text().splitlines()]
        rows[0]["stop"] = not rows[0]["stop"]
        p.write_text("".join(json.dumps(x)+"\n" for x in rows))
        self.assertFalse(self._check(live_dir)["passed"])

    def test_smoke_check_rejects_missing_reference_task(self):
        live_dir, _, _ = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        ref_dir = self.root / "empty_reference"; ref_dir.mkdir()
        self.assertFalse(self._check(live_dir, ref_dir)["passed"])

    def test_smoke_check_flags_a_tampered_decision(self):
        live_dir, _, _ = self.run_script(SCRIPTS["never_solved"](), self.gbt)
        log = live_dir / "P" / GL.DECISION_LOG
        rows = [json.loads(l) for l in log.read_text().splitlines()]
        rows[0]["probability"] += 1e-6
        log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertFalse(self._check(live_dir)["passed"])


if __name__ == "__main__":
    unittest.main()
