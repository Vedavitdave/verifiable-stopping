# Exploratory GBT update: all four collection batches

**Status: share with caveats.** B3 is verified and included. Three models are fitted and saved; no model controls the repair loop.

## Data and verification

B1+B2+B3+B4 contain 256 decision states. Fifteen unresolved states remain censored and are excluded from fitting. The fit uses **241 labelled states from 21 tasks, 15 projects and 14 held-out project/family groups**: 32 positive and 209 negative states. These states come from 10 successful-continuation runs and 11 unsuccessful runs. They are not 241 independent problems.

B3 contributes 7 positive states from four separately solved tasks and 11 generated candidates. All candidate hashes, recorded task identities, collection settings and saved outcomes match. Rebuilding the adapter reproduces every saved label, feature and weight.

All 9,062 original input files are unchanged. This is a local post-download inventory, not independent confirmation against a remote B3/B4 inventory. The existing B2 timing-rounding difference of 1 ms is explicitly recorded and affects no label or feature.

## Method

Existing fixed settings: 100 trees, learning rate 0.05, depth 2, minimum 10 samples per leaf and random state 0. No tuning. Every task contributes total weight one. A whole source project/family is held out at a time; jt12 and jt51 stay together as jotego. Imputation and the baseline probability are fitted on training groups only. No task or source project crosses a train/test split.

Brier error is the weighted mean squared probability error; lower is better. Compare arms within the same row of the table.

| Decision scope | Constant baseline | History | + simulation | + formal |
|---|---:|---:|---:|---:|
| All decisions | 0.2781 | 0.1978 | 0.1799 | 0.1879 |
| After evaluated candidates only | 0.2699 | 0.2189 | 0.2697 | 0.2946 |
| All decisions, excluding ambiguous qadd | 0.2825 | 0.1912 | 0.1900 | 0.1965 |

## Interpretation and limits

History plus simulation has the lowest all-decision error in this exploratory comparison. Formal measurements do not improve that score further. However, the simulation gain is tiny after qadd is excluded, and in the checked-only scope the ranking differs: history alone performs best while the formal-augmented model is worse than the constant baseline. These unstable comparisons do not establish a universally better feature set. Scores from different datasets or scopes are not a controlled before/after test.

The ten-positive-run evidence criterion is now satisfied for the all-state scope. The full readiness gate remains unmet: too few held-out groups contain both positive and negative outcomes (R4). Checked-only fitting also has too few successful continuation runs (R3). Criteria are preserved, not relaxed.

Labels predict success under the recorded policy before its 20-attempt cap. They are not intrinsic task solvability. No stopping threshold, live stopping experiment, token-savings result, uncertainty interval or benchmark result is claimed. A1/A2 remain excluded because their contracts differ.

## Artifacts

- `history.joblib`, `history_sim.joblib`, `history_sim_formal.joblib`: full-data models for inspection only.
- `*_evaluation.json`, `fold_assignments.json`: held-out predictions and every split.
- `dataset_snapshot.json`, `manifest.json`, `grouping.json`, `verification.json`, `input_hash_inventory.json`: exact data and provenance.
- `companion.ipynb`, `independent_score_check.json`: executed code cells independently checking all 241 labels and all reported aggregate errors. No Jupyter frontend render was inspected; required frontend packages are absent and nothing was installed.
- `experiment.py`, `requirements-frozen.txt`: reproduce with the existing project `.venv-gbt` Python and a new `--run-id`.

Earlier fits and raw collection records are unchanged. No production code, stopping policy, installation, commit or push changed in this update.

Saved under `results/gbt/exploratory-b1-b2-b3-b4-r1/`.
