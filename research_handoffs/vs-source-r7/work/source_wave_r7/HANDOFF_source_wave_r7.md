# Source wave r7: AWAITING REAL-TOOL CHECKS (Claude, 2026-11-02)

**Status:** this wave stopped at step 2 of the probe-first workflow (D-112). Neither the cloud workspace
nor the linked computer's Linux VM has Icarus Verilog or Yosys, and installs were not allowed. So no
description, interface spec, control or package was written, and **no task is accepted**. Eight
candidates are pinned with every dependency and are waiting for one Mac probe run. Only three are strong.
Five are H1-borderline and need your judgement even if they pass. The 8–12 target is **not** met.

Base: snapshot of `vs-launch-b6` (collection-b6-launch dc7a56c). Only `vs-source-r7/` was written. The main
checkout, B6, results, GBT models and benchmark files are untouched. Rules are unchanged from r6:
combinational, ≤64 inputs, per-file licence plus repository licence, project cap 4, one task per function
class, ≤3 support files, checker v3, rtl_language/v1. The search was declared before screening in
`declaration_r7.json`, with amendment A1 recorded before its repositories were read.

## Candidates

| # | Candidate | Project (after) | Group | Inputs | Function | Files | Flags |
|---|---|---|---|---|---|---|---|
| 1 | c910_pmp_comp_hit | openc910 3/4 | thead (+1 → 7) | 60 | PMP OFF/TOR/NA4/NAPOT address match | top + `cpu_cfig.h` (unit_prelude, `PA_WIDTH`) | strong |
| 2 | cva5_fp_sticky | cva5 2/4 | cva5-sfu | 35 | sticky bit of a right shift | 1 | strong; probe risk: `'{default:'0}`, 2048-bit tiers |
| 3 | uhd_fixed_to_float | uhd 3/4 | ettus | 16 | Q15 → float32 with leading-one normalisation | top + 3 submodules (all slots) | strong but **related** (inverse of uhd_float_to_fixed); probe risk: `.WIDTH` passed to binary_encoder, whose parameter is `SIZE` |
| 4 | abr_ntt_div2 | adams-bridge 2/4 | adams-bridge | 23 | halving modulo q = 8380417 | 1 | H1-borderline |
| 5 | abr_rej_bounded2 | adams-bridge 3/4 | adams-bridge | 5 | valid if < 15, value mod 5 | 1 | H1-borderline, tiny |
| 6 | c910_compressor_42 | openc910 4/4 | thead (→ 8) | 40 | 4:2 carry-save compressor | 1 | H1-borderline |
| 7 | cnn_calc_unit | cnn-accelerator 1/4 | **new** (8krisv) | 54 | five product-minus-one sizes, truncated | 1 | H1-borderline, student project, GPL-3 |
| 8 | jt51_mod | jt51 3/4 | jotego (+1 → 7) | 7 | YM2151 algorithm routing | 1 | H1-borderline |

Exact fingerprints are in `probe_shortlist_r7.json`: 40-character commit, every file's SHA-256 and role,
per-file licence detector output, repository licence file and VerilogEval overlap. All overlaps are ≤ 0.43,
below the 0.6 review threshold. Pinned bytes are in `external_sources_new/source_audit/<project>/<commit12>/`,
with each repository's licence file.

The full candidate table, including 34 rejected rows with reasons, is in `hand_reads_r7.json`. Main
rejections:
- Three adams-bridge files (exp_mask, power2round_core, hintgen) and compress import the packed-array package.
- No RISC-V compressed decoder is admissible (too long or sequential).
- Vortex graphics units (stencil op, texture wrap and format) need more than 3 support files through their
  include chain. This is the one place where a rule, not the source, is the blocker.
- The OpenRTLSet sample produced only generators, cells or files without per-file licences.
- DeepCircuitX is inaccessible.
- OC-14 qmult and cc_onehot already have real-tool rejections on record.

## Groupings to preserve

T-Head (openc906 + openc910), jotego (jt12 + jt51), PULP, Gisselquist, the Hazard3/Nyuzi overlap group,
ettus, adams-bridge and cva5-sfu are unchanged. cnn-accelerator would be a new family. uhd_fixed_to_float
must stay in the ettus group with uhd_float_to_fixed; it computes the inverse function.

## Next Mac commands (Codex; no model calls, no installs)

```bash
cd ~/Documents/URECA/vs-source-r7/work/source_wave_r7
# integrity of what was delivered
shasum -a 256 -c ../../INVENTORY_r7.sha256 | grep -v ': OK$' || echo ALL_OK
# the one batch probe: hashes, iverilog compile, checker-v3 Yosys self-equivalence, Icarus x/z screen
python3 probe_tools_r7.py --repo ~/Documents/URECA/vs-launch-b6
# -> probe_results_r7.json (+ logs in probe_work_r7/); it refuses to overwrite an existing result
```

Then return `probe_results_r7.json`. Steps 3–4 (description, interface, frozen P1 + ≥3 wrong controls,
package, full validation) are written only for candidates that pass. Failed probe reports are kept and the
exclusion explained. No reference is edited to clear a failure. For example, if `binary_encoder`'s
`.WIDTH` override breaks uhd_fixed_to_float, it is dropped, not patched.

Optional, for the next sourcing wave (needs huggingface.co, which is blocked here):

```bash
curl -L -o /tmp/dcx.zip https://huggingface.co/datasets/zeju-0727/DeepCirCuitX_Dataset/resolve/0677711f32c8117c266feed7a96dd02bd8df01ab/deepcircuitX-annotation-data.zip && unzip -l /tmp/dcx.zip | head -300 > deepcircuitx_listing_head.txt
python3 ~/Documents/URECA/vs-r6-check/work/source_wave_r6/openrtlset/openrtlset_full_scan.py --out openrtlset_leads.jsonl
```

## Decisions for the user

1. Accept or reject the five H1-borderline candidates (4–8) before anyone writes descriptions for them.
2. Accept uhd_fixed_to_float as a related-but-different function, grouped with ettus.
3. A realistic next source needs a rule decision. Either raise the support-file limit beyond 3 (this would
   unlock Vortex graphics units, e.g. the stencil op), or accept the short-form per-file licence line
   (`License: MIT (see LICENSE …)` in OH!). Neither change was made here.

## Checks run here and not run

Run (no simulators):
- automatic A1–A7 screen of the 12 new repositories (`enum_r7*.json`)
- hand reads
- licence detection on every pinned file
- VerilogEval overlap
- one Python check of the rej_bounded2 mod-5 trick (all 15 valid inputs agree). This is Python only.

**Not run:** Icarus, Yosys, probe, package validation. Nothing here is real-tool evidence.
