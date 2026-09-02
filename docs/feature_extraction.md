# Hint-line feature extraction

**Date:** 2026-09-02 · **Code:** `verilog_eval_demo/extract_features.py` (schema v4)
· **Tests:** `verilog_eval_demo/tests/test_extract_features.py` (8 passing)
· **Output:** `results/features.jsonl` — 6,313 rows, one per trial record

## What this is

Every VerilogEval testbench already prints per-output-signal diagnostics that the
repair pipeline forwarded to the LLM as raw text and then discarded. This extractor
parses them into structured features. It is the earliest-divergence-time and
diverging-signal-set artifact that Veri-Sure/VeriPilot build dedicated waveform
pipelines to compute — free, and already on disk.

## Provenance checks

- **Grammar is closed.** 26 distinct `Hint:` templates across all 6,313 records.
  The extractor accounts for every one; `hint_unparsed` is **0** over the whole corpus.
- **Nothing was lost to truncation.** `sim_output` was stored raw; the
  `_bounded_verifier_output` cap only ever applied to prompt text. All 4,581
  simulated records carry a complete final `Mismatches: N in M samples` line.
- **Stateless by construction.** One row is a function of that trial's own verifier
  output and nothing else. Cross-trial features are derived downstream, so a later
  trial can never leak into an earlier row.
- **Compile failures are not holes.** 1,732 of 6,313 records (27%) never simulated.
  They get `stage="compile_error"` plus a compile block (first error line, distinct
  error lines, error count) so that all-null does not become a covert proxy for
  "compile error".

## The normalization correction

Testbench length is a per-problem constant spanning **97 ps to 1,000,000 ps**, so
raw picoseconds are not comparable across problems. But the sampling period is a
near-universal **5 ps** (`tb_end_time / sample_total` = 5.0 in 4,533 of 4,581 rows),
so raw ps ÷ period gives **the sample index at which the design first diverged** —
"how many samples it got right before breaking". That *is* comparable across problems.

Restating the finding in samples makes it stronger and monotone. Trial-1 functional
failures (n=689), labelled by whether that run eventually solved:

| First divergence | n | Eventual solve |
|---|---|---|
| sample ≤ 2 | 238 | **2.9%** |
| sample 3–10 | 270 | 14.4% |
| sample 11–100 | 181 | **28.2%** |

Extremes: z = −7.41, p ≈ 1.3e-13. The old two-bin raw-ps framing gave 9.1% vs 28.2%
(3.1×); the three-bin sample-index framing gives ~10× and is monotone.

Interpretation: divergence at sample ≤ 2 means the design is wrong from the first
clock — a structural or reset bug. A 7B almost never recovers from those.

## The correction that matters more

**This feature is a per-problem constant.** Across the 58 problems appearing in
trial-1 functional failures, the divergence sample index varies across arms and
seeds in **1** of them.

So it is a **difficulty prior, not a progress signal**. It is legitimately usable at
trial 1 ("is this problem worth attempting at all?"), but it says the same thing at
trial 5, so it cannot report whether the loop is getting closer.

Two direct consequences:

1. **A held-out *problem* split is now provably mandatory.** Under a random trial
   split, a model reads problem identity straight off this feature and reports an
   inflated held-out score. This is the concrete mechanism, not a general worry.
2. The feature set as it stands is heavy on static difficulty and thin on dynamics.

## Tested and rejected: the delta feature

Hypothesis: if a repair pushes first divergence from sample 2 to sample 40, that is
real progress even though the trial still fails — a forward-looking process signal.

Measured, over 845 runs with ≥2 comparable failing trials:

- Divergence index **moves at all** in 342 (40%); identical in 503 (60%).
- Runs where it moved **forward**: 7.0% eventually solved (n=158).
- Runs flat or backward: 5.7% (n=687).
- **z = 0.62, p = 0.54 — not significant.** The delta feature does not work.

## Tested: why the signal-set stability null happens

HDLFORGE's headline feature (failure-location stability) measured null in the earlier
analysis. The mechanism is now visible: the diverging signal set is **identical across
trials in 830 of 845 runs (98%)**. It has almost no variance to predict with. That is
a stronger negative result than "it measured null" — it explains why.

## The tension this exposes

Across trials, the verifier output barely changes: the signal set is static in 98% of
runs, and the divergence index either does not move (60%) or moves without predicting
anything. The dominant failure mode remains cycling (~81% of multi-trial problems
regenerate a prior candidate).

If almost nothing in the verifier output moves trial-to-trial, a *process* value model
has little to work with beyond "have I seen this candidate before" — which is exactly
the stop-on-repeat hash baseline that already saves 53% of compute at zero solved cost.
The learned model must beat that bar, and this analysis says the verifier text alone
may not be enough to do it.

Candidate responses, in order of cost:
1. Feed the value model **static difficulty + trial index + cycle state** and check
   whether it beats the hash on tokens-per-solved. If the win comes from difficulty
   triage (abandoning hopeless problems early) rather than progress tracking, that is
   still a real and reportable contribution — it just is not the "process value"
   framing.
2. Look for dynamics **inside the candidate code** rather than the verifier output
   (AST edit distance between successive candidates), which is where the variance
   actually lives.
3. Accept the negative result and report it: for a 7B on VerilogEval, verifier-output
   process signals are dominated by a hash.

## Standing limitations

Single model (7B), single benchmark, single decoding regime. All numbers here are
correlational and pooled across arms and seeds; the trial-1 table conditions on
failure and is labelled by an outcome from the same run, so it is a description of the
corpus, not a validated predictor. Only 58 problems contribute to the trial-1 table.
