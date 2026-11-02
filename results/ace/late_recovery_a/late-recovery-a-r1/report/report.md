# late_recovery_a report

`/home/users/ntu/dave0015/verifiable-stopping-late-recovery-a/results/ace/late_recovery_a/late-recovery-a-r1` · git `8d302f772ef2` · pipeline ok: **True**

Late-recovery probe stage A: four previously capped external tasks, seed 1 only. Same policy and checker; no learned stopping. Stage B is not automatically submitted. Selected diagnostic sample, not new independent tasks or benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_1/c906_booth_code33 | cap | 20 | - | - | 0 | 0 | 94,025 | 2.408 | 2.127 | 189.696 |
| seed_1/cvw_comparator16 | cap | 20 | - | - | 1 $signed | 0 | 62,275 | 2.801 | 2.372 | 97.811 |
| seed_1/ot_hamming_enc22 | solved | 7 | 7 | 7 | 0 | 0 | 33,861 | 0.948 | 1.638 | 68.387 |
| seed_1/uhd_float_to_fixed | solved | 5 | 5 | 5 | 0 | 0 | 14,239 | 0.662 | 0.654 | 25.734 |

**Totals:** 4/4 runs; status {'solved': 2, 'cap': 2, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 52 candidates; 1 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 204,400 tokens; model 381.6 s; Icarus 6.82 s; Yosys 6.79 s; truncated calls 0.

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
 "rows": 48,
 "labelled": 48,
 "censored": 0,
 "label_counts": {
  "0": 38,
  "1": 10
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 2,
  "success": 2
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 6,
  "after_evaluated/label=0": 31,
  "after_evaluated/label=1": 10,
  "after_language_reject/label=0": 1
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 4,
  "tasks_with_states": 4,
  "runs_with_states": 4,
  "runs_with_negative_states": 2
 },
 "note": "pipeline validation only; no model was fitted"
}
```
