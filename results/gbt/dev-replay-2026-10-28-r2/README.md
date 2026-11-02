# First development replay of reduced-input GBTs — 2026-10-28

Both saved external-data GBTs were connected to an offline prediction/replay bridge. 123 unsuccessful candidate states were scored across 29 completed development problems from the existing subset30 allowlist. Prob089 had no evaluated candidate and was skipped. Reserved benchmark problems were not read. No new LLM, simulator, formal-tool or NSCC call was made; no live stopping policy was changed.

The bridge extracts 15 repair-history inputs plus three basic simulation measures from prefixes only. The shared inputs match training feature definitions on complete synthetic histories. Candidate source hashes are checked when code is available. Missing code or non-comparable simulation remains missing. The old schema lacks output-truncation telemetry in all 123 states; this is represented as missing rather than invented zero. The trained imputer handles missing values; doing so does not establish valid transfer or calibrated probabilities.

Seven bridge tests verify prefix-only extraction, feature parity, missing telemetry/code, non-comparable simulation, refusing gated histories, verifier-pass precedence and reflection token costs. Related stopping/dataset/GBT regression checks were also run. Threshold zero reproduces every replayed reference outcome and token total exactly. Fixed smoke thresholds 0.1 and 1 exercise earlier cuts only; they were not tuned or selected as operating thresholds.

These are September schema-v2, baseline-length development histories, not current full-budget reference runs. Sequential tasks in this development set are interface checks only: training used combinational tasks. The training success target (simulation plus formal equivalence) also differs from the benchmark's testbench-success target. No benchmark efficacy or token-saving claim follows from this check. Live inference overhead is not measured here.

All existing development run files were hashed before and after replay and stayed unchanged. Production harness/termination code remains unchanged. The earlier r1 folder records a path-normalization failure before predictions; r2 is the successful run.

Next: use current full-budget development histories (the completed long runs are described in docs/stopping_longrun_results.md but are not present locally), validate the predictor/stopping contract and choose the threshold on permitted development data before freezing and evaluating on reserved benchmark problems.
