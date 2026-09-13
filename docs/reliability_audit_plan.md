# Baseline reliability audit — plan

**Status:** tooling committed; the two NSCC repeat runs are **not yet run**.

The calibration decision is closed: `reset_after_no_improvement = 2` is frozen (D-33). This audit
does not reopen it. It answers two narrow questions that the sweep raised and could not settle:

1. **How much do two identical runs of the frozen condition differ?** (D-34)
2. **Why did `Prob089` fail before it started, and what is the smallest safe repair?** (D-35)

Nothing about the action ladder, escalation threshold, termination policy, saturation threshold,
hard cap, prompts, benchmark subset, seed scheme or trajectory schema changes. No corpus collection
begins until this audit closes.

---

## 1. The condition being repeated

Byte-for-byte the frozen threshold-2 calibration condition, re-declared here so that any drift is
visible:

| parameter | value |
|---|---|
| problem set | `verilog_eval_demo/subset30.json` (30 problems, stratified) |
| model | `qwen2.5-coder:7b` (Ollama, local, air-gapped compute node) |
| base seed | 0 |
| temperature | 0.0 |
| termination | `saturation`, N = 5 |
| hard cap | 20 |
| `reset_after_no_improvement` | **2** (frozen, D-33) |
| seed scheme | v2 (source constant) |
| trajectory schema | v2 (source constant) |
| verifier | `iverilog` + official VerilogEval testbenches, unmodified |

**Repetitions:** 2, run sequentially as separate `run_ace_loop.py` invocations inside one PBS job,
so a failure in the first still leaves the second interpretable.

**Comparison set:** these two repeats plus the original `reset_after_2` arm from
`calibration_20260912T171136_seed0` — three observations of one condition.

## 2. Isolation

`nscc/run_ace_repeatability.pbs` writes to `results/ace/repeatability/<RUN_TAG>/rep_<N>/run`, where
`RUN_TAG` carries a timestamp. `run_ace_loop.py` creates run directories with `exist_ok=False`, so a
repeat can neither overwrite another repeat nor touch `results/ace/calibration/`. The calibration
trees are read-only inputs to this audit.

The job logs git HEAD (full and short), `git describe`, whether the tree is dirty, the resolved
configuration, per-repeat elapsed time and exit code, and a non-zero job exit if any repeat failed.

## 3. What gets measured

`verilog_eval_demo/analyze_repeatability.py` takes the run roots and reports:

- **Pinned-configuration check first.** If the runs are not the same condition, it says so and stops.
  A sweep arm is not a repeat.
- **First-candidate agreement per problem** — the headline. Iteration 1 is `initial_generation`: the
  coordinator has made no decision yet and every run derives the same seed for it, so a disagreement
  there *cannot* be policy and *must* be the inference stack. This is the number that decides how
  strongly reproducibility can be phrased.
- **Solve-set agreement** — not just solve *count*. Two runs solving 17 each is not the same as two
  runs solving the same 17; the audit names problems that flip.
- **Per-run:** solve count, candidate count, total tokens, tokens per solved problem, stop-reason
  distribution.
- **Pairwise trajectory divergence** — first differing iteration per problem, and how many diverge at
  iteration 1 (i.e. before any policy decision could differ).
- **A plain-language interpretation**, which is written to refuse the overclaim in both directions:
  zero observed disagreement is reported as *low variation over this sample*, never as bit-level
  reproducibility.

## 4. What the result will license

| outcome | what we may then say |
|---|---|
| first candidates agree on all 30, solve sets identical | Variation is below our detection threshold on this subset. Paired comparison is sound at the resolution we use it. **Still not** a determinism claim. |
| a few problems disagree (the sweep's rate was 3/30 across arms) | Quantified noise floor. Any policy claim must exceed a solve-count difference of that size before it means anything; D-29's "identical prefixes" is restated as "usually identical". |
| many disagree, or solve counts swing | Single-run comparisons are not usable. Every future policy comparison needs repeats and a paired test across them, which materially changes the collection plan. |

## 5. Cost

One PBS job, 1×A100, `walltime=04:00:00` requested. The threshold-2 arm took **16m12s**, so two
repeats is roughly **35 minutes** — about 0.6% of the remaining SU allocation. The 4-hour request is
slack, not an estimate.

## 6. Submit

```bash
# from the repo root, on the Mac
/opt/homebrew/bin/rsync -az --exclude __pycache__ --exclude 'results/' --exclude '.git/' \
  ./ dave0015@aspire2antu.nscc.sg:~/verifiable-stopping/
ssh dave0015@aspire2antu.nscc.sg 'cd ~/verifiable-stopping && qsub nscc/run_ace_repeatability.pbs && qstat -u $USER'
```

Then, once it finishes, pull the tree back and analyse all three observations together:

```bash
python3 verilog_eval_demo/analyze_repeatability.py \
  results/ace/calibration/calibration_20260912T171136_seed0/reset_after_2 \
  results/ace/repeatability/<RUN_TAG>/rep_1 \
  results/ace/repeatability/<RUN_TAG>/rep_2
```

## 7. Exit criteria

The audit closes when: both repeats have run and are committed; the analysis above is recorded in
`docs/reliability_audit_results.md`; D-34 is updated with the measured disagreement rate; and the
Prob089 repair in `docs/prob089_diagnosis.md` has been applied and verified. Only then does main
trajectory collection begin, and only then is `baseline-v1` tagged.
