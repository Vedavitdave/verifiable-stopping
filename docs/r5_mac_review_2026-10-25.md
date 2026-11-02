# Codex Mac review of source wave r5

All seven sources passed the real source check with Icarus 13 and Yosys 0.69+post. All seven
packages passed the full real-tool validation: reference self-check, formal preflight,
one correct candidate proved equivalent, three wrong candidates caught, and scripted gated loop.
No model was called; the scripted loop uses fixed candidates.

| Task | Validation controls | Package |
|---|---|---|
| j80_scancode_translator | 4/4 | passed |
| hazard3_onehot_encode | 4/4 | passed |
| pulp_divsqrt_iteration | 4/4 | passed |
| c906_ifu_pre_decd | 4/4 | passed |
| c906_fcnvt_xtoh_sh | 4/4 | passed |
| jt51_pm | 4/4 | passed |
| jt12_eg_step | 4/4 | passed |

Raw reports and captured command outputs are in `validation/`; source tool output is
`r5_tools_checker_v3.json`. All eight non-tool source-wave tests pass. The seven durable
package validations were run once; the test class that repeats the same expensive real-tool
checks was not run separately. The main repository regression suite is recorded below.

Hazard3's conditional nettype restore did not break its wrapper on the installed Mac tools:
source and package validations both passed. No packager, language contract or checker fix was
made. NSCC must still run its own package validation before live calls, as with earlier batches.

The recovered r4 search now has eight files matching its supplied SHA256SUMS. These are
recovered evidence, not a rerun or independent confirmation of the 52-repository search.

## Related-source correction

The actual pinned headers identify caliptra_axi_addr and zipcpu_iscachable as Dan
Gisselquist / Gisselquist Technology code. They are conservatively one held-out family.
The CV32e40p headers name ETH Zurich / University of Bologna and RI5CY; the new PULP iteration
module has the same institutional lineage and must join that family once collected. Shared
authorship is a conservative grouping rule, not proof that different functions are duplicates.
The two newly independent source families in this wave are jamieiles and wren6991; PULP is
not new to the existing collection's source-family coverage.

Saved verified evidence: `work/gbt_source_groups_2026-10-25.json`. The existing training rows,
task specs, prompts and package hashes were not changed. A new assessment is saved in
`results/gbt/exploratory-b1-b2-b3-b4-family-r1/`; previous results are kept unchanged.
The same 241 labelled states are tested with 13 source groups instead of 14. All labels,
candidate hashes and unchanged-file checks pass again. All 9,062 original inputs are untouched.
The grouping override is explicit in the experiment script; the production project-only
trainer was not silently changed.

## Next collection step

These are qualified task inputs, not new repair histories. The seven tasks are not in a live
batch yet. Adoption still needs permanent specs/registry/reviews, a reproducible package directory,
a batch lock, runner and code-only deployment branch. Prompts already validated must not be
changed without renewed review and qualification. No multi-file support was built.

No live LLM calls, NSCC jobs, installs, commits or pushes occurred. No tracked file changed.

Mac repository regression suite: 742 tests, no failures, 1 skip. This ran with the real Mac tools available. The five GBT training tests had already passed separately in the isolated scikit-learn environment during the earlier fit.
