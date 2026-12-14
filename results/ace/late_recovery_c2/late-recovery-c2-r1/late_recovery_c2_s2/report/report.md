# late_recovery_c2_s2 report

`/home/users/ntu/dave0015/verifiable-stopping-late-recovery-c2/results/ace/late_recovery_c2/late-recovery-c2-r1/late_recovery_c2_s2` · git `c6678f8ae846` · pipeline ok: **True**

Late-recovery wave C, stage C2 (seed-2 part): the six C1 seed-1 tasks, seed 2 only. Same packages, policy and checker as C1/B7; no learned stopping. Replication of selected hard tasks, not new independent tasks or benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_2/c906_plic_arb4 | cap | 20 | - | - | 0 | 0 | 113,281 | 2.06 | 2.763 | 217.864 |
| seed_2/cvw_clmul | solved | 7 | 7 | 7 | 0 | 0 | 15,419 | 3.191 | 1.632 | 31.772 |
| seed_2/jt12_pg_detune | cap | 20 | - | - | 0 | 0 | 139,271 | 1.27 | 1.763 | 254.388 |
| seed_2/jt12_pg_inc | solved | 9 | 9 | 9 | 0 | 0 | 32,987 | 0.839 | 2.596 | 63.1 |
| seed_2/ot_hamming_dec22 | action_exhausted | 5 | - | - | 0 | 0 | 59,533 | 0.367 | 0.202 | 142.099 |
| seed_2/serv_rf_if | cap | 20 | - | - | 0 | 0 | 184,421 | 1.559 | 0.288 | 310.907 |

**Totals:** 6/6 runs; status {'solved': 2, 'cap': 3, 'action_exhausted': 1, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 81 candidates; 0 language rejections (pilot restriction, not functional failures) in 0 runs; 0 formal rejections in 0 runs; 544,912 tokens; model 1020.1 s; Icarus 9.29 s; Yosys 9.24 s; truncated calls 2.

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
 "rows": 76,
 "labelled": 76,
 "censored": 0,
 "label_counts": {
  "0": 62,
  "1": 14
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 3,
  "success": 2,
  "action_exhaustion": 1
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 31,
  "after_compile_failure/label=1": 5,
  "after_evaluated/label=0": 31,
  "after_evaluated/label=1": 9
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 5,
  "tasks_with_states": 6,
  "runs_with_states": 6,
  "runs_with_negative_states": 4
 },
 "note": "pipeline validation only; no model was fitted"
}
```
