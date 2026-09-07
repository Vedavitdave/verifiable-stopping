# Current state

**Single source of truth for where the project stands. Replace stale content here
rather than appending history** — durable decisions live in `docs/decision_log.md`.

**Updated:** 2026-09-07 · **14 commits ahead of `origin/main`** (not pushed)
**Trajectory schema v2 · seed scheme v2 · 209 tests passing**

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
  from the last action, and never decreases. Each rung's entry action runs once.
- **Action exhaustion** — a duplicate is caught at *generation* time and routed to an
  unused action; at the top rung it gets one diversity retry (fresh seed, bounded
  temperature bump) before `top_action_exhausted_repeat`. A duplicate is never
  written, compiled, simulated or reflected on.
- **Configurable termination** — `saturation` (default, N=5 non-improving) / `fixed`
  (legacy) / `stop_on_repeat` / `learned` (reserved). Stop-on-PASS and a hard safety
  cap apply regardless of policy.
- **Context evolution** — versioned, audited (`ContextDelta` records what was
  retained/compressed/dropped and why), bounded to the model while full history stays
  on disk. A reflection enters as a *hypothesis* and is only promoted to *confirmed*
  by measured improvement.
- **Schema frozen at v2** (`ace/schema.py`) — required/optional field sets for
  iteration records, terminal records, context, telemetry, decisions, generation
  attempts and seed provenance, asserted in tests *and* against live records.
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
verilog_eval_demo/tests/        test_ace_{metrics,context,coordinator,ladder,loop,
                                exhaustion}.py  test_schema_contract.py
                                test_terminal_record_consumers.py
                                test_benchmark_integrity.py  benchmark_manifest.json
docs/                           ace_harness.md  feature_extraction.md
                                code_delta_probe.md  waveform_rung_prototype.md
```
`*` only to make `MODEL`/`OLLAMA_URL` env-overridable; defaults unchanged.
**Never modified:** `run_escalation_loop.py`, `verilog_eval_demo/problems/`.

## Tests and runs performed

- **192 tests passing** (59 pre-existing + 133 new), including sha256 integrity over
  all **312** official `_test.sv`/`_ref.sv` files.
- **Offline smoke test** — real iverilog v12, real testbench, replayed candidates.
- **Three live validations** on Qwen2.5-Coder-7B via Ollama. Latest
  (`--hard-cap 12`): all 21 checks per problem, frozen v1 contract verified against
  live records.
- Legacy corpus re-extracts to **exactly 6,313 rows** — no regression.

## Measured results

Live validation on Qwen2.5-Coder-7B, `--hard-cap 12`, **schema v2 / seed scheme v2**.
All 24 checks per problem passed, plus benchmark checksums.

| Problem | Iterations | Result | Termination | Tokens |
|---|---|---|---|---|
| Prob083_mt2015_q4b | 6 | best 0.318 | `top_action_exhausted_repeat` | 13,153 |
| Prob102_circuit3 | 9 | best 0.248 | `saturated(5>=5)` | 20,522 |

Rungs monotonic (`[0,1,2,2,2,2]`, `[0,0,0,1,2,2,2,2,2]`); each entry action once;
4 duplicate generations routed with **zero candidate slots wasted**.

**Seed scheme verified live:** 36/36 derived seeds re-derived exactly from their own
provenance, 36 distinct keys, no collisions. The diversity retry demonstrably works —
Prob102's retry produced a novel candidate at temperature 0.3 where the base attempt
had collided.

**These numbers are NOT comparable with any earlier run.** Seed scheme v2 samples
differently by design, so candidate hashes and pass/fail differ from the v1 smoke runs
for reasons that have nothing to do with policy quality (D-24).

---

## Unresolved problems

1. **Three seed regimes exist and must never be compared** — legacy (frozen),
   ACE schema-v1 smoke runs, and ACE schema-v2 onward. Only v2 runs are
   policy-comparable. `seed_scheme_version` identifies the regime on every record.
   *Seed confounding itself is now FIXED (D-23).*
2. **CVDP feature transfer, unverified.** Every feature in `extract_features.py` is
   parsed from VerilogEval's `Hint:` grammar. CVDP is a different harness and is not
   on disk. If it emits nothing equivalent, `failure_signature()` does not transfer
   and we would train on one observation space and evaluate on another.
3. **The 53% compute-saving figure does not reproduce** (35.4% by token accounting).
   Still quoted in `reflexion_results.md`, `literature_review.md`,
   `review_reconciliation.md` and the draft positioning statement.
4. **Single-process only.** ACE-RTL's parallel scaling (11.30 → 4.08 iterations at
   1.12× tokens) is a real gap, left as a designed extension point.

## Decisions requiring user input

1. **Exhaustion vs the "no unused action remains" principle — surfaced live.**
   Prob083 terminated with `top_action_exhausted_repeat` while it was still
   *improving* (`no_improvement_streak = 0`, best 0.318 reached on the final
   iteration). `repair_in_place` at rung 2 could not produce a novel candidate even
   with a fresh seed and +0.3 temperature — but `reason_then_generate` had been
   invoked only **once**, and under seed scheme v2 a second invocation draws a
   genuinely different sample. So the stated principle ("terminate only when no
   unused, meaningfully different action remains") and D-16 ("the top rung's entry
   action is not re-run", adopted on cost grounds) now conflict.
   Options: **(a)** keep as-is — exhaustion means the *steady* action cannot
   diversify; **(b)** allow one re-invocation of the top rung's entry action before
   exhausting; **(c)** make the diversity retry use the entry action rather than
   repeating the steady action. (b) or (c) honour the principle at the cost of one
   expensive call; D-16's concern was re-running it *every turn*, not once.
2. **`reset_after_no_improvement` is 2 by inheritance from the legacy ladder.** Should
   be chosen deliberately before collection.
2. **Per-role models** — ACE-RTL uses a stronger Reflector than Generator.
   `role_model_map` already supports it; currently both are the 7B.

## Exact recommended next step

**Decide the exhaustion question above (a/b/c).** It is the only thing that changes
the controller's behaviour before collection, and the live run showed it truncating an
improving trajectory. Everything else in the harness is validated: schema v2 contract
holds against live records, all seeds re-derive from provenance, 209 tests pass.

After that decision and `reset_after_no_improvement`, begin trajectory collection.
