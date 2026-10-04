# Stopping-evaluation setup — short plan

**Status, 2026-10-04: Stage 1 BUILT (D-69) on the user's go-ahead — parts A-D in
`verilog_eval_demo/stopping_eval.py`, tested against a hand-made run with hand-worked answers.
Stage 2 DONE (D-70): replay results in `docs/stopping_replay_results.md`. Stage 2b PREPARED (D-71): a long reference run on the development problems, launcher and report built, not yet run. Stages 3-6 are not started and each still needs its own decision.** This comes *before* the
training-corpus work in `docs/corpus_design_plan.md`.

## 1. Direction this follows

Supervisor direction (Yan Rui, messages of 2026-10-02 and 2026-10-04, reported by the user):

- Build the measuring setup **before** training any model.
- The setup itself must be **full scale**; only the set of problems it is exercised on may be reduced.
- Use the reduced subset to shake out the whole evaluation harness. **Then freeze it, and run the
  full benchmark through it to get the baseline.**
- The 30 VerilogEval calibration problems may be used as that reduced subset.

## 2. What is being measured

One comparison, with everything else held identical — tasks, model, verifier, repair strategies,
escalation ladder, maximum budget:

> frozen harness stopping (`baseline-v1`)  versus  a different stop/continue rule

**Stopping only.** The rule under test may end a run; it may not change which repair action comes
next. The question: *does it save tokens without giving up on problems that could still be solved?*

## 3. The setup — five parts, all built

| Part | What it does | Notes |
|---|---|---|
| **A. Metrics** | Per policy: total tokens across all problems including unsolved ones, verified solve rate, tokens per verified solve (pooled), terminal-reason counts, and per-problem paired outcomes — **which baseline successes were lost** | Definitions already fixed in the evaluation protocol §3 |
| **B. Replay** | Applies a stopping rule to an already-completed run and reports where it would have stopped | The rule sees only what the agent had seen up to that point. Valid only for rules that stop no later than the recorded run did |
| **C. Recovery check** | At every unsuccessful stop: did a fixed further continuation find a solution, and what did it cost in tokens? | In replay the recorded continuation answers this for free. Where no continuation was recorded, a live probe with parameters fixed in advance. Reported as "recovered under the probe" — no recovery does not mean the problem was impossible |
| **D. Prediction scoring** | Brier score and reliability table for a model's predicted chance of success, against always-predict-the-base-rate | Protocol §3.1. Separate from whether the predictions help the harness |
| **E. Live comparison** | Runs two stop rules live on matched seeds, three repeats each (D-43) | The harness already has a reserved `learned` stop-rule slot (`ace/termination.py`) |

**Decision point.** The harness verifies a candidate, reflects on a failure, and only then decides
whether to stop. So a stop after candidate *t* has already paid for that reflection, and token
totals count it. A rule that stopped before reflecting would be a different design, not tested here.

## 4. Simple rules to replay

These exist to exercise the setup and draw the trade-off curve. They are not proposed methods.

- the baseline's own rule: stop after 5 consecutive non-improving candidates;
- stricter versions of it: 1, 2, 3, 4;
- fixed budgets: stop after 1, 2, 3, 5 candidates;
- stop at the first repeated candidate.

**Built-in self-check:** replaying the baseline's own rule over a baseline run must reproduce that
run's recorded stop exactly. If it does not, the replay engine is wrong.

## 5. Development data

The 30 calibration problems (`subset30.json`), using runs already on disk — no new GPU time:

- **4 runs of the frozen condition**: the original threshold-2 calibration arm, `rep_1`, `rep_2`,
  and the warm-start run. These are the reference runs.
- The threshold-1 and threshold-3 arms are **different escalation policies** and are not reference
  runs for a stopping-only comparison.
- All four predate the 2,048-token generation cap, so `Prob089` fails before its first candidate in
  each. It is reported in its own bucket.
- All four share base seed 0. They are repeats, not the three *different* matched seeds D-43
  requires of a reported comparison.

## 6. Stages — each a separate decision

| Stage | What | Needs | Gate |
|---|---|---|---|
| 1 | Build parts A-D; test each on hand-made example runs with known answers — **DONE (D-69)**; the live half of part C (the probe for stops with no recorded continuation) waits for part E | laptop | every part returns the known answer — **met** |
| 2 | Replay the §4 rules over the 4 reference runs | laptop | the §4 self-check passes on all 4 runs — **met**. **DONE (D-70)**: `docs/stopping_replay_results.md` |
| 2b | **Long reference run** on the 30 development problems: give-up rule off, so each problem ends on PASS, the hard cap (20) or action exhaustion. Cutting it with saturation(5) gives the baseline; what follows each cut answers the recovery question for the baseline's own stops — **PREPARED (D-71)**, `nscc/run_ace_longrun.pbs` + `stopping_eval.py longrun` | NSCC A100, one job | the cut reproduces a live baseline run on a scripted model — **met**; live run not yet done |
| 3 | Build part E against a scripted model | laptop | matched-seed, three-repeat run completes end to end |
| 4 | **Freeze the setup** (tagged) | — | after this, no metric definition changes |
| 5 | **Full-benchmark baseline**: `baseline-v1` through the frozen setup, three matched repeats | NSCC A100 | this is the baseline every later method is compared with |
| 6 | Plug in a learned model | later; depends on the corpus plan | — |

**Stage 5 cost, estimated from the 30-problem runs (about 16 minutes each):** the full 156
VerilogEval problems take roughly 80-85 minutes per repeat, so three repeats come to about 4
A100-hours, under 300 SU. Live recovery probes are extra.

## 7. What this cannot show

- **Replay cannot test continuing past where the recorded run stopped.** For that the reference
  runs have to be longer than the baseline's. The four runs on disk are not; the Stage 2b long run
  (D-71) is, up to the hard cap of 20 candidates. Nothing is known past the cap.
- Numbers on the 30 development problems are **not evaluation results**. Their difficulty is
  already known and reported.
- Inference is not bit-identical between runs at temperature 0 (D-34), so a live comparison of one
  or two problems means nothing; that is why part E uses three repeats.

## 8. Open points

1. **"Full benchmark" is taken to mean all 156 VerilogEval problems**, the only suite the harness
   runs today. CVDP and ResBench follow when their harness compatibility is established (protocol
   §2.2). The 30 calibration problems are run with the rest and reported separately.
2. **Holding the reserved problems back.** Once Stage 5 exists, its per-problem results on the
   problems reserved for final evaluation must not be used to design or tune a learned model.
   Baseline numbers may be read; they may not steer the method.
3. **Live probe parameters** (how many extra candidates, at which rung) are to be fixed before
   Stage 5 runs.
4. **Run length for future reference runs.** For the *measurement* runs this is settled by
   supervisor direction (2026-10-04: measuring must go beyond the baseline's stop) — reference runs
   go to the hard cap (D-71). Whether the Stage 5 full-benchmark baseline is recorded the same way
   (one long run serving as both baseline and continuation) is to be confirmed after Stage 2b.
   For *corpus* trajectories the question in `docs/corpus_design_plan.md` versus protocol §3.1
   stays open.
