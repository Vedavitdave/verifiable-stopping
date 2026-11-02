# Late-recovery stage A review — 2 November 2026

Four seed-1 runs completed and all operational checks pass. Packages and policy match the original seed-0 collection. No model was fitted in this review.

| Task | Original seed 0 | New seed 1 |
|---|---|---|
| c906_booth_code33 | Capped at 20 | Capped at 20 |
| uhd_float_to_fixed | Capped at 20 | Solved at 5 |
| ot_hamming_enc22 | Capped at 20 | Solved at 7 |
| cvw_comparator16 | Capped at 20 | Capped at 20 |

The two recovered tasks succeeded at attempts 5 and 7. This shows a capped run is not evidence that the task cannot be solved. It does not supply a late success (attempt 9–20) yet. Zero late successes among four selected runs, only two of which reached attempt 9, does not establish that late recovery is negligible.

All four tasks produce at least one different candidate within their shared attempt range versus seed 0. Derived generation seeds were recomputed from recorded provenance and match base seed 1. Temperature-zero initial candidates can remain identical; this is expected. Different histories are not proof of statistical independence.

The adapter rebuild matches all 48 saved rows exactly (10 positive, 38 negative). All 52 candidate files match both recorded hashes. No truncated calls, unknown halts or pipeline/configuration errors occurred. Total 204,400 tokens and about 381.6 seconds of model time.

Stage B's predeclared operational/diversity conditions pass. It may proceed with the same four tasks at seed 2 after a separately pinned stage-B setup. This decision is based on record integrity and diversity, not on whether the runs succeeded.

New runs add 48 labelled states; if pooled with B1–B7 there would be 482 labelled states across 39 labelled histories of the same 35 distinct tasks (64 positive, 418 negative; 15 states still censored). Existing models remain trained on 434 states. Do not claim they have been updated.

No records, labels or prior models were changed. No job was submitted by this review.
