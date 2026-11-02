# R7 Mac compatibility review — 2 November 2026

All 29 delivered files retain their original hashes. Checks used Icarus 13.0 and
Yosys 0.69+post with formal_equivalence/v3 from B6 retry commit
699ac43e448865c303f52c8c2ffd64048b16cc1a. No source, dependency, reference,
checker, package, old collection, benchmark or GBT artifact was modified.

Eight candidates were probed. Six pass compatibility; two fail Icarus.
This is not full task qualification: no descriptions, correct/wrong controls,
packages or collection runs were produced.

| Candidate | Tool outcome | Next action |
|---|---|---|
| c910_pmp_comp_hit | PASS | Proceed to description, controls and packaging |
| cva5_fp_sticky | FAIL Icarus, whole-array default assignment syntax | Exclude under current tools; do not rewrite source |
| uhd_fixed_to_float | FAIL Icarus, WIDTH parameter absent from binary_encoder | Exclude pinned configuration; do not patch dependency |
| abr_ntt_div2 | PASS | Deferred: usefulness/borderline simplicity |
| abr_rej_bounded2 | PASS | Deferred: usefulness/borderline simplicity |
| c910_compressor_42 | PASS | Deferred: usefulness/borderline simplicity |
| cnn_calc_unit | PASS | Deferred: usefulness/borderline simplicity |
| jt51_mod | PASS | Deferred: usefulness/borderline simplicity |

The first probe report covers the three stronger candidates. A separate runner
changes only output-report and work-directory names for the remaining five.
The original script and first report are unchanged. Runner hashes and the precise
changes are recorded in probe_runner_provenance_mac.json.

## Strong-candidate evidence

PMP: Icarus compilation succeeds; Yosys self-equivalence is EQUIVALENT in 0.117 s;
the inferred interface has 60 input bits and two output bits. All 4,098 sampled
binary vectors produce defined outputs. This is a defined-output sample, not an
exhaustive functional test of the 60-bit space or proof of an English description.

Sticky: Icarus reports a malformed statement at assembled line 57, the assignment
`tier = '{default: '0};`. Yosys and output screening were not run after compile
failure. This is not a claim that the SystemVerilog is invalid generally.

Fixed-to-float: Icarus rejects the nested WIDTH parameter override because the
pinned binary_encoder declares SIZE instead. Yosys/output screening were not
run after this failure. No repair of upstream source is authorised by this probe.

## PMP packaging handoff

Freeze an explicit description, interface and P1 plus at least three wrong
controls before full package testing. Preserve the header and top hashes from
the shortlist; use the already supported bounded dependency mechanism. Keep
this task in family:thead with openc906 and openc910. The project is 3/4 only
if this task is subsequently admitted; it is not collected yet.

Do not substitute standard RISC-V PMP behaviour for the actual pinned source:
- mode 00 is OFF; mode 10 (labelled NA4) is always false in this implementation;
- the upper-endpoint comparison output is meaningful in every mode;
- TOR is lower-bound flag AND strict upper-endpoint comparison;
- NAPOT derives a mask from low trailing ones, including all-one corner cases;
- the address and configuration fields have different widths (28 and 29 bits).
Use exact bit widths, binary-input scope, all modes and boundary cases in the
spec. Any mathematical restatement must be checked against the real source.

Then perform reference self-check, correct-control equivalence, wrong-control
counterexamples, test coverage and the scripted loop/adapter validation. Do not
call the task ready to collect until those pass. No reason to change the shared
checker contract, output limit, support-file cap or licence rules in this step.

Reports: probe_results_r7.json (strong three), probe_results_remaining_mac.json
(other five), mac_review_summary.json, probe_mac.log, probe_remaining_mac.log
and retained per-candidate work folders. Main and both B6 launch checkouts retain
their original tracked state. No model calls, jobs, installs, commits or pushes.
