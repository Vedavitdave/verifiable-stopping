# late_recovery_c2_s4 report

`/home/users/ntu/dave0015/verifiable-stopping-late-recovery-c2/results/ace/late_recovery_c2/late-recovery-c2-r1/late_recovery_c2_s4` · git `c6678f8ae846` · pipeline ok: **True**

Late-recovery wave C, stage C2 (seed-4 part): the four C1 seed-3 tasks, seed 4 only. Same packages, policy and checker as C1/B7; no learned stopping. Replication of selected hard tasks, not new independent tasks or benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_4/c906_booth_code33 | solved | 4 | 4 | 4 | 0 | 0 | 13,850 | 0.472 | 0.681 | 27.349 |
| seed_4/cvw_comparator16 | cap | 20 | - | - | 2 $signed | 0 | 64,506 | 1.774 | 1.44 | 96.793 |
| seed_4/ot_hamming_enc22 | solved | 14 | 14 | 14 | 0 | 0 | 66,886 | 1.392 | 2.1 | 129.279 |
| seed_4/uhd_float_to_fixed | solved | 4 | 4 | 4 | 0 | 0 | 9,475 | 0.345 | 0.499 | 14.747 |

**Totals:** 4/4 runs; status {'solved': 3, 'cap': 1, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 42 candidates; 2 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 154,717 tokens; model 268.2 s; Icarus 3.98 s; Yosys 4.72 s; truncated calls 0.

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
 "rows": 38,
 "labelled": 38,
 "censored": 0,
 "label_counts": {
  "0": 19,
  "1": 19
 },
 "censor_reasons": {},
 "terminal_counts": {
  "success": 3,
  "cap": 1
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 6,
  "after_compile_failure/label=1": 1,
  "after_evaluated/label=0": 11,
  "after_evaluated/label=1": 18,
  "after_language_reject/label=0": 2
 },
 "duplicate_state_groups": 0,
 "duplicate_groups_with_conflicting_labels": 0,
 "independent": {
  "sources": 1,
  "projects": 4,
  "tasks_with_states": 4,
  "runs_with_states": 4,
  "runs_with_negative_states": 1
 },
 "note": "pipeline validation only; no model was fitted"
}
```
