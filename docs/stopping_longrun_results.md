# Long reference runs on the development problems — results (2026-10-04)

**Status: development numbers only. Four runs sharing the same 30 problems and base seed. Not an evaluation result. No significance is claimed and no stopping rule is selected from these tables.**

Decisions: D-71 (prepared), D-72 (first run), D-74 (three further repeats), D-75 (September runs are not comparable with these).

## What was run

Condition in every run: `baseline-v1` with the give-up rule switched off (`--termination fixed --termination-n 20 --hard-cap 20`), the 30 calibration problems (`subset30.json`), script `nscc/run_ace_longrun.pbs`, submitted from `~/verifiable-stopping-formal-pilot` on NSCC, one A100, Ollama 0.33.1.

| Job | Repeats | Output folder under `results/ace/longrun/` | Runtime | Outcome |
|---|---|---|---|---|
| `25680423.pbs101` | 1 | `longrun_20261004T181353_seed0_reset2` | 1,522 s | Completed (commit `9bd19a6`) |
| `25681159.pbs101` | 3 requested | partial folder, not inspected | about 7 min | Cancelled by the user by mistake; not a result |
| `25681205.pbs101` | 3 | `longrun_20261004T195108_seed0_reset2` | 4,691 s | Completed; job end Sun Oct 4 21:09:19 +08 2026 |

Evidence: the `=== REPORT ===` sections of the two completed jobs' output files, pasted by the user, plus read-only queries of the trajectories run by the user on the NSCC login node. Trajectories remain on NSCC. The commit of the second completed job was not re-confirmed; it ran from the same checkout.

## Per-run headline

| Run | Long run solved | Long run tokens | Candidates | Baseline cut solved | Baseline cut tokens | Candidates |
|---|---|---|---|---|---|---|
| `181353/rep_1` | 20/30 | 792,445 | 258 | 18/30 | 336,913 | 127 |
| `195108/rep_1` | 20/30 | 816,224 | 263 | 18/30 | 350,507 | 132 |
| `195108/rep_2` | 20/30 | 813,701 | 267 | 17/30 | 349,095 | 131 |
| `195108/rep_3` | 20/30 | 815,867 | 263 | 18/30 | 361,137 | 135 |
| **Pooled** | **80/120** | **3,238,237** | 1,051 | **71/120** | **1,397,652** | 525 |

Every long run ended by `verifier_pass` 20, `hard_safety_cap` 9, `top_action_exhausted_repeat` 1.

Token totals are as printed by the report; the split into evaluated-candidate tokens and calls after the last candidate (D-69) was not in the pasted output.

## What happened after the baseline's unsuccessful stops

| Run | Give-ups | Solved later | Further tokens for those | Still unsolved | Nothing recorded after | Tokens past the stop without a solve |
|---|---|---|---|---|---|---|
| `181353/rep_1` | 12 | 2 | 32,474 | 9 | 1 | 423,058 |
| `195108/rep_1` | 12 | 2 | 41,166 | 9 | 1 | 424,551 |
| `195108/rep_2` | 13 | 3 | 52,662 | 9 | 1 | 411,944 |
| `195108/rep_3` | 12 | 2 | 41,166 | 9 | 1 | 413,564 |
| **Pooled** | **49** | **9** | **167,468** | **36** | **4** | **1,673,117** |

The late solves:

| Problem | Runs in which it recovered | Baseline stops at | Solved at | Further tokens |
|---|---|---|---|---|
| `Prob075_counter_2bc` | 4 of 4 | 6 | 7 | 1,000 each time |
| `Prob079_fsm3onehot` | 4 of 4 | 7 | 18, 18, 19, 18 | 31,474; 40,166; 43,039; 40,166 |
| `Prob028_m2014_q4a` | 1 of 4 (`195108/rep_2`) | 6 | 12 | 8,623 |

Derived figures (arithmetic on the numbers above):

- 56.8% of long-run tokens (1,840,585 of 3,238,237) were spent after the baseline's stop.
- A late solve cost about 18,600 tokens on average (167,468 / 9). A baseline solve cost about 19,700 (1,397,652 / 71).
- A continuation that never solved cost about 46,500 tokens on average (1,673,117 / 36).
- A hindsight rule continuing only the nine recoveries would reach 80/120 for about 1,565,120 tokens (+12.0% over the baseline cut). Running everything to the cap reaches the same 80/120 for 3,238,237 (+131.7%).

## Every stopping rule against the baseline cut, pooled over the four runs

| Rule | Solved | Tokens | vs baseline | Lost | Gained |
|---|---|---|---|---|---|
| saturation(1) | 47/120 | 414,104 | −70.4% | 24 | 0 |
| saturation(2) | 53/120 | 684,340 | −51.0% | 18 | 0 |
| saturation(3) | 58/120 | 929,847 | −33.5% | 13 | 0 |
| saturation(4) | 66/120 | 1,186,514 | −15.1% | 5 | 0 |
| **saturation(5) — baseline** | 71/120 | 1,397,652 | +0.0% | 0 | 0 |
| saturation(6) | 75/120 | 1,617,121 | +15.7% | 0 | 4 |
| saturation(8) | 76/120 | 2,228,524 | +59.4% | 0 | 5 |
| saturation(10) | 76/120 | 2,476,159 | +77.2% | 0 | 5 |
| fixed_budget(1) | 36/120 | 152,033 | −89.1% | 35 | 0 |
| fixed_budget(2) | 47/120 | 351,316 | −74.9% | 24 | 0 |
| fixed_budget(3) | 53/120 | 547,917 | −60.8% | 18 | 0 |
| fixed_budget(5) | 59/120 | 949,254 | −32.1% | 12 | 0 |
| fixed_budget(8) | 74/120 | 1,568,727 | +12.2% | 1 | 4 |
| fixed_budget(10) | 75/120 | 1,873,865 | +34.1% | 0 | 4 |
| fixed_budget(15) | 76/120 | 2,556,121 | +82.9% | 0 | 5 |
| stop_on_duplicate | 56/120 | 741,250 | −47.0% | 19 | 4 |
| reference (run to the cap) | 80/120 | 3,238,237 | +131.7% | 0 | 9 |

Per-run tables are in the job output files `ace-longrun.o25680423` and `ace-longrun.o25681205`.

## These runs are not comparable with the September reference runs (D-75)

A per-problem comparison of `repeatability/…/rep_1` (September, schema v2) with `longrun_20261004T195108/rep_1` (schema v3):

- Candidate code diverges on 16 of 30 problems; on four of them (`Prob100`, `Prob102`, `Prob139`, `Prob149`) at the first candidate.
- For `Prob100`, `Prob102` and `Prob139`, all six September runs on disk give one first candidate and all four long runs give another. For `Prob149` the September runs give two different first candidates (the known unstable case) and all four long runs give a third.
- For `Prob100` at candidate 1: same model name, same generation seed (607718075), temperature 0.0, same input token count (272); output tokens 285 (September) against 286 (now).
- Both job logs report Ollama 0.33.1 and the same GPU driver.
- Solves within the baseline's stop: September `rep_1` has 15 at candidates 1 to 5 and 2 later; the long-run cut has 14 and 4.

Reading: the try count is consistent between the two analyses, so this is not a counting error. The outputs changed systematically between schema v2 and schema v3. The known difference in the request is the D-44 generation cap; that it is the cause is likely but not shown.

Consequence: D-70's table (cap of 5 loses 3 of 66 solves for a 42.7% saving) describes the September system. On the current system a cap of 5 loses 12 of 71 solves for a 32.1% saving. The two sets are not pooled.

## Observations

1. The setup measures past the baseline's stop: 45 of 49 give-ups have a recorded continuation.
2. Most post-stop spending goes to problems that never solve.
3. The recoveries are cheap and they recur: two problems recover in all four runs.
4. Rules slightly longer than the baseline pick up solves at modest cost: saturation(6) reaches 75/120 for 15.7% more tokens.
5. No rule shorter than the baseline keeps all of its solves on these runs.
6. The four long runs agree closely with each other (20/30 each time; tokens within 3%). Whether the run-to-run noise floor measured in D-38 still applies to the current system has not been re-measured.

## Limits

- Development problems; the four runs share problems and base seed, so they are not independent samples.
- "Still unsolved at 20" does not mean unsolvable.
- Four problem-runs ended by action exhaustion at the baseline's stop, so nothing is recorded after them.
- Numbers come from pasted job reports and user-run read-only queries; trajectories have not been copied off NSCC.
- The cause of the v2-to-v3 output change is not established.

## Not done, not authorized by this result

The live two-rule comparison, the freeze, the full-benchmark baseline, corpus collection, training.
