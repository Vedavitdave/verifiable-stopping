# Optional live GBT stopping controller — 2 November 2026 (Claude; for Codex review)

**Status: tested code, not deployed.** No LLM calls, jobs, installs, retraining, cutoff changes,
commits or pushes. The candidate is the **provisional, development-selected** history-only GBT with
cutoff 0.2. It was chosen on VerilogEval development histories that had already been exposed, so
nothing here is validation.

## What it does

`--termination gbt` is a new opt-in termination policy. The default (`saturation`) and every existing
policy behave exactly as before.

- **When it decides.** The harness asks a termination policy at the top of each loop iteration,
  *after* the previous candidate has been verified, reflected on, and written to `trajectory.jsonl`.
  So when the GBT is asked about candidate t, the reflection on t has already been generated and its
  tokens are included in the inputs. This is the same moment the replay assumes.
- **Pass and cap come first.** The Coordinator checks a verifier PASS and the hard cap of 20 before
  any policy. A passing candidate is never scored.
- **What it reads.** Only this problem's own trajectory records 1..t and the candidate files they
  name. A record beyond the current iteration is refused (it always raises).
- **How it builds inputs.** It calls the **reviewed replay adapter unchanged**
  (`work/benchmark_bridge_text/text_adapter.features`). Live and replay inputs therefore come from the
  same function on the same records. The adapter also computes the 8 text inputs; the history model
  ignores them.
- **Rule.** Stop iff the predicted chance of later success is < 0.2. The cutoff cannot be overridden.
- **Fixed at startup, before any model call.**
  - candidate.json must match the pins: model path, sha256 `be926cba…`, contract
    `text_input_comparison/v1`, 15 features, cutoff 0.2;
  - the model file's hash is checked *before* unpickling;
  - contract and feature order are checked against the training plan;
  - the replay code files are pinned by hash;
  - the CLI refuses `--success-gate formal` and any cap other than 20.
- **Recorded.** `<run>/<problem>/gbt_decisions.jsonl` logs each decision: inputs, missing inputs,
  probability, decision, model hash, and runtime split into reading, inputs and prediction.
  - **Same-state re-asks.** The escalation route re-asks `decide()` inside an iteration; that reuses
    the latest decision and is logged as `reconsult_same_state`.
  - **Errors.** A decision error is logged and, by default, the run **continues**, so an error can
    never cause a stop. `on_error="raise"` aborts instead.
  - **Run config.** `config.json` records the pinned controller.
- **Unchanged:** the action ladder, seed scheme, prompts, checkers, candidate cap and trajectory
  schema. The decision log is a separate file.

## Tests (scripted model and checker through the real `run_problem` loop)

22 new tests (`verilog_eval_demo/tests/test_gbt_live.py`) pass:

- **Live vs replay.** Five scripted scenarios (never solved, early pass, late pass, mixed compile
  failures, near miss) are each run live and as a fixed-20 reference. The reference is then cut
  offline with the reviewed adapter at 0.2. The two give identical scores, stop attempt, tokens,
  actions, rungs, seeds and code up to the stop.
  - **Scripted late pass.** It is stopped at attempt 6 before a pass at attempt 13, in both live and
    replay. Agreement includes reproducing that loss.
- **No future information.** Rewriting later attempts leaves logged inputs unchanged.
- **Reflection tokens.** These are counted in the decision's step tokens.
- **Pass priority.** A pass at attempt 1 makes no controller call. A pass at the attempt where the
  GBT would have stopped is still accepted, and that attempt is never scored.
- **Hard cap.** It wins at 20 with no controller call.
- **Same-state re-asks.** These reuse one decision.
- **Missing inputs.**
  - Missing telemetry and missing candidate files become missing inputs, not zeros, as in replay.
  - A future record is refused.
  - A corrupted candidate hash produces a logged error and the run continues, or raises on request.
- **Invalid artifacts.** These are refused:
  - a tampered model, refused before unpickling;
  - a missing model;
  - a wrong contract;
  - swapped feature order;
  - candidate.json with a different cutoff, hash or feature count;
  - changed adapter code.
- **Default path unchanged.**
  - The default is still saturation, and the CLI guards work.
  - The dry run records the pinned hash.
  - The existing default-path golden-record test passes.
  - The full existing suite has an identical failure set with and without the patch: 34 pre-existing
    environment failures from files missing in this copy (nscc/git checkout tests).
- **Smoke checker.** The NSCC smoke checker passes on clean scripted runs and catches a tampered
  logged score.

**Where the tests ran:** an Anthropic cloud container with the Mac's GBT package versions. The pinned
model reproduces the Mac's saved development-replay scores here (max difference 1.1e-16). The tests
were not run on the Mac or on NSCC.

## Live testing vs replay

- **Replay** cuts histories that were already recorded. It is cheap and exactly matched, but it cannot
  show what the harness actually does with a live controller.
- **The scripted tests** check that live plumbing and replay agree on identical scripted outputs. They
  say nothing about real generations.
- **Real live behaviour needs the NSCC smoke test** (`work/live_gbt_controller/SMOKE_PLAN.md`,
  `nscc/run_ace_gbt_smoke.pbs`, drafts only). It is a 4-task harness check on exposed development
  tasks. Its key pass criterion: the replay adapter recomputes every live decision exactly from the
  live trajectory.
- **VerilogEval exposure.** All 156 VerilogEval problems have earlier runs on disk, and the candidate
  was selected on the subset30 development histories. Any VerilogEval result from this controller is
  prospective evaluation after prior benchmark exposure, not an unseen-task test.

## Known blocker for NSCC

The model needs scikit-learn 1.9.1 / numpy 2.5.4 / scipy 1.18.1 / joblib 1.6.0 in the job environment.
The `vlsi` environment was not checked from here, and installing is the user's call. The job preflight
exits before the model server starts if the versions differ.

## Applying (Codex, on the Mac)

```bash
cd ~/Documents/URECA
(cd vs-live-gbt && shasum -a 256 -c INVENTORY.sha256)          # fails directly on mismatch
git -C verifiable-stopping worktree add -b live-gbt-controller ../vs-live-gbt-wt 699ac43e448865c303f52c8c2ffd64048b16cc1a
cd vs-live-gbt-wt && git apply --index ../vs-live-gbt/live_gbt_controller.patch
diff <(git diff --cached --name-only | sort) ../vs-live-gbt/commit_paths_live_gbt.txt
# copy the pinned untracked dependencies from the main checkout, then verify them:
for f in $(awk '{print $2}' ../vs-live-gbt/required_untracked_files.sha256); do mkdir -p "$(dirname "$f")"; cp "../verifiable-stopping/$f" "$f"; done
shasum -a 256 -c ../vs-live-gbt/required_untracked_files.sha256
../verifiable-stopping/.venv-gbt/bin/python -m unittest verilog_eval_demo/tests/test_gbt_live.py
../verifiable-stopping/.venv-gbt/bin/python -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
```

Harness files are identical at 699ac43, 5beffcc and the main checkout, so the patch applies to any of
them. The six pinned untracked files (replay code, model, candidate.json) must also be committed, or copied to NSCC with their
hashes, before a smoke run. Commit only after review and the user's authorisation.
