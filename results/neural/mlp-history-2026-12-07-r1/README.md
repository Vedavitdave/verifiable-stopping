# First neural stopping model: MLP vs history GBT (7 Dec 2026)

**Question.** Does a small feedforward network make better stopping predictions than the saved Mac-refit history GBT? Both use the same inputs and data: the same 15 history features, the same 545 labelled decisions from 35 tasks, the same 16 source-family folds and the same per-task weights. The 15 censored decisions were excluded from fitting.

**Setup.** The settings were fixed in `plan.json` before any fit. The network has one hidden layer of 16 ReLU units and uses the GBT's imputer followed by a StandardScaler. It is fitted with L-BFGS, L2 alpha=1.0, at most 5000 iterations, seed 0. Seeds 1–4 are reported only to show sensitivity to the starting point. Runs were native on macOS 15.5 arm64, Python 3.14.6, scikit-learn 1.9.1 (`.venv-gbt`). Nothing was installed, no model calls were made and no NSCC jobs were run.

## Result

| | History GBT (saved) | MLP 1×16 (seed 0) |
|---|---:|---:|
| Held-out weighted Brier, 545 rows (lower is better) | 0.1542 | **0.1381** |
| Families better / worse (of 16) | | 9 / 7 |
| Difference, family bootstrap mean [95% interval] | | −0.018 [−0.068, +0.015] |
| Seeds 1–4 Brier | | 0.1376–0.1379 |
| Highest replay saving with 80/80 runs kept | 2.15% (cutoff 0.01) | **10.91%** (0.005) |
| Highest replay saving with 76/80 kept | **57.86%** (0.2) | 46.94% (0.1) |
| Highest replay saving with 74/80 kept | 59.16% (0.3) | **62.88%** (0.3) |
| Prob079 (all 4 repeats) | lost at cutoffs ≥ 0.02 | lost at cutoffs ≥ 0.01 |
| Median fit time per fold | 0.044 s | 0.052 s |
| Warm prediction time per decision, median | 0.474 ms | 0.463 ms |

For reference, a constant prediction at the training base rate scores Brier 0.2906.

**Prediction.** The MLP's Brier is about 10% lower, and the result barely changes across seeds. With only 16 families, though, the bootstrap interval includes zero, and 7 of 16 families get worse. The gains come mainly from small families whose held-out decisions are all positive (for example gisselquist, 4 rows: 0.331 → 0.064). The MLP is worse on the large families that are mostly negative: thead (171 rows) 0.110 → 0.142, jotego (96) 0.092 → 0.120, ettus (61) 0.125 → 0.153.

**Stopping.** The MLP's scores are more spread out, so the same cutoff means different things for the two models. Neither model is better at every level of solves kept:
- With all 80 runs kept, the MLP saves 10.9% of tokens; the GBT saves 2.2%.
- With 76 kept, the GBT saves more (57.9% vs at most 46.9%).
- At cutoffs 0.15–0.2 the MLP also loses one Prob028 run; the GBT keeps it at those cutoffs.

**Prob079.** Both models lose all four repeats once the cutoff is high enough. The MLP's lowest scores are smaller (0.005–0.008 vs 0.016–0.020), so it loses Prob079 from cutoff 0.01, where the GBT still keeps it. At a given cutoff the MLP usually stops later (for example 0.02: attempts 15–16 vs 13–14), but the successes arrive at attempts 18–19. Like the GBT, the MLP has no training examples of late success: the 275 decisions after attempt 8 are all negative (the 2 Nov diagnosis counted 220 before seeds 1–2 were added), and the last positive decision is at attempt 7.

**Interpretation (hypothesis, not proven).** The MLP gives the same picture as the GBT with smoother scores. It cannot learn late recovery from data that contains none. The Brier gain is not clearly beyond family-level noise, and the replay trade-off is mixed. On this data and these inputs, the model type is not what limits stopping.

## Checks (all passed)
- **Rows and weights.** Rows, labels, groups and weights equal the saved GBT predictions. Weights were also recomputed independently, and each task totals 1. Every task and every project lies in exactly one fold, and the folds equal the saved `folds.json`.
- **Preprocessing.** It is fitted on training rows only; this was asserted for every fold.
- **GBT reproduction.** An in-process GBT refit reproduces the saved held-out predictions to within 1e-12, and the final model exactly matches the saved `history.joblib`.
- **Convergence.** All 81 MLP fits converged (at most 560 of 5000 iterations) with no warnings.
- **Replay.**
  - 971 failed decisions were scored, and every one passed the future-change (prefix-only) check.
  - The GBT reproduces its saved replay scores and grid exactly, and saturation(5) matches the saved result.
  - The 2,095 history files were unchanged before and after.
  - No VerilogEval data was used in fitting, and no cutoff was selected.
- **Reload.** `verify_reload.py` reloads the model and reproduces the in-sample predictions, the held-out fold predictions (refit) and the replay probabilities exactly, along with both Brier scores (`reload_check.json`).

## Caveats
- **Development data only.** The 80 successes are 4 repeats of 20 tasks, and all VerilogEval problems have been seen before. There is a target mismatch: training success requires simulation and formal equivalence, while replay success is the testbench only. VerilogEval also includes sequential tasks, and the training tasks are combinational.
- **Timing excludes most costs.** It covers prediction only, in a warm process. Feature preparation (shared by both models), start-up and LLM costs are excluded.
- **Settings were not tuned.** One fixed configuration was tested, so a different size or regularisation could do better or worse.

## Files
`plan.json` (pre-registration) · `scores.json` · `predictions.json` · `fold_checks.json` · `convergence.json` · `fit_costs.json` · `history.joblib` (final MLP, text_input_comparison/v1 contract) · `replay.json` · `prob079.json` · `replay_predictions.json` · `prediction_cost.json` · `replay_validation.json` · `reload_check.json` · `code/` (scripts and run log) · `SHA256SUMS`
