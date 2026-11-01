# Collection B7: two Mac-validated tasks

**Tasks.** Two tasks, one run each at seed 0:
- `c910_pmp_comp_hit`: openc910 PMP address match, family:thead.
- `jku_alu16_flags`: 16-bit ALU with a 5-bit status word, from the TinyTapeout project of Benedikt
  Muehlbachler (JKU); new family:muehlbachler-jku.

Both came from the r7/r8 probe-first sourcing waves (D-112 workflow). Both passed full Mac package
validation with Icarus 13.0, Yosys 0.69 and the unchanged B6-retry checker at 699ac43:
- reference self-checks pass;
- P1 is EQUIVALENT;
- every W1–W5 has a formal counterexample and fails the pinned simulation;
- the real-checker scripted loop and adapter pass.

**Reviews.** Codex's written reviews are appended to `task_specs/description_reviews.json`. They are bound
to the exact prompt hashes and marked `approved_for: ["collection_b7"]`. They are AI technical reviews, not
independent human certification. Claude authored the descriptions and controls.

**Settings.** Unchanged from B1–B6:
- qwen2.5-coder:7b, temperature 0, 2048 output-token limit;
- baseline repair ladder (reset after 2 non-improving attempts, reason rung on), give-up off, fixed 20
  attempts, hard cap 20;
- package v5, formal_gate/v4, formal_equivalence/v3 (60 s solver / 120 s wall), rtl_language/v1;
- learned stopping off.

These histories are for later GBT fitting, not benchmark evaluation.

**Inputs.** The lock pins **13 inputs**:
- the 10 package files in `external_sources/task_packages/v5_collection_b7_r1`, byte-identical to the
  validated packages;
- `ct_pmp_comp_hit.v`;
- its define-only dependency `cpu_cfig.h` (support_files/v1 unit_prelude);
- `alu.v`.

Bundle `external_sources/transfer/collection_b7_inputs.tar`, SHA-256
`7323ab83d42f630e0a8be74b43e733f202762ea3cf15dd8e6c851046e10729cc`. The task specs are the validated specs,
unchanged.

**Grouping and caps.** openc910 reaches 3/4 tasks, and family:thead (openc906 + openc910) grows to 7 tasks.
The JKU project is 1/4. A possible JKU-course relationship is kept as metadata only. Review relatedness
before adding another course project.

**Excluded.** cva5_fp_sticky and uhd_fixed_to_float failed Icarus on their pinned sources and are not
carried forward. The five small r7 candidates remain deferred.

**Deployment.**
- Launch branch `collection-b7-launch` = B6-retry launch commit 699ac43 plus one B7 commit.
- New sibling NSCC checkout `~/verifiable-stopping-b7`, made by the unchanged `prepare_collection_checkout.sh`
  from the B6-retry checkout `~/verifiable-stopping-b6-r2` at 699ac43. The helper only reads that checkout;
  the B6 run records stay where they are.
- Transfer folder `~/collection-b7-transfer`; BATCH_ID `collection-b7-r1`.
- NSCC preflight repeats full real-tool validation before any model call. A failure stops the job; do not
  raise budgets or change controls.
