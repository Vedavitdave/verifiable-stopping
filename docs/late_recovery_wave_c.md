# Late-recovery wave C (C1 prepared; C2 manifest for inspection only)

Status: C1 launch setup prepared for review. Not committed, not bundled, not submitted. No model call has been made.

## Purpose and what is already known (external training data only)
- **Prior runs:** of 51 external runs (43 tasks, 17 source families), 26 reached attempt 9. Of those, 25 capped at 20 and 1 halted on an unresolved gate at attempt 15. They cover 21 tasks in 7 families: cvw, ettus, jotego, thead, opentitan, serv and fixed_point.
- **No late successes:** none of the 26 had a first verified success at attempts 9–20. The latest first success in any run came at attempt 8.
- **Late attempts keep exploring:** in the 25 capped runs, all 12 attempts after attempt 8 are distinct new candidates, and about 40% are temperature-0.8 top-rung rewrites.
- **The 2 Nov repeats:** 8 new seed runs on 4 capped tasks solved 3 (at attempts 5, 7, 7). Five reached attempt 9; none recovered later.
- **Prob079 (VerilogEval, evaluation-only):**
  - Its prompt asks for only the combinational next-state and output logic of a one-hot Moore machine, and its reference is purely combinational `assign` logic. So its late successes are not explained by sequential logic.
  - Remaining possible explanations for why it is not reflected in training:
    - the verifier differs: VerilogEval success is a testbench pass; training success is Icarus pass plus formal equivalence;
    - the task distribution differs: benchmark-style FSM-table prompts vs external hardware modules.
  - Neither is tested here.

## Contract (unchanged from B7)
- Package v5, formal_gate/v4, checker formal_equivalence/v3, rtl_language/v1.
- Baseline ladder `baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1`, fixed 20 attempts with a hard cap of 20, temperature 0.
- qwen2.5-coder:7b with digest `dae161e2…4364`, 2048-token output limit, seed scheme v2.
- Packages are byte-identical to each task's collected seed-0 run (lock entries equal the collection_b2/b4/b6 locks).
- VerilogEval stays evaluation-only.

## C1 schedule (frozen)
The first new seed of each task:
- **Seed 1** (`late_recovery_c1_s1`; only seed 0 existed before): cvw_clmul, jt12_pg_detune, jt12_pg_inc, c906_plic_arb4, ot_hamming_dec22, serv_rf_if.
- **Seed 3** (`late_recovery_c1_s3`; seeds 0–2 existed before): cvw_comparator16, uhd_float_to_fixed, c906_booth_code33, ot_hamming_enc22.

A scan of every recorded trajectory confirms none of these seeds was used before. `task_specs/late_recovery_c_schedule.json` pins the schedule; `late_recovery_c.py schedule-check` enforces it locally and again on NSCC before submission and inside the job.

One job: preflight both sub-batches (no model call), then run 10 runs, each (task, seed) exactly once, then write both pilot_batch reports and the combined C1 report.

## What the C1 report counts
- **First verified success:** the first attempt with an Icarus PASS and a formal-gate accept on the same candidate.
- **Reached attempt 9:** the run evaluated a 9th candidate.
- **Late success:** the first verified success is at attempt 9–20.
- **Counts:** given at run, task and family level, with the exact denominator `late / runs reaching 9`.
- **Integrity:** the report also checks schedule completeness (no missing, extra or duplicate runs) and that every prior file under `results/` is unchanged (sha256 inventory taken before the preflight).

## C2 diversity gate (applied to C1 before any C2 setup)
- **Comparison:** each C1 run is compared with every earlier run of the same task over their shared attempts (1..min of the two lengths), using actual candidate files. Contents are normalised by removing comments and whitespace, and each file must match its recorded exact hash.
- **Comparable task:** shares ≥3 attempts with every earlier run.
- **Diverging task:** a comparable task with at least one differing shared attempt against every earlier run.
- **Pass:** the operational audit is clean, ≥5 tasks are comparable, and at least half of the comparable tasks diverge.
- **Fewer than 5 comparable tasks:** the gate is not evaluable; report it and stop for review.
- **Outcomes are never used.**

## Decision rules for the wave (C1 + C2)
- **Late successes from ≥2 distinct tasks, with a clean audit:** propose a larger collection for review.
- **Late successes from exactly 1 task:** audit, then at most one replication wave.
- **0 late successes:** record the exact number of runs (and tasks and families) that reached attempt 9, and end this repeat campaign as planned. Do not raise temperature, add seeds or relax targets.

## Time and cost (C1)
- **Estimated generation time:** 28.6–31.2 min (0.98–1.07M tokens projected from each task's prior runs, at the measured 569 tokens/s from stages A/B).
- **Expected total runtime:** about 32–34 min, adding Ollama start-up (22 s in stage B), two preflights (stage B: 12 s for 4 tasks), runs at 1.05 × model time (stage B: 435 s wall / 414 s model) and reports.
- **Stress case** (every run uses as many tokens as the largest run on record, 259k): about 81 min.
- **Requested walltime:** 03:00:00 on 1×A100, 16 CPUs, 110 GB, queue normal, project personal-dave0015.
- **Verified charge:** none. The SU rate per GPU-hour has not been checked, and earlier jobs' charges are not recorded locally. Check the NSCC portal before submission.
