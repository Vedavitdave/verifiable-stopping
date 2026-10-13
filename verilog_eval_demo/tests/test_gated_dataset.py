"""Adapter under the FORMAL-GATED success contract (formal_gate/v1).

Success = Icarus PASS and Yosys EQUIVALENT on the same candidate, read from the gated
trajectory records the loop writes. Scripted records, no tools, no model.
"""
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import stopping_dataset as SD                    # noqa: E402
from ace.schema import GATE_CONTRACT_VERSION     # noqa: E402

CAP = 20
CONTRACT = {"policy_id": "baseline-v1-ladder/give-up-off/formal-gate",
            "checker_contract_id": "icarus-sampled-feedback+yosys-success-gate",
            "cap": CAP, "success_definition": "icarus_and_formal"}
CEX = {"yosys_gold_outputs": {"z": "0000"}, "yosys_gate_outputs": {"z": "0001"}}


def g(kind="fail", frac=0.25, formal=None, reason=None, tokens=100):
    """kind: fail | reject | accept | compile | timeout. formal overrides the default verdict."""
    default = {"fail": "COUNTEREXAMPLE", "reject": "COUNTEREXAMPLE", "accept": "EQUIVALENT",
               "compile": None, "timeout": "COUNTEREXAMPLE"}[kind]
    return dict(kind=kind, frac=frac, formal=formal if formal is not None else default,
                reason=reason, tokens=tokens)


def decision_of(s):
    if s["kind"] == "compile":
        return "not_run"
    if s["kind"] in ("reject", "accept"):
        return {"EQUIVALENT": "accept", "COUNTEREXAMPLE": "formal_reject"}.get(s["formal"], "halt_unresolved")
    if s["formal"] == "EQUIVALENT":
        return "halt_unresolved" if s["kind"] == "timeout" else "halt_disagreement"
    return "continue_fail"


def write_gated(root, problem, steps, terminal="hard_safety_cap(20)", exhausted=False, label="g0",
                gate_terminal=True):
    rd = pathlib.Path(root) / label
    pd = rd / problem
    (pd / "candidates").mkdir(parents=True)
    lines = []
    for i, s in enumerate(steps, 1):
        cp = pd / "candidates" / f"iter_{i:03d}.v"
        cp.write_text(f"module TopModule(input a, output y);\n  assign y = a ^ {i % 4};\nendmodule\n")
        compiled = s["kind"] != "compile"
        sim_pass = s["kind"] in ("reject", "accept")
        timeout = s["kind"] == "timeout"
        dec = decision_of(s)
        frac = 0.0 if sim_pass else (s["frac"] if compiled and not timeout else None)
        icarus_metric = {"tier_name": "PASS" if sim_pass else ("FUNCTIONAL" if compiled else "COMPILE_FAILURE"),
                         "mismatch_frac": frac, "frac_comparable": frac is not None}
        formal = None if not compiled else {
            "result": s["formal"], "class": None, "reason": s["reason"], "error": None,
            "elapsed_s": 0.05, "counterexample": CEX if s["formal"] == "COUNTEREXAMPLE" else None,
            "replay_confirmed": True if s["formal"] == "COUNTEREXAMPLE" else None, "tool": None}
        lines.append({
            "record_type": "iteration", "iteration": i, "base_seed": 0, "problem_id": problem,
            "pass": dec == "accept", "sim_pass": sim_pass, "compile_ok": compiled,
            "sim_ran": compiled and not timeout, "sim_timed_out": timeout,
            "metric": {"tier_name": "PASS" if dec == "accept" else icarus_metric["tier_name"]
                       if not sim_pass else "FUNCTIONAL",
                       "mismatch_frac": None if dec == "formal_reject" else frac,
                       "frac_comparable": dec != "formal_reject" and frac is not None},
            "context_after": {"no_improvement_streak": 1}, "current_rung": 0,
            "coordinator_action": "repair_in_place", "duplicate_generations_this_iteration": 0,
            "generation_calls": [{"input_tokens": s["tokens"] // 2, "output_tokens": s["tokens"] // 2,
                                  "done_reason": "stop"}],
            "reflection_call": None if dec == "accept" else {"input_tokens": 10, "output_tokens": 10},
            "candidate_path": str(cp.relative_to(rd)), "candidate_hash": f"h{i}",
            "sim_output": ("Mismatches: 0 in 512 samples\n" if sim_pass else
                           "Hint: Output 'z' has 3 mismatches. First mismatch occurred at time 10.\n"
                           "Mismatches: 3 in 512 samples\n") if compiled and not timeout else None,
            "compile_latency_s": 0.01, "sim_latency_s": 0.02,
            "formal_gate": {"contract": GATE_CONTRACT_VERSION, "decision": dec, "sim_pass": sim_pass,
                            "icarus_metric": icarus_metric, "formal": formal,
                            "notice_policy": "formal-reject-notice/v1", "notice_sha256": "x",
                            "notice_applied": dec == "formal_reject", "halt_reason": None}})
    if terminal is not None:
        t = {"record_type": "termination", "termination_reason": terminal,
             "action_exhausted": exhausted, "failed_generation": None}
        if gate_terminal:
            t["formal_gate"] = {"contract": GATE_CONTRACT_VERSION, "decisions": {},
                                "halt_reason": terminal if terminal in SD.GATE_HALTS else None}
        lines.append(t)
    (pd / "trajectory.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines))
    return rd


def manifest(*problems):
    return {"contract": CONTRACT, "tasks": {p: {"task_id": p, "project_id": "psg16", "source": "OpenCores",
                                                "formal_available_at_evaluation": True}
                                            for p in problems}}


class GatedCase(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def build(self, problem, steps, **kw):
        rd = write_gated(self.tmp / problem, problem, steps, **kw)
        return SD.build([rd], manifest(problem))


class GatedLabelTest(GatedCase):
    def test_success_needs_icarus_pass_and_formal_equivalence(self):
        d = self.build("t_ok", [g(), g("accept")], terminal="verifier_pass")
        self.assertEqual([(r["state_index"], r["label"]) for r in d["rows"]], [(1, 1)])
        self.assertEqual(d["runs"][0]["terminal_class"], "success")

    def test_formal_reject_is_an_ordinary_failed_state_and_the_run_goes_on(self):
        d = self.build("t_rej", [g(), g("reject"), g("accept")], terminal="verifier_pass")
        self.assertEqual([r["label"] for r in d["rows"]], [1, 1])
        f2 = d["rows"][1]["features"]
        self.assertEqual((f2["sim_pass_last"], f2["formal_reject_last"], f2["formal_rejects_so_far"]), (1, 1, 1))
        self.assertEqual(f2["sim_mismatch_fraction"], 0.0)          # raw Icarus measurement
        self.assertEqual(d["disagreement_counts"], {"icarus_pass_formal_counterexample": 1})

    def test_cap_with_rejects_labels_zero_and_reports_the_simulation_diagnostic(self):
        steps = [g("reject") if i == 4 else g() for i in range(CAP)]
        d = self.build("t_cap", steps)
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))
        diag = {r["state_index"]: r["diagnostic_icarus_pass_later"] for r in d["rows"]}
        self.assertEqual(diag[4], 1)          # Icarus accepted candidate 5 later
        self.assertEqual(diag[5], 0)
        self.assertNotIn("label_formal_audit", d["rows"][0])
        self.assertEqual(d["runs"][0]["forced_stop_states_excluded"], 1)

    def test_halted_runs_are_censored_with_the_halt_reason(self):
        for reason in SD.GATE_HALTS:
            d = self.build(f"t_{reason}", [g(), g(), g("reject", formal="UNKNOWN/TIMEOUT")], terminal=reason)
            self.assertEqual({r["censor_reason"] for r in d["rows"]}, {reason})
            self.assertEqual(d["labelled_states"], 0)
            self.assertTrue(all(r["diagnostic_icarus_pass_later"] is None for r in d["rows"]))

    def test_formal_unknown_on_an_icarus_failure_does_not_censor(self):
        steps = [g() for _ in range(CAP)]
        steps[6] = g(formal="UNKNOWN/TIMEOUT")
        steps[7] = g(formal="UNKNOWN/TIMEOUT", reason="scope_violation")
        d = self.build("t_funk", steps)
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))

    def test_icarus_non_result_censors_only_when_formal_leaves_success_open(self):
        steps = [g() for _ in range(CAP)]
        steps[5] = g("timeout")                                   # formal COUNTEREXAMPLE: decided
        d = self.build("t_to_cex", steps)
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))
        steps[5] = g("timeout", formal="UNKNOWN/TIMEOUT")           # neither checker decided
        d = self.build("t_to_unk", steps)
        lab = {r["state_index"]: r["label"] for r in d["rows"]}
        self.assertTrue(all(lab[t] is None for t in range(1, 6)))
        self.assertTrue(all(lab[t] == 0 for t in range(6, CAP)))
        self.assertEqual(d["rows"][0]["censor_reason"], "later_success_undecided")

    def test_compile_failures_need_no_formal_verdict(self):
        d = self.build("t_cf", [g("compile") if i % 2 else g() for i in range(CAP)])
        self.assertTrue(all(r["label"] == 0 for r in d["rows"]))
        self.assertIsNone(d["rows"][1]["features"]["formal_unknown_last"])

    def test_exhaustion_and_interruption(self):
        d = self.build("t_exh", [g() for _ in range(5)], terminal=SD.EXHAUSTION_REASON, exhausted=True)
        self.assertEqual([r["label"] for r in d["rows"]], [0] * 5)
        d = self.build("t_int", [g() for _ in range(5)], terminal=None)
        self.assertEqual({r["censor_reason"] for r in d["rows"]}, {"interrupted"})


class GatedNoLeakageTest(GatedCase):
    def test_later_outcome_changes_labels_never_earlier_features(self):
        prefix = [g(frac=0.4 - 0.05 * i, tokens=100 + i) for i in range(5)]
        win = self.build("t_w", prefix + [g("reject"), g("accept")], terminal="verifier_pass")
        lose = self.build("t_l", prefix + [g("compile", tokens=999)] + [g() for _ in range(CAP - 6)])
        self.assertEqual([r["features"] for r in win["rows"][:5]], [r["features"] for r in lose["rows"][:5]])
        self.assertEqual([r["label"] for r in win["rows"][:5]], [1] * 5)
        self.assertEqual([r["label"] for r in lose["rows"][:5]], [0] * 5)


class GatedRefusalTest(GatedCase):
    def test_contracts_are_never_mixed(self):
        # gated contract over records without gate fields
        from test_stopping_dataset import write_run
        rd, _ = write_run(self.tmp / "u", "t_u", [unittest_step()], terminal="verifier_pass")
        with self.assertRaises(SD.AdapterError):
            SD.build([rd], manifest("t_u"))
        # simulation contract over gated records
        rd = write_gated(self.tmp / "s", "t_s", [g("accept")], terminal="verifier_pass")
        sim = {"contract": dict(CONTRACT, success_definition="simulation"),
               "tasks": manifest("t_s")["tasks"]}
        with self.assertRaises(SD.AdapterError):
            SD.build([rd], sim)
        # a side file is refused for gated runs
        with self.assertRaises(SD.AdapterError):
            SD.build([rd], manifest("t_s"), [self.tmp / "x.jsonl"])
        # missing success_definition
        with self.assertRaises(SD.AdapterError):
            SD.load_manifest({"contract": {k: v for k, v in CONTRACT.items() if k != "success_definition"},
                              "tasks": manifest("t")["tasks"]})

    def test_gated_terminal_without_gate_summary_is_refused(self):
        rd = write_gated(self.tmp / "nt", "t_nt", [g(), g("accept")], terminal="verifier_pass",
                         gate_terminal=False)
        with self.assertRaises(SD.AdapterError):
            SD.build([rd], manifest("t_nt"))


def unittest_step():
    from test_stopping_dataset import step
    return step("pass")


if __name__ == "__main__":
    unittest.main()
