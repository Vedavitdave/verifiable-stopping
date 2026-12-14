# late_recovery_c1_s1 report

`/home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s1` · git `2cfc36466388` · pipeline ok: **True**

Late-recovery wave C, stage C1 (seed-1 part): six previously capped external tasks with only seed 0 so far, seed 1 only. Same policy and checker as B7; no learned stopping. Selected diagnostic sample of hard tasks, not new independent tasks or benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_1/c906_plic_arb4 | solved | 14 | 14 | 14 | 0 | 0 | 69,342 | 1.919 | 2.031 | 129.411 |
| seed_1/cvw_clmul | solved | 19 | 19 | 19 | 0 | 0 | 68,630 | 5.633 | 2.23 | 178.044 |
| seed_1/jt12_pg_detune | cap | 20 | - | - | 0 | 0 | 125,893 | 2.418 | 3.981 | 223.647 |
| seed_1/jt12_pg_inc | cap | 20 | - | - | 2 initial | 0 | 84,123 | 2.046 | 2.414 | 136.144 |
| seed_1/ot_hamming_dec22 | cap | 20 | - | - | 0 | 0 | 208,149 | 3.497 | 1.313 | 469.704 |
| seed_1/serv_rf_if | unresolved (success_gate_unresolved) | 13 | - | 13 | 0 | 0 | 107,740 | 1.234 | 0.128 | 171.283 |

**Totals:** 6/6 runs; status {'solved': 2, 'cap': 3, 'action_exhausted': 0, 'unresolved': 1, 'interrupted': 0, 'other': 0}; 106 candidates; 2 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 663,877 tokens; model 1308.2 s; Icarus 16.75 s; Yosys 12.1 s; truncated calls 7.

**Unresolved (gate halts):** {'seed_1/serv_rf_if': 'success_gate_unresolved'}  
**Missing runs:** none  
**Errors:** none  
**Task identity problems:** none  
**Config problems:** none

## Dataset adapter (no fitting)

```
{
 "ok": true,
 "problems": [],
 "rows": 101,
 "labelled": 88,
 "censored": 13,
 "label_counts": {
  "0": 57,
  "1": 31
 },
 "censor_reasons": {
  "success_gate_unresolved": 13
 },
 "terminal_counts": {
  "success": 2,
  "cap": 3,
  "success_gate_unresolved": 1
 },
 "disagreement_counts": {
  "icarus_pass_formal_unconfirmed": 1
 },
 "phase_counts": {
  "after_compile_failure/label=0": 26,
  "after_compile_failure/label=1": 17,
  "after_compile_failure/label=None": 10,
  "after_evaluated/label=0": 29,
  "after_evaluated/label=1": 14,
  "after_evaluated/label=None": 3,
  "after_language_reject/label=0": 2
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 5,
  "tasks_with_states": 6,
  "runs_with_states": 6,
  "runs_with_negative_states": 3
 },
 "note": "pipeline validation only; no model was fitted"
}
```
