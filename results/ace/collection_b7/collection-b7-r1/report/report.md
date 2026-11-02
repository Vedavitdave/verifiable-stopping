# collection_b7 report

`/home/users/ntu/dave0015/verifiable-stopping-b7/results/ace/collection_b7/collection-b7-r1` · git `5beffcc5c4a8` · pipeline ok: **True**

Seventh collection batch: two Mac-validated combinational tasks (T-Head PMP address match; JKU 16-bit ALU with flags), one run each at seed 0. Same collection policy as B1-B6; no learned early stopping. New histories for GBT training, not benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/c910_pmp_comp_hit | cap | 20 | - | - | 8 $clog2,$countones,break | 0 | 89,204 | 2.136 | 1.633 | 159.381 |
| seed_0/jku_alu16_flags | solved | 6 | 6 | 6 | 0 | 0 | 39,659 | 0.81 | 0.996 | 70.604 |

**Totals:** 2/2 runs; status {'solved': 1, 'cap': 1, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 26 candidates; 8 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 128,863 tokens; model 230.0 s; Icarus 2.95 s; Yosys 2.63 s; truncated calls 1.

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
 "rows": 24,
 "labelled": 24,
 "censored": 0,
 "label_counts": {
  "0": 19,
  "1": 5
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 1,
  "success": 1
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 8,
  "after_compile_failure/label=1": 3,
  "after_evaluated/label=0": 3,
  "after_evaluated/label=1": 2,
  "after_language_reject/label=0": 8
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 2,
  "projects": 2,
  "tasks_with_states": 2,
  "runs_with_states": 2,
  "runs_with_negative_states": 1
 },
 "note": "pipeline validation only; no model was fitted"
}
```
