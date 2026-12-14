# Case B_late_false_pessimistic_cvw_clmul_s1

- run: `seed_1/cvw_clmul`; task `cvw_clmul`; family `cvw`; part `wave_c`
- eventual outcome: verified success (label 1); trajectory records: 19
- why selected: late false pessimism in all four models; success at the last possible attempt (19)

## Trajectory (one row per evaluated candidate; model scores are held-out, made after that attempt)

|   attempt | action               |   rung |   next_rung_planned | pending_entry   |   dup_gens | compile_ok   | sim_pass   |   mismatch_frac | formal          | gate          |   edit_frac |   no_impr_streak | reflection_category   |   gen_tokens |      GBT |      MLP |   LSTM-sequence |   LSTM-current |
|----------:|:---------------------|-------:|--------------------:|:----------------|-----------:|:-------------|:-----------|----------------:|:----------------|:--------------|------------:|-----------------:|:----------------------|-------------:|---------:|---------:|----------------:|---------------:|
|         1 | initial_generation   |      0 |                   0 | False           |          0 | False        | False      |             nan | nan             | not_run       |     nan     |                0 | syntax                |          621 |   0.877  |   0.8907 |          0.8705 |         0.8612 |
|         2 | repair_in_place      |      0 |                   0 | False           |          0 | True         | False      |               1 | UNKNOWN/TIMEOUT | continue_fail |       0.2   |                0 | semantic              |         1050 |   0.9304 |   0.8382 |          0.8669 |         0.8165 |
|         3 | repair_in_place      |      0 |                   0 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.158 |                1 | syntax                |         1144 |   0.9227 |   0.8101 |          0.8252 |         0.8092 |
|         4 | repair_in_place      |      0 |                   1 | True            |          0 | False        | False      |             nan | nan             | not_run       |       0.211 |                2 | syntax                |         1410 |   0.7906 |   0.7931 |          0.6946 |         0.7758 |
|         5 | reset_resample       |      1 |                   2 | True            |          0 | False        | False      |             nan | nan             | not_run       |       0.385 |                3 | syntax                |          619 |   0.8179 |   0.6586 |          0.5504 |         0.6911 |
|         6 | reason_then_generate |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.745 |                4 | syntax                |         4404 |   0.4871 |   0.4889 |          0.3779 |         0.5197 |
|         7 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.074 |                5 | syntax                |         4883 |   0.0822 |   0.1574 |          0.2153 |         0.1529 |
|         8 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |             nan | nan             | not_run       |       0.72  |                6 | syntax                |         7551 |   0.1356 |   0.1926 |          0.1553 |         0.1774 |
|         9 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.273 |                7 | syntax                |         1665 |   0.0412 |   0.2202 |          0.1248 |         0.2183 |
|        10 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.05  |                8 | syntax                |         1568 |   0.1287 |   0.1236 |          0.0893 |         0.1321 |
|        11 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.429 |                9 | syntax                |         1370 |   0.1383 |   0.1744 |          0.0681 |         0.178  |
|        12 | repair_in_place      |      2 |                   2 | False           |          0 | True         | False      |               1 | UNKNOWN/TIMEOUT | continue_fail |       0.394 |               10 | semantic              |         1482 |   0.1193 |   0.1246 |          0.0388 |         0.1352 |
|        13 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.167 |               11 | syntax                |         1132 |   0.1355 |   0.0917 |          0.0315 |         0.1086 |
|        14 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.366 |               12 | syntax                |         1275 |   0.0934 |   0.074  |          0.0298 |         0.097  |
|        15 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.045 |               13 | syntax                |         1180 |   0.0964 |   0.036  |          0.0294 |         0.0749 |
|        16 | reason_then_generate |      2 |                   2 | False           |          1 | False        | False      |             nan | nan             | not_run       |       0.652 |               14 | syntax                |         4006 |   0.0417 |   0.0301 |          0.0294 |         0.0715 |
|        17 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.4   |               15 | syntax                |         1873 |   0.0417 |   0.0295 |          0.0294 |         0.0717 |
|        18 | repair_in_place      |      2 |                   2 | False           |          0 | False        | False      |             nan | nan             | not_run       |       0.259 |               16 | syntax                |         1810 |   0.0863 |   0.0188 |          0.0294 |         0.0657 |
|        19 | reason_then_generate |      2 |                   2 | False           |          1 | True         | True       |               0 | EQUIVALENT      | accept        |       0.733 |                0 | nan                   |         3671 | nan      | nan      |        nan      |       nan      |

## GBT contributions (exact path-dependent TreeSHAP on the re-fitted fold model; reproduces the saved held-out score, max gap 2.2e-16)

- attempt 9: p = 0.0412 (base log-odds -0.29, total -3.15); cumulative_tokens = 3.782e+04 -> -1.98; compile_failures_so_far = 8 -> -0.63; candidate_lines = 21 -> +0.31; candidate_index = 9 -> -0.16; min_novelty = 0.3568 -> -0.12
- attempt 12: p = 0.1193 (base log-odds -0.29, total -2.00); cumulative_tokens = 4.598e+04 -> -2.03; candidate_lines = 17 -> +0.76; last_step_tokens = 2519 -> +0.40; compile_failures_so_far = 10 -> -0.29; candidate_index = 12 -> -0.17
- attempt 15: p = 0.0964 (base log-odds -0.29, total -2.24); cumulative_tokens = 5.284e+04 -> -1.95; last_step_tokens = 2219 -> +0.34; compile_failures_so_far = 13 -> -0.27; candidate_lines = 22 -> +0.21; candidate_index = 15 -> -0.17
- attempt 18: p = 0.0863 (base log-odds -0.29, total -2.36); cumulative_tokens = 6.496e+04 -> -1.90; last_step_tokens = 2920 -> +0.57; compile_failures_so_far = 16 -> -0.27; candidate_index = 18 -> -0.17; min_novelty = 0.1719 -> -0.17

## Compiler output at failed-compile attempts (first 160 chars)

- attempt 1: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/cvw_clmul/candidates/i
- attempt 3: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/cvw_clmul/candidates/i
- attempt 4: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/cvw_clmul/candidates/i
- attempt 5: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/cvw_clmul/candidates/i
- attempt 6: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/cvw_clmul/candidates/i
- attempt 7: /home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1/seed_1/cvw_clmul/candidates/i

## Last reflection before the final attempt

```
{
 "failure_category": "syntax",
 "root_cause": "The use of `genvar` inside an `always @(*)` block is not allowed in synthesizable Verilog.",
 "recommended_change": "Move the `genvar` loop outside the `always @(*)` block."
}
```
