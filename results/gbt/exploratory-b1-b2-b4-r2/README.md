# Exploratory GBT update: B1 + B2 + B4

**Status: share with caveats.** Three fixed GBT variants were fitted and saved. They do not control the live repair loop.

## What was verified

- Rebuilt every saved label, feature and weight from the three original trajectory batches; they match the saved adapter rows.
- Checked recorded task identities, settings, model digest, terminal outcomes and every generated candidate hash.
- Independently checked all 234 labels against later accepted candidates and recalculated all prediction errors.
- All 8,060 original input files are byte-identical before and after the work. This is a local download inventory; no independent remote B4 inventory was provided.
- One B2 timing total differs by 1 ms across Python versions (1.900 vs 1.899 s); this is recorded separately and affects no labels or features.
- B3 is not downloaded and is excluded. A1/A2 are excluded because their collection contracts differ.

## Data

249 total decision states; 15 unresolved states excluded; 234 labelled states across 17 tasks, 11 source projects, and 10 held-out project/family groups. There are 25 positive and 209 negative rows. These rows are correlated within runs: only 6 runs contribute positive continuation examples, versus 11 negative runs.

112 labelled states follow evaluated candidates; 101 follow compile failures; 21 follow language rejections. No duplicate feature-state groups were found.

## Evaluation

One held-out project/family at a time; jt12 and jt51 always held out together. Imputation, training and constant probabilities are fitted on training groups only. Each represented task has total weight one. Fixed existing parameters: 100 trees, learning rate 0.05, depth 2, minimum 10 samples per leaf, random state 0. No tuning or stopping threshold.

Brier error = weighted mean squared probability error; lower is better. Compare arms within a scope, not between scopes.

| Scope | Constant baseline | History | + simulation | + formal |
|---|---:|---:|---:|---:|
| All decisions | 0.2531 | 0.2226 | 0.1862 | 0.1923 |
| After evaluated candidates only | 0.2363 | 0.2285 | 0.2327 | 0.1617 |
| All decisions excluding ambiguous qadd | 0.2630 | 0.2089 | 0.1990 | 0.2073 |

Adding simulation improves the all-decisions score in this small comparison; adding formal features does not improve that score further. Formal features improve the separate checked-only score, which covers fewer decisions. These observations do not establish a general winning model or useful stopping policy. Two formal-rejection features are constant zero in these batches.

## Limits and next work

The original readiness criteria remain unmet: too few independent successful repair histories and too few held-out groups containing both outcomes. The exploratory fit proceeds with those limitations, without changing the criteria. No confidence interval, token-savings result, stopping threshold or benchmark result is claimed.

Keep collecting diverse histories, retrieve B3, and test prospective stopping only after a separate reviewed threshold/evaluation plan. Include all state types for any whole-loop assessment; checked-only fits cannot decide what to do after compiler or language failures.

## Saved artifacts

`history.joblib`, `history_sim.joblib`, `history_sim_formal.joblib`: full-data fits for inspection.
`*_evaluation.json`: held-out predictions and fold scores. `fold_assignments.json` discloses every split.
`dataset_snapshot.json`, `manifest.json`, `grouping.json`, `verification.json`, `input_hash_inventory.json`: data and provenance.
`companion.ipynb`: executed code cells with independent label/score checks. Its JSON fields and outputs were inspected; no Jupyter frontend rendering was checked because notebook frontend packages are absent. No packages were installed.
`experiment.py` plus `requirements-frozen.txt`: rerunnable analysis. Use the existing project `.venv-gbt` Python and a new `--run-id` to preserve this output.

GBT scaffold tests: 5 passed with scikit-learn enabled. Original run records, earlier models, production code and collection policy are unchanged. No commit or push was performed.
