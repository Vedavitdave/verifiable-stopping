# Codex written ALU approval — collection_b7

**Approved for collection_b7 preparation.** The ALU's full Mac validation and
written review were already completed in the combined pack_r8 handoff. The
vs-alu-jku copy matches that validated spec and all five package files exactly.
No new real-tool run is needed solely because the unchanged files were copied.

The correct P1 is formally equivalent, with zero simulation mismatches. W1-W5
all have formal counterexamples, with measured mismatches 8, 18, 38, 39 and 121.
Reference self-checks, gate preflight and real-checker scripted loop/adapter pass.
The description preserves all selectors, wrapping arithmetic and the source's
unusual inc/dec flag conditions. These facts were checked against the existing
report and the delivered source/description; no controls were rewritten.

The standalone delivery's original checksums were verified. PMP's spec and all
five package files also match the validated delivery and remain approved.
B7_CODEX_APPROVALS_2026-11-02.json contains explicit prompt-hash-bound approvals
for both tasks and evidence-report hashes. Append these records when adopting
the batch; preserve attribution to Codex as AI, not human certification.

There is no remaining written-review blocker. Prepare B7 config, lock, bundle,
runner, regression checks and deployment rehearsal now. Keep all B6 settings,
include all three pinned sources/dependencies, and keep old records untouched.
NSCC must repeat validation before generation. No job was submitted here.

Grouping: use family:muehlbachler-jku for this author/project now and retain the
possible JKU-course link as metadata. There is only one collected/proposed JKU
project, so choosing a broader course grouping cannot change today's split.
Review relatedness before adding another course project; do not claim that all
course authors share code. PMP stays grouped with T-Head. No project cap changes.

Evidence:
URECA/vs-pack-r8/work/pack_r8/MAC_REVIEW_2026-11-02.md
URECA/vs-pack-r8-check/work/pack_r8/validation_mac/jku_alu16_flags_v5_validation_r1.json

This note corrects the stale status in the supplied handoff; the original handoff
and delivered files are preserved. No models, data, benchmarks, code, tools or
checker rules changed. No new model calls, jobs, installs, commits or pushes.
