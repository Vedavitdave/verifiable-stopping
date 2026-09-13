# Baseline reliability audit — results

**Verdict: `baseline-v1` is NOT justified yet. A specific reliability blocker was found.**

The policy freeze (D-33) stands. What fails is not the baseline's *behaviour* but our ability to
**compare runs**: repeating the identical frozen condition changes which problems get solved by as
much as a policy change does.

**Setup.** NSCC job `19929854.pbs101`, 1× A100, 32m14s wall, both repeats exit 0 (rep_1 16m40s,
rep_2 15m34s). Two repeats of the frozen threshold-2 condition under
`nscc/run_ace_repeatability.pbs`, nothing varied: `subset30.json`, `qwen2.5-coder:7b`, base seed 0,
temperature 0.0, `saturation(N=5)`, hard cap 20, `reset_after_no_improvement = 2`, seed scheme v2,
trajectory schema v2. Compared against the original `reset_after_2` calibration arm — three
observations of one condition. The analyser verified all nine pinned configuration fields identical
before comparing.

**Data.** `results/ace/repeatability/repeat_20260913T230821_seed0_reset2/rep_{1,2}/`.

---

## 1. Per-run summary

| run | solved | candidates | tokens | tokens / solved |
|---|---|---|---|---|
| `reset_after_2` (original) | 17/30 | 131 | 358,433 | 21,084 |
| `rep_1` | 17/30 | 144 | 375,884 | 22,111 |
| `rep_2` | **16/30** | 136 | 347,547 | 21,722 |

| run | verifier_pass | saturated | top_action_exhausted_repeat | hard_safety_cap | generation_failed |
|---|---|---|---|---|---|
| original | 17 | 9 | 2 | 1 | 1 |
| rep_1 | 17 | 11 | 1 | 0 | 1 |
| rep_2 | 16 | 11 | 2 | 0 | 1 |

Solve *count* is stable to ±1. Cost is stable to ±8%. Neither is the problem.

## 2. First-candidate agreement: 27/30

Iteration 1 is `initial_generation` — no policy decision has been made and every run derives the same
seed — so a disagreement here can only come from the inference stack.

**27 of 30 first candidates identical (90%).** The three that differ, with identical derived seeds:

| problem | seed | original | rep_1 | rep_2 |
|---|---|---|---|---|
| Prob028_m2014_q4a | 1892956305 | `5c1dd882…` | `1cc98a28…` | `5c1dd882…` |
| Prob086_lfsr5 | 1804699788 | `9a16123b…` | `37db0667…` | `9a16123b…` |
| Prob149_ece241_2013_q4 | 2123147346 | `c3a57999…` | `3c0727c3…` | `c3a57999…` |

Exactly the three problems flagged in D-34 — the same three, in five independent runs.

## 3. Solve sets are NOT stable — the blocker

| | count |
|---|---|
| solved in all three runs | **14** |
| solved in at least one run | **19** |
| **unstable (solved in some, not others)** | **5** |

| problem | original | rep_1 | rep_2 |
|---|---|---|---|
| Prob028_m2014_q4a | Y | Y | . |
| Prob042_vector4 | . | Y | . |
| Prob075_counter_2bc | Y | . | Y |
| Prob083_mt2015_q4b | Y | . | Y |
| Prob131_mt2015_q4 | . | Y | . |

**One sixth of the subset flips depending on nothing.** Two runs each scoring 17/30 did not solve the
same 17.

## 4. Why this blocks comparison: the noise floor exceeds the signal

Discordant pairs — problems one run solved and the other did not — measured by exact McNemar:

| comparison | policy difference? | discordant | p |
|---|---|---|---|
| original vs rep_1 | **none** | 4 (2:2) | 1.000 |
| original vs rep_2 | **none** | 1 (1:0) | 1.000 |
| rep_1 vs rep_2 | **none** | **5 (3:2)** | 1.000 |
| threshold 1 vs 2 | yes | 4 (1:3) | 0.625 |
| threshold 1 vs 3 | yes | 4 (1:3) | 0.625 |
| threshold 2 vs 3 | yes | 0 | 1.000 |

**Identical policies disagree on up to 5 problems. The threshold comparison disagreed on 4.** The
calibration sweep's policy signal sits entirely inside the noise floor of running the same policy
twice.

This does not overturn D-33 — it *reinforces* the decision not to change the threshold, now for a
stronger reason than "p = 0.625": a 4-problem difference is exactly what two identical runs produce.
What it overturns is any future single-run comparison.

## 5. A concrete, testable lead: cold-start versus warm server

The three differing problems do not vary randomly. They take one of **two** values, and which one
correlates with **whether the run was the first after `ollama serve` started**:

| run | position in its job | Prob028 | Prob086 | Prob149 |
|---|---|---|---|---|
| cal arm 1 | **first (cold)** | `1cc98a28` | `37db0667` | `3c0727c3` |
| cal arm 2 | second (warm) | `5c1dd882` | `9a16123b` | `c3a57999` |
| cal arm 3 | third (warm) | `5c1dd882` | `9a16123b` | `3c0727c3` |
| rep_1 | **first (cold)** | `1cc98a28` | `37db0667` | `3c0727c3` |
| rep_2 | second (warm) | `5c1dd882` | `9a16123b` | `c3a57999` |

**2 of 3 fit a clean cold/warm split across all five runs; Prob149 fits four of five** (cal arm 3, a
warm run, took the cold value). Two stable attractors rather than a continuum is not what
free-floating GPU nondeterminism looks like — it looks like a *state-dependent* effect: model load,
first CUDA allocation, or KV-cache/slot state on a freshly started server.

If that holds, it is **fixable**, and cheaply: a discarded warm-up generation before the first
measured call. That is a hypothesis with 5 observations, not a conclusion — but it is the first thing
to test, and it costs one short job.

## 6. Prob089 — diagnosis confirmed

Reported separately (D-37, `docs/prob089_diagnosis.md`); no patch applied. The audit's `ollama serve`
log is the direct evidence that was missing:

```
slot print_timing: id 0 | task 146082 | n_gen = 36758, tg = 123.58 t/s     <- rep_2
slot print_timing: id 0 | task  35862 | n_gen = 36636, tg = 123.16 t/s     <- rep_1
slot print_timing: id 0 | task 115832 | n_gen =  1258, tg = 139.44 t/s     <- largest legitimate
```

**Exactly two runaway tasks — one per repeat — each reaching ~36,700 tokens**, against a largest
legitimate completion of **1,258** across 117 generation tasks. Both terminated by the 300 s client
timeout at `verilog_pipeline.py:56`, not by the model stopping. This confirms runaway generation
bounded only by the context window, and confirms it is reproducible rather than a random stall: the
same problem, the same behaviour, in both repeats of unpatched code.

The `num_predict = 2048` cap would truncate these at ~16 seconds instead of 300, and sits comfortably
above the 1,258-token legitimate maximum. Excerpt committed as
`results/ace/repeatability/ollama_runaway_excerpt_19929854.log`; the 12.6 MB raw log is not
versioned (retained on NSCC and locally).

The `num_predict = 2048` repair stands as specified. Each occurrence wastes ~5 minutes of A100 time.

## Implications

1. **Do not tag `baseline-v1`.** The pre-registered criterion was that moving solve *sets* is a
   blocker. They moved, on 5 of 30 problems.
2. **Single-run policy comparison is not a valid method for this project** and must not be used again.
   Any comparison needs k repeats per arm with paired testing pooled across repeats, and k has to be
   chosen against the measured floor rather than guessed.
3. **Test the cold-start hypothesis next.** If a warm-up call removes the pre-policy variation, the
   floor may drop far enough that a modest k suffices. If it does not, k must absorb the full floor.
4. **Trajectory collection is not itself blocked by this.** Collection needs a fixed policy producing
   a corpus, not run-to-run determinism, and noise in the corpus is not disqualifying. What is blocked
   is the *evaluation* that follows it. The sequencing decision — collect now, or fix the floor first
   — is D-38.
5. **D-34 is now quantified:** 10% pre-policy first-candidate disagreement, 17% unstable solve
   outcomes, solve-count spread ±1 over three runs.

## Limitations

- Three observations of one condition, 30 problems, one model, one subset, greedy decoding. This
  measures the variation present in **these** runs; it does not bound it, and the true floor could be
  worse.
- The cold/warm correlation rests on 5 runs and 3 problems, with one exception already visible. It is
  a lead to test, not an established cause.
- No claim of bit-level reproducibility is made anywhere, and none is supported.
