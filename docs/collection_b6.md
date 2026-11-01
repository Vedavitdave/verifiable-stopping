# Collection B6 — 1 November 2026

Eight newly qualified tasks: c910_fadd_close_s0, c910_decd_special, abr_barrett,
cva5_fp_special, hazard3_shift_barrel, uhd_float_to_fixed, uhd_cic_dec_shifter,
and j80_jump_test. The first seven are the usable r6 delivery; JumpTest is the
previously qualified multi-file task. Three r6 tasks using unsupported packed
array package parameters remain excluded. No reference or description was changed
to make a failed source pass.

One run per task, seed 0, temperature 0, Qwen2.5-Coder 7B, 2048 output-token limit,
baseline repair ladder, fixed 20 attempts and hard cap 20. GBT stopping is OFF.
Package v5, formal_gate/v4, formal_equivalence/v3 and rtl_language/v1 are unchanged
from B1–B5. The purpose is additional repair histories for subsequent GBT fitting.
Qualification tests and scripted model responses are not collected training data.

The launch incorporates bounded support_files/v1 packaging and the validator fix
that selects a measured sampled-failing wrong control when the first wrong
control is formal-only. The decoder uses W3 for that scripted failure; its frozen
controls and prompt remain unchanged. All 8 package filesets retain their earlier
validated bytes. Dependency files are explicitly included in the locked transfer,
not assumed to exist on NSCC. There are 51 inputs: 40 package files and 11 unique
upstream source/dependency files.

Reviews are AI technical reviews, not independent human certification. They bind
to the exact prompt hashes and this batch. Source family metadata adds openc906
and openc910 to T-Head and records the existing Hazard3/Nyuzi functional-overlap
constraint. Future fits must merge both family and overlap constraints
transitively. Existing models and predictions are not retroactively changed.

Barrett's natural divide/remainder correct control previously required 53.672 s
of the 60 s solver budget on the Mac. NSCC must pass its own validation before
any generation. Do not raise the budget automatically if it fails.

Use a new NSCC checkout cloned from the clean B5 launch checkout at
 d3e55764d1d8cf5fb178873146e3c4a8fc2f66b2.
The existing prepare_collection_checkout.sh verifies the source/base and bundle
tip and refuses an existing destination. No old checkout, batch, labels, default
VerilogEval behavior or GBT artifacts should be edited. The runner performs the
usual code/model/input/review checks and revalidates all tasks before model calls.

The input bundle is f14918ff3dc2ab4a05a5e1b38214fa4bc4c706d177fd525b59f9badeda5ba3d8.
Local evidence is in work/collection_b6; the final readiness report states actual
test outcomes and deployment status. No job is submitted by building this bundle.

Final Mac checks: all eight canonical package validations passed. The full suite
ran 776 tests with no failures and one skip; the three validator-selection tests
also passed separately. A clean launch checkout passed all 27 B6/support/control
selection tests and rebuilt every package using only the transfer's inputs.
The initial suite run caught a missing status_note in new review records; this
was corrected before the passing rerun. Original failure logs are retained.
