## State as of 14 December 2026 (D-114 to D-119)

Development evidence only: VerilogEval stays evaluation-only, and its four replay references have been inspected many times. Nothing below is a claim of better stopping. No model training, NSCC submission or new collection is authorized beyond what is listed.

**Data.**
- **Runs:** B1-B7 at seed 0; late-recovery stages A (seed 1) and B (seed 2) on four capped tasks; Wave C stages C1 (seeds 1 and 3) and C2 (seeds 2 and 4) on ten hard tasks. C1 and C2 were both audited clean (`work/late_recovery_c1_review`, `work/late_recovery_c2_review`).
- **Pooled dataset:** 821 labelled decisions (545 original + 276 Wave C) in 62 labelled runs (2 censored), 36 tasks and 16 related-source families. Built by `work/wave_c_refit/pooled.py` and frozen in `work/lstm_sequence_2026_12_10/inputs/pooled_inputs.json`.
- **Late evidence is thin.** Wave C gave 5 late successes in the 16 runs that reached attempt 9, across 4 tasks and 4 families. After attempt 8 there are 29 positive decisions, from only 4 runs, 3 tasks and 3 families; jt12_pg_inc's success at attempt 9 adds no decision after attempt 8.

**Models compared**, all on the same 16 family-held-out folds and per-task weights:
- history GBT;
- 1x16 history MLP, with text and next-attempt (hazard) variants;
- the same GBT and MLP refitted with Wave C;
- an LSTM over the run's attempts, plus a current-only LSTM control.

**Replay, tokens saved at matched retention** (4 fixed-20 references, 80 reference solves, frozen 14-cutoff grid, no cutoff selected; `results/neural/*/replay.json`):

| Model | 80/80 | 76/80 |
|---|---|---|
| GBT, original data | 2.15% | 57.86% |
| GBT, pooled with Wave C | 23.83% | 53.28% |
| MLP, original data | 10.91% | 46.94% |
| MLP, pooled with Wave C | 20.99% | 47.84% |
| LSTM-current (control), seed 0 | 17.75% | 48.62% |
| LSTM-sequence, seed 0 | 0.00% (no stopping cutoff qualifies) | 0.00% |
| LSTM-sequence, seeds 1-4 | 0.00% | 24.25-31.22% |

Every loss at 76/80 is a Prob079 repeat.

**Frozen outcomes.**
- **Wave C refit** (`results/neural/wave-c-refit-r1/decision.json`): `prediction_only_no_stopping_gain`. Both models fail the no-harm rule: original-row Brier rises by +0.0079 for GBT and +0.0254 for MLP, against a limit of 0.005. The collection rule ("expand") conflicts with this, which is a decision for the user and supervisor (D-117).
- **LSTM sequence experiment** (`results/neural/lstm-sequence-2026-12-10-r1/decision.json`): `no_evidence_order_helps`. Pooled held-out Brier: GBT 0.1747, MLP 0.1745, LSTM-current 0.1738, LSTM-sequence 0.2398.

**Diagnostics** (D-119, `work/failure_diagnostics_2026_12_14/REPORT.md`). The pipeline is correct. The sequence LSTM collapsed into an unforgetting integrator in all 5 seeds:
- its input, forget and output gates are always open;
- the cell saturates in 35 of 39 runs that reach attempt 9;
- its late scores ignore all inputs;
- it memorises runs: Brier at attempts 9-19 is 0.004 in-sample against 0.261 held-out.

Two findings cover all models: no model ranks late recoveries above late failures, and GBT is driven by budget proxies (`cumulative_tokens`, `candidate_lines`). The planned next rung and action are knowable from `context_after` before each stop decision, but the plan changes the rung in only about 7% of decisions and never after attempt 8, and 33% of next actions are rerouted by duplicates.

**Decisions requiring user input.**
- (a) Resolve the collection-versus-refit rule conflict (D-117).
- (b) Choose the next step: local bounded-state and incremental-input LSTM ablations (no new data), a larger late-recovery collection, a fresh evaluation, or a write-up.
- (c) Have Codex review the D-119 diagnostics.

**Exact recommended next step.** Codex reviews `work/failure_diagnostics_2026_12_14/REPORT.md`. The user and supervisor then choose from (b). If they choose ablations, freeze a plan for the D-119 ranked LSTM experiments (bounded state, incremental vs cumulative inputs, history window) on the same 821 decisions, folds, weights and replay grid before any fit.

Older dated notes below are historical and include superseded next steps.

# Current state

**Single source of truth for where the project stands. Replace stale content here
rather than appending history** — durable decisions live in `docs/decision_log.md`.

**Updated:** 2026-10-05 · **First live formal-repair pilot completed on NSCC/A100 as `25679126.pbs101` (user-reported, D-62): formal gate 12/12 passed, 2 verified repairs and 2 invalid outputs; both invalid outputs diagnosed as changed port indexing with original bugs retained by code inspection (D-63)** · **Follow-up `r2` COMPLETED on NSCC as `25679534.pbs101` at `1ab6997` (user-reported, D-65): formal gate 12/12, exit 0, 11 repair attempts — 1 verified repair (r1 had 2); both `mux4to1` cases `MODEL_OUTPUT_INVALID` after 3 attempts with the port ranges never kept; 5 of 11 repair attempts failed to compile (r1: 0 of 4). One inspected failure drops a `reg` declaration in the same shape as the D-64 interface-contract block, the likely but unconfirmed cause. Retry plumbing works live. (D-65)** · **ONE final prompt revision PREPARED, NOT SUBMITTED (D-66): run ID `qwen25coder7b-t0-poc-r3` via `nscc/run_formal_repair_r3.pbs`, prompt `fixed-starting-interface/v2` — the fixed interface as a prose port list that says it is not the declaration list and that `reg`/`wire` lines must be kept; interface-mismatch feedback as a per-port diff against the contract, which closes the D-64 isolation exception. Retry policy, cap, schema, seeds and verifier unchanged. ** · **`r3` COMPLETED on NSCC as `25679760.pbs101` at `117921e` (user-reported, D-67; gate line and exit code not seen in the pasted excerpt): both `gray2bin` repairs proven equivalent at attempt 1 again, 0 of 8 repair attempts failed to compile; both `mux4to1` cases kept the fixed ports in 4 of 6 attempts, reached the logic proof and returned a counterexample each time — `REPAIR_BUDGET_EXHAUSTED`. Stop rule applied: NO `r4`. Working default for corpus design: prompt `fixed-starting-interface/v2` + policy `bounded-interface-retry/v1`, to be re-examined on the first larger batch. NEXT, in this order (supervisor direction, D-68): (1) the stopping-evaluation setup (`docs/stopping_evaluation_setup_plan.md`): **Stage 1 BUILT (D-69)** — `verilog_eval_demo/stopping_eval.py` with metrics, replay, recovery check and prediction scoring, 18 tests on a hand-worked example, and its replay of the baseline's own rule reproduces every recorded stop on all six 30-problem runs. **Stage 2 DONE (D-70)** — replay on the 4 reference runs (`docs/stopping_replay_results.md`, development numbers only): baseline 66/120 solved with 85.2% of tokens on never-solved problem-runs; a plain cap of 5 candidates saves 42.7% of tokens for 3 of 66 solves, so a learned rule must beat the simple-rule frontier, not only `baseline-v1`. **Long reference runs COMPLETED (D-72, D-74)** — four runs of the 30 development problems with the give-up rule off (NSCC jobs `25680423.pbs101` and `25681205.pbs101`; `docs/stopping_longrun_results.md`, development numbers only, user-reported). Every long run solved 20/30; baseline cuts 18, 18, 17, 18. Pooled: baseline cut 71/120 for 1,397,652 tokens; of its 49 unsuccessful stops, 9 solve later for 167,468 further tokens and 36 stay unsolved to the cap for 1,673,117. **Supervisor direction (D-73):** baseline runs are recorded as long runs. **The September schema-v2 runs are not comparable with these (D-75)**: first candidates differ systematically, so the long runs are the reference from here on and D-70's replay table describes the earlier system. Still to do, each a separate decision: the live two-rule comparison, the freeze, then the full-benchmark baseline. Note: earlier token totals omitted calls made after the last evaluated candidate (0.8-2.7% per run; D-69); (2) the training corpus — DRAFT at `docs/corpus_design_plan.md`. Both drafts await the user's review; nothing in either is authorized** ·
**policy frozen** (D-33) · **k=3 evaluation protocol adopted (D-43)** ·
**generation cap applied, schema bumped to v3 (D-44)** · **Prob089 recovery COMPLETE, confirmed
against the live model (D-45)** · **`baseline-v1` is an annotated tag, pushed to `origin`** ·
**learned-model scope revised: CVDP is now evaluation-only, training moves to a separate
golden-RTL-plus-mutation corpus (D-46, supervisor direction 2026-09-29)** · **golden-RTL
source-selection audit COMPLETE: OpenCores selected for the 20-module feasibility pilot,
VerilogDB deferred pending dataset access (D-47, `docs/golden_rtl_source_audit.md`)** ·
**OpenCores feasibility pilot COMPLETE: three bounded screening rounds (38 candidates, 22
projects) — 18 fully eligible + 2 parameter-configured eligible = 20 of 20; 20-module
target MET (`docs/opencores_pilot_manifest.md`) — screening stopped immediately on reaching
20, per the pre-declared stop rule** · **formal-equivalence proof of concept COMPLETE for the
validated narrow scope: small combinational RTL with 2-valued semantics (D-49). Yosys 0.69
(Homebrew, laptop) is the combinational-equivalence tool (D-48). The reusable verifier
`formal_equivalence.py` passed the three-control gate (byte-identical, semantic-rewrite,
counterexample) on `mux4to1` + `gray2bin`. No sequential designs, no X/Z semantics, and no claim
that the reference RTL is a proven specification** · **narrow combinational mutation pilot
AUTHORIZED and run (D-50): 4/4 hand-chosen semantic mutations on `mux4to1` + `gray2bin` accepted,
each a replay-confirmed `COUNTEREXAMPLE` (`docs/mutation_pilot_plan.md`); a feasibility pilot, not a
training corpus** · **formal-repair harness (`formal_repair_poc.py`): dry-run implementation
AUTHORIZED and tested (D-51). Fixed temporary cap of 3 repair attempts; immutable per-run output
directories keyed by `--run-id`** · **exactly ONE live feasibility pilot pre-registered (D-52):
on NSCC/A100 via `nscc/run_formal_repair_poc.pbs`, run ID `qwen25coder7b-t0-poc-r1`, 4 mutants ×
1 trial, `qwen2.5-coder:7b`, temperature 0.0; NSCC tools validated by the formal gate in the same
job before any call. Original submission `25637270.pbs101` failed before any model call (D-53).
After environment fixes and readiness review, the user submitted one narrow retry as
`25679126.pbs101` at `3f10e66`; it exited 0 with four model calls (D-62). It is not a model-quality
or stopping-policy estimate. The D-64 follow-up `r2` has since run (D-65). The D-66 revision `r3` has
also run (D-67). No further live run is authorized. Corpus-scale collection and training remain
UNAUTHORIZED**
**Trajectory schema v3 (telemetry-only bump from v2; sampling/seed scheme unchanged) · seed
scheme v2 · 232 tests passing · harness validated**

Waveform debugging is **deferred** (decision D-21) and is **out of scope** for this
work. `waveform_window` stays registered-but-unimplemented; the Coordinator never
selects it; it is not exercised by the calibration sweep below and no waveform code
is touched.

---

## Current objective

Build a faithful, minimal **ACE-RTL-style agentic harness** over the existing
VerilogEval pipeline. **Harness only.** No reward model, no value model, no AgentPRM
baseline, no large experiments until the harness is signed off.

The contribution it will eventually serve: a **reward model**, trained on repair-loop
trajectories, that selects among structurally distinct repair strategies and issues
the stop decision, optimised for tokens per solved problem. ACE-RTL's Coordinator is
*prompted*; ours will be *trained* — that is the gap.

---

## Work completed

**The control layer** (`verilog_eval_demo/ace/`, 11 modules) implements
`SPEC → GENERATOR → VERIFIER → REFLECTOR → COORDINATOR → UPDATED CONTEXT`.
`run_escalation_loop.py` is **frozen and untouched**, tagged `legacy-fixed-ladder`
at `498671c` — the reproducible implementation behind the 6,313-record corpus.
Everything is reused through one file, `ace/_reuse.py`; nothing was reimplemented.

- **Structured outcome ranking** — `PASS > compiled functional > compile failure`;
  mismatch *fractions* only, only across equal denominators; two compile failures and
  any timeout are INCOMPARABLE; EQUAL and INCOMPARABLE both mean *no measurable
  improvement*.
- **Monotonic ladder** — `current_rung` is explicit context state, never inferred
  from the last action, and never decreases. Each rung's entry action runs once *on
  entry* (the top rung's entry action runs a second time only as the D-28 diversity
  retry).
- **Action exhaustion** — a duplicate is caught at *generation* time and routed to an
  unused action. At the top rung the single self-checking retry invokes that rung's
  **entry action at a fresh invocation index** (not the steady action that just failed
  to diversify), with a bounded temperature bump; only if that also collides does the
  run end with `top_action_exhausted_repeat`. A duplicate is never written, compiled,
  simulated or reflected on.
- **Configurable termination** — `saturation` (default, N=5 non-improving) / `fixed`
  (legacy) / `stop_on_repeat` / `learned` (reserved). Stop-on-PASS and a hard safety
  cap apply regardless of policy.
- **Context evolution** — versioned, audited (`ContextDelta` records what was
  retained/compressed/dropped and why), bounded to the model while full history stays
  on disk. A reflection enters as a *hypothesis* and is only promoted to *confirmed*
  by measured improvement.
- **Schema frozen, now at v3** (`ace/schema.py`) — required/optional field sets for
  iteration records, terminal records, context, telemetry, decisions, generation
  attempts and seed provenance, asserted in tests *and* against live records. v3
  (D-44) added telemetry's `done_reason` only; sampling and seed scheme v2 are
  unchanged, so v2 and v3 runs were assumed policy-comparable (withdrawn, D-75: outputs differ from the first candidate on several problems, so they are not pooled), unlike v1 vs v2.
- **Seed scheme v2** (`ace/seeds.py`) — generation seeds derive from
  `base_seed | problem_id | role | stream | invocation_index | retry_index` via
  SHA-256, never from the iteration number. Counters are **per action**, so the first
  `reset_resample` draws the same sample whether it lands at iteration 2 or 8.
  Reflection seeds key on the candidate hash. Every call carries provenance sufficient
  to re-derive its seed.
- **Waveform** — `vcd_to_json.py` + `dumper.v` exist and are costed (209-token window,
  98.9% smaller than a raw dump). `waveform_window` is a **registered but
  unimplemented** action; the Coordinator never selects it.

## Files changed

```
verilog_eval_demo/ace/          __init__ _reuse metrics context actions reflector
                                termination coordinator trajectory schema
verilog_eval_demo/              run_ace_loop.py  validate_live.py  smoke_replay.py
                                make_subset.py  extract_features.py  code_delta_probe.py
                                vcd_to_json.py  dumper.v  verilog_pipeline.py*
                                analyze_repeatability.py
verilog_eval_demo/tests/        test_ace_{metrics,context,coordinator,ladder,loop,
                                exhaustion}.py  test_schema_contract.py
                                test_terminal_record_consumers.py
                                test_benchmark_integrity.py  benchmark_manifest.json
                                test_repeatability_audit.py  test_verilog_pipeline.py (D-44, new)
docs/                           ace_harness.md  feature_extraction.md
                                code_delta_probe.md  waveform_rung_prototype.md
                                progress_brief_2026-09-07.{md,pdf}  (supervisor brief)
                                calibration_results.md  reliability_audit_plan.md
                                reliability_audit_results.md  prob089_diagnosis.md
                                warmstart_test_plan.md  warmstart_test_results.md
nscc/                           run_ace_calibration.pbs        (ran: job 18960026.pbs101, D-33)
                                run_ace_repeatability.pbs       (ran: job 19929854.pbs101, D-38)
                                run_ace_warmstart.pbs           (ran: job 20395296, D-42)
                                run_ace_prob089_recovery.pbs    (D-44; run locally not on NSCC, D-45)
verilog_eval_demo/              subset30.json            (stratified 30-problem calibration subset)
verilog_eval_demo/              formal_equivalence.py    (reusable combinational verifier, D-48; new)
verilog_eval_demo/              formal_poc.py            (thin three-control PoC runner over it)
verilog_eval_demo/tests/        test_formal_equivalence.py  (verifier result contract; new)
verilog_eval_demo/              mutation_poc.py          (narrow mutation pilot, D-50; new)
verilog_eval_demo/tests/        test_mutation_poc.py     (manifest/replacement logic; new)
docs/                           mutation_pilot_plan.md   (mutation pilot plan + results; new)
results/mutation_poc/           records.jsonl            (4 mutation records; mutants/logs live in
                                                          gitignored external_sources/mutation_poc/)
verilog_eval_demo/              formal_repair_poc.py     (formal-repair trajectory harness, D-51; new)
verilog_eval_demo/tests/        test_formal_repair_poc.py  (offline harness tests; new)
nscc/                           run_formal_repair_poc.pbs  (the one D-52 live pilot job; new)
docs/                           formal_repair_poc_plan.md  (harness plan, policy, schema; new)
docs/                           formal_equivalence_preflight.md  (preflight + PoC plan/results; new)
results/formal_poc/             records.jsonl            (12 PoC records; fixtures/logs live in
                                                          gitignored external_sources/formal_poc/)
```
`*` `verilog_pipeline.py` also gained the D-44 generation cap and `done_reason` telemetry this session.
**Never modified:** `run_escalation_loop.py`, `verilog_eval_demo/problems/`.

## Tests and runs performed

- **232 tests passing** — `python3 -m pytest verilog_eval_demo/tests/ -q` →
  `232 passed, 9 subtests passed`. Includes sha256 integrity over all **312** official
  `_test.sv`/`_ref.sv` files, and (new, D-44) `test_verilog_pipeline.py`: the
  `num_predict` cap is on the wire for every `call_type`, `done_reason` is recorded
  and survives a server that omits it, and a captured telemetry dict satisfies the
  (now v3) `TELEMETRY` contract. (A bare `unittest discover` reports fewer: it does
  not collect the function-style tests in `test_extract_features.py`. pytest is the
  project runner and is authoritative.)
- **Laptop test runner, 2026-10-04:** pytest is not installed for any Python on the laptop, so the
  formal-PoC session used `python3 -m unittest discover -s verilog_eval_demo/tests -t .` →
  **304 tests OK**, made up of:
  - the 224 previously collected (the unittest subset of the 232);
  - 23 verifier contract tests in `test_formal_equivalence.py` (the 13 that call Yosys/Icarus
    are skipped where those tools are absent);
  - 16 tool-free mutation-pilot tests in `test_mutation_poc.py`;
  - 38 formal-repair harness tests in `test_formal_repair_poc.py` (mocked model; 1 end-to-end
    test uses the real Yosys/Icarus; 3 use a real temporary git repository);
  - 3 PBS version-logging regression tests in `test_nscc_runner_versions.py` (D-61).
- **Formal-repair harness dry run (D-51)** — `python3 verilog_eval_demo/formal_repair_poc.py` →
  4/4 starting mutants validated and re-verified; attempt-1 prompts built and isolation-checked.
  No model call and no trajectory record.
- **First live formal-repair pilot (user-reported, D-62):** NSCC job `25679126.pbs101`, clean
  commit `3f10e66d2d05616428c8f49c0105cf14b0a935e2`, A100 40 GB. Formal gate 12/12 passed;
  live run exited 0 after 19 s. Four repair calls: both `gray2bin` mutants solved at attempt 1;
  both `mux4to1` mutants terminated `MODEL_OUTPUT_INVALID` at attempt 1. Input/output tokens
  1,849/626. Twelve trajectory records: four initial-mutant records, four model-attempt records,
  four terminals. The pasted job summary is evidence; raw configuration/trajectories and response
  files remain on NSCC and have not yet been independently inspected or copied here.
- **Mutation pilot (D-50)** — `python3 verilog_eval_demo/mutation_poc.py` → 4/4 accepted, each a
  replay-confirmed `COUNTEREXAMPLE`; see "Narrow combinational mutation pilot" below.
- **Formal-equivalence PoC (D-48)** — `python3 verilog_eval_demo/formal_poc.py --runs 2` → 12/12
  controls correct, repeat-consistent verdicts; see "Formal-equivalence proof of concept" below.
- **Offline smoke test** — real iverilog v12, real testbench, replayed candidates.
- **Three live validations** on Qwen2.5-Coder-7B via Ollama (schema v2, pre-D-44).
  Latest (`--hard-cap 12`): all 21 checks per problem, the frozen schema contract
  verified against live records.
- Legacy corpus re-extracts to **exactly 6,313 rows** — no regression.
- **NSCC runs (real model, real verifier):** calibration sweep (D-33, job
  `18960026.pbs101`), reliability audit (D-38, job `19929854.pbs101`), warm-start
  test (D-42, job `20395296`) — all under schema v2.
- **Local run (real model, real verifier), schema v3, D-44 generation cap:** the Prob089 recovery
  (D-45, 2026-09-15) — the first run under the cap. NSCC was unavailable, so this ran on a local
  Ollama instead; see "Prob089 recovery" below for why that substitution doesn't weaken its
  conclusion.

## Measured results

Live validation, `--hard-cap 12`, schema v2 / seed scheme v2, with the D-28 retry.
All checks pass on both problems plus benchmark checksums.

| Problem | Iterations | Result | Termination | Tokens |
|---|---|---|---|---|
| Prob083_mt2015_q4b | 7 | **SOLVED** | `verifier_pass` | 16,236 |
| Prob102_circuit3 | 9 | best 0.248 | `saturated(5>=5)` | 21,680 |

40/40 derived seeds re-derived exactly from their own provenance; no key collisions;
rungs monotonic; 5 duplicate generations routed with zero candidate slots wasted.

**The first valid paired comparison in this project.** Against the immediately
preceding run (identical base seed and seed regime, differing only in the D-28 retry),
candidate hashes for **iterations 1–6 are identical on both problems**, diverging only
at iteration 7 where the policy acts. Prob083 then solved via the entry-action retry
where the steady-action retry had exhausted; Prob102's outcome was unchanged.

**Read that honestly:** n = 2 problems, 1 solve. It shows the mechanism worked on the
one case that exercised it, not that solve rate improved.

---

## Unresolved problems

1. **Three seed regimes exist and must never be compared** — legacy (frozen),
   ACE schema-v1 smoke runs, and ACE schema-v2 onward. Only v2 runs are
   policy-comparable. `seed_scheme_version` identifies the regime on every record.
   *Seed confounding itself is now FIXED (D-23).*
2. **CVDP feature transfer, unverified.** Every feature in `extract_features.py` is
   parsed from VerilogEval's `Hint:` grammar. CVDP is a different harness and is not
   on disk. As of D-46, CVDP is an **evaluation-only** suite (never trained on), so
   this question is now "does `failure_signature()` produce a usable signal at
   evaluation time on CVDP problems," not a train/eval mismatch risk — but it is
   still unverified and still blocks the compatibility pilot in
   `docs/learned_stopping_evaluation_protocol.md` §2.2 until checked.
3. **The 53% compute-saving figure does not reproduce** (35.4% by token accounting).
   Still quoted in `reflexion_results.md`, `literature_review.md`,
   `review_reconciliation.md` and the draft positioning statement.
4. **Single-process only.** ACE-RTL's parallel scaling (11.30 → 4.08 iterations at
   1.12× tokens) is a real gap, left as a designed extension point.

## The baseline is frozen: `reset_after_no_improvement = 2`

There are **three separate numeric limits** in the baseline; do not conflate them.

| Limit | Value | What it does |
|---|---|---|
| **`reset_after_no_improvement`** — *escalation* threshold | **2, FROZEN by measurement (D-33)** | after this many consecutive **evaluated candidates with no measurable improvement**, the deterministic ladder **climbs one rung** (`repair_in_place` -> `reset_resample` -> `reason_then_generate`). Purely internal; it never ends the run. |
| **saturation N** — *stop* threshold | **5, fixed** | after this many consecutive non-improving evaluated candidates **anywhere in the run**, the run **stops** with `saturated(...)`. Never under calibration. |
| **hard cap** — *safety* limit | **20, fixed** | absolute ceiling on evaluated candidates regardless of policy. A verifier PASS always stops immediately, above all of these. |

The D-31 sweep ran on 2026-09-12 (NSCC job `18960026.pbs101`, 46m16s, three arms, all exit 0) over
the stratified 30-problem subset with only the threshold varying. Thresholds **2 and 3 solved exactly
the same 17/30** (McNemar p = 1.00, zero discordant pairs); threshold 1 reached 15/30 (p = 0.625 —
suggestive, not significant). Threshold 3's apparent 16% cost advantage is carried by a single
pathological run (Prob149 under threshold 2 hit the hard cap for 107,856 tokens); removing it reverses
the ranking and the medians are identical. **No evidence to change the value — 2 is kept and frozen,
now measured rather than inherited.** Full analysis: `docs/calibration_results.md`.

**The headline measurement from the sweep:** 83-91% of all tokens were spent on problems that were
never solved. That is the budget a learned stopping policy competes for, and it holds across all
three thresholds.

## Baseline reliability audit — RUN. `baseline-v1` is BLOCKED.

NSCC job `19929854.pbs101`, 32m14s, both repeats exit 0. Two repeats of the frozen threshold-2
condition, nothing varied. Full analysis: `docs/reliability_audit_results.md`.

| run | solved | candidates | tokens | tokens/solved |
|---|---|---|---|---|
| original `reset_after_2` | 17/30 | 131 | 358,433 | 21,084 |
| `rep_1` | 17/30 | 144 | 375,884 | 22,111 |
| `rep_2` | 16/30 | 136 | 347,547 | 21,722 |

**First candidates: 27/30 identical.** The three that differ (Prob028, Prob086, Prob149) are the same
three as in D-34, now seen across five runs, with identical derived seeds.

**Solve sets are NOT stable — this is the blocker.** 14 problems solved in all three runs, 19 in at
least one: **5 of 30 flip with no policy change at all.** Two runs scoring 17/30 did not solve the
same 17.

**The noise floor exceeds the policy signal.** Discordant pairs between *identical* policies: 4, 1 and
5. Between *different* thresholds in the calibration sweep: 4, 4 and 0. A single-run comparison
cannot distinguish a policy effect from rerunning the same policy.

This does not overturn D-33 — it reinforces keeping the threshold, for a stronger reason than
p = 0.625. It does invalidate single-run comparison as a method (D-38).

**The cold-start lead was tested and refuted (D-42).** NSCC job `20395296`: one run of the frozen
condition preceded by a discarded warm-up generation. The warm-up fired correctly (3 tokens in 9.5 s
— the model load, moved off the first measured candidate), but all three unstable first candidates
still took the **cold** values, and the analyser's split check went from 3/3 fitting to **0/3**. The
warm-start run behaves like a cold run: 22/30 trajectories identical to `rep_1`, zero pre-policy
divergence with it.

Four runs of the frozen condition now: **17, 17, 16, 16** solved; **14 solved in all four, 19 in at
least one — the same 5 unstable**; first-candidate agreement still 27/30 on the same 3 problems. The
floor has not moved.

**Mechanism investigation is closed (D-42).** The cause is in the inference stack and outside our
control; two jobs have failed to shift a 10% pre-policy disagreement rate. What the research needs is
the measured floor, and that is measured. One thing worth keeping: the instability is **concentrated,
not diffuse** — 25 of 30 problems are perfectly stable and the same 5 flip — which is why a
per-problem repeat protocol can absorb it.

## Findings the sweep surfaced

1. **Inference is not bit-deterministic at temperature 0 (D-34) — QUANTIFIED, mechanism investigation
   CLOSED (D-42).** 10% pre-policy first-candidate disagreement (3/30), 17% unstable solve outcomes
   (5/30), solve-count spread ±1 over four runs. The seed scheme is correct; the variation is in the
   inference stack, outside this project's control, and two jobs (D-39 cold-start hypothesis, D-42
   refutation) failed to move it. Claims of exact reproducibility remain withdrawn.
2. **Prob089 was lost to a generation timeout, not the policy (D-35/D-37) — REPAIRED and CONFIRMED
   (D-44, D-45).** `verilog_pipeline.ask_model()` now sends `num_predict=2048` on every call and
   records `done_reason` in telemetry (trajectory schema bumped to **v3** for the new field only —
   sampling and seed scheme v2 are unchanged, so v2 and v3 runs were assumed policy-comparable (withdrawn, D-75: outputs differ from the first candidate on several problems, so they are not pooled)). Confirmed
   against the live model in the recovery run below: it is not solved, but it now runs normally.

## Evaluation protocol (D-43) — ADOPTED

**Every future reported method comparison uses k = 3 repeated runs per arm.** Same held-out tasks,
three matched base seeds, same model/verifier/budgets/server-start protocol across every arm. Report:
aggregate solve rate, total tokens ÷ total solves (pooled), variation across repeats, and paired
problem-level outcomes. **No comparison may claim a win from a single run per arm.** This is an
evaluation rule, not a change to the frozen stopping policy (D-33 stands: threshold 2, saturation N=5,
hard cap 20). Full reasoning, including why k=3 rather than a larger or smaller number: D-43.

## Prob089 recovery — COMPLETE (local machine, not NSCC)

`nscc/run_ace_prob089_recovery.pbs` was written for NSCC, but **NSCC was unavailable** when this was
run, so the same three commands (`Prob089_ece241_2014_q5a` only, thresholds 1/2/3, D-44 cap live)
were run directly against a local Ollama instead, into
`results/ace/prob089_recovery/prob089_recovery_local_20260915T122037_seed0/reset_after_{1,2,3}/run/`.

| threshold | solved | termination | iterations | tokens | done_reason (all calls) | largest completion |
|---|---|---|---|---|---|---|
| 1 | No | `saturated(5≥5)` | 12 | 43,796 | all `stop` (36 calls) | 864 tokens |
| 2 | No | `saturated(5≥5)` | 9 | 27,824 | all `stop` (22 calls) | 977 tokens |
| 3 | No | `saturated(5≥5)` | 9 | 29,003 | all `stop` (23 calls) | 977 tokens |

With the cap-enabled code path, Prob089 completed normally and reached the verifier in all three
recovery runs; no new runaway occurred. The cap's request-level enforcement is covered by the D-44
unit tests, but this recovery did not observe the cap binding because every call ended naturally
with `done_reason='stop'` below 2,048 generated tokens. Before the patch this problem produced 0
iterations and never reached the verifier. **Not solved under any threshold** — the fix repairs the
infrastructure failure, not the model's ability on this specific FSM problem — so it **cannot** move
any threshold's solve count and the frozen ranking (D-33) is unaffected. Full evidence:
`docs/calibration_results.md` §7, `docs/prob089_diagnosis.md` ("Recovery confirmed"), decision D-45.

**Stated plainly, per D-45:** this local run shows Prob089 completing normally and reaching the
verifier under the cap, with no new runaway, and supports "Prob089 does not overturn the solve
ranking." It is **not** an official NSCC A100 token-cost measurement, and its token counts are
reported separately, never merged into the NSCC calibration totals in the section above.

## `baseline-v1` — annotated tag, pushed to `origin`

Both pre-registered blockers were resolved: Prob089 completed normally and reached the verifier
under the cap-enabled code path in all three recovery runs, with no new runaway (the cap's own
request-level enforcement is covered by the D-44 unit tests), and Prob089's recovery did not change
the threshold ranking (it stayed unsolved in every arm, so no threshold's solve count moved). As
noted above, that recovery run was local, not NSCC, and its token counts are reported separately,
never merged into the NSCC calibration totals. `baseline-v1` is now tagged (annotated) and present
on `origin`, confirmed via `git ls-remote --tags origin`, alongside `legacy-fixed-ladder`. The fixed
configuration `baseline-v1` names:

- escalation threshold `reset_after_no_improvement = 2` (D-33)
- saturation N = 5 (stop threshold, D-14)
- hard cap = 20 (safety limit, D-22)
- seed scheme v2 (D-23)
- generation cap `num_predict = 2048`, trajectory schema v3 (D-44)
- k = 3 evaluation protocol for every future comparison (D-43)

## Formal-equivalence proof of concept — COMPLETE for the validated narrow scope (D-48, D-49)

Plan, execution and results: `docs/formal_equivalence_preflight.md` (§0 is what was actually run).

**Toolchain:**
- Yosys 0.69 via Homebrew, laptop only. Exact version:
  `Yosys 0.69+post (git sha1 143eb14f…, Release, AppleClang clang++ 17.0.0.17000604)`.
- Nothing else installed. NSCC not used (it was unreachable during the preflight).

**Modules:** `mux4to1` (OC-26) and `gray2bin` (OC-22), at shipped parameters. These are reference
RTL for validating the checker, not proven-correct specs. `prio_encoder` was excluded because its
multi-hot behaviour is unspecified: it ORs asserted indices together.

**Verifier:** `verilog_eval_demo/formal_equivalence.py`, the reusable component the mutation
pipeline will call. `check_equivalence(...)` returns an `EquivalenceResult`. It checks interface,
parameters and statefulness before any proof, then runs a miter plus Yosys SAT with a vacuity guard,
under a 60 s solver / 120 s wall-clock timeout. Every counterexample is replayed in iverilog 13.0
and must reproduce Yosys's exact gold and gate output values; if it doesn't, the result is
`UNKNOWN/TIMEOUT` (`replay_mismatch`).

**PoC runner:** `verilog_eval_demo/formal_poc.py` (schema `formal_poc/v2`) adds the fixture byte
check and the Yosys-independent pre-checks, under their own 120 s budget, then calls the
verifier.

**Result:** 12 records (2 modules × 3 controls × 2 runs), all correct:

| Control | `mux4to1` | `gray2bin` | Expected answer established beforehand by |
|---|---|---|---|
| byte-identical positive | `EQUIVALENT` ×2 | `EQUIVALENT` ×2 | SHA-256 equal to the reference |
| semantic-rewrite positive | `EQUIVALENT` ×2 | `EQUIVALENT` ×2 | SHA-256 differs from the reference, plus exhaustive iverilog equality (2^19 / 2^4 vectors) |
| negative counterexample | `COUNTEREXAMPLE` ×2, replay ✔ | `COUNTEREXAMPLE` ×2, replay ✔ | hand-derived witness shown to differ in iverilog |

- **Semantic rewrites** (hand-written, structurally different; the elaborated cells differ):
  - `mux4to1`: continuous-assign 2:1 mux tree plus `{WID{e}}` AND mask, replacing
    `always`/`case`/if-else (`$pmux $eq $logic_not $mux` → `$and $mux`);
  - `gray2bin`: MSB-first XOR recurrence `bin[k] = bin[k+1] ^ gray[k]`, replacing per-bit
    reduction XOR (`$reduce_xor` → `$xor`).
- **Negatives:**
  - `mux4to1` with `s=01`/`s=10` swapped: counterexample `s=10`, 0000 vs 0001;
  - `gray2bin` with reduction XOR → OR: counterexample `gray=1001`, 1110 vs 1111.
- There were zero `UNKNOWN/TIMEOUT` results, and verdicts were consistent across runs.
  **The three-control gate PASSED.** The gate requires consistent verdicts, not identical
  counterexamples.
- *Exploratory only, not gate evidence and not in the records:* one-off scratch probes of the
  fail-closed paths (interface mismatch, inferred latch, syntax error, wall timeout), and a check
  that the exhaustive pre-check does distinguish the negative fixtures.

**Complete only for the validated narrow scope: small combinational RTL with 2-valued semantics**
(approved as D-49). Every limitation still applies:
- **No sequential designs.** 12 of the 20 pilot modules are sequential, and there's no tool
  decision for them.
- **No X/Z semantics.** The proof and the replay are 2-valued.
- **The reference RTL is not a proven specification.** It is reference RTL for validating the
  checker.
- **Larger designs are untested**, and the solver-timeout path has only been unit-tested.
- **Mutation work is limited to the narrow D-50 pilot below.** No corpus collection, LLM calls or
  training have started. D-49 does not authorize sequential equivalence or full corpus collection.

## Narrow combinational mutation pilot — AUTHORIZED, run (D-50)

Plan, acceptance rule and results: `docs/mutation_pilot_plan.md`. This is a **feasibility pilot,
not a training corpus**. The OpenCores files remain reference implementations, not proven specs.
Verifier scope stays combinational and 2-valued. No LLM or stopping model is involved.

**How it works:**
- `verilog_eval_demo/mutation_poc.py` holds a declarative, source-pinned manifest. The golden
  SHA-256s equal the formal-PoC references, and a unit test checks this.
- Each edit must match an exact expected replacement count. Candidates must differ from the golden
  source and compile under iverilog.
- All formal judging goes through `formal_equivalence.check_equivalence`.
- A mutation is ACCEPTED only as a replay-confirmed `COUNTEREXAMPLE`. Everything else is REJECTED
  with a recorded reason.

**Result: 4/4 accepted, 0 rejected**

| Mutation | Counterexample | Golden → mutant |
|---|---|---|
| `OC26-mux4to1-CBP01`, `s=01`/`s=10` arms swapped | `s=10` | `z` 0000 → 0001 |
| `OC26-mux4to1-CINV01`, `if (!e)` → `if (e)` | `e=0, i0=0001` | `z` 0000 → 0001 |
| `OC22-gray2bin-OPSUB01`, `^` → `\|` | `gray=1001` | `bin` 1110 → 1111 |
| `OC22-gray2bin-OBO01`, `gray>>i` → `gray>>(i+1)` | `gray=1100` | `bin` 1000 → 0100 |

Two of the four reuse the formal-PoC negatives, and their candidates are byte-identical to the PoC
fixtures.

**Limits:**
- Four single-edit mutants on 4-bit modules aren't evidence about any bug population.
- How hard they are to repair is unmeasured.
- The rejection paths have been exercised only in unit tests; no real mutant was rejected.

**Still UNAUTHORIZED:** corpus collection, LLM calls, LLM repair trajectories, stopping-model or
other training, sequential equivalence, new modules, and syntax-error mutations.

## Formal-repair trajectory harness — dry run AUTHORIZED and tested (D-51)

Plan, policy, schema and isolation rules: `docs/formal_repair_poc_plan.md`.

**What it does:**
- `formal_repair_poc.py` runs `known mutant → repair attempt → compile → formal verifier →
  counterexample feedback → next attempt or terminal` for the four accepted D-50 mutants.
- Golden RTL reaches only `check_equivalence()`.
- Prompts carry only the module name, the latest candidate and bounded verifier feedback, and are
  isolation-checked before any call.

**Fixed temporary policy:** `revise_latest`, at most 3 repair attempts, stop on `EQUIVALENT`.
This is a trajectory-collection cap, not the learned stopping policy or a baseline.

**Terminal rules (confirmed, D-51):**
- `SOLVED` / `REPAIR_BUDGET_EXHAUSTED` / `MODEL_OUTPUT_INVALID` / `VERIFIER_UNKNOWN`;
- a compile failure consumes an attempt but is repairable from compiler feedback;
- an interface or parameter change is `MODEL_OUTPUT_INVALID`.

**Provenance:**
- `--live` requires `--run-id`, and each run gets its own immutable
  `results/formal_repair_poc/<run-id>/` (`config.json` written before any call, plus
  `trajectories.jsonl`) and `external_sources/formal_repair_poc/<run-id>/`.
- Existing output is refused, never appended to.
- `--live` also requires a **clean tracked worktree**. Modified, staged or deleted tracked files,
  or an unreadable git status, refuse the run before anything is read or created. Untracked files,
  such as the ledger-inspection `.ndjson`, are ignored. Commit the harness itself before any live
  run: an untracked harness would pass the guard, but HEAD wouldn't contain it.
- Every record carries `run_id`.
- Seeds exclude the run ID, so repeated runs isolate model/server variation.

**Status:** one live feasibility run completed (user-reported, D-62); four model calls and
twelve records were written on NSCC. Raw artifacts are not yet copied to this local checkout.

**First live pilot pre-registered (D-52), on NSCC/A100 only:**
- job `nscc/run_formal_repair_poc.pbs` (1 GPU, 16 CPUs, 110 GB, 2 h);
- run ID `qwen25coder7b-t0-poc-r1`: the four D-50 mutants, one trial each, `qwen2.5-coder:7b`,
  temperature 0.0, the 3-attempt cap;
- it's a feasibility run, not an estimate of model quality or stopping-policy performance.

Before any LLM call the job fails closed on:
- a dirty tracked checkout;
- missing `python3`, `yosys`, `iverilog`, `vvp` or `ollama`;
- existing output for the run ID;
- gitignored inputs that differ from the committed records;
- the 12-control formal gate not passing on NSCC's own tools (run in a temporary copy of the
  working tree);
- the model not being installed.

**Original submission failed before any model call (D-53); environment-remedy history:**
- Job `25637270.pbs101` stopped at step 1 with `PREFLIGHT FAILED: not inside a git checkout`.
- That was before `module load`, any output directory, the formal gate, or `ollama serve`, so
  nothing was created for run ID `qwen25coder7b-t0-poc-r1`.
- The same checkout (`~/verifiable-stopping-formal-pilot`, git 2.43.7) works on the login node.
- **D-54's PATH explanation is REFUTED (D-55).** On a compute node, git was not found before or
  after appending `/usr/bin:/bin`, and both git checks exited 127. **git is not usable in the
  default compute-node environment.** Job `25639157.pbs101` then confirmed that
  Miniforge/`vlsi` alone does not provide Git either; both modules/environment activation
  succeeded but the Git checks still exited 127.
- **The login node lists `git/2.39.2` via `module avail git` (reported by the user).** The runner
  now loads that exact module before the first Git check and checks Git again after activating
  `vlsi`, so the Python provenance guard inherits it. **Confirmed by CPU job
  `25678829.pbs101` (user-reported output, D-57):** Git resolved to
  `/app/apps/git/2.39.2/bin/git`; repository discovery and clean tracked status both exited 0
  after conda activation. The diagnostic's only missing runner tool was `yosys`.
- `module avail yosys` listed no site module. The user's conda-forge search listed
  `yosys=0.69=py311h8e178e3_0`. **D-58 selects this exact package for an isolated environment**
  at `/home/users/ntu/dave0015/.conda/envs/ureca-yosys-069`, not an update to `vlsi`.
  Both PBS scripts append that environment's `bin` directory without activating it; the
  existing Python/Icarus selection is preserved and a shadowing Yosys is refused.
- **Installed and starts on the login node (user-reported, D-59):** the reviewed dry-run
  selected the new environment only; the conda transaction completed. Running its absolute-path
  `yosys -V` printed `Yosys 0.69+ (git sha1 9f09efcdb-dirty, Release, GNU ...)` (full literal
  string in D-59). This is a different build from the laptop's Homebrew binary.
- **Compute-node readiness CONFIRMED (user-reported, D-60):** CPU job `25679008.pbs101`
  printed `DIAGNOSTIC: READY`. Git discovery and clean tracked status exited 0; Python/Icarus
  remained selected from `vlsi`; the isolated Yosys resolved correctly and `yosys -V` exited 0.
  This is startup/lookup evidence, not a formal proof or confirmation of model weights.
- **Launcher version-logging fix (D-61):** local Icarus 13 reproduced exit 141 from
  `iverilog -V | head -n 1` under `pipefail`. The runner now captures the full output and then
  selects the first line with Bash; a failed version command still refuses preflight.
  Three executable-block regression tests and a real local Icarus check cover the fix.
- **One narrow retry completed (user-reported, D-62):** after pulling `3f10e66`, the user
  confirmed no active jobs and both run-ID directories absent, then submitted
  `25679126.pbs101`. All input hashes passed and the NSCC formal gate passed 12/12 before the
  model ran. The selected model was present (`qwen2.5-coder:7b`, reported model ID
  `dae161e27b0e`). Live execution exited 0 after 19 s on an A100-SXM4-40GB.

**Live outcomes (one trial per mutant):**
- `OC26-mux4to1-CBP01`: `MODEL_OUTPUT_INVALID`, one repair call;
- `OC26-mux4to1-CINV01`: `MODEL_OUTPUT_INVALID`, one repair call;
- `OC22-gray2bin-OPSUB01`: `SOLVED`, first repair;
- `OC22-gray2bin-OBO01`: `SOLVED`, first repair.

The summary reports 1,849 input tokens, 626 output tokens and twelve JSONL records (eight
attempt records include the four starting mutants; there were only four model calls).
Remote outputs are `results/formal_repair_poc/qwen25coder7b-t0-poc-r1/{config.json,trajectories.jsonl}`;
prompts, responses and verification artifacts are under the matching `external_sources/` directory.
These files have not yet been copied locally. The user subsequently pasted the two rejected
attempts' diagnostic fields and both actual responses (D-63): extraction succeeded, and both
formal records report `interface_mismatch`. The model changed every data port and `z` from
`[WID:1]` to `[WID-1:0]` (width 4 unchanged, offset 1 to 0). The scope guard rejected each
candidate before the SAT logic proof. By comparison with the pinned source/mutation records,
the `CBP01` response also retains the swapped `01`/`10` branches, and the `CINV01` response
retains the inverted `if (e)` condition. These are code-inspection observations, not new
formal verdicts; immutable records and their terminal labels are unchanged. The actual live
prompts and counterexample feedback have not yet been inspected. No trajectory used multiple
repair calls, so useful continuation-value evidence remains unshown. The tiny, deliberately
selected pilot is not a performance estimate or evidence of useful learned stopping.

**Immediate next step:** inspect the saved live prompt/feedback read-only and preserve/retrieve
the raw evidence, then review a scoped follow-up. Possible changes to discuss are clearer
preservation of exact port ranges and bounded repair of an invalid interface using its
diagnostic, not relaxation of the verifier contract or automatic source correction. Neither
change is implemented or selected. No automatic resubmission, output overwrite, policy change,
corpus-scale collection or model training is authorized by this result.

**Known risk:** the starting mutants keep the OpenCores file header, a public-source
contamination risk. Not mitigated.

## Other decisions requiring user input

1. **Review a scoped follow-up after invalid-output diagnosis (D-63):** both interface violations
   and the retained logic bugs are understood from the pasted records/responses. Inspect the
   actual live feedback before selecting any prompt or terminal-policy change. Preserve the
   completed run and never reuse its ID. A clearer prompt and retrying an interface violation
   within the existing budget are proposals only; do not weaken the verifier or claim either
   will repair the bugs.
   Any additional live run, policy change, widening of the mutation pilot or sequential-module
   equivalence needs review and a new decision. Stopping effectiveness still needs a small
   controlled evaluation before training; this feasibility run does not measure it.
2. **Per-role models** — ACE-RTL uses a stronger Reflector than Generator.
   `role_model_map` already supports it; currently both are the 7B.

## Formal-gated combinational pilot IMPLEMENTED (D-80); checker audit RUN (D-77)

- **Contract (pilot, not frozen):** Icarus on the task's pinned sampled testbench gives feedback and
  measurements; **success = Icarus PASS and Yosys EQUIVALENT on the same candidate**; Yosys runs on every
  compiled candidate; an Icarus pass rejected by Yosys gets fixed notice `formal-reject-notice/v1` and the
  run continues; unresolved Icarus passes and checker disagreements halt the run.
- **Built:** `formal_gate.py`; `run_ace_loop --success-gate formal --problems-dir ...` (default path
  unchanged, proven against a golden fixture from the unmodified code); gate record contract
  `formal_gate/v1` (schema VERSION still 3); guarded progress rule in `ace/context.py`; adapter
  `stopping_dataset` v3 (`success_definition` explicit). `docs/formal_gate_proposal.md` §11.
- **Tests (Mac, real tools; user-reported, run by Codex):** 18/18 formal-gate tests passed, none skipped,
  including the real Yosys/Icarus gate test; 39/39 package tests passed with no skips; all three v2 package
  validations passed; full suite 505 tests, no failures, one skip (scikit-learn absent). The gate has run
  with real tools on the Mac; it has not yet run with a live model or on NSCC.
- **Checker audit `audit-r1`:** exhaustive Icarus and Yosys agree on all 10 pairs (`docs/checker_audit.md`).
- **Task packages v2 (D-81, D-82, `docs/task_packager.md`):** `oc26_mux4to1`, `oc22_gray2bin`,
  `oc02_bitscan` in gitignored `external_sources/task_packages/v2/`; shared binary-input scope in every prompt.
  all three v2 packages passed real-tool validation on the Mac (`results/task_packages/*_v2_validation_r1.json`).
  Description review: see D-83/D-84 (AI technical review authorises the pilot).
- **Real-tool validation DONE (laptop, Codex, user-reported):** 39/39 package tests, no skips; all three v2
  packages passed; bitscan W2/W3 passed sampled Icarus and were caught by Yosys. Codex approved the three
  descriptions for this pilot (AI technical review, not human certification; `task_specs/description_reviews.json`).
- **Pilot batch A PREPARED, NOT SUBMITTED (D-83, `docs/pilot_batch_a.md`):** 3 tasks x seeds 0-2 = 9
  formal-gated runs via `nscc/run_pilot_batch_a.pbs`; lock, transfer bundle, preflight, report and adapter
  validation built; scripted nine-run batch passes offline. Needs: review, commit and push, transfer, then
  `qsub -v BATCH_ID=pilot-a-r1,EXPECTED_COMMIT=<sha>,EXPECT_MODEL_DIGEST=<digest> nscc/run_pilot_batch_a.pbs`
  (D-84: records carry the external task identity; reviewed commit and model digest required). Pipeline
  validation only; not a GBT dataset.
  Nothing collected or fitted.

- **pilot-a-r1 RUN (user-reported); bitscan incompatibility DIAGNOSED (D-86, proposal for review):** the
  three unresolved runs had Icarus-passing bitscan candidates using SystemVerilog `break`, which Yosys cannot
  elaborate; censored `success_gate_unresolved`, preserved, not relabelled. Results directory not yet on the
  Mac. Proposed: language contract + `language_reject` (gate v2), package v3, batch `pilot_batch_a2`;
  `docs/language_contract_proposal.md` (tightened in D-87: lint is the only source of language feedback;
  unexplained Yosys failures stay unresolved; policy exclusions beyond the probe). Mac probe done; NSCC probe
  pending.
- **pilot-a-r1 RESULTS RECORDED (D-88, `docs/pilot_batch_a_results_r1.md`):** mux4to1 3/3 proved at candidate 1;
  gray2bin 1/3 solved, 2 action-exhausted; bitscan 3/3 censored (`break`); 0 formal rejections; 56k tokens.
  Real candidates pinned as fixtures; causes in `results/ace/pilot_batch_a/diagnostics/pilot-a-r1/`; batch unchanged.
- **Pilot language restriction APPROVED; NSCC probe and Git evidence list PREPARED (D-89, `docs/pilot_a_r1_evidence.md`):**
  NSCC probe DONE (12/12 verdicts match the Mac).
- **Restricted-language contract IMPLEMENTED; pilot_batch_a2 PREPARED, NOT SUBMITTED (D-90, `docs/pilot_batch_a2.md`):**
  `rtl_language/v1` + `formal_gate/v2` + package v3; language rejects consume an attempt, get a factual notice,
  are never progress or functional failures; unexplained tool errors still halt. Suite 538 run, 33 skipped, OK.
  v3 reviews recorded and Mac real-tool tests passed (D-91). Needs: two commits (C1 code, 48 paths -> NSCC; C2 A1 evidence, 54 paths, no candidate sources, D-92),
  bundle transfer with `nscc/update_pilot_checkout.sh` (not git pull), then `pilot-a2-r1`.
- **pilot-a2-r1 RUN and REVIEWED (D-93, `docs/pilot_batch_a2_results_r1.md`):** job `25840839.pbs101` at `2d89ee8`:
  8 solved, 1 cap, 0 unresolved; 31 of 58 candidates were language rejects (bitscan only); 2 formal rejects caught
  an Icarus coverage gap (bitscan vectors never exercise output bits 0-4); 2 replay timeouts were the candidate
  replay, not SAT (verdicts stay UNKNOWN). 49 labelled states from 2 tasks / 2 projects; all 19 negatives from one run.
  Raw batch inventoried (1,206 files) and unchanged. PROPOSED: fixes F1-F5, offline re-check of the 84 recorded
  candidates, then 40-task packaging and a 40 x 2 collection batch. Next: the Mac replay probe, then review of F1-F5.
- **Checker v2 / gate v3 / package v4 IMPLEMENTED (D-94, `docs/checker_v2_package_v4.md`):** replay budget (`replay_timeout`),
  Yosys structural check (`unsupported_structure`, not a functional verdict, no notice), `vector_rule/v1` directed + v3 random
  vectors, adapter v5 phase/duplicate diagnostics and pooling guard; D-93 counterfactual wording corrected. Offline suite 590/38
  skipped OK. PENDING on the Mac: real-tool tests and `candidate_recheck.py --recheck-id recheck-d94-r1` over the 84 saved
  candidates (no model). Then sourcing for the proposed >= 40-task, >= 12-project collection.
- **recheck-d94-r1 DONE (Mac) and reconciled; source audit r1 and first 10 packages PREPARED (D-95):** recheck 70 unchanged + 14
  expected; the 2 unexpected gray2bin changes are multiply-driven candidates whose confirmed counterexamples checker v2 withholds by
  design (`docs/recheck_d94_r1.md`). Source audit: 18 eligible-pending tasks / 11 projects / 2 sources vs targets 40 / 12 (short;
  nothing relaxed; `docs/source_audit_r1.md`). First 10 tasks specified and packaged (v4); admission checks pending on the Mac.
  Proposed: 10 x 2 first batch, GBT readiness check (`fit_readiness.py`), isolated scikit-learn venv (`docs/first_collection_plan.md`).
- **collection_b1 PREPARED, NOT SUBMITTED (D-96, `docs/collection_b1.md`):** 9 Mac-validated tasks x seed 0 under package v4 /
  formal_gate/v3 / rtl_language/v1, cap 20; lock 4b5f5fcf, bundle 47f899ce; runner `nscc/run_collection_b1.pbs`; AI self-review of
  descriptions recorded as not independent. ot_ascon_sbox excluded (Yosys ROM inference -> false scope_violation; fix proposed).
  Launch needs: commits C3 (main + cherry-pick onto pilot-a2-launch as collection-b1-launch) and C4 (main only), bundle transfer with
  `update_pilot_checkout.sh` (FROM_COMMITS=C1, EXTRA_INVENTORIES=A2), unbundle, qsub.
- **ROM false-refusal FIXED before launch (D-97, `docs/checker_v3_package_v5.md`); collection_b1 moved to it, NOT SUBMITTED:**
  checker formal_equivalence/v3 (= v2 with Yosys `proc -norom`), formal_gate/v4, package v5 (= v4 prompts/vectors; only the
  gate checker differs). v1/v2/v3-gate behaviour and the VerilogEval default unchanged (golden passes). collection_b1 = same 9
  tasks, seed 0, package v5 / formal_gate/v4; new lock 2f5d07d1, bundle bafea8c2 (D-96 ones superseded, unused, moved to
  `_to_delete`); reviews still bind (identical prompt bytes). Offline suite 653 / 51 skipped OK. PENDING on the Mac (Codex,
  `docs/collection_b1.md` §7a): `proc -norom` on Yosys 0.69, real-tool tests, recheck-d97-r1 vs recheck-d94-r1 (prediction 84/84
  identical), v5 validation of 13 packages incl. ot_ascon_sbox, source-audit tools under v3. ot_ascon_sbox stays out of b1.
- **Mac evidence for D-97 recorded; update-script root guard fixed (D-98):** 30/30 checker-v3 tests; 13/13 v5 packages (ascon 4/4,
  validated, NOT added); recheck-d97-r1 84/84 identical to d94-r1, 0 unexpected; PRESENT-SBOX now ok under v3; inventories OK;
  bundle bafea8c2 reproduced. Mac Yosys is `0.69+post` (143eb14), so NSCC's `-norom` is still to be seen in preflight. The 5
  `test_update_checkout` failures: `pwd` (logical, /var) vs git top level (physical, /private/var); now compared with `pwd -P`,
  subdirectories still refused, 12 tests (5 new). Next: Mac rerun of that test file, then commits C3/C4 when authorised.
- **collection_b1 READY TO COMMIT, NOT SUBMITTED (D-99):** Mac final suite 658 tests, 0 failures, 1 skip. Final lists:
  C3 55 files (code, tests, specs, docs; no results/) -> main, then cherry-picked as collection-b1-launch for NSCC; C4 83 evidence
  files -> main only (server logs excluded). Launch path rehearsed on scratch clones: fast-forward from C1 with both batches intact;
  main-based commit refused. Estimate ~0.15-0.29 M tokens, 10-25 min on one A100. Next: §7 of `docs/collection_b1.md` when authorised.
- **collection-b1-r1 RAN (job 25869811) and REVIEWED (D-100, `docs/collection_b1_results_r1.md`):** 7 solved, 1 cap (qadd), 1
  censored (prioritythermometer: Yosys cannot unroll a data-dependent loop limit; kept censored). 29 labelled states from 3 runs; GBT
  not ready (3/6 projects; 2 and 1 runs with positive and negative states, of 10 needed). qadd failures largely from an ambiguous sentence
  (labels unchanged). Next: Mac loop probe; then decide collection_b2 (10-12 new tasks, same contract) and source audit r2.
- **collection_b2 PROPOSED; audit r2 screened offline (D-101, `docs/collection_b2_plan.md`):** loop probe on the Mac: only the fully
  rewritten V3 proves; the `i = 8` exit is read differently by Yosys and Icarus (replay caught it). Audit r2: 18 declared, 8 eligible,
  4 parameter-configured, 6 excluded. b2 proposal: 12 tasks (arithmetic, comparison, shift, checksum, 2 S-boxes; no encoders).
  Awaiting decisions on parameter-configured tasks, the ice-chips licence rule and the list; then Mac r2 tools.
- **collection_b2 FIXED at 6 tasks and PREPARED (D-102):** ot_ascon_sbox, present_sbox, ot_hamming_enc22, ot_hamming_dec22,
  cvw_clmul, cvw_comparator16 (WIDTH 16 declared). Same contract as b1; cap 4 per project across b1 and b2. Specs, scope-checked
  descriptions, AI reviews (not independent) and v5 packages are ready. Mac package validation is pending; no runner, lock or bundle yet.
- **b2 Mac validation: 4/6 passed; Hamming end-label bug FIXED (D-103):** the renamer now also renames `endmodule : <old>`; only the
  two Hamming packages change, now in `v5_collection_b2_r2` (the old build is kept; all earlier packages are byte-identical, tested).
  Validation always writes a report. Pending: Mac validation of the two Hamming packages.
- **collection_b2 LAUNCH-READY, NOT SUBMITTED (D-104, `docs/collection_b2.md`):** all 6 packages are validated on the Mac; the batch
  settings use b1's exact contract; lock f8394706, bundle a36f2378, runner `nscc/run_collection_b2.pbs`; scripted 6-run test OK.
  C5 (31 code files) goes to main and collection-b2-launch; C6 (59 evidence files) to main only. The NSCC update was rehearsed with
  A1, A2 and b1 intact. Next: commits, push, bundle, transfer, update, unbundle, qsub (each authorised).
- **collection_b3 Mac-validated; launch setup prepared (D-105, D-106):** four tasks from four projects;
  corrected packages in `v5_collection_b3_r2`. The SHA-256 wrapper explicitly maps public `K_val` to source `K`.
  All four real-tool package validations pass. Runner, lock and 24-file input bundle are prepared;
  same collection policy as b1/b2. No B3 live model call or NSCC submission yet.
  See `docs/collection_b3.md` for launch procedure and `docs/b3_port_mapping_fix.md` for the fix.


- **B3 submitted; B4 prepared and Mac-qualified (D-107):** B3 job `25934993.pbs101` was confirmed submitted;
  its latest pasted state was queued. Eight new B4 tasks pass all real-tool package checks.
  B4 has a runner, lock and 48-file input bundle; no B4 live model call or submission yet.
  Use a separate NSCC checkout so B3's expected commit is preserved. Hold jt12/jt51 together
  as the jotego family in future GBT testing. Details: `docs/rolling_pool_r4.md`.

- **B5 launch prepared (D-109):** seven new r5 tasks, same model/repair/checker contract as B1–B4,
  one run each at seed 0. Canonical packages preserve validated prompt/reference/test/gate bytes.
  A 42-file input bundle and runner are ready; NSCC deployment will use a separate B5 checkout.
  No B5 live histories or submission yet. Related-source grouping is recorded in
  `task_specs/source_families.json` for later fits. Details: `docs/collection_b5.md`.

- **B5 setup retry (D-110):** first attempt stopped before submission on an inherited branch-name
  collision. Helper fixed and regression-tested; retry uses a fresh `verifiable-stopping-b5-r2`
  checkout and leaves the partial folder intact. Same 42-file inputs and collection policy.

## Exact recommended next step

**Superseded (14 December 2026): see "State as of 14 December 2026" at the top. The list below is the October record.**

1. ~~Tag `baseline-v1` and push it.~~ **Done** — `baseline-v1` and `legacy-fixed-ladder` are both
   tagged and present on `origin`. Unaffected by D-46.
2. **CVDP/ResBench compatibility pilot** (Unresolved problem #2; protocol
   `docs/learned_stopping_evaluation_protocol.md` §2.2): confirm whether CVDP and ResBench emit
   anything equivalent to VerilogEval's `Hint:` lines, since `extract_features.py`'s
   `failure_signature()` is parsed entirely from that grammar. This is now an **evaluation-panel**
   compatibility question, not a training-transfer question (D-46) — run the proposed 5-task-per-suite
   pilot before freezing the proposed 10-task-per-suite evaluation panel.
3. ~~Golden-RTL source-selection audit.~~ **Done** — `docs/golden_rtl_source_audit.md` (D-47):
   OpenCores selected for the pilot (confirmed accessible today); VerilogDB deferred (dataset
   access unresolved). Not a final full-corpus source decision.
4. ~~OpenCores compilation/interface feasibility audit.~~ **Done — target MET.**
   `docs/opencores_pilot_manifest.md`: 38 candidates screened across 22 distinct official
   OpenCores projects over three bounded rounds (19 candidates / 12 projects, then +11 / +6,
   then a final +8 / +4 prioritising Arithmetic Core and System Controller leads) — interface +
   dependency inspection, iverilog compile/interface check only, no mutation, no
   formal-equivalence tool, no LLM calls throughout. Result: **18 fully eligible, 2
   parameter-configured eligible** (compile only with an explicit non-zero parameter override —
   any future use needs a fixed wrapper/config; not independently compilable as shipped), **2
   licence-pending** (clean compile, but a file-header LGPL/project-level-BSD conflict excludes
   them from the count, per the pre-declared rule), **16 rejected** (tied most common reasons,
   4 each: confirmed `iverilog` compile failures on real downloaded source, and no declared
   license; full breakdown in the manifest's "Final summary"). **Combined usable (fully +
   parameter-configured): 20 of 20 — target MET.** Screening stopped immediately on reaching 20,
   per the pre-declared stop rule, using 38 of the maximum 49 candidates allowed. OpenCores
   supplied a complete pilot set under the pre-declared rules without relaxing license,
   dependency, vendor-IP, or compile requirements — so "select and audit a new source" is **not**
   triggered. The compilation/interface feasibility work itself is **done** — that is exactly
   what this 38-candidate screen was (`docs/opencores_pilot_manifest.md`), not a future task.
4a. ~~Formal-equivalence proof of concept.~~ **COMPLETE for the validated narrow scope** (small
   combinational RTL, 2-valued semantics; D-48 tool, D-49 approval; see the section above and
   `docs/formal_equivalence_preflight.md`). The reusable verifier `formal_equivalence.py` passed
   the three-control gate on `mux4to1` and `gray2bin`.
4b. ~~Narrow combinational mutation pilot.~~ **Authorized and run (D-50)**: 4/4 mutations accepted
   as replay-confirmed counterexamples (`docs/mutation_pilot_plan.md`).
4c. ~~Formal-repair harness (dry run).~~ **Authorized and tested (D-51)**
   (`docs/formal_repair_poc_plan.md`).
4d. **First live feasibility pilot completed (user-reported, D-62):** original submission
   `25637270.pbs101` failed before model calls; reviewed retry `25679126.pbs101` at `3f10e66`
   passed the NSCC formal gate and exited 0. Two verified repairs, two invalid outputs,
   four repair calls, 19 s live execution. Both invalid outputs are diagnosed (D-63): changed
   port indexing, with original logic bugs still present by code inspection. **Immediate next
   step:** inspect the saved prompt/feedback, retrieve raw artifacts and review a scoped
   follow-up. No further live retry is authorized.

   Still no corpus-scale collection, learned stopping controller or model training.
5. **Build the training corpus** per D-46/D-47 and `docs/learned_stopping_evaluation_protocol.md`
   §1, once a further explicit decision authorizes moving past feasibility screening: the
   selected golden-RTL source (the 20-module OpenCores pilot set) plus a controlled
   mutation engine (only the narrow D-50 pilot exists; no corpus-scale engine) and
   formal-equivalence judging (combinational: Yosys 0.69,
   D-48, validated for the narrow scope, D-49; sequential: no tool chosen).
   VerilogEval, CVDP, and ResBench are **not** used for this corpus — they stay evaluation-only. A
   genuine **held-out repository/project split** governs training/dev (§1.5 of the protocol), the
   same leakage discipline as D-08's problem-level split, one level up. The D-43 k=3 protocol
   governs the *evaluation* that follows collection, not collection itself.

Harness status otherwise unchanged: the (now v3) schema contract holds against live records, every
seed re-derives from its provenance, **232 tests pass**.
