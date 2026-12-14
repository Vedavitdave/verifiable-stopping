# Why the stopping controllers fail: diagnostic report (2026-12-14)

Diagnostic only. Scope: the four models are the pooled history GBT and 1×16 MLP (Wave C refit) and the LSTM sequence experiment's sequence and current-snapshot LSTMs (seed 0 unless stated). The work uses only saved predictions, saved models (`results/neural/lstm-sequence-2026-12-10-r1`, `results/neural/wave-c-refit-r1`), the frozen pooled inputs (821 labelled decisions, 62 runs, 36 tasks, 16 families), the saved training trajectories and the four VerilogEval development references. It trained no new variant and made no model generations or NSCC jobs. No frozen file was changed. Every number below is in a file under `out/`. Running `python3 work/failure_diagnostics_2026_12_14/run_all.py` from the repo root regenerates them. It needs pandas, tabulate and matplotlib, which the Mac's `.venv-gbt` lacks, so it ran in the cloud workspace on a copy of the repo.

Labels used below:
- **[verified]**: measured directly here.
- **[hypothesis]**: consistent with the evidence but not tested.
- **[speculative]**: an idea to test.

## 0. Codex's five observations: all reproduced (`out/verify_codex_observations.json`)

| # | Codex observation | Result here |
|---|---|---|
| 1 | LSTM good at attempt 1, worse later | Held-out Brier for LSTM-sequence: 0.118 at attempt 1, 0.246 at attempts 2-3, 0.317 at 4-8 and 0.261 at 9-19. The control's are 0.115, 0.226, 0.272 and 0.104, and GBT's at 9-19 is 0.076. |
| 2 | Prob079 reference 3 flat at about 0.0328 from attempts 11-18 | Its minimum and maximum over attempts 11-18 are both 0.0328 to 4 d.p. The task is solved at attempt 19. |
| 3 | c910_decd_special seed 0 near 0.976 | The score reaches 0.976 by attempt 10 and stays there to attempt 19; the run fails. |
| 4 | c906_plic_arb4 seed 1, GBT about 0.021 at attempt 10 | GBT gives 0.0207 and the run succeeds at attempt 14. |
| 5 | No LSTM seed saves tokens at 80/80, even at the exact boundary | At the largest score boundary that keeps 80/80, all five sequence seeds save 0.000%. At that same boundary the control saves 19.05% for every seed, GBT 23.83% and MLP 21.32%. The binding solve is Prob079 for every model. |

## 1. Prediction failures (Part 1)

Positives are scarce. Only 26 of the 62 runs succeed (21 tasks, 14 families). After attempt 8 the late-success evidence is **4 runs in 3 tasks and 3 families**: c906_plic_arb4 s1, cvw_clmul s1, and ot_hamming_enc22 s3 and s4. Counts below de-duplicate trajectories (`out/part1_heldout_error_counts.csv`).

| Held-out error | GBT | MLP | LSTM-sequence | LSTM-current |
|---|---|---|---|---|
| False-pessimistic, success run scored < 0.05: decisions / runs / tasks | 10 / 3 / 3 | 13 / 4 / 3 | 28 / 4 / 3 | 0 / 0 / 0 |
| False-optimistic, failure run scored > 0.8: decisions / runs / tasks | 77 / 29 / 17 | 94 / 36 / 20 | 242 / 35 / 19 | 84 / 36 / 20 |
| ...of those, at attempts 9-19 | 0 | 11 | **110** (10 runs, 6 tasks, 4 families) | 11 |

- **[verified] Attempt-1 false optimism is the base rate, not a model defect.** At attempt 1, 88% of runs eventually succeed, and every model scores about 0.85-0.94.
- **[verified] On the replay, false pessimism is almost entirely Prob079.** 37 of the 40 replay decisions that come before a late solve (attempt 9 or later) are Prob079; the other 3 are Prob028 reference 3. So the 80/80 replay criterion is in practice a single-task test (`out/part1_replay_error_counts.csv`). Only LSTM-sequence scores any replay success below 0.05: 43 decisions in 5 reference-runs.
- **[verified] Late, no model separates recoveries from failures.** Over attempts 9-19, the mean per-run score is (`out/part2_attempt_shortcut_and_late_discrimination.csv`):

  | Model | Success runs (n=4) | Failure runs |
  |---|---|---|
  | GBT | 0.091 | 0.098 |
  | MLP | 0.077 | 0.119 |
  | LSTM-current | 0.099 | 0.145 |
  | LSTM-sequence | 0.044 | 0.302 |

  Every model ranks late recoveries no higher than late failures, and LSTM-sequence ranks them clearly lower.

**Representative cases** are in `out/cases/`. Each has the full trajectory (action, rung, planned next rung, compile result, simulation, mismatch fraction, formal result, edit size, reflection category, tokens, all four held-out scores) and exact GBT contributions.

| Case | Error | Main evidence |
|---|---|---|
| A c906_plic_arb4 s1 (late) | All models below 0.15 from attempt 8; success at 14 | Attempts 9-11 repeat the same mismatch fraction (0.678) and an UNKNOWN/TIMEOUT formal result, with edits of 1-9%. A rewrite after a compile failure then succeeds. **[verified]** GBT's −3.86 log-odds at attempt 10 comes mostly from `candidate_lines` = 113 (−2.02) and `cumulative_tokens` (−1.46). **[hypothesis]** Nothing in the 15 inputs anticipates the recovery. |
| B cvw_clmul s1 (late) | All models pessimistic; success at the last attempt (19) | 16 compile failures in 18 attempts. `cumulative_tokens` contributes about −2.0 throughout. |
| C jku_alu16_flags s0 (middle) | GBT drops from 0.41 to 0.06 between attempts 3 and 4; success at 6 | **[verified]** The drop comes almost entirely from `cumulative_tokens` crossing a learned split (+0.46 to −1.73). That happens when the expensive `reason_then_generate` escalation runs. The successful attempt was a duplicate-rerouted `reason_then_generate`. |
| D c910_decd_special s0 (late) | LSTM 0.976 and MLP about 0.93 on a run that fails | Attempts 3-17 are syntax failures on 14 of 15 attempts. GBT stays low except a spike to 0.71 at attempt 15, driven by `truncated_generations_so_far` (+1.51). **[hypothesis]** That truncation signal is spurious. |
| E cvw_comparator16 s0 (early) | GBT 0.94 at attempt 1 | A short design (9 lines, 1.5k tokens) drives the score, through `candidate_lines` (+1.16) and `cumulative_tokens` (+1.75). All 4 seeds of this task fail. **[hypothesis]** The model treats design size as a difficulty prior. |
| F Prob079 reference 3 (replay) | Below 0.11 from attempt 11 for GBT, MLP and the control; LSTM-sequence fixed at 0.0328 | Solved at attempt 19 by a duplicate-rerouted `reason_then_generate` that changed 81% of lines. Each earlier rewrite (attempts 9, 13, 16) briefly lifts GBT through `last_edit_fraction`. |

**GBT contributions** are exact path-dependent TreeSHAP. SHAP is not installed (installs are off), so the code enumerates every subset of the at most 3 features each depth-2 tree uses. Contributions add up to the model's log-odds to within 1e-9. The fold GBTs were refitted and match the saved held-out scores within 2.2e-16.

**[verified] Across cases, two budget proxies dominate the GBT:** `cumulative_tokens`, then `candidate_lines`. The current-state models are largely clocks: attempt number alone explains 69-79% of their held-out score variance, against 25% for LSTM-sequence. **[verified] The 15 history inputs contain no verifier content:** no mismatch fraction, no formal result class, no compile-error type. They do not change even when a different failure follows the same number of attempts.

## 2. LSTM diagnostics (Part 2)

Internals are read from the exact saved final models. Held-out claims use the saved held-out predictions.

1. **[verified] Pipeline is correct** (`out/part2_pipeline_correctness.json`):
   - preprocessing is fitted on training rows only (scaler mean and SD match exactly);
   - memory is reset per run (a run scored alone matches the batch to 1.7e-15; the check has power, since without the reset predictions would shift by up to 0.82);
   - padding changes loss and gradient by exactly 0;
   - task weights sum to 1;
   - step-t output equals the prefix-only output (1.7e-15).

   So the failure is not a bug.
2. **[verified] The gates collapsed into an unforgetting integrator, in all 5 seeds** (`out/part2_final_model_parameters.csv`):
   - input, forget and output gates have |weights| ≤ 0.011 and biases of 4.3-15.3, so they are always open;
   - only the cell-candidate gate reads the inputs (|W| ≤ 0.41) or the recurrence (≤ 0.47);
   - the model therefore reduces to c_t = c_{t−1} + tanh(W·x_t + U·h_{t−1} + b), h_t = tanh(c_t);
   - 13 of the 16 refitted folds show the same. In the other 3 (thead, secworks, jamieiles), gate weights reach 0.27–0.29 and the smallest gate bias is 1.1–1.5, so those gates are only partly open (`out/part2_fold_refit_gates.csv`).
3. **[verified] The cell saturates, after which late scores no longer depend on the run's inputs.**
   - Mean |c| grows from about 0.5 to about 7 by attempts 9-19, with tanh′(c) about 0.03.
   - Hidden units saturate (|h| > 0.99 with the forget gate open) in 35 of the 39 runs that reach attempt 9, at a median of attempt 11 (interquartile range 9–14).
   - At attempts 15 and 19 the score's sensitivity to every input, current or past, is 0.0000. At attempt 10 it is about 0.001.
   - At attempt 5, inputs from 4 attempts earlier matter 6× more than the current one (2.57 vs 0.42; `out/part2_input_sensitivity.csv`, figure b).
   - Gate slopes at the solution are at most 8e-5, so gradients cannot reopen the gates (`out/part2_gradient_at_solution.csv`).
4. **[verified] Each saturated run is pinned at one of two fixed scores.**
   - 60% of late held-out LSTM predictions change by less than 0.001 per attempt, against 16% (GBT), 5% (MLP) and 10% (control) (`out/part2_frozen_predictions.csv`).
   - Saturated runs sit near 0.03-0.04 or near 0.87-0.98 (late-score quantiles, attempts 12 and later). This explains observations 2, 3 and 5: Prob079 sits on the low fixed score, and no failed run falls below it.
5. **[verified] It memorises runs instead of generalising** (`out/part2_in_sample_vs_heldout.csv`).
   - At attempts 9-19 the final LSTM-sequence scores Brier **0.004** on its own training rows, against **0.261** held-out; at attempts 4-8, 0.086 against 0.317. The control's figures are 0.047 against 0.104.
   - All 19 decisions of a run share one label, and there are only 62 runs. **[hypothesis]** The saturated cell state works as a per-run lookup of how each training run ended.
   - LSTM-sequence beats the control in only 6 of 16 families. The worst are verilog_fixed_point_math_library (+0.58 Brier), cvw (+0.29) and thead (+0.15) (`out/part2_heldout_by_task_family.csv`).
6. **[verified] Cumulative inputs make the cell a sum of sums.**
   - 9 of the 15 inputs are cumulative or monotone. Standardised, they drift steadily over a run: `candidate_index` −1.45 → +1.78, `cumulative_tokens` −1.04 → +1.41, `remaining_budget` +1.45 → −1.78.
   - Late, 98.6% of the cell-candidate units keep a constant sign through attempts 9-19, so the cell grows almost linearly. The cumulative inputs alone set that sign in 71% of late steps.
   - **[hypothesis]** Feeding cumulative quantities into an integrator double-counts history and drives the saturation.
7. **[verified] It is not an attempt-number shortcut in the usual sense.**
   - Attempt number explains 25% of LSTM-sequence's held-out logit variance (0.1% within attempts 9-19), against 69-79% for GBT, MLP and the control.
   - The LSTM's shortcut is run identity, locked in early. The current-state models are the ones that act as clocks.
8. **[verified] Convergence, and why fits differ across machines.**
   - Every fit converged: the sequence arm in 666-2632 L-BFGS iterations, the control in 47-95 (`fit_log.json`).
   - Refitting the seed-0 fold models in the cloud reproduces the control to 4e-8. The sequence arm's median gap is about 0, but the maximum is 0.32 (`out/part2_refit_reproducibility.csv`), because full-batch L-BFGS on this nearly flat, saturated solution depends on 1e-16 rounding differences.
   - The fold-model internals above are therefore reconstructions; the final-model internals are exact.

![Held-out score per run: LSTM-sequence locks each run at one of two fixed scores, while the control and GBT keep moving](out/figures/lstm_lock_in.png)

Figure 1. Held-out score after each failed attempt, one line per run, coloured by eventual verified outcome: (a) LSTM-sequence (seed 0), (b) LSTM-current control (seed 0), (c) pooled GBT. 62 runs from 16 families.

![Final-model internals: cell state grows past saturation, late scores ignore inputs, training rows are memorised](out/figures/lstm_internals.png)

Figure 2. (a) Mean |cell state| of the final LSTM-sequence model by attempt, one line per run; the dotted line marks tanh 99% saturation. (b) Median over the 35 full-length runs of the score's summed sensitivity to each earlier attempt's 17 standardised inputs, for scores at attempts 5, 10, 15 and 19 (finite differences). (c) Task-weighted Brier on the final models' own training rows (open) and held-out (filled), by attempt band.

![Held-out error by attempt band, and late scores for success vs failure runs](out/figures/late_discrimination.png)

Figure 3. (a) Task-weighted held-out Brier by attempt band for the four models. (b) Attempts 9-19: mean per-run held-out score for the 4 eventual-success runs and the 35 eventual-failure runs that reach attempt 9.

## 3. Next-action feasibility (Part 3)

**[verified from code]** The order of events in `run_ace_loop.py` and `ace/coordinator.py` is:

> decide() for attempt k → generate (a duplicate is rerouted by `route_duplicate`) → evaluate → `observe_evaluation` (escalation for k+1 is decided here) → reflect → write record k with `context_after` → **stopping decision** → decide() for k+1.

What a stopping controller can and cannot know:
- **Knowable from the prefix:** the planned next rung (`context_after.current_rung`) and the planned next action (that rung's entry action if `pending_rung_entry` is set, else `repair_in_place`). They are fixed when record k is written, before the decision.
- **Not knowable:**
  - whether attempt k+1's sample duplicates an earlier one, which triggers escalation, or at the top rung a diversity retry with the entry action at a bumped temperature;
  - the generated code itself.

What happened in the data (`out/part3_next_action_summary.json`, `out/part3_planned_vs_actual.csv`):

| | Training (820 stop decisions, 62 runs) | VerilogEval (931, 84 reference-runs) |
|---|---|---|
| Planned rung ≠ current rung | 59 (7.2%), all at attempts 2-8; **0 after attempt 8** | 74 (7.9%), all at attempts 2-8; 0 after attempt 8 |
| Planned action = next attempt's first generation | 820 / 820 | 931 / 931 |
| Next action rerouted by a duplicate (unknowable) | 275 (33.5%) | 302 (32.4%) |
| Late successes (attempt 10+) produced by a rerouted `reason_then_generate` | 3 of 4 | 3 of 5 |
| First-generation temperature | 0.0 for every action | 0.0 |

**[verified] Leakage check.** The existing feature `current_rung` equals record k's own rung in 100% of decisions and the planned next rung in 92.8%. So adding "planned next rung / pending entry" is leakage-free, but it adds information in only about 7% of decisions and in none after attempt 8. **[verified]** The actions that produced most late successes were not the planned ones. **[hypothesis]** Late-recovery signal, if any, lies in how likely the next sample is to duplicate and be rerouted to a rewrite. That likelihood is partly visible in the prefix (duplicate rate so far, attempts since the last `reason_then_generate`).

## 4. Recommendations (ranked; nothing here has been run)

### A. LSTM experiments, each directly motivated by a diagnostic

Each must keep the frozen comparison: same 821 decisions, 16 family folds, weights and replay grid, with the current-only control and the prefix-invariance checks.

1. **Bounded state** (diagnostics 2, 3, 4). Replace the unforgetting LSTM with a GRU (its state is a convex mix, so it stays within [−1, 1]), or with an LSTM that has cell clipping or layer normalisation on c, and add a penalty on the gate biases (the current penalty leaves biases free). Success criteria:
   - late sensitivity above 0;
   - frozen share near the control's;
   - no saturation in the runs that reach attempt 9.
2. **Incremental vs cumulative inputs, as a 3-arm ablation** (diagnostic 6). Compare:
   - (i) current cumulative inputs;
   - (ii) per-step increments (Δtokens, new compile failure, rung change, new duplicate, edit size), with the attempt index given once as a plain input;
   - (iii) both.

   This is the cleanest test of the double-accumulation hypothesis.
3. **History-window ablation** (diagnostic 5, memorisation). Feed only the last k ∈ {1, 2, 3, 5, all} states; k = 1 is the existing control. This says directly how much ordered history helps beyond memorisation, and shrinking k limits per-run lookup.
4. **Capacity and regularisation chosen without touching the outer folds** (diagnostic 5). Use hidden size {2, 4, 8} and an L2 strength that also covers biases, selected by inner leave-family-out folds within each outer training fold. Report the in-sample vs held-out gap by attempt band as a standing metric.
5. **Optimiser** (diagnostic 8). Full-batch L-BFGS to convergence gives no implicit regularisation and depends on rounding. Try Adam with inner-fold early stopping and average 5 seeds. Lower priority: it treats a symptom, not the cause.
6. **Not recommended now:** a planned-next-action input (Part 3: about 7% of decisions, none late), and a next-attempt (hazard) target (the 2026-12-08 MLP hazard result did not help).

### B. Before any new architecture **[established by this analysis]**

The binding constraint is evidence, not architecture:
- **Thin late evidence:** late recovery rests on 4 runs (3 tasks), and the replay's late positives are essentially one task (Prob079).
- **Matched retention is a single-task test:** 80/80 currently measures how a model treats Prob079.

Report run-level late discrimination (figure 3b) beside matched retention. **[hypothesis]** Verifier-content inputs could give late signal that no history input has:
- mismatch-fraction trend;
- formal result class (COUNTEREXAMPLE vs UNKNOWN/TIMEOUT);
- compile-error type;
- same-failure-repeated flag.

Check the existing `history_sim_formal` arm results (`work/text_input_comparison`) before planning a new one.

### C. Small causal Transformer **[speculative]**

Only worth running if A.1–A.3 show held-out sequence signal over the control. If so:
- **Size:** 1–2 layers, width 16, 2 heads, causal mask.
- **Inputs:** one token per attempt of incremental inputs, with a learned attempt-position embedding.
- **Output:** read at every position.
- **Regularisation:** weight decay plus inner-fold early stopping.
- **Ablations:** the same window ablation as A.3 and the current-only control.
- **Checks:** the existing future-change and truncation checks.

Attention avoids unbounded accumulation, but with 62 runs the memorisation risk in diagnostic 5 applies at least as strongly. Expect parity with GBT at best, and judge it on fresh tasks.

### D. GBT plus a small language model **[hypothesis]**

Give the GBT a few dense text inputs. Encode the compile output, verifier output and reflection of the current attempt, and the diff from the previous candidate, with a frozen small code or text encoder (no fine-tuning, prefix only, embeddings cached). Then:
- **Dimensions:** reduce inside each training fold to 4–8 components.
- **Arms:** history vs history + text vs text only, with exact TreeSHAP attribution.
- **Shift check:** test for training-to-VerilogEval shift first. The 2026-12-07 text experiment found reflection-text shift between them.
- **Cost:** this needs new model calls (encoder inference), so it is a plan, not a diagnostic.

## Limitations

- Late-recovery conclusions rest on 4 success runs (3 tasks) held out and one replay task (Prob079); they are not statistically established.
- Replay histories have been examined repeatedly; nothing here was tuned on them.
- Fold-model internals and the in-sample comparison for folds come from cloud refits. The sequence arm reproduces the saved predictions only approximately (median gap about 0, max 0.32); the final-model internals and all held-out numbers are exact.
- GBT contributions are path-dependent TreeSHAP (cover-weighted conditioning), not interventional SHAP.
- The case selection is by worst run-level error per band. It illustrates mechanisms; it does not estimate how often they occur.
