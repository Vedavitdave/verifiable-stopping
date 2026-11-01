# PMP full Mac validation — PASSED

c910_pmp_comp_hit passes all package checks using Icarus 13.0 and Yosys
0.69+post with the unchanged B6 retry checker at 699ac43. The description
covers the source's disabled NA4 mode and mode-independent endpoint output.

- Reference simulation: 852 vectors, zero mismatches and no undefined outputs.
- Reference self-equivalence and gate preflight: passed.
- Correct P1 rewrite: EQUIVALENT, 0.064 s formal-check time.
- W1–W5: all five get formal counterexamples and all fail the pinned simulation.
- Measured mismatch counts: W1 385, W2 2, W3 1, W4 2, W5 81; exact agreement
  with the frozen Python predictions. Test vectors and controls were not changed.
- Scripted real-checker loop and adapter: all assertions pass, including language
  rejection and the constructed sampled-pass/formal-reject path. Scripted model
  responses are not live repair histories or GBT data.
- All 14 delivered hashes and all five package files remain unchanged.

The 60-bit space was not exhaustively simulated. Formal equivalence establishes
P1 correctness under the pinned checker assumptions; the sampled test is not a
claim of complete bug coverage. W2–W4 are caught by very few directed vectors.

Task is ready for adoption into a named batch with hash-bound AI review, lock,
complete dependency transfer and runner. NSCC must revalidate before generation.
No live job was submitted; the existing GBT dataset remains 410 labelled states.
The ALU is still at compatibility-pass stage until its own package arrives.

Full report:
URECA/vs-pmp-check/work/pmp_c910/validation_mac/c910_pmp_comp_hit_v5_validation_r1.json

Operational note: the supplied shell script's checksum pipeline ends in
`|| true`, so it does not itself enforce failure on a bad checksum. Codex ran a
separate strict hash assertion before execution and reverified all 14 hashes
afterwards. For future scripts, make the checksum command fail directly rather
than filtering/masking its exit status. The delivered script is preserved.

Only the new isolated vs-pmp-check worktree and new review/log files were written.
No shared checker, main tracked file, old collection, model or benchmark changed.
No installs, live model calls, jobs, commits or pushes.
