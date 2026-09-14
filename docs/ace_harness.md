# The ACE-RTL-style agentic harness

**Status:** implemented, tested, smoke-tested offline. **Not** an experiment.
**Phase goal:** a clean, literature-backed harness. No reward model, no value model,
no AgentPRM baseline, no large runs.

Reference: **ACE-RTL — "When Agentic Context Evolution Meets RTL-Specialized LLMs"**,
[arXiv:2602.10218](https://www.arxiv.org/abs/2602.10218), code at
[NVlabs/ACE-RTL](https://github.com/NVlabs/ACE-RTL).

---

## 1. Data flow

```
                    ┌──────────────────────────────────────────────┐
                    │  AgentContext (schema v1)                    │
                    │  spec · interface · iteration · hard_cap      │
                    │  current/previous/best metric · best path     │
                    │  no_improvement_streak · no_change_streak     │
                    │  candidate hashes · primary_failure_signature │
                    │  lessons (hypothesis/confirmed/refuted)       │
                    │  iteration_records  ── full history, on disk  │
                    └───────▲──────────────────────────┬───────────┘
                            │ evolve() + ContextDelta  │ to_prompt_context()
                            │ (retained/compressed/    │ (BOUNDED selection)
                            │  dropped, with reasons)  │
                            │                          ▼
  SPEC ──────────────► ┌─────────────┐  candidate  ┌──────────┐
   (_prompt.txt)       │  GENERATOR  ├────────────►│ VERIFIER │  iverilog + vvp
                       │  action     │             │          │  official _test.sv
                       └─────────────┘             └────┬─────┘  + _ref.sv (READ ONLY)
                            ▲                           │
                            │                    pass?  │  raw compile/sim output
                            │                     ├─ yes└──► STOP (verifier_pass)
                            │                     └─ no
                            │                           ▼
                            │                     ┌───────────┐
                            │                     │ REFLECTOR │ separate model call
                            │                     │ structured│ no RTL generated
                            │                     │ diagnosis │
                            │                     └─────┬─────┘
                            │                           ▼
                            │                    ┌─────────────┐
                            └────────────────────┤ COORDINATOR │
                              action + reason    │ decide()    │
                                                 └─────────────┘
                                                   │  stop?  → termination policy
                                                   │           + hard safety cap
                                                   └─ else → next action
```

Actions: `initial_generation` · `repair_in_place` · `reset_resample` ·
`reason_then_generate` · `waveform_window` *(registered, unimplemented)* · `STOP`.

---

## 2. ACE-RTL component → our implementation

| ACE-RTL | Ours | File |
|---|---|---|
| Generator | `InitialGeneration`, `RepairInPlace`, `ResetResample`, `ReasonThenGenerate` | `ace/actions.py` |
| — model adapter | `ask_model` (Ollama, real telemetry) | `verilog_pipeline.py` *(reused)* |
| Evaluator | `compile_and_simulate` (iverilog + vvp) | `verilog_pipeline.py` *(reused)* |
| Reflector / `FocusedDebugger` | `reflect()` → `ReflectionResult` | `ace/reflector.py` |
| — prompt + parse | `build_reflect_prompt`, `parse_reflection` | `run_reflexion_loop.py` *(reused)* |
| Coordinator / `FreshStartCoordinator` | `Coordinator.decide()` → `Decision` | `ace/coordinator.py` |
| `should_fresh_start` → continue/fresh_start/exhausted | `Decision(action=…, terminate=…)` | `ace/coordinator.py` |
| Shared state | `AgentContext` | `ace/context.py` |
| — iteration records | `AgentContext.iteration_records` | `ace/context.py` |
| — primary failure stage/signature | `failure_signature()` via `extract_features` | `ace/context.py` |
| — candidate hash + no-change streak | `candidate_hash_norm`, `no_change_streak` | `run_escalation_loop.py` *(reused)* |
| — best candidate path and metric | `best_metric`, `best_candidate_path` | `ace/context.py`, `ace/metrics.py` |
| Restart on stagnation | `ResetResample` (self-checking) | `ace/actions.py` *(reused rung-1 logic)* |
| Iteration budget | `Saturation` / `FixedBudget` / `StopOnRepeat` + hard cap | `ace/termination.py` |
| Loop driver | `run_problem()` | `run_ace_loop.py` |

Every reused symbol is imported through **one** file, `ace/_reuse.py`, so the reuse
contract is inspectable in a single place and nothing silently reimplements a tested
helper.

---

## 3. Termination — configurable, not hard-coded to five

Two rules the loop enforces **regardless of policy**:

1. **Stop immediately on verifier PASS.**
2. **Never exceed the hard safety cap** (default 20).

Between those, the policy is selectable:

| `--termination` | Rule | Use |
|---|---|---|
| `saturation` *(default)* | N consecutive evaluated candidates with **no measurable improvement**, N=5 | data collection until saturation |
| `fixed` | N evaluated candidates, N=5 | legacy/baseline only — reproduces the old budget |
| `stop_on_repeat` | first normalised candidate repeat | the free baseline to beat |
| `learned` | reserved | raises; the reward model is not this phase |

### Improvement is defined structurally, never as one number

A single scalar mixing compile errors with mismatch counts is meaningless, and raw
mismatch counts are not comparable across different testbench totals. So:

```
PASS  >  compiled functional result  >  compile failure
```

- compile failure → compile success: **improvement**
- functional failure → PASS: **improvement**
- functional vs functional: compare **mismatch fraction**, and only when both
  denominators are present, non-zero and **equal**
- two compile failures: **INCOMPARABLE** — a different error is not a better error
- a timeout: **INCOMPARABLE** — it produced no trustworthy count
- **`EQUAL` and `INCOMPARABLE` both count as "no measurable improvement".**
  An unknown is never recorded as progress.

Tracked per iteration: `current_metric`, `best_metric`, `best_candidate_path`,
`improvement_from_previous`, `improvement_from_best`, `no_improvement_streak`,
`exact_repeat`, `normalized_repeat`, `no_change_streak`.

---

## 3b. The ladder is monotonic; records are typed

**Every JSONL record carries `record_type`:** `"iteration"` (one evaluated candidate)
or `"termination"` (the single final event). A terminal record has no candidate, no
metric and no model calls -- counting it as a trial would inflate trial counts and
corrupt any per-trial training set. Use `ace/trajectory.py` (`iterations()`,
`terminal()`, `candidate_count()`, `iter_trials()`) rather than reading raw lines.

**Escalation state is explicit in the context** -- `current_rung`,
`highest_rung_reached`, `pending_rung_entry` -- and never inferred from
`latest_action`. The first live validation run exposed exactly that bug: a memoryless
policy alternated `reset_resample -> reason_then_generate -> reset_resample` forever,
because it keyed on the last action. `current_rung` now never decreases within a run,
matching the frozen legacy loop's `rung` counter.

| Rung | Entry action (once) | Steady action | Escalates on |
|---|---|---|---|
| 0 | -- | `repair_in_place` | repeat or stagnation -> rung 1 |
| 1 | `reset_resample` | `repair_in_place` | repeat or stagnation -> rung 2 |
| 2 | `reason_then_generate` | `repair_in_place` | nowhere; runs until PASS / saturation / cap |

Escalation is applied in `Coordinator.observe_evaluation`, exactly once per evaluated
candidate, so `decide()` is a pure read and cannot double-advance the rung.

**At the top rung the entry action is not re-run.** `reason_then_generate` is by far
the costliest action -- one live iteration burned 5,473 tokens, 37% of that problem's
whole budget -- so re-running it every turn would spend the run on a strategy that has
already failed. The ladder has run out; saturation is what ends the run.

`current_rung` is logged separately from the action on every iteration record. A future
*learned* router may be non-monotonic; this deterministic baseline is not.

## 3c. Action exhaustion (a repeat routes, it does not just waste a slot)

The first clean live run showed the cost of not doing this: Prob083 regenerated the
*identical* candidate six times, spending 8,712 tokens -- 40% of the run -- for zero
gain, while the free stop-on-repeat rule would have stopped at iteration 6 with the
same best result. The deterministic baseline was losing to the hash it must beat.

**General principle: a repeat routes to an unused, meaningfully different action.
Termination happens only when no such implemented action remains, or when the top
action cannot produce a new candidate.**

A duplicate is detected at GENERATION time, before any candidate slot is spent:

| Situation | Action |
|---|---|
| repeat below the top rung | escalate to the next rung, regenerate with its entry action |
| first repeat at the top rung | one self-checking **diversity retry** -- same action, fresh seed (`+7919`), bounded temperature bump (`+0.3`, capped at 1.2) |
| the diversity retry also collides | terminate with **`top_action_exhausted_repeat`** |

**A duplicate is never written, compiled, simulated or reflected on.** All of this
happens inside one iteration's generation phase, and **every model call along the way
is charged to that iteration**. The attempt chain -- action, rung, seed, temperature,
both hashes, duplicate flag, routing decision and token cost -- is recorded in
`generation_attempts`.

If the generation phase ends without a novel candidate, **no iteration record is
written**: the invariant "an iteration record means an evaluated candidate" holds
without exception, and the attempt detail is carried on the terminal event under
`failed_generation`. The hard safety cap stays active throughout, and ordinary
saturation is unchanged for genuinely different but non-improving candidates.

**Extensibility:** when a waveform action is implemented above the reasoning rung, a
repeat at reasoning will escalate to it rather than terminate -- the routing reads
`max_rung()`, not a hard-coded 2. There is a test for exactly that.

## 3d. The schema is FROZEN at version 1

`ace/schema.py` holds the contract: required and optional field sets for iteration
records, terminal records, context snapshots, model-call telemetry, Coordinator
decisions and generation attempts. `tests/test_schema_contract.py` asserts every one
of them across pass / compile-failure / mismatch / timeout outcomes, and
`validate_live.py` checks the same contract against live records.

Changing any set means bumping `TRAJECTORY_SCHEMA_VERSION` and deciding what happens
to already-collected data -- which is the point: the reward model's training set will
be built from these files, and a silent field change would split the corpus in two
with nothing failing.

## 4. Context evolution

`AgentContext` is versioned (`schema_version = 1`). Every cycle calls
`record_evaluation()` and `add_reflection()`, each returning a **`ContextDelta`**
recording what was **retained, compressed or dropped and why**. Both deltas are
written into the trajectory, so context changes are inspectable rather than implicit.

**Full history on disk; bounded selection to the model.** `iteration_records` and
`seen_norm_hashes` grow without limit and are logged. `to_prompt_context()` returns
only: specification, required interface, latest candidate, latest bounded verifier
output, latest reflection, ≤5 confirmed lessons, ≤5 dead ends, the open hypothesis,
the last 10 attempted hashes, the failure signature, the streak, and the best metric.
The complete conversation is never appended, and no list of every failed RTL is sent.

**Stale diagnoses cannot masquerade as facts.** A reflection enters as a
`hypothesis`. It is promoted to `confirmed` only if the candidate produced from it
**measurably improved**, and demoted to `refuted` otherwise — with the evidence
recorded. Only `confirmed` lessons are stated to the model as fact; `refuted` ones
are passed as dead ends ("already tried, did not work"); the open hypothesis is
labelled unverified. This matters here specifically: on this corpus the reflection
step emits confident diagnoses (0.95–1.0) that cite **0 line numbers in 143 chances**.

---

## 5. Smoke test — one complete trajectory

`results/ace_smoke/Prob085_shift4_trajectory.jsonl` (+ `_summary.json`).

**Real** iverilog v12 + the **real** official testbench and reference. The Generator
and Reflector are **replayed** from stored corpus candidates, because Ollama is not
reachable from the desktop workspace VM. This proves the control layer, not model
behaviour. Reproduce with `verilog_eval_demo/smoke_replay.py`.

```
it action                why                                            outcome            vs best       streak rpt
1  initial_generation    no candidate yet                               FUNCTIONAL 0.171   INCOMPARABLE  0      -
2  repair_in_place       in-place repair on fresh verifier evidence      FUNCTIONAL 0.143   BETTER        0      -
3  repair_in_place       in-place repair on fresh verifier evidence      FUNCTIONAL 0.171   WORSE         1      -
4  repair_in_place       in-place repair on fresh verifier evidence      FUNCTIONAL 0.143   EQUAL         2      -
5  reset_resample        2 consecutive candidates without improvement    FUNCTIONAL 0.143   EQUAL         3      -
6  reason_then_generate  fresh start did not improve after 3             FUNCTIONAL 0.143   EQUAL         4      Y
7  reset_resample        candidate repeated a previous attempt           FUNCTIONAL 0.143   EQUAL         5      Y
   -> saturated(no_improvement_streak=5>=n=5)
```

Best candidate `iter_002.v` at 61/427 = 0.143, improving on trial 1's 73/427 = 0.171.

**The same problem under each policy**, showing the policies are real, not decorative:

| Policy | Iterations | Termination reason |
|---|---|---|
| `fixed` (n=5) | 5 | `fixed_budget_exhausted(n=5)` |
| `stop_on_repeat` | 6 | `normalised_candidate_repeat` |
| `saturation` (n=5) | **7** | `saturated(no_improvement_streak=5>=n=5)` |
| `saturation` n=99, `--hard-cap 4` | 4 | `hard_safety_cap(4)` |

Saturation running to 7 is the point of the correction: the harness is no longer
bounded by the legacy five-candidate budget.

---

## 6. Tests

`python3 -m pytest verilog_eval_demo/tests/ -q` → **224 passed, 9 subtests passed**
(2026-09-07). The per-file counts in the table below are indicative and drift as tests
are added; `docs/current_state.md` carries the authoritative total.

| File | Covers |
|---|---|
| `test_ace_metrics.py` (14) | tier order; incomparability of compile-vs-compile, different denominators, timeouts; `EQUAL`/`INCOMPARABLE` are not improvement |
| `test_ace_context.py` (18) | creation, evolution, improvement tracking, repeat detection, failure signature, lesson lifecycle, **bounded prompt growth over 20 iterations while full history is retained** |
| `test_ace_coordinator.py` (20) | action selection per state; PASS and hard cap override any policy; all four termination policies; waveform never selected |
| `test_ace_loop.py` (17) | end-to-end: pass · compile failure · simulation failure · timeout · repeat · malformed reflection · budget exhaustion · saturation past 5 · hard cap · backend failure does not kill the batch · every required log field · candidates preserved · run dirs never overwritten |
| `test_benchmark_integrity.py` (3) | sha256 of **all 312** official `_test.sv`/`_ref.sv` unchanged; no harness artifacts leaked into `problems/` |

---

## 7. Deviations from ACE-RTL, and why

| ACE-RTL | Ours | Why |
|---|---|---|
| 30 iterations per process | hard cap 20, saturation default | On this corpus trials 3–5 already consume 61% of compute to rescue 4 problems and trial 5 rescued nothing. 30 iterations on a 7B is a different and probably worse machine. The cap is configurable. |
| 5 parallel processes, terminate on first success | single process | Real gap, and their headline efficiency result (11.30 → 4.08 iterations at 1.12× tokens). Left as a designed extension point; the harness is per-problem so parallelism is an outer loop. |
| `nvidia/nemotron-3-ultra-550b-a55b` | `qwen2.5-coder:7b` via Ollama | Our compute. The design is provider-agnostic — the model enters only through `ask_model` and the `role_model_map`. |
| Reflector = Claude4-Sonnet (separate, larger model) | same 7B for both roles | `role_model_map` already carries per-role models, so a split is a config change, not a refactor. |
| CVDP benchmark | VerilogEval spec-to-RTL | Our existing harness and 6,313-record corpus. CVDP is the training benchmark later. |
| Waveforms **deliberately excluded** (they cite overfitting to test behaviour) | also excluded this phase | Registered as `waveform_window`, unimplemented. Our prototype shows a 209-token window carries information the Hint lines do not — but their objection has to be answered, and any such rung must be self-checking. |
| Coordinator is prompted (Claude4-Sonnet) | rule-based, deterministic, configurable | This phase forbids learned routing. **This is also where our contribution sits: their controller is prompted, ours will be trained.** |

---

## 8. What remains before experiments can begin

1. **Live-model smoke test.** Ollama is not reachable from the desktop workspace VM;
   run `run_ace_loop.py --problems <one problem>` on the laptop shell or an NSCC node.
2. **Decide the Coordinator's action-policy constants** (`reset_after_no_improvement`,
   currently 2) deliberately rather than by inheritance from the ladder.
3. **Per-role models** if the Reflector should be stronger than the Generator.
4. **CVDP adapter** — and first check whether CVDP's harness emits anything equivalent
   to VerilogEval's `Hint:` lines. `failure_signature()` currently depends on them.
5. **Trajectory-schema freeze** before collection, so the reward-model training set is
   not built on a moving target.
6. Then, and only then: trajectory collection → AgentPRM baseline → our reward model.
