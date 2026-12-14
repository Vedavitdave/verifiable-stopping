# C2 launch review: isolated checkout `URECA/vs-launch-late-recovery-c2` (9 Dec 2026)

Branch `late-recovery-c2-launch` at base `2cfc364663880d835d832057442e280c18c16531` (the C1 launch commit that ran).
**Nothing is committed.** No bundle, model call, submission, push or refit exists. This file and `LAUNCH_SHA256SUMS` are review notes, not part of the launch commit.

## Exact C2 settings
| Setting | Value |
|---|---|
| Batch ID | `late-recovery-c2-r1` (one PBS job, two sub-batches) |
| Seed 2 (`late_recovery_c2_s2`) | cvw_clmul, jt12_pg_detune, jt12_pg_inc, c906_plic_arb4, ot_hamming_dec22, serv_rf_if (C1 used seed 1) |
| Seed 4 (`late_recovery_c2_s4`) | cvw_comparator16, uhd_float_to_fixed, c906_booth_code33, ot_hamming_enc22 (C1 used seed 3) |
| Unchanged from C1 | model qwen2.5-coder:7b `dae161e2…4364`; policy `baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1` (fixed 20, hard cap 20, T=0, 2048 tokens); packages `v5_late_recovery_c`; success rule Icarus PASS + formal-gate accept; formal_gate/v4, formal_equivalence/v3, rtl_language/v1 |
| Locks | task entries and inputs identical to the C1 locks; input tars byte-identical to C1's (`4cc52ac4…`, `3f4b03d7…`) |
| PBS | 1×A100, 16 CPUs, 110 GB, `personal-dave0015`, queue normal, walltime 03:00:00 |
| NSCC checkout | fresh `~/verifiable-stopping-late-recovery-c2` from `~/verifiable-stopping-late-recovery-c1` (read only) at `2cfc364` |

## Files for the ONE launch commit (nothing under results/ or external_sources/)
- **Modified:**
  - `verilog_eval_demo/pilot_batch.py`: +2 BatchConfigs.
  - `verilog_eval_demo/late_recovery_c.py`: stage-aware `schedule-check --stage c2`, registered C2 sub-batches, `wave-report`.
  - `task_specs/late_recovery_c_schedule.json`: C2 status text only; seeds unchanged.
  - `task_specs/description_reviews.json`: +10 reuse records.
  - `tests/test_late_recovery_c1.py`: two assertions updated now that C2 is registered.
  - `docs/late_recovery_wave_c.md`.
- **New:**
  - `task_specs/late_recovery_c2_s2.lock.json`, `task_specs/late_recovery_c2_s4.lock.json`
  - `tests/test_late_recovery_c2.py`
  - `nscc/run_late_recovery_c2.pbs`
  - `deploy/late_recovery_c2/{RUN_NSCC.sh.template, UPLOAD_AND_RUN.sh, make_transfer.sh, rehearse_real_tools.py}`

## Tests run here (Linux VM, Python 3.10, no Icarus/Yosys/Ollama)
- **`test_late_recovery_c2`: 9/9 pass.**
  - **Configs and schedule:** same tasks and packages as C1, with the next seed; locks identical to C1; reviews bind; the stage-aware schedule check behaves as intended.
  - **Runner and deploy:** the runner differs from C1's only in stage names, seeds and `--stage c2`; one claimed qsub from the C1 checkout at `2cfc364`.
  - **Scripted C1-then-C2 rehearsal** through the real loop with the combined wave report:
    - 20 runs, 15 reaching attempt 9, late 6/15;
    - tasks late in both stages are identified;
    - decision `expand`;
    - prior results are protected;
    - a mis-seeded run gives `no_decision`.
  - **Decision rule:** every branch (`end` with its denominator and the censored run listed, `replicate`, `expand`, `no_decision`).
- **`test_late_recovery_c1`: 12/12 pass.** This caught a bug in my first C2 edit to `check_schedule` (a loop variable shadowed the new `stage` argument). It is fixed, and C1's own run was unaffected.
- **Full suite from the repository root:** 825 tests (816 + 9), with the same 1 failure and 3 errors as at baseline (they need other batches' source files).
- **Against the real local results** (`verifiable-stopping/results/ace`, including C1): recorded seeds are 0 and 1, or 0–3 for the four repeated tasks. `schedule-check --stage c2` passes, and the C1 check now refuses, as intended.

## Still to run on the Mac (real Icarus and Yosys; no model, no Ollama)
```bash
cd ~/Documents/URECA/vs-launch-late-recovery-c2
~/Documents/URECA/verifiable-stopping/.venv-gbt/bin/python -m unittest verilog_eval_demo.tests.test_late_recovery_c2 verilog_eval_demo.tests.test_late_recovery_c1 -v
~/Documents/URECA/verifiable-stopping/.venv-gbt/bin/python deploy/late_recovery_c2/rehearse_real_tools.py ~/Documents/URECA/late-recovery-c2-rehearsal
```

## Launch commands, ONLY after review approves commit and submission
```bash
cd ~/Documents/URECA/vs-launch-late-recovery-c2
git add verilog_eval_demo/pilot_batch.py verilog_eval_demo/late_recovery_c.py \
  verilog_eval_demo/task_specs/late_recovery_c_schedule.json verilog_eval_demo/task_specs/late_recovery_c2_s2.lock.json \
  verilog_eval_demo/task_specs/late_recovery_c2_s4.lock.json verilog_eval_demo/task_specs/description_reviews.json \
  verilog_eval_demo/tests/test_late_recovery_c1.py verilog_eval_demo/tests/test_late_recovery_c2.py \
  nscc/run_late_recovery_c2.pbs deploy/late_recovery_c2 docs/late_recovery_wave_c.md
git commit -m "feat: prepare wave-C stage C2 late-recovery collection (next new seed per task)"
bash deploy/late_recovery_c2/make_transfer.sh "$PWD" ~/Documents/URECA/late-recovery-c2-transfer
bash ~/Documents/URECA/late-recovery-c2-transfer/UPLOAD_AND_RUN.sh      # launch only when approved
```
`make_transfer.sh` refuses unless the branch is exactly one commit on `2cfc364` with no results or external_sources files, and both tars match their locks. On NSCC, `RUN_NSCC.sh` does the following:
- prepares the checkout from the C1 checkout (which must be at `2cfc364` and clean in tracked files);
- unbundles both tars against their locks and runs `schedule-check --stage c2`;
- makes an atomic submission claim, then runs one qsub.

## After C2 (local, no model)
```bash
python3 verilog_eval_demo/late_recovery_c.py wave-report \
  --c1-root ~/Documents/URECA/verifiable-stopping/results/ace/late_recovery_c1/late-recovery-c1-r1 \
  --c2-root ~/Documents/URECA/verifiable-stopping/results/ace/late_recovery_c2/late-recovery-c2-r1 \
  --out ~/Documents/URECA/verifiable-stopping/results/ace/late_recovery_c2/late-recovery-c2-r1/wave_report
```

## Time and cost (updated from C1's measured job)
- **Estimated generation time:** about 30.2 min (965k tokens at 533 tokens/s). If every task repeats its largest run, about 35.3 min.
- **Expected total runtime:** about 32.7–38.0 min. C1 took 33.0 min.
- **Stress case** (every run 260k tokens): about 85 min.
- **Requested walltime:** 3 h.
- **Verified charge:** none.
