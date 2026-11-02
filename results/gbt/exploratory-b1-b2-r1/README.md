# First combined B1/B2 GBT fit

Exploratory results only. Project-separated testing: each project is excluded from its training fold. No random row splitting. No deployment or stopping threshold.

Data: 112 labelled states from 9 tasks and 6 projects. Fifteen tasks attempted; five immediate successes supply no failed states, and one unresolved run is excluded.

| Scope | Inputs | Brier (lower is better) | Constant baseline |
|---|---|---:|---:|
| all_decisions | history | 0.2692 | 0.3139 |
| all_decisions | history_sim | 0.3121 | 0.3139 |
| all_decisions | history_sim_formal | 0.3063 | 0.3139 |
| checked_candidates | history | 0.3037 | 0.2980 |
| checked_candidates | history_sim | 0.2649 | 0.2980 |
| checked_candidates | history_sim_formal | 0.2396 | 0.2980 |
| all_without_qadd | history | 0.2945 | 0.3436 |
| all_without_qadd | history_sim | 0.3110 | 0.3436 |
| all_without_qadd | history_sim_formal | 0.3099 | 0.3436 |

Each represented task has total weight one within its analysis scope. qadd has a documented ambiguous sentence; the without-qadd view is a disclosed diagnostic, not a model-selection result. Sparse projects and correlated rows prevent confident generalisation claims. Formal inputs may not be available for every final evaluation task.

Saved joblib models were fitted on all labelled data; reported scores come from separate held-out-project fits. Do not use these models to stop collection. All source-batch files were hash-checked unchanged.
