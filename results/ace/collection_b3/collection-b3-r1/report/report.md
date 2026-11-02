# collection_b3 report

`/home/users/ntu/dave0015/verifiable-stopping-pilot-a/results/ace/collection_b3/collection-b3-r1` · git `9ff0242d368a` · pipeline ok: **True**

Third collection batch: four new external combinational tasks from four projects, one run each (seed 0), under the same contract and repair policy as b1 and b2. Adds histories for exploratory GBT fitting; not an evaluation result.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_0/caliptra_axi_addr | solved | 4 | 4 | 4 | 0 | 0 | 18,491 | 0.471 | 0.361 | 32.276 |
| seed_0/nyuzi_reciprocal_rom | solved | 3 | 3 | 3 | 0 | 0 | 19,182 | 0.193 | 0.17 | 56.387 |
| seed_0/secworks_sha256_k | solved | 2 | 2 | 2 | 0 | 0 | 11,150 | 0.114 | 0.168 | 24.319 |
| seed_0/zipcpu_iscachable | solved | 2 | 2 | 2 | 0 | 0 | 2,532 | 0.321 | 0.257 | 3.597 |

**Totals:** 4/4 runs; status {'solved': 4, 'cap': 0, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 11 candidates; 0 language rejections (pilot restriction, not functional failures) in 0 runs; 0 formal rejections in 0 runs; 51,355 tokens; model 116.6 s; Icarus 1.1 s; Yosys 0.96 s; truncated calls 0.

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
 "rows": 7,
 "labelled": 7,
 "censored": 0,
 "label_counts": {
  "0": 0,
  "1": 7
 },
 "censor_reasons": {},
 "terminal_counts": {
  "success": 4
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=1": 3,
  "after_evaluated/label=1": 4
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 4,
  "tasks_with_states": 4,
  "runs_with_states": 4,
  "runs_with_negative_states": 0
 },
 "note": "pipeline validation only; no model was fitted"
}
```
