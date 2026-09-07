# Verifier-Calibrated Process-Value Stopping for LLM Agents

**URECA Progress Brief** · Vedavit Dave · 7 September 2026

---

## 1. Research aim

An LLM agent working on a hard problem must repeatedly decide whether another attempt
is worth making. Stopping too early produces confident wrong answers; continuing past
the point of progress wastes compute for nothing. The long-term aim of this project is
an **explicit process-value signal** — a learned estimate of whether further work is
worthwhile — combined with **verifier-calibrated termination**, so that the decision to
stop is checked against an independent verifier rather than the agent's own confidence.

## 2. What is now working

```
   Verilog specification
            │
            ▼
   Qwen2.5-Coder-7B agent  ──────────►  generates or repairs RTL
            │
            ▼
   Executable verifier  (VerilogEval testbench + Icarus Verilog)
            │                            compile / PASS / mismatch evidence
            ▼
   Reflection  (separate model call, structured diagnosis)
            │
            ▼
   Coordinator  ──►  chooses the next action, or stops
            │
            ▼
   Full trajectory log  (every evaluated candidate, reproducible)
```

Four points about this pipeline matter:

- **The domain is objectively checkable, not a toy simulation.** Correctness is decided
  by compiling and simulating the candidate against the benchmark's own testbench.
- **The verifier returns graded evidence**, not just pass/fail: compile errors with line
  numbers, and per-signal mismatch counts on functional failures.
- **The agent has four distinct actions** — generate, repair in place, restart from the
  specification, and reason-then-generate — rather than one repair operator applied
  repeatedly.
- **Every novel evaluated candidate is logged** with its full context, model-call
  telemetry and outcome, in a versioned schema.

## 3. Current baseline

What exists today is a **deterministic revision baseline**, not a learned value model.
Its behaviour is hand-written and fixed, and it serves as the control that any learned
controller must later beat.

It escalates in one direction only. Ordinary in-place repair continues while progress is
being made; when progress stalls, it restarts from the specification; if that also
stalls, it moves to reasoning-guided generation. It never falls back to a weaker
strategy.

It stops under four conditions: a **verified PASS**; **saturation**; **action
exhaustion**, when no untried strategy can produce a candidate that has not already been
evaluated; and a **hard safety cap** on total attempts.

> **Saturation** means a fixed number of consecutive evaluated candidates — currently
> five — have failed to improve on the best result so far, where "improve" is judged on
> a structured ranking (a passing design beats one that compiles and mismatches, which
> beats one that fails to compile) rather than on a single blended score.

## 4. Validation completed

- **The full loop runs live and end to end** against the real model and the real
  executable verifier — generation, verification, structured reflection, and coordinator
  decisions, on real benchmark problems.
- **Runs are reproducible by construction.** The trajectory schema and the seeding
  scheme are both versioned and enforced by automated contract checks. Seeds derive from
  a stable per-action key rather than from position in the run, so a change to the
  stopping policy no longer silently changes which samples the model draws — without
  this, two policies could never have been compared.
- **Duplicate candidates are detected before evaluation.** When the agent regenerates
  code it has already tried, that candidate is not compiled, simulated or reflected on;
  the coordinator routes to a different strategy instead. Cycling of this kind is the
  dominant failure mode in this domain.
- **A paired policy comparison behaved correctly.** Changing one coordinator rule
  produced runs with identical prefixes that diverged only at the point the rule applies,
  and the redirected action rescued one validation case that had previously terminated.
  **This validates the mechanism, not a solve-rate improvement**: the check covered two
  problems and one rescue, which is far too small to support any population-level claim.
- **214 automated tests pass**, including a checksum test confirming the benchmark's own
  testbench and reference files are never modified by the harness.

## 5. Current decision, and the feedback I am asking for

**One hand-written threshold in the baseline is still inherited rather than chosen:
`reset_after_no_improvement`, currently 2.**

It controls **when the baseline escalates to a more diverse strategy** — after this many
consecutive non-improving candidates, the agent stops repairing in place and restarts.
It is *not* the stopping threshold; the run continues after it fires. Saturation (5) and
the hard safety cap (20) are separate, fixed, and not under calibration.

**Planned calibration.** Before collecting the main trajectory corpus, compare the values
**1, 2 and 3** on a fixed, stratified 30-problem subset, holding everything else constant
— model, subset, base seed, temperature, saturation threshold, safety cap, verifier and
both schema versions. Each value writes to its own results directory, and the harness
refuses to write into an existing one, so the runs cannot be mixed. The outcome is a
single chosen value, frozen and recorded before any collection begins.

**My question for you:** is this the right calibration and freeze protocol to run before
committing to full trajectory collection — in particular, is the 30-problem subset an
adequate basis for fixing this threshold, and are the metrics to compare on
(tokens per solved problem, and solve count) the ones you would want to see?

## 6. Next milestones

1. **Run the calibration sweep and freeze the deterministic baseline.**
2. **Collect a clean trajectory corpus** under the frozen baseline.
3. **Train and evaluate explicit process-value stopping** against that baseline and the
   other stopping rules.
4. **Add verifier-calibrated termination** — the novel research layer, in which the stop
   decision is gated on an independent verifier rather than the agent's own confidence.

## 7. Scope discipline

> **Included now:** a verifier-backed revision baseline, and reproducible trajectory
> collection under a frozen schema.
>
> **Deferred:** a waveform-debugging action, the learned value model, the learned
> stopping controller, and the verifier-calibration experiments themselves.
>
> **Why in this order:** calibrating the baseline policy at the same time as introducing
> new tools or actions would confound the two. The baseline is fixed first, so that
> anything the learned controller adds later is attributable to the controller.
