"""The frozen trajectory schema, version 3.

These tests are the contract. The reward model's training set will be built from
trajectories written against them, so a silent field change would split the corpus
into incompatible halves with nothing failing. If one of these fails, either the
change is a mistake or TRAJECTORY_SCHEMA_VERSION must be bumped deliberately.
"""
import pathlib
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run_ace_loop as loop                        # noqa: E402
from ace import schema, trajectory                 # noqa: E402
from ace import termination as T                   # noqa: E402
from ace.context import AgentContext               # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402
from tests.test_ace_loop import (                  # noqa: E402
    MODULE, REFLECTION_JSON, TELEM, HarnessTestCase,
    verify_compile_fail, verify_functional, verify_pass, verify_timeout,
)


class VersionPinTest(unittest.TestCase):
    def test_version_is_pinned_at_three(self):
        """v3 adds telemetry's `done_reason` (D-43, the num_predict cap) and is
        otherwise identical to v2: same sampling, same seed scheme. Unlike v1->v2,
        a v2 and a v3 run ARE policy-comparable -- this bump is telemetry-only, so
        seed scheme v2 is deliberately NOT bumped alongside it."""
        self.assertEqual(schema.VERSION, 3)
        self.assertEqual(loop.TRAJECTORY_SCHEMA_VERSION, schema.VERSION)
        from ace.seeds import SEED_SCHEME_VERSION
        self.assertEqual(SEED_SCHEME_VERSION, 2)

    def test_record_type_constants(self):
        self.assertEqual(schema.RECORD_TYPE_ITERATION, "iteration")
        self.assertEqual(schema.RECORD_TYPE_TERMINATION, "termination")

    def test_required_and_optional_never_overlap(self):
        for name in ("ITERATION", "TERMINAL", "CONTEXT", "TELEMETRY", "DECISION",
                     "GENERATION_ATTEMPT"):
            req = getattr(schema, f"{name}_REQUIRED")
            opt = getattr(schema, f"{name}_OPTIONAL")
            self.assertEqual(req & opt, frozenset(), f"{name}: a field is both")


class ContractTest(HarnessTestCase):
    """Exercised across every outcome: pass, compile failure, mismatch, timeout."""

    def _all(self):
        _, recs, run_dir = self._run(
            [verify_compile_fail(), verify_functional(), verify_timeout(), verify_pass()],
            termination=T.FixedBudget(4))
        return recs, self.terminal, run_dir

    def assert_contract(self, record, required, optional, label):
        missing, unexpected = schema.check(record, required, optional)
        self.assertEqual(missing, set(), f"{label}: missing {sorted(missing)}")
        self.assertEqual(unexpected, set(), f"{label}: unexpected {sorted(unexpected)}")

    # ---- 1. iteration records ------------------------------------------------
    def test_iteration_records_match_the_contract(self):
        recs, _, _ = self._all()
        self.assertGreaterEqual(len(recs), 4)
        for r in recs:
            self.assert_contract(r, schema.ITERATION_REQUIRED, schema.ITERATION_OPTIONAL,
                                 f"iteration {r['iteration']}")

    def test_a_passing_iteration_omits_only_the_reflection_fields(self):
        _, recs, _ = self._run([verify_pass()])
        extra = set(recs[0]) - set(schema.ITERATION_REQUIRED)
        self.assertTrue(extra <= set(schema.ITERATION_OPTIONAL))
        self.assertNotIn("reflection", recs[0])      # no reflection after a pass

    def test_every_iteration_record_has_an_evaluated_candidate(self):
        """The invariant the whole schema rests on."""
        recs, _, run_dir = self._all()
        for r in recs:
            self.assertEqual(r["record_type"], "iteration")
            self.assertIsNotNone(r["candidate_path"])
            self.assertIsNotNone(r["metric"])
        files = sorted((run_dir / "P" / "candidates").glob("iter_*.v"))
        self.assertEqual(len(files), len(recs))

    # ---- 2. terminal records -------------------------------------------------
    def test_terminal_record_matches_the_contract(self):
        _, term, _ = self._all()
        self.assert_contract(term, schema.TERMINAL_REQUIRED, schema.TERMINAL_OPTIONAL,
                             "terminal")

    # ---- 3. context before / after -------------------------------------------
    def test_context_before_and_after_match_the_contract(self):
        recs, term, _ = self._all()
        for r in recs:
            for which in ("context_before", "context_after"):
                self.assert_contract(r[which], schema.CONTEXT_REQUIRED,
                                     schema.CONTEXT_OPTIONAL, f"{which} it{r['iteration']}")
        self.assert_contract(term["context_final"], schema.CONTEXT_REQUIRED,
                             schema.CONTEXT_OPTIONAL, "context_final")

    def test_context_schema_version_is_pinned(self):
        recs, _, _ = self._all()
        self.assertEqual(recs[0]["context_before"]["schema_version"], 1)  # AgentContext

    def test_seed_provenance_matches_the_contract(self):
        recs, _, _ = self._all()
        provs = [pv for r in recs for a in r["generation_attempts"]
                 for pv in a["seed_provenance"]]
        provs += [r["reflection_seed_provenance"] for r in recs
                  if r.get("reflection_seed_provenance")]
        self.assertTrue(provs)
        for pv in provs:
            self.assert_contract(pv, schema.SEED_PROVENANCE_REQUIRED,
                                 schema.SEED_PROVENANCE_OPTIONAL, "seed provenance")

    # ---- 4. model-call telemetry ---------------------------------------------
    def test_every_model_call_matches_the_telemetry_contract(self):
        recs, _, _ = self._all()
        calls = [c for r in recs for c in (r.get("generation_calls") or [])]
        calls += [r["reflection_call"] for r in recs if r.get("reflection_call")]
        calls += [c for r in recs for a in r["generation_attempts"] for c in a["calls"]]
        self.assertTrue(calls)
        for c in calls:
            self.assert_contract(c, schema.TELEMETRY_REQUIRED, schema.TELEMETRY_OPTIONAL,
                                 f"call {c.get('call_type')}")

    # ---- 5. coordinator decisions --------------------------------------------
    def test_coordinator_decision_matches_the_contract(self):
        ctx = AgentContext(problem_id="P", spec="s", interface="i")
        c = Coordinator(ctx, termination=T.Saturation(), action_policy=LadderPolicy())
        self.assert_contract(c.decide().to_log(), schema.DECISION_REQUIRED,
                             schema.DECISION_OPTIONAL, "decision")

    def test_decision_fields_are_a_subset_of_the_iteration_contract(self):
        """Decisions are spread into iteration records, so they must not introduce
        a field the iteration contract does not know about."""
        self.assertTrue(set(schema.DECISION_REQUIRED) <= set(schema.ITERATION_REQUIRED))

    # ---- generation attempts --------------------------------------------------
    def test_generation_attempts_match_the_contract(self):
        recs, _, _ = self._all()
        atts = [a for r in recs for a in r["generation_attempts"]]
        self.assertTrue(atts)
        for a in atts:
            self.assert_contract(a, schema.GENERATION_ATTEMPT_REQUIRED,
                                 schema.GENERATION_ATTEMPT_OPTIONAL, "attempt")


if __name__ == "__main__":
    unittest.main()
