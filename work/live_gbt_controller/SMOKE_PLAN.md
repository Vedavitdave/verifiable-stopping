> Current runtime plan (2 November 2026): vlsi has Python 3.11 and none of the GBT packages. Use the separate Python 3.13 prefix ureca-gbt-smoke-20261102 after the user explicitly runs deploy/live_gbt/create_nscc_runtime.sh --install. The older vlsi instructions below are superseded for the GBT job. No remote installation has run yet. Latest native targeted checks: 99 passed.

# NSCC smoke test for the live GBT stopping controller (plan; NOT submitted)

**Purpose:** check that the opt-in controller behaves inside the real harness on NSCC exactly as
the reviewed replay says it should. It is a **harness check, not a performance result.** The 4 tasks
come from subset30 and have prior VerilogEval exposure, and the candidate (history GBT, cutoff 0.2) was
chosen on these same development histories. Nothing in the results may change the cutoff or the model.

## Before submitting (all on the login node or the Mac; no job)

1. **Prepare a fresh checkout.** Codex reviews the patch and applies it to a fresh checkout from the
   deployment commit, then copies in the pinned non-git files, checking each against `INVENTORY.sha256`:
   - `work/benchmark_bridge/replay.py`
   - `work/benchmark_bridge_text/text_adapter.py`
   - `work/text_input_comparison/{run.py,frozen_text_inputs.py}`
   - `results/gbt/late-recovery-refit-mac-2026-11-02-r1/history.joblib`
   - `work/retention_target_95_2026_11_02/candidate.json`
2. **Check the runtime packages: a likely blocker.** The `vlsi` conda environment must provide
   scikit-learn 1.9.1, numpy 2.5.4, scipy 1.18.1 and joblib 1.6.0 (the versions the model was saved
   with). Check with:

   ```bash
   python3 -c "import sklearn,numpy,scipy,joblib;print(sklearn.__version__,numpy.__version__,scipy.__version__,joblib.__version__)"
   ```

   The NSCC environment was not checked from here. Installing or changing packages is the user's
   decision and was not done. If the versions differ, the job's preflight exits before starting the model
   server.
3. **Dry run** on the login node (no model call):

   ```bash
   python3 verilog_eval_demo/run_ace_loop.py --problems-from work/live_gbt_controller/smoke_tasks.json --termination gbt --dry-run
   ```

   The printed config must show model sha256 `be926cba…` and cutoff 0.2.
4. **Tests:** `python3 -m unittest verilog_eval_demo/tests/test_gbt_live.py` (22 tests) passes, and
   so does the full suite, with no new failures versus the base commit.

## The job (`nscc/run_ace_gbt_smoke.pbs`)

- **Two arms, in sequence, on the same 4 declared tasks** (`smoke_tasks.json`). Same model, seed 0,
  temperature 0, hard cap 20, ladder setting, seed scheme v2.
  - A: full-budget reference (`--termination fixed --termination-n 20`).
  - B: live GBT (`--termination gbt`).
- **Expected size.** Arm A is about 0.2M tokens: from the recorded long runs, roughly 2k + 25–30k + 60k +
  80k. Arm B should be smaller. That is well under the 1.5 h walltime at the observed ~1 s per
  reflection.
- **Afterwards:** the job runs `smoke_check.py`, which is offline and makes no model call, plus a
  replay report of arm A.

## Pass criteria (decided now)

| Check | Must hold |
|---|---|
| Controller preflight | Package versions, model hash, contract, feature order and adapter code all verified before the model server starts. |
| Decisions logged | One decision row per failed candidate the gbt arm continued from or stopped at. No row for a passing candidate. **Zero error rows.** |
| Live/offline agreement | The replay adapter, run on the gbt arm's own trajectory, reproduces every logged input and probability **exactly**. |
| Stop rule | A gbt stop occurs exactly at the first score below 0.2, and no run continues past one. Pass and cap stops come first. |
| Default path untouched | Arm A's config and records match the established fixed-20 format. |
| Runtime | Controller runtime is recorded for every decision and reported separately from LLM time. |

**Reported, not pass/fail:**
- where arm B's candidates first differ from arm A's. Identical prefixes are expected, but inference
  variation is possible (D-38), and a changed stop can alter later cache state;
- the replayed GBT cut of arm A next to arm B's actual stop;
- tokens per arm;
- whether Prob079 was stopped before a late success. **No cutoff is changed whatever happens.**

## What this cannot show

It cannot show token savings, retention or generalisation. The four tasks are exposed development
tasks, and with one seed each it is only a plumbing check. The prospective comparison is a separate,
pre-declared experiment: matched seeds 0, 1 and 2; full budget, saturation(5), saturation(8) and the
GBT, all frozen in a manifest beforehand. Ideally it runs on an audited benchmark without prior
exposure.

## Codex native update — 2 November 2026

96 targeted tests pass on the Mac: 26 controller/smoke tests, 8 environment-preflight tests, and 62 existing formal-gate/default-loop/seed tests. The full suite was not repeated in this update. No live LLM call or NSCC job has run.

The checker now rejects missing/empty task sets, undeclared task trajectories, duplicate decisions, decisions outside the recorded attempts, inconsistent stop/cutoff/model fields and incomplete reference histories. The launcher requires a unique BATCH_ID, reviewed EXPECTED_COMMIT and pinned EXPECT_MODEL_DIGEST. It refuses dirty tracked files, untracked executable files, changed runtime dependencies and modified artifacts, checks the generator's full digest and tool versions, and checks again before the GBT arm. Default testbench evaluation does not require or invoke Yosys.

Before launch, run deploy/live_gbt/check_nscc_runtime.sh from the Mac. It reads package metadata in the existing NSCC vlsi environment and changes no packages. If versions do not match, report the output and plan an isolated runtime; do not install into vlsi automatically. Deployment and submission instructions follow only after this check and a concrete transfer rehearsal.
