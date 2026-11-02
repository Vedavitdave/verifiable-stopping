# collection_b5 report

`/home/users/ntu/dave0015/verifiable-stopping-b5-r2/results/ace/collection_b5/collection-b5-r1` · git `d3e55764d1d8` · pipeline ok: **True**

Fifth collection batch: seven new combinational tasks, one run each (seed 0), under the unchanged b1-b4 contract and repair policy. Related source families must remain grouped in later GBT testing; see task_specs/source_families.json. Exploratory repair histories, not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/c906_fcnvt_xtoh_sh | cap | 20 | - | - | 0 | 0 | 128,730 | 1.936 | 0.716 | 241.222 |
| seed_0/c906_ifu_pre_decd | cap | 20 | - | - | 1 return | 0 | 245,628 | 2.425 | 1.443 | 474.67 |
| seed_0/hazard3_onehot_encode | solved | 7 | 7 | 7 | 0 | 0 | 22,213 | 1.07 | 0.86 | 44.516 |
| seed_0/j80_scancode_translator | solved | 2 | 2 | 2 | 0 | 0 | 10,032 | 0.196 | 0.128 | 33.858 |
| seed_0/jt12_eg_step | cap | 20 | - | - | 0 | 0 | 162,623 | 2.33 | 0 | 296.532 |
| seed_0/jt51_pm | cap | 20 | - | - | 0 | 0 | 155,999 | 2.266 | 1.077 | 310.986 |
| seed_0/pulp_divsqrt_iteration | solved | 5 | 5 | 5 | 0 | 0 | 11,898 | 0.615 | 0.426 | 18.808 |

**Totals:** 7/7 runs; status {'solved': 3, 'cap': 4, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 94 candidates; 1 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 737,123 tokens; model 1420.6 s; Icarus 10.84 s; Yosys 4.65 s; truncated calls 15.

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
 "rows": 87,
 "labelled": 87,
 "censored": 0,
 "label_counts": {
  "0": 76,
  "1": 11
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 4,
  "success": 3
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 55,
  "after_compile_failure/label=1": 3,
  "after_evaluated/label=0": 20,
  "after_evaluated/label=1": 8,
  "after_language_reject/label=0": 1
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 6,
  "tasks_with_states": 7,
  "runs_with_states": 7,
  "runs_with_negative_states": 4
 },
 "note": "pipeline validation only; no model was fitted"
}
```
