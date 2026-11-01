# Collection B6: seven-task retry

The original eight-task attempt, collection-b6-r1 / NSCC job 26083531.pbs101,
stopped in preflight. It made no live repair runs and supplies zero training rows.
The known-correct abr_barrett control reached Yosys's unchanged 60-second solver
limit, both in direct validation and in the scripted loop. The latter recorded
solver_timeout / UNKNOWN at 61.165 s. This is not a functional failure. The
reference self-check and all three wrong controls behaved as expected.

The recovery excludes abr_barrett on tool-budget eligibility, before observing
any live model outcome. Do not raise the budget or substitute an easier correct
control. Keep the original eight-task commit, lock, tar and failed run untouched.

The seven remaining tasks are c910_fadd_close_s0, c910_decd_special,
cva5_fp_special, hazard3_shift_barrel, uhd_float_to_fixed,
uhd_cic_dec_shifter and j80_jump_test. Their package files are byte-identical to
the previously validated versions. New folder: v5_collection_b6_r2.
The new lock and transfer cover 45 files: 35 package files and 10 unique top/
dependency sources. Bundle SHA-256:
17c758b811f533b43ead9d2646e1be0ad6bbeda8b00b1f2317a4355a827318ad.

All collection settings stay fixed: one seed-0 run per task, Qwen2.5-Coder 7B,
temperature 0, 2048 output-token limit, baseline ladder, fixed/hard cap 20,
package v5, formal_gate/v4, formal_equivalence/v3 and rtl_language/v1.
GBT stopping stays off. The exact prompt approvals remain valid; no description
or reference was edited. Family and functional-overlap grouping remain required
for future fitting. No benchmark evaluation or GBT training is part of retry
preparation.

Deploy in fresh ~/verifiable-stopping-b6-r2 from the original B6 checkout at
dc7a56cd0489591161b113d2b083b3ab6240987f, using the separate
collection-b6-retry-launch branch and collection-b6-retry-transfer folder.
Submit with BATCH_ID=collection-b6-r2. Never reuse the failed r1 folder.
NSCC revalidates all seven tasks before calling the model.
