# History vs history+text GBT on VerilogEval development replays — 2 November 2026

**Bottom line.** On these development histories, the text inputs do **not** clearly save more tokens for the
same number of lost successes. At each cutoff the history+text model loses the same number of successes or
fewer, but it also saves the same or slightly fewer tokens. Mostly it shifts its scores slightly upwards rather
than ranking decisions better. When the two models lose the same number of successes, their savings are
almost identical: about 57.5% with 4 losses, and 59.1% with 6. Its clearest gain is on one task,
Prob131_mt2015_q4. With cutoffs 0.2–0.3, it keeps going after a compile failure, and the next attempt passes
(2–3 successes saved). Every useful cutoff for **both** models loses the same task, Prob079_fsm3onehot, in all
four repeats. This is development evidence only. No cutoff, model or feature was chosen from it.

## What was compared, and the target mismatch

- **Models:** `history.joblib` (15 inputs) and `history_text.joblib` (23 inputs) from
  `results/gbt/text-inputs-b1-b7-2026-11-02-r1`, loaded unchanged and checked against their contract.
  - They were trained on 434 labelled decision states from 35 external-task histories (combinational tasks
    only).
  - The training success rule is **simulation AND formal equivalence**.
- **Replay histories:** the four completed fixed-20 VerilogEval development runs already used on
  2026-10-28. That is 4 repeats of the **same** 30 subset30 tasks, giving 971 failed decisions.
  - The full-budget reference solves 20 tasks in every repeat: 80 successful problem-runs, **not 80
    independent problems**.
  - 10 tasks are never solved.
  - Success here means the **default VerilogEval testbench (simulation only)**. Some tasks are sequential.
  - The models are predicting a different success rule on a different task mix. Probabilities are not
    expected to transfer, so savings are measured, not inferred from the scores.
- **Stopping rule:** after each failed attempt, stop if score < cutoff.
  - The attempt's reflection has already been generated, and its tokens are charged before the decision.
  - A verifier pass is accepted before any score is read; passing attempts are never scored.
- **Cutoffs:** the 14-point grid recorded on 2026-10-28 (0 … 1). It was read from that run's `tradeoff.json`,
  checked against the code, and written to `plan.json` before any scoring. The whole grid is reported.
- **Rule baseline:** saturation(5), the harness's existing stopping rule (stop after 5 attempts with no
  measurable improvement). stop_on_duplicate and fixed_budget(5) are shown for context.

## Results

| Policy | Tokens | Saved | Successes kept | Lost | Tasks harmed | Harmed tasks (repeats lost of 4) |
|---|---:|---:|---:|---:|---:|---|
| Full budget (reference) | 3,238,237 | 0.00% | 80/80 | 0 | 0 | — |
| Rule baseline: saturation(5) | 1,397,652 | 56.84% | 71/80 | 9 | 3 | Prob028×1, Prob075×4, Prob079×4 |
| stop_on_duplicate (context) | 741,250 | 77.11% | 56/80 | 24 | 6 | Prob023×4, Prob028×4, Prob035×4, Prob079×4, Prob083×4, Prob131×4 |
| fixed_budget(5) (context) | 949,254 | 70.69% | 59/80 | 21 | 6 | Prob023×2, Prob028×4, Prob075×4, Prob079×4, Prob083×4, Prob131×3 |

| Cutoff | History: saved | History: lost (tasks) | History+text: saved | History+text: lost (tasks) | Lost only by history | Lost only by history+text |
|---:|---:|---|---:|---|---|---|
| 0 | 0.00% | 0 (—) | 0.00% | 0 (—) | — | — |
| 0.005 | 0.00% | 0 (—) | 0.00% | 0 (—) | — | — |
| 0.01 | 1.94% | 1 (Prob079×1) | 0.26% | 0 (—) | Prob079 r1 | — |
| 0.02 | 40.48% | 4 (Prob079×4) | 36.63% | 1 (Prob079×1) | Prob079 r2, Prob079 r3, Prob079 r4 | — |
| 0.03 | 44.91% | 4 (Prob079×4) | 44.07% | 4 (Prob079×4) | — | — |
| 0.05 | 52.43% | 4 (Prob079×4) | 48.41% | 4 (Prob079×4) | — | — |
| 0.075 | 55.71% | 4 (Prob079×4) | 54.62% | 4 (Prob079×4) | — | — |
| 0.1 | 56.58% | 4 (Prob079×4) | 55.88% | 4 (Prob079×4) | — | — |
| 0.15 | 57.50% | 4 (Prob079×4) | 57.10% | 4 (Prob079×4) | — | — |
| 0.2 | 59.09% | 6 (Prob079×4, Prob131×2) | 57.45% | 4 (Prob079×4) | Prob131 r2, Prob131 r3 | — |
| 0.3 | 59.31% | 7 (Prob079×4, Prob131×3) | 59.09% | 6 (Prob079×4, Prob131×2) | Prob131 r4 | — |
| 0.5 | 64.88% | 12 (Prob028×1, Prob075×4, Prob079×4, Prob131×3) | 68.07% | 12 (Prob028×1, Prob075×4, Prob079×4, Prob131×3) | — | — |
| 0.75 | 85.09% | 28 (Prob023×4, Prob028×4, Prob035×4, Prob075×4, Prob079×4, Prob083×4, Prob100×1, Prob131×3) | 88.37% | 28 (Prob023×4, Prob028×4, Prob035×4, Prob075×4, Prob079×4, Prob083×4, Prob131×4) | Prob100 r1 | Prob131 r1 |
| 1 | 95.31% | 44 (Prob023×4, Prob028×4, Prob035×4, Prob042×4, Prob049×4, Prob075×4, Prob079×4, Prob083×4, Prob100×4, Prob106×4, Prob131×4) | 95.31% | 44 (Prob023×4, Prob028×4, Prob035×4, Prob042×4, Prob049×4, Prob075×4, Prob079×4, Prob083×4, Prob100×4, Prob106×4, Prob131×4) | — | — |

Columns r1–r4 are the four repeats. Both models give identical results at cutoff 1, because every score is
below 1, so both stop after the first failure.

### Reading the grid without picking a cutoff

- **Matched losses.**
  - With 4 losses (one task), the best savings are 57.50% (history) and 57.45% (history+text).
  - With 6 losses, they are 59.09% and 59.09%.
  - The text model's lower losses at 0.01, 0.02 and 0.2 come with lower savings at the same cutoffs.
- **Both GBTs against the rule baseline.** At cutoffs 0.075–0.15, each model saves 54.6–57.5% and loses 4
  successes, all from one task. saturation(5) saves 56.84% and loses 9 successes from 3 tasks (Prob028 ×1,
  Prob075 ×4, Prob079 ×4).
  - These cutoffs are a range of the frozen grid, not a choice.
  - The grid itself was first explored on these same histories. Treat this as a development observation.
- **Compared with the previous history-only model** (B1–B5, saved 2026-10-28 grid): it saved 23.57% with 0
  losses at cutoff 0.01. Neither new model has a zero-loss point with meaningful savings on the grid (1.94%
  with 1 loss; 0.26% with 0 losses). Retraining on B1–B7 made the conservative end worse on this set.
- **Ranking at every possible cutoff** (`frontier_diagnostic.json`, secondary and optimistic by construction):
  - The two models are within ±4 points at every loss count from 1 to 28.
  - The apparent zero-loss gap (18.4% vs 1.9%) comes from a **single state**: Prob079 repeat 1, attempt
    17, scored 0.0134 vs 0.0089.
  - So it is not evidence of better ranking.

### Problems harmed

- **Prob079_fsm3onehot** (all four repeats). Successes arrive at attempts 18/18/19/18 after long
  unproductive stretches.
  - Both models score its middle attempts at about 0.02. The text model's scores are a little higher
    (e.g. 0.024 vs 0.022).
  - So it delays the loss only at 0.01–0.02.
  - The text inputs show repeated explanations (same category, streaks up to 5, similarity up to 1.0). That
    pattern looks like a dead end, but this task recovers anyway.
- **Prob131_mt2015_q4** (passes at attempts 3/7/7/6; the stops are on compile failures).
  - At 0.2, history loses repeats 2 and 3 and history+text does not.
  - Example, repeat 2, attempt 6: 0.158 vs 0.203. The margin is narrow, a few hundredths of probability.
- **At 0.5 and above**, both models harm the same tasks as saturation(5) and more: Prob028, Prob075, then
  Prob023, Prob035, Prob083 and Prob100.

### Missing inputs (971 failed states)

| Input | Missing for |
|---|---:|
| Compiler-error class, repeat flags | 716 states (attempts that compiled) |
| Identifier citation | 811 states |
| Code-change measures | 84 states (first attempts) |

The reflection inputs are defined for every failed state. Missing values reach the saved imputer as NaN,
exactly as in training. Missing compiler text is never counted as a compile-error class.

## Checks run here

- **Container environment reproduces the Mac outputs.** The existing bridge reproduces all 1,942 Mac-saved
  2026-10-28 probabilities: 0 input differences, maximum difference 2.2e-16.
- **Text inputs match the training rows.** The replay text inputs reproduce the stored training inputs on
  all 449 training rows (434 labelled + 15 censored), rebuilt from the original training histories.
  History inputs match the training definitions.
- **Later attempts cannot change earlier predictions** (971 states). I rewrote every later attempt: pass
  flag, compiler text, reflection, tokens and code. Each earlier state's inputs and both scores stayed
  identical.
- **Whole history vs prefix.** Running the extractor over the whole history gives the same current inputs
  as running it on the prefix.
- **Missing fields.** Absent, `None` and empty reflections give identical (missing) inputs. The same holds
  for compiler text.
- **Refusals.** The adapter refuses:
  - gated histories;
  - non-iteration records (the frozen extractor would silently skip them);
  - wrong contracts or feature orders.

  The old bridge in turn refuses the new models.
- **Replay arithmetic.** Cutoff 0 reproduces the reference exactly (3,238,237 tokens, 80/80). Savings and
  successes never increase with the cutoff. saturation(5) reproduces the 2026-10-28 total of 1,397,652.
- **Source data unchanged.** 2,095 development files were hashed before and after; none changed.
- **Tests.** 11 adapter tests plus the 11 existing bridge tests pass.

## Cost, separate from LLM cost (`cost.json`)

Per failed decision, measured over 3 warm passes (2,913 samples), with records and candidate code already
in memory, in a Linux container using the Mac's package versions:

| Step | Median | 95th percentile | Maximum |
|---|---:|---:|---:|
| Text extraction (frozen extractor + mapping) | 1.05 ms | 3.0 ms | 5.8 ms |
| History inputs (includes code-similarity work) | 4.6 ms | 36 ms | 118 ms |
| History model: one prediction | 1.34 ms | 2.1 ms | 9.3 ms |
| History+text model: one prediction | 1.18 ms | 2.0 ms | 6.9 ms |

- **Separately measured:** model loading takes 0.018 s for both models; reading all trajectory files takes
  0.16 s.
- **Excluded:** start-up, imports, disk reads and hashing.
- The extractor recomputes from the whole prefix each time; an incremental version would be cheaper.
- **Excluded LLM cost:** no LLM call is made by either model.
  - Text inputs need the reflection that the harness already generates.
  - Historical NSCC median per failed attempt: 1,024 reflection tokens (about 1.08 s) and 1,612 generation
    tokens.
  - That is another machine and time, so no CPU time was converted into tokens.
- This is not a live-controller timing on NSCC.

## Limitations

- Same 30 development tasks repeated 4 times. The savings and loss counts are dominated by two tasks.
- The cutoff grid was originally explored on these histories, so no result here validates a cutoff.
- The success rule (simulation+formal vs testbench) and the task mix (combinational training vs some
  sequential development tasks) both differ.
- Replay can only stop earlier within recorded histories. It cannot show what happens beyond a reference's
  end.
- The text classifier is tied to Icarus wording, and the feature design used the same small collection
  corpus.

## Files

- **Results:** `plan.json` (frozen before replay), `predictions.json` (971 states × 2 models, with inputs),
  `replay.json` (references, rule baselines, the full grid, per-loss task lists and per-cutoff contrasts),
  `frontier_diagnostic.json`, `cost.json`, `validation.json`, `input_inventory.json`.
- **Code copies:** `text_adapter.py`, `replay_text.py`, `frontier_diagnostic.py`, `test_text_adapter.py`.
  The originals live in `work/benchmark_bridge_text/`; `work/benchmark_bridge/` is unchanged.

**Reproduce on the Mac (Codex)** into a separate folder and compare, without overwriting this one:

```bash
cd ~/Documents/URECA/verifiable-stopping
.venv-gbt/bin/python -m unittest work/benchmark_bridge_text/test_text_adapter.py work/benchmark_bridge/test_replay.py work/benchmark_bridge/test_full_budget.py
.venv-gbt/bin/python work/benchmark_bridge_text/replay_text.py --out /tmp/text-dev-replay-mac-check
.venv-gbt/bin/python -c "import json;a=json.load(open('results/gbt/text-dev-replay-2026-11-02-r1/replay.json'));b=json.load(open('/tmp/text-dev-replay-mac-check/replay.json'));print('replay identical:',a==b);p=json.load(open('results/gbt/text-dev-replay-2026-11-02-r1/predictions.json'));q=json.load(open('/tmp/text-dev-replay-mac-check/predictions.json'));print('max prob diff:',max(abs(x['probability'][k]-y['probability'][k]) for x,y in zip(p,q) for k in x['probability']))"
```

No commits, pushes, jobs or model calls were made.
