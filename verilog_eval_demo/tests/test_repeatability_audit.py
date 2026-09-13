"""Tests for the baseline reliability audit tooling (D-34).

The audit's job is to MEASURE variation, so the properties worth pinning are
that it refuses to compare runs that are not the same condition, and that it
detects a first-candidate disagreement when one exists.
"""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import analyze_repeatability as AR  # noqa: E402

BASE_CONFIG = {
    "model": "qwen2.5-coder:7b",
    "seed": 0,
    "temperature": 0.0,
    "hard_cap": 20,
    "seed_scheme_version": 2,
    "trajectory_schema_version": 2,
    "action_policy": {"reset_after_no_improvement": 2},
    "termination": {"policy": "saturation", "n_no_improvement": 5},
    "problems": ["ProbA", "ProbB"],
}


def write_run(root: pathlib.Path, problems: dict, config: dict | None = None) -> pathlib.Path:
    """problems: {pid: (list_of_hashes, solved, reason, first_seed)}"""
    rd = root / "run"
    rd.mkdir(parents=True)
    (rd / "config.json").write_text(json.dumps(config or BASE_CONFIG))
    for pid, (hashes, solved, reason, first_seed) in problems.items():
        pdir = rd / pid
        pdir.mkdir()
        lines = []
        for i, h in enumerate(hashes, start=1):
            lines.append(json.dumps({
                "record_type": "iteration", "iteration": i,
                "candidate_hash_norm": h,
                "generation_seed": first_seed if i == 1 else first_seed + i,
                "coordinator_action": "initial_generation" if i == 1 else "repair_in_place",
                "generation_calls": [{"input_tokens": 10, "output_tokens": 5}],
                "reflection_call": None,
            }))
        lines.append(json.dumps({
            "record_type": "termination", "solved": solved,
            "termination_reason": reason,
        }))
        (pdir / "trajectory.jsonl").write_text("\n".join(lines) + "\n")
    return root


class TestConditionGuard(unittest.TestCase):
    def test_rejects_runs_with_different_policy(self):
        """A sweep arm is not a repeat. Comparing them must fail loudly."""
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            a = write_run(t / "a", {"ProbA": (["h1"], True, "verifier_pass", 7)})
            other = json.loads(json.dumps(BASE_CONFIG))
            other["action_policy"]["reset_after_no_improvement"] = 3
            b = write_run(t / "b", {"ProbA": (["h1"], True, "verifier_pass", 7)}, other)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = AR.analyse([AR.load_run(a), AR.load_run(b)])
            self.assertEqual(rc, 2)
            self.assertIn("NOT the same condition", buf.getvalue())

    def test_accepts_identical_condition(self):
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            a = write_run(t / "a", {"ProbA": (["h1"], True, "verifier_pass", 7)})
            b = write_run(t / "b", {"ProbA": (["h1"], True, "verifier_pass", 7)})
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = AR.analyse([AR.load_run(a), AR.load_run(b)])
            self.assertEqual(rc, 0)


class TestFirstCandidateAgreement(unittest.TestCase):
    def test_detects_pre_policy_disagreement(self):
        """Same seed, same action, different first candidate -> must be reported."""
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            a = write_run(t / "a", {"ProbA": (["hAAA"], True, "verifier_pass", 7)})
            b = write_run(t / "b", {"ProbA": (["hBBB"], True, "verifier_pass", 7)})
            buf = io.StringIO()
            with redirect_stdout(buf):
                AR.analyse([AR.load_run(a), AR.load_run(b)])
            out = buf.getvalue()
            self.assertIn("identical first candidate: 0/1", out)
            self.assertIn("seeds identical", out)
            self.assertIn("inference stack", out)

    def test_reports_full_agreement_without_claiming_determinism(self):
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            runs = [write_run(t / n, {"ProbA": (["h1", "h2"], True, "verifier_pass", 7)})
                    for n in ("a", "b")]
            buf = io.StringIO()
            with redirect_stdout(buf):
                AR.analyse([AR.load_run(r) for r in runs])
            out = buf.getvalue()
            self.assertIn("identical first candidate: 1/1", out)
            # the audit must never upgrade "no variation seen" into "reproducible"
            self.assertIn("not proof of bit-level reproducibility", out)


class TestSolveSetAndDivergence(unittest.TestCase):
    def test_flags_unstable_problem(self):
        with tempfile.TemporaryDirectory() as td:
            t = pathlib.Path(td)
            a = write_run(t / "a", {"ProbA": (["h1"], True, "verifier_pass", 7),
                                    "ProbB": (["h9"], False, "saturated(x)", 8)})
            b = write_run(t / "b", {"ProbA": (["h1"], True, "verifier_pass", 7),
                                    "ProbB": (["h9"], True, "verifier_pass", 8)})
            buf = io.StringIO()
            with redirect_stdout(buf):
                AR.analyse([AR.load_run(a), AR.load_run(b)])
            out = buf.getvalue()
            self.assertIn("UNSTABLE", out)
            self.assertIn("ProbB", out)

    def test_first_divergence_positions(self):
        self.assertIsNone(AR.first_divergence(["a", "b"], ["a", "b"]))
        self.assertEqual(AR.first_divergence(["a", "b"], ["x", "b"]), 1)
        self.assertEqual(AR.first_divergence(["a", "b", "c"], ["a", "b"]), 3)


if __name__ == "__main__":
    unittest.main()
