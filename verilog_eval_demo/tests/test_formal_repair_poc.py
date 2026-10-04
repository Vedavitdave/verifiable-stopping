"""Formal-repair trajectory harness (formal_repair_poc.py), offline only.

Temporary RTL, a temporary mutation-records file, and a mocked model client: no
Ollama, no OpenCores files, and (except the one end-to-end test at the bottom,
skipped where Yosys/Icarus are absent) no EDA tools -- the compiler and the formal
verifier are patched with scripted results.
"""
import contextlib
import copy
import hashlib
import io
import json
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import formal_equivalence as FE     # noqa: E402
import formal_repair_poc as RP      # noqa: E402

HAVE_TOOLS = all(shutil.which(t) for t in ("yosys", "iverilog", "vvp"))
HAVE_GIT = shutil.which("git") is not None
REAL_TRACKED_CHANGES = RP.tracked_changes

GOLDEN = ("// GOLDEN_ONLY_MARKER reference comment\n"
          "module m(input [1:0] a, output y);\n  assign y = a[0] & a[1];\nendmodule\n")
MUTANT = "module m(input [1:0] a, output y);\n  assign y = a[0] | a[1];\nendmodule\n"
FIXED = "```verilog\nmodule m(input [1:0] a, output y);\n  assign y = a[0] & a[1];\nendmodule\n```"
STILL_WRONG = "```verilog\nmodule m(input [1:0] a, output y);\n  assign y = a[0] ^ a[1];\nendmodule\n```"
MID = "T26-m-OPSUB99"
RUN_ID = "test-run.01"
SECRET_META = {"category": "operator_substitution",
               "description": "AND replaced by OR in the only assignment",
               "rationale": "SECRET_RATIONALE_TEXT"}
PORTS = {"a": {"direction": "input", "width": 2, "offset": 0, "upto": 0, "signed": 0},
         "y": {"direction": "output", "width": 1, "offset": 0, "upto": 0, "signed": 0}}


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _cex(result=FE.COUNTEREXAMPLE, reason=None, confirmed=True):
    cx = replay = None
    if result == FE.COUNTEREXAMPLE:
        cx = {"inputs": {"a": "01"}, "yosys_gold_outputs": {"y": "0"},
              "yosys_gate_outputs": {"y": "1"}}
        replay = {"confirmed": confirmed}
    return FE.EquivalenceResult(
        result=result, reason=reason, error="scripted" if reason else None, top="m",
        reference={"path": "g", "sha256": None}, candidate={"path": "c", "sha256": None},
        parameter_overrides={}, expected_parameters=None,
        tool={"yosys": "Yosys test", "iverilog": "Icarus test", "flow": FE.FLOW},
        timeout_s={"solver": 60, "wall": 120}, output_dir="o", counterexample=cx,
        replay=replay, output_bits_compared=1, candidate_interface=copy.deepcopy(PORTS),
        params_elaborated={"reference": {}, "candidate": {}})


class MockClient:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def generate(self, prompt, *, model, temperature, seed, num_predict):
        self.calls.append({"prompt": prompt, "seed": seed, "model": model})
        return self.responses.pop(0), {"input_tokens": 100, "output_tokens": 40,
                                       "done_reason": "stop", "wall_latency_s": 0.1}


class Fixture(unittest.TestCase):
    """A temp repo root holding golden + mutant RTL and a mutation-records file."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._tmp.name)
        (self.root / "gold").mkdir()
        (self.root / "mut").mkdir()
        (self.root / "gold" / "m.v").write_text(GOLDEN)
        (self.root / "mut" / f"{MID}.v").write_text(MUTANT)
        self.records = self.root / "records.jsonl"
        self.write_records([self.accepted(), self.rejected()])

    def tearDown(self):
        self._tmp.cleanup()

    def accepted(self):
        return {"mutation_id": MID, "mutation_key": "abcdef0123456789", "module": "m", "top": "m",
                "params": {}, **SECRET_META,
                "golden": {"path": "gold/m.v", "sha256_pinned": _sha(GOLDEN),
                           "sha256_observed": _sha(GOLDEN)},
                "edits": [{"old": "a[0] & a[1]", "new": "a[0] | a[1]", "count": 1}],
                "candidate": {"path": f"mut/{MID}.v", "sha256": _sha(MUTANT)},
                "verifier": {"result": FE.COUNTEREXAMPLE, "replay_confirmed": True,
                             "replay": {"confirmed": True}},
                "decision": "ACCEPTED"}

    def rejected(self):
        r = self.accepted()
        r.update(mutation_id="T26-m-REJ01", decision="REJECTED",
                 verifier={"result": FE.EQUIVALENT})
        return r

    def write_records(self, recs):
        self.records.write_text("".join(json.dumps(r) + "\n" for r in recs))

    def start(self):
        starts = RP.load_accepted_mutations(self.records, root=self.root)
        self.assertEqual(len(starts), 1)
        return starts[0]

    def trial(self, responses, verdicts, compiles=None):
        client = MockClient(responses)
        comp = compiles or [{"passed": True, "stderr": ""}] * (len(verdicts))
        with patch.object(FE, "check_equivalence", side_effect=list(verdicts)) as ce, \
                patch.object(RP, "compile_candidate", side_effect=list(comp)):
            recs = RP.run_trial(self.start(), client, 0, self.root / "work", run_id=RUN_ID,
                                model="mock-model")
        return recs, client, ce


class MutationRecordTest(Fixture):
    def test_only_accepted_records_are_loaded(self):
        s = self.start()
        self.assertEqual((s.mutation_id, s.top, s.golden_sha256, s.mutant_sha256),
                         (MID, "m", _sha(GOLDEN), _sha(MUTANT)))

    def test_invalid_accepted_records_are_refused(self):
        breaks = {
            "no replay confirmation": lambda r: r["verifier"].update(replay_confirmed=False),
            "replay dict unconfirmed": lambda r: r["verifier"].update(replay={"confirmed": False}),
            "not a counterexample": lambda r: r["verifier"].update(result=FE.EQUIVALENT),
            "golden unpinned": lambda r: r["golden"].update(sha256_observed="0" * 64),
            "mutant equals golden": lambda r: r["candidate"].update(sha256=_sha(GOLDEN)),
            "missing field": lambda r: r.pop("verifier"),
        }
        for label, brk in breaks.items():
            rec = copy.deepcopy(self.accepted())
            brk(rec)
            with self.subTest(label), self.assertRaises(ValueError):
                RP.validate_mutation_record(rec)

    def test_mutant_bytes_must_match_the_record(self):
        (self.root / "mut" / f"{MID}.v").write_text(MUTANT + "// edited\n")
        with self.assertRaises(ValueError):
            RP.load_accepted_mutations(self.records, root=self.root)

    def test_missing_mutant_file_is_refused(self):
        (self.root / "mut" / f"{MID}.v").unlink()
        with self.assertRaises(FileNotFoundError):
            RP.load_accepted_mutations(self.records, root=self.root)


class PromptIsolationTest(Fixture):
    def test_prompts_exclude_golden_rtl_and_mutation_metadata(self):
        _, client, _ = self.trial([STILL_WRONG, STILL_WRONG, STILL_WRONG], [_cex()] * 4)
        self.assertEqual(len(client.calls), 3)
        forbidden = ["GOLDEN_ONLY_MARKER", GOLDEN, MID, "abcdef0123456789", _sha(GOLDEN),
                     "gold/m.v", *SECRET_META.values()]
        for i, call in enumerate(client.calls, 1):
            for f in forbidden:
                self.assertNotIn(f, call["prompt"], f"attempt {i} leaked {f[:30]!r}")
        first = client.calls[0]["prompt"]
        self.assertNotIn("a[0] & a[1]", first)          # the original (fixed) code
        self.assertIn(MUTANT.strip(), first)            # the latest candidate
        self.assertIn("a = 01", first)                   # the counterexample
        self.assertIn("expected 0, your design gives 1", first)
        self.assertIn("`m`", first)                      # preserve-interface requirement
        self.assertIn("ONLY the complete corrected Verilog module", first)

    def test_prompt_is_built_only_from_its_four_inputs(self):
        contract = RP.make_interface_contract(RP._formal_summary(_cex()))
        p = RP.build_prompt("m", "module m; endmodule", "Compile: OK", interface_contract=contract)
        self.assertEqual(p, RP.PROMPT_TEMPLATE.format(top="m", candidate="module m; endmodule",
                         feedback="Compile: OK", interface_contract=RP.describe_interface_contract(contract)))

    def test_compile_errors_are_scrubbed_of_paths(self):
        # The candidate path contains the mutation ID; compiler messages must not.
        with tempfile.TemporaryDirectory() as t:
            cand = pathlib.Path(t) / MID / "candidate.v"
            cand.parent.mkdir()
            cand.write_text("module m(; endmodule\n")
            fake = MagicMock(returncode=1, stderr=f"{cand}:1: syntax error\n")
            with patch.object(FE, "run_tool", return_value=fake):
                comp = RP.compile_candidate(cand, pathlib.Path(t))
        self.assertFalse(comp["passed"])
        self.assertNotIn(MID, comp["stderr"])
        self.assertIn("candidate.v:1: syntax error", comp["stderr"])

    def test_isolation_guard_refuses_a_leaking_prompt(self):
        with self.assertRaises(RP.IsolationError):
            RP.assert_isolated("... SECRET_RATIONALE_TEXT ...", ("SECRET_RATIONALE_TEXT",))

    def test_feedback_is_bounded(self):
        long = RP.format_feedback({"passed": False, "stderr": "x\n" * 500}, None)
        self.assertLessEqual(len(long), RP.VERIFIER_OUTPUT_CHAR_CAP + 20)
        self.assertIn("...[truncated]", long)


class FixedContractTest(Fixture):
    def test_exact_nonzero_ranges_and_parameter_values_are_explicit(self):
        initial = RP._formal_summary(_cex())
        initial["candidate_interface"]["a"].update(width=4, offset=1)
        initial["candidate_parameters"] = {"WID": 4}
        contract = RP.make_interface_contract(initial)
        description = RP.describe_interface_contract(contract)
        self.assertIn('Parameters: {"WID": 4}', description)
        self.assertIn("- a: input, 4 bits, bit indices [4:1]", description)
        self.assertNotIn("[3:0]", description)

    def test_contract_is_prose_and_says_it_is_not_a_declaration_list(self):
        # D-65/D-66: a reg-less `output [3:0] bin;` code block read as the full declaration list.
        description = RP.describe_interface_contract(RP.make_interface_contract(RP._formal_summary(_cex())))
        self.assertNotIn("```", description)
        self.assertNotRegex(description, r"(?m)^(input|output|inout)\b.*;\s*$")
        self.assertIn("not the module's declaration list", description)
        self.assertIn("`reg` or `wire`", description)
        self.assertIn("- y: output, 1 bit", description)

    def test_contract_copy_cannot_drift_with_later_metadata(self):
        initial = RP._formal_summary(_cex())
        contract = RP.make_interface_contract(initial)
        initial["candidate_interface"]["a"]["offset"] = 9
        initial["candidate_parameters"]["changed"] = 1
        self.assertEqual(contract["ports"]["a"]["offset"], 0)
        self.assertEqual(contract["parameters"], {})

    def test_missing_or_unconfirmed_contract_metadata_is_refused(self):
        for field in ("candidate_interface", "candidate_parameters", "replay_confirmed"):
            with self.subTest(field), self.assertRaises(ValueError):
                initial = RP._formal_summary(_cex())
                initial[field] = None
                RP.make_interface_contract(initial)

    def test_signed_ascending_range_is_rendered_without_reversing_it(self):
        initial = RP._formal_summary(_cex())
        initial["candidate_interface"]["a"].update(width=4, offset=1, upto=1, signed=1)
        self.assertIn("- a: input signed, 4 bits, bit indices [1:4]",
                      RP.describe_interface_contract(RP.make_interface_contract(initial)))

    def test_fixed_contract_survives_interface_drift_and_uses_no_reference_metadata(self):
        initial, rejected = _cex(), _cex(FE.UNKNOWN, "interface_mismatch")
        initial.interface = {"REFERENCE_ONLY_SECRET": {}}
        rejected.candidate_interface["a"]["offset"] = 1
        invalid = "```verilog\nmodule m(input [2:1] a, output y); assign y = a[1] | a[2]; endmodule\n```"
        recs, client, _ = self.trial([invalid, FIXED], [initial, rejected, _cex(FE.EQUIVALENT)])
        for call in client.calls:
            fixed = call["prompt"].split("Fixed interface from the original starting module", 1)[1]
            fixed = fixed.split("Current candidate:", 1)[0]
            self.assertIn("- a: input, 2 bits, bit indices [1:0]", fixed)
            self.assertNotIn("[2:1]", fixed)
            self.assertNotIn("REFERENCE_ONLY_SECRET", call["prompt"])
        retry_feedback = client.calls[1]["prompt"].split("Latest verifier feedback:", 1)[1]
        self.assertIn("- a: required input, 2 bits, bit indices [1:0]; your candidate declares "
                      "input, 2 bits, bit indices [2:1]", retry_feedback)
        self.assertIn("input [2:1] a", client.calls[1]["prompt"].split("Current candidate:", 1)[1])
        rejected_path = pathlib.Path(recs[1]["artifact_dir"]) / "candidate.v"
        self.assertEqual(rejected_path.read_text(), RP.extract_candidate(invalid, "m"))
        contract_path = self.root / "work" / MID / "trial0" / "interface_contract.json"
        contract = json.loads(contract_path.read_text())
        canonical = json.dumps(contract, sort_keys=True, separators=(",", ":"))
        self.assertTrue(all(r["interface_contract_sha256"] == _sha(canonical) for r in recs))

    def test_interface_feedback_keeps_existing_output_caps(self):
        contract = RP.make_interface_contract(RP._formal_summary(_cex()))
        formal = RP._formal_summary(_cex(FE.UNKNOWN, "interface_mismatch"))
        extra = {"direction": "input", "width": 1, "offset": 0, "upto": 0, "signed": 0}
        formal["candidate_interface"].update({f"extra_port_{i}": dict(extra) for i in range(500)})
        feedback = RP.format_feedback({"passed": True, "stderr": ""}, formal, interface_contract=contract)
        self.assertIn("Interface check: FAILED", feedback)
        self.assertIn("...[truncated]", feedback)
        self.assertLessEqual(len(feedback), RP.VERIFIER_OUTPUT_CHAR_CAP + 20)

    def test_interface_feedback_never_quotes_the_verifier_error_string(self):
        # The verifier's error quotes the REFERENCE's port metadata (D-64 exception, closed by D-66).
        contract = RP.make_interface_contract(RP._formal_summary(_cex()))
        formal = RP._formal_summary(_cex(FE.UNKNOWN, "interface_mismatch"))
        formal["error"] = "reference {'REFERENCE_ONLY_SECRET': 1} != candidate {...}"
        formal["candidate_interface"]["a"]["offset"] = 1
        for kwargs in ({"interface_contract": contract}, {}):
            feedback = RP.format_feedback({"passed": True, "stderr": ""}, formal, **kwargs)
            self.assertIn("Interface check: FAILED", feedback)
            self.assertNotIn("REFERENCE_ONLY_SECRET", feedback)
            self.assertNotIn("reference", feedback.lower())
        with_contract = RP.format_feedback({"passed": True, "stderr": ""}, formal, interface_contract=contract)
        self.assertIn("your candidate declares input, 2 bits, bit indices [2:1]", with_contract)

    def test_interface_violation_lists_missing_and_extra_ports(self):
        contract = RP.make_interface_contract(RP._formal_summary(_cex()))
        cand = {"y": dict(contract["ports"]["y"]),
                "b": {"direction": "input", "width": 1, "offset": 0, "upto": 0, "signed": 0}}
        lines = RP.describe_interface_violation(contract, cand)
        self.assertIn("- a: required input, 2 bits, bit indices [1:0]; your candidate has no such port", lines)
        self.assertIn("- b: not part of the fixed interface; remove this port", lines)
        self.assertEqual(RP.describe_interface_violation(contract, None), [])


class SeedTest(unittest.TestCase):
    def test_seed_formula_is_pinned(self):
        key = "formal-repair-poc/v1 | M1 | qwen | 0 | 1"
        want = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) & 0x7FFFFFFF
        self.assertEqual(RP.derive_seed("M1", "qwen", 0, 1), want)

    def test_seeds_are_stable_and_unique_across_every_component(self):
        self.assertEqual(RP.derive_seed("M1", "qwen", 0, 1), RP.derive_seed("M1", "qwen", 0, 1))
        seeds = {RP.derive_seed(m, mod, t, a)
                 for m in ("M1", "M2") for mod in ("qwen", "other") for t in (0, 1) for a in (1, 2, 3)}
        self.assertEqual(len(seeds), 2 * 2 * 2 * 3)
        self.assertTrue(all(0 <= s < 2 ** 31 for s in seeds))


class TerminalRuleTest(Fixture):
    def test_equivalent_stops_immediately_as_solved(self):
        recs, client, ce = self.trial([FIXED, FIXED, FIXED], [_cex(), _cex(FE.EQUIVALENT)])
        term = recs[-1]
        self.assertEqual((term["terminal_reason"], term["total_attempts"], term["solved_at_attempt"]),
                         (RP.SOLVED, 1, 1))
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(ce.call_count, 2)                 # attempt 0 + attempt 1 only

    def test_cap_exhaustion(self):
        recs, client, _ = self.trial([STILL_WRONG] * 3, [_cex()] * 4)
        self.assertEqual(recs[-1]["terminal_reason"], RP.REPAIR_BUDGET_EXHAUSTED)
        self.assertEqual(recs[-1]["total_attempts"], RP.MAX_REPAIR_ATTEMPTS)
        self.assertEqual(len(client.calls), RP.MAX_REPAIR_ATTEMPTS)
        self.assertEqual([r["attempt"] for r in recs if r["record_type"] == "attempt"], [0, 1, 2, 3])

    def test_compile_failure_consumes_an_attempt_and_is_fed_back(self):
        comp = [{"passed": True, "stderr": ""}, {"passed": False, "stderr": "candidate.v:2: oops"},
                {"passed": True, "stderr": ""}]
        recs, client, _ = self.trial([STILL_WRONG, FIXED], [_cex(), _cex(FE.EQUIVALENT)], comp)
        self.assertEqual((recs[-1]["terminal_reason"], recs[-1]["solved_at_attempt"]), (RP.SOLVED, 2))
        self.assertIn("Compile: FAILED", client.calls[1]["prompt"])
        self.assertIn("candidate.v:2: oops", client.calls[1]["prompt"])

    def test_invalid_model_output(self):
        for bad in ("I cannot help with that.", "```verilog\nmodule other(input a); endmodule\n```"):
            with self.subTest(bad[:20]):
                recs, client, ce = self.trial([bad], [_cex()])
                self.assertEqual(recs[-1]["terminal_reason"], RP.MODEL_OUTPUT_INVALID)
                self.assertEqual(ce.call_count, 1)          # never judged
                self.assertFalse(recs[-2]["candidate"]["extracted"])

    def test_interface_change_retries_and_can_solve(self):
        recs, client, _ = self.trial([STILL_WRONG, FIXED],
            [_cex(), _cex(FE.UNKNOWN, "interface_mismatch"), _cex(FE.EQUIVALENT)])
        self.assertEqual((recs[-1]["terminal_reason"], recs[-1]["solved_at_attempt"]), (RP.SOLVED, 2))
        self.assertEqual(len(client.calls), 2)
        self.assertIn("Interface check: FAILED", client.calls[1]["prompt"])
        self.assertIn("functional correctness is still unknown", client.calls[1]["prompt"])
        self.assertNotIn("scripted", client.calls[1]["prompt"])      # verifier error string stays out
        # The rejected attempt remains UNKNOWN with its original reason, never relabelled PASS/FAIL.
        self.assertEqual((recs[1]["formal"]["result"], recs[1]["formal"]["reason"]),
                         (FE.UNKNOWN, "interface_mismatch"))

    def test_repeated_interface_changes_stop_at_total_cap(self):
        recs, client, _ = self.trial([STILL_WRONG] * 3,
            [_cex()] + [_cex(FE.UNKNOWN, "interface_mismatch") for _ in range(3)])
        self.assertEqual(recs[-1]["terminal_reason"], RP.MODEL_OUTPUT_INVALID)
        self.assertEqual(recs[-1]["total_attempts"], 3)
        self.assertEqual(len(client.calls), 3)

    def test_interface_retry_then_functional_failure_then_solution(self):
        recs, client, _ = self.trial([STILL_WRONG, STILL_WRONG, FIXED],
            [_cex(), _cex(FE.UNKNOWN, "interface_mismatch"), _cex(), _cex(FE.EQUIVALENT)])
        self.assertEqual((recs[-1]["terminal_reason"], recs[-1]["solved_at_attempt"]), (RP.SOLVED, 3))
        self.assertEqual(len(client.calls), 3)
        self.assertIn("NOT EQUIVALENT", client.calls[2]["prompt"])

    def test_parameter_change_remains_terminal(self):
        recs, client, _ = self.trial([STILL_WRONG], [_cex(), _cex(FE.UNKNOWN, "parameter_mismatch")])
        self.assertEqual(recs[-1]["terminal_reason"], RP.MODEL_OUTPUT_INVALID)
        self.assertEqual(len(client.calls), 1)

    def test_interface_retry_does_not_retry_subsequent_solver_failure(self):
        recs, client, _ = self.trial([STILL_WRONG] * 2,
            [_cex(), _cex(FE.UNKNOWN, "interface_mismatch"), _cex(FE.UNKNOWN, "solver_timeout")])
        self.assertEqual(recs[-1]["terminal_reason"], RP.VERIFIER_UNKNOWN)
        self.assertEqual(len(client.calls), 2)

    def test_verifier_unknown_is_terminal(self):
        recs, client, _ = self.trial([STILL_WRONG] * 3, [_cex(), _cex(FE.UNKNOWN, "solver_timeout")])
        self.assertEqual(recs[-1]["terminal_reason"], RP.VERIFIER_UNKNOWN)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(recs[-2]["formal"]["reason"], "solver_timeout")

    def test_start_mutant_must_still_be_a_confirmed_counterexample(self):
        with self.assertRaises(RuntimeError):
            self.trial([FIXED], [_cex(FE.EQUIVALENT)])

    def test_run_trial_needs_an_explicit_client(self):
        with self.assertRaises(ValueError):
            RP.run_trial(self.start(), None, 0, self.root / "work", run_id=RUN_ID)

    def test_records_follow_the_schema(self):
        recs, _, _ = self.trial([STILL_WRONG, FIXED], [_cex(), _cex(), _cex(FE.EQUIVALENT)])
        for r in recs:
            want = RP.ATTEMPT_FIELDS if r["record_type"] == "attempt" else RP.TERMINAL_FIELDS
            self.assertEqual(set(r), want)
            self.assertEqual(r["schema"], RP.SCHEMA)
            self.assertEqual(r["run_id"], RUN_ID)
            json.dumps(r)
        a1 = recs[1]
        self.assertEqual(a1["seed"], RP.derive_seed(MID, "mock-model", 0, 1))
        self.assertEqual(a1["action"], RP.ACTION_REVISE)
        self.assertEqual(a1["telemetry"]["done_reason"], "stop")
        self.assertEqual(a1["formal"]["counterexample"]["inputs"], {"a": "01"})
        self.assertEqual(len({r["interface_contract_sha256"] for r in recs}), 1)
        self.assertRegex(a1["interface_contract_sha256"], r"^[0-9a-f]{64}$")
        self.assertIsNone(recs[0]["seed"])                   # attempt 0: no model call
        self.assertEqual((recs[-1]["total_input_tokens"], recs[-1]["total_output_tokens"]), (200, 80))
        self.assertIn(recs[-1]["terminal_reason"], RP.TERMINAL_REASONS)


class NoLiveCallTest(unittest.TestCase):
    def test_no_model_call_without_live(self):
        with patch.object(RP, "load_accepted_mutations", return_value=[]), \
                patch.object(RP, "dry_run", return_value=[]) as dry, \
                patch.object(RP, "LiveOllamaClient") as live, \
                patch.object(RP, "run_trial") as trial, \
                patch("verilog_pipeline.ask_model", side_effect=AssertionError("model called")), \
                patch("urllib.request.urlopen", side_effect=AssertionError("network used")):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(RP.main([]), 0)
        dry.assert_called_once()
        live.assert_not_called()
        trial.assert_not_called()


class _LiveHarness(Fixture):
    """Shared set-up for the mocked live path (no tests of its own): the model client is a
    MockClient; the compiler, verifier, tool versions and git status are patched."""

    def setUp(self):
        super().setUp()
        self.results, self.work = self.root / "results_out", self.root / "work_out"
        self.client = MockClient([FIXED] * 20)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for name, value in (("RESULTS_DIR", self.results), ("WORK", self.work),
                            ("MUTATION_RECORDS", self.records), ("ROOT", self.root)):
            stack.enter_context(patch.object(RP, name, value))
        stack.enter_context(patch.object(FE, "tool_versions",
                                         return_value={"yosys": "Yosys T", "iverilog": "Icarus T"}))
        stack.enter_context(patch.object(FE, "check_equivalence",
                                         side_effect=lambda *a, **k: self.verdicts.pop(0)))
        stack.enter_context(patch.object(RP, "compile_candidate",
                                         return_value={"passed": True, "stderr": ""}))
        stack.enter_context(patch("verilog_pipeline.ask_model",
                                  side_effect=AssertionError("real model called")))
        stack.enter_context(patch("urllib.request.urlopen",
                                  side_effect=AssertionError("network used")))
        self.live = stack.enter_context(patch.object(RP, "LiveOllamaClient",
                                                     side_effect=self._make_client))
        # Git status of the tracked worktree: clean unless a test says otherwise.
        self.git = stack.enter_context(patch.object(RP, "tracked_changes", return_value=[]))
        self.verdicts = [_cex(), _cex(FE.EQUIVALENT)] * 5

    def _make_client(self):
        # Provenance must exist before the first model call is even possible.
        self.assertTrue((self.results / self.run_id / RP.CONFIG_FILE).is_file())
        return self.client

    def main(self, argv):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return RP.main(argv)

    def assert_nothing_happened(self, load):
        load.assert_not_called()
        self.live.assert_not_called()
        self.assertFalse(self.results.exists())
        self.assertFalse(self.work.exists())


class LiveRunProvenanceTest(_LiveHarness):
    """--live needs a clean tracked worktree, a safe --run-id and a fresh, immutable output
    directory."""

    def test_live_without_run_id_fails_before_any_client(self):
        with patch.object(RP, "load_accepted_mutations") as load, self.assertRaises(SystemExit):
            self.main(["--live"])
        self.live.assert_not_called()
        load.assert_not_called()
        self.assertFalse(self.results.exists())

    def test_invalid_run_ids_fail_before_any_client(self):
        for bad in ("", "a/b", "../escape", "a b", "x;rm", ".", "..", "dryrun", "é", "x" * 65):
            with self.subTest(bad), self.assertRaises(SystemExit):
                self.main(["--live", "--run-id", bad])
        self.live.assert_not_called()
        self.assertFalse(self.results.exists())

    def test_valid_run_ids(self):
        for ok in ("run-2026.09.30_a", "A1", "x" * 64):
            self.assertEqual(RP.validate_run_id(ok), ok)

    def test_trials_must_be_positive(self):
        with self.assertRaises(SystemExit):
            self.main(["--live", "--run-id", "r1", "--trials", "0"])
        self.live.assert_not_called()

    def test_existing_run_output_is_refused_not_appended(self):
        self.run_id = "r1"
        self.assertEqual(self.main(["--live", "--run-id", "r1"]), 0)
        traj = self.results / "r1" / RP.TRAJECTORY_FILE
        before = traj.read_bytes()
        self.live.reset_mock()
        self.assertEqual(self.main(["--live", "--run-id", "r1"]), 2)
        self.live.assert_not_called()
        self.assertEqual(traj.read_bytes(), before)

    def test_existing_work_dir_alone_is_refused(self):
        (self.work / "r2").mkdir(parents=True)
        self.assertEqual(self.main(["--live", "--run-id", "r2"]), 2)
        self.live.assert_not_called()
        self.assertFalse((self.results / "r2").exists())

    def test_every_record_carries_the_run_id_and_config_is_compact(self):
        self.run_id = "prov-1"
        self.assertEqual(self.main(["--live", "--run-id", "prov-1", "--trials", "2"]), 0)
        out = self.results / "prov-1"
        recs = [json.loads(l) for l in (out / RP.TRAJECTORY_FILE).read_text().splitlines()]
        self.assertEqual(sum(r["record_type"] == "terminal" for r in recs), 2)   # 1 mutant x 2
        self.assertTrue(all(r["run_id"] == "prov-1" for r in recs))
        self.assertEqual(sorted({r["trial_id"] for r in recs}), [0, 1])
        self.assertTrue((self.work / "prov-1" / MID / "trial1").is_dir())
        cfg_text = (out / RP.CONFIG_FILE).read_text()
        cfg = json.loads(cfg_text)
        self.assertEqual(cfg["run_id"], "prov-1")
        self.assertEqual(cfg["mutations"][0]["golden_sha256"], _sha(GOLDEN))
        self.assertEqual(cfg["mutations"][0]["start_mutant_sha256"], _sha(MUTANT))
        self.assertEqual(cfg["policy"]["max_repair_attempts"], 3)
        self.assertEqual(cfg["schema"], "formal_repair_poc/config/v2")
        self.assertEqual(cfg["record_schema"], "formal_repair_poc/v2")
        self.assertEqual(cfg["policy"]["version"], RP.POLICY_VERSION)
        self.assertIn("within total cap", cfg["policy"]["interface_mismatch"])
        self.assertEqual(cfg["policy"]["parameter_mismatch"], "MODEL_OUTPUT_INVALID (terminal)")
        self.assertEqual(cfg["prompt"]["version"], RP.PROMPT_VERSION)
        self.assertFalse(cfg["seed"]["includes_run_id"])
        self.assertEqual(cfg["verifier"]["yosys"], "Yosys T")
        self.assertEqual(set(cfg["model"]), {"name", "temperature", "num_predict", "endpoint"})
        for banned in ("GOLDEN_ONLY_MARKER", "assign y", "module m", "You are repairing"):
            self.assertNotIn(banned, cfg_text)

    def test_seed_is_independent_of_the_run_id(self):
        seeds = []
        for rid in ("rep-a", "rep-b"):
            self.run_id = rid
            self.client.calls.clear()
            self.main(["--live", "--run-id", rid])
            seeds.append([c["seed"] for c in self.client.calls])
        self.assertEqual(seeds[0], seeds[1])
        self.assertTrue(seeds[0])

    def test_new_v2_run_preserves_existing_v1_output(self):
        old = self.results / "qwen25coder7b-t0-poc-r1"
        old.mkdir(parents=True)
        record = old / RP.TRAJECTORY_FILE
        record.write_text('{"schema":"formal_repair_poc/v1","historical":true}\n')
        before = record.read_bytes()
        self.run_id = "qwen25coder7b-t0-poc-r2"
        self.assertEqual(self.main(["--live", "--run-id", self.run_id]), 0)
        self.assertEqual(record.read_bytes(), before)
        self.assertTrue((self.results / self.run_id / RP.TRAJECTORY_FILE).is_file())

    def test_dirty_tracked_worktree_refuses_before_anything(self):
        self.git.return_value = [" M docs/current_state.md", "M  verilog_eval_demo/x.py"]
        with patch.object(RP, "load_accepted_mutations") as load:
            self.assertEqual(self.main(["--live", "--run-id", "dirty-1"]), 2)
        self.assert_nothing_happened(load)

    def test_unreadable_git_status_refuses(self):
        self.git.return_value = None
        with patch.object(RP, "load_accepted_mutations") as load:
            self.assertEqual(self.main(["--live", "--run-id", "nogit-1"]), 2)
        self.assert_nothing_happened(load)

    def test_clean_tracked_worktree_proceeds_and_is_recorded(self):
        self.run_id = "clean-1"
        self.assertEqual(self.main(["--live", "--run-id", "clean-1"]), 0)
        self.live.assert_called_once()
        cfg = json.loads((self.results / "clean-1" / RP.CONFIG_FILE).read_text())
        self.assertIs(cfg["code"]["tracked_changes"], False)

    def test_dry_run_ignores_git_state(self):
        self.git.return_value = [" M docs/current_state.md"]
        self.assertEqual(self.main([]), 0)
        self.git.assert_not_called()

    def test_dry_run_writes_no_trajectory_jsonl(self):
        self.assertEqual(self.main([]), 0)
        self.live.assert_not_called()
        self.assertEqual(list(self.results.rglob("*.jsonl")) if self.results.exists() else [], [])
        self.assertFalse(self.results.exists())
        self.assertTrue((self.work / RP.DRYRUN_DIR / MID / "prompt_attempt1.txt").is_file())


@unittest.skipUnless(HAVE_GIT, "git not installed")
class RealGitGuardTest(_LiveHarness):
    """The guard against a real temporary git repository (the fixture root)."""

    def setUp(self):
        super().setUp()
        self.git.side_effect = REAL_TRACKED_CHANGES      # real `git status`, on RP.ROOT
        self.g("init", "-q")
        self.g("add", "-A")
        self.g("commit", "-q", "-m", "fixture")
        (self.root / "ledger.inspect.ndjson").write_text("{}\n")   # untracked, like the ledger

    def g(self, *args):
        import subprocess
        subprocess.run(["git", "-c", "user.email=t@example.invalid", "-c", "user.name=t",
                        "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True,
                       capture_output=True)

    def test_untracked_only_does_not_trigger_the_guard(self):
        self.assertEqual(REAL_TRACKED_CHANGES(self.root), [])
        self.run_id = "untracked-ok"
        self.assertEqual(self.main(["--live", "--run-id", "untracked-ok"]), 0)
        cfg = json.loads((self.results / "untracked-ok" / RP.CONFIG_FILE).read_text())
        self.assertIs(cfg["code"]["tracked_changes"], False)
        self.assertRegex(cfg["code"]["head"], r"^[0-9a-f]{40}$")

    def test_modified_staged_and_deleted_tracked_files_are_detected(self):
        (self.root / "gold" / "m.v").write_text(GOLDEN + "// edit\n")
        self.assertEqual(REAL_TRACKED_CHANGES(self.root), [" M gold/m.v"])   # positional code kept
        with patch.object(RP, "load_accepted_mutations") as load:
            self.assertEqual(self.main(["--live", "--run-id", "dirty-real"]), 2)
        self.assert_nothing_happened(load)
        self.g("checkout", "--", "gold/m.v")
        (self.root / "new.v").write_text("module n; endmodule\n")
        self.g("add", "new.v")                                     # staged new file
        self.assertEqual(REAL_TRACKED_CHANGES(self.root), ["A  new.v"])
        self.g("reset", "-q", "new.v")
        (self.root / "records.jsonl").unlink()                    # deleted tracked file
        self.assertEqual(REAL_TRACKED_CHANGES(self.root), [" D records.jsonl"])

    def test_not_a_repository_is_unknown(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(REAL_TRACKED_CHANGES(pathlib.Path(t)))


@unittest.skipUnless(HAVE_TOOLS, "yosys/iverilog/vvp not installed")
class EndToEndMockModelTest(Fixture):
    """Real compiler + real verifier, mocked model: the loop closes on EQUIVALENT."""

    def test_real_verifier_solves_with_a_correct_mock_repair(self):
        client = MockClient([STILL_WRONG, FIXED])
        recs = RP.run_trial(self.start(), client, 0, self.root / "work", run_id=RUN_ID,
                            model="mock-model")
        self.assertEqual([r["formal"]["result"] for r in recs if r["record_type"] == "attempt"],
                         [FE.COUNTEREXAMPLE, FE.COUNTEREXAMPLE, FE.EQUIVALENT])
        self.assertTrue(all(r["formal"]["replay_confirmed"] for r in recs[:2]))
        self.assertEqual((recs[-1]["terminal_reason"], recs[-1]["solved_at_attempt"]), (RP.SOLVED, 2))
        self.assertNotIn("GOLDEN_ONLY_MARKER", "".join(c["prompt"] for c in client.calls))

    def test_real_verifier_rejects_drift_then_checks_logic_before_solving(self):
        # An independent tiny fixture exercises the real nonzero-index contract guard.
        gold = "module m(input [2:1] a, output y); assign y = a[1] & a[2]; endmodule\n"
        mutant = "module m(input [2:1] a, output y); assign y = a[1] | a[2]; endmodule\n"
        (self.root / "gold" / "m.v").write_text(gold)
        (self.root / "mut" / f"{MID}.v").write_text(mutant)
        rec = self.accepted()
        rec["golden"].update(sha256_pinned=_sha(gold), sha256_observed=_sha(gold))
        rec["candidate"]["sha256"] = _sha(mutant)
        rec["edits"] = [{"old": "a[1] & a[2]", "new": "a[1] | a[2]", "count": 1}]
        self.write_records([rec])
        invalid = "module m(input [1:0] a, output y); assign y = a[0] | a[1]; endmodule"
        client = MockClient([invalid, mutant, gold])
        recs = RP.run_trial(self.start(), client, 0, self.root / "work", run_id=RUN_ID,
                            model="mock-model")
        attempts = recs[:-1]
        self.assertEqual([r["formal"]["result"] for r in attempts],
                         [FE.COUNTEREXAMPLE, FE.UNKNOWN, FE.COUNTEREXAMPLE, FE.EQUIVALENT])
        self.assertEqual(attempts[1]["formal"]["reason"], "interface_mismatch")
        self.assertIsNone(attempts[1]["formal"]["output_bits_compared"])
        self.assertTrue(attempts[2]["formal"]["replay_confirmed"])
        self.assertEqual((recs[-1]["terminal_reason"], recs[-1]["solved_at_attempt"]), (RP.SOLVED, 3))
        self.assertEqual(len(client.calls), 3)
        retry = client.calls[1]["prompt"]
        self.assertIn("- a: input, 2 bits, bit indices [2:1]", retry)            # fixed contract
        self.assertIn("Differences from the fixed interface:", retry)
        self.assertIn("your candidate declares input, 2 bits, bit indices [1:0]", retry)
        self.assertNotIn("reference {", retry)                                   # real verifier text


if __name__ == "__main__":
    unittest.main()
