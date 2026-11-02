# Development threshold tradeoff — 2026-10-28

Fixed 14-point threshold grid across two frozen reduced-input GBTs, plus 17 simple-rule settings. Four repeats of the same 30 development tasks; 80 successful problem-runs, not 80 independent solved tasks. Full-reference tokens 3,238,237 reproduced exactly from raw records.

Threshold zero reproduces full references. Increasing thresholds never increases tokens or successes for a fixed arm, checked automatically. All development inventories and source prediction hashes checked before and after. No fitting or reserved benchmark access. Parameters/feature extraction fixed before this sweep. No operating threshold selected.

An observed zero-loss repair-history point at cutoff 0.01 saves 23.57% of recorded model tokens versus full-budget references. This is a development-selected observation, not a safety guarantee or independent validation. The same cutoff with history+tests saves 11.78% with zero observed loss. The original 0.1 smoke threshold loses 7/80 successes. Candidate settings must be validated without further tuning before any benchmark or safety claim. Training-success contract and combinational scope differ from default benchmark success/scope; inference overhead not included.

tradeoff.json contains each cutoff, every lost task and per-reference result, simple-rule comparisons and development dominance flags. No threshold is recommended or deployed. The cancelled partial long run was excluded.
