# GBT stopping model: data adapter and comparison arms

> **SUPERSEDED for the combinational pilot, 2026-10-12.** Yosys is now the final success gate and an Icarus pass alone does not end a run; implemented as described in `docs/formal_gate_proposal.md` §11. This document describes the earlier simulation-success contract (D-79), still supported by the adapter as `success_definition = simulation`.

**Status, 2026-10-12 (revised): adapter BUILT and tested on scripted trajectories under
the proposed simulation-success contract. Nothing collected, nothing fitted, pipeline NOT
frozen.** Gradient-boosted trees are the first model; neural models are deferred.
Collection plan: `docs/first_batch_plan.md`. Codex's first versions are kept in
`outputs/superseded_2026-10-12/`.

## 1. Proposed main-pipeline contract

- **Icarus simulation** against the task's pinned, sampled reference-versus-candidate
  testbench **defines success and ends the run**. This is the harness's own PASS.
- **GBT predicts** the chance of eventual *simulation-tested* success within the
  remaining budget, under the fixed continuation policy.
- **Yosys** is a separate correctness audit on supported designs. Its verdict never
  replaces the simulation label. Disagreements are kept and reported.
- **Exhaustive simulation** is not required for collection. It stays a checker-audit
  tool for tiny combinational modules.

## 2. What changed in the adapter, in plain terms

| | Before (formal defined success) | Now (simulation defines success) |
|---|---|---|
| Label 1 | a later candidate is formally EQUIVALENT | a later candidate **passes simulation** by the cap |
| Label 0 | cap or confirmed exhaustion, all later candidates formally decided | cap or confirmed exhaustion, all later candidates got a **definite simulation result** (a compile failure counts as definite) |
| Censored | interrupted; other stop rule; **checker disagreement**; later **formal** unknown | interrupted; other stop rule; later **simulation** unknown (timeout, no result) |
| Excluded | the state at the cap | unchanged |
| Disagreements | censored the whole run | **reported, never censoring**: `simulation_false_pass`, `simulation_fail_formal_equivalent`, `pass_formal_unconfirmed` |
| Formal in the labels | it *was* the label | only in a separately named column, `label_formal_audit`, never used for fitting |

`label_formal_audit` asks, of the same recorded run, whether a formally equivalent
candidate appears later:

- **1** if one does;
- **0** if the simulation label is 0 and every later compiled candidate got a formal
  counterexample;
- **None** otherwise.

It exists so a reader can see how often the two definitions differ. It is a sensitivity
check, not a second training target.

**One consequence to keep in view.** A candidate that passes the sampled test but is
wrong counts as a success, so a label of 1 can rest on a false pass. On supported
designs the formal audit measures how often that happens. On unsupported designs it is
unmeasured.

## 3. The three feature comparisons

| Comparison | Rows | Arms | Status |
|---|---|---|---|
| **Main** | all labelled rows | `history` vs `history_sim` | the comparison the dataset is built for |
| **Formal, exploratory** | only tasks flagged `formal_available_at_evaluation` | `history`, `history_sim`, `history_sim_formal`, all refitted on that same subset | reported only if the subset spans 3 or more projects |

- **history:** candidate index, remaining budget, rung, highest rung, distinct actions,
  no-improvement streak, compile failures, last compiled, duplicates routed, truncated
  generations, cumulative and last-step tokens, last edit size, minimum novelty,
  candidate length. The no-improvement streak is computed from the simulation mismatch
  fraction, so this arm is not entirely simulation-free.
- **simulation:** mismatch fraction on the sampled vectors, best so far, change since
  the last comparable one, share of outputs mismatching, first mismatching vector,
  simulation unknown. Because simulation is now also the label source, these features
  describe the very test that defines success. That is consistent with evaluation,
  where the testbench both gives feedback and decides success.
- **formal:** last check unknown; last candidate formally equivalent (non-zero only on a
  simulation-fail/formal-equivalent disagreement); share of output bits that differ at
  the Yosys witness.

**Which formal features vary across failed states.** Mostly none:

- **The verdict.** A compiled candidate that failed simulation is almost always a
  formal counterexample.
- **"Unknown".** It occurred 0 times in 10 audit checks.
- **"Equivalent".** It appears only on a disagreement.
- **The witness bit share.** It varies, but it comes from one arbitrary solver choice.

`variance_audit` reports this on real data before any fit.

**Evaluation-time availability.**

- **VerilogEval** has references, so formal could run on its combinational problems,
  but not on the sequential ones.
- **CVDP and ResBench** have not been checked.
- **Rule.** A task is flagged `formal_available_at_evaluation` only if its design class
  passes that test. The formal arm is never fitted on other rows.

## 4. Files and tests

- **`stopping_dataset.py`** (schema `stopping_dataset/v2`). The audit side file is
  optional: `None` means no audit. Yosys "out of scope" results are recorded as
  `NOT_SUPPORTED`, not unknown.
- **`gbt_stopping.py`**: `MAIN_ARMS`, `FORMAL_SUBSET_ARMS`, `labelled(..., formal_subset)`,
  `variance_audit`, and `evaluate`, which needs scikit-learn and is not installed.
- **Tests:** 28 (27 run, 1 skipped for scikit-learn). They cover early and late success;
  cap; confirmed and unconfirmed exhaustion; saturation stop; interrupted run; later
  simulation unknown; success after an unknown; each disagreement kind leaving the
  label unchanged; missing, unknown and out-of-scope formal; no audit file; leakage;
  weights; and refused inputs.

## 5. Not done

- No task packager, no `--problems-dir` option, no post-hoc formal runner.
- No collection, no scikit-learn install, no fit.
- No threshold, no replay of a learned rule, no calibration analysis.
