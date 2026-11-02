# Why the GBTs stop early on Prob079 (and nearly on Prob131) — 2 November 2026

Diagnosis only. No remedy was implemented. No cutoff, retraining, new runs, model calls or reserved tasks.
Records, labels, models and prior results are unchanged.

## The short answer

The models learned a simple rule from their training data: **if no success has come by about attempt 8
(about 25–30k tokens), none will come.** In the 35 training histories that rule has no exceptions. Every
training task that succeeded did so by attempt 8. All 220 later training decisions are labelled "no later
success". So a GBT score near 0.02 is an honest summary of what the model has seen. It is not a bug in the
extractor or the bridge.

Prob079 breaks that rule. Its loop really is unproductive for about 15 attempts: the same near-miss code,
the same generic advice, and the same top-rung actions. Then one more resample of an action it had already
tried happens to be correct. The models cannot represent "keep resampling, it might still land", because
their training data contains no example of it.

## What happened in Prob079 (full table: `attempts.csv`)

The task is a 4-state one-hot FSM: next-state and output logic only, no clock. Representative run (repeat
2):

| Attempt | Action (rung, temperature) | Checker | Explanation (shortened) | Cumulative tokens | History score | History+text score |
|---:|---|---|---|---:|---:|---:|
| 2 | repair_in_place (0, 0.0) | next_state 22/200 wrong | fix transitions for A and D | 5.6k | 0.84 | 0.72 |
| 4 | reset_resample (1, 1.0) | 22/200 | — | 10.8k | 0.65 | 0.61 |
| 5 | reason_then_generate (2, 0.5): **top rung reached** | 141/200 | — | 14.2k | 0.66 | 0.64 |
| 7 | repair_in_place (2) | 22/200 | "match the transition table" | 19.8k | 0.16 | 0.18 |
| 9 | repair_in_place (2) | 80/200 | — | 29.4k | 0.06 | 0.09 |
| 10–11 | repair_in_place ×2 | 102/200, then the identical 102/200 | same advice (similarity 1.0) | 33–38k | 0.02 | 0.02 |
| 12–14 | retry, then 2 repairs | 3 compile failures | change declarations | 43–47k | 0.02–0.04 | 0.02–0.05 |
| 15–17 | retry, then 2 repairs | 80, 110, 110/200 | "review the transition logic" (repeated) | 52–55k | 0.02 | 0.02–0.03 |
| **18** | **reason_then_generate (2, 0.8), duplicate-triggered retry** | **pass** | — | 59.9k | — | — |

- **Near miss.** The attempt-2 code differed from the final answer in **one transition**: from state A with
  in=0 it went to B instead of staying in A. The loop never repaired that one transition. Later attempts
  wandered to 80–199 wrong samples.
- **What changed just before success.** Not a new action. The successful attempt was a fresh full rewrite
  at temperature 0.8: the same action already used at attempts 5, 8, 12 and 15. In repeat 1 it was an
  ordinary repair_in_place. The code from attempt 17 was rewritten as a one-hot ternary chain with the
  correct table.
- **Repeats are not independent.** All four repeats used seed 0. Repeats 2–4 produced **identical
  candidates** from about attempt 4 onwards (repeat 3 lagging by one attempt). So the "4 lost successes" are
  closer to **two** independent trajectories. Across all 30 development tasks:
  - 19 tasks have byte-identical candidate sequences in all four repeats;
  - 471/530 candidates in repeats 3–4 appear in repeat 2.

## Prob131 (contrast)

The problem asks for a top module built from sub-modules A and B. Scores at the last failed attempt were
0.158 (history) and 0.203 (history+text). Sequence in repeats 2–4:
1. compile failure: gate instances given port names;
2. compile failure, **"Unknown module type: ModuleA"**;
3. 38/200 wrong;
4. the same compile error again;
5. 38/200 wrong;
6. the compile error again;
7. **pass**.

- **Success came from a resample of an action already in use.** The passing attempt was again a
  top-rung reason_then_generate retry at temperature 0.8. The explanation had been specific and correct
  the whole time ("define ModuleA and ModuleB"). The text inputs did see this as a missing-definition
  compiler class.
- **Why the score collapses by attempt 6.** Repeated fresh rewrites cost about 4–6k tokens each (repairs
  cost about 2–3k). Cumulative tokens reach 23k by attempt 6, so the token "clock" runs fast.

## Which explanation does the evidence support?

| Possible cause | Evidence | Verdict |
|---|---|---|
| **Training has no late successes** | 0 later successes in 220 training decisions after attempt 8 (20 tasks). 0 above 40k tokens; 3 between 20k and 40k. All 15 solved training tasks succeed by attempt 8, within about 3 attempts of reaching the top rung. The other 20 run to the cap. | **Main cause (evidence)** |
| **The model leans on a token "clock"** | `cumulative_tokens` carries 76% of the history model's split importance (70% for history+text). Probe on Prob079 r2 attempt 10: replacing only the token count with its attempt-3 value moves the score from 0.022 to 0.69. Replacing the no-improvement streak changes nothing. | **Evidence for the mechanism.** Tokens act as a proxy for time spent, and are inflated by expensive actions (Prob131). |
| **Genuinely unproductive repairs** | Best checker result frozen at 22/200 from attempt 2 to 17. Generic, repeated advice (similarity up to 1.0). Near-identical code (smallest code change 0.0009). No higher rung left. | **True**, but not proof of hopelessness: a resample still succeeded. |
| **Missing information in our inputs** | The inputs do not record that the best attempt was one transition away, or that a fresh rewrite is "a new lottery ticket". But near-miss alone does not separate the cases: 3 other development tasks (Prob034, Prob127, Prob147) had a near miss and never succeeded (12 runs), and 2 training tasks with late near misses also never succeeded. | **Hypothesis**: weak by itself. |
| **Different success rule (formal vs testbench)** | In training, the formal gate changed no labels: 0 states fail formally while a later simulation passes. 15 states were censored for an unresolved gate. | **Not the cause here (evidence)** |
| **Different task mix** | Training tasks spend about 4.8k tokens per attempt, development tasks about 2.7k. Prob079 is a table-driven FSM; Prob131 needs sub-modules. Training tasks are single-module datapaths and decoders. | **Plausible contributor (hypothesis).** Different token scale and structure. |

## Would stopping block a useful escalation?

**No new escalation exists.** In all eight runs the ladder reached its top rung (2) by attempt 3–6
(max_rung 2; the waveform action is registered but not implemented). After that, the schedule only
alternates between:
- in-place repair at temperature 0;
- a duplicate-triggered fresh rewrite at temperature 0.8.

Every successful attempt used one of those already-used actions. Stopping costs further **samples**, not an
untried strategy. Development base rate: only 6 of 80 successful runs succeed after attempt 8 (Prob079 ×4,
Prob028 ×2).

## Remedies (at most two; neither implemented)

**1. Better training examples (recommended).**
- **What.** Collect additional runs of existing training tasks with **actually different seeds**,
  prioritising tasks that reached the cap, especially after near misses. Then measure whether late
  recoveries happen at all. One seed per task means the label "will a later attempt succeed?" reflects one
  draw from a random process.
- **Cost.** A capped training run costs about 100k tokens (median), so 2 extra seeds × 20 capped tasks is
  about 4M tokens of NSCC time.
- **Drawback.** It may show late recovery really is rare. Then stopping Prob079 is the correct economic
  choice, and the "fix" is to accept that loss. Also, more runs of the same tasks do not add task diversity.
- **What not to do.** Neither more text features nor a neural network can learn a pattern with zero
  positive examples.

**2. A protective rule outside the model, validated separately (weaker).**
- **What.** For example: do not stop on score alone while a fresh top-rung rewrite has not yet followed the
  last near miss, or until at least k fresh rewrites at the top rung.
- **Cost.** On these development histories a near-miss guard would also have kept Prob034, Prob127 and
  Prob147 running to the cap: about 112k extra tokens per repeat, to rescue about 30–40k tokens' worth of
  Prob079 success.
- **Drawbacks.**
  - It is hand-designed from the same development cases, so it carries a high risk of fitting one task.
  - It needs a fresh validation set.
  - It ties the controller to this action schedule.

## Recommended next experiment (offline first, no new runs)

1. **Re-count the development results with the repeat duplication made explicit.** Treat runs that share a
   candidate sequence as one trajectory, and report losses per distinct trajectory. This changes how big the
   Prob079 problem looks before anything else is done.
2. **Write a pre-registered late-recovery probe and get it approved before running it.**
   - Pick the 20 capped training tasks.
   - Run 2 extra seeds each, with the same harness and give-up off, and confirm the seeds produce different
     candidates.
   - The primary outcome: how often success occurs after attempt 8 or after 30k tokens.
   - Decision rule, fixed in advance: if late successes stay at about 0, accept early stopping and record
     Prob079 as an expected loss. If they appear, add the new histories to training (same features and
     settings) and repeat this exact replay on the same frozen grid.

## Files

- `REPORT.md`: this report.
- `attempts.csv`: all 96 attempts of the 8 runs. Columns: action, rung, temperature, checker feedback,
  shared code ids, repeats, explanation, tokens, both scores, and the eventual outcome (marked diagnosis
  only).
- `trace.json`, `trace.py`, `table.py`: read-only tracing of the original histories and the Mac-verified
  predictions.
- `diagnose.py`, `evidence.json`: all counts and probes quoted above. The probes change inputs only to
  explain a saved model; they are not inputs or policies.
