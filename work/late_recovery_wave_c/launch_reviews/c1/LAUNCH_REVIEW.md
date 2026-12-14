# C1 launch review: isolated checkout `URECA/vs-launch-late-recovery-c1` (8 Dec 2026)

Branch `late-recovery-c1-launch` at base `49caac0ce9e8e630dffeac38a46dce09765360f2` (the stage-B launch commit).
**Nothing is committed.** No bundle, model call, submission or push exists. This file and `LAUNCH_SHA256SUMS` are review notes, not part of the launch commit.

## Exact C1 settings
| Setting | Value |
|---|---|
| Batch ID | `late-recovery-c1-r1` (one PBS job, two sub-batches) |
| Seed 1 (`late_recovery_c1_s1`) | cvw_clmul, jt12_pg_detune, jt12_pg_inc, c906_plic_arb4, ot_hamming_dec22, serv_rf_if (only seed 0 before) |
| Seed 3 (`late_recovery_c1_s3`) | cvw_comparator16, uhd_float_to_fixed, c906_booth_code33, ot_hamming_enc22 (seeds 0–2 before) |
| Policy | `baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1`, identical to B7; fixed 20, hard cap 20, temperature 0, num_predict 2048 |
| Contract | package v5, formal_gate/v4, checker formal_equivalence/v3 (`replay_timeout_s` 10), rtl_language/v1 |
| Packages | `external_sources/task_packages/v5_late_recovery_c` (gitignored). Every lock entry equals the task's collection_b2/b4/b6 lock entry (manifest, files, prompt, vectors) |
| Model | qwen2.5-coder:7b, digest `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364` |
| Inputs tars | s1 `4cc52ac4…4828` (36 files); s3 `3f4b03d7…c7cc` (24 files) |
| PBS | 1×A100, 16 CPUs, 110 GB, `personal-dave0015`, queue normal, walltime 03:00:00 |
| NSCC checkout | fresh `~/verifiable-stopping-late-recovery-c1` from `~/verifiable-stopping-late-recovery-b` (read only) |

## Files for the ONE launch commit (nothing under results/ or external_sources/)
- **Modified:**
  - `verilog_eval_demo/pilot_batch.py`: +17 lines, two BatchConfigs; nothing else changed.
  - `verilog_eval_demo/task_specs/description_reviews.json`: +10 review records (reuse of identical prompts; AI technical review, not human certification).
- **New:**
  - `verilog_eval_demo/late_recovery_c.py`
  - `task_specs/late_recovery_c_schedule.json`
  - `task_specs/late_recovery_c1_s1.lock.json`, `task_specs/late_recovery_c1_s3.lock.json`
  - `tests/test_late_recovery_c1.py`
  - `nscc/run_late_recovery_c1.pbs`
  - `deploy/late_recovery_c1/{RUN_NSCC.sh.template, UPLOAD_AND_RUN.sh, make_transfer.sh, rehearse_real_tools.py}`
  - `docs/late_recovery_wave_c.md`

## Tests run here (Linux VM, Python 3.10, no Icarus/Yosys/Ollama)
- **`test_late_recovery_c1`: 12/12 pass**
  - **Schedule:** the first new seed per task; each (task, seed) is scheduled once; prior or conflicting seeds are refused; policy and contract equal B7; no C2 batch is registered; derived seeds differ across seeds.
  - **Runner and deploy:**
    - both preflights come before any run; the runner itself never calls qsub;
    - the environment block is identical to stage B's PBS;
    - RUN_NSCC has one claimed qsub, after the schedule check.
  - **Locks:** equal to the committed locks, the bundles and the original collection lock entries; reviews bind to the exact prompts.
  - **Scripted 10-run rehearsal through the real loop** (fake model, fake Icarus/Yosys):
    - solves at attempts 1, 3, 8, 9, 11, 12 and 20, plus 3 caps;
    - the combined report gives late 4/7, with late successes in 3 families;
    - edge cases are exact: attempt 8 counts as early, 9 and 20 as late;
    - a repeated run is refused, a missing run is reported, an unscheduled run is flagged, and an edited prior result is flagged.
  - **C2 gate:** real candidate files; comment-only differences are not divergence; a too-short run is not comparable; a hash mismatch is refused; the gate is not evaluable when fewer than 5 tasks are comparable.
- **Full suite from the repository root:** 816 tests, 182 skipped, 1 failure and 3 errors. The baseline at `49caac0` with the same inputs gives 804 tests and **the identical 1 failure and 3 errors**. They need other batches' source files that this checkout doesn't carry (`test_source_port_map`, and `test_module_rename` on a v5 package's `module_rename` record). No regression.

## Still to run on the Mac (real Icarus and Yosys; no model, no Ollama)
```bash
cd ~/Documents/URECA/vs-launch-late-recovery-c1
~/Documents/URECA/verifiable-stopping/.venv-gbt/bin/python -m unittest verilog_eval_demo.tests.test_late_recovery_c1 -v
~/Documents/URECA/verifiable-stopping/.venv-gbt/bin/python deploy/late_recovery_c1/rehearse_real_tools.py ~/Documents/URECA/late-recovery-c1-rehearsal
```
The second command runs every non-NSCC preflight step for both sub-batches: the schedule, locked inputs, a rebuild from the specs, reviews, the language probe, and the full real-tool package validation (scripted candidates through the real loop with Icarus and Yosys). It also records the expected Mac-only differences (Python 3.14 vs 3.11, no Ollama) instead of hiding them.

## Launch commands, ONLY after review approves commit and submission
```bash
cd ~/Documents/URECA/vs-launch-late-recovery-c1
git add verilog_eval_demo/pilot_batch.py verilog_eval_demo/late_recovery_c.py \
  verilog_eval_demo/task_specs/late_recovery_c_schedule.json verilog_eval_demo/task_specs/late_recovery_c1_s1.lock.json \
  verilog_eval_demo/task_specs/late_recovery_c1_s3.lock.json verilog_eval_demo/task_specs/description_reviews.json \
  verilog_eval_demo/tests/test_late_recovery_c1.py nscc/run_late_recovery_c1.pbs deploy/late_recovery_c1 docs/late_recovery_wave_c.md
git commit -m "feat: prepare wave-C stage C1 late-recovery collection (first new seed per task)"
bash deploy/late_recovery_c1/make_transfer.sh "$PWD" ~/Documents/URECA/late-recovery-c1-transfer
# review ~/Documents/URECA/late-recovery-c1-transfer/{README.txt,SHA256SUMS}, then, to launch:
bash ~/Documents/URECA/late-recovery-c1-transfer/UPLOAD_AND_RUN.sh
```
`make_transfer.sh` refuses unless the branch is exactly one commit on `49caac0` with no results or external_sources files, and both tars match their locks. On NSCC, `RUN_NSCC.sh` does the following:
- verifies the checksums;
- builds the fresh checkout from the stage-B checkout and checks it is at the expected commit and clean;
- unbundles both tars against their locks and reruns the schedule check;
- makes an atomic submission claim, then runs one qsub.

## Time and cost
- **Estimated generation:** 28.6–31.2 min (0.98–1.07M tokens at the measured 569 tokens/s).
- **Expected total:** about 32–34 min, from stage-B overheads.
- **Stress case** (every run as large as the largest run on record): about 81 min.
- **Requested walltime:** 3 h.
- **Verified charge:** none (the SU rate has not been checked).

## After C1 (not part of this launch)
- Copy the results back and inspect `c1_report/`.
- Run the diversity gate with the FULL local results:
  `python3 verilog_eval_demo/late_recovery_c.py gate --root <c1 stage root> --report <c1 stage root>/c1_report/report.json --prior-root ~/Documents/URECA/verifiable-stopping/results/ace`
- C2 manifest for inspection: `verifiable-stopping/work/late_recovery_wave_c/C2_MANIFEST_for_inspection.json`.
