# Collection B5

Seven qualified r5 tasks, one run per task at seed 0, using the unchanged B1–B4 policy:
qwen2.5-coder:7b, temperature 0, 2,048 output-token setting, baseline repair ladder,
fixed 20-candidate budget and hard cap 20. The GBT does not stop these collection runs.
Success requires Icarus pass and Yosys equivalence on the same candidate; v5 packages,
formal_gate/v4, formal_equivalence/v3 and rtl_language/v1 remain unchanged.

| Task | Project | Related-source group |
|---|---|---|
| j80_scancode_translator | 80x86 | jamieiles |
| hazard3_onehot_encode | Hazard3 | wren6991 |
| pulp_divsqrt_iteration | fpu_div_sqrt_mvp | pulp-platform, including existing cv32e40p tasks |
| c906_ifu_pre_decd | openc906 | openc906 |
| c906_fcnvt_xtoh_sh | openc906 | openc906 |
| jt51_pm | jt51 | jotego |
| jt12_eg_step | jt12 | jotego |

The project cap holds across B1–B5: openc906 and jt12 now reach four tasks each.
Jotego is six tasks across two related projects; keep them in one held-out family.
The new wave adds three repositories but only two previously unseen author families.
`task_specs/source_families.json` also groups existing Caliptra/ZipCPU as Gisselquist.
The legacy project-only GBT splitter does not read this manifest automatically; any next
fit must apply it explicitly. These relationships do not change the collection policy.

## Qualification and pinned inputs

All seven draft packages passed real Mac Icarus/Yosys validation. Canonical specs now point
to the permanent source-audit record; this changes spec and package-manifest fingerprints
only. Prompts, references, test vectors/testbenches and gate configurations are byte-identical
to the validated drafts. Canonical packages are `external_sources/task_packages/v5_collection_b5_r1`.
The drafts and earlier reports remain untouched under work/next_source_wave.
Reviews remain attributed to Claude, with Codex's Mac qualification recorded; these are AI
reviews, not independent human certification. Approvals bind to the exact B5 prompt hashes.
The Hazard3 conditional nettype restore passed on the Mac; no packager fix was needed.

The lock covers 42 files (35 package files, seven upstream sources). Input tar SHA-256:
`c0f549ed9c5bcd47310a5ea2eca1d6df730edc882631f99649595401f1d11cee`.
Search declaration, full enumeration and clone commits are archived in source_audit/r5_*;
the recovered r4 search remains local recovered evidence and was not rerun by Codex.

## Local checks

Six B5 batch tests cover policy, exact reviews, lock/bundle, guarded preflight, and a
scripted seven-task run through the real loop/report/adapter: 21 candidates, seven
language rejections and seven solves. Model and checker responses in that integration
test are scripted. Three spec/family tests and five separate-checkout guard tests pass.
Real-tool canonical validation reports are results/task_packages/<task>_v5_b5_validation_r1.json.
The full Mac main suite passed: 751 tests, no failures, one skip.

## Deployment

Commit only the explicit B5 code/spec/test/doc list on main; copy that commit onto
collection-b4-launch as collection-b5-launch. Raw run records and GBT artifacts are excluded.
Use a new sibling NSCC checkout, ~/verifiable-stopping-b5, cloned from the clean B4 checkout
at 06228d3b9592dc0bab439cf8272e34e9876e9f9f. The tested prepare_collection_checkout.sh
verifies the expected base and Git-bundle tip, refuses an existing destination and creates
independent Git objects without copying raw results. No old checkout or batch is changed.

The transfer RUN_NSCC.sh verifies checksums, prepares the checkout, unpacks all 42 inputs
and submits collection-b5-r1. PBS requires the full reviewed launch commit and the unchanged
model digest dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364.
Before model calls, NSCC repeats tool/model/commit checks, language probes, reviews,
rebuild checks and full package validation. A saved job ID prevents repeated submission
through the transfer script. A failed or partial live batch is never resumed in place.

No B5 live histories exist yet. These seven tasks cannot be added to GBT training until
actual collection records have been downloaded and verified. No stopping threshold or
benchmark claim follows from the qualification checks.

## D-110: first setup attempt and safe retry

The first NSCC setup stopped before unpacking or qsub: cloning B4 inherited its
`collection-run` branch, and the helper tried to create that same branch. The prior
throwaway tests used a detached source and missed this case. A new regression test
reproduces the exact fatal error against the old helper and passes after the fix.

The helper now checks out the pinned base with a detached HEAD, then fast-forwards to
the exact reviewed launch commit. The original source checkout is never modified.
All six deployment tests and nine B5 batch/spec tests pass (15 targeted tests).
The prior full suite was 751 tests, one skip; no broader rerun is claimed for this fix.

Retry from `collection-b5-retry-transfer` into `~/verifiable-stopping-b5-r2`.
The failed partial `~/verifiable-stopping-b5` and every old batch remain untouched;
no deletion, reset or reuse of the partial clone is required. This remains the first
submission of `collection-b5-r1`, because setup stopped before qsub. The task inputs,
42-file input tar, prompts, repair policy and model digest are unchanged.
