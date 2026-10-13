"""Formal success gate in the ACE loop (formal_gate.py + run_ace_loop success_gate=...).

Scripted model, scripted Icarus results and a scripted Yosys checker injected into the
real FormalGate; no EDA tools. Covers every row of the adjudication table, progress
scoring of a formally rejected zero-mismatch candidate, the fixed notice and its
consistency with the Icarus text, preflight refusal, the record contract, and that the
default (ungated) path writes exactly the records it wrote before the change.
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

import default_path_golden as GOLD                    # noqa: E402
import formal_gate as FG                              # noqa: E402
import run_ace_loop as loop                           # noqa: E402
from ace import schema, trajectory                    # noqa: E402
from ace import termination as T                      # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402
from test_ace_loop import (REFLECTION_JSON, TELEM, distinct_module,  # noqa: E402
                           verify_compile_fail, verify_functional, verify_pass, verify_timeout)

REF = "module RefModule(input a, output b);\n  assign b = ~a;\nendmodule\n"


def fe(result, reason=None, confirmed=None):
    """A check_equivalence-shaped result dict."""
    return {"result": result, "reason": reason, "error": None if reason is None else reason,
            "elapsed_s": 0.05,
            "counterexample": {"inputs": {"a": "1"}, "yosys_gold_outputs": {"b": "0"},
                               "yosys_gate_outputs": {"b": "1"}} if result == "COUNTEREXAMPLE" else None,
            "replay": {"confirmed": True if confirmed is None else confirmed} if result == "COUNTEREXAMPLE" else None,
            "tool": {"yosys": "fake", "iverilog": "fake"}}


EQ, CEX = fe("EQUIVALENT"), fe("COUNTEREXAMPLE")


class AdjudicateTest(unittest.TestCase):
    """The table in formal_gate's docstring, row by row."""

    def test_table(self):
        P, F, C, TO = verify_pass(), verify_functional(), verify_compile_fail(), verify_timeout()
        cases = [
            (C, None, FG.NOT_RUN, None),
            (P, EQ, FG.ACCEPT, None),
            (P, CEX, FG.FORMAL_REJECT, None),
            (P, fe("UNKNOWN/TIMEOUT", "solver_timeout"), FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED),
            (P, fe("UNKNOWN/TIMEOUT", "tool_error"), FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED),
            (P, fe("UNKNOWN/TIMEOUT", "scope_violation"), FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED),
            (P, fe("UNKNOWN/TIMEOUT", "interface_mismatch"), FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED),
            (P, fe("COUNTEREXAMPLE", confirmed=False), FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED),
            (F, EQ, FG.HALT_DISAGREEMENT, FG.TERMINATION_DISAGREEMENT),
            (TO, EQ, FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED),
            (F, CEX, FG.CONTINUE_FAIL, None),
            (F, fe("UNKNOWN/TIMEOUT", "wall_timeout"), FG.CONTINUE_FAIL, None),
            (TO, fe("UNKNOWN/TIMEOUT", "solver_timeout"), FG.CONTINUE_FAIL, None),
        ]
        for verify, formal, decision, halt in cases:
            o = FG.adjudicate(verify, formal)
            self.assertEqual((o.decision, o.halt_reason), (decision, halt), (verify, formal))
            self.assertEqual(o.verify_for_loop["passed"], decision == FG.ACCEPT)
            self.assertEqual(o.notice_applied, decision == FG.FORMAL_REJECT)
            self.assertNotIn("formal_gate", verify)                # input never mutated

    def test_contract_violations_raise(self):
        with self.assertRaises(FG.GateError):
            FG.adjudicate(verify_compile_fail(), EQ)               # formal on a non-compiling candidate
        with self.assertRaises(FG.GateError):
            FG.adjudicate(verify_pass(), None)                     # compiled candidate without formal

    def test_notice_must_match_the_icarus_text_shown(self):
        ok = "SIMULATION OUTPUT:\nMismatches: 0 in 100 samples"
        self.assertTrue(FG.feedback_with_notice(ok, verify_pass()).endswith(FG.NOTICE_TEXT))
        for text, v in ((ok.replace("0 in", "3 in"), verify_pass()), ("no summary", verify_pass()),
                        (ok, verify_functional())):
            with self.assertRaises(FG.GateError):
                FG.feedback_with_notice(text, v)
        self.assertIn("reports 0 mismatches on the sampled test vectors", FG.NOTICE_TEXT)
        self.assertEqual(len(FG.NOTICE_SHA256), 64)


class GatedLoopCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (self.root / "P_prompt.txt").write_text("Implement a module named TopModule\n - input a\n - output b\n")
        (self.root / "P_ref.sv").write_text(REF)
        (self.root / "P_test.sv").write_text("// scripted\n")

    def run_gated(self, verify_seq, formal_seq, *, hard_cap=20, preflight_sim=None, preflight_formal=EQ,
                  termination=None):
        vers, forms = list(verify_seq), list(formal_seq)
        self.prompts, self.formal_calls = [], []
        gens = [distinct_module(i) for i in range(len(vers) + 8)]

        def fake_gen(prompt, temperature, **kw):
            self.prompts.append(prompt)
            return gens.pop(0), dict(TELEM)

        def fake_reflect(prompt, temperature, **kw):
            self.prompts.append(prompt)
            return REFLECTION_JSON, dict(TELEM)

        def fake_verify(cand, test, ref, sim):
            if "gate_preflight" in str(cand):
                return preflight_sim or verify_pass()
            return vers.pop(0) if vers else verify_functional()

        def fake_check(ref, cand, top, overrides, outdir, solver, wall, expected_parameters=None):
            self.assertEqual(top, "TopModule")
            self.assertIn("module TopModule", pathlib.Path(ref).read_text())   # renamed reference
            if "preflight" in str(outdir):
                return preflight_formal
            self.formal_calls.append(pathlib.Path(cand).name)
            return forms.pop(0)

        gate = FG.FormalGate(FG.TaskGateSpec(reference_path=self.root / "P_ref.sv"), checker=fake_check)

        def factory(ctx):
            return Coordinator(ctx, termination=termination or T.FixedBudget(20),
                               action_policy=LadderPolicy(), hard_cap=hard_cap)

        self.runs = getattr(self, "runs", 0) + 1
        run_dir = self.run_dir = self.root / f"run{self.runs}"
        with patch.object(loop, "compile_and_simulate", side_effect=fake_verify), \
             patch("ace.actions.ask_model", side_effect=fake_gen), \
             patch("run_escalation_loop.ask_model", side_effect=fake_gen), \
             patch("ace.reflector.ask_model", side_effect=fake_reflect):
            summary = loop.run_problem("P", run_dir=run_dir, run_id="rid", seed=0, temperature=0.0,
                                       coordinator_factory=factory, success_gate=gate,
                                       problems_dir=self.root)
        traj = run_dir / "P" / "trajectory.jsonl"
        return summary, trajectory.iterations(traj), trajectory.terminal(traj)


class GatedLoopTest(GatedLoopCase):
    def test_icarus_pass_and_formal_equivalent_is_success(self):
        s, recs, term = self.run_gated([verify_functional(), verify_pass()], [CEX, EQ])
        self.assertTrue(s["solved"])
        self.assertEqual(term["termination_reason"], "verifier_pass")
        self.assertEqual(recs[-1]["formal_gate"]["decision"], FG.ACCEPT)
        self.assertEqual(term["formal_gate"]["decisions"], {FG.CONTINUE_FAIL: 1, FG.ACCEPT: 1})
        self.assertIsNone(term["formal_gate"]["halt_reason"])

    def test_formal_reject_continues_with_the_fixed_notice(self):
        s, recs, term = self.run_gated([verify_pass(), verify_pass()], [CEX, EQ])
        r1 = recs[0]
        self.assertTrue(s["solved"])
        self.assertEqual(len(recs), 2)
        self.assertEqual((r1["pass"], r1["sim_pass"]), (False, True))
        g = r1["formal_gate"]
        self.assertEqual((g["decision"], g["notice_applied"]), (FG.FORMAL_REJECT, True))
        self.assertEqual((g["notice_policy"], g["notice_sha256"]), (FG.NOTICE_POLICY_VERSION, FG.NOTICE_SHA256))
        self.assertEqual(g["icarus_metric"]["tier_name"], "PASS")              # raw Icarus kept
        self.assertTrue(r1["verifier_output_bounded"].startswith("SIMULATION OUTPUT:"))
        self.assertIn("Mismatches: 0 in 100 samples", r1["verifier_output_bounded"])
        self.assertTrue(r1["verifier_output_bounded"].endswith(FG.NOTICE_TEXT))
        self.assertIn("reflection", r1)                                         # reflected on
        # The notice reaches the reflector and the next repair prompt.
        self.assertTrue(sum(FG.NOTICE_TEXT in p for p in self.prompts) >= 2)
        self.assertNotIn(FG.NOTICE_TEXT, recs[1]["verifier_output_bounded"])

    def test_rejected_zero_mismatch_candidate_is_not_progress(self):
        # 50% -> formal reject -> formal reject -> ...
        _, recs, _ = self.run_gated([verify_functional(50), verify_pass(), verify_pass(), verify_functional(60)],
                                    [CEX, CEX, CEX, CEX], hard_cap=4)
        m = [r["metric"] for r in recs]
        self.assertEqual((m[1]["tier_name"], m[1]["mismatch_frac"], m[1]["frac_comparable"]),
                         ("FUNCTIONAL", None, False))                           # no usable fraction
        after = [r["context_after"] for r in recs]
        self.assertEqual([a["no_improvement_streak"] for a in after[:3]], [0, 1, 2])
        self.assertEqual(after[1]["best_metric"]["mismatch_frac"], 0.5)          # best unchanged
        self.assertEqual(after[1]["improvement_from_best"], "FORMAL_REJECT")
        self.assertEqual(after[1]["primary_failure_signature"], "formal_reject")
        # the reflection from candidate 1 is not confirmed by a formal reject
        self.assertNotIn("confirmed", [l["status"] for l in after[1]["lessons"]])
        # two non-improvements climb the ladder exactly as any non-improvement would
        self.assertEqual(recs[3]["current_rung"], 1)
        self.assertEqual(recs[3]["coordinator_action"], "reset_resample")

    def test_first_candidate_rejected_leaves_best_empty(self):
        _, recs, _ = self.run_gated([verify_pass(), verify_functional(40)], [CEX, CEX], hard_cap=2)
        self.assertIsNone(recs[0]["context_after"]["best_metric"])
        self.assertEqual(recs[1]["context_after"]["best_metric"]["mismatch_frac"], 0.4)

    def test_unresolved_icarus_pass_halts(self):
        for reason in ("solver_timeout", "tool_error", "scope_violation", "interface_mismatch"):
            s, recs, term = self.run_gated([verify_functional(), verify_pass()],
                                           [CEX, fe("UNKNOWN/TIMEOUT", reason)])
            self.assertFalse(s["solved"])
            self.assertEqual(term["termination_reason"], FG.TERMINATION_UNRESOLVED)
            self.assertEqual(term["formal_gate"]["halt_reason"], FG.TERMINATION_UNRESOLVED)
            self.assertNotIn("reflection", recs[-1])                            # nothing reflected
            self.assertEqual(recs[-1]["formal_gate"]["halt_reason"], FG.TERMINATION_UNRESOLVED)

    def test_checker_disagreement_halts(self):
        s, recs, term = self.run_gated([verify_functional()], [EQ])
        self.assertFalse(s["solved"])
        self.assertEqual(term["termination_reason"], FG.TERMINATION_DISAGREEMENT)
        s, recs, term = self.run_gated([verify_timeout()], [EQ])
        self.assertEqual(term["termination_reason"], FG.TERMINATION_UNRESOLVED)

    def test_ordinary_failures_continue_and_compile_failures_skip_formal(self):
        _, recs, term = self.run_gated(
            [verify_compile_fail(), verify_functional(), verify_functional(), verify_pass()],
            [fe("UNKNOWN/TIMEOUT", "wall_timeout"), CEX, EQ])
        self.assertEqual(term["termination_reason"], "verifier_pass")
        self.assertEqual(self.formal_calls, ["iter_002.v", "iter_003.v", "iter_004.v"])  # every compiled one
        self.assertIsNone(recs[0]["formal_gate"]["formal"])
        self.assertEqual(recs[1]["formal_gate"]["decision"], FG.CONTINUE_FAIL)

    def test_hard_cap_counts_formally_rejected_candidates(self):
        _, recs, term = self.run_gated([verify_pass()] * 3, [CEX] * 3, hard_cap=3)
        self.assertEqual(len(recs), 3)
        self.assertEqual(term["termination_reason"], "hard_safety_cap(3)")

    def test_preflight_refusal_makes_no_model_call(self):
        for kw in ({"preflight_sim": verify_functional()}, {"preflight_formal": CEX},
                   {"preflight_formal": fe("UNKNOWN/TIMEOUT", "scope_violation")}):
            with self.assertRaises(FG.GateError):
                self.run_gated([verify_pass()], [EQ], **kw)
            self.assertEqual(self.prompts, [])
            self.assertFalse((self.run_dir / "P" / "trajectory.jsonl").exists())

    def test_gate_config_written(self):
        self.run_gated([verify_pass()], [EQ])
        cfg = json.loads((self.run_dir / "P" / "gate_config.json").read_text())
        self.assertEqual(cfg["notice_text"], FG.NOTICE_TEXT)
        self.assertEqual(cfg["notice_sha256"], FG.NOTICE_SHA256)
        self.assertEqual(cfg["preflight"]["class"], FG.F_EQUIVALENT)
        self.assertEqual(cfg["formal_runs_on"], "every compiled candidate")


class GatedRecordContractTest(GatedLoopCase):
    def test_gated_records_satisfy_the_versioned_contract(self):
        _, recs, term = self.run_gated([verify_compile_fail(), verify_pass(), verify_pass()], [CEX, EQ])
        for r in recs:
            missing, unexpected = schema.check(r, schema.ITERATION_REQUIRED, schema.ITERATION_OPTIONAL)
            self.assertEqual((missing, unexpected), (set(), set()), r["iteration"])
            self.assertTrue(schema.GATE_ITERATION_FIELDS <= set(r))
            self.assertEqual(set(r["formal_gate"]), set(schema.GATE_ITERATION_REQUIRED))
            self.assertEqual(r["formal_gate"]["contract"], schema.GATE_CONTRACT_VERSION)
            if r["formal_gate"]["formal"] is not None:
                self.assertEqual(set(r["formal_gate"]["formal"]), set(schema.GATE_FORMAL_REQUIRED))
        missing, unexpected = schema.check(term, schema.TERMINAL_REQUIRED, schema.TERMINAL_OPTIONAL)
        self.assertEqual((missing, unexpected), (set(), set()))
        self.assertEqual(set(term["formal_gate"]), set(schema.GATE_TERMINAL_REQUIRED))
        self.assertEqual(schema.VERSION, 3)
        self.assertEqual(recs[0]["trajectory_schema_version"], 3)


class DefaultPathTest(unittest.TestCase):
    def test_ungated_records_identical_to_pre_change_golden(self):
        golden = json.loads(GOLD.FIXTURE.read_text())
        now = json.loads(json.dumps(GOLD.all_scenarios(), sort_keys=True))
        self.assertEqual(sorted(now), sorted(golden))
        for name in golden:
            self.assertEqual(now[name], golden[name], name)

    def test_ungated_records_carry_no_gate_fields(self):
        for recs in GOLD.all_scenarios().values():
            for r in recs:
                self.assertFalse(set(r) & (schema.GATE_ITERATION_FIELDS | schema.GATE_TERMINAL_FIELDS))

    def test_cli_defaults_are_ungated(self):
        a = loop.parse_args(["--problems", "Prob001_zero"])
        self.assertEqual((a.success_gate, a.problems_dir), ("none", None))


@unittest.skipUnless(all(shutil.which(t) for t in ("yosys", "iverilog", "vvp")),
                     "Yosys/Icarus not installed here; run on the laptop")
class RealToolGateTest(unittest.TestCase):
    """The real check_equivalence behind FormalGate, on tiny inline modules."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (self.root / "ref.sv").write_text(
            "module RefModule(input [1:0] a, output y);\n  assign y = a[0] & a[1];\nendmodule\n")
        self.gate = FG.FormalGate(FG.TaskGateSpec(reference_path=self.root / "ref.sv"))

    def cand(self, body, name):
        p = self.root / name
        p.write_text(f"module TopModule(input [1:0] a, output y);\n  assign y = {body};\nendmodule\n")
        return p

    def test_preflight_and_verdicts(self):
        self.assertEqual(self.gate.preflight(self.root / "pre")["class"], FG.F_EQUIVALENT)
        eq = self.gate.check(self.cand("&a", "eq.v"), self.root / "c1")
        cx = self.gate.check(self.cand("a[0] | a[1]", "cx.v"), self.root / "c2")
        self.assertEqual(FG.classify_formal(eq), FG.F_EQUIVALENT)
        self.assertEqual(FG.classify_formal(cx), FG.F_COUNTEREXAMPLE)
        self.assertEqual(FG.adjudicate(verify_pass(), cx).decision, FG.FORMAL_REJECT)


if __name__ == "__main__":
    unittest.main()
