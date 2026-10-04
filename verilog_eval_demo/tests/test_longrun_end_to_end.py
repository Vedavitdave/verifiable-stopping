"""D-71: the long reference run, end to end through the REAL harness loop with a
scripted model and scripted verifier.

The claim the long run rests on: switching the give-up rule off changes only where a
run ENDS. So cutting a long run with the baseline's rule, saturation(5), must give
exactly what a live baseline run gives on the same script -- same stop, same tokens.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import stopping_eval as SE                                  # noqa: E402
from ace import termination as T                            # noqa: E402
from test_ace_loop import HarnessTestCase, verify_functional, verify_pass  # noqa: E402

CAP = 20


def long_policy():
    """Exactly what nscc/run_ace_longrun.pbs passes: --termination fixed --termination-n 20."""
    return T.build("fixed", n=CAP)


class LongRunEndToEnd(HarnessTestCase):
    def _problem(self, verify_seq, termination):
        gens = [f"module TopModule(input a, output b);\n  wire w{i} = a;\n"
                f"  assign b = ~w{i};\nendmodule" for i in range(CAP + 6)]
        summary, _, run_dir = self._run(list(verify_seq), gen_seq=gens,
                                        termination=termination, hard_cap=CAP)
        return summary, SE.load_problem(run_dir / "P" / "trajectory.jsonl")

    def test_never_solved_problem_runs_to_the_hard_cap(self):
        s, p = self._problem([verify_functional()] * 40, long_policy())
        self.assertEqual(len(p.candidates), CAP)
        self.assertEqual(p.terminal_reason, f"hard_safety_cap({CAP})")
        self.assertFalse(s["solved"])

    def test_a_solve_after_the_baseline_would_have_stopped_is_recorded(self):
        seq = [verify_functional()] * 7 + [verify_pass()]
        _, long = self._problem(seq, long_policy())
        self.assertEqual((long.solved, long.solve_iteration), (True, 8))

        cut = SE.replay_problem(long, SE.saturation(SE.BASELINE_SATURATION_N))
        self.assertFalse(cut.solved)
        self.assertLess(cut.stop_iteration, 8)
        self.assertTrue(cut.stopped_early)

    def test_cutting_the_long_run_equals_a_live_baseline_run(self):
        for name, seq in (("never", [verify_functional()] * 40),
                          ("late", [verify_functional()] * 7 + [verify_pass()]),
                          ("early", [verify_functional()] * 2 + [verify_pass()])):
            with self.subTest(name):
                _, long = self._problem(seq, long_policy())
                _, live = self._problem(seq, T.Saturation(SE.BASELINE_SATURATION_N))
                cut = SE.replay_problem(long, SE.saturation(SE.BASELINE_SATURATION_N))
                self.assertEqual((cut.solved, cut.stop_iteration, cut.tokens),
                                 (live.solved, len(live.candidates), live.total_tokens))
                self.assertEqual([c.action for c in long.candidates[:len(live.candidates)]],
                                 [c.action for c in live.candidates])


class LauncherPinsTheCondition(unittest.TestCase):
    def test_longrun_pbs_changes_only_the_stop_rule(self):
        src = (pathlib.Path(__file__).resolve().parents[2] / "nscc" / "run_ace_longrun.pbs").read_text()
        for line in ('SUBSET="verilog_eval_demo/subset30.json"', "SEED=0", "TEMPERATURE=0.0",
                     'TERMINATION="fixed"', "HARD_CAP=20", "TERMINATION_N=$HARD_CAP",
                     "RESET_AFTER=2", 'MODEL_NAME="qwen2.5-coder:7b"'):
            self.assertIn("\n" + line + "\n", src, line)
        self.assertIn("results/ace/longrun/", src)


if __name__ == "__main__":
    unittest.main()
