# Frozen text-input comparison — 2 November 2026

The eight proposed text-derived inputs give a modest improvement in this source-held-out development comparison. This is exploratory evidence, not a benchmark result or proof of safe early stopping.

## Data and timing

Same 434 labelled decision states from 35 task histories across 16 related-source groups as the B7 update. All 43 collected problems are preserved; 15 censored states remain excluded from fitting. Weights give each task the same total contribution. Feature rules and GBT parameters were fixed before fitting; no cutoff or hyperparameter was selected.

Each training example is joined by task and attempt number to its actual source record. The extractor passes 491 prefix checks: removing later attempts leaves current inputs unchanged. Outcome fields do not affect the chosen inputs. Existing numeric inputs, labels and records are preserved. The two original baseline models reproduce their earlier scores exactly.

Current-explanation inputs are available because this harness generates reflection before the next stopping decision. The lag sensitivity uses the previous iteration for reflection-derived inputs while retaining current compiler inputs. This does not measure the savings or policy effects of moving the actual decision earlier.

## Results

Brier error measures the accuracy of probability predictions; lower is better. Each related-source group is excluded from fitting when scoring its examples.

| Inputs | All decision types | Checked-candidate decisions only |
|---|---:|---:|
| History (15 inputs) | 0.1607 | 0.2100 |
| History + text (23 inputs) | 0.1495 | 0.2001 |
| History + text, previous reflection | 0.1483 | 0.2105 |
| History + simulation + formal (22 inputs) | 0.1713 | 0.2651 |
| History + simulation + formal + text (30 inputs) | 0.1677 | 0.2623 |

History + current text improves 11 of 16 source groups, worsens 5, and ties 0. The aggregate improvement remains when qadd is excluded and when the known near-duplicate task is excluded. The previous-reflection variant is slightly better overall, but does not improve the checked-only comparison. Do not declare a winning timing policy from this small sample.

Compiler inputs are defined for 208 of 434 labelled states; absence is retained as missing rather than a compile failure. Identifier-citation is defined for 79 states. Missing values use the same constant imputation and missing indicators as the earlier models. This classifier is tied to Icarus wording; it is not a general code-language model.

No genuine clarification-request feature was added. Zero matches in these stored explanations does not establish that agents never ask questions; logging and output constraints limit observation.

## Cost

Warm Mac text-prefix extraction plus row preparation and one prediction: median 0.860 ms, p95 1.626 ms (434 states). Startup, disk reads, numeric-feature extraction and the LLM reflection call are excluded. This is not the full live-controller cost. Final model fitting times are recorded in fit_costs.json.

## Next step

Keep these models as development candidates. Test history and history-plus-text side by side on VerilogEval development histories using the same timing, probability cutoffs and accounting for already-paid reflection tokens. The comparison artifacts use text_input_comparison/v1, so the existing benchmark bridge requires an explicit reviewed adapter before using them. Formal inputs remain unavailable in the default benchmark path.

The predeclared source-diversity criteria remain unmet; no new independent tasks were added. Feature design used the same small collection corpus, so source-held-out results are still exploratory. No benchmark was evaluated, no token-savings claim is made, and no model is deployed.

Files: summary.json, per-state predictions.json, folds.json, coverage.json, prediction_cost.json, fit_costs.json, final_checks.json, experiment.py, frozen_text_inputs.py, and five model artifacts.
