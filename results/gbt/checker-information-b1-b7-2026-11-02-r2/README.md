# B7 data and GBT update — 2 November 2026

B7 is verified and the three fixed GBT variants are retrained. Original collection records and earlier models were preserved. The interrupted r1 folder is incomplete; use this r2 folder.

## What B7 adds

- PMP address match: reached 20 attempts without verified success; eight attempts used prohibited language constructs.
- ALU: verified success at attempt 6.
- 26 candidates, 128,863 tokens, 24 labelled decision states (5 positive, 19 negative), no unresolved states. One model call hit its output-length limit.

Across B1–B7: 43 problems/runs, 22 successes, 20 capped runs and 1 unresolved run. There are 434 labelled decision states from 35 problems: 54 followed by eventual success and 380 without success within the recorded run. Another 15 states remain censored. These are related snapshots of repair histories, not 434 independent problems.

## Comparison

Each source family is held out in turn. Related projects stay together. Every task contributes the same total training and scoring weight. Hyperparameters and feature sets are unchanged. A label describes success under this particular repair policy and budget.

| Inputs | Prediction error (Brier; lower is better) | Warm Mac full-data fit |
|---|---:|---:|
| Repair history (15 inputs) | 0.1607 | 39.5 ms |
| History + simulation (18 inputs) | 0.1628 | 44.6 ms |
| History + simulation + formal (22 inputs) | 0.1713 | 45.9 ms |

History alone has the lowest error in this update. Adding more checker inputs did not improve this comparison. This does not establish that those inputs are useless: the sample is small and the results depend on which histories were collected. Scores against earlier fits are not a controlled before/after comparison because the test population changed.

The checked-candidate-only analysis has 176 states from 28 tasks. Its errors are repair_history: 0.2100, repair_history_tests: 0.2403, repair_history_tests_formal: 0.2651. Removing qadd or the known near-duplicate task also leaves history alone lowest in this update.

The predeclared diversity criteria still do not all pass. Too few source families contain both successful and unsuccessful task histories (two across all decision types, one for checked candidates; the target is three). This remains exploratory work.

Fit times above are one measurement per final model in an already running Mac Python process. They include imputation and fitting, but exclude imports, matrix preparation and saving. They do not measure live NSCC controller overhead.

## Next step

Evaluate these fixed candidates through the VerilogEval development bridge, with explicit feature-contract handling. These saved models use checker_information_comparison/v1 and must not be silently substituted into a bridge expecting reduced_numeric_inputs/v1. Formal inputs are unavailable in the default VerilogEval loop. Keep the benchmark success definition and the formal-gated training target distinction visible.

No benchmark was evaluated in this update, no cutoff was chosen, and no model was deployed. No new token-saving or benchmark-performance claim follows from this fit.

Evidence: summary.json, verification.json, readiness.json, predictions.json, folds.json, fit_costs.json, input_hash_inventory.json, final_checks.json, and the three model files.
