# Pilot batch A report

`/home/users/ntu/dave0015/verifiable-stopping-pilot-a/results/ace/pilot_batch_a/pilot-a-r1` · git `3f0d2f74bfd3` · pipeline ok: **True**

Pipeline validation of 3 small tasks x 3 seeds. Seeds share early candidates at temperature 0. Not a GBT dataset and not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|
| seed_0/oc02_bitscan | unresolved (success_gate_unresolved) | 4 | - | 4 | 0 | 7,136 | 0.307 | 0.067 | 11.272 |
| seed_0/oc22_gray2bin | action_exhausted | 7 | - | - | 0 | 23,915 | 0.534 | 0.526 | 48.948 |
| seed_0/oc26_mux4to1 | solved | 1 | 1 | 1 | 0 | 473 | 0.113 | 0.052 | 11.836 |
| seed_1/oc02_bitscan | unresolved (success_gate_unresolved) | 2 | - | 2 | 0 | 2,538 | 0.26 | 0.07 | 3.849 |
| seed_1/oc22_gray2bin | solved | 5 | 5 | 5 | 0 | 10,158 | 0.589 | 0.477 | 22.844 |
| seed_1/oc26_mux4to1 | solved | 1 | 1 | 1 | 0 | 473 | 0.076 | 0.056 | 1.328 |
| seed_2/oc02_bitscan | unresolved (success_gate_unresolved) | 2 | - | 2 | 0 | 2,529 | 0.197 | 0.065 | 3.707 |
| seed_2/oc22_gray2bin | action_exhausted | 3 | - | - | 0 | 8,340 | 0.354 | 0.32 | 17.23 |
| seed_2/oc26_mux4to1 | solved | 1 | 1 | 1 | 0 | 473 | 0.107 | 0.058 | 1.535 |

**Totals:** 9/9 runs; status {'solved': 4, 'cap': 0, 'action_exhausted': 2, 'unresolved': 3, 'interrupted': 0, 'other': 0}; 26 candidates; 0 formal rejections in 0 runs; 56,035 tokens; model 122.5 s; Icarus 2.54 s; Yosys 1.69 s; truncated calls 0.

**Unresolved (gate halts):** {'seed_0/oc02_bitscan': 'success_gate_unresolved', 'seed_1/oc02_bitscan': 'success_gate_unresolved', 'seed_2/oc02_bitscan': 'success_gate_unresolved'}  
**Missing runs:** none  
**Errors:** none  
**Task identity problems:** none  
**Config problems:** none

## Dataset adapter (no fitting)

```
{
 "ok": true,
 "problems": [],
 "rows": 22,
 "labelled": 14,
 "censored": 8,
 "label_counts": {
  "0": 10,
  "1": 4
 },
 "censor_reasons": {
  "success_gate_unresolved": 8
 },
 "terminal_counts": {
  "success_gate_unresolved": 3,
  "action_exhaustion": 2,
  "success": 4
 },
 "disagreement_counts": {
  "icarus_pass_formal_unconfirmed": 3
 },
 "note": "pipeline validation only; no model was fitted"
}
```
