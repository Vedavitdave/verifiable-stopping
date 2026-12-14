# Case D_late_false_optimistic_c910_decd_special_s0

- run: `seed_0/c910_decd_special`; task `c910_decd_special`; family `family:thead`; part `original`
- eventual outcome: failure (label 0); trajectory records: 20
- why selected: late false optimism: LSTM-sequence 0.976 and MLP ~0.93 while the run never compiles cleanly; eventual failure (Codex observation 3)

## Trajectory (one row per evaluated candidate; model scores are held-out, made after that attempt)

|   attempt | action               |   rung |   next_rung_planned | pending_entry   |   dup_gens | compile_ok   | sim_pass   |   mismatch_frac | formal          | gate          |   edit_frac |   no_impr_streak | reflection_category   |   gen_tokens |      GBT |      MLP |   LSTM-sequence |   LSTM-current |
|----------:|:---------------------|-------:|--------------------:|:----------------|-----------:|:-------------|:-----------|----------------:|:----------------|:--------------|------------:|-----------------:|:----------------------|-------------:|---------:|---------:|----------------:|---------------:|
|         1 | initial_generation   |      0 |                   0 | False           |          0 | False        | False      |         nan     | nan             | not_run       |     nan     |                0 | syntax                |         3535 |   0.9041 |   0.9245 |          0.897  |         0.8914 |
|         2 | reset_resample       |      1 |                   1 | False           |          1 | True         | False      |           1     | UNKNOWN/TIMEOUT | continue_fail |       0.624 |                0 | semantic              |         9500 |   0.31   |   0.8604 |          0.8879 |         0.848  |
|         3 | repair_in_place      |      1 |                   1 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.106 |                1 | syntax                |         6259 |   0.2555 |   0.8208 |          0.9276 |         0.8253 |
|         4 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |         nan     | nan             | not_run       |       0.815 |                2 | syntax                |        15413 |   0.0313 |   0.727  |          0.9327 |         0.7651 |
|         5 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.017 |                3 | syntax                |         6007 |   0.0563 |   0.7793 |          0.9544 |         0.8124 |
|         6 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |         nan     | nan             | not_run       |       0.731 |                4 | syntax                |        15420 |   0.0945 |   0.8984 |          0.956  |         0.8849 |
|         7 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.011 |                5 | syntax                |         5989 |   0.2729 |   0.9153 |          0.97   |         0.8909 |
|         8 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |         nan     | nan             | not_run       |       0.755 |                6 | syntax                |        15291 |   0.36   |   0.9281 |          0.9697 |         0.8987 |
|         9 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.018 |                7 | syntax                |         6341 |   0.18   |   0.9314 |          0.9745 |         0.897  |
|        10 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.052 |                8 | syntax                |         6315 |   0.1486 |   0.9258 |          0.9758 |         0.8958 |
|        11 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.051 |                9 | syntax                |         6402 |   0.1486 |   0.9204 |          0.9762 |         0.8942 |
|        12 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |         nan     | nan             | not_run       |       0.804 |               10 | syntax                |        15895 |   0.1486 |   0.9209 |          0.9762 |         0.8955 |
|        13 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.079 |               11 | syntax                |         5995 |   0.1486 |   0.9346 |          0.9763 |         0.8978 |
|        14 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |         nan     | nan             | not_run       |       0.737 |               12 | syntax                |        14691 |   0.1486 |   0.9369 |          0.9763 |         0.8992 |
|        15 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.741 |               13 | syntax                |         4145 |   0.7076 |   0.9541 |          0.9763 |         0.9013 |
|        16 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |           1     | UNKNOWN/TIMEOUT | continue_fail |       0.097 |               14 | semantic              |         2097 |   0.506  |   0.9559 |          0.9763 |         0.9008 |
|        17 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |         nan     | nan             | not_run       |       0.5   |               15 | syntax                |         4317 |   0.1486 |   0.9408 |          0.9763 |         0.9006 |
|        18 | reason_then_generate |      2 |                   2 | False           |          1 | True         | False      |           0.729 | COUNTEREXAMPLE  | continue_fail |       0.63  |                0 | semantic              |        15811 |   0.1191 |   0.9468 |          0.9763 |         0.9001 |
|        19 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |           0.729 | COUNTEREXAMPLE  | continue_fail |       0.067 |                1 | semantic              |         5788 |   0.1486 |   0.9489 |          0.9763 |         0.8999 |
|        20 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |         nan     | nan             | not_run       |       0.682 |                2 | syntax                |        14639 | nan      | nan      |        nan      |       nan      |

## GBT contributions (exact path-dependent TreeSHAP on the re-fitted fold model; reproduces the saved held-out score, max gap 2.2e-16)

- attempt 2: p = 0.3100 (base log-odds +0.37, total -0.80); cumulative_tokens = 2.135e+04 -> -1.01; min_novelty = 0.6995 -> -0.52; candidate_lines = 41 -> -0.46; remaining_budget = 18 -> +0.41; truncated_generations_so_far = 2 -> +0.34
- attempt 4: p = 0.0313 (base log-odds +0.37, total -3.43); candidate_lines = 118 -> -2.33; cumulative_tokens = 5.108e+04 -> -1.74; truncated_generations_so_far = 6 -> +0.70; min_novelty = 0.4805 -> -0.25; duplicate_generations_so_far = 2 -> -0.23
- attempt 9: p = 0.1800 (base log-odds +0.37, total -1.52); cumulative_tokens = 1.211e+05 -> -1.46; truncated_generations_so_far = 13 -> +1.08; candidate_lines = 57 -> -0.51; remaining_budget = 11 -> -0.44; duplicate_generations_so_far = 4 -> -0.43
- attempt 15: p = 0.7076 (base log-odds +0.37, total +0.88); truncated_generations_so_far = 18 -> +1.51; cumulative_tokens = 1.978e+05 -> -1.10; candidate_lines = 14 -> +0.81; duplicate_generations_so_far = 6 -> -0.36; remaining_budget = 5 -> -0.30
- attempt 19: p = 0.1486 (base log-odds +0.37, total -1.75); cumulative_tokens = 2.41e+05 -> -1.42; truncated_generations_so_far = 19 -> +1.08; candidate_lines = 45 -> -0.46; remaining_budget = 1 -> -0.44; duplicate_generations_so_far = 7 -> -0.43

## Compiler output at failed-compile attempts (first 160 chars)

- attempt 1: /home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2/seed_0/c910_decd_special/candidates/iter_001.v:1: warning: macro s
- attempt 3: /home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2/seed_0/c910_decd_special/candidates/iter_003.v:1: warning: macro s
- attempt 4: /home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2/seed_0/c910_decd_special/candidates/iter_004.v:1: warning: macro v
- attempt 5: /home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2/seed_0/c910_decd_special/candidates/iter_005.v:1: warning: macro s
- attempt 6: /home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2/seed_0/c910_decd_special/candidates/iter_006.v:1: warning: macro v
- attempt 7: /home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2/seed_0/c910_decd_special/candidates/iter_007.v:1: warning: macro s

## Last reflection before the final attempt

```
{
 "failure_category": "semantic",
 "root_cause": "The logic for `x_split_short_type` and `x_split_short_potnt` is overly complex and does not correctly implement the specified conditions, especially those involving `cp0_idu_frm` and `cp0_idu_cskyee`.",
 "recommended_change": "Simplify the logic for `x_split_short_type` and `x_split_short_potnt` to correctly implement the specified conditions. Ensure that the conditions involving `cp0_idu_frm` and `cp0_idu_cskyee` are correctly evaluated."
}
```
