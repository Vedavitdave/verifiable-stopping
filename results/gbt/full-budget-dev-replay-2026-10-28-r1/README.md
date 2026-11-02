# Full-budget development replay — 2026-10-28

All four documented completed long development runs passed fixed-20, exact subset30, terminal, telemetry and candidate-source checks before replay. The cancelled partial run was not used. Both reduced-input GBTs scored 971 failed candidate states across four repeats of the same 30 tasks. These are not 120 independent tasks. No reserved tasks read, no new model-generation/checker calls, no live stopping changes, no threshold selection.

Each reference has per-prefix predictions, model hashes, input inventory, missing-input diagnostics and smoke replay outcomes. Reference-pass precedence and exact reference reproduction at threshold zero checked. All original run files unchanged. Eleven bridge/guard tests pass.

Fixed thresholds 0, 0.1 and 1 only exercise the connection. development_comparison.json records the 0.1 diagnostic beside saturation(5), fixed(5) and repeat stopping. The 0.1 threshold loses 7 of 80 recorded successful problem-runs; do not call it safe or deploy it. Development repetition, combinational-to-sequential distribution shift, simulation-versus-formal success targets, missing features and unmeasured inference cost remain limitations. No final benchmark claim or calibrated-probability guarantee.

Next: define the acceptable success-loss tradeoff and a development-only threshold-selection/validation protocol, then freeze model and stopping rule before the reserved evaluation. Continue collecting independent source tasks separately. Trained predictor remains outside the live harness.
