# R8 Mac compatibility review and corrected R7 status

The 30 delivered files retain their original hashes. The new ALU was checked
with Icarus 13.0 and Yosys 0.69+post, formal_equivalence/v3, from clean B6 retry
checkout 699ac43e448865c303f52c8c2ffd64048b16cc1a. No checker rule, reference
source, old collection, GBT artifact or benchmark file was changed.

## New R8 result

jku_alu16_flags passes Icarus compilation and Yosys self-equivalence in 0.114 s.
Its interface has 36 input bits and 21 output bits. The 4,098 binary test vectors
(all-zero, all-one and seeded random) produced no X/Z outputs. This is not an
exhaustive function check, description review or full package validation.

## R7 reconciliation

The R8 handoff's statement that all three R7 carryovers are unchecked is stale.
Their tops, parameter values, source/dependency hashes and roles match R7 exactly,
so the saved Mac results apply without rerunning unchanged sources:

| Candidate | Result | Action |
|---|---|---|
| c910_pmp_comp_hit | PASS | Package next |
| jku_alu16_flags | PASS, new R8 evidence | Package next |
| cva5_fp_sticky | FAIL Icarus whole-array assignment syntax | Exclude under current tools |
| uhd_fixed_to_float | FAIL Icarus undeclared WIDTH parameter in dependency | Exclude pinned configuration |

Do not carry the failed pair forward as unchecked in another wave. Do not patch
them to force acceptance. The five smaller R7 candidates passed compatibility,
but remain deferred on usefulness; R8 adds no acceptance decision for them.

## Next packaging work: exactly two candidates

Follow the existing spec/package/control protocol. Freeze a full binary-input
behaviour description, exact interface, one correct control and at least three
wrong controls before any full package testing. Retain the source commits and
hashes. Use unchanged v5 packages / formal_gate/v4 / formal_equivalence/v3 /
rtl_language/v1 and existing size, dependency and project caps.

PMP: follow the pinned source, not general RISC-V expectations. NA4 mode is
always disabled here; the upper-endpoint comparison output applies to every mode.
Describe the 28-bit address, 29-bit configuration, TOR bounds and trailing-one
NAPOT mask, including all-one cases. Keep this in the T-Head group.

ALU: specify all selector values, including no-op and invalid selectors, and all
five status bits. Give the literal bit conditions for increment/decrement flags,
which are unusual; do not replace them with textbook carry/borrow definitions.
State modulo-65536 arithmetic, one-bit shift/rotate behaviour, and how zero/sign
and invalid-operation flags are produced. Use the exact pinned author/project
and retain the conservative JKU-course relationship note for future grouping.
P1 must reproduce the source's flags as well as its result.

Neither task has a description, frozen controls or package yet. Both must still
pass reference self-check, P1 equivalence, wrong-control counterexamples, sampled
test coverage and the real-checker scripted-loop/adapter validation. These are
not new repair histories or training rows. Do not submit a live collection yet.

## Rule proposals

No licence, generated-header, support-file or benchmark-overlap rule was changed.
The Vortex report does not support assuming a file-count increase alone fixes
tool compatibility. Keep those proposals separate from these two usable leads.
Repository-only licence candidates require a separate provenance-policy review;
none was admitted by this probe.

Evidence: probe_results_r8.json covers the new ALU only. The reconciled four-row
view is reconciled_mac_results_r7_r8.json; R7 evidence paths and report hashes are
recorded there. delivery_and_carryover_check_mac.json records exact carryover
matching. All delivered source bytes and original handoffs remain unchanged.
No model calls, jobs, installs, training, commits or pushes were performed.
