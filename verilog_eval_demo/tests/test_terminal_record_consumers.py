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
from ace import trajectory                           # noqa: E402

ITER = {
    "record_type": "iteration", "problem_id": "P", "arm": "escalate", "seed": 0,
    "trial_number": 1, "iteration": 1, "coordinator_action": "initial_generation",
    "coordinator_reason": "no candidate yet", "current_rung": 0,
    "compile_ok": True, "compile_output": "", "sim_ran": True, "sim_timed_out": False,
    "sim_output": "Mismatches: 5 in 100 samples\n", "pass": False,
    "mismatches": 5, "mismatch_total": 100,
    "metric": {"tier_name": "FUNCTIONAL", "mismatch_frac": 0.05},
    "candidate_path": "c1.v", "generation_calls": [], "context_after": {},
}
TERM = {
    "record_type": "termination", "problem_id": "P", "iteration": 1, "terminate": True,
    "termination_reason": "saturated(no_improvement_streak=5>=n=5)", "solved": False,
    "best_metric": {"tier_name": "FUNCTIONAL", "mismatch_frac": 0.05},
    "best_candidate_path": "c1.v", "attempted_candidates": 1,
    "distinct_normalised_candidates": 1, "no_improvement_streak": 5,
    "current_rung": 2, "highest_rung_reached": 2, "context_final": {},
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
            [ITER, TERM], [ITER], TERM,
            {"termination_reason": TERM["termination_reason"]})
        failed = [(n, d) for n, ok, d in results if not ok]
        self.assertEqual(failed, [], f"unexpected failures: {failed}")

    def test_check_terminal_catches_a_missing_terminal(self):
        results = validate_live.check_terminal([ITER], [ITER], None, {})
        self.assertTrue(any(not ok for _, ok, _ in results))

    def test_check_terminal_catches_a_non_monotonic_rung(self):
        a = dict(ITER, iteration=1, current_rung=2)
        b = dict(ITER, iteration=2, current_rung=1)      # rung went DOWN
        results = validate_live.check_terminal([a, b, TERM], [a, b], TERM,
                                               {"termination_reason": TERM["termination_reason"]})
        mono = [ok for n, ok, _ in results if "monotonic" in n]
        self.assertEqual(mono, [False])

    def test_check_terminal_catches_a_repeated_rung_entry_action(self):
        a = dict(ITER, iteration=1, coordinator_action="reset_resample", current_rung=1)
        b = dict(ITER, iteration=2, coordinator_action="reset_resample", current_rung=1)
        results = validate_live.check_terminal([a, b, TERM], [a, b], TERM,
                                               {"termination_reason": TERM["termination_reason"]})
        once = [ok for n, ok, _ in results if "at most once" in n]
        self.assertEqual(once, [False])

    def test_token_table_survives_records_without_calls(self):
        rows, total = validate_live.token_table([ITER])
        self.assertEqual(rows, [])
        self.assertEqual(total, 0)


if __name__ == "__main__":
    unittest.main()
