# collection_b6 report

`/home/users/ntu/dave0015/verifiable-stopping-b6-r2/results/ace/collection_b6/collection-b6-r2` · git `699ac43e4488` · pipeline ok: **True**

Sixth collection batch: seven Mac-qualified combinational tasks, one run each at seed 0. Same collection policy as B1-B5; no learned early stopping. New histories for GBT training, not benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/c910_decd_special | cap | 20 | - | - | 0 | 0 | 259,390 | 2.737 | 0.836 | 533.761 |
| seed_0/c910_fadd_close_s0 | cap | 20 | - | - | 8 $clog2,$countones,break,return,while | 0 | 113,845 | 1.477 | 1.246 | 226.758 |
| seed_0/cva5_fp_special | solved | 1 | 1 | 1 | 0 | 0 | 651 | 0.139 | 0.132 | 1.776 |
| seed_0/hazard3_shift_barrel | solved | 7 | 7 | 7 | 0 | 0 | 19,636 | 1.126 | 1.133 | 31.728 |
| seed_0/j80_jump_test | solved | 1 | 1 | 1 | 0 | 0 | 825 | 0.103 | 0.152 | 2.753 |
| seed_0/uhd_cic_dec_shifter | cap | 20 | - | - | 14 break,while | 0 | 53,534 | 0.839 | 1.283 | 87.932 |
| seed_0/uhd_float_to_fixed | cap | 20 | - | - | 0 | 0 | 85,632 | 2.85 | 1.213 | 137.534 |

**Totals:** 7/7 runs; status {'solved': 3, 'cap': 4, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 89 candidates; 22 language rejections (pilot restriction, not functional failures) in 2 runs; 0 formal rejections in 0 runs; 533,513 tokens; model 1022.2 s; Icarus 9.27 s; Yosys 6.0 s; truncated calls 20.

**Unresolved (gate halts):** none  
**Missing runs:** none  
**Errors:** none  
**Task identity problems:** none  
**Config problems:** none

## Dataset adapter (no fitting)

```
{
 "ok": true,
 "problems": [],
 "rows": 82,
 "labelled": 82,
 "censored": 0,
 "label_counts": {
  "0": 76,
  "1": 6
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 4,
  "success": 3
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 32,
  "after_compile_failure/label=1": 3,
  "after_evaluated/label=0": 24,
  "after_evaluated/label=1": 3,
  "after_language_reject/label=0": 20
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 3,
  "tasks_with_states": 5,
  "runs_with_states": 5,
  "runs_with_negative_states": 4
 },
 "note": "pipeline validation only; no model was fitted"
}
```
