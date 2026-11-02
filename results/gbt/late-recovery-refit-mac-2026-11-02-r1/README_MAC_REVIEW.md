# Native Mac refit and replay — 2 November 2026

The refit and replay completed on the Mac. Four new model artifacts are trained on 545 labelled states from 43 repair histories of the same 35 distinct tasks. Earlier models and raw records are preserved. No live LLM calls, jobs or deployment occurred.

## Result

The extra runs modestly improve prediction error on the original held-out examples. They do not resolve premature stopping on the late-success development task. A small zero-loss grid point improves, so “no improvement at all” would overstate the result.

| Inputs | Before: error | After: error |
|---|---:|---:|
| history | 0.1607 | 0.1545 |
| history_text | 0.1495 | 0.1417 |
| history_sim_formal | 0.1713 | 0.1678 |
| history_sim_formal_text | 0.1677 | 0.1583 |

These errors are scored on the same original 434 examples with the same scoring weights. Training changes include additional histories and recomputed within-task duplicate weights. Improvements are small and uneven across the 16 source-family groups. Do not interpret them as improved stopping safety.

## VerilogEval development replay

| Cutoff | Old history + text | New history + text |
|---|---|---|
| 0.01 | 0.26% saved; 80/80 kept | 6.53% saved; 80/80 kept |
| 0.05 | 48.41% saved; 76/80 kept | 46.93% saved; 76/80 kept |
| 0.1 | 55.88% saved; 76/80 kept | 55.01% saved; 76/80 kept |
| 0.2 | 57.45% saved; 76/80 kept | 57.86% saved; 76/80 kept |

Replay totals match Claude's reported results exactly. At cutoffs from 0.03 upward, both new replayed models still lose all four repeats of Prob079, whose solutions arrive at attempts 18–19. The new training runs contained no success after attempt 8. This supports the missing-late-example explanation but does not prove it is the only cause or rule out limitations in features, calibration or task transfer.

The 80 successes are repeated runs of 20 solved tasks within the same 30 development tasks, not 80 independent problems. No cutoff was selected. These already-exposed histories are development evidence. Formal-gated training and testbench-based evaluation have different targets; formal inputs were not supplied to the default benchmark replay.

## Verification and cost

Independent checks recompute every duplicate weight from each variant's actual columns and every held-out score. Three duplicate groups retain conflicting observed outcomes. Each task retains total weight one across seeds. All 17,709 expected training inventory paths are present; the fitting runner verifies their hashes before/after. The 2,095 development files match the earlier inventory. Model reload, prefix-only inputs, outcome-field exclusion and task-disjoint folds pass. Main-scope native scores reproduce the cloud conclusions; sub-scope differences are recorded in MAC_CHECKS.json.

Warm Mac median text extraction: 0.444 ms; history preparation: 2.115 ms; new history+text prediction: 0.571 ms. These are separate component medians, not an end-to-end latency. Startup, disk reads and LLM reflection generation are excluded; this is not live NSCC cost.

The raw replay cost.json inherits a hardcoded cloud-description string. Correct native metadata is in cost_native_mac.json in the native replay folder; the original output was preserved.

## Next decision

Do not automatically collect more repeats of these four tasks or add a neural network solely on these findings. Decide the tolerated loss of successful solutions and design the next development experiment around that objective. Keep the earlier models in the comparison: the B1–B5 history model had a stronger conservative point on this development set. A final claim requires an untouched evaluation set and a stopping rule fixed before examining its outcomes.
