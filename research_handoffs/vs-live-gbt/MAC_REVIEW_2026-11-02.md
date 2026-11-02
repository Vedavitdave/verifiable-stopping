# Native review — 2 November 2026

The delivered checksums pass. The patch applies cleanly against the current late-recovery launch code in a separate review worktree. All 22 live-controller tests pass natively with the existing Mac GBT environment, including scripted live/replay parity, model hash and contract refusals, pass/cap priority and prefix checks. No live model/checker/NSCC calls were made. The proposed patch is still not applied to the active research checkout or deployed.

The initial git apply --index attempt refused stale index metadata despite unchanged file contents; a content-only git apply --check followed by git apply succeeded. The first test attempt therefore did not have the patch applied and is not a production test failure. The successful native test run is the second run.

## Before an NSCC smoke launch

The PBS draft is not launch-ready under our existing deployment discipline. It prints commit/dirty status but does not refuse an unreviewed/dirty checkout or pin the Ollama model digest. Add those checks and include all six runtime dependencies in a tracked/pinned transfer before submission. Verify the actual NSCC package environment read-only; do not install or alter vlsi by assumption.

The smoke checker should also require the declared task list and complete trajectories. It currently iterates whatever trajectories are present; a valid config with no task folders can pass. It constructs a dictionary of decision rows, so duplicate decision rows can be silently collapsed. Add missing-task, empty-run and duplicate-decision refusal tests before trusting the job report.

These findings concern the smoke-test orchestration/checker, not a demonstrated error in the controller's scripted stopping parity. No cutoff change or retraining is justified by these tests. The candidate is development-selected with prior VerilogEval exposure, and the training/evaluation success definitions still differ.

Additional native regression: 62 existing formal-gate, loop and seed tests pass, including the default-record golden test. Together with the new 22 tests this is 84 targeted tests, not a full-suite claim.
