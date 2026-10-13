# Formal success gate in the ACE loop — proposal for review

**Status, 2026-10-13: IMPLEMENTED (§11 is what was built) and tested with real tools on the Mac; not yet run with a live model or on NSCC; no collection.** Mac evidence (user-reported, run by Codex with real Yosys 0.69 / Icarus 13.0): 18/18 formal-gate tests passed, none skipped, including the real-tool gate test; 39/39 package tests passed with no skips; all three v2 package validations passed; full suite 505 tests, no failures, one skip (scikit-learn absent). Sections 1-10 are the reviewed proposal; where §11 differs, §11 is authoritative. This replaces
the simulation-defined contract (D-79) for the first supported combinational pilot only.
Sequential-design strategy stays open.

## 1. Pilot contract (as clarified)

- Icarus (pinned sampled testbench) gives the agent its repair feedback and supplies
  the model's measurements.
- **Yosys equivalence is the final success gate.** An Icarus pass alone never ends a
  run.
- **Success = Icarus PASS and Yosys EQUIVALENT** on the same candidate.

## 2. Where it fits in the loop (inspected: `run_ace_loop.run_problem`)

The loop runs: generate → `compile_and_simulate` → `metric_from_verify` →
`coord.observe_evaluation` → reflect if not passed → stop if `verify["passed"]`.

- **One hook.** A gate result fits between `compile_and_simulate` and
  `metric_from_verify`.
- **Default path untouched.** It would be a new optional argument,
  `success_gate=None`. With `None`, no gate code runs and no new record field is
  written, so VerilogEval records stay byte-identical.
- **The gate itself.** A thin wrapper around the unchanged
  `formal_equivalence.check_equivalence`. It copies the pinned reference with its
  module renamed to `TopModule`, so both sides share a top name, and checks at the
  task's pinned parameters.

## 3. Exact handling, per candidate

| Icarus | Yosys | Loop action | Recorded as |
|---|---|---|---|
| compile failure | not run | continue (ordinary failure) | `gate: not_run_compile_failure` |
| FAIL | COUNTEREXAMPLE | continue (ordinary failure) | `gate: counterexample` (audit) |
| FAIL | UNKNOWN / unsupported | continue (Icarus already says not a success) | `gate: unknown` (audit only; does not affect the label) |
| **FAIL** | **EQUIVALENT** | **halt the run: `checker_disagreement`** | flagged for investigation; never accepted as success, never a failure |
| PASS | EQUIVALENT | **stop: success** (`verifier_pass`) | `gate: accept` |
| **PASS** | **COUNTEREXAMPLE** (replay-confirmed) | **continue repairing** | `gate: formal_reject`; feedback per §4 |
| **PASS** | timeout, tool error, replay mismatch, vacuity guard | **halt: `success_gate_unresolved`** | unresolved evidence: neither success nor failure |
| **PASS** | unsupported (`scope_violation`) | **halt: `success_gate_unresolved`**; the task should have been refused by preflight | unresolved |
| PASS | interface or parameter mismatch | **halt: `success_gate_unresolved`** and flag, because Icarus accepted ports that formal rejects (a harness or packaging fault) | unresolved + investigate |

**Why halt rather than continue on an unresolved gate.** Continuing would tell the agent
a candidate that may well be correct is wrong, and the rest of the run would then
answer a question nobody asked.

**Why halt on Icarus FAIL + Yosys EQUIVALENT.** A formally correct design failing the
testbench points to a testbench or packaging defect, such as X-handling or the port
wiring. Feedback after that point cannot be trusted.

**Preflight per task.** Before any model call:
- Icarus: the reference against itself passes;
- Yosys: the reference against itself gives `EQUIVALENT`.

Otherwise the task is refused for the gated pilot.

## 4. Feedback after Icarus PASS + Yosys COUNTEREXAMPLE — a repair-policy decision

The agent has just seen `Mismatches: 0 in 512 samples`. Without an explanation, it
cannot know why it is asked to continue.

| Option | What the agent sees | For | Against |
|---|---|---|---|
| **A. Fixed notice (recommended for v1)** | the Icarus summary plus one fixed line: "Sampled simulation passed, but a formal equivalence check found an input where the design's outputs differ from the specification. The sampled tests do not cover that input." No values | no reference-derived values enter a prompt; same text every time; cheapest | little to act on; expect more cycling, which is itself measurable |
| B. Counterexample values | the witness inputs and the expected and actual outputs | most actionable; the r1-r3 pilots used this style | reference-derived values reach the prompt; repair becomes "match this example", unlike evaluation |
| C. Add the witness to the test | rerun Icarus with the witness appended as a vector; the agent sees ordinary `Hint:` lines ("1 mismatch in 513 samples") | same feedback grammar as everywhere else; no raw values | the test changes during a run, so mismatch fractions stop being comparable (sample totals differ) and the success definition drifts within a run |

The choice changes the repair policy, so it must be fixed before collection and
recorded in the run config.

**Bookkeeping for the formal-reject case (any option):**
- The candidate is handed to the coordinator as **not passed**: `ctx.passed` is false
  and reflection runs.
- Its metric is FUNCTIONAL with mismatch fraction 0.0 over the Icarus sample total, so
  later candidates compare against it normally and no new tier is needed.
- Its failure signature becomes `formal_reject`. This needs one guarded branch in
  `ace/context.failure_signature`, active only when the gate field is present.

## 5. Label and adapter changes (`stopping_dataset` v3)

- **Success.** The terminal is `verifier_pass` *with* a gate decision of `accept`.
- **Label 1.** A gated success occurs later, by the cap.
- **Label 0.** The run ended at the cap or by confirmed action exhaustion, and every
  later compiled candidate got a definite Icarus result.
  - A formally rejected Icarus pass is an ordinary failed state.
  - A formal unknown on an Icarus *failure* does not matter: it cannot have been a
    success.
- **Censored:**
  - interrupted runs;
  - runs ended by other stop rules;
  - later Icarus unknowns (a sim timeout);
  - **runs halted by `success_gate_unresolved` or `checker_disagreement`.** Every state
    in them is censored with the halt reason, and these runs are counted and listed
    separately.
- **Excluded.** The state at the cap, as before.
- **Sensitivity column `label_simulation_only`.** It records whether an Icarus pass
  appears later. It shows how many labels the formal gate flips. It is never used for
  fitting.
- **Gate fields come from the trajectory itself.** The side file stays optional, for
  auditing ungated runs.
- **The D-79 simulation-success path is kept** behind
  `contract.success_definition = "simulation"`, with its tests, in case the contract
  changes back.

## 6. Feature arms

| Arm | Change |
|---|---|
| history | unchanged |
| history + simulation | unchanged. A formally rejected pass shows mismatch fraction 0.0, so a flag `sim_pass_last` is added to tell it apart from a near-miss |
| + formal (exploratory) | `formal_reject_after_sim_pass_last`, `formal_rejects_so_far`, `formal_unknown_last`, witness bit share |

**Evaluation-time availability of the formal arm.** These features fire only under a
formal gate. VerilogEval's official success is the testbench alone, so at evaluation
they would always be 0 unless the evaluation also used a formal gate on its
combinational problems. That is a decision, not a fact.

## 7. A mismatch to resolve: training target versus evaluation success

The pilot trains on "Icarus pass **and** Yosys equivalent". VerilogEval scores
"testbench pass". The predictor would therefore estimate a stricter event than the one
evaluation counts. Two ways out:

- **Evaluate the same way.** Add a formal gate on VerilogEval's combinational problems,
  using their references. Sequential problems remain testbench-only.
- **Measure the gap.** Report `label_simulation_only` alongside, and check on held-out
  data how much the two targets differ.

Not decided.

## 8. Loop changes

1. **`run_problem(..., success_gate=None)`.** When set:
   - call the gate on every compiled candidate, which costs about 0.05 s per check in
     the audit and is needed to detect the FAIL + EQUIVALENT case;
   - adjudicate per §3;
   - replace the verify dict and bounded feedback for a formal reject per §4;
   - write the gate fields;
   - use the new terminal reasons.
2. **CLI:** `--success-gate formal` and `--problems-dir`. Defaults unchanged.
3. **Gate preflight** per task (§3).
4. **Schema.** New optional iteration fields `sim_pass`, `formal_gate`,
   `gate_decision`, and terminal field `success_gate`. **Decision:**
   - either keep `VERSION = 3` and add a separate `gate_schema` tag, so ungated
     VerilogEval records stay byte-identical;
   - or bump to v4 for all runs.
   Recommended: the first.
5. **`ace/context.failure_signature`:** one branch, active only when the gate field is
   present (§4).
6. **Run config** records the gate settings, the feedback option, and the vector-set
   and testbench hashes.

## 9. Tests (scripted model, scripted checkers, no tools)

**Loop** (in the style of `test_ace_loop` / `test_longrun_end_to_end`):
- **Default path:** with no gate, the scripted records are identical, field by field, to
  the current output, and contain no gate fields.
- **Formal reject:** PASS + COUNTEREXAMPLE continues. The next prompt carries the
  chosen notice, `ctx.passed` is false, reflection runs, and the metric is FUNCTIONAL
  0.0.
- **Gated success:** PASS + EQUIVALENT ends with `verifier_pass` and `accept`.
- **Unresolved:** PASS + each kind of unresolved result ends with
  `success_gate_unresolved`. FAIL + EQUIVALENT ends with `checker_disagreement`.
- **Ordinary failure:** FAIL + COUNTEREXAMPLE or unknown continues normally. A compile
  failure never calls the gate.
- **Budget:** the hard cap counts formally rejected candidates.
- **Preflight:** a refused task makes no model call.
- **Schema:** gated records satisfy the extended contract.

**Adapter:**
- labels for each terminal;
- formal-reject states labelled as failures with `sim_pass_last = 1`;
- halted runs censored and listed;
- `label_simulation_only` differs exactly where a formal reject happened;
- the leakage test is kept;
- the v2 simulation-success tests are kept.

## 10. Decisions needed before implementing

1. Feedback after a formal reject: A, B or C (§4).
2. Run the gate on every compiled candidate (recommended) or only on Icarus passes.
3. Halt on FAIL + EQUIVALENT (recommended), or continue with a flag.
4. Schema: a separate gate tag (recommended) or a v4 bump.
5. Training target versus evaluation success definition (§7).

## 11. Implemented (2026-10-12)

**Approved choices:** fixed notice (A); Yosys on every compiled candidate; halt on unresolved
Icarus passes and on checker disagreements; default path unchanged; a versioned gate record
contract; pilot success = Icarus PASS and Yosys EQUIVALENT on the same candidate.

### Code
| File | Change |
|---|---|
| `verilog_eval_demo/formal_gate.py` (new) | Adjudication table, fixed notice, `FormalGate` (wraps the unchanged `check_equivalence`; renames the reference `RefModule` → `TopModule`), per-task settings `<id>_gate.json`, preflight |
| `verilog_eval_demo/run_ace_loop.py` | `run_problem(..., success_gate=None, problems_dir=None)`; CLI `--success-gate {none,formal}`, `--problems-dir`. With no gate nothing new runs and no new field is written |
| `verilog_eval_demo/ace/schema.py` | Versioned gate contract `formal_gate/v1`: optional iteration fields `sim_pass`, `formal_gate`; optional terminal field `formal_gate`; nested required sets. `VERSION` stays 3 |
| `verilog_eval_demo/ace/context.py` | Two branches, active only when `verify_result["formal_gate"] == "formal_reject"` |
| `verilog_eval_demo/stopping_dataset.py` | v3: explicit `contract.success_definition` (`icarus_and_formal` or the D-79 `simulation`), gated records read from the trajectory |

### The fixed notice (policy `formal-reject-notice/v1`)
> FORMAL CHECK: FAILED. The simulation output above reports 0 mismatches on the sampled test vectors, but a formal equivalence check proved that your design's outputs differ from the required behaviour for at least one input that those sampled vectors did not include. The design is not correct yet.

Its text and SHA-256 are recorded in the run config, `<problem>/gate_config.json`, every gated
iteration record and the terminal record. **Consistency check:** it is appended to the bounded
Icarus feedback (which begins `SIMULATION OUTPUT:` and contains `Mismatches: 0 in N samples`)
only if that text really reports 0 mismatches and Icarus passed; otherwise the run fails with
`GateError` instead of showing a contradictory message. The notice is added after bounding, so
truncation cannot cut it. It names no input, value or signal.

### How a formally rejected zero-mismatch candidate is treated
- Handed to the loop as **not passed** (`pass` false in the record; the raw Icarus verdict is in
  `sim_pass` and `formal_gate.icarus_metric`).
- **Progress:** its loop metric is FUNCTIONAL with **no mismatch fraction**; the context forces
  "no measurable improvement": it never becomes the best candidate (if it is the first
  candidate, best stays empty), the no-improvement streak goes up by one, and
  `improvement_from_best` reads `FORMAL_REJECT`. Zero sampled mismatches is never read as
  progress toward formal success.
- **Reflection:** runs as for any failure; the notice is in its prompt and in the next repair
  prompt. A pending hypothesis is **not** confirmed by a formal reject (it is refuted as "no
  measurable improvement"). Failure signature: `formal_reject`.
- **Action selection:** unchanged code; because the streak rises, two consecutive non-improving
  candidates (rejects included) climb the ladder exactly as any non-improvement would.
- **Budget:** counts as an evaluated candidate toward the cap of 20.

### Halts
`success_gate_unresolved`: Icarus PASS with a formal timeout, tool error, unconfirmed
counterexample, unsupported design or interface/parameter mismatch; or a formally equivalent
candidate whose Icarus run gave no result. `checker_disagreement`: Icarus FAIL on a formally
equivalent candidate. Both end the run with no reflection on that candidate and are neither
success nor ordinary failure.

### Preflight (before any model call)
The reference (renamed to `TopModule`) must pass the task's own Icarus testbench and be
EQUIVALENT to itself under Yosys; otherwise `GateError` and no trajectory is written.

### Labels (adapter `success_definition = icarus_and_formal`)
- 1: a later gated success by the cap. 0: cap or confirmed exhaustion with nothing undecided later.
- Censored: interrupted; other stop rule; `success_gate_unresolved`; `checker_disagreement`;
  `later_success_undecided` (a later compiled candidate with no Icarus result and no formal
  counterexample). **Unknown audit:** a formal unknown on an Icarus FAIL does not censor (success
  needs an Icarus pass); an Icarus non-result with a formal counterexample does not censor (it
  cannot be a success); every other undecided case censors or halts.
- `diagnostic_icarus_pass_later`: did Icarus accept any later candidate in the recorded run. A
  diagnostic of simulation acceptance only; it is not what a simulation-only policy would have
  produced, because continued runs received the notice and different feedback.
- Features: history arm unchanged; simulation arm adds `sim_pass_last` and uses the raw Icarus
  fraction; formal arm: `formal_reject_last`, `formal_rejects_so_far`, `formal_unknown_last`,
  witness bit share. Within the gated pilot the formal features are available at decision time
  because the pilot comparison uses the same gate.

### Verification
- Default path: `tests/fixtures/default_path_golden.json` was written by the **unmodified** code
  (5 scripted scenarios, 23 records); after the change the records are identical, and ungated
  records carry no gate field (`test_formal_gate.DefaultPathTest`).
- 57 tests across `test_formal_gate`, `test_gated_dataset`, `test_stopping_dataset`,
  `test_gbt_stopping`: 55 run, 2 skipped (real Yosys/Icarus; scikit-learn). Disabling the
  progress guard makes the progress test fail; a deliberately leaky adapter fails the gated
  leakage test.
- Full suite on the desktop VM: 439 run, 23 skipped, OK.

### Not verified, remaining limits
- ~~No real Yosys/Icarus run of the gate.~~ **Resolved 2026-10-13:** Mac evidence (user-reported, run by Codex with real Yosys 0.69 / Icarus 13.0): 18/18 formal-gate tests passed, none skipped, including the real-tool gate test; 39/39 package tests passed with no skips; all three v2 package validations passed; full suite 505 tests, no failures, one skip (scikit-learn absent).
- ~~No task packager.~~ Built (D-81, D-82, `docs/task_packager.md`). Still no live model run and no NSCC run
  (pilot batch A, D-83/D-84, is prepared but not submitted).
- The notice gives the agent nothing to act on beyond "not correct yet"; expect more cycling.
- Training target (gated success) differs from VerilogEval's testbench-only success; any pilot
  stopping comparison must use the gated definition on supported combinational tasks.
- Sequential designs: no gate (Yosys flow is combinational-only); strategy open.
