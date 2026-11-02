# Late-recovery refit and development replay — 2 November 2026

**Short answer.** The extra runs made the models slightly better at predicting on held-out source families.
They did **not** materially change stopping on the VerilogEval development histories. Both refitted models
still abandon Prob079_fsm3onehot in all four repeats at every cutoff from 0.03 up. They stop at the same
attempts as before (7–10, well before its success at attempts 18–19), give or take one attempt. The only
replay gain is at the most cautious cutoff on the grid (0.01). There the new history+text model saves
6.53% of tokens and keeps all 80 successes, against 0.26% before. That is a single grid point on histories
already used for development, so it is an observation, not a validated improvement.

## What was done

- **Plan.** `plan.json` was frozen before any fit (sha256 `3080072c…`).
- **Data.**
  - **Pooled dataset.** 545 labelled states (70 positive, 475 negative) from 43 histories of the same 35
    tasks; the 15 censored states are excluded. It was rebuilt from the 9 original run folders with
    `stopping_dataset.build` and is **byte-for-byte identical** to `pooled_dataset_unfitted.json`.
  - **Old rows unchanged.** The 449 earlier rows have unchanged labels and inputs.
  - **Text inputs.** Computed for every state from its own run with the frozen extractor (603 states). Each
    state passed the prefix, outcome-flip and future-rewrite checks. The old rows reproduce their stored text
    values.
  - **Training excludes VerilogEval.** No VerilogEval data was used for training.
- **Variants.** history (15 inputs), history+text (23), history+sim/formal (22), history+sim/formal+text
  (30).
  - The GBT settings, extractor and missing-value handling are unchanged.
  - Each related-source family is held out whole, so all seeds of a task stay in one group.
  - Each task's total weight is 1 across **all** its seeds.
- **Duplicate states.** Recomputed for each variant from that variant's own columns. Every variant finds the
  same 3 groups, all with conflicting labels: `uhd_float_to_fixed` seeds 1 and 2, attempts 1–3. The two
  seeds produced **identical** first three candidates and explanations, then diverged at attempt 4. Seed 1
  solved at attempt 5; seed 2 hit the cap. So text cannot separate them either.
  - Both outcomes are kept. Each copy gets half of one state's weight (0.0119 before task normalisation), so
    an identical state counts once, with a 50/50 outcome.
- **Fitting environment.** Fitted in an Anthropic cloud container (Linux aarch64, Python 3.13) with the
  Mac GBT package versions; no new installs.
  - Refitting the old procedure reproduces the Mac's saved held-out predictions **exactly** for the main
    all-decisions scope (difference ≤ 2.2e-16).
  - In the checked-only, without-qadd and without-near-duplicate sub-scopes, fits differ from the Mac by
    up to 0.0135 in probability. This is probably a Mac/Linux numerical difference when splits tie. So
    old-vs-new comparisons use old predictions refitted **in the same environment**; the Mac numbers are
    also stored.
  - A Mac rerun is listed under "Unrun checks".

## Prediction error on held-out source families (Brier score; lower is better)

**Same examples, so the change can be attributed to the extra training data.** The population is the
original 434 rows with their original weights; only the training data differs.

| Variant | Old training | New training | Families better / worse (of 16) |
|---|---:|---:|---:|
| History | 0.1607 | 0.1545 | 10 / 6 |
| History + text | 0.1495 | 0.1417 | 12 / 4 |
| History + sim/formal | 0.1713 | 0.1678 | 8 / 8 |
| History + sim/formal + text | 0.1677 | 0.1583 | 12 / 4 |

- **Checked-candidate decisions only:** history 0.2100 → 0.2135 (worse), history+text 0.2001 → 0.2042
  (worse), sim/formal 0.2651 → 0.2545, sim/formal+text 0.2623 → 0.2573.
- **Where the gain comes from.** Much of it comes from a few families. The Hazard3/Nyuzi overlap group goes
  from 0.317 to 0.146 (history). Gisselquist gets worse: 0.153 to 0.331.
- **The new runs' own 111 states are predicted worse after adding them** (from other families): history
  0.160 → 0.168, history+text 0.154 → 0.165.
- With 16 groups and one seed per task for most tasks, none of these differences has a significance test.

**Expanded population** (all 545 rows, new weights): history 0.1605 → 0.1542; history+text 0.1486 →
0.1413; sim/formal 0.1719 → 0.1685; sim/formal+text 0.1689 → 0.1589. These are not comparable with the
earlier 434-row scores, because the population differs.

**Fitting cost.** 16 held-out fits per variant, each about 0.12–0.15 s; final fits about 0.13–0.15 s; all
scopes about 32 s of wall time in the container (`fit_costs.json`).

## Development replay

The four fixed-20 runs: 4 repeats of the same 30 tasks, 80 successful problem-runs.
- **Same machinery.** I used the reviewed adapter and the frozen grid, with the explanation's tokens
  charged before each decision and a verifier pass accepted first.
- **Old models unchanged.** They reproduce the Mac-verified replay exactly.
- **Different success rule.** Training success = simulation AND formal on external combinational tasks;
  replay success = the VerilogEval testbench. Formal inputs are unavailable here.

| Cutoff | Old history | Old hist+text | New history | New hist+text |
|---:|---|---|---|---|
| 0.01 | 1.94%, 79/80 (Prob079×1) | 0.26%, 80/80 | 2.15%, 80/80 | **6.53%, 80/80** |
| 0.02 | 40.48%, 76/80 | 36.63%, 79/80 | 35.37%, 76/80 | 32.47%, 79/80 |
| 0.05 | 52.43%, 76/80 | 48.41%, 76/80 | 47.17%, 76/80 | 46.93%, 76/80 |
| 0.1 | 56.58%, 76/80 | 55.88%, 76/80 | 55.35%, 76/80 | 55.01%, 76/80 |
| 0.2 | 59.09%, 74/80 (+Prob131×2) | 57.45%, 76/80 | 57.86%, 76/80 | 57.86%, 76/80 |
| 0.3 | 59.31%, 73/80 | 59.09%, 74/80 | 59.16%, 74/80 | 58.35%, 74/80 |
| 0.5 | 64.88%, 68/80 | 68.07%, 68/80 | 64.87%, 67/80 (+Prob100×1) | 67.17%, 68/80 |

- Between 0.02 and 0.2, every loss is Prob079 (×4), except where noted.
- The existing rule, saturation(5), saves 56.84% and keeps 71/80 (Prob028 ×1, Prob075 ×4, Prob079 ×4).
- All 14 cutoffs, every harmed problem and the per-repeat detail are in `replay.json`.
- **When losses are equal, the new models usually save the same or less.** For example, at 0.05 they lose
  4 like the old models but save 47% vs 52%. **No cutoff was selected.**

**Prob079.** For the new models, the late scores rose only slightly. At attempt 10 of repeat 1, history
moved from 0.077 to 0.097. Late attempts are still around 0.02. First stops:

| Cutoff | Old history (repeats 1–4) | New history (repeats 1–4) |
|---:|---|---|
| 0.1 | 7 / 9 / 8 / 9 | 8 / 9 / 8 / 9 |
| 0.05 | 12 / 10 / 11 / 10 | the same |

The text model at 0.1 moves from 7/9/8/9 to 7/10/8/9. Successes arrive at 18/18/19/18. **Neither model
became meaningfully less likely to abandon Prob079.** This is expected: the new runs added no successes
after attempt 8, so the training data still contains no late recovery.

## Running cost (container, per failed decision, 3 passes over 971 decisions)

| Step | Median | 95th percentile |
|---|---:|---:|
| Text extraction | 1.10 ms | 3.2 ms |
| History inputs (includes code similarity) | 5.0 ms | 38.7 ms |
| New history: one prediction | 1.39 ms | 2.2 ms |
| New history+text: one prediction | 1.22 ms | 2.1 ms |

- **Separately measured:** loading all four models takes 0.03 s.
- **Excluded:** start-up, imports, disk reads, hashing, and all LLM calls. Text inputs reuse the reflection
  the harness already pays for (historical median about 1,024 tokens per failed attempt).
- These are not Mac or NSCC timings.

## Checks

| Check | Result |
|---|---|
| Pooled data rebuilt from the original histories | Exact |
| Old rows | Unchanged |
| Text-input prefix checks | 603 states |
| Future-rewrite checks in the replay | 971 states |
| Final models | Reload and reproduce their predictions |
| Held-out tasks | Disjoint from training tasks |
| Old models vs Mac replay | Match (≤ 2.2e-16) |
| Cutoff 0 | Reproduces the full budget (3,238,237 tokens, 80/80) |
| Tokens as the cutoff rises | Never increase |
| Source files unchanged | All checked: training sources via inventories, and 2,095 development files |
| Existing tests | 22 adapter and bridge tests pass |

**Discarded first run.** My first fitting run had a weighting bug: the duplicate weights of variants 2–4
were split twice. I caught it before reporting, discarded those outputs (`run_log.txt`), and refitted with
the same frozen plan. The final rerun reproduced byte-identical outputs.

## Unrun checks

- **Native Mac refit.** Fitting was not repeated on the Mac. Sub-scope fits may differ slightly; the main
  scope reproduced exactly. Codex can rerun into separate folders:

  ```bash
  cd ~/Documents/URECA/verifiable-stopping
  export VS_REFIT_OUT=/tmp/lr-refit-mac VS_REPLAY_OUT=/tmp/lr-replay-mac
  .venv-gbt/bin/python work/late_recovery_refit/freeze_plan.py && .venv-gbt/bin/python work/late_recovery_refit/experiment.py && .venv-gbt/bin/python work/late_recovery_refit/replay_dev.py
  ```

  Then compare `summary.json`, `replay.json` and `prob079.json` with this folder.

## Interpretation

More seeds of the same four tasks gave the models slightly better calibration elsewhere. They added no
late-success examples, so they could not teach the models that late recovery happens. The development
replay agrees: the cost/benefit curve is essentially unchanged, and Prob079 is still lost. The earlier
diagnosis stands: what is missing is training examples of late recovery, not model capacity or features.
Neither the new runs nor the replay give a reason to deploy or select a cutoff.
