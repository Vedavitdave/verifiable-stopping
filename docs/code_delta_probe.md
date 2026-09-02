# Does a progress signal exist in the candidate code?

**Date:** 2026-09-03 · **Code:** `verilog_eval_demo/code_delta_probe.py`
· **Output:** `results/code_deltas.jsonl` (4,453 edits) · **No GPU.**

## Why

`docs/feature_extraction.md` showed the verifier output barely moves across trials
(diverging signal set identical in 98% of runs). If a process-value model is to beat
the stop-on-repeat hash, the variance has to live somewhere else. This probe asks
whether it lives in the candidate code.

Novelty of a candidate = minimum token-level edit distance (1 − difflib ratio, on
`normalize_code` output) to **every** prior candidate in that run. `novelty == 0` is
exactly what the normalised hash calls a repeat, so novelty is the continuous
generalisation of the existing rule.

## 1. The code moves — unlike the verifier output

4,453 successive-candidate edits across the escalation corpus:

- **43%** are exact repeats (novelty = 0) — what the hash catches.
- **57%** are genuine edits, median novelty **0.059**, p90 **0.451**.

Contrast: the diverging signal set was identical in 98% of runs. **The dynamics are
in the code, not in the verifier text.** That is where a progress feature has to come
from.

## 2. Small edits are the productive ones — and this is backwards from intuition

Probability that a trial passes, by its novelty relative to all prior candidates:

| Novelty | n | This trial passes |
|---|---|---|
| exact repeat (0) | 1,920 | **0.0%** |
| near-repeat (<0.05) | 1,174 | **13.9%** |
| 0.05 – 0.20 | 691 | 4.2% |
| 0.20 – 0.50 | 478 | 5.9% |
| > 0.50 | 190 | 2.6% |

Two things fall out:

1. **An exact repeat never passes. 0 of 1,920.** The hash is a perfect trial-level
   negative predictor, which is why it is such a hard baseline.
2. **The relationship is non-monotonic and peaks just above zero.** A small targeted
   edit is 3–5× more likely to succeed than a large rewrite. Large novelty is
   thrashing, not exploration.

This **kills the "soft hash" idea** — stopping on near-repeats would discard the most
productive edits in the corpus. It replaces it with something better: edit size is a
real, non-monotonic signal, and it is *computable before the verifier runs*.

## 3. Reconciling the "saves 53%, loses 0" claim

`docs/reflexion_results.md` reports the stop-on-repeat rule saving 53% of compute at
zero solved cost. Recomputed here by re-hashing the candidate files on disk (the
original corpus predates the hash fields, so the trajectories carry no hash to reuse):

| Corpus | Token saving | Solves lost |
|---|---|---|
| `reflexion_full` (155 runs, the original) | **35.4%** | **0** |
| escalation, `latest` (622 runs) | 34.0% | 6 |
| escalation, `memory` (624 runs) | 40.2% | 14 |
| escalation, `escalate` (624 runs) | **20.4%** | **18** |

- **"Loses 0" replicates exactly on the corpus it was measured on.** The rule is real.
- **The 53% magnitude does not reproduce** — a straightforward token accounting gives
  35.4%. The original computation should be re-derived before the figure is quoted
  again; 53% may have been a share of trials 2–5 rather than of total compute.
- **"Loses 0" does not generalise.** On the larger escalation corpus the same rule
  costs 6 / 14 / 18 solves per arm.

## 4. The finding that matters: the hash and the ladder fight over the same trigger

All **18** solves that stop-on-repeat destroys in the `escalate` arm happen at **rung 1
or rung 2. None at rung 0.**

That is not a coincidence — it is mechanical. A repeated candidate is *already* the
escalation trigger (`repeated_candidate_hash`). So the same event carries two opposite
instructions:

> **"You are cycling — stop, you are wasting compute."**
> **"You are cycling — escalate, change strategy and try harder."**

Without a ladder, stopping on a repeat is free (0 lost). With a ladder, it costs 18
solves and saves only 20.4% instead of 34–40%. The two policies are in direct conflict
on the exact same observation.

**This sharpens the research question.** It is no longer "can a learned value model beat
a hash?" — a framing where the hash looks unbeatable because it is a perfect trial-level
negative predictor. It is:

> **On a repeat, should the agent stop or climb? The hash cannot tell these apart.
> A value model that can is worth its cost.**

That is a decision problem with a real trade-off, measurable on data already on disk,
and it is exactly the arbitration role Anupam described for the reward model.

## 5. Limitations

Counterfactuals are retrospective over stored trajectories, not live runs: a rule that
stopped earlier would have changed the prompts and therefore the continuation. Novelty
is token-level difflib on normalised text, not an AST diff — it will call a variable
rename a bigger change than it structurally is. Single model, single benchmark. The
pass-rate-by-novelty table conditions on a trial having been generated at all, so it
inherits the escalation policy's selection of which trials exist.
