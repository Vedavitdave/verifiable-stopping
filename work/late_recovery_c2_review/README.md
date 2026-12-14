# Wave C, stage C2 audit (late-recovery-c2-r1, NSCC job 26440784) and combined C1+C2 count: 9 Dec 2026

`verify.py` (adapted from the C1 audit) passed with **no issues**. It is read-only on results and uses the reviewed C2 launch code at `c6678f8`. Nothing was refitted.

## Checks
- **Pins:**
  - `c6678f8` carries exactly the reviewed launch files (`LAUNCH_SHA256SUMS`);
  - both preflights passed at `c6678f8` with a clean checkout;
  - model digest `dae161e2…4364` on Ollama 0.33.1; NSCC Python 3.11, Icarus 13.0, Yosys 0.69;
  - lock and bundle hashes match, and the C2 locks are identical to C1's task entries;
  - policy equals B7's; all 10 real-tool package validations passed; run configs are T=0, fixed 20, hard cap 20, formal_gate/v4.
- **Seed schedule:** each task has one C2 run, at seed 2 or 4 (the C1 seed + 1). Across all local results outside C2, every task's recorded seeds are exactly its prior seeds plus its C1 seed, and no C2 seed was used before.
- **Derived seeds:** 324 seed-provenance records recompute exactly (generation, reflection, and the final failed generation of the action-exhausted run). None equals what a prior or C1 seed would derive.
- **Candidates:** all 123 candidate files match their recorded exact and normalised hashes.
- **Terminal records:** each solve ends at its first formal accept; each cap has exactly 20 attempts. ot_hamming_dec22 ended `top_action_exhausted_repeat` after 5 attempts: the top rung's diversity retry regenerated a candidate it had already seen, which is part of the existing policy. The builder labels it 0 as a genuine failure, not censored. No C2 run was censored.
- **Adapter rebuild:** both sub-batch adapter outputs equal the saved ones (114 states, all labelled: 33 positive, 81 negative). The C2 report and the saved `wave_report.json` (runs, counts, tasks, families, decision, per-task view) reproduce.
- **Prior results:** the NSCC inventory before C2 is unchanged (2,604 files). Every C1 file still matches the C1 audit inventory. 8,499 watched files did not change during this audit.

## C2 outcomes
| Task | Seed | End | First verified success |
|---|---|---|---|
| jt12_pg_inc | 2 | pass | **9** (repair_in_place, T=0) |
| ot_hamming_enc22 | 4 | pass | **14** (reason_then_generate, T=0.8) |
| cvw_clmul | 2 | pass | 7 |
| uhd_float_to_fixed | 4 | pass | 4 |
| c906_booth_code33 | 4 | pass | 4 (first success in 5 runs of this task) |
| jt12_pg_detune, c906_plic_arb4, serv_rf_if, cvw_comparator16 | 2/2/2/4 | cap 20 | – |
| ot_hamming_dec22 | 2 | action exhausted at 5 | – |

**Truncated calls:** 2, both `l2_reasoning` calls: serv_rf_if at attempt 10, and ot_hamming_dec22 in the failed final generation.

## Combined C1+C2 count (recomputed independently from the trajectories with the training success rule)
- 20 runs; **16 reached attempt 9**; **5 first verified successes at attempts 9–20**, across **4 tasks and 4 families**:
  - c906_plic_arb4 seed 1 at attempt 14;
  - cvw_clmul seed 1 at 19;
  - jt12_pg_inc seed 2 at 9;
  - ot_hamming_enc22 seed 3 at 18 and seed 4 at 14.
- This matches Codex's `wave_report.json`. The frozen wave decision is `expand`, i.e. propose a larger collection for review.

## Points for review
1. **Late positive *decisions* (state ≥ 9, label 1) come from only 3 tasks.** C1 has 24: cvw_clmul 10, ot_hamming_enc22 9, c906_plic_arb4 5. C2 adds 5 (ot_hamming_enc22 seed 4). jt12_pg_inc's success *at* attempt 9 is a late success, but its positive decisions are at states 1–8. ot_hamming_enc22 supplies 14 of the 29.
2. **Late successes did not replicate per task.** Of C1's three late tasks, only ot_hamming_enc22 was late again in C2. cvw_clmul solved early (7), and c906_plic_arb4 capped. One task (jt12_pg_inc) was newly late. The runs look like draws from a per-task chance, not fixed task properties.
3. **Some "hard" tasks now solve early:** c906_booth_code33 at 4 after 4 caps; uhd_float_to_fixed at 4.
4. **New terminal type:** action exhaustion (ot_hamming_dec22, 5 attempts) ends a run before the cap. This is existing policy, and the run is labelled 0.
5. **No population rate is claimed.** These are selected hard tasks with correlated seeds.

Files: `verify.py`, `audit.json`, `adapter_rebuilt.json`, `input_inventory.json`, `SHA256SUMS`.
