# collection_b1 report

`/home/users/ntu/dave0015/verifiable-stopping-pilot-a/results/ace/collection_b1/collection-b1-r1` · git `e5f0da665377` · pipeline ok: **True**

First live collection batch: 9 external combinational tasks from 7 projects and 2 sources, one run each (seed 0). Exploratory: decides whether repeats and the next tasks are worth running. Not yet a GBT dataset (see docs/first_collection_plan.md readiness criteria) and not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/axis_priority_encoder | solved | 6 | 6 | 6 | 0 | 0 | 17,889 | 0.596 | 0.681 | 32.595 |
| seed_0/cv32_ff_one | solved | 6 | 6 | 6 | 2 break | 0 | 16,378 | 0.463 | 0.432 | 30.254 |
| seed_0/cv32_popcnt | solved | 1 | 1 | 1 | 0 | 0 | 579 | 0.149 | 0.332 | 2.066 |
| seed_0/cvw_aplusbeq0 | solved | 1 | 1 | 1 | 0 | 0 | 459 | 0.077 | 0.083 | 0.538 |
| seed_0/cvw_prioritythermometer | unresolved (success_gate_unresolved) | 15 | - | 15 | 4 break | 0 | 35,739 | 1.263 | 0.762 | 60.457 |
| seed_0/nyuzi_oh_to_idx | solved | 1 | 1 | 1 | 0 | 0 | 486 | 0.106 | 0.088 | 0.971 |
| seed_0/oc13_qadd | cap | 20 | - | - | 0 | 0 | 80,700 | 2.915 | 1.911 | 140.19 |
| seed_0/ot_onehot_enc | solved | 1 | 1 | 1 | 0 | 0 | 451 | 0.039 | 0.105 | 0.615 |
| seed_0/present_permutation | solved | 1 | 1 | 1 | 0 | 0 | 1,328 | 0.119 | 0.088 | 7.147 |

**Totals:** 9/9 runs; status {'solved': 7, 'cap': 1, 'action_exhausted': 0, 'unresolved': 1, 'interrupted': 0, 'other': 0}; 52 candidates; 6 language rejections (pilot restriction, not functional failures) in 2 runs; 0 formal rejections in 0 runs; 154,009 tokens; model 274.8 s; Icarus 5.73 s; Yosys 4.48 s; truncated calls 0.

**Unresolved (gate halts):** {'seed_0/cvw_prioritythermometer': 'success_gate_unresolved'}  
**Missing runs:** none  
**Errors:** none  
**Task identity problems:** none  
**Config problems:** none

## Dataset adapter (no fitting)

```
{
 "ok": true,
 "problems": [],
 "rows": 44,
 "labelled": 29,
 "censored": 15,
 "label_counts": {
  "0": 19,
  "1": 10
 },
 "censor_reasons": {
  "success_gate_unresolved": 15
 },
 "terminal_counts": {
  "success": 7,
  "success_gate_unresolved": 1,
  "cap": 1
 },
 "disagreement_counts": {
  "icarus_pass_formal_unconfirmed": 1
 },
 "phase_counts": {
  "after_compile_failure/label=0": 5,
  "after_compile_failure/label=1": 3,
  "after_compile_failure/label=None": 5,
  "after_evaluated/label=0": 14,
  "after_evaluated/label=1": 5,
  "after_evaluated/label=None": 6,
  "after_language_reject/label=1": 2,
  "after_language_reject/label=None": 4
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 2,
  "projects": 4,
  "tasks_with_states": 4,
  "runs_with_states": 4,
  "runs_with_negative_states": 1
 },
 "note": "pipeline validation only; no model was fitted"
}
```
