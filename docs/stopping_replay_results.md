# Stopping-rule replay on the development problems — results

**Stage 2 of `docs/stopping_evaluation_setup_plan.md`. Development numbers, not evaluation
results.** Produced by `verilog_eval_demo/stopping_eval.py` (D-69). No model call, no GPU time.

**Setup.** Each simple stopping rule is replayed over the four completed runs of the frozen
condition on the 30 calibration problems: the original threshold-2 calibration arm, `rep_1`, `rep_2`
and the warm-start run. Replay cuts each recorded run at the point where the rule would have
stopped. That is exact for a stopping-only change, because the stop rule never influences which
repair action comes next. Before replaying, the tool's self-check passed on all four runs: the
baseline's own rule reproduces every recorded stop.

## 1. The reference: what `baseline-v1` did

| Run | Solved | Tokens | Candidates |
|---|---|---|---|
| original | 17/30 | 366,652 | 131 |
| rep_1 | 17/30 | 379,032 | 144 |
| rep_2 | 16/30 | 355,789 | 136 |
| warm-start | 16/30 | 360,959 | 139 |
| **pooled** | **66/120** | **1,462,432** | 550 |

- **85.2% of all tokens (1,246,494) went to problem-runs that were never solved.**
- Solves by candidate number, pooled: 36 at the 1st, 10 at the 2nd, 8 at the 3rd, 4 at the 4th,
  5 at the 5th, then 1 at the 8th and 2 at the 10th. **63 of 66 solves arrive within five
  candidates.**

Token totals here include model calls made after the last evaluated candidate (D-69), so they are
0.8-2.7% higher than the totals in earlier documents.

## 2. Trade-off for each simple rule

Pooled over the four runs. "Lost" counts baseline solves the rule gives up; a stopping-only rule
cannot gain a solve.

| Rule | Solved | Per run | Tokens saved | Saved (per-run range) | Solves lost | Tokens per solve |
|---|---|---|---|---|---|---|
| baseline: stop after 5 non-improving | 66/120 | 17, 17, 16, 16 | — | — | — | 22,158 |
| stop after 4 non-improving | 64/120 | 16, 16, 16, 16 | 363,218 | 24.8% (20.5-28.4%) | 2 | 17,175 |
| stop after 3 non-improving | 58/120 | 15, 13, 15, 15 | 570,843 | 39.0% (30.6-43.9%) | 8 | 15,372 |
| stop after 2 non-improving | 54/120 | 14, 13, 12, 15 | 828,262 | 56.6% (54.6-59.0%) | 12 | 11,744 |
| stop after 1 non-improving | 46/120 | 12, 11, 11, 12 | 1,097,529 | 75.0% (73.9-76.3%) | 20 | 7,933 |
| **at most 5 candidates** | **63/120** | 16, 15, 16, 16 | **625,184** | **42.7% (40.1-45.5%)** | **3** | 13,290 |
| at most 3 candidates | 54/120 | 14, 13, 12, 15 | 960,246 | 65.7% (65.0-66.5%) | 12 | 9,300 |
| at most 2 candidates | 46/120 | 12, 11, 11, 12 | 1,149,776 | 78.6% (78.0-79.3%) | 20 | 6,797 |
| at most 1 candidate | 36/120 | 9, 9, 9, 9 | 1,329,719 | 90.9% (90.6-91.2%) | 30 | 3,686 |
| stop at the first repeat | 56/120 | 14, 13, 14, 15 | 819,763 | 56.1% (47.8-65.1%) | 10 | 11,476 |

## 3. What stands out

1. **A plain cap of five candidates saves 42.7% of the tokens and gives up 3 of 66 solves.** The
   three are `Prob028` in two runs and `Prob131` in one. On these runs it saves more *and* loses
   fewer than "stop after 3 non-improving" (39.0%, 8 lost), and saves far more than "stop after 4
   non-improving" (24.8%, 2 lost) for one extra lost solve.
2. **The last few solves are very expensive.** Everything the baseline spent beyond the fifth
   candidate — 625,184 tokens — bought 3 solves: about **208,000 tokens per extra solve**, against
   13,290 per solve up to that point.
3. **The loss is the size of the baseline's own run-to-run variation.** Under the five-candidate cap
   the runs solve 16, 15, 16, 16; the baseline itself solves 17, 17, 16, 16 (D-38: identical runs
   differ by about one problem).
4. **The improvement-aware rule is not clearly better than a dumb budget here.** That matters for
   the project: a learned stop rule has to beat this simple-rule frontier, not only `baseline-v1`.
   The simple rules belong in the eventual comparison as arms of their own.

## 4. Recovery check

At each unsuccessful stop, what did the recorded run go on to do?

| Rule | Unsuccessful stops | Later solved by the recorded run | Extra tokens those solves took | Continued, not solved | Needs a live probe |
|---|---|---|---|---|---|
| stop after 4 non-improving | 56 | 2 | 31,467 | 44 | 10 |
| at most 5 candidates | 57 | 3 | 37,485 | 48 | 6 |
| stop after 3 non-improving | 62 | 8 | 53,048 | 44 | 10 |
| at most 3 candidates | 66 | 12 | 78,673 | 48 | 6 |
| baseline | 54 | — | — | — | 54 |

"Continued, not solved" means the recorded run kept trying and failed within its own stop rule; it
does not mean the problem was unsolvable. "Needs a live probe" marks stops that coincide with the
recorded run's own end, where nothing further was recorded — including all 54 of the baseline's own
unsuccessful stops. Only the live probe (not built) can say whether continuing would have helped
there.

## Limitations

- **Development problems.** These 30 were used to calibrate the baseline and are excluded from
  final evaluation. Picking a rule from this table is tuning on them; any choice needs confirming
  live, on other problems, with three matched repeats (D-43).
- **The four runs are not independent.** Same 30 problems, same base seed. "120" is 30 problems
  seen four times, not 120 samples, and no significance test is claimed.
- **The losses are exact for these runs** — replay is a deterministic cut — but whether the same
  rule loses the same solves on a fresh run is exactly what D-34's nondeterminism leaves open.
- **Replay cannot test continuing past the baseline's own stop**, so nothing here says whether a
  more patient rule would do better.
- One model, one benchmark subset stratified toward harder problems, temperature 0. All four runs
  predate the 2,048-token cap, so `Prob089` fails before its first candidate in each.
