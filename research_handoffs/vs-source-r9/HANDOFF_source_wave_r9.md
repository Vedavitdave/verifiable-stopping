# Source wave r9 and licence audit (Claude, 2026-11-02)

B7 (job 26085216.pbs101), its checkout, inputs and results were not touched. Only `vs-source-r9/` was
written. No rule was changed and nothing was admitted.

## r9 sourcing — actual yield: 0 candidates

**Declaration.** `work/source_wave_r9/declaration_r9.json` was written before any metadata was read.
Amendment A1 was added before any clone.

**Search.**
- TinyTapeout tt09, tt10, ttihp-0p2 and ttihp-0p3: 599 projects in total.
- Filtered by metadata keywords, excluding every repository cloned in r8: 86 projects.
- **58 pre-excluded under A1** as plain adders/multipliers (H1). They are dominated by one NYU ECE2204
  4×4 array-multiplier lab.
- 28 upstream repositories selected: 26 cloned, 2 failed (private, or the commit no longer exists).

**Screen.** 85 files screened, 0 usable (`hand_reads_r9.json`, 29 rows with reasons):
- 23 files have no per-file licence;
- the shape-eligible files were duplicates (4-bit ALU with flags, Hamming), template example code, or a
  single shift;
- the others are sequential, segment tables, or over 64 inputs.

Nothing rejected or deferred in r6–r8 was carried forward. With no candidate, **there is nothing to probe
for r9**.

## Licence audit (`work/licence_audit/LICENCE_AUDIT_R8.md`, `licence_only_files_r8.json`)

**Count.** The 68 files are confirmed. They come from 26 repositories and 23 author families. Applying the
rules the enumerator never reached:
- 6 fail A4 (too many inputs);
- 29 fail A7 (dependencies);
- 31 fail a hand rule;
- **2 useful tasks remain, both from one family** (afasolino/tt06_posit: posit adder core and posit
  encoder).

**Licence evidence.** All 26 repositories carry the byte-identical TinyTapeout template Apache-2.0 LICENSE.
None has a licence statement in its README or info.yaml.

**Ten strongest, one per family.** The audit tabulates ownership and provenance signals for each:
- name mismatches in 3 repositories;
- template "Your Name" headers;
- the posit files cite a FloPoCo-based paper and resemble generator output, a provenance question.

**Policy proposal (A5-R, for review only).** Repository-level evidence would be accepted only if every
other rule passes and:
- the owner, commit author and metadata names agree;
- the file is not vendored or generated;
- there are no conflicting notices;
- template inheritance is recorded;
- the decision is made by a human reviewer;
- A5-R tasks are tagged so they can be removed if the policy is reversed.

Whether template inheritance alone suffices is left to you. No legal certainty is claimed.

## One Mac command (optional evidence probe; does not admit anything)

```bash
cd ~/Documents/URECA/vs-source-r9/work/licence_audit && python3 probe_tools_licence_evidence.py --repo ~/Documents/URECA/vs-launch-b6-retry
```

It checks only whether the real tools accept the posit adder (`add.v` + 2 submodules, pinned at
`7d8d4bdf`).

## Takeaway

Under the current rules the accessible multi-author pool is close to exhausted. Further sourcing needs one
of two things:
- new per-file-licensed repositories, which are rare among student designs;
- a decision on A5-R.

Even with A5-R, the r8 pool would add about two tasks from one family.
