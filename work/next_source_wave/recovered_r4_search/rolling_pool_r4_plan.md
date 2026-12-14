# Rolling task pool — audit r4, wave 1, and the multi-file proposal (draft for D-106)

**Status (2026-10-23):** draft. The search and the wave-1 task models are done. Repo files (registry, pins, specs,
packages, tests, decision log) are **not written yet**, because the link to the computer dropped mid-session.
No model calls, jobs, installs, contract changes, commits or pushes.

## 1. What changed in the approach

- **Before:** small batches (4–6 tasks), each with its own launch.
- **Now:** a **rolling pool** with a target of **20–30 more usable problems**. Tasks are prepared continuously and
  grouped into one collection run when enough are validated (suggested: a group of about 12).
- **Unchanged checks:**
  - description checked against an emulation of the source;
  - P1 + W1–W3 validation candidates;
  - Mac real-tool validation;
  - licence and provenance;
  - benchmark separation.
- **The cap of 4 per project** is now a balancing choice. Good extra tasks are listed as **overflow** for your review,
  not dropped.
- **Exploratory GBT fitting** carries on alongside. The readiness thresholds govern research claims, not whether you
  may fit.

## 2. Declared search r4 (declared before screening)

- **Scope:** every `.v`/`.sv` file in the **41 earlier clones plus 11 new shallow clones**, each at a recorded
  commit. The new ones are e200_opensource, jt12, jt51, serv, basic_verilog, openc906, cv32e40s, verilog-pcie, zbasic,
  core_usb_host and hdmi.
- **Excluded paths:** test, sim, verification, vendor and docs paths.
- **Automatic rules:**
  - A1: one module per file;
  - A2: combinational;
  - A3: 10–150 logic lines;
  - A4: ≤ 64 input bits at the shipped defaults;
  - A5: a per-file licence;
  - A6: benchmark separation (VerilogEval hash and similarity, keywords);
  - A7: dependencies recorded.
- **Hand rules:**
  - H1: not trivial;
  - H2: not a near-copy or parameter variant;
  - H3: describable;
  - H4: variety;
  - H5: overflow kept.
- **No selection used any model result.**

**Honest counts (3,620 files):**

| Outcome | Files |
|---|---|
| Out on shape: several modules, sequential or wrong size (A1–A3) | 2,782 |
| No per-file licence (A5) | 221 (basic_verilog 132, ice-chips 32, serv 22, projf 9, jt12 7, …) |
| Port widths need a hand read | 181 |
| Blocked by a dependency (include, package or other module) | 167 |
| Over the input bound at the shipped defaults | 114 |
| **Shape-eligible single files** | **155** |

**What happened to the 155 shape-eligible files:**
- About 56 are near-identical SECDED encoders and decoders in opentitan and caliptra. That family was already used in b2, and the files are vendored copies of each other.
- Many are wiring or buffers (H1).
- Several repeat a function we already have: popcount, find-first-one, iscachable, sha256-k.
- cvw and opentitan are already at the cap.
- After these hand rules, **8 were selected for wave 1** and the rest are listed as overflow (§4).

## 3. Wave 1 — 8 tasks, 5 new repositories

| Task | Repository (new) | Function | Inputs |
|---|---|---|---|
| jt12_pg_detune | jt12 | FM key code + signed, limited detune | 17 |
| jt12_eg_final | jt12 | envelope attenuation with modulation and saturation | 28 |
| jt12_pg_inc | jt12 | signed offset + octave shift (phase increment) | 23 |
| jt51_lin2exp | jt51 | sample → mantissa/exponent (sign-aware run length) | 16 |
| usbh_crc16 | core_usb_host | one byte of USB CRC-16 | 24 |
| c906_booth_code33 | openc906 | radix-4 Booth partial-product selector | 36 |
| c906_plic_arb4 | openc906 | 4-way priority arbitration tree with tie rules | 56 |
| serv_rf_if | serv | register-file port routing for a bit-serial core | 36 |

**Relationships recorded:**
- jt12 and jt51 have the same author (jotego). For held-out splits, group them as one family.
- core_usb_host is by the same author as the earlier ultraembedded riscv and biriscv clones; no task from those was used.

**Checks done (cloud, Python):**
- The description-only model agrees with the source emulation on every input for jt12_pg_detune and jt51_lin2exp.
- It also agrees on 100,000 seeded random inputs plus targeted cases for the six wider tasks: **0 disagreements**.
- Every P1 matches, and every W1–W3 differs from the reference.
- The USB CRC equations were matched to the standard reflected update (polynomial A001) on 2,000 random cases.

**Still needed for each task (on the computer):**
1. r4 registry, pin and offline screen.
2. Check v5-vector exposure and the description-word audit. The packager rejects some code words; "case" appears in the plic text and may need rewording.
3. Write the specs and AI reviews (collection pool only, not independent).
4. Build into `v5_pool_r4_w1`. serv_rf_if leaves `` `default_nettype none `` in force, so the nettype rule applies.
5. Tests, then Mac validation.

**Excluded on hand read (with reason):**
- **aq_rtu_int:** the reference outputs X when no interrupt is pending, a reachable input, so the behaviour cannot be specified.
- **aq_cp0_cache_inst, aq_idu_expand_32, aq_mmu_sysmap_hit, aq_fdsu_right_shift:** trivial.
- **gated_clk_cell, BUFGCE, el2 buffers:** clock or buffer cells.
- **cv32e40s popcnt and ff_one:** same function as b1 tasks.

## 4. Overflow and reserve (for your review, not discarded)

- **openc906 (beyond 2):**
  - aq_ifu_pre_decd (50 inputs, 90 outputs, branch pre-decode; strong);
  - aq_fadd_shift_sub_single;
  - aq_fcnvt_xtoh_sh;
  - aq_vdsp_8_bit_ff1 (find-first-one family).
- **jt12 / jt51:** jt12_eg_step, jt12_eg_pure, jt12_pg_sum, jt51_pm, jt51_exp2lin (the inverse of lin2exp; a relative).
- **core_usb_host:** usbh_crc5 (CRC family).
- **cvw (at cap):** hazard, rconlut32, packer, sha256 sigma, csrindextoaddr, fdivsqrtuslc4/uslc4cmp, fhazard.
- **e200:** sirv_debug_rom (table); the GPIO port muxes are mostly wiring.
- **Not recommended:** the remaining SECDED variants (near-identical), ecc_mult_dsp (multiplier checker cost), the sha512 constants (same family as sha256-k).

## 5. Multi-file proposal: `support_files/v1` (proposal only, not built)

**Concrete blocked candidates:**
- e203 ALU/branch/dispatch/write-back modules (about 10): need one `` `include "e203_defines.v" ``, which pulls in `config.v`. Both are define-only headers.
- cvw aesmixcolumns32 / aesinvmixcolumns32 / aesinvsbox64: need one Galois or S-box submodule.
- cvw priorityaomux: needs or_rows + priorityonehot.
- cvw ext: needs mux.
- opentitan prim_leading_one_ppc: needs prim_util_pkg.
- openc906 aq_falu_ctrl / aq_fcnvt_ctrl: need gated_clk_cell. This needs a hand check: it is a clock cell.

**The rule:**
1. A spec may list **≤ 3 support files** from the **same repository and commit**. Each is pinned by sha256, has its own licence check, and has a role: include, package or combinational submodule.
2. The packager builds the **same single reference file** as today:
   - declared includes are inlined at their `` `include `` line;
   - packages and submodules are placed before the core module;
   - their names are prefixed `pkg_<task>_`, using the existing code-aware renamer extended from one name to a list.
3. The gate, checker, simulator, candidate prompt and language contract are **unchanged**.
4. When the field is absent, every package is **byte-identical** (tested, as with module_rename and nettype_restore). The manifest records the rule only where it is used.
5. **Not allowed:** sequential submodules, vendor primitives, flop-macro headers (common_cells `registers.svh`), and generated or missing headers. Assertion-macro headers (`prim_assert.sv`) would be a separate, later decision.

**How much it unlocks (scratch resolver over the 400-odd licensed, dependency-blocked combinational tops):**
- Unlocked with ≤ 3 support files: **12**. These are cvw 6 (at cap), caliptra 3 (trivial buffers and muxes), openc906 2 and e200 1.
- **A refinement I could not finish:** counting define-only headers as zero logic should move about **10 e203 modules** into "unlocked", subject to a hand read of their widths.
- Still blocked: **349**. The main reasons are:
  - 139 instantiate flop libraries (they are really sequential);
  - 86 have missing or generated includes;
  - 56 need assertion-macro headers;
  - 34 are ambiguous;
  - 15 need vendor primitives.
- **Realistic yield: about 6–12 useful new tasks**, mostly e203 (cap 4) plus a few overflow.

**Cost:** about 60–100 lines in `task_packager.py` plus tests. It is worth doing because e200 is a new project with several varied functions (ALU, branch resolve, dispatch). It is not a large unlock.

## 6. The main bottleneck

The biggest limit is **not** the single-file rule:
- **Most open RTL is sequential:** 2,782 of 3,620 files fail on shape, mostly flops or several modules per file. The combinational-only scope is the binding constraint.
- **The per-file licence rule** removes whole repositories (basic_verilog, ice-chips, most of serv).
- **The cap** binds on the richest projects (cvw, opentitan).

The multi-file extension adds a modest, mostly single-project gain.
