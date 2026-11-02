# Live GBT controller native review — 2 November 2026

The opt-in controller and smoke-test fixes are reviewed in a separate branch. The current deployed launch branches and main remain unchanged. This controller is a provisional history-only GBT, 15 inputs, cutoff 0.2, selected using already-exposed development data; it is not a validated controller or independent evaluation result.

## Verified

All 96 targeted native tests pass: 26 scripted controller/smoke tests, 8 read-only environment checks, 62 existing harness/gate/seed tests. This includes default-record golden parity. The model and adapter files are copied byte-identically from the previously reviewed native artifacts, and their hashes remain pinned. No model was retrained. No live LLM calls, jobs or package installations occurred.

The checker now requires the declared task list and complete histories, rejects missing tasks and duplicate decisions, and checks logged stop/cutoff/model identity against recomputed predictions. Conflicting log rows cannot disappear into a dictionary silently. The PBS job now requires the reviewed commit, clean tracked code, pinned generator digest and a unique run ID. Code/artifact checks run before the server and again before live-controller generation. Version checks use only default-path Icarus/Ollama dependencies; formal verification is not enabled.

## Remaining

Run deploy/live_gbt/check_nscc_runtime.sh from the Mac to inspect the existing NSCC vlsi package versions. It is read-only and never starts the model server or submits a job. If packages differ, prepare an isolated environment proposal rather than altering vlsi. Exact pins are scikit-learn 1.9.1, numpy 2.5.4, scipy 1.18.1, joblib 1.6.0. The actual NSCC availability is still unverified.

Then prepare and rehearse a fresh pinned transfer for the four declared development tasks and one matched seed. The smoke run checks controller plumbing and live/offline agreement, not performance or an unseen-task retention guarantee. No cutoff changes are permitted based on it.

Full training/replay provenance and the unapplied original Claude delivery are backed up on research-backup-2026-11-02. This branch tracks the exact six runtime dependencies, including the trusted history.joblib artifact and candidate.json, so the live controller no longer depends on untracked local files.

## Isolated runtime correction

The user's read-only NSCC check found Python 3.11.15 in vlsi and none of the four primary GBT packages installed. Inspection of the fitted environment's package metadata, confirmed against official PyPI release metadata, shows numpy 2.5.4 and scipy 1.18.1 require Python >=3.12. Installing the pins into vlsi is therefore inappropriate.

The planned smoke runtime is a new prefix, ~/.conda/envs/ureca-gbt-smoke-20261102, using Python 3.13. The cloud replay verification already used Python 3.13; this does not prove parity on the actual NSCC runtime, which remains a smoke-test check. The job activates this prefix and reads existing Icarus binaries from vlsi, without installing into vlsi. The generator model, model digest, controller artifact, features, cutoff and all repair settings are unchanged. Runtime/tool preflight explicitly requires Python 3.13 and the pinned packages.

requirements-runtime.txt pins scikit-learn, numpy, scipy, joblib and their narwhals/threadpoolctl/cloudpickle dependencies to the installed Mac versions. create_nscc_runtime.sh requires the explicit --install flag, refuses an existing prefix, uses binary packages only, records pip's installation report and freezes the result, and imports all dependencies before success. It creates no job and downloads no LLM. It has been syntax-checked and tested with a fake SSH transport; no actual remote installation was performed by Codex. The user must run it to authorize/install.

Primary release metadata: https://pypi.org/pypi/numpy/2.5.4/json and https://pypi.org/pypi/scipy/1.18.1/json.

## NSCC runtime verified by the user

The user ran the explicit installer and supplied its successful output: Python 3.13.18 at ~/.conda/envs/ureca-gbt-smoke-20261102, with all seven exact pins matching. The report states vlsi_modified=false, job_submitted=false and model_downloaded=false. This is reported remote evidence; the transfer will independently recheck imports, code, model hash and scripted tests on NSCC before submission.

The smoke transfer carries a Git bundle based on stage-B commit 49caac0, so the model and all runtime code arrive as tracked files. A fresh verifiable-stopping-gbt-smoke checkout is created from the completed stage-B checkout. No third-party package tar is required for default VerilogEval. The four tasks and cutoff are unchanged. An atomic submission claim prevents duplicate qsub attempts. No model server or LLM call runs on the login node; CPU-only preflight and scripted tests run there.
