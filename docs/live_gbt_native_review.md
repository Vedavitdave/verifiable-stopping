# Live GBT controller native review — 2 November 2026

The opt-in controller and smoke-test fixes are reviewed in a separate branch. The current deployed launch branches and main remain unchanged. This controller is a provisional history-only GBT, 15 inputs, cutoff 0.2, selected using already-exposed development data; it is not a validated controller or independent evaluation result.

## Verified

All 96 targeted native tests pass: 26 scripted controller/smoke tests, 8 read-only environment checks, 62 existing harness/gate/seed tests. This includes default-record golden parity. The model and adapter files are copied byte-identically from the previously reviewed native artifacts, and their hashes remain pinned. No model was retrained. No live LLM calls, jobs or package installations occurred.

The checker now requires the declared task list and complete histories, rejects missing tasks and duplicate decisions, and checks logged stop/cutoff/model identity against recomputed predictions. Conflicting log rows cannot disappear into a dictionary silently. The PBS job now requires the reviewed commit, clean tracked code, pinned generator digest and a unique run ID. Code/artifact checks run before the server and again before live-controller generation. Version checks use only default-path Icarus/Ollama dependencies; formal verification is not enabled.

## Remaining

Run deploy/live_gbt/check_nscc_runtime.sh from the Mac to inspect the existing NSCC vlsi package versions. It is read-only and never starts the model server or submits a job. If packages differ, prepare an isolated environment proposal rather than altering vlsi. Exact pins are scikit-learn 1.9.1, numpy 2.5.4, scipy 1.18.1, joblib 1.6.0. The actual NSCC availability is still unverified.

Then prepare and rehearse a fresh pinned transfer for the four declared development tasks and one matched seed. The smoke run checks controller plumbing and live/offline agreement, not performance or an unseen-task retention guarantee. No cutoff changes are permitted based on it.

Full training/replay provenance and the unapplied original Claude delivery are backed up on research-backup-2026-11-02. This branch tracks the exact six runtime dependencies, including the trusted history.joblib artifact and candidate.json, so the live controller no longer depends on untracked local files.
