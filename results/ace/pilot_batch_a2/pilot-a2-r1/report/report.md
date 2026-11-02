# pilot_batch_a2 report

`/home/users/ntu/dave0015/verifiable-stopping-pilot-a/results/ace/pilot_batch_a2/pilot-a2-r1` · git `2d89ee8fb414` · pipeline ok: **True**

Pipeline validation of 3 small tasks x 3 seeds. Seeds share early candidates at temperature 0. Not a GBT dataset and not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/oc02_bitscan | solved | 12 | 12 | 12 | 9 $clog2,break,while | 0 | 28,654 | 0.149 | 0.098 | 48.649 |
| seed_0/oc22_gray2bin | solved | 3 | 3 | 3 | 0 | 0 | 11,915 | 0.286 | 0.292 | 24.835 |
| seed_0/oc26_mux4to1 | solved | 1 | 1 | 1 | 0 | 0 | 506 | 0.038 | 0.059 | 13.432 |
| seed_1/oc02_bitscan | cap | 20 | - | 10 | 14 $clog2,$countones,break,return,while | 2 | 57,434 | 0.758 | 240.593 | 103.473 |
| seed_1/oc22_gray2bin | solved | 4 | 4 | 4 | 0 | 0 | 10,180 | 0.284 | 0.63 | 18.383 |
| seed_1/oc26_mux4to1 | solved | 1 | 1 | 1 | 0 | 0 | 505 | 0.107 | 0.058 | 1.128 |
| seed_2/oc02_bitscan | solved | 12 | 12 | 12 | 8 $clog2,$countz,break,initial,while | 0 | 37,856 | 0.322 | 0.179 | 68.752 |
| seed_2/oc22_gray2bin | solved | 4 | 4 | 4 | 0 | 0 | 8,895 | 0.265 | 0.591 | 15.022 |
| seed_2/oc26_mux4to1 | solved | 1 | 1 | 1 | 0 | 0 | 505 | 0.158 | 0.058 | 1.055 |

**Totals:** 9/9 runs; status {'solved': 8, 'cap': 1, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 58 candidates; 31 language rejections (pilot restriction, not functional failures) in 3 runs; 2 formal rejections in 1 runs; 156,450 tokens; model 294.7 s; Icarus 2.37 s; Yosys 242.56 s; truncated calls 0.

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
 "rows": 49,
 "labelled": 49,
 "censored": 0,
 "label_counts": {
  "0": 19,
  "1": 30
 },
 "censor_reasons": {},
 "terminal_counts": {
  "success": 8,
  "cap": 1
 },
 "disagreement_counts": {
  "icarus_pass_formal_counterexample": 2
 },
 "note": "pipeline validation only; no model was fitted"
}
```
