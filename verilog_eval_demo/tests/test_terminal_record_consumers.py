"""Regression tests: every consumer of trajectory.jsonl must ignore terminal events.

The live validation run crashed here. run_ace_loop began writing terminal records;
the tests were updated to filter them, validate_live.py was not, and its reporter
died on a record with no `coordinator_action`. Worse latent case: extract_features
would have ingested a terminal record as a bogus compile_error row -- a silent,
plausible-looking garbage trial in the reward model's training set.
"""
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import extract_features                              # noqa: E402
import validate_live                                 # noqa: E402
from ace import schema, trajectory                   # noqa: E402

# Fixtures are built FROM the frozen contract, so they cannot drift out of it as the
# schema evolves -- a new required field shows up here as a None rather than as a
# mysterious test failure.
def _skeleton(required):
    return {k: None for k in required}


from ace.seeds import SEED_SCHEME_VERSION  # noqa: E402

CTX = {**_skeleton(schema.CONTEXT_REQUIRED), "schema_version": 1,
       "current_rung": 0, "highest_rung_reached": 0, "iteration": 1,
       "base_seed": 0, "seed_scheme_version": SEED_SCHEME_VERSION,
       "action_invocations": {}}

ITER = {
    **_skeleton(schema.ITERATION_REQUIRED),
    "record_type": "iteration", "problem_id": "P", "run_id": "r", "seed": 0,
    "trajectory_schema_version": schema.VERSION,
    "base_seed": 0, "seed_scheme_version": SEED_SCHEME_VERSION,
    "iteration": 1, "model": "m", "arm": "escalate", "trial_number": 1,
    "coordinator_action": "initial_generation", "coordinator_reason": "no candidate yet",
    "coordinator_signals": {}, "current_rung": 0, "terminate": False,
    "context_fields_supplied": [], "context_before": dict(CTX), "context_after": dict(CTX),
    "context_delta_evaluation": {},
    "generation_attempts": [], "generation_calls": [], "generation_seed": 0,
    "generation_temperature": 0.0, "action_detail": {},
    "duplicate_generations_this_iteration": 0,
    "candidate_path": "c1.v", "candidate_hash": "h", "candidate_hash_norm": "h",
    "compile_ok": True, "compile_output": "", "compile_latency_s": 0.1,
    "sim_ran": True, "sim_timed_out": False,
    "sim_output": "Mismatches: 5 in 100 samples\n", "sim_latency_s": 0.1,
    "pass": False, "mismatches": 5, "mismatch_total": 100,
    "metric": {"tier_name": "FUNCTIONAL", "mismatch_frac": 0.05},
    "verifier_output_bounded": "x", "verifier_output_bounded_chars": 1,
    "verifier_output_raw_chars": 1,
}
# `arm`/`trial_number` are legacy-corpus keys the extractor expects; they are not part
# of the ACE iteration contract, so strip them before any contract assertion.
ITER_CONTRACT = {k: v for k, v in ITER.items()
                 if k in schema.ITERATION_REQUIRED | schema.ITERATION_OPTIONAL}

TERM = {
    **_skeleton(schema.TERMINAL_REQUIRED),
    "record_type": "termination", "problem_id": "P", "run_id": "r", "seed": 0,
    "trajectory_schema_version": schema.VERSION,
    "base_seed": 0, "seed_scheme_version": SEED_SCHEME_VERSION,
    "action_invocations": {},
    "iteration": 1, "terminate": True, "iterations_run": 1,
    "termination_reason": "saturated(no_improvement_streak=5>=n=5)", "solved": False,
    "best_metric": {"tier_name": "FUNCTIONAL", "mismatch_frac": 0.05},
    "best_candidate_path": "c1.v", "no_improvement_streak": 5,
    "attempted_candidates": 1, "distinct_normalised_candidates": 1,
    "current_rung": 2, "highest_rung_reached": 2,
    "duplicate_generations": 0, "diversity_retries": 0, "action_exhausted": False,
    "failed_generation": None, "context_final": dict(CTX),
}


def write(dirpath, records):
    p = pathlib.Path(dirpath) / "trajectory.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in records))
    return p


class LoaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.p = write(self.tmp.name, [ITER, TERM])

    def test_iterations_excludes_the_terminal(self):
        self.assertEqual(len(trajectory.read_records(self.p)), 2)
        self.assertEqual(len(trajectory.iterations(self.p)), 1)
        self.assertEqual(trajectory.candidate_count(self.p), 1)

    def test_terminal_is_found(self):
        self.assertEqual(trajectory.terminal(self.p)["termination_reason"],
                         TERM["termination_reason"])

    def test_legacy_records_without_record_type_count_as_iterations(self):
        legacy = {k: v for k, v in ITER.items() if k != "record_type"}
        p = write(self.tmp.name, [legacy, legacy])
        self.assertEqual(trajectory.candidate_count(p), 2)


class ExtractFeaturesTest(unittest.TestCase):
    def test_terminal_records_are_not_extracted_as_trials(self):
        """A terminal record has no compile_ok, so extract() would have called it a
        compile_error -- a silent garbage row in the training set."""
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name) / "seed0" / "escalate" / "P"
        root.mkdir(parents=True)
        write(root, [ITER, TERM])
        got = list(extract_features.iter_records(pathlib.Path(tmp.name)))
        self.assertEqual(len(got), 1, "terminal record leaked into feature extraction")
        self.assertEqual(got[0][2]["record_type"], "iteration")

    def test_a_terminal_record_would_otherwise_look_like_a_compile_error(self):
        """Proves the danger is real, not theoretical."""
        self.assertEqual(extract_features.extract(TERM)["stage"], "compile_error")


class ValidateLiveTest(unittest.TestCase):
    """The exact crash: the reporter must survive a trajectory with a terminal event."""

    def test_check_terminal_passes_on_a_well_formed_trajectory(self):
        results = validate_live.check_terminal(
            [ITER_CONTRACT, TERM], [ITER_CONTRACT], TERM,
            {"termination_reason": TERM["termination_reason"]})
        failed = [(n, d) for n, ok, d in results if not ok]
        self.assertEqual(failed, [], f"unexpected failures: {failed}")

    def test_check_terminal_catches_a_missing_terminal(self):
        results = validate_live.check_terminal([ITER_CONTRACT], [ITER_CONTRACT], None, {})
        self.assertTrue(any(not ok for _, ok, _ in results))

    def test_check_terminal_catches_a_non_monotonic_rung(self):
        a = dict(ITER_CONTRACT, iteration=1, current_rung=2)
        b = dict(ITER_CONTRACT, iteration=2, current_rung=1)      # rung went DOWN
        results = validate_live.check_terminal([a, b, TERM], [a, b], TERM,
                                               {"termination_reason": TERM["termination_reason"]})
        mono = [ok for n, ok, _ in results if "monotonic" in n]
        self.assertEqual(mono, [False])

    def _attempt(self, action, diversity_retry=False):
        return {"attempt": 1, "action": action, "rung": 1, "seed": 1, "temperature": 0.0,
                "action_invocation_index": 1, "retry_index": 0, "seed_provenance": [],
                "diversity_retry": diversity_retry, "candidate_hash": "h",
                "candidate_hash_norm": "h", "duplicate": False, "calls": []}

    def test_check_terminal_catches_a_repeated_rung_entry_action(self):
        """Entering a rung twice is a monotonicity violation; a diversity retry is not
        (D-28 spends the retry on the entry action deliberately)."""
        a = dict(ITER_CONTRACT, iteration=1, current_rung=1,
                 generation_attempts=[self._attempt("reset_resample")])
        b = dict(ITER_CONTRACT, iteration=2, current_rung=1,
                 generation_attempts=[self._attempt("reset_resample")])
        results = validate_live.check_terminal([a, b, TERM], [a, b], TERM,
                                               {"termination_reason": TERM["termination_reason"]})
        once = [ok for n, ok, _ in results if "once on entry" in n]
        self.assertEqual(once, [False], "a repeated rung ENTRY was not caught")

    def test_a_diversity_retry_on_the_entry_action_is_not_flagged(self):
        """The D-28 behaviour must pass: entry once, plus one retry using that action."""
        a = dict(ITER_CONTRACT, iteration=1, current_rung=2,
                 generation_attempts=[self._attempt("reason_then_generate")])
        b = dict(ITER_CONTRACT, iteration=2, current_rung=2,
                 generation_attempts=[self._attempt("reason_then_generate",
                                                    diversity_retry=True)])
        term = dict(TERM, diversity_retries=1)
        results = validate_live.check_terminal([a, b, term], [a, b], term,
                                               {"termination_reason": term["termination_reason"]})
        failed = [(n, d) for n, ok, d in results if not ok]
        self.assertEqual(failed, [], f"D-28 behaviour was flagged: {failed}")

    def test_check_terminal_catches_a_retry_that_is_not_an_entry_action(self):
        """Option (c) requires the retry to use an entry action, never the steady one."""
        a = dict(ITER_CONTRACT, iteration=1, current_rung=2,
                 generation_attempts=[self._attempt("repair_in_place",
                                                    diversity_retry=True)])
        term = dict(TERM, diversity_retries=1)
        results = validate_live.check_terminal([a, term], [a], term,
                                               {"termination_reason": term["termination_reason"]})
        entry = [ok for n, ok, _ in results if "diversity retry used" in n]
        self.assertEqual(entry, [False])

    def test_token_table_survives_records_without_calls(self):
        rows, total = validate_live.token_table([ITER_CONTRACT])
        self.assertEqual(rows, [])
        self.assertEqual(total, 0)


if __name__ == "__main__":
    unittest.main()
