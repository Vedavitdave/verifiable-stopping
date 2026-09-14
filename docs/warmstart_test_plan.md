# Cold-start hypothesis — test plan

**Status:** script and analysis committed; the NSCC job is **not yet run**.

## The hypothesis (D-39)

D-38 established that repeating the frozen threshold-2 condition changes which problems get solved:
5 of 30 flip, and same-policy runs disagree on as many problems as different policies do. That is the
blocker on `baseline-v1`.

D-39 noticed the variation does not look random. The three unstable **first** candidates each take
one of exactly **two** values, and which value appears correlates with whether the run was the first
one after `ollama serve` started:

| run | position in its job | Prob028 | Prob086 | Prob149 |
|---|---|---|---|---|
| cal arm 1 | **first (cold)** | `1cc98a28` | `37db0667` | `3c0727c3` |
| cal arm 2 | second (warm) | `5c1dd882` | `9a16123b` | `c3a57999` |
| cal arm 3 | third (warm) | `5c1dd882` | `9a16123b` | `3c0727c3` |
| rep_1 | **first (cold)** | `1cc98a28` | `37db0667` | `3c0727c3` |
| rep_2 | second (warm) | `5c1dd882` | `9a16123b` | `c3a57999` |

Two attractors rather than a continuum is not the signature of free-floating GPU nondeterminism. It
suggests **server state** — model load, first CUDA allocation, or KV-cache/slot state on a freshly
started server.

**Prediction.** A run that is cold in every respect *except* that one discarded generation has already
been issued should produce the **warm** first candidates.

## What the job does

`nscc/run_ace_warmstart.pbs` — one run, ~16 minutes expected, 2h walltime as slack.

1. Starts `ollama serve` normally and waits for readiness, exactly as the other jobs do.
2. Issues **one** generation directly to `/api/generate` — prompt `"Write the word ok."`, fixed seed
   `999999`, `temperature 0`, `num_predict 32`. The output is discarded; only `done_reason`,
   `eval_count` and duration are logged, as evidence it ran. If it fails, the job aborts before the
   measured run rather than producing an ambiguous result.
3. Runs the frozen threshold-2 condition once, into
   `results/ace/warmup_test/<RUN_TAG>/run`.

### Why the warm-up cannot contaminate the measurement

It is issued by `curl`, **before `run_ace_loop.py` is invoked at all**. The harness is not running, so
the warm-up:

- never enters a trajectory — there is no trajectory yet;
- consumes no candidate slot;
- is never compiled, simulated or verified;
- is never reflected on;
- touches no harness seed, invocation index or retry counter;
- uses a fixed seed the seed scheme never derives (harness seeds come from SHA-256 over
  problem/role/action/invocation).

The `num_predict: 32` cap applies to **that one curl call only**, so the warm-up cannot itself run
away (D-37). `verilog_pipeline.py` is untouched and Prob089 remains unpatched — it will fail in this
run exactly as it always has, which is expected and is not a result.

## Frozen condition

Identical to D-33 and to the repeatability runs: `subset30.json`, `qwen2.5-coder:7b`, base seed 0,
temperature 0.0, `saturation(N=5)`, hard cap 20, `reset_after_no_improvement = 2`, seed scheme v2,
trajectory schema v2, unchanged prompts, actions and verifier. The analyser verifies all nine pinned
fields before comparing; a mismatch stops the analysis.

## Analysis

`verilog_eval_demo/analyze_repeatability.py` gains a `--cold` flag naming which runs were first after
server start. It then reports, per differing problem, whether the cold runs share one value and the
warm runs another — the hypothesis stated as a check rather than assumed. Everything else the
analyser already reported is unchanged.

```bash
python3 verilog_eval_demo/analyze_repeatability.py \
  --cold rep_1 \
  results/ace/calibration/calibration_20260912T171136_seed0/reset_after_2 \
  results/ace/repeatability/repeat_20260913T230821_seed0_reset2/rep_1 \
  results/ace/repeatability/repeat_20260913T230821_seed0_reset2/rep_2 \
  results/ace/warmup_test/<RUN_TAG>
```

Note the warm-start run is **not** labelled cold: that is the point of the test. If the hypothesis
holds it will group with the warm runs and the split stays clean at 3/3.

## Reading the outcome — decided in advance

| observation | reading |
|---|---|
| all three of Prob028/086/149 take the **warm** values; overall agreement ≥ 27/30 | **Supports.** One discarded generation removed the pre-policy variation. Worth 2–3 more warm-start repeats to see whether the solve-set instability falls too. |
| they take the **cold** values | **Weakens sharply.** The warm-up is not the mechanism; the split was coincidence or the cause is elsewhere. Fall back to choosing k for a multi-repeat protocol. |
| mixed, or a new third value appears | **Insufficient.** More variation than the hypothesis allows for. More repeats before any conclusion. |

**One run cannot prove this either way.** A clean pass is one observation consistent with the
hypothesis, not a demonstration that the cause is understood — and it says nothing yet about whether
solve sets stabilise, which is the actual blocker. That needs repeats.

## Submit

```bash
/opt/homebrew/bin/rsync -az --exclude __pycache__ --exclude 'results/' --exclude '.git/' \
  ./ dave0015@aspire2antu.nscc.sg:~/verifiable-stopping/
ssh dave0015@aspire2antu.nscc.sg 'cd ~/verifiable-stopping && qsub nscc/run_ace_warmstart.pbs && qstat -u $USER'
```
