# collection_b2 report

`/home/users/ntu/dave0015/verifiable-stopping-pilot-a/results/ace/collection_b2/collection-b2-r1` · git `c91a9286f2b1` · pipeline ok: **True**

Second collection batch: 6 external combinational tasks (S-boxes, SECDED checksum, carry-less multiply, comparison) from 3 projects and 2 sources, one run each (seed 0), same contract as collection_b1 so the two pool. Exploratory; not yet a GBT dataset (docs/first_collection_plan.md readiness criteria) and not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/cvw_clmul | cap | 20 | - | - | 0 | 0 | 56,538 | 5.233 | 2.408 | 74.497 |
| seed_0/cvw_comparator16 | cap | 20 | - | - | 2 $signed | 0 | 65,476 | 1.9 | 1.205 | 109.897 |
| seed_0/ot_ascon_sbox | solved | 6 | 6 | 6 | 1 initial | 0 | 25,298 | 0.462 | 0.402 | 62.686 |
| seed_0/ot_hamming_dec22 | cap | 20 | - | - | 0 | 0 | 161,710 | 2.097 | 1.397 | 310.174 |
| seed_0/ot_hamming_enc22 | cap | 20 | - | - | 0 | 0 | 106,936 | 2.555 | 2.53 | 210.983 |
| seed_0/present_sbox | solved | 3 | 3 | 3 | 0 | 0 | 8,587 | 0.314 | 0.081 | 17.423 |

**Totals:** 6/6 runs; status {'solved': 2, 'cap': 4, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 89 candidates; 3 language rejections (pilot restriction, not functional failures) in 2 runs; 0 formal rejections in 0 runs; 424,545 tokens; model 785.7 s; Icarus 12.56 s; Yosys 8.02 s; truncated calls 1.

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
 "rows": 83,
 "labelled": 83,
 "censored": 0,
 "label_counts": {
  "0": 76,
  "1": 7
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 4,
  "success": 2
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 39,
  "after_compile_failure/label=1": 4,
  "after_evaluated/label=0": 35,
  "after_evaluated/label=1": 2,
  "after_language_reject/label=0": 2,
  "after_language_reject/label=1": 1
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 2,
  "projects": 3,
  "tasks_with_states": 6,
  "runs_with_states": 6,
  "runs_with_negative_states": 4
 },
 "note": "pipeline validation only; no model was fitted"
}
```
