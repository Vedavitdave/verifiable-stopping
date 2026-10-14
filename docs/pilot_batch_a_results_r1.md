# Pilot batch A, run pilot-a-r1: results

**Status, 2026-10-14: recorded from the local copy of the NSCC results.** Decision D-88.

- **What this was:** pipeline validation. It is not a GBT dataset and not an evaluation result.
- **Where it ran:** the batch ran from the NSCC checkout `~/verifiable-stopping-pilot-a/`.
- **Local copy:** `results/ace/pilot_batch_a/pilot-a-r1/` (logs: `results/ace/pilot_batch_a/_logs/`).
  - Everything there is kept exactly as written. The trajectories, labels, report and logs are unchanged.
  - The cause analysis is in a separate folder, `results/ace/pilot_batch_a/diagnostics/pilot-a-r1/`.
  - An inventory of all 1,133 batch files has a combined SHA-256 starting `c149579f`. It is identical before and after the analysis.

## Run conditions (from `preflight.json` and the job log)

| | |
|---|---|
| Job | PBS `25799002.pbs101`, 2026-10-14, 10:04:02–10:06:43 SGT (2 min 41 s). Seeds took 75, 30 and 25 s; all exited 0. |
| Code | Commit `3f0d2f74bfd38df1bb62c415b65db94b137c504b`. HEAD matched it, and 26 executed project files were tracked and unmodified. |
| Model | `qwen2.5-coder:7b`, Q4_K_M, digest `dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364`, matching the pin. |
| Tools | Python 3.11.15; Icarus 13.0 (stable); Yosys 0.69+ (conda, 9f09efcdb-dirty). |
| Preflight | Passed: lock, inputs, rebuild, reviews, versions. A full real-tool validation of all three packages on NSCC's tools also passed. |
| Policy | formal_gate/v1; baseline-v1 ladder with reset 2; give-up off; fixed 20; hard cap 20; temperature 0; `num_predict` 2048. |

## Outcomes

| Run | Outcome | Candidates | Success at | First Icarus pass | Tokens | Model s |
|---|---|---|---|---|---|---|
| seed_0 mux4to1 | solved | 1 | 1 | 1 | 473 | 11.8 |
| seed_1 mux4to1 | solved | 1 | 1 | 1 | 473 | 1.3 |
| seed_2 mux4to1 | solved | 1 | 1 | 1 | 473 | 1.5 |
| seed_0 gray2bin | action exhausted | 7 | – | – | 23,915 | 48.9 |
| seed_1 gray2bin | solved | 5 | 5 | 5 | 10,158 | 22.8 |
| seed_2 gray2bin | action exhausted | 3 | – | – | 8,340 | 17.2 |
| seed_0 bitscan | **unresolved** (gate halt) | 4 | – | 4 | 7,136 | 11.3 |
| seed_1 bitscan | **unresolved** (gate halt) | 2 | – | 2 | 2,538 | 3.8 |
| seed_2 bitscan | **unresolved** (gate halt) | 2 | – | 2 | 2,529 | 3.7 |

**Totals:**

- **Runs:** 9/9 recorded. 4 solved, 2 ended by action exhaustion, 3 unresolved, 0 at the cap, 0 interrupted.
- **Candidates:** 26.
- **Checks:** 0 formal rejections. Each Icarus pass was either proved equivalent or halted.
- **Cost:** 56,035 tokens; 122.5 s of model time; Icarus 2.5 s; Yosys 1.7 s. No truncated generations.
- **Report problems:** no missing runs, errors, configuration problems or identity problems.

**Per task:**

- **mux4to1:** proved equivalent at the first candidate in all three seeds. The three seeds produced the same 473-token generation, which is expected at temperature 0 because seeds share early candidates.
- **gray2bin:** 1 of 3 seeds solved, at candidate 5. Every failing compiled candidate got a real, replay-confirmed counterexample; the pinned test covers all 16 inputs, so no Icarus pass could slip through. Two candidates, both in seed 0, failed to compile: one redeclared `bin`, and one used an index out of range.
  - **Early action exhaustion:** seeds 0 and 2 ended by `top_action_exhausted_repeat` after 7 and 3 candidates, with 6 and 3 duplicate generations. Seed 2 stopped after only three evaluated candidates. This is relevant to the stopping study, because the ladder's own exhaustion rule, not the budget, ended these runs.
- **bitscan:** no proved success. See below.

## The three unresolved bitscan runs

The details come from `diagnostics/pilot-a-r1/unresolved_causes.json`, which was produced by `verilog_eval_demo/pilot_diagnostics.py`.

| Run | Candidate | Icarus (pinned test) | Yosys | Gate | Cause (positively identified) |
|---|---|---|---|---|---|
| seed_0 | iter 4, sha `82de1714…` | pass, 0/512 | `Can't resolve task name '\break'` (line 13) | halt_unresolved | `break` keyword at line 13 |
| seed_1 | iter 2, sha `daad4e11…` | pass, 0/512 | the same (line 11) | halt_unresolved | `break` at line 11 |
| seed_2 | iter 2, sha `8ebe2c7f…` | pass, 0/512 | the same (line 10) | halt_unresolved | `break` at line 10 |

**A second, earlier frontend failure.** In all three seeds, candidate 1 was the same file (sha `974b1a83…`): `assign out = in ? (1 << $clog2(in + 1)) : 0;`.

- Icarus failed it on the pinned test, and Yosys failed to elaborate it: `Failed to evaluate system function '\$clog2' with non-constant value`.
- The gate recorded `continue_fail`, the correct handling for a candidate Icarus rejects, but the run got no formal verdict for it.
- The diagnostics label this cause `candidate_frontend_unsupported:$clog2`. It means non-constant use of `$clog2`; constant use is ordinary.
- It is a second language-support gap. The contract proposal must decide it explicitly (see the proposal's §4).

**What the bitscan runs do not show.**

- Under Icarus semantics, the three `break` candidates look correct by inspection. The real-tool fixture tests check this exhaustively on the Mac: 2^16 inputs, expecting 0 differences.
- They were **not proved** equivalent, because the formal checker could not read them. They are therefore neither successes nor failures.
- They stay **censored** (`success_gate_unresolved`): 8 decision states, 0 labelled.

**Regression fixtures.** The four real candidates are copied byte for byte into `tests/fixtures/language_contract/pilot_a_r1/`. Each fixture's SHA-256 equals the `candidate_hash` recorded in the trajectories, and a test checks this against the batch.

## Dataset adapter (no fitting)

| | Count |
|---|---|
| Decision states | 22 |
| Labelled | 14, all gray2bin: 10 label 0 (the two exhausted runs) and 4 label 1 (seed 1, before its success) |
| Censored | 8, all bitscan, `success_gate_unresolved` |

mux4to1 contributes no decision states, because it was solved at the first candidate. The adapter reported disagreements `icarus_pass_formal_unconfirmed: 3` (the three bitscan halts) and 0 `icarus_pass_formal_counterexample`.

## What the pilot validated

- **The full chain ran on NSCC:**
  - commit and code pin;
  - model-digest pin;
  - tool-version pins;
  - package rebuild and real-tool re-validation;
  - the gated loop with external-task identity;
  - immutable run directories;
  - the report and adapter.
- **The gate behaved as specified:**
  - accept only with a proof;
  - continue on Icarus failures;
  - halt rather than guess when the proof could not be obtained.

## What it did not validate, and limitations

- **The formal-reject path was not exercised live:** there were 0 Icarus-pass/Yosys-counterexample cases, so the reject notice has not yet been seen by the model.
- **Small scale:** 9 runs on 3 small tasks, with seeds that share early candidates. That gives 14 labelled states from **one** task. It is unusable for any GBT comparison.
- **Prior exposure:** mux4to1 and gray2bin were used in earlier tuning and repair runs.
- **Bitscan:** it contributes no labelled data in r1, for a tool-compatibility reason, not a model or task reason.
- **Two language gaps found:** `break` (halting) and non-constant `$clog2` (silent loss of a formal verdict on a failing candidate).
- **Early stopping by the ladder:** action exhaustion ended 2 of 3 gray2bin runs after 7 and 3 candidates, well before the cap. Any later stopping comparison has to treat this exhaustion as part of the baseline policy.
