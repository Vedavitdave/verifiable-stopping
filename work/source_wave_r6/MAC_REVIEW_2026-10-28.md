# Codex real-tool review of source wave r6 — 2026-10-28

## Outcome

Seven of ten new tasks pass all real-tool package stages on the Mac: c910_fadd_close_s0, c910_decd_special, abr_barrett, cva5_fp_special, hazard3_shift_barrel, uhd_float_to_fixed and uhd_cic_dec_shifter. Each reference passes simulation/self-equivalence; each correct control is proved equivalent; each of three wrong controls has a replay-confirmed formal counterexample; the real-checker/scripted-model loop and dataset adapter pass.

The three tasks abr_decompress, abr_decompose_r1 and abr_norm_check are **not usable with the current tool flow**. Their assembled reference contains packed array parameters from abr_params_pkg. Icarus 13 reports "packed array parameters are not supported yet" and Yosys 0.69+post reports a syntax error at that declaration. This is a tool-support failure, not proof that the upstream RTL or English description is functionally wrong. They remain excluded; no reference, description, parameter setting or control was rewritten.

Add the already validated, uncollected j80_jump_test and there are eight prospective tasks for collection_b6. These are validated packages, not newly collected repair histories or additional GBT training rows. No runner was submitted, model called, GBT fitted, tool installed, commit created or push made.

## Important details

- abr_barrett's natural correct control using division/remainder proved equivalent in **53.672 seconds**, within the pinned 60-second solver budget. This is close enough to the limit that NSCC must revalidate it using its own tools before any collection. Checker cost belongs in eventual wall-clock accounting.
- The decoder's W1 and W2, and Barrett's W2, pass sampled simulation but receive counterexamples from the formal checker. These are three deliberately supplied controls, not evidence about the frequency of real generator mistakes.
- All six single-file source screens pass (r6_tools_checker_v3.json). The four multi-file sources are correctly assessed as assembled packages, not by compiling a lone top file.
- Source families must be merged correctly before future fitting: openc910/openc906 share T-Head; earlier Hazard3/Nyuzi function-overlap grouping must not be silently lost. New family strings already contain the family: prefix; avoid adding that prefix a second time.
- These checks support task qualification; the descriptions remain authored/reviewed by AI, not independently human-certified.

## Validator fix, isolated only

The pre-existing validator assumed its first wrong control should fail the sampled test. c910_decd_special legitimately has formal-only W1/W2; W3 is the ordinary sampled failure. The scripted run therefore did not follow its expected fail → formal reject → accept sequence despite all four controls having the right formal verdict.

The validator now substitutes a frozen wrong control only when the first one demonstrably passes the actual sampled test. The replacement must have measured positive mismatches AND a confirmed formal counterexample. Existing controls/order/package bytes are untouched, and the default path for the older cases is retained. Three regression tests cover formal-only first controls, unchanged existing selection and refusing compile errors/unknown formal results as functional failures. Durable decoder revalidation passes with W3.

The first version of this fix obscured a deliberately injected stage exception in an existing robustness test. The final version restores the previous path when no measured formal-only first control exists; all 24 affected regression tests then passed. Original failing reports and logs are retained. See validator_control_selection_fix.patch.

## Isolation and evidence

Worktree: URECA/vs-r6-check, detached at main base 5abbf59. The support_files/v1 patch and r6 integration patch were applied here only. The 112 delivered file hashes all match. Twenty new pins were copied into an isolated pin overlay; existing pins/package contents are read through links. No new pins were copied into main. Existing result file contents are read via file links for regression tests; directory structure is materialised so Path.rglob inventory checks see all files.

Reports: validation_mac_r2/ contains all ten outcomes; validation_mac_r3/ records final decoder rerun. validation_work_mac_r2/ and validation_work_mac_r3/ retain logs and check artifacts. validation_mac_r1/ preserves the decoder failure before the validator fix. The originally delivered specs and 50 package files remain byte-identical. Old raw run identities, labels and GBT/replay outputs are not changed.

Full regression result is recorded separately in full_suite_mac_r2.log; do not infer success from the earlier environment/setup-failing log. Main checkout and delivered-file integrity are checked at the end of the review.

## Remaining launch preparation

Adopt only the seven passed r6 specs plus j80_jump_test in a reviewed change; integrate multi-file support and the small validator fix; append honest hash-bound reviews; prepare collection_b6 config/lock/bundle/runner and regression checks. Keep the established collection contract and policy. Revalidate all selected packages on NSCC before generation. No deployment branch, commit or submission is authorised by the validation results themselves.

## Final checks

- Full repository regression: **769 tests run, no failures/errors, one skip** (full_suite_mac_r2.log).
- R6 offline/spec/package and validator-selection regressions: **13 passed**. The all-ten real-tool acceptance test is not satisfied: three tasks are deliberately excluded for tool incompatibility, not silently skipped or marked passed.
- Original delivery: 112 hashes match; all 50 delivered package files unchanged.
- Original main raw histories: 13,330 files checked against their saved inventories, zero mismatches.
- Main tracked checkout remains clean. All code fixes, reports, setup and regression logs are isolated in vs-r6-check. No commits, pushes or jobs.
