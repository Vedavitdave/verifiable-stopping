"""External-RTL trajectory adapter (stopping_dataset.py), SIMULATION success contract (D-79).

The formal-gated contract (the current pilot) is tested in test_gated_dataset.py.

Scripted ACE-shaped trajectories, no tools and no model: early success, late
success, cap failure, action exhaustion, unknown simulation results, interrupted runs,
other stop rules, and simulation/formal disagreements. Contract under test: simulation
defines success and the label; Yosys is a separate audit that never changes the label.
The central property: later outcomes change labels but never the features of an
earlier state.
"""
import copy
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import stopping_dataset as SD    # noqa: E402

CAP = 20
CONTRACT = {"policy_id": "baseline-v1-ladder/give-up-off",
            "checker_contract_id": "icarus-sampled-success+yosys-audit", "cap": CAP,
            "success_definition": "simulation"}

HINT_FAIL = ("Hint: Output 'z' has 3 mismatches. First mismatch occurred at time 10.\n"
             "Hint: Output 'y' has no mismatches.\nMismatches: 3 in 16 samples\n")


def step(kind="fail", frac=0.25, formal=None, tokens=100, code=None, rung=0, action="repair_in_place",
         compiled=True, streak=1, done="stop", sim_unknown=False):
    """kind: fail | pass. formal defaults to EQUIVALENT for a pass, COUNTEREXAMPLE for a
    compiled failure, NOT_RUN for a compile failure. Use formal='MISSING' to omit the record."""
    if formal is None:
        formal = ("EQUIVALENT" if kind == "pass" else
                  "COUNTEREXAMPLE" if compiled else SD.FORMAL_NOT_RUN)
    return dict(kind=kind, frac=frac, formal=formal, tokens=tokens, code=code, rung=rung,
                action=action, compiled=compiled, streak=streak, done=done, sim_unknown=sim_unknown)


def write_run(root, problem, steps, terminal="hard_safety_cap(20)", exhausted=False,
              seed=0, label="run_s0"):
    """Write one ACE-shaped trajectory plus candidates; return the formal side-file lines."""
    rd = pathlib.Path(root) / label
    pd = rd / problem
    (pd / "candidates").mkdir(parents=True)
    lines, formal = [], []
    for i, s in enumerate(steps, 1):
        code = s["code"] or f"module m(input a, output y);\n  assign y = a ^ {i % 3};\nendmodule\n"
        cp = pd / "candidates" / f"cand_{i}.v"
        cp.write_text(code)
        passed = s["kind"] == "pass"
        h = f"h{problem}{i}"
        lines.append({
            "record_type": "iteration", "iteration": i, "base_seed": seed, "problem_id": problem,
            "pass": passed, "compile_ok": s["compiled"], "sim_ran": s["compiled"], "sim_timed_out": s["sim_unknown"],
            "metric": {"tier_name": "PASS" if passed else ("FUNCTIONAL" if s["compiled"] else "COMPILE_FAILURE"),
                       "mismatch_frac": (0.0 if passed else s["frac"]) if s["compiled"] else None,
                       "frac_comparable": s["compiled"] and not s["sim_unknown"]},
            "context_after": {"no_improvement_streak": s["streak"]},
            "current_rung": s["rung"], "coordinator_action": s["action"],
            "duplicate_generations_this_iteration": 0,
            "generation_calls": [{"input_tokens": s["tokens"] // 2, "output_tokens": s["tokens"] // 2,
                                  "done_reason": s["done"]}],
            "reflection_call": None if passed else {"input_tokens": 10, "output_tokens": 10},
            "candidate_path": str(cp.relative_to(rd)), "candidate_hash": h,
            "sim_output": ("Mismatches: 0 in 16 samples\n" if passed else HINT_FAIL) if s["compiled"] else "",
            "compile_latency_s": 0.01, "sim_latency_s": 0.02})
        if s["formal"] != "MISSING":
            formal.append({"problem_id": problem, "iteration": i, "candidate_hash": h,
                           "result": s["formal"], "reason": None, "elapsed_s": 0.05,
                           "counterexample": {"yosys_gold_outputs": {"z": "0000"},
                                              "yosys_gate_outputs": {"z": "0011"}}
                           if s["formal"] == "COUNTEREXAMPLE" else None})
    if terminal is not None:
        lines.append({"record_type": "termination", "termination_reason": terminal,
                      "action_exhausted": exhausted, "failed_generation": None})
    (pd / "trajectory.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines))
    return rd, formal


def manifest(*problems, source="OpenCores", project="psg16", formal_ok=True):
    return {"contract": CONTRACT, "tasks": {p: {"task_id": p, "project_id": project, "source": source,
                                                "formal_available_at_evaluation": formal_ok}
                                            for p in problems}}


class AdapterCase(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def build(self, problem, steps, man=None, **kw):
        rd, formal = write_run(self.tmp / problem, problem, steps, **kw)
        fp = self.tmp / problem / f"{rd.name}_formal.jsonl"
        fp.write_text("".join(json.dumps(f) + "\n" for f in formal))
        return SD.build([rd], man or manifest(problem), [fp])


class LabelTest(AdapterCase):
    def test_early_success(self):
        d = self.build("t_early", [step(), step("pass")], terminal="verifier_pass")
        self.assertEqual([(r["state_index"], r["label"]) for r in d["rows"]], [(1, 1)])
        self.assertEqual(d["runs"][0]["terminal_class"], "success")

    def test_late_success_labels_every_earlier_state_one(self):
        d = self.build("t_late", [step() for _ in range(17)] + [step("pass")], terminal="verifier_pass")
        self.assertEqual([r["label"] for r in d["rows"]], [1] * 17)
        self.assertEqual(d["rows"][-1]["features"]["remaining_budget"], 3)

    def test_cap_failure_labels_zero_and_drops_the_forced_stop(self):
        d = self.build("t_cap", [step() for _ in range(CAP)])
        self.assertEqual([r["state_index"] for r in d["rows"]], list(range(1, CAP)))
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))
        self.assertEqual(d["runs"][0]["forced_stop_states_excluded"], 1)

    def test_confirmed_action_exhaustion_is_a_genuine_failure(self):
        d = self.build("t_exh", [step() for _ in range(7)], terminal=SD.EXHAUSTION_REASON, exhausted=True)
        self.assertEqual([r["label"] for r in d["rows"]], [0] * 7)
        self.assertEqual(d["runs"][0]["terminal_class"], "action_exhaustion")

    def test_unconfirmed_exhaustion_and_other_stop_rules_are_censored(self):
        d = self.build("t_unconf", [step() for _ in range(7)], terminal=SD.EXHAUSTION_REASON, exhausted=False)
        self.assertTrue(all(r["label"] is None for r in d["rows"]))
        d = self.build("t_sat", [step() for _ in range(6)],
                       terminal="saturated(no_improvement_streak=5>=n=5)")
        self.assertEqual({r["censor_reason"] for r in d["rows"]}, {"not_fixed_policy_end"})

    def test_short_run_claiming_the_cap_is_censored(self):
        d = self.build("t_shortcap", [step() for _ in range(5)], terminal="hard_safety_cap(20)")
        self.assertTrue(all(r["label"] is None for r in d["rows"]))

    def test_interrupted_run_is_censored_not_negative(self):
        d = self.build("t_int", [step() for _ in range(9)], terminal=None)
        self.assertEqual(len(d["rows"]), 9)
        self.assertTrue(all(r["label"] is None and r["censor_reason"] == "interrupted" for r in d["rows"]))
        self.assertEqual(d["labelled_states"], 0)

    def test_unknown_simulation_censors_only_the_states_before_it(self):
        steps = [step() for _ in range(CAP)]
        steps[9] = step(sim_unknown=True)                      # candidate 10: sim timed out
        d = self.build("t_unk", steps)
        lab = {r["state_index"]: r["label"] for r in d["rows"]}
        self.assertTrue(all(lab[t] is None for t in range(1, 10)))
        self.assertTrue(all(lab[t] == 0 for t in range(10, CAP)))
        self.assertEqual(d["rows"][0]["censor_reason"], "later_success_undecided")
        self.assertEqual(d["runs"][0]["simulation_unknown_candidates"], 1)

    def test_success_after_an_unknown_simulation_still_labels_one(self):
        d = self.build("t_unk_succ", [step(sim_unknown=True), step(), step("pass")],
                       terminal="verifier_pass")
        self.assertEqual([r["label"] for r in d["rows"]], [1, 1])

    def test_compile_failures_are_decided_failures(self):
        steps = [step(compiled=False) if i % 2 else step() for i in range(CAP)]
        d = self.build("t_cf", steps)
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))


class FormalAuditTest(AdapterCase):
    """Yosys is an audit: it is recorded and reported, never the label."""

    def test_simulation_false_pass_keeps_the_simulation_label(self):
        d = self.build("t_fp", [step(), step("pass", formal="COUNTEREXAMPLE")], terminal="verifier_pass")
        self.assertEqual([r["label"] for r in d["rows"]], [1])
        self.assertEqual([r["label_formal_audit"] for r in d["rows"]], [None])
        self.assertEqual(d["disagreement_counts"], {"icarus_pass_formal_counterexample": 1})
        self.assertEqual(d["disagreements"][0]["iteration"], 2)
        self.assertEqual(d["runs"][0]["formal_audit"]["final_candidate"], "COUNTEREXAMPLE")

    def test_simulation_fail_on_formally_equivalent_candidate_is_reported_not_relabelled(self):
        steps = [step(), step(formal="EQUIVALENT")] + [step() for _ in range(CAP - 2)]
        d = self.build("t_fa", steps)
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))       # simulation label stands
        self.assertEqual(d["rows"][0]["label_formal_audit"], 1)         # audit column differs
        self.assertEqual(d["rows"][2]["label_formal_audit"], 0)
        self.assertEqual(d["disagreement_counts"], {"icarus_fail_formal_equivalent": 1})

    def test_confirmed_success_and_unconfirmed_pass(self):
        d = self.build("t_ok", [step(), step("pass")], terminal="verifier_pass")
        self.assertEqual(d["rows"][0]["label_formal_audit"], 1)
        self.assertEqual(d["disagreements"], [])
        d = self.build("t_unc", [step(), step("pass", formal="MISSING")], terminal="verifier_pass")
        self.assertEqual((d["rows"][0]["label"], d["rows"][0]["label_formal_audit"]), (1, None))
        self.assertEqual(d["disagreement_counts"], {"icarus_pass_formal_unconfirmed": 1})

    def test_missing_or_unknown_formal_never_censors_the_simulation_label(self):
        steps = [step() for _ in range(CAP)]
        steps[4] = step(formal="MISSING")
        steps[8] = step(formal="UNKNOWN/TIMEOUT")
        d = self.build("t_fmiss", steps)
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))
        lab = {r["state_index"]: r["label_formal_audit"] for r in d["rows"]}
        self.assertIsNone(lab[4])                                       # a later audit is undecided
        self.assertEqual(lab[9], 0)

    def test_out_of_scope_design_is_not_supported_rather_than_unknown(self):
        rd, formal = write_run(self.tmp / "t_seq", "t_seq", [step(), step("pass")], terminal="verifier_pass")
        for f in formal:
            f.update(result="UNKNOWN/TIMEOUT", reason="scope_violation", counterexample=None)
        fp = self.tmp / "t_seq.jsonl"
        fp.write_text("".join(json.dumps(f) + "\n" for f in formal))
        d = SD.build([rd], manifest("t_seq", formal_ok=False), [fp])
        self.assertEqual(d["runs"][0]["formal_audit"]["counts"], {SD.FORMAL_UNSUPPORTED: 2})
        self.assertIsNone(d["rows"][0]["features"]["formal_unknown_last"])
        self.assertEqual(d["rows"][0]["label"], 1)
        self.assertFalse(d["rows"][0]["formal_available_at_evaluation"])

    def test_no_formal_file_at_all(self):
        rd, _ = write_run(self.tmp / "t_nf", "t_nf", [step(), step("pass")], terminal="verifier_pass")
        d = SD.build([rd], manifest("t_nf"), [None])
        self.assertEqual(d["rows"][0]["label"], 1)


class NoLeakageTest(AdapterCase):
    def test_later_outcome_changes_labels_never_earlier_features(self):
        prefix = [step(frac=0.5 - 0.02 * i, rung=min(i // 3, 2), tokens=100 + i) for i in range(6)]
        win = self.build("t_a", prefix + [step("pass")], terminal="verifier_pass", label="A")
        lose = self.build("t_a2", prefix + [step(frac=0.9, tokens=9999, rung=2, compiled=False)]
                          + [step(frac=0.01) for _ in range(CAP - 7)], label="B")
        fw = [r["features"] for r in win["rows"][:6]]
        fl = [r["features"] for r in lose["rows"][:6]]
        self.assertEqual(fw, fl)
        self.assertEqual([r["label"] for r in win["rows"][:6]], [1] * 6)
        self.assertEqual([r["label"] for r in lose["rows"][:6]], [0] * 6)

    def test_features_only_use_the_prefix(self):
        d = self.build("t_pre", [step(frac=0.5), step(frac=0.2), step(frac=0.4)] + [step() for _ in range(CAP - 3)])
        f2 = d["rows"][1]["features"]
        self.assertEqual(f2["best_mismatch_fraction_so_far"], 0.2)
        self.assertAlmostEqual(f2["mismatch_fraction_change"], -0.3)
        self.assertEqual(f2["cumulative_tokens"], 2 * (100 + 20))
        self.assertEqual(set(f2), set(SD.ALL_FEATURES))
        self.assertNotIn("label", f2)

    def test_feature_values(self):
        d = self.build("t_val", [step(code="module m;\nendmodule\n"),
                                 step(code="module m;\nendmodule\n", compiled=False, done="length")]
                       + [step() for _ in range(CAP - 2)])
        f1, f2 = d["rows"][0]["features"], d["rows"][1]["features"]
        self.assertIsNone(f1["last_edit_fraction"])                 # nothing to compare at t=1
        self.assertEqual(f2["last_edit_fraction"], 0.0)
        self.assertEqual((f2["compile_failures_so_far"], f2["truncated_generations_so_far"]), (1, 1))
        self.assertEqual(f1["sim_outputs_mismatching_fraction"], 0.5)
        self.assertEqual(f1["sim_first_mismatch_index"], 2)
        self.assertEqual(f1["formal_cex_output_bit_fraction"], 0.5)
        self.assertEqual((f1["formal_unknown_last"], f1["sim_pass_last"]), (0, 0))
        self.assertIsNone(f1["formal_reject_last"])                 # no gate in this contract
        self.assertIsNone(f2["formal_unknown_last"])                # not compiled: nothing to prove
        self.assertIsNone(f2["sim_mismatch_fraction"])


class InputRefusalTest(AdapterCase):
    def test_evaluation_benchmarks_and_checker_audit_pairs_refused(self):
        for man in (manifest("t", source="VerilogEval"), manifest("t", source="cvdp"),
                    manifest("Prob001_zero"), manifest("t", source="checker_audit"),
                    manifest("t", source="accepted_mutant")):
            with self.assertRaises(SD.AdapterError):
                SD.load_manifest(man)

    def test_unknown_task_and_misaligned_formal_record_refused(self):
        with self.assertRaises(SD.AdapterError):
            self.build("t_x", [step("pass")], man=manifest("other"), terminal="verifier_pass")
        rd, formal = write_run(self.tmp / "t_y", "t_y", [step(), step("pass")], terminal="verifier_pass")
        formal[0]["candidate_hash"] = "not-this-candidate"
        fp = self.tmp / "f.jsonl"
        fp.write_text("".join(json.dumps(f) + "\n" for f in formal))
        with self.assertRaises(SD.AdapterError):
            SD.build([rd], manifest("t_y"), [fp])

    def test_continuing_after_a_pass_is_refused(self):
        with self.assertRaises(SD.AdapterError):
            self.build("t_z", [step("pass"), step()], terminal="verifier_pass")


class WeightTest(AdapterCase):
    def test_each_task_weighs_one_across_seeds_and_states(self):
        rd1, f1 = write_run(self.tmp, "t_w", [step() for _ in range(CAP)], label="s0")
        rd2, f2 = write_run(self.tmp, "t_w", [step(), step("pass")], terminal="verifier_pass", label="s1")
        p1, p2 = self.tmp / "f1.jsonl", self.tmp / "f2.jsonl"
        p1.write_text("".join(json.dumps(f) + "\n" for f in f1))
        p2.write_text("".join(json.dumps(f) + "\n" for f in f2))
        d = SD.build([rd1, rd2], manifest("t_w"), [p1, p2])
        self.assertAlmostEqual(sum(r["weight"] for r in d["rows"]), 1.0)
        self.assertEqual(len({r["run_id"] for r in d["rows"]}), 2)


if __name__ == "__main__":
    unittest.main()
