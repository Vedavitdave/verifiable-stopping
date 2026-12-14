# Next-attempt (hazard) MLP vs eventual-success controls (8 Dec 2026)

**Question.** If the same MLP (1×16, same 15 history inputs, same 545 rows, folds and weights as 7 Dec) is trained to predict whether the *immediately following* candidate is verified, does stopping improve? Settings and both stopping rules were frozen in `plan.json` before any fit.

**Label.** `next_labels.py` builds it with the dataset builder's own candidate parser and success rule: Icarus PASS and formal-gate accept on candidate i+1.
- **Eligible:** 545/545 decisions, with 0 excluded for a missing, unresolved or still-possible next outcome.
- **Positives:** **18**, one per successful history, from 17 tasks in 12 families.
- **By attempt** (positives/rows): 1: 4/43, 2: 2/39, 3: 1/37, 4: 2/36, 5: 4/34, 6: 4/30, 7: 1/26. Attempts 8–19 have 0 positives in 25 rows each.

## Next-attempt prediction error
These scores use the next-attempt label and are not comparable with the eventual-success Brier scores.

| Predictor | Brier |
|---|---:|
| Constant (training-fold rate) | 0.1685 |
| By attempt bucket (training-fold rate, shrunk toward the constant) | **0.1443** |
| MLP next-attempt (seed 0; seeds 1–4: 0.1513–0.1530) | 0.1510 |

- **MLP vs constant:** −0.018, family bootstrap 95% interval [−0.064, +0.032]; better in 9 of 16 families.
- **MLP vs by-attempt:** +0.007, interval [−0.013, +0.038]; 8 families better, 8 worse.

The MLP does not beat the simple attempt-number baseline. After attempt 8 it predicts a mean next-success chance of 0.034 (max 0.166), and those 275 rows have 0 positives. For reference only, the eventual-success controls scored GBT 0.1542 and MLP 0.1381 on a different label.

## Replay (same 4 development runs, frozen 14-point grid, no cutoff selected)
- **R1:** stop if p_next < cutoff.
- **R2:** stop if 1 − (1 − p_next)^remaining < cutoff.

| Best saving keeping at least | GBT | Eventual MLP | Next MLP, R1 | Next MLP, R2 |
|---|---:|---:|---:|---:|
| **80/80** | 2.15% | **10.91%** | 7.95% | 6.17% |
| 78/80 | 2.15% | **10.91%** | 7.95% | 8.75% |
| **76/80** | **57.86%** | 46.94% | 40.90% | 36.37% |
| 74/80 | 59.16% | **62.88%** | 49.47% | 44.53% |

- **Tasks lost at 76/80:** Prob079 ×4 for every model.
- **At 74/80:** the GBT also loses Prob131 ×2; the eventual MLP and R1 also lose Prob028 ×2; R2 (75 kept) also loses Prob028 ×1.
- **Simple rules:** saturation(8) saves 31.18% and keeps 76; saturation(5) saves 56.84% and keeps 71.

**Prob079** (successes at attempts 18, 18, 19, 18). First stop attempt for each repeat:

| Cutoff | GBT | Eventual MLP | R1 | R2 |
|---|---|---|---|---|
| 0.01 | kept ×4 | 16, 16, 17, 16 | kept ×4 | kept ×4 |
| 0.02 | 13, 13, 14, 13 | 15, 15, 16, 15 | 16, 16, 17, 16 | kept ×4 |
| 0.05 | 12, 10, 11, 10 | 12, 11, 11, 11 | 12, 10, 11, 10 | kept, 17, 18, 17 |
| 0.1 | 8, 9, 8, 9 | 11, 10, 11, 10 | 6, 7, 8, 7 | 16, 16, 17, 16 |

R2 keeps Prob079 the longest: all 4 repeats up to cutoff 0.02, and 1 still at 0.05. But it saves fewer tokens at each level of solves kept. Converting the next-attempt chance over the remaining budget mostly makes every decision more cautious; it does not specifically find the late wins.

## Cost (macOS 15.5 arm64, warm process, 971 decisions)
- **Full per-decision cost, median (p95):** GBT 2.61 ms (19.4); eventual MLP 2.58 ms (19.4); R1 2.59 ms (19.3); R2 2.59 ms (19.3).
- **Breakdown:** history inputs take 2.03 ms. Prediction takes about 0.55 ms. The R2 conversion adds 0.0003 ms.
- **Fit time:** next-attempt MLP 0.058 s median per fold, vs 0.052 s for the eventual MLP and 0.044 s for the GBT on 7 Dec.

## Reading
- **Established (development data):** with these data, changing the target to next-attempt success does not improve stopping at 80/80 or 76/80. It is worse than the eventual MLP at both levels and worse than the GBT at 76/80. Its prediction error does not beat an attempt-number lookup table.
- **Hypothesis:** with only 18 positives, all by attempt 7, a next-attempt model has even less evidence about late attempts than the eventual-success model. The bottleneck remains data on late recovery, not the target or the architecture.

## Checks (all passed)
- **Labels:** rebuild byte-identically. They are consistent with the eventual label: every next success is an eventual success, and every eventual failure has a next failure.
- **Folds and preprocessing:** folds are task- and family-disjoint, and the scaler was fitted on training rows only. All 81 fits converged (at most 1,397 of 5,000 iterations).
- **Controls:** they reproduce their saved replay probabilities and grids exactly.
- **Replay:** 971 future-change checks passed, and the 2,095 history files were unchanged.
- **Reload:** `reload_check.json` reproduces the in-sample predictions, the held-out refits, the replay probabilities and the Brier score exactly.
- **Scope:** no VerilogEval data in fitting, no cutoff selected, no model calls, jobs, installs, commits or pushes.

## Files
- **Plan and labels:** `plan.json`, `next_labels.json`
- **Held-out results:** `scores.json`, `predictions.json`, `convergence.json`, `fit_costs.json`
- **Final model:** `history.joblib`
- **Replay:** `replay.json`, `matched_retention.json`, `prob079.json`, `replay_predictions.json`, `decision_cost.json`, `replay_validation.json`
- **Reload check:** `reload_check.json`
- **Code and checksums:** `code/` (scripts and run log), `SHA256SUMS`
