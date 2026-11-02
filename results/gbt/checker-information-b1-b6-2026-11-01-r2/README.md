# B6 review and updated GBTs

B6 retry completed seven live runs: three solved, four reached the fixed 20-attempt cap, none unresolved. It adds 82 labelled decision states: 6 with later success and 76 without success in the remaining recorded budget. All six positive states come from the Hazard3 shifter run; two other solved tasks passed immediately and add no failed-attempt states.

| Task | Outcome | Attempts |
|---|---|---:|
| c910_decd_special | cap | 20 |
| c910_fadd_close_s0 | cap | 20 |
| cva5_fp_special | solved | 1 |
| hazard3_shift_barrel | solved | 7 |
| j80_jump_test | solved | 1 |
| uhd_cic_dec_shifter | cap | 20 |
| uhd_float_to_fixed | cap | 20 |

Across B1–B6: 41 problems/runs, 21 solved, 19 capped and one unresolved. There are 410 labelled states from 33 problems, plus 15 censored states retained from B1. Labels describe this policy and budget, not whether a task is intrinsically solvable.

All 89 B6 candidate hashes and task identities were checked. Saved B6 rows/labels/features were rebuilt identically; all B1–B5 rows are unchanged. No duplicate run/state keys or pooled checker contracts were introduced. Only live seed histories are included: failed B6 r1 and every preflight/scripted run are excluded. The local input inventory contains 13378 verified files. No independent remote checksum inventory was provided.

B6 spent 533,513 model tokens, 1,022.2 seconds in model calls, 9.27 seconds in Icarus and 6.0 seconds in Yosys. The live collection phase lasted 1,044 seconds. There were 22 language rejections and zero formal rejection events. All 20 truncated calls were decoder generations; 16 of its candidates failed compilation. These are output-limit/policy-constrained histories and are not evidence that the design cannot be generated.

## Updated fixed models

The three GBT variants were refitted with the existing fixed settings and task-balanced weights. Related sources are held out together, including openc906/openc910 (T-Head), Hazard3/Nyuzi functional overlap, jotego, PULP and Gisselquist. No threshold, hyperparameter, benchmark split or live controller was changed.

| Inputs | Probability error, all 410 states | Probability error, checked-only 171 states | One full-data fit on Mac |
|---|---:|---:|---:|
| Repair history | 0.1691 | 0.1896 | 37.9 ms |
| History + simulation | 0.1611 | 0.2132 | 42.6 ms |
| History + simulation + formal | 0.1688 | 0.2426 | 45.0 ms |

Error is task-weighted Brier score; lower is better. The constant-score baseline is 0.2850 on all states and 0.2730 on checked-only states. Simulation inputs rank best overall; history alone ranks best after checked candidates. Removing the known near-duplicate also reverses the overall ranking. Extra inputs are not consistently better. The larger-data score cannot be interpreted as a controlled improvement over the previous fit because the task population and group composition changed.

Fit times are one observed fit per model in a warm local Python process, including imputation and tree fitting but excluding input-matrix preparation, startup, serialization and the separate held-out development fits. They are not NSCC live overhead measurements. Per-fit wall/CPU timings are saved in fit_costs.json.

The original readiness criteria remain unmet: only two related-source groups contain both positive and negative task histories, versus three required; checked-only histories also have 9 positive-continuation runs versus 10 required. These are exploratory development models. Independent VerilogEval evaluation, new-model stopping-token savings and deployed prediction cost remain unmeasured. All artifacts retain checker_information_comparison/v1; they are not silently substituted into the default benchmark bridge.

Exact checks: experiment.py, verification.json, input_hash_inventory.json, predictions.json, folds.json, readiness.json and fit_costs.json. Old models and raw histories remain unchanged. No installs, jobs, commits or pushes were performed for this update.
