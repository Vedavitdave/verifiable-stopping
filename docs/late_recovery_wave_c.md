# Late-recovery wave C (C1 ran and was audited; C2 prepared)

Status: C1 ran as `late-recovery-c1-r1` (NSCC job 26428159, launch commit `2cfc364`) and passed an independent audit
(`verifiable-stopping/work/late_recovery_c1_review`). C2 launch setup is prepared for review: not committed, not bundled, not submitted.

## C1 outcome (audited)
- **Runs:** 10 of 10 reached attempt 9.
- **Late successes:** 3 runs in 3 distinct tasks and 3 families:
  - cvw_clmul at attempt 19, a temperature-0.8 rewrite at the top rung;
  - c906_plic_arb4 at attempt 14, an in-place repair at temperature 0;
  - ot_hamming_enc22 at attempt 18, a temperature-0.8 rewrite at the top rung.
- **Other runs:** 6 capped at 20. serv_rf_if was **censored**: an Icarus pass at attempt 13 failed the formal interface check (six 1-bit outputs declared 6 bits wide), giving `success_gate_unresolved`.
- **Truncated calls:** 7. cvw_clmul attempts 6–8 (code) and ot_hamming_dec22 attempts 5, 10, 13 and 20 (reasoning). Both tasks stay in C2 because the list is frozen; this is recorded as a limitation.
- **Diversity gate:** 10 comparable, 10 diverging: pass.
- **Measured cost:** 974,886 tokens; 1,828 s of model time (533 tokens/s); runs 1,889 s; job 33.0 min.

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

## C2 schedule (frozen; prepared after the C1 audit and gate)
The same ten tasks, packages, policy, success rule and 20-attempt cap, with the NEXT new seed of each:
- **Seed 2** (`late_recovery_c2_s2`) for the six C1 seed-1 tasks.
- **Seed 4** (`late_recovery_c2_s4`) for the four C1 seed-3 tasks.

The locks are identical to C1's task entries and inputs, and the input tars are byte-identical to C1's. `schedule-check --stage c2` accepts C1's recorded seeds and refuses any recorded C2 seed. The job runs from a fresh checkout `verifiable-stopping-late-recovery-c2`, made from the C1 checkout at `2cfc364`.

After C2, `late_recovery_c.py wave-report --c1-root … --c2-root … --out …` gives the single wave-level count and applies the frozen decision rule (`expand` / `replicate` / `end` / `no_decision`).

**Note for review:** C1 alone already meets the expansion rule (late successes from 3 distinct tasks), pending only a clean audit. C2 therefore cannot turn the decision into `end` or `replicate`; it can only add replication evidence, i.e. whether late successes recur on the same tasks with a new seed. Whether that evidence is worth the run is a decision to make before submission.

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

## Time and cost (C2, updated from C1's measured job)
- **Estimated generation time:** about 30.2 min, from 965k tokens (the mean of each task's runs, including C1) at C1's measured 533 tokens/s. If every task repeats its largest run (1.13M tokens), about 35.3 min.
- **Expected total runtime:** about 32.7–38.0 min (runs at 1.033 × model time plus 89 s of overhead, both measured in C1). C1 itself took 33.0 min against a projection of 32–34.
- **Stress case** (every run 260k tokens): about 85 min.
- **Requested walltime:** 03:00:00 on 1×A100, 16 CPUs, 110 GB, queue normal, project personal-dave0015.
- **Verified charge:** none. The SU rate has not been checked; check the NSCC portal (C1's PBS accounting record was not copied back).
