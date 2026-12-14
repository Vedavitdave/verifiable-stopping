# GBT stopping scaffold — 2026-10-12

Built: normalized-data preparation and an exploratory leave-one-project-out GBT
entry point. No model fitted, no dependencies installed, no collection started.
This does not freeze the collector, task format, checker contract or success rule.

## Input contract

`gbt_stopping.py dataset INPUT.json OUTPUT.json` accepts a JSON list of external-RTL
runs. Each run needs `run_id`, `source`, `project_id`, `task_id`, `policy_id`,
`checker_contract_id`, integer `cap`, `terminal_reason`, and ordered `steps`.
Run IDs must identify individual task-seed trajectories, not whole batch directories.
Related repositories must be merged into one project group before this stage.

Each step needs consecutive `index` starting at 1, Boolean `success`, nonnegative
`tokens` (generation plus reflection), `compile_status`, and a numeric/null
`features` dictionary. Set `evidence_missing: true` on unknown verifier outcomes
or other missing correctness evidence. Success must follow the declared contract.
Valid complete terminals: `success`, `cap` at the cap, or `action_exhaustion` with
`exhaustion_confirmed: true`. Other unfinished runs are reported, not labelled 0.

Features allowed: see BASE, SIM, FORMAL in the module. Candidate index, budget,
compile-failure count and cumulative/last-step tokens are derived from the prefix.
Other fields must be supplied from information observable at that decision point.
Formal booleans: `formal_different`, `formal_unknown`, `formal_supported`.
Do not substitute unsupported formal evidence with a normal negative verdict.
Undefined measurements must be null, not fabricated zeros.

One failed state with budget remaining becomes one row. Its label is eventual
success under the recorded fixed policy. Each source task has total weight 1
across all its seeds and decision states. Mixed policies, checker contracts or
caps are refused. VerilogEval/CVDP/ResBench sources are refused for fitting.
Source provenance must still be audited upstream: a source string is not an
overlap check. The checker-audit records are NOT continuation training examples.

## Exploratory fit (not run)

`gbt_stopping.py evaluate DATASET.json REPORT.json` needs separately authorized
scikit-learn availability (not installed here). It compares history, history plus
simulation, and history plus simulation plus formal on identical rows. Each source
project is held out in turn. Imputation and the constant predictor are fitted on
training projects only. Parameters are fixed, not tuned against held-out projects.
Three projects is only a mechanical minimum, not evidence of enough data.

Reports contain project-level task-weighted Brier scores (lower is better) against
the training base-rate predictor, and held-out probabilities for every state.
These are not calibrated probabilities by assertion: reliability assessment is
still needed. No stopping threshold is selected here.

## Remaining work before a research result

- A collector/adapter to this contract, with provenance and observable code-change
  features. Existing ACE and formal pilot records are not automatically compatible.
- External task packaging and a bounded collection batch authorized separately.
- Coverage of sequential tasks if they enter the corpus; today's checker audit
  validates only two combinational modules.
- Verify formal inputs can also be obtained at evaluation time, or treat formal as
  a label audit rather than a deployable feature arm.
- Reliability tables, grouped uncertainty, and threshold choice on development
  projects separate from final held-out evaluation.
- Whole-run replay against simple rules at matched solve retention, including
  terminal generation tokens and checker/controller runtime. A probability model
  scoring well is not yet evidence of useful stopping.

GBT is the first model per the user's supervisor direction. CNN/RNN/LSTM/Transformer
work is deferred. Existing corpus draft still describes logistic regression first;
that section has not been rewritten because it contains ongoing user/Claude edits.
