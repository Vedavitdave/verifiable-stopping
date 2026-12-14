# late_recovery_c1_s3 report

`/home/users/ntu/dave0015/verifiable-stopping-late-recovery-c1/results/ace/late_recovery_c1/late-recovery-c1-r1/late_recovery_c1_s3` · git `2cfc36466388` · pipeline ok: **True**

Late-recovery wave C, stage C1 (seed-3 part): four previously capped external tasks already run at seeds 0-2, seed 3 only. Same policy and checker as B7; no learned stopping. Selected diagnostic sample of hard tasks, not new independent tasks or benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_3/c906_booth_code33 | cap | 20 | - | - | 0 | 0 | 82,959 | 2.316 | 1.648 | 130.392 |
| seed_3/cvw_comparator16 | cap | 20 | - | - | 1 $signed | 0 | 54,946 | 2.251 | 2.325 | 75.747 |
| seed_3/ot_hamming_enc22 | solved | 18 | 18 | 18 | 0 | 0 | 93,095 | 2.906 | 3.242 | 192.678 |
| seed_3/uhd_float_to_fixed | cap | 20 | - | - | 0 | 0 | 80,009 | 1.972 | 1.311 | 121.134 |

**Totals:** 4/4 runs; status {'solved': 1, 'cap': 3, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 78 candidates; 1 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 311,009 tokens; model 520.0 s; Icarus 9.45 s; Yosys 8.53 s; truncated calls 0.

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
 "rows": 74,
 "labelled": 74,
 "censored": 0,
 "label_counts": {
  "0": 57,
  "1": 17
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 3,
  "success": 1
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 18,
  "after_evaluated/label=0": 38,
  "after_evaluated/label=1": 17,
  "after_language_reject/label=0": 1
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 4,
  "tasks_with_states": 4,
  "runs_with_states": 4,
  "runs_with_negative_states": 3
 },
 "note": "pipeline validation only; no model was fitted"
}
```
