# late_recovery_b report

`/home/users/ntu/dave0015/verifiable-stopping-late-recovery-b/results/ace/late_recovery_b/late-recovery-b-r1` · git `49caac0ce9e8` · pipeline ok: **True**

Late-recovery probe stage B: same four previously capped external tasks, seed 2 only. Stage A operational/diversity audit passed. No task substitution, policy changes or learned stopping; not benchmark evaluation.

| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |
|---|---|---|---|---|---|---|---|---|---|---|
| seed_2/c906_booth_code33 | cap | 20 | - | - | 0 | 0 | 86,851 | 3.131 | 1.949 | 154.262 |
| seed_2/cvw_comparator16 | cap | 20 | - | - | 2 $signed | 0 | 64,850 | 2.542 | 2.732 | 108.555 |
| seed_2/ot_hamming_enc22 | solved | 7 | 7 | 7 | 0 | 0 | 31,692 | 1.059 | 2.107 | 64.089 |
| seed_2/uhd_float_to_fixed | cap | 20 | - | - | 0 | 0 | 65,359 | 2.638 | 0.788 | 87.002 |

**Totals:** 4/4 runs; status {'solved': 1, 'cap': 3, 'action_exhausted': 0, 'unresolved': 0, 'interrupted': 0, 'other': 0}; 67 candidates; 2 language rejections (pilot restriction, not functional failures) in 1 runs; 0 formal rejections in 0 runs; 248,752 tokens; model 413.9 s; Icarus 9.37 s; Yosys 7.58 s; truncated calls 0.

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
 "rows": 63,
 "labelled": 63,
 "censored": 0,
 "label_counts": {
  "0": 57,
  "1": 6
 },
 "censor_reasons": {},
 "terminal_counts": {
  "cap": 3,
  "success": 1
 },
 "disagreement_counts": {},
 "phase_counts": {
  "after_compile_failure/label=0": 23,
  "after_evaluated/label=0": 32,
  "after_evaluated/label=1": 6,
  "after_language_reject/label=0": 2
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
