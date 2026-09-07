# Current state

**Single source of truth for where the project stands. Replace stale content here
rather than appending history** — durable decisions live in `docs/decision_log.md`.

**Updated:** 2026-09-07 · **pushed to `origin/main` at HEAD** (calibration sweep staged, not yet run)
**Trajectory schema v2 · seed scheme v2 · 214 tests passing · harness validated**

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
                                progress_brief_2026-09-07.{md,pdf}  (supervisor brief)
nscc/                           run_ace_calibration.pbs   (new; sweep only, no NSCC job submitted yet)
verilog_eval_demo/              subset30.json            (stratified 30-problem calibration subset)
```
`*` only to make `MODEL`/`OLLAMA_URL` env-overridable; defaults unchanged.
**Never modified:** `run_escalation_loop.py`, `verilog_eval_demo/problems/`.

## Tests and runs performed

- **214 tests passing** — `python3 -m pytest verilog_eval_demo/tests/ -q` →
  `214 passed, 9 subtests passed`. Includes sha256 integrity over all **312** official
  `_test.sv`/`_ref.sv` files. (A bare `unittest discover` reports 206: it does not
  collect the eight function-style tests in `test_extract_features.py`. pytest is the
  project runner and is authoritative.)
- **Offline smoke test** — real iverilog v12, real testbench, replayed candidates.
- **Three live validations** on Qwen2.5-Coder-7B via Ollama. Latest
  (`--hard-cap 12`): all 21 checks per problem, the frozen **schema v2** contract
  verified against live records.
- Legacy corpus re-extracts to **exactly 6,313 rows** — no regression.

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
   on disk. If it emits nothing equivalent, `failure_signature()` does not transfer
   and we would train on one observation space and evaluate on another.
3. **The 53% compute-saving figure does not reproduce** (35.4% by token accounting).
   Still quoted in `reflexion_results.md`, `literature_review.md`,
   `review_reconciliation.md` and the draft positioning statement.
4. **Single-process only.** ACE-RTL's parallel scaling (11.30 → 4.08 iterations at
   1.12× tokens) is a real gap, left as a designed extension point.

## The one open baseline hyperparameter: `reset_after_no_improvement`

There are **three separate numeric limits** in the baseline; do not conflate them.

| Limit | Value | What it does |
|---|---|---|
| **`reset_after_no_improvement`** — *escalation* threshold | **2, by inheritance (open)** | after this many consecutive **evaluated candidates with no measurable improvement**, the deterministic ladder **climbs one rung** (`repair_in_place` → `reset_resample` → `reason_then_generate`). Purely internal; it never ends the run. `LadderPolicy.should_escalate`: `no_improvement_streak >= reset_after_no_improvement`. |
| **saturation N** — *stop* threshold | **5, fixed** | after this many consecutive non-improving evaluated candidates **anywhere in the run**, the run **stops** with `saturated(...)`. Not under calibration. |
| **hard cap** — *safety* limit | **20, fixed** | absolute ceiling on evaluated candidates regardless of policy; also not under calibration. A verifier PASS always stops immediately, above all of these. |

`reset_after_no_improvement = 2` is inherited from the frozen legacy ladder, not
chosen. Before main trajectory collection we run a **small pre-registered calibration
sweep** over `{1, 2, 3}` on the stratified 30-problem subset
(`verilog_eval_demo/subset30.json`), holding everything else fixed (model, subset,
base seed 0, base temperature 0.0, saturation N=5, hard cap 20, verifier, seed
scheme v2, trajectory schema v2). Script: `nscc/run_ace_calibration.pbs`. Each
threshold writes to its own directory
(`results/ace/calibration/<RUN_TAG>/reset_after_<k>/run`); `run_ace_loop.py` refuses
to write into an existing directory, so runs cannot mix.

This sweep exists to **choose and freeze one hand-written baseline value**. No
threshold is "best" until the runs exist and are read.

## Supervisor communication

`docs/progress_brief_2026-09-07.md` (source) and `.pdf` (2-page, for Yan Rui and
Aneesh) state the aim, what runs today, the deterministic baseline and its four stop
conditions, the completed validation, and the one open question — whether the
`{1, 2, 3}` sweep on the 30-problem subset is the right protocol for freezing
`reset_after_no_improvement`, and whether tokens-per-solved and solve count are the
right comparison metrics. The brief reports D-28/D-29 as **mechanism validated on
n = 2, 1 rescue** and makes no solve-rate claim; waveform appears only as deferred.

## Other decisions requiring user input

1. **Per-role models** — ACE-RTL uses a stronger Reflector than Generator.
   `role_model_map` already supports it; currently both are the 7B.

## Exact recommended next step

**Run `nscc/run_ace_calibration.pbs` on NSCC** (`qsub nscc/run_ace_calibration.pbs`
from the repo root), read the three `results/ace/calibration/<RUN_TAG>/reset_after_*/`
trees on tokens-per-solved and solve count, pick and freeze one
`reset_after_no_improvement`, record it in `docs/decision_log.md`, **then** begin main
trajectory collection. The harness itself is validated end to end: schema v2 contract
holds against live records, every seed re-derives from its provenance, policy changes
produce identical prefixes with divergence only at the point of action, and 214 tests
pass.
