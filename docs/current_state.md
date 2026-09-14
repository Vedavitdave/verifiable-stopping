# Current state

**Single source of truth for where the project stands. Replace stale content here
rather than appending history** — durable decisions live in `docs/decision_log.md`.

**Updated:** 2026-09-14 · **policy frozen** (D-33) · **`baseline-v1` BLOCKED (D-38)** · **cold-start hypothesis refuted (D-42)**
**Trajectory schema v2 · seed scheme v2 · 224 tests passing · harness validated**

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

- **224 tests passing** — `python3 -m pytest verilog_eval_demo/tests/ -q` →
  `224 passed, 9 subtests passed`. Includes sha256 integrity over all **312** official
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

## Two findings the sweep surfaced (both open)

1. **Inference is not bit-deterministic at temperature 0 (D-34) — now QUANTIFIED.** 10% pre-policy
   first-candidate disagreement (3/30), 17% unstable solve outcomes (5/30), solve-count spread ±1 over
   three runs. The seed scheme is correct; the variation is in the inference stack. Claims of exact
   reproducibility remain withdrawn and are not supported by any evidence we have.
2. **Prob089 is lost to a generation timeout, not the policy (D-35).** **Diagnosed, not patched** —
   `docs/prob089_diagnosis.md`. The single timeout is `verilog_pipeline.py:56`
   (`urlopen(..., timeout=300)`); the request never returned, so it is not a parser failure and not a
   server crash (later problems ran fine on the same server). The slowest of 926 successful calls in
   the sweep was 10.46 s, and no `num_predict` cap is sent, so the evidence points to runaway
   generation hitting the client timeout — which also explains why it recurs identically at
   temperature 0. Smallest safe repair: cap `num_predict` at 2048 (52% above the largest completion
   ever observed, so no successful call changes) and record `done_reason` in telemetry. Requires
   rerunning **Prob089 only, across all three arms** — not the full sweep.

## Other decisions requiring user input

1. **Per-role models** — ACE-RTL uses a stronger Reflector than Generator.
   `role_model_map` already supports it; currently both are the 7B.

## Exact recommended next step

**Choose k — the number of repeats per arm that every future comparison must use — and write it into
the evaluation protocol.** This is the only thing still standing between the project and corpus
collection. The floor it must absorb is measured: solve-count spread ±1 over four runs, 5 of 30
problems unstable, up to 5 discordant pairs between identical policies.

Then, in order:

1. **Fix Prob089** (`num_predict = 2048`, D-37 — confirmed by the audit's server log) and rerun
   Prob089 only, across all three arms.
2. **Begin trajectory collection** under the frozen baseline. Collection needs a fixed policy
   producing a corpus, not run-to-run determinism; the protocol above covers the evaluation that
   follows it.
3. **Tag `baseline-v1`** once the protocol is written down and Prob089 is repaired — the tag then
   means "frozen, and we know how much it varies", which is what it should have meant all along.

Harness status otherwise unchanged: schema v2 contract holds against live records, every seed
re-derives from its provenance, **224 tests pass**.
