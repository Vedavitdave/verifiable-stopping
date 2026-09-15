# Baseline calibration sweep — `reset_after_no_improvement`

**Setup.** The pre-registered sweep from D-31. Qwen2.5-Coder-7B (Ollama, temperature 0.0, base seed 0)
writes Verilog; Icarus Verilog runs the official VerilogEval testbenches (PASS iff `Mismatches: 0`).
The ACE revision harness runs the stratified 30-problem subset (`verilog_eval_demo/subset30.json`)
three times. **Exactly one parameter varies:** the escalation threshold
`reset_after_no_improvement` ∈ {1, 2, 3} — how many consecutive evaluated candidates with no
measurable improvement before the deterministic ladder climbs a rung. Everything else is held fixed
and verified identical in all three `config.json` files: model, subset, base seed 0, temperature 0.0,
termination `saturation(N=5)`, hard cap 20, verifier, seed scheme v2, trajectory schema v2.

**Scale.** 3 arms × 30 problems, 390 evaluated candidates, 1,013,154 tokens, 46m16s wall on 1× A100
(NSCC ASPIRE 2A, job `18960026.pbs101`, all three arms exit 0).

**Data.** `results/ace/calibration/calibration_20260912T171136_seed0/reset_after_{1,2,3}/run/`.

---

## 1. Headline

| threshold | solved | solve rate | candidates | total tokens | tokens / solved | duplicate generations | diversity retries |
|---|---|---|---|---|---|---|---|
| 1 | 15/30 | 50.0% | 138 | 355,304 | 23,687 | 29 | 19 |
| **2** | **17/30** | **56.7%** | 131 | 358,433 | 21,084 | 44 | 19 |
| 3 | 17/30 | 56.7% | 121 | 299,417 | 17,613 | 39 | 11 |

Stop reasons:

| threshold | verifier_pass | saturated | top_action_exhausted_repeat | hard_safety_cap | generation_failed |
|---|---|---|---|---|---|
| 1 | 15 | 13 | 1 | 0 | 1 |
| 2 | 17 | 9 | 2 | 1 | 1 |
| 3 | 17 | 10 | 2 | 0 | 1 |

Solved-at-iteration — thresholds 2 and 3 are identical, and both add late solves that threshold 1
never reaches:

| threshold | 1 | 2 | 3 | 4 | 5 | 10 |
|---|---|---|---|---|---|---|
| 1 | 9 | 4 | – | – | 2 | – |
| 2 | 9 | 3 | 2 | 1 | 1 | 1 |
| 3 | 9 | 3 | 2 | 1 | 1 | 1 |

## 2. No significant difference in solve rate

Paired McNemar (exact, two-sided) on the same 30 problems:

| comparison | wins | p | discordant problems |
|---|---|---|---|
| 1 vs 2 | 1 : 3 | 0.625 | Prob028, Prob042, Prob075, Prob083 |
| 1 vs 3 | 1 : 3 | 0.625 | Prob028, Prob042, Prob075, Prob083 |
| 2 vs 3 | 0 : 0 | 1.000 | — |

Thresholds **2 and 3 solve exactly the same 17 problems** — not merely the same count. Their
trajectories are not identical (they diverge on 7 of 30 problems), so this is a genuine tie in
outcome rather than two names for one policy. Threshold 1's deficit of two problems is **suggestive,
not significant**: four discordant pairs cannot separate the arms.

**Stated carefully, for any future citation of this result:** thresholds 2 and 3 achieved more
verified solves than threshold 1 in this calibration, but the difference was not statistically
significant and sits within the measured run-to-run variation (see `docs/reliability_audit_results.md`:
repeating the identical frozen condition alone produced 4–5 discordant problems, the same size as the
1-vs-2 gap here). Thresholds 2 or 3 must **not** be described as having "beaten" threshold 1 — the
data supports "tied with each other, and not distinguishable from 1 at this sample size," nothing
stronger.

## 3. The cost advantage does not survive an outlier check

Threshold 3 appears 16% cheaper per solve. That advantage rests on a single run: under threshold 2,
**Prob149 hit the hard cap at 20 iterations and consumed 107,856 tokens** — 30% of that arm's entire
spend. Removing that one problem reverses the ranking:

| threshold | tokens/solved, all 30 | minus Prob149 | median tokens per problem |
|---|---|---|---|
| 1 | 23,687 | 21,570 | 7,696 |
| 2 | 21,084 | **14,740** | 4,122 |
| 3 | 17,613 | 15,404 | 4,122 |

The medians for 2 and 3 are identical to the token. The apparent cost difference is one pathological
trajectory, not a property of the threshold.

## 4. Most compute is spent on problems that are never solved

| threshold | tokens on unsolved problems | share of total |
|---|---|---|
| 1 | 324,709 | 91% |
| 2 | 308,892 | 86% |
| 3 | 248,764 | 83% |

This is the motivating measurement for the project: **83–91% of all compute buys nothing**, measured
on real runs under a hand-written controller. It is the budget a learned stopping policy is competing
for, and it is independent of which threshold is chosen.

## 5. Inference is not bit-deterministic at temperature 0

Three problems produced **different first candidates across arms despite identical derived seeds and
identical actions**. Iteration 1 is `initial_generation`; the policy has not acted yet, so these must
be identical:

| problem | seed | arm 1 | arm 2 | arm 3 |
|---|---|---|---|---|
| Prob028_m2014_q4a | 1892956305 | `1cc98a28…` | `5c1dd882…` | `5c1dd882…` |
| Prob086_lfsr5 | 1804699788 | `37db0667…` | `9a16123b…` | `9a16123b…` |
| Prob149_ece241_2013_q4 | 2123147346 | `3c0727c3…` | `c3a57999…` | `3c0727c3…` |

The seed scheme is not at fault — the same seed was derived and passed in every case. The
nondeterminism is in the inference stack (Ollama/GPU numerics or batching) and is invisible to the
harness. Consequences: paired runs are **approximately**, not exactly, paired; "identical prefixes"
(D-29) holds for most problems but is not guaranteed; and a difference of one or two problems between
arms cannot be attributed to policy with confidence. It does not bias this sweep — the effect appears
in 3 of 30 problems and favours no arm — but it must be characterised before any claim that rests on
exact reproducibility.

## 6. One problem is lost to infrastructure, not policy

`Prob089_ece241_2014_q5a` terminated with `generation_failed: timed out` at **0 iterations in all
three arms** — the model never returned a first candidate. This is a harness/serving failure, not a
stopping decision. It is identical across arms so it does not affect the comparison, but it is one
problem in thirty being discarded before the loop starts.

## 7. Prob089 recovery — LOCAL machine, not NSCC (2026-09-15)

D-37/D-44 diagnosed Prob089 as a runaway generation with no length cap, hitting the 300s client
timeout before returning anything (§6 above). `verilog_pipeline.ask_model()` now caps every call at
`num_predict=2048` and records `done_reason`. **NSCC was unavailable** when this was checked, so the
recovery ran on a **local machine** (laptop Ollama) instead of the originally-planned NSCC job,
using the same configured model name (`qwen2.5-coder:7b`), seed, temperature, and code path, on the
same problem and thresholds.

| threshold | solved | termination | iterations | tokens | calls | done_reason | largest single completion |
|---|---|---|---|---|---|---|---|
| 1 | No | `saturated(5≥5)` | 12 | 43,796 | 36 | all `stop` | 864 tokens |
| 2 | No | `saturated(5≥5)` | 9 | 27,824 | 22 | all `stop` | 977 tokens |
| 3 | No | `saturated(5≥5)` | 9 | 29,003 | 23 | all `stop` | 977 tokens |

**What this confirms:** every one of the 81 calls across the three thresholds finished on its own
(`done_reason: "stop"`), none within reach of the 2048-token cap, and each run reached the verifier
repeatedly (`best_metric.tier_name = "FUNCTIONAL"`, i.e. iverilog compiled it and vvp compared it
against the reference — concrete mismatch counts of 209/436, 208/436, 208/436). Before the fix this
problem produced zero iterations and zero verifier contact in all three arms. With the cap-enabled
code path, Prob089 completed normally and reached the verifier in all three recovery runs; no new
runaway occurred. The cap's request-level enforcement is covered by the D-44 unit tests, but this
recovery did not observe the cap binding because every call ended naturally with
`done_reason='stop'` below 2,048 generated tokens.

**What this does NOT change:** Prob089 was **not solved** under any of the three thresholds, so it
cannot move any threshold's solve count — it was 0 wins before (never attempted) and 0 wins now
(attempted, failed). The frozen ranking (2 and 3 tie at 17/30, both ahead of 1's 15/30, not
statistically distinguishable per §2) is unchanged.

**Scope of this evidence, stated plainly:**
- It shows Prob089 completing normally and reaching the verifier under the cap-enabled code path,
  with no new runaway — it does not demonstrate the cap's own enforcement (truncation), since no
  call needed it; that request-level behaviour is covered separately by the D-44 unit tests.
- It supports "Prob089 does not overturn the solve ranking" — solve counts are unaffected because it
  stayed unsolved.
- It is **not** an official NSCC A100 token-cost measurement, and its token counts are **not**
  merged into the totals in §1/§3/§4 above. Those NSCC totals still exclude Prob089 exactly as
  measured on 2026-09-12; this local run is reported separately, on its own line, on purpose.

Trajectories: `results/ace/prob089_recovery/prob089_recovery_local_20260915T122037_seed0/reset_after_{1,2,3}/run/`.

## Implications

1. **Freeze `reset_after_no_improvement = 2`** (see D-33). The sweep found no evidence to change it:
   2 and 3 tie exactly on solves, their median cost is identical, and 3's apparent cost advantage is
   one outlier. D-31 pre-registered this outcome ("the metric being flat across {1, 2, 3} — keep 2,
   and say why"). This is now a *measured* default rather than an inherited one, which is the whole
   point of running it.
2. **The controller is now frozen** and trajectory collection can begin.
3. **Prob089's generation timeout is fixed and confirmed (§7).** Recovered locally (NSCC was down);
   it remains unsolved under all three thresholds, so the frozen ranking above is unaffected.
4. **Characterise the temperature-0 nondeterminism** before making any claim that depends on exact
   run-to-run reproducibility.

## Limitations

- **n = 30, single seed, one model.** Four discordant pairs is far too few to separate arms; this
  sweep is powered to detect a large effect and found none.
- `subset30` is **stratified toward harder problems**, so 50–57% here is not comparable to solve
  rates quoted on the full benchmark or on the first-30 easy set.
- Greedy decoding (temperature 0.0) throughout — and, per §5, not deterministic even so.
- Tokens are real Ollama counts (generation + reflection calls), not estimates. Wall-clock is not
  reported as a cost metric: it is contaminated by cluster load.
- Every number here is computed from the trajectory records by `docs/` analysis over
  `results/ace/calibration/calibration_20260912T171136_seed0/`, not from remembered values.
