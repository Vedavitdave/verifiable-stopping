# Next source wave (r5) — handoff, 2026-10-25

Prepared by Claude while Codex verifies B4 and updates the exploratory GBT. Everything lives under
`work/next_source_wave/` (plus pinned upstream sources in gitignored `external_sources/source_audit/`).
No tracked file was modified. Not touched: pilot_batch.py, GBT code, trajectories, labels, decision logs,
current_state.md and description_reviews.json. No model calls, NSCC jobs, fitting, installs, commits or pushes.

## 1. Recovered evidence vs new search

| Item | What it is | Status |
|---|---|---|
| `recovered_r4_search/` | The 2026-10-23 r4 search: declaration, enumerator, `enumeration.json` (52 clone dirs, 3,620 files), multi-file estimate, clone commits, and the plan/overflow list `rolling_pool_r4_plan.md` and `crcchk.py` (both recovered from chat outputs; docs/rolling_pool_r4.md said they were missing) | **Recovered, not rerun.** The clones themselves are in VM scratch, not in the repo; `SHA256SUMS` covers the six files copied from VM scratch; the plan and crcchk.py came from chat outputs afterwards |
| `declaration_r5.json` | Search rules declared before screening (same rules as r4) | new |
| `search_r5.py`, `search_r5_enumeration.json`, `r5_clone_commits.txt` | **New search** of 20 new shallow clones from new authors | new |

New-search counts (2,029 files, 20 repositories):

| Outcome | Files |
|---|---|
| Out on shape (several modules, sequential, size) | 1,478 |
| No per-file licence | 254 (basejump_stl 206, VeriGPU 15, OH headerless 13, RISCBoy 10, …) |
| Shape-eligible single files | 171 (91 OH + 73 lambdalib, almost all single gates/muxes, see note) |
| Dependency-blocked | 57 |
| Over the 64-input bound | 33 |
| Port widths need a hand read | 31 |
| Too close to VerilogEval (A6) | 5 |

Note: OH and lambdalib state their licence as `License: MIT (see LICENSE file …)`, which the existing
detector does not recognise. `search_r5.py` accepts that short form **for search only and tags it**; nothing
from those repositories was selected (all trivial gates), so no licence-rule change is needed.

## 2. Qualified tasks (7) — shortage against the 8–12 target

| Task | Project | Author / relationship group | Function | Inputs | Notes |
|---|---|---|---|---|---|
| j80_scancode_translator | 80x86 | **jamieiles** (new) | PS/2 set-2 → set-1 table, default 00 | 8 | exhaustive tests; nettype rule applies |
| hazard3_onehot_encode | Hazard3 | **wren6991** (new) | OR of positions of set request bits | 16 | exhaustive; see risk 3 |
| pulp_divsqrt_iteration | fpu_div_sqrt_mvp | **pulp-platform** (new) | div/sqrt iteration: digit logic + carry-in + 26-bit add | 55 | Div_start_dly_SI unused (stated) |
| c906_ifu_pre_decd | openc906 | openc906 | RISC-V branch/jump/call/return pre-decode with 40-bit immediates (incl. compressed) | 50 | openc906 3/4 |
| c906_fcnvt_xtoh_sh | openc906 | openc906 | FP narrowing alignment shifter | 64 | fills openc906 to the cap (4/4) |
| jt51_pm | jt51 | jotego | pitch-modulated key code: corrections, wrap, saturation | 23 | jt51 2/4 |
| jt12_eg_step | jt12 | jotego | envelope rate + tick-pattern step decision | 29 | fills jt12 to the cap (4/4) |

Every task: unmodified upstream file at a 40-character commit; shipped parameter defaults fixed explicitly
(Hazard3 W_REQ=16; pulp WIDTH=25); description-only model = source emulation with **0 disagreements**
(`model_checks_r5.json`; exhaustive for the two small tasks, 108k–132k seeded + targeted inputs for the rest);
fixed P1 + W1–W3 controls inside `rtl_language/v1`, each wrong control exposed by ≥1 v5 vector; automated
description audit passed; offline source screen `r5_offline.json`: 7/7 eligible pending tools.
Specs: `specs/<task>.json`. Packages (v5, current checker contract): `packages_v5/` (gitignored, 35 files).

**Relationship groups that must stay together in GBT held-out testing**
- jotego: b4 jt12_pg_detune, jt12_eg_final, jt12_pg_inc, jt51_lin2exp + r5 jt51_pm, jt12_eg_step (6 tasks, one group).
- openc906: b4 c906_booth_code33, c906_plic_arb4 + r5 c906_ifu_pre_decd, c906_fcnvt_xtoh_sh.
- pulp-platform: r5 pulp_divsqrt_iteration **and the existing cv32e40p tasks** (cv32e40p is the former PULP RI5CY core).
- **Existing tasks, newly noticed:** caliptra_axi_addr is ZipCPU/wb2axip code by Gisselquist (vendored), so it
  belongs with zipcpu_iscachable. Their specs were not edited; the splitter must group them explicitly.
- The project-only splitter does not read `relationship_group`; build groups from it explicitly.

Shortage: 7 < 8. The rules were not relaxed. Reasons: most new repositories are sequential or use packages;
basejump_stl and VeriGPU have no per-file licences; crypto rounds (blake2s G, chacha QR) exceed 64 inputs.

## 3. Considered and not selected (overflow / exclusions)

- Excluded on hand read: OH emesh_decode (compares a 4-bit field with decimal 1001 etc., so outputs are
  constant; output cmd_cas never driven); e200 sirv_debug_rom (29-entry array, 5-bit address: entries 29–31
  undefined); openc906 aq_rtu_int (X for no pending interrupt, from r4); oh_7seg_decode (trivial, benchmark-like);
  aq_fadd_shift_sub_single (one shift); HardFloat_specialize (trivial); kronos ALU/branch (package and >64 inputs).
- Overflow for review (not discarded): hazard3_onehot_priority (lowest-set-bit grant, borderline trivial);
  jt51_exp2lin (inverse of b4 lin2exp); usbh_crc5 (CRC family, same project as b4); taxi_penc (priority-encoder
  family already in b1, alexforencich group); cvw hazard/rconlut32/packer/sha256-sigma/csrindextoaddr (cvw at cap).

## 4. Multi-file extension — proposal only, not implemented

Rule (unchanged from the r4 proposal): a spec may list ≤3 extra files from the same repository commit, each
pinned and licence-checked; the packager inlines them into the same single reference file (prefixing their
module/package names), so gate, checker, prompts and existing packages stay byte-identical when unused.
Concrete blocked candidates:

| Candidate | Needs | Inputs | Value |
|---|---|---|---|
| 80x86 JumpTest (x86 conditional-jump test from opcode + flags) | `rtl/FlagsEnum.sv` (an enum typedef) | 24 | new function, jamieiles |
| Hazard3 hazard3_priority_encode | hazard3_onehot_priority + hazard3_onehot_encode | 16 | wren6991 |
| Berkeley HardFloat compareRecFN / recFNToFN / fNToRecFN (vendored in friscv) | recFNToRawFN, isSigNaNRecFN + HardFloat include files; a declared precision (e.g. half) | ~35 at half precision | new author group (Berkeley), FP compare/convert |
| e200 ALU / branch / dispatch / write-back (r4) | e203_defines.v + config.v (define-only headers) | hand read | ~6–10 modules, new project |
| OH csa42/62/92 | oh_csa32 chain | 5–15 | small arithmetic family |
Estimated yield: 8–15 useful tasks across 4–5 new author groups. Not built, as instructed.

## 5. Checks run here and not run

Run (VM, no simulators): model checks; offline source screen; description audit; v5-vector exposure;
package build + identical rebuild; `test_next_wave_r5.py` 8 passed, 1 skipped (real tools); full suite
742 tests OK (54 skips). **Not run (no Icarus/Yosys here): real-tool source screen, package validation.**

Known risks for the Mac run:
1. Real-tool validation may reject a control or a reference; any failure drops or fixes that task in a new folder.
2. `pulp_divsqrt_iteration` and `c906_fcnvt_xtoh_sh` are wide; formal should be easy (adder / shifter) but untested.
3. Hazard3 ends with `` `ifndef YOSYS `default_nettype wire `endif ``. The packager sees the restore, so the
   nettype rule is not applied; under Yosys `none` may stay in force for the wrapper. If Yosys rejects the
   wrapper, the fix is packager-level (decided by Codex), not a source change.

## 6. Exact changed files (all new; nothing tracked was modified)

work/next_source_wave/: HANDOFF_next_source_wave_r5.md, declaration_r5.json, search_r5.py,
search_r5_enumeration.json, r5_clone_commits.txt, gen_r5.py, build_r5.py, run_tools_r5.py,
test_next_wave_r5.py, model_checks_r5.json, r5_candidates.json, r5_pinned.json, r5_offline.json,
build_r5_report.json, description_reviews_r5.json, run.log, .gitignore, specs/ (7 specs),
packages_v5/ (35 files, gitignored), recovered_r4_search/ (8 files + SHA256SUMS).
Gitignored pins: external_sources/source_audit/{80x86,Hazard3,fpu_div_sqrt_mvp}/… and new files under
{openc906,jt51,jt12}/<commit12>/ (existing files there unchanged).
Moved aside (not deleted): URECA/_to_delete/r5_drafts/ (two superseded draft specs with unexposed controls,
first report and model-check output, an accidental work/__init__.py, an error log).

## 7. Commands for Codex (Mac, from the repository root; no model calls)

```bash
python3 work/next_source_wave/run_tools_r5.py                     # real-tool source screen -> r5_tools_checker_v3.json
python3 -m unittest -v work/next_source_wave/test_next_wave_r5.py   # includes real-tool validation of all 7
mkdir -p work/next_source_wave/validation
for t in j80_scancode_translator hazard3_onehot_encode pulp_divsqrt_iteration c906_ifu_pre_decd \
         c906_fcnvt_xtoh_sh jt51_pm jt12_eg_step; do
  python3 verilog_eval_demo/task_packager.py validate work/next_source_wave/specs/$t.json \
    --out work/next_source_wave/packages_v5 --package-version v5 \
    --report work/next_source_wave/validation/${t}_v5_r5_validation.json | tail -4
done
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
```
Regenerate from scratch (deterministic, refuses to overwrite different files):
`python3 work/next_source_wave/gen_r5.py --repo` (needs the clones; see `R5_CLONES`).

To adopt as a batch later (Codex's decision): copy the specs into `verilog_eval_demo/task_specs/`, move
`r5_*` into `task_specs/source_audit/`, rebuild into a new `external_sources/task_packages/v5_collection_b5_r1`,
append the reviews to description_reviews.json with the batch name, then add the batch configuration.
