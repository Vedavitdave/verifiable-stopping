# Case A_late_false_pessimistic_c906_plic_arb4_s1

- run: `seed_1/c906_plic_arb4`; task `c906_plic_arb4`; family `family:thead`; part `wave_c`
- eventual outcome: verified success (label 1); trajectory records: 14
- why selected: late false pessimism: every model below 0.15 from attempt 8; GBT 0.021 at 10; verified success at 14 (Codex observation 4)

## Trajectory (one row per evaluated candidate; model scores are held-out, made after that attempt)

|   attempt | action               |   rung |   next_rung_planned | pending_entry   |   dup_gens | compile_ok   | sim_pass   |   mismatch_frac | formal          | gate          |   edit_frac |   no_impr_streak | reflection_category   |   gen_tokens |      GBT |      MLP |   LSTM-sequence |   LSTM-current |
|----------:|:---------------------|-------:|--------------------:|:----------------|-----------:|:-------------|:-----------|----------------:|:----------------|:--------------|------------:|-----------------:|:----------------------|-------------:|---------:|---------:|----------------:|---------------:|
|         1 | initial_generation   |      0 |                   0 | False           |          0 | True         | False      |           0.782 | COUNTEREXAMPLE  | continue_fail |     nan     |                0 | semantic              |         1193 |   0.8778 |   0.9213 |          0.8862 |         0.8898 |
|         2 | repair_in_place      |      0 |                   0 | False           |          0 | True         | False      |           0.782 | COUNTEREXAMPLE  | continue_fail |       0.024 |                1 | semantic              |         2404 |   0.8396 |   0.8299 |          0.8689 |         0.8053 |
|         3 | reset_resample       |      1 |                   1 | False           |          1 | True         | False      |           0.779 | COUNTEREXAMPLE  | continue_fail |       0.825 |                0 | semantic              |         3662 |   0.6985 |   0.6436 |          0.8012 |         0.6089 |
|         4 | repair_in_place      |      1 |                   1 | False           |          0 | True         | False      |           0.477 | COUNTEREXAMPLE  | continue_fail |       0.029 |                0 | semantic              |         2627 |   0.6616 |   0.4248 |          0.5937 |         0.3517 |
|         5 | repair_in_place      |      1 |                   1 | False           |          0 | True         | False      |           0.734 | COUNTEREXAMPLE  | continue_fail |       0.023 |                1 | semantic              |         2687 |   0.4385 |   0.3475 |          0.2998 |         0.2722 |
|         6 | repair_in_place      |      1 |                   2 | True            |          0 | True         | False      |           0.547 | COUNTEREXAMPLE  | continue_fail |       0.066 |                2 | semantic              |         2769 |   0.2679 |   0.2865 |          0.1159 |         0.2169 |
|         7 | reason_then_generate |      2 |                   2 | False           |          0 | True         | False      |           0.678 | UNKNOWN/TIMEOUT | continue_fail |       0.774 |                3 | semantic              |         3973 |   0.0979 |   0.2834 |          0.0591 |         0.2113 |
|         8 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |           0.575 | COUNTEREXAMPLE  | continue_fail |       0.044 |                4 | semantic              |         2750 |   0.1216 |   0.1129 |          0.0456 |         0.1234 |
|         9 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |           0.678 | UNKNOWN/TIMEOUT | continue_fail |       0.032 |                5 | semantic              |         2818 |   0.0992 |   0.0861 |          0.0417 |         0.1124 |
|        10 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |           0.678 | UNKNOWN/TIMEOUT | continue_fail |       0.087 |                6 | semantic              |         3125 |   0.0207 |   0.0555 |          0.0406 |         0.101  |
|        11 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |           0.678 | UNKNOWN/TIMEOUT | continue_fail |       0.009 |                7 | semantic              |         3245 |   0.0326 |   0.0378 |          0.0404 |         0.0954 |
|        12 | reason_then_generate |      2 |                   2 | False           |          1 | True         | False      |           1     | UNKNOWN/TIMEOUT | continue_fail |       0.846 |                8 | semantic              |         7047 |   0.1383 |   0.1487 |          0.0403 |         0.1375 |
|        13 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.213 |                9 | syntax                |         2436 |   0.0643 |   0.0844 |          0.0403 |         0.1155 |
|        14 | repair_in_place      |      2 |                   2 | False           |          0 | True         | True       |           0     | EQUIVALENT      | accept        |       0.464 |                0 | nan                   |         2561 | nan      | nan      |        nan      |       nan      |

## GBT contributions (exact path-dependent TreeSHAP on the re-fitted fold model; reproduces the saved held-out score, max gap 2.2e-16)

- attempt 8: p = 0.1216 (base log-odds +0.37, total -1.98); cumulative_tokens = 3.764e+04 -> -1.55; remaining_budget = 12 -> -0.71; candidate_lines = 91 -> -0.25; last_edit_fraction = 0.002311 -> -0.14; compile_failures_so_far = 0 -> +0.12
- attempt 9: p = 0.0992 (base log-odds +0.37, total -2.21); cumulative_tokens = 4.259e+04 -> -1.55; remaining_budget = 11 -> -0.71; candidate_lines = 95 -> -0.25; last_edit_fraction = 0.02286 -> -0.14; compile_failures_so_far = 0 -> +0.12
- attempt 10: p = 0.0207 (base log-odds +0.37, total -3.86); candidate_lines = 113 -> -2.02; cumulative_tokens = 4.797e+04 -> -1.46; remaining_budget = 10 -> -0.58; min_novelty = 0.1021 -> -0.20; last_edit_fraction = 0.1021 -> -0.14
- attempt 11: p = 0.0326 (base log-odds +0.37, total -3.39); candidate_lines = 113 -> -2.03; cumulative_tokens = 5.343e+04 -> -1.45; remaining_budget = 9 -> -0.64; compile_failures_so_far = 0 -> +0.12; min_novelty = 0.001576 -> +0.10
- attempt 13: p = 0.0643 (base log-odds +0.37, total -2.68); cumulative_tokens = 6.678e+04 -> -1.53; remaining_budget = 7 -> -0.66; candidate_lines = 51 -> -0.28; duplicate_generations_so_far = 2 -> -0.23; min_novelty = 0.3799 -> -0.21

## Compiler output at failed-compile attempts (first 160 chars)

- attempt 13: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/c906_plic_arb4/candida

## Last reflection before the final attempt

```
{
 "failure_category": "syntax",
 "root_cause": "The use of `reg` for outputs and the use of `assign` for outputs in the same module is causing a syntax error.",
 "recommended_change": "Remove the `reg` keyword from the output declarations and ensure that all outputs are assigned using `assign`."
}
```
