"""Stage 1 of docs/stopping_evaluation_setup_plan.md: every part of the evaluator is
checked against a hand-made run whose right answers are worked out by hand below.

THE HAND-MADE RUN (saturation n=5 reference). A failed candidate costs 150 tokens
(100 generation + 50 reflection); a passing one costs 100 (no reflection).

  P1  pass at 1                                                   100 tokens  solved
  P2  fail, fail, pass at 3        streaks 0,1                     400 tokens  solved
  P3  six fails, saturated at 5    streaks 0,1,2,3,4,5             900 tokens  unsolved
  P4  two fails, then out of novel candidates (70 tokens of
      generation attempts that produced nothing)  streaks 0,1     370 tokens  unsolved

  reference: 2/4 solved, 1,770 tokens (1,700 on candidates + 70 after the last).
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import stopping_eval as SE  # noqa: E402

GEN, REFL = 100, 50


def _iteration(i, passed, streak, dup=0):
    rec = {"record_type": "iteration", "iteration": i, "pass": passed,
           "metric": {"tier_name": "PASS" if passed else "FUNCTIONAL", "mismatch_frac": None},
           "context_after": {"no_improvement_streak": streak},
           "duplicate_generations_this_iteration": dup,
           "coordinator_action": "initial_generation" if i == 1 else "repair_in_place",
           "current_rung": 0,
           "generation_calls": [{"input_tokens": GEN - 10, "output_tokens": 10}]}
    if not passed:
        rec["reflection_call"] = {"input_tokens": REFL - 5, "output_tokens": 5}
    return rec


def _terminal(reason, failed_tokens=0):
    rec = {"record_type": "termination", "termination_reason": reason, "failed_generation": None}
    if failed_tokens:
        rec["failed_generation"] = {"generation_calls": [
            {"input_tokens": failed_tokens - 10, "output_tokens": 10}, None]}
    return rec


def write_run(root: pathlib.Path, problems: dict, n=5, config=None) -> pathlib.Path:
    rd = root / "run"
    rd.mkdir(parents=True)
    (rd / "config.json").write_text(json.dumps(
        config or {"termination": {"policy": "saturation", "n_no_improvement": n}}))
    for pid, records in problems.items():
        (rd / pid).mkdir()
        (rd / pid / "trajectory.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")
    return root


def hand_made(dup_on_p3_iteration=None):
    def p3(i):
        return _iteration(i, False, i - 1, dup=1 if i == dup_on_p3_iteration else 0)
    return {
        "P1": [_iteration(1, True, 0), _terminal("verifier_pass")],
        "P2": [_iteration(1, False, 0), _iteration(2, False, 1), _iteration(3, True, 0),
               _terminal("verifier_pass")],
        "P3": [p3(i) for i in range(1, 7)]
              + [_terminal("saturated(no_improvement_streak=5>=n=5)")],
        "P4": [_iteration(1, False, 0), _iteration(2, False, 1),
               _terminal("top_action_exhausted_repeat", failed_tokens=70)],
    }


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        self.run_ = SE.load_run(write_run(self.root / "ref", hand_made()))

    def outcomes(self, rule):
        return {o.problem_id: o for o in SE.replay_run(self.run_, rule)}


class LoadingTest(Base):
    def test_tokens_count_every_call_including_attempts_after_the_last_candidate(self):
        by = {p.problem_id: p for p in self.run_.problems}
        self.assertEqual([by[k].total_tokens for k in ("P1", "P2", "P3", "P4")], [100, 400, 900, 370])
        self.assertEqual((by["P4"].iteration_tokens, by["P4"].terminal_attempt_tokens), (300, 70))
        self.assertEqual((by["P2"].solved, by["P2"].solve_iteration), (True, 3))

    def test_unfinished_or_malformed_trajectories_are_refused(self):
        bad = hand_made()
        bad["P1"] = [_iteration(1, True, 0)]                       # no terminal record
        with self.assertRaisesRegex(ValueError, "never finished"):
            SE.load_run(write_run(self.root / "unfinished", bad))
        bad = hand_made()
        bad["P2"] = [_iteration(1, True, 0), _iteration(2, False, 1), _terminal("verifier_pass")]
        with self.assertRaisesRegex(ValueError, "passed but the run continued"):
            SE.load_run(write_run(self.root / "continued", bad))
        bad = hand_made()
        bad["P2"] = [_iteration(2, False, 0), _terminal("x")]
        with self.assertRaisesRegex(ValueError, "not 1..n"):
            SE.load_run(write_run(self.root / "gap", bad))


class ReplayTest(Base):
    def test_reference_rule_reproduces_the_run(self):
        s = SE.summarize(SE.replay_run(self.run_, SE.reference_rule()))
        self.assertEqual((s["solved"], s["problems"], s["total_tokens"], s["candidates"]), (2, 4, 1770, 12))
        self.assertEqual(s["tokens_per_verified_solve"], 885.0)
        self.assertEqual(s["reasons"], {"verifier_pass": 2, "saturated": 1,
                                        "top_action_exhausted_repeat": 1})

    def test_saturation_1_by_hand(self):
        o = self.outcomes(SE.saturation(1))
        # P1 passes at 1. P2: streak 0 then 1 -> stops at 2, before its pass at 3.
        self.assertEqual((o["P1"].solved, o["P1"].tokens), (True, 100))
        self.assertEqual((o["P2"].solved, o["P2"].stop_iteration, o["P2"].tokens), (False, 2, 300))
        self.assertEqual((o["P3"].stop_iteration, o["P3"].tokens), (2, 300))
        # P4 stops on its last candidate, but still saves the 70 tokens spent after it.
        self.assertEqual((o["P4"].stop_iteration, o["P4"].tokens, o["P4"].stopped_early), (2, 300, True))
        c = SE.compare(SE.replay_run(self.run_, SE.reference_rule()), list(o.values()))
        self.assertEqual(c["tokens_saved"], 770)
        self.assertAlmostEqual(c["tokens_saved_frac"], 770 / 1770)
        self.assertEqual((c["solves_lost"], c["solves_gained"]), (["P2"], []))

    def test_fixed_budget_1_by_hand(self):
        out = SE.replay_run(self.run_, SE.fixed_budget(1))
        s = SE.summarize(out)
        self.assertEqual((s["solved"], s["total_tokens"]), (1, 100 + 150 + 150 + 150))
        self.assertEqual(s["reasons"], {"verifier_pass": 1, "stopped_by_rule": 3})

    def test_a_pass_is_never_overridden_by_a_rule(self):
        # fixed_budget(3) would 'fire' on P2's third candidate, but that candidate passed.
        o = self.outcomes(SE.fixed_budget(3))
        self.assertEqual((o["P2"].solved, o["P2"].reason), (True, SE.PASS_REASON))

    def test_rule_sees_only_the_past(self):
        seen = []
        spy = SE.Rule("spy", lambda prefix: seen.append([c.iteration for c in prefix]) or False)
        SE.replay_run(self.run_, spy)
        self.assertIn([1, 2, 3], seen)
        for prefix in seen:                                   # contiguous from 1, ends at "now"
            self.assertEqual(prefix, list(range(1, len(prefix) + 1)))
        self.assertNotIn([1, 2, 3, 4, 5, 6, 7], seen)
        # never consulted on a passing candidate: P1 has one candidate and it passed
        self.assertEqual(sum(1 for p in seen if p == [1]), 3)  # P2, P3, P4 only

    def test_stop_on_duplicate(self):
        run = SE.load_run(write_run(self.root / "dup", hand_made(dup_on_p3_iteration=3)))
        o = {x.problem_id: x for x in SE.replay_run(run, SE.stop_on_duplicate())}
        self.assertEqual((o["P3"].stop_iteration, o["P3"].tokens), (3, 450))
        self.assertEqual(o["P2"].solved, True)                 # no duplicate there: runs to its pass

    def test_rule_more_permissive_than_the_reference_is_refused(self):
        with self.assertRaisesRegex(ValueError, "more permissive"):
            SE.replay_run(self.run_, SE.saturation(6))


class SelfCheckTest(Base):
    def test_baseline_rule_reproduces_every_recorded_stop(self):
        self.assertEqual(SE.selfcheck(self.run_), [])

    def test_selfcheck_catches_a_run_that_contradicts_its_own_streaks(self):
        bad = hand_made()
        bad["P3"][-1] = _terminal("hard_safety_cap(6>=6)")        # streak hit 5, reason says otherwise
        run = SE.load_run(write_run(self.root / "bad", bad))
        self.assertTrue(any("P3" in line and "fired" in line for line in SE.selfcheck(run)))


class RecoveryTest(Base):
    def test_saturation_1_recovery_by_hand(self):
        out = SE.replay_run(self.run_, SE.saturation(1))
        rec = {r.problem_id: r for r in SE.recovery_check(self.run_, out)}
        self.assertNotIn("P1", rec)                              # solved: nothing to recover
        # P2: the reference solved one candidate later, for 100 tokens.
        self.assertEqual((rec["P2"].recovered, rec["P2"].extra_candidates, rec["P2"].extra_tokens),
                         (True, 1, 100))
        # P3: the reference tried 4 more candidates (600 tokens) and did not solve.
        self.assertEqual((rec["P3"].recovered, rec["P3"].extra_candidates, rec["P3"].extra_tokens),
                         (False, 4, 600))
        # P4: no further candidate, only 70 tokens of attempts that produced none.
        self.assertEqual((rec["P4"].recovered, rec["P4"].extra_candidates, rec["P4"].extra_tokens,
                          rec["P4"].continuation_end), (False, 0, 70, "top_action_exhausted_repeat"))
        s = SE.summarize_recovery(list(rec.values()))
        self.assertEqual(s, {"unsuccessful_stops": 3, "recovered": 1,
                             "not_recovered_in_recorded_continuation": 2, "needs_live_probe": 0,
                             "recovery_tokens": 100, "recovery_candidates": 1})

    def test_stops_at_the_reference_end_need_a_live_probe(self):
        out = SE.replay_run(self.run_, SE.reference_rule())
        rec = {r.problem_id: r for r in SE.recovery_check(self.run_, out)}
        self.assertEqual(sorted(rec), ["P3", "P4"])
        self.assertTrue(all(r.recovered is None for r in rec.values()))
        self.assertEqual(SE.summarize_recovery(list(rec.values()))["needs_live_probe"], 2)


class ScoringTest(Base):
    def setUp(self):
        super().setUp()
        self.states = SE.decision_states(self.run_)
        self.ys = [s.label for s in self.states]

    def test_decision_states_and_labels_by_hand(self):
        # P1 has none (passed at once); P2 has 2 (label 1); P3 has 6 and P4 has 2 (label 0).
        self.assertEqual(len(self.states), 10)
        self.assertEqual(sum(self.ys), 2)
        self.assertEqual([(s.problem_id, s.iteration, s.label) for s in self.states[:2]],
                         [("P2", 1, 1), ("P2", 2, 1)])
        self.assertEqual([len(s.prefix) for s in self.states if s.problem_id == "P3"], [1, 2, 3, 4, 5, 6])

    def test_known_predictors(self):
        oracle = SE.score([float(y) for y in self.ys], self.ys)
        self.assertEqual(oracle["brier"], 0.0)
        base = SE.score([0.2] * 10, self.ys)                     # base rate 2/10
        self.assertAlmostEqual(base["base_rate"], 0.2)
        self.assertAlmostEqual(base["brier"], 0.16)              # 0.2 * 0.8
        self.assertAlmostEqual(base["brier_always_base_rate"], 0.16)
        self.assertAlmostEqual(base["brier_always_zero"], 0.2)
        wrong = SE.score([1.0 - y for y in self.ys], self.ys)    # confidently wrong everywhere
        self.assertEqual(wrong["brier"], 1.0)

    def test_reliability_table_by_hand(self):
        ps = [0.05, 0.05, 0.95, 0.95, 0.95, 1.0]
        ys = [0, 1, 1, 1, 0, 1]
        table = SE.score(ps, ys)["reliability"]
        self.assertEqual([(r["bin"], r["n"]) for r in table], [("[0.0, 0.1)", 2), ("[0.9, 1.0]", 4)])
        self.assertAlmostEqual(table[0]["observed_rate"], 0.5)
        self.assertAlmostEqual(table[1]["observed_rate"], 0.75)
        self.assertAlmostEqual(table[1]["mean_predicted"], (0.95 * 3 + 1.0) / 4)

    def test_bad_inputs_are_refused(self):
        for ps, ys in (([], []), ([0.5], [0, 1]), ([1.2], [1]), ([0.5], [2])):
            with self.subTest(ps=ps, ys=ys), self.assertRaises(ValueError):
                SE.score(ps, ys)


class CliTest(Base):
    def test_selfcheck_and_replay_commands_run(self):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(SE.main(["selfcheck", str(self.root / "ref")]), 0)
            self.assertEqual(SE.main(["replay", str(self.root / "ref")]), 0)
        text = buf.getvalue()
        self.assertIn("self-check: PASS", text)
        self.assertIn("1,700 on evaluated candidates + 70 on attempts after the last", text)
        self.assertIn("saturation(1)", text)


class LongRunTest(unittest.TestCase):
    """A hand-made LONG reference run: give-up rule off, hard cap 9.

      L1  pass at 1                                              100   solved
      L2  seven fails (streaks 0..6), pass at 8                 1150   solved
      L3  nine fails (streaks 0..8), hard cap                   1350   unsolved
      L4  six fails that keep improving (streaks 0,1,2,0,1,2),
          then out of novel candidates (70)                      970   unsolved
      long run: 2/4 solved, 3,570 tokens.

    Baseline cut, saturation(5): L2 and L3 stop at candidate 6 (900 each); L4 never
    reaches a streak of 5. So 1/4 solved, 100 + 900 + 900 + 970 = 2,870 tokens.
      L2  solved later: candidates 7 and 8, 150 + 100 = 250 further tokens
      L3  still unsolved: candidates 7, 8, 9 = 450 further tokens
      L4  nothing recorded after
    fixed_budget(8): L2 solved again (gained), L3 cut at 8 (1,200) ->
      100 + 1150 + 1200 + 970 = 3,420 tokens, 550 MORE than the baseline cut.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)
        problems = {
            "L1": [_iteration(1, True, 0), _terminal("verifier_pass")],
            "L2": [_iteration(i, False, i - 1) for i in range(1, 8)]
                  + [_iteration(8, True, 0), _terminal("verifier_pass")],
            "L3": [_iteration(i, False, i - 1) for i in range(1, 10)]
                  + [_terminal("hard_safety_cap(9)")],
            "L4": [_iteration(i, False, (i - 1) % 3) for i in range(1, 7)]
                  + [_terminal("top_action_exhausted_repeat", failed_tokens=70)],
        }
        self.cfg = {"termination": {"policy": "fixed", "n": 9}, "hard_cap": 9}
        self.run_ = SE.load_run(write_run(self.root / "long", problems, config=self.cfg))

    def test_long_run_totals_by_hand(self):
        s = SE.summarize(SE.replay_run(self.run_, SE.reference_rule()))
        self.assertEqual((s["solved"], s["total_tokens"], s["candidates"]), (2, 3570, 24))
        self.assertEqual(SE.longrun_check(self.run_), [])

    def test_baseline_cut_and_what_came_after_each_stop(self):
        v = SE.baseline_view(self.run_)
        self.assertEqual((v["summary"]["solved"], v["summary"]["total_tokens"]), (1, 2870))
        r = {x.problem_id: x for x in v["recovery"]}
        self.assertEqual((r["L2"].recovered, r["L2"].stop_iteration, r["L2"].extra_candidates,
                          r["L2"].extra_tokens), (True, 6, 2, 250))
        self.assertEqual((r["L3"].recovered, r["L3"].extra_candidates, r["L3"].extra_tokens),
                         (False, 3, 450))
        self.assertIsNone(r["L4"].recovered)
        self.assertEqual(v["recovery_summary"], {
            "unsuccessful_stops": 3, "recovered": 1, "not_recovered_in_recorded_continuation": 1,
            "needs_live_probe": 1, "recovery_tokens": 250, "recovery_candidates": 2})

    def test_a_longer_rule_can_gain_a_solve_over_the_baseline_cut(self):
        base = SE.baseline_view(self.run_)["outcomes"]
        out = SE.replay_run(self.run_, SE.fixed_budget(8))
        c = SE.compare(base, out)
        self.assertEqual(SE.summarize(out)["total_tokens"], 3420)
        self.assertEqual((c["solves_gained"], c["solves_lost"], c["tokens_saved"]), (["L2"], [], -550))

    def test_a_baseline_length_run_is_refused_as_a_long_reference(self):
        short = SE.load_run(write_run(self.root / "short", hand_made()))
        self.assertTrue(SE.longrun_check(short))
        with self.assertRaisesRegex(ValueError, "not a long reference run"):
            SE.baseline_view(short)

    def test_cli_prints_a_report_and_refuses_a_short_run(self):
        self.assertEqual(SE.main(["longrun", str(self.root / "long")]), 0)
        write_run(self.root / "short2", hand_made())
        self.assertEqual(SE.main(["longrun", str(self.root / "short2")]), 1)


if __name__ == "__main__":
    unittest.main()
