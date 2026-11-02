# Source wave r6 — handoff, 2026-10-28 (new file; earlier handoffs untouched)

Prepared by Claude in an isolated copy of `verifiable-stopping` at `5abbf59` (+ the vs-multifile `support_files_v1.patch`).
No model calls, NSCC jobs, GBT fitting, installations, commits or pushes. Nothing in `verifiable-stopping/`, `vs-multifile/`,
Codex's GBT/replay work, run records or existing packages/pins was modified. Delivered to `URECA/vs-source-r6/`.

## 1. Result in one table

| Count | Value | Meaning |
|---|---|---|
| **Qualified (offline)** | **10** new tasks | all rules met in Python; packages built; controls frozen |
| Validated (real tools) | **0** of the 10 | Icarus/Yosys are not available here — **Codex must validate** |
| Carried in, already validated | 1 | `j80_jump_test` (vs-multifile, validated by Codex 2026-10-28, not yet collected; not counted as r6 yield) |
| Pending | 10 | Mac package validation (+ source screen for the 6 single-file tasks) |
| Hand-read rejected | 52 file groups | see `hand_reads_r6.json` (duplicates, X outputs, > 64 inputs, unresolvable packages, trivial) |
| Overflow | 13 | good enough but held back by a project cap, a one-per-class rule or H1-borderline |
| Backlog | 4 + two dataset items | need a tool probe or a rule change; OpenRTLSet unsampled rows; DeepCircuitX archive |

The aspiration was 30–50. **Actual yield is 10.** The rules were not relaxed. Main limits, in order: the combinational
scope (most files are sequential), per-file licences (most OpenRTLSet repositories only have a repository-level licence),
duplicates of collected function classes, and package dependencies that use `return` (not accepted by the gate's Yosys flow).

## 2. The ten qualified tasks

| Task | Project (new?) | Family | Inputs | Function | Files | Formal-only wrong controls |
|---|---|---|---|---|---|---|
| c910_fadd_close_s0 | openc910 (new project) | thead (with openc906) | 22 | FP16 close-path subtract, compare, leading-one anticipation | 1 | — |
| c910_decd_special | openc910 | thead | 38 | fence / split-instruction decoder with CSR conditions | 1 | W1, W2 |
| abr_barrett | adams-bridge (new) | **adams-bridge (new)** | 24 | exact quotient (mod 4096) and remainder of x / 3329 | 1 | W2 |
| abr_decompress | adams-bridge | adams-bridge | 14 | ML-KEM Decompress_d (d = 1, 5, 11) and mod-q reduction | 3 (2 packages) | — |
| abr_decompose_r1 | adams-bridge | adams-bridge | 23 | ML-DSA HighBits binning with corner case | 2 (1 package) | W1 |
| abr_norm_check | adams-bridge | adams-bridge | 26 | ML-DSA norm-limit check, four modes | 3 (2 packages) | W1 |
| cva5_fp_special | cva5 (new) | **cva5-sfu (new)** | 63 | double-precision classification (low difficulty) | 1 | — |
| hazard3_shift_barrel | Hazard3 (2/4) | wren6991 | 40 | SLL/SRL/SRA with an unusual left fill; rotate ignored | 3 (2 includes) | — |
| uhd_float_to_fixed | uhd (new) | **ettus (new)** | 32 | float32 → Q15 with saturation; exponents 136–254 give 0 | 1 | — |
| uhd_cic_dec_shifter | uhd | ettus | 52 | CIC gain normalisation: g = min(28, ⌈4·log2 rate⌉), slice | 1 | — |

- New projects: openc910, adams-bridge, cva5, uhd (4). New source families: adams-bridge, cva5-sfu, ettus (3). Existing
  families grown: thead +2 (openc906 + openc910 = 6), wren6991 +1. adams-bridge is at the project cap (4).
- Six tasks are single-file and build **byte-identically with the unpatched main packager**. Four need `support_files/v1`.
- Every reference is the unmodified upstream file at a 40-character commit with SHA-256 and a per-file licence header;
  shipped parameter defaults are fixed explicitly in the wrapper.
- Every description was checked against a Python transcription of the source: 0 disagreements (exhaustive for
  abr_decompress; 100k–153k seeded + targeted inputs otherwise; abr_barrett's algorithm was also checked over all 2^24 inputs).
- Controls (P1 + W1–W3) were frozen before any checker run. Each task has ≥1 wrong control caught by the pinned vectors.
  Five wrong controls are **predicted to pass Icarus and need Yosys** (marked `expected_outcome` in the specs); this is the
  bitscan precedent, not a defect. One revision before freezing: abr_norm_check's first W2/W3 drafts were boundary-only;
  they were replaced (modes swapped; enable ignored) and W1 kept as the boundary case.

### Things to watch on the Mac (predictions, not results)

1. **abr_barrett P1 uses Verilog `/` and `%` by 3329** on purpose: it tests whether the formal gate can prove the natural
   solution against the Barrett reference within 60 s. If P1 times out, record it and drop the task — a task whose natural
   solutions cannot be proved is unusable for gated collection.
2. **Package parsing under Yosys** for the adams-bridge packages: `abr_params_pkg` contains `$clog2`, a packed 2-D parameter,
   enums and a packed struct. `decompress_defines_pkg` / `norm_check_defines_pkg` are small. Any parse failure drops that task.
3. **uhd_float_to_fixed** depends on `$signed(SDIFF[7:0]) + $signed(exponent)` wrapping at 8 bits and on `-shift` being an
   8-bit unsigned shift amount. My transcription follows IEEE 1800 sizing; if Icarus/Yosys disagree, P1 will fail against
   the reference and the task must be dropped (do not edit the description to match without a new review).
4. **c910_decd_special**: random vectors rarely hit the opcode patterns, so Icarus feedback is weak (2 of 3 wrong controls are
   formal-only). Same property as bitscan; recorded, not fixed.
5. **hazard3_shift_barrel** ends with `` `ifndef YOSYS `default_nettype wire `endif ``, exactly like r5's Hazard3 task (passed).
6. Source screen: `run_tools_r6.py` screens the **6 single-file** tasks only. Do **not** run `source_audit.tools` on the four
   multi-file tasks (the top file alone cannot compile by design); their check is the package validation.

## 3. Search budget and what it produced (declared before screening: `declaration_r6.json`, amendments A1–A3)

| Source | Budget | Outcome |
|---|---|---|
| S1 existing pool | 762 shape-eligible / width-unknown / dependency-blocked rows from the r4+r5 enumerations (240 in capped projects), 34 repositories re-cloned at recorded commits | 1 qualified (hazard3_shift_barrel). e200 confirmed > 64 inputs; HardFloat still blocked by a multi-module helper file; fpnew/caliptra-aes packages use `return` |
| S2 OpenRTLSet | 48 pages at fixed offsets (754 summarised rows + 20-row probe), 98 repositories, 95 budgeted (A3 raised 40 → 95), 92 cloned, 35,047 files enumerated | 2 qualified, both from an Ettus UHD fork row, traced to byte-identical upstream `EttusResearch/uhd` files. Everything else: generators, standard cells, vendored jt12, or no per-file licence |
| S3 DeepCircuitX | one attempt per route | **inaccessible here**: `huggingface.co` CONNECT 403 from the cloud workspace and from the linked VM; the 1.04 GB zip cannot be read through the web tool; documentation lists no per-module repository/commit/licence fields |
| S4 new GitHub (14 declared + A1 2 + A2 4) | full enumeration, hand read | 7 qualified (openc910 2, adams-bridge 4, cva5 1); A2 added nothing |

Exact failures: `ai-zimo/openroad`, `STARS-Design-Track-2023/Caravel_STARS_2023`, `tilos-ai-institute/macroplacement`
did not clone (600 s timeout while the workspace disk allowance was briefly exhausted; large vendored-design repositories;
not retried). OpenRTLSet `/filter` and `/search` endpoints returned server errors through the web tool; only `/rows` worked.

## 4. Duplicate and family findings

- Excluded as duplicates of collected functions (any width): openc910 booth/PLIC/encode/expand/ff1/FP-shifters, cva5
  clz/priority/one-hot, common_cells lzc/popcount, vendored OpenTitan SECDED in nox, cv-hpdcache and i3c-core, verilog-axi/
  verilog-cam priority encoders (same author as axis_priority_encoder), UHD priority/gray2bin, arcade-1943's vendored jt12,
  usbf_crc16 (same author as usbh_crc16), ao486 `condition.v` (same class as j80_jump_test).
- One per class inside r6: ct_vfmau_lza_simd_half (LZA) and float_to_iq (float→int16) held back.
- **Correction to the 2026-10-26 multi-file screen:** it listed the Hazard3 shifter as > 64 inputs; at the shipped
  configuration it has 40. That is why it qualifies now.
- Proposed family additions are in `source_families_r6_proposal.json` (task_specs/source_families.json NOT edited).

## 5. Remaining backlog (not discarded)

- **Overflow (13):** adams-bridge compress (needs a size-cast probe; contains barrett), power2round, exp_mask, ntt_div2,
  rej_bounded2, hintgen; openc910 compressor_42, lza_simd_half, compare_iid; jt51_mod; UHD float_to_iq, cic_int_shifter;
  cnn-accelerator CALC_UNIT. Plus the r5 overflow (capped cvw/opentitan/openc906/jt12 items).
- **Backlog (4):** cva5 fp_sticky_tracking (needs a Yosys probe of `'{default:...}` on an unpacked array); HardFloat
  converters (need a multi-module helper file); UHD iq_to_float/xxs_to_xxf (need a submodule); UHD usrp1 mrfm shifter.
- **OpenRTLSet:** 131,309 rows, ~0.6 % summarised here. `openrtlset/openrtlset_full_scan.py` (standard library only) pages
  the whole dataset on a machine that can reach huggingface.co and ranks repositories by combinational single-module rows.
- **DeepCircuitX:** list the archive on the Mac (command below) before any decision.

## 6. AI reviews (honest attribution)

`description_reviews_r6.json`: 10 records, reviewer "Claude (AI model)", verdict `approved_pending_tools`, explicitly **not
independent** (same AI wrote descriptions, transcriptions and controls) and **not human certification**. No other model
reviewed these. Human review status in every spec: `pending`.

## 7. Checks run here (cloud workspace, no simulators)

- `gen_r6.py` model checks (0 disagreements; P1 0 distinguishing inputs; every W > 0) → `model_checks_r6.json`.
- Offline source screen → `r6_offline.json`: 10/10 `eligible_pending_tools`.
- Description audit: 10/10 passed. Language contract: every control is clean.
- Packages: deterministic rebuild identical; single-file packages identical under the **unpatched** main packager;
  rebuilt identically from `r6_integration.patch` + pins in a fresh `5abbf59` export.
- `test_wave_r6.py`: 11 run, OK, 1 skipped (real tools). With the unpatched packager: OK (3 skipped).
- Full repository suite with the support_files patch in the isolated copy: 769 run; the same 7 environment failures as an
  unmodified `5abbf59` export (missing untracked run records / no real git history) — no new failure.
- **Not run: Icarus, Yosys, package validation, source tool screen.**

## 8. What Codex should validate next (Mac, from `~/Documents/URECA`; no model calls)

```bash
# 0) throwaway worktree at the base, with the multi-file patch and the r6 files
cd ~/Documents/URECA/verifiable-stopping
git worktree add ../vs-r6-check 5abbf59 && cd ../vs-r6-check
git apply ../vs-multifile/work/multifile_ext/support_files_v1.patch
git apply ../vs-source-r6/r6_integration.patch
cp -R ../vs-source-r6/work/source_wave_r6/packages_v5 work/source_wave_r6/        # the built packages (gitignored)
ln -s ../verifiable-stopping/external_sources external_sources
# 1) add the 20 new pinned files to the gitignored pin folder; -n never overwrites (all paths are new, see INVENTORY)
cp -Rn ../vs-source-r6/external_sources_new/source_audit/ external_sources/source_audit/
# 2) offline + real-tool tests (real-tool class validates all ten)
python3 -m unittest -v work/source_wave_r6/test_wave_r6.py
# 3) durable per-task reports
mkdir -p work/source_wave_r6/validation
for t in c910_fadd_close_s0 c910_decd_special abr_barrett cva5_fp_special abr_decompress abr_decompose_r1 \
         abr_norm_check hazard3_shift_barrel uhd_float_to_fixed uhd_cic_dec_shifter; do
  python3 verilog_eval_demo/task_packager.py validate work/source_wave_r6/specs/$t.json \
    --out work/source_wave_r6/packages_v5 --package-version v5 \
    --report work/source_wave_r6/validation/${t}_v5_r6_validation.json | tail -4
done
# 4) real-tool source screen of the six single-file tasks
python3 work/source_wave_r6/run_tools_r6.py
# 5) regression with both patches
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
# 6) optional, for the next wave: DeepCircuitX listing (1.04 GB download) and the OpenRTLSet lead scan
curl -L -o /tmp/dcx.zip https://huggingface.co/datasets/zeju-0727/DeepCirCuitX_Dataset/resolve/0677711f32c8117c266feed7a96dd02bd8df01ab/deepcircuitX-annotation-data.zip \
  && unzip -l /tmp/dcx.zip | head -200 > work/source_wave_r6/deepcircuitx_listing_head.txt
python3 work/source_wave_r6/openrtlset/openrtlset_full_scan.py --out work/source_wave_r6/openrtlset/openrtlset_leads.jsonl
```
Any task whose validation fails is dropped or replaced in a new folder; descriptions are not edited to fit a tool result
without a new review. A batch proposal after validation: the validated r6 tasks + `j80_jump_test` as `collection_b6`
(adoption steps as in the r5 handoff: specs into task_specs, registry into source_audit, a reproducible package directory,
reviews appended with the batch name, batch lock/runner/branch) — Codex's decision.

## 9. Files (all new; see INVENTORY_r6.txt for SHA-256)

`work/source_wave_r6/`: HANDOFF_source_wave_r6.md, declaration_r6.json, search_r6.py, enum_s4.json, enum_s4b.json,
enum_s4c.json, enum_ortl.json.gz, enum_ortl2.json.gz, openrtlset/{sample_pages.tsv, repo_order.txt, clone_results.txt,
openrtlset_full_scan.py}, hand_reads_r6.py, hand_reads_r6.json, search_summary_r6.json, gen_r6.py, build_r6.py,
model_checks_r6.json, r6_candidates.json, r6_pinned.json, r6_offline.json, build_r6_report.json, run_r6.log,
specs/ (10), packages_v5/ (50, gitignored), test_wave_r6.py, run_tools_r6.py, make_reviews_r6.py,
description_reviews_r6.json, source_families_r6_proposal.json, .gitignore.
`external_sources_new/source_audit/` (20 new gitignored pins incl. licence files). `r6_integration.patch` (39 files, no
existing file changed). The support_files/v1 code change remains vs-multifile's `support_files_v1.patch` (unchanged).
