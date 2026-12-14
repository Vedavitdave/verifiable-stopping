# LSTM sequence experiment (frozen 2026-12-10, before any fit on real labels)

**Question.** Does the order of earlier repair attempts help predict eventual verified success
(Icarus pass and formal-gate accept) and improve stopping, beyond the current state's 15 history inputs?

**Data.** The pooled Wave C dataset: 821 labelled decisions (545 original + 276 Wave C) in 62 labelled
runs, rebuilt by `prepare.py` with the unchanged `work/wave_c_refit/pooled.py` builder. Censored runs
are excluded. VerilogEval is used for evaluation only.

**Arms** (all on the same 16 source-family folds and the same per-task weights):
| arm | input at decision k | notes |
|---|---|---|
| GBT (saved) | current 15 inputs | pooled history GBT, Wave C refit |
| MLP (saved) | current 15 inputs | pooled 1x16 MLP, seed 0 (seeds 1-4 for variation) |
| LSTM-sequence | states 1..k of the same run | 1 layer, hidden 4 (357 parameters); memory reset per run |
| LSTM-current (control) | current 15 inputs only | same architecture, length-1 sequence |

The **control** isolates what the order adds: any LSTM-sequence vs LSTM-current difference is due to
the earlier states, not the architecture.

**Fitting.**
- Per fold: imputer (missing set to 0, plus missing-value indicators) and a standard scaler, fitted on that fold's training decisions only.
- Loss: weighted log loss plus an L2 penalty (alpha 1.0).
- Optimiser: L-BFGS-B, max 5000 iterations, gradient tolerance 1e-4.
- Seeds 0-4; seed 0 is the headline.
- numpy/scipy only (`lstm.py`; gradients verified against finite differences).

**Causality checks.**
- Every prediction equals the prediction from its prefix alone.
- Predictions are unchanged when later states are replaced by noise or removed (training side).
- On replay, predictions are unchanged when later attempts are rewritten or truncated.

**Primary comparison.** Tokens saved on the 4 VerilogEval development references at matched 80/80:
the best of the frozen 14 cutoffs that keeps all 80 full-budget solves. One headline each for GBT,
MLP and LSTM. Also reported:
- the 76/80 result;
- tasks losing solves;
- Prob079 stop attempts per repeat;
- held-out Brier (pooled and split, by family, late positives vs negatives, paired family bootstrap);
- seed variation and timing.

No cutoff is selected. If no cutoff above 0 meets a target, that is stated.

**Decision rule** (frozen; see `plan.json`).
- `order_helps_on_replay` requires all of:
  - LSTM-sequence beats GBT, MLP and the control by at least 2 pp at 80/80;
  - it beats the control in at least 4 of 5 seeds;
  - its Brier is within 0.005 of the best comparator.

  This would justify testing a **frozen policy on fresh tasks**; it is not itself a claim.
- `order_helps_prediction_only` if the sequence model's Brier beats the control by at least 0.005 without the stopping gain.
- Otherwise `no_evidence_order_helps`.

**Caveat known in advance.** The late evidence is thin. All 29 positive decisions after attempt 8
come from 4 runs, 3 tasks and 3 families. The replay histories have been inspected many times.
