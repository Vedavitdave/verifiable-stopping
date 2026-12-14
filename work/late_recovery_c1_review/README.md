# Wave C, stage C1 audit (late-recovery-c1-r1, NSCC job 26428159): 9 Dec 2026

`verify.py` passed with **no issues**. It is read-only on results (all 4,616 C1 result and log files hashed before and after, unchanged) and uses the launch code at `2cfc364`. Nothing was refitted.

## What was checked
- **Pins:**
  - both preflights passed at launch commit `2cfc364` with a clean checkout (all 13 committed launch files are byte-identical to the reviewed files);
  - model digest `dae161e2…4364` on Ollama 0.33.1; NSCC Python 3.11.15, Icarus 13.0, Yosys 0.69+ (conda);
  - lock hashes match, the policy equals B7's, all 10 real-tool package validations passed;
  - run configs: seed, temperature 0, fixed 20, hard cap 20, formal_gate/v4.
- **Derived seeds:** 472 seed-provenance records (generation and reflection) recompute exactly from base seed 1 or 3. None equals the derived seed a prior seed of the same task would give.
- **Candidates:** all 184 candidate files match their recorded exact and normalised hashes.
- **Terminal records:**
  - task identities equal the lock;
  - each solved run ends at its first formal-gate accept (EQUIVALENT), with no earlier accept;
  - each cap has exactly 20 attempts;
  - serv_rf_if ends `success_gate_unresolved`.
- **Adapter rebuild:** both sub-batch adapter outputs and the run outcomes are identical to the saved reports and `adapter_dataset.json`. The C1 combined report and `c2_gate.json` are reproduced exactly; the gate was recomputed against the full local `results/ace`: 10 comparable, 10 diverging, pass.

## Outcomes
| Task (family) | Seed | End | First verified success | How |
|---|---|---|---|---|
| cvw_clmul (cvw) | 1 | pass | **19** | reason_then_generate, rung 2, T=0.8 |
| c906_plic_arb4 (thead) | 1 | pass | **14** | repair_in_place, rung 2, T=0 |
| ot_hamming_enc22 (opentitan) | 3 | pass | **18** | reason_then_generate, rung 2, T=0.8 |
| jt12_pg_detune, jt12_pg_inc (jotego) | 1 | cap 20 | – | |
| ot_hamming_dec22 (opentitan) | 1 | cap 20 | – | |
| cvw_comparator16 (cvw) | 3 | cap 20 | – | |
| uhd_float_to_fixed (ettus) | 3 | cap 20 | – | |
| c906_booth_code33 (thead) | 3 | cap 20 | – | |
| serv_rf_if (serv) | 1 | unresolved at 13 | – (censored) | |

- **Late successes:** 10 of 10 runs reached attempt 9, and 3 of them had a late success, in 3 distinct tasks from 3 families.
- **Adapter states:** 175 (162 labelled: 48 positive, 114 negative; 13 censored, all from serv_rf_if). 24 positive states are at attempt ≥9; before C1 there were none.

## Issues and observations for review
1. **serv_rf_if is censored; correct, and it shows a gap in the simulation check.** Attempt 13 passed Icarus (0 mismatches on 630 samples), but the formal gate halted with `interface_mismatch`: six 1-bit outputs (`o_csr`, `o_rs1`, `o_rs2`, `o_wdata0`, `o_wdata1`, `o_csr_pc`) were declared 6 bits wide. The testbench tolerated the width difference; the formal interface check did not. The run stays censored (`success_gate_unresolved`), as the contract specifies. 10 of its 13 attempts did not compile.
2. **Seven truncated calls (2048-token output limit):**
   - cvw_clmul attempts 6, 7, 8 (code outputs; all failed to compile);
   - ot_hamming_dec22 attempts 5, 10, 13, 20 (`l2_reasoning` calls).

   Both tasks now exceed the ≥3-truncation exclusion threshold, which was defined on runs *before* C1. Dropping them from C2 would be an outcome-dependent change to the frozen list, so C2 keeps them. Record this as a limitation.
3. **The expansion rule is already met by C1 alone,** pending this clean audit: verified late successes from 3 distinct tasks. C2 cannot change the direction of the decision (it can only add runs), unless a later audit fails. C2 is therefore replication evidence (are late successes repeatable on the same tasks with a new seed?), not a decision input. Worth deciding explicitly before submitting.
4. **How the late successes came:** two came from top-rung temperature-0.8 rewrites (the lottery mechanism also seen in Prob079) and one from an in-place repair at temperature 0. Three successes cannot establish the mechanism.
5. **No population rate is claimed.** These are 10 selected hard tasks.

## Cost (measured)
- **Tokens and model time:** 974,886 tokens (projected 0.98–1.07M); model time 1,828 s (533 tokens/s).
- **Wall time:** runs 1,889 s (1.033 × model time); other overhead 89 s; total job 33.0 min (projected 32–34).
- **Checking time:** Icarus 26 s, Yosys 21 s.
- **SU charge:** not verified.

Files: `verify.py`, `audit.json`, `adapter_rebuilt.json`, `input_inventory.json`.
