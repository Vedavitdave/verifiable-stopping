# First collection batch (10 tasks × 2 seeds) and readiness for the first GBT fit (D-95)

**Status: PROPOSED.** Nothing here is authorised to run. Labels used below:

- **[PROPOSED]:** awaiting review;
- **[BUILT]:** code exists and is tested offline;
- **[OPEN]:** needs a decision.

## 1. The batch [PROPOSED]

| Item | Proposal |
|---|---|
| Tasks | The 10 tasks in `docs/source_audit_r1.md` §5: 7 projects, 2 sources, at most 2 per project, none of the three pilot tasks. Each must pass its Mac admission checks first. A failing task is replaced from the eligible list. |
| Seeds | 0 and 1, temperature 0, the same ladder policy, cap 20 and model as A2: `baseline-v1-ladder/give-up-off/formal-gate-v3+rtl_language-v1`. The seeds will share opening candidates; the adapter reports these as duplicate groups. |
| Contract | Package v4, `formal_gate/v3` (checker `formal_equivalence/v2`), `rtl_language/v1` including the `$clog2` ban. The same contract is used for every later collection batch and for evaluating the learned stopper. Never pooled with pilot A or A2 (the adapter refuses). |
| Still to build | A `BatchConfig` and lock over the 10 packages, a transfer bundle, a PBS script, and description reviews recorded against the prompt SHA-256s. All follow the pilot-batch pattern; none exists yet. |
| Cost | Extrapolated from A2's measured rates (2,700 tokens and 5 s of model time per candidate); an extrapolation, not a measurement. At 6–12 candidates per run: about 0.3–0.65 M tokens and 10–20 minutes of model time. Worst case (every run reaches the cap): 1.1 M tokens, about 35 minutes. Checker time is bounded by the 10 s replay budget and the 60 s solver limit. One job, walltime 2 h. |

**What this batch can show:**
- the phase mix per task (language rejects, compile failures, checked candidates);
- how many tasks are solved at candidate 1 and therefore produce no states;
- whether checked-candidate failures lead to repairs or to the cap;
- live checker costs on new task types.

**What it cannot show:** it is not expected to satisfy the GBT readiness criteria in §2 on its own, because 20 runs will rarely give 10 runs with negative continuations. It also says nothing yet about stopping quality.

**Stop and revise rule (fixed before the run):** stop and revise task selection, rather than continue to the full batch, if either holds:
- 6 or more of the 10 tasks are solved at candidate 1 in both seeds;
- 6 or more of the 10 tasks spend more than half their candidates on language rejects.

## 2. Readiness for the first exploratory GBT fit [BUILT check, PROPOSED thresholds]

`verilog_eval_demo/fit_readiness.py` computes these criteria from a `stopping_dataset/v5` build. It never fits anything. All criteria must hold, separately for each scope reported in §3.

| | Criterion | Threshold |
|---|---|---|
| R1 | One collection contract; no pooled gate contracts | exactly one |
| R2 | Projects and sources with labelled states | ≥ 6 projects, ≥ 2 sources |
| R3 | **Both outcomes across projects**, counted by runs, not rows | ≥ 4 projects and ≥ 10 runs with a positive state; the same for negative states |
| R4 | **Project-separated testing:** every leave-one-project-out training split contains both labels, and enough held-out projects contain both | all folds; ≥ 3 held-out projects with both labels |
| R5 | **Repeated states handled:** duplicate groups identified; in fitting, each group's weight is split among its members (`dedupe_weights`); the effective state count is reported | always |
| R6 | No project dominates | ≤ 34 % of total weight per project |
| R7 | Censoring reported; censored states are never labelled | always |

**Applied to pilot A2 today:** not ready in either scope.
- **All states:** 49 states, 2 projects, 1 source, and only 1 run with negative states.
- **Checked candidates only:** 14 states.

This is the expected answer, and it shows the check working.

**Also fixed before any fit [PROPOSED]:**
- the arms already in `gbt_stopping.py` (history; history + simulation; formal subset);
- leave-one-project-out folds;
- a task-weighted Brier score against a constant predictor fitted on the training projects only;
- no threshold selection in the first fit.

`gbt_stopping._compare` does not yet use `dedupe_weights`. Adding it is a small change, to be reviewed with the fit itself.

## 3. Which decisions a model covers: fitting scope versus whole-loop evaluation

Every state in a run is a decision point: "should the loop take another step?". The states differ in what has just happened:

- **after a language rejection:** the model is still getting past the pilot's language restriction (compatibility);
- **after a compile failure:** the code does not build;
- **after a checked candidate:** Icarus and Yosys judged a real design. Only these states carry simulation and formal evidence about functional progress.

Fitting only on states after checked candidates is attractive, because the features are informative there. But **it changes which decisions the model covers.** Such a model says nothing about whether to continue after a language rejection or a compile failure. A whole-loop stopping rule built on it therefore needs a separate, explicit rule for those states, for example "always continue" or a budget, and that rule is part of the policy being evaluated. In A2, 35 of 49 states were of those other kinds.

**So:**
- `fit_readiness.py` reports both scopes, `all_states` and `after_evaluated`. The adapter keeps every state, tagged with `diagnostics.phase`.
- The fitting scope is chosen and recorded per experiment, never applied silently.
- **Whole-loop evaluation always uses every state type**, and counts the tokens spent in every phase. A policy is judged on the decisions the loop actually faces, not only on those the model was trained for.

## 4. scikit-learn: availability and an isolated setup [PROPOSED; nothing installed]

**Availability:**
- **Desktop VM:** Python 3.10.12, numpy 2.2.6, no scikit-learn.
- **Mac:** Codex's suite reported "one scikit-learn skip", so scikit-learn is not installed there either.
- **Repository:** `requirements.txt` lists only numpy and matplotlib. `gbt_stopping.py` imports scikit-learn inside `evaluate` only, so the rest of the code never needs it.

**PyPI today:** scikit-learn 1.9.1 requires Python ≥ 3.11 and depends on numpy ≥ 1.24.1, scipy ≥ 1.10, joblib ≥ 1.4, threadpoolctl ≥ 3.5 and narwhals ≥ 2.0.1. The 1.7.x series (latest 1.7.2, 2025-09-09) is the fallback if the Mac's Python is older.

**Proposed setup:** on the Mac only, after approval. Fitting is light and does not need NSCC.

```bash
python3 --version                                  # decides the scikit-learn line (>= 3.11 -> 1.9.x)
python3 -m venv ~/.venvs/ureca-fit                 # isolated: system/conda Pythons untouched
~/.venvs/ureca-fit/bin/pip install --upgrade pip
~/.venvs/ureca-fit/bin/pip install "scikit-learn==<chosen>" "numpy>=1.24"
~/.venvs/ureca-fit/bin/pip freeze > requirements-fit.lock   # recorded; the fit report names it
~/.venvs/ureca-fit/bin/python -m unittest verilog_eval_demo.tests.test_gbt_stopping -v
```

**Rules for this setup:**
- the main `requirements.txt` and the NSCC `vlsi` environment are not changed;
- the fit report records the interpreter, the scikit-learn version and the hash of the lock file;
- `test_gbt_stopping.py`, skipped today, must pass in the venv before any fit.
