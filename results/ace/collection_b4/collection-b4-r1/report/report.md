# collection_b4 report

`/home/users/ntu/dave0015/verifiable-stopping-b4/results/ace/collection_b4/collection-b4-r1` · git `06228d3b9592` · pipeline ok: **True**

Fourth collection batch: eight new combinational tasks from five projects, one run each (seed 0), same collection contract as b1-b3. jt12 and jt51 share held-out family jotego. Exploratory data, not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/c906_booth_code33 | cap | 20 | - | - | 0 | 0 | 82,661 | 2.208 | 2.941 | 122.69 |
| seed_0/c906_plic_arb4 | cap | 20 | - | - | 0 | 0 | 115,512 | 2.092 | 2.391 | 217.971 |
| seed_0/jt12_eg_final | solved | 2 | 2 | 2 | 0 | 0 | 4,548 | 0.264 | 0.259 | 7.138 |
| seed_0/jt12_pg_detune | cap | 20 | - | - | 1 $signed | 0 | 148,038 | 1.883 | 1.693 | 305.409 |
| seed_0/jt12_pg_inc | cap | 20 | - | - | 0 | 0 | 79,302 | 2.463 | 2.957 | 130.191 |
| seed_0/jt51_lin2exp | cap | 20 | - | - | 15 break,return,while | 0 | 68,161 | 0.232 | 0 | 105.648 |
| seed_0/serv_rf_if | cap | 20 | - | - | 0 | 0 | 152,797 | 1.564 | 0.197 | 221.746 |
| seed_0/usbh_crc16 | solved | 8 | 8 | 8 | 0 | 0 | 19,845 | 0.599 | 0.503 | 27.145 |

**Totals:** 8/8 runs; status {'solved': 2, 'cap': 6, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 130 candidates; 16 language rejections (pilot restriction, not functional failures) in 2 runs; 0 formal rejections in 0 runs; 670,864 tokens; model 1137.9 s; Icarus 11.31 s; Yosys 10.94 s; truncated calls 2.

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
 "rows": 122,
 "labelled": 122,
 "censored": 0,
 "label_counts": {
  "0": 114,
  "1": 8
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 6,
  "success": 2
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 44,
  "after_compile_failure/label=1": 6,
  "after_evaluated/label=0": 54,
  "after_evaluated/label=1": 2,
  "after_language_reject/label=0": 16
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 5,
  "tasks_with_states": 8,
  "runs_with_states": 8,
  "runs_with_negative_states": 6
 },
 "note": "pipeline validation only; no model was fitted"
}
```
