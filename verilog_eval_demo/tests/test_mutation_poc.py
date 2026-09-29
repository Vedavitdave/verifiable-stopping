"""Mutation-pilot manifest and replacement logic (mutation_poc.py, D-50).

No EDA tools and no OpenCores files needed: everything here is the pure logic
that decides what a mutant IS and whether a verifier result is acceptable. The
verifier itself is covered by test_formal_equivalence.py; the real mutants are
produced and judged by the CLI, not by these tests.
"""
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import formal_equivalence as FE  # noqa: E402
import mutation_poc as MP        # noqa: E402

REPO = pathlib.Path(__file__).resolve().parents[2]


def _result(result, replay=None):
    return FE.EquivalenceResult(
        result=result, reason="tool_error" if result == FE.UNKNOWN else None, error=None, top="m",
        reference={"path": "r", "sha256": None}, candidate={"path": "c", "sha256": None},
        parameter_overrides={}, expected_parameters=None,
        tool={"yosys": None, "iverilog": None, "flow": FE.FLOW},
        timeout_s={"solver": 60, "wall": 120}, output_dir="o", replay=replay)


class ApplyEditsTest(unittest.TestCase):
    def test_single_exact_replacement(self):
        out, counts = MP.apply_edits("a = x ^ y;", [{"old": "^", "new": "|", "count": 1}])
        self.assertEqual((out, counts), ("a = x | y;", [1]))

    def test_count_must_match_exactly(self):
        for text in ("no anchor here", "^ and ^"):
            with self.assertRaises(MP.MutationError) as cm:
                MP.apply_edits(text, [{"old": "^", "new": "|", "count": 1}])
            self.assertEqual(cm.exception.reason, "replacement_count_mismatch")

    def test_multi_occurrence_count_is_honoured(self):
        out, counts = MP.apply_edits("^ and ^", [{"old": "^", "new": "|", "count": 2}])
        self.assertEqual((out, counts), ("| and |", [2]))

    def test_edits_apply_simultaneously_so_a_swap_works(self):
        # Sequential replacement would turn "i1 i2" into "i1 i1"; simultaneous gives the swap.
        edits = [{"old": "i1", "new": "i2", "count": 1}, {"old": "i2", "new": "i1", "count": 1}]
        self.assertEqual(MP.apply_edits("z=i1; w=i2;", edits)[0], "z=i2; w=i1;")

    def test_overlapping_edits_are_rejected(self):
        edits = [{"old": "abc", "new": "X", "count": 1}, {"old": "bcd", "new": "Y", "count": 1}]
        with self.assertRaises(MP.MutationError) as cm:
            MP.apply_edits("abcd", edits)
        self.assertEqual(cm.exception.reason, "overlapping_edits")

    def test_edits_that_change_nothing_are_rejected(self):
        with self.assertRaises(MP.MutationError) as cm:
            MP.apply_edits("aa", [{"old": "a", "new": "a", "count": 2}])
        self.assertEqual(cm.exception.reason, "no_change")

    def test_mutation_error_reasons_are_closed(self):
        with self.assertRaises(ValueError):
            MP.MutationError("made_up", "x")


class ManifestTest(unittest.TestCase):
    def test_shipped_manifest_is_valid(self):
        MP.validate_manifest(MP.MANIFEST, MP.GOLDEN)
        self.assertTrue(2 <= len(MP.MANIFEST) <= 4)
        self.assertEqual({m["module"] for m in MP.MANIFEST}, {"mux4to1", "gray2bin"})

    def test_golden_pins_match_the_validated_formal_poc_references(self):
        recs = [json.loads(l) for l in
                (REPO / "results" / "formal_poc" / "records.jsonl").read_text().splitlines()]
        validated = {r["module"]: r["reference"]["sha256"] for r in recs}
        for module, g in MP.GOLDEN.items():
            self.assertEqual(g["sha256"], validated[module], module)
            params = {r["module"]: r["params_expected"] for r in recs}[module]
            self.assertEqual(g["params"], params, module)

    def test_manifest_rejections(self):
        bad_cases = {
            "duplicate id": lambda m: m.append(copy.deepcopy(m[0])),
            "unknown category": lambda m: m[0].update(category="made_up"),
            "unknown module": lambda m: m[0].update(module="nope"),
            "zero count": lambda m: m[0]["edits"][0].update(count=0),
            "bool count": lambda m: m[0]["edits"][0].update(count=True),
            "no-op edit": lambda m: m[0]["edits"][0].update(new=m[0]["edits"][0]["old"]),
            "empty old": lambda m: m[0]["edits"][0].update(old=""),
            "no edits": lambda m: m[0].update(edits=[]),
            "bad id": lambda m: m[0].update(id="has space"),
        }
        for label, mutate in bad_cases.items():
            manifest = copy.deepcopy(MP.MANIFEST)
            mutate(manifest)
            with self.subTest(label), self.assertRaises(ValueError):
                MP.validate_manifest(manifest, MP.GOLDEN)
        golden = copy.deepcopy(MP.GOLDEN)
        golden["mux4to1"]["sha256"] = "not-a-hash"
        with self.assertRaises(ValueError):
            MP.validate_manifest(MP.MANIFEST, golden)

    def test_mutation_key_is_stable_and_content_sensitive(self):
        m = MP.MANIFEST[0]
        k = MP.mutation_key("a" * 64, m)
        self.assertEqual(k, MP.mutation_key("a" * 64, copy.deepcopy(m)))
        self.assertNotEqual(k, MP.mutation_key("b" * 64, m))
        m2 = copy.deepcopy(m)
        m2["edits"][0]["new"] += " "
        self.assertNotEqual(k, MP.mutation_key("a" * 64, m2))


class DecideTest(unittest.TestCase):
    def test_only_a_replay_confirmed_counterexample_is_accepted(self):
        self.assertEqual(MP.decide(_result(FE.COUNTEREXAMPLE, {"confirmed": True})),
                         (MP.ACCEPTED, None))

    def test_everything_else_is_rejected_with_a_reason(self):
        cases = [(_result(FE.EQUIVALENT), "equivalent_mutant"),
                 (_result(FE.UNKNOWN), "verifier_unknown"),
                 (_result(FE.COUNTEREXAMPLE, {"confirmed": False}), "replay_not_confirmed"),
                 (_result(FE.COUNTEREXAMPLE, None), "replay_not_confirmed")]
        for res, reason in cases:
            self.assertEqual(MP.decide(res), (MP.REJECTED, reason))


class RunMutationRejectionTest(unittest.TestCase):
    """Rejections that happen before any tool runs, on a temporary golden file."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = pathlib.Path(self._tmp.name)
        self.gold = self.tmp / "g.v"
        self.gold.write_text("module m(input a, output y);\n  assign y = a;\nendmodule\n")
        sha = hashlib.sha256(self.gold.read_bytes()).hexdigest()
        self.golden = {"m": {"oc_id": "T", "top": "m", "params": {}, "path": self.gold, "sha256": sha}}

    def tearDown(self):
        self._tmp.cleanup()

    def run_one(self, edits, golden=None):
        mutation = {"id": "T-01", "module": "m", "category": "operator_substitution",
                    "description": "test", "edits": edits}
        with patch.object(FE, "check_equivalence",
                          side_effect=AssertionError("verifier must not run")):
            return MP.run_mutation(mutation, golden or self.golden, self.tmp / "work")

    def test_pin_mismatch_rejects_before_editing(self):
        golden = copy.deepcopy(self.golden)
        golden["m"]["sha256"] = "0" * 64
        rec = self.run_one([{"old": "= a", "new": "= ~a", "count": 1}], golden)
        self.assertEqual((rec["decision"], rec["rejection_reason"]),
                         (MP.REJECTED, "golden_hash_mismatch"))
        self.assertIsNone(rec["candidate"]["sha256"])

    def test_missing_golden_rejects(self):
        golden = copy.deepcopy(self.golden)
        golden["m"]["path"] = self.tmp / "absent.v"
        rec = self.run_one([{"old": "= a", "new": "= ~a", "count": 1}], golden)
        self.assertEqual(rec["rejection_reason"], "golden_unavailable")

    def test_count_mismatch_is_recorded_not_dropped(self):
        rec = self.run_one([{"old": "= a", "new": "= ~a", "count": 2}])
        self.assertEqual((rec["decision"], rec["rejection_reason"]),
                         (MP.REJECTED, "replacement_count_mismatch"))
        self.assertEqual(rec["edits"][0]["observed_count"], 1)
        self.assertIsNone(rec["verifier"])


if __name__ == "__main__":
    unittest.main()
