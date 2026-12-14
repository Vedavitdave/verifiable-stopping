# Wave C refit comparison: frozen plan (9 Dec 2026)

Frozen in `plan.json` (sha256 `aa855e2b…63e5`, 07:11 UTC) while C2 job `26440784.pbs101` was queued or running. **No C2 outcome, file or log was read.** The experiment refuses to run if any frozen file changes.

**Question:** does adding the Wave C late-recovery decisions to training improve stopping for the history GBT and the 1×16 history MLP enough to justify a larger collection or a fresh evaluation?

## Already known before freezing (C1)
- **Late recoveries:** 3 verified, in 3 distinct tasks and 3 families: cvw_clmul at attempt 19, c906_plic_arb4 at 14, ot_hamming_enc22 at 18.
- **Other runs:** 6 capped at 20; serv_rf_if censored (interface-mismatch gate halt). Audited clean.
- **Dry run** (`dry_run_c1.json`; data only, no fitting): 162 labelled decisions (48 positive, 114 negative) and 13 censored, all from serv_rf_if. 24 positive decisions come after attempt 8.

**Independent late evidence from C1:**

| Run | Task | Family | Late positive decisions |
|---|---|---|---:|
| seed_1/cvw_clmul | cvw_clmul | cvw | 10 |
| seed_3/ot_hamming_enc22 | ot_hamming_enc22 | opentitan | 9 |
| seed_1/c906_plic_arb4 | c906_plic_arb4 | thead | 5 |

So there are 3 runs, 3 tasks and 3 families. The 24 decisions are not independent: every decision in one run shares that run's outcome. The original 545 rows contain 0 late positives. Wave C adds runs of 10 existing tasks and **no new task or family**.

**C1 held-out scoring rows by family** (labelled decisions / late positives): cvw 37/10, ettus 19/0, jotego 38/0, thead 32/5, opentitan 36/9. serv has none, because its only C1 run is censored.

## Design
- **Arms:** for each model, train on (a) the original 545 decisions, or (b) the original rows plus Wave C (C1 + C2), on the same 16 source-family folds. Every seed of a task stays in its family's fold.
- **Data:** rebuilt from saved trajectories with the unchanged builder and manifest. The original pool must rebuild exactly, and each Wave C sub-batch must reproduce its saved adapter output. Censored decisions are never fitted or scored, and VerilogEval is never fitted.
- **Weights:** the existing rule. Identical history vectors within a task share one weight, and each task totals 1 across all its seeds. Each arm's training weights are computed on its own training set.
- **Scoring:** both arms are scored on the same rows with the same weights within each comparison.
  - Comparison 1: the original 545 held-out rows, with the original weights.
  - Comparison 2: the Wave C held-out rows, with weights computed on the Wave C rows.

  Each comparison reports a family bootstrap and the mean predicted probability on late positives and late negatives. The two comparisons are never compared with each other.
- **Models:**
  - the GBT with its fixed parameters;
  - the MLP with the 7 Dec settings: seed 0 is primary, seeds 1–4 are a sensitivity check only.
- **Reproduction checks:** the original arm must reproduce the saved held-out predictions and the saved replay probabilities exactly.
- **Replay:** the same four VerilogEval development runs and 14-point grid, with no cutoff selected. The report gives:
  - matched retention at 80/80 and 76/80: tokens saved and tasks lost;
  - the Prob079 stop attempt for each repeat at each cutoff;
  - every other success lost.

## Decision rule (frozen; screening thresholds, not significance tests)
For each model:
- **Stopping gain:** the pooled arm saves ≥2.0 percentage points more tokens at 80/80 or at 76/80.
- **No harm:** the original-row Brier rises by ≤0.005.
- **Wave C prediction improves:** the Wave C-row Brier change is below 0.

Outcomes:
- **supports_fresh_evaluation_and_larger_collection:** at least one model shows all three. The replay is exposed development data and the late positives come from few tasks, so this justifies a fresh evaluation on untouched histories and a larger collection to widen task and family coverage. It is not a claim of better stopping.
- **prediction_only_no_stopping_gain:** Wave C-row prediction improves, but no model gains without harm. A larger collection is not justified on stopping grounds alone.
- **no_improvement:** neither improves. Report it, and do not expand on stopping grounds.

Harm flags and the independent late evidence at run, task and family level are always reported.

## Files
- **Plan:** `plan.json` (frozen), `PLAN.md`
- **Code:** `pooled.py` (builder and weights), `experiment.py` (fits, scoring, replay, decision), `dry_run.py`
- **Dry run:** `dry_run_c1.json`
- **Scripts:** `run_mechanics_check.sh` (optional), `run_final_after_c2_audit.sh`
- **Checksums:** `SHA256SUMS`

## Implementation correction (9 Dec, before any fitting; design and thresholds unchanged)
The first final run stopped in `pooled.py` before fitting, with "wave rows differ when pooled". No output folder was created and no score was computed.

**Cause:** the builder numbers duplicate groups `dup-NNN` across the whole row set of each build, so the ID strings depend on the build's scope.
- Between the pooled and Wave C-only builds, membership is identical and the IDs are offset by 3 (20 Wave C rows).
- Against the saved per-sub-batch adapter output, 5 rows per sub-batch become grouped once pooled, with the identical early state of the same task's run in the other stage.
- No group mixes original and Wave C rows.

**Not used by the refit:** nothing in the refit reads this field; all weights are recomputed from the history features.

**Fix:** Wave C comparisons now ignore only that ID string and check group membership strictly instead. Every other field is still compared exactly, and original rows keep their exact IDs. `regression_c1_c2.py` checks C1+C2 and the C1-only path, and 5 negative cases are all caught. The launch scripts now return Python's exit status.

**Record:** `plan.json` `implementation_corrections` holds the details and old/new hashes. The C2 audit and the wave report are now also pinned.
