# Completed late-recovery probe — 2 November 2026

Stage A (seed 1) and stage B (seed 2) are complete and verified. Both used the same four existing external tasks, pinned packages, model and repair/checker policies. The original seed-0 runs all hit the cap.

| Task | Seed 0 | Seed 1 | Seed 2 |
|---|---|---|---|
| c906_booth_code33 | Cap 20 | Cap 20 | Cap 20 |
| uhd_float_to_fixed | Cap 20 | Solved at 5 | Cap 20 |
| ot_hamming_enc22 | Cap 20 | Solved at 7 | Solved at 7 |
| cvw_comparator16 | Cap 20 | Cap 20 | Cap 20 |

## Findings

- Three of eight new runs succeeded, at attempts 5, 7 and 7. There were zero successes at attempts 9–20. Five runs reached attempt 9; none subsequently succeeded. These five histories cover only three distinct tasks and are not a large independent sample.
- All four tasks have different complete candidate histories across seeds 0, 1 and 2. Seed 2 also differs from seed 1 within their shared attempt range. Recorded derived generation seeds recompute correctly. Different sequences do not establish statistical independence.
- This supports the idea that one failed run is not a permanent negative label for a task. Labels describe what happened in that particular run. It does not provide the late-positive examples missing from the current training data.
- No output truncations, unknown halts, task-identity/configuration problems or missing runs occurred in either new stage. All 119 new candidate files match recorded raw and normalized hashes; saved adapter rows rebuild identically.
- Total cost: 453,152 tokens, 795.5 seconds of model time across the two stages. This is below the 681,410-token projection because some runs solved early. No general cost bound follows.

## Data ready for a future fit

The probe adds 111 labelled states: 16 positive, 95 negative. A separately rebuilt pooled dataset has 545 labelled states (70 positive, 475 negative) across 43 labelled histories of the same 35 distinct problems. Another 15 states remain censored. No earlier label or numeric feature value changed. Pooling recomputes per-task weights and duplicate-state diagnostics in this new derived file only.

Numeric duplicate-state groups: 3; groups with conflicting labels: 3. If fitting next, keep each related-source family together, give each task a fixed total weight across all its seeds, and handle duplicates explicitly. Different outcomes for identical observed states are possible because future samples differ; do not delete inconvenient outcomes.

**The current GBT artifacts remain trained on 434 states. No retraining, cutoff selection, benchmark replay or model deployment was performed here.**

## Interpretation and next step

Do not expand automatically to all 20 capped tasks or declare early stopping safe from zero late successes in this small, deliberately selected probe. The probe did not fix the absence of late-positive training examples. A fixed-setting comparison with the 111 extra states is possible, but any improvement must be measured rather than assumed. Preserve VerilogEval as development/evaluation evidence; do not train on its late-success cases.

Evidence: audit.json, combined_audit.json, seed_comparison.json, seed_diversity.json, input_inventory.json, adapter_rebuilt.json and pooled_dataset_unfitted.json. Local downloads were inventoried; no independently supplied remote checksum inventories were available. Original raw records and existing model files were not edited.
