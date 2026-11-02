# Early-stop review and local inference cost — 2026-10-28

## What was examined

History-only GBT at the already-explored development cutoffs 0.05 and 0.1. These are failure reviews, not new threshold selection. At 0.01 there were no lost successful repairs in the saved development replay. Original labels, models, thresholds and histories remain unchanged; reserved benchmark problems were not read.

There are 11 threshold-specific failure records, but only two distinct tasks. The four repeated histories and overlapping cutoff cases are not independent failures.

## Findings supported by the records

- **Prob079_fsm3onehot:** all four losses at cutoff 0.05 are this one task. It stops after attempts 9/9/10/9; the recorded successes arrive at 18/18/19/18. At cutoff 0.1 it stops even earlier, after 7/8/9/8. This task supplies a state input and asks for only combinational next-state/output logic; it is NOT itself a clocked sequential implementation. Long unproductive stretches do not prove no later repair will work. Several reflections repeat generic advice to match the transition table. In reference 2, the final change corrects transition equations and the output bit expression; see the saved diff.
- **Prob131_mt2015_q4:** the remaining three losses at cutoff 0.1 occur on compile failures, and each next candidate passes. The stop-time feedback names undefined ModuleA/ModuleB. The written diagnosis recommends defining the missing modules. The successful candidate adds A/B definitions; the code diff is saved. This is concrete evidence of a recoverable compiler error in these histories. It does not establish that the GBT causally reacts to that error alone.
- The current numeric GBT does not read the diagnosis or source semantics directly. **Hypothesis:** a signal identifying a specific actionable repair could help distinguish some recoverable failures from dead ends. These two development tasks do not establish that a text encoder or a particular architecture improves stopping.
- Neither case is an explicit user clarification request. Do not turn diagnosis text, high self-reported confidence, or repeated wording into a reliable giving-up label without annotation and validation.

## Local running cost

Measured three complete passes over all 971 failed decision states (2,913 observations per model), on this Mac CPU in the existing environment. Both models reproduce every previously saved probability.

- History-only input preparation plus prediction: median **2.55 ms**, 95th percentile **19.69 ms**, maximum **98.12 ms**.
- History-plus-tests input preparation plus prediction: median **2.53 ms**, 95th percentile **19.63 ms**, maximum **97.66 ms**.

The preparation includes reading/hashing the current candidate and rebuilding features using cached prefix code. It includes code-similarity calculations. Each per-model total counts that preparation once. Model load and whole-trajectory JSON reads are reported separately in timing_summary.json. Library imports/process startup are excluded; the process and file cache were warm. Order, timer overhead and local machine load are not controlled benchmarking factors.

Historical NSCC generation/reflection latency is included only as context in the JSON. Different machine, historical timing and incomplete live harness accounting mean this is not a controlled speedup or wall-clock savings result. Measure on NSCC in the live integration before making an end-to-end cost claim. No inference cost was converted into model tokens.

## Practical next step

Keep the conservative point as an unvalidated candidate while awaiting Yan Rui's checker/label direction. Do not add a task-specific exception for these two examples. Define a task-balanced annotation scheme for specific versus generic diagnoses and clarification requests; then compare a text-informed predictor against the fixed numeric baseline using appropriate held-out groups. Continue independent task collection separately.

Files: early_stop_cases.json and 11 before-success diffs; timing_summary.json and timing_samples.json; original_input_hashes.json; experiment.py; validation.json.
