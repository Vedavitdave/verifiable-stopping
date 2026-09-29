# OpenCores 20-module feasibility pilot — manifest

**Status: bounded data-screening only.** Per D-47, this screens candidate modules from
OpenCores (the source selected in `docs/golden_rtl_source_audit.md`) against the
pilot's pre-declared inclusion rule, using **only official OpenCores project
pages/downloads** (`opencores.org` and its `websvn`/`ocsvn` SVN browser — no
unofficial GitHub mirrors were used as source material). For every candidate: the
interface and dependencies were inspected, and **only an Icarus Verilog
compile/interface feasibility check was run** (`iverilog -g2012 -t null`, no
testbench, no elaboration beyond default/overridden parameters). **No mutations
were introduced, no formal-equivalence tool was installed or run, and no LLM
agent call was made.** Downloaded source lives in the gitignored
`external_sources/opencores_pilot/` working directory (see `.gitignore`) and is
**not** committed to Git; this manifest is the durable record of what was found.

**Compiling is not "golden."** A clean `iverilog` compile only means the file
parses and elaborates under this toolchain with the given parameters — it says
nothing about functional correctness, and is not itself a claim that any module
is a valid golden reference. That determination is out of scope for this pilot.

**Final result, after three bounded screening rounds: 38 candidates screened,
across 22 distinct official OpenCores projects — 18 fully eligible, 2
parameter-configured eligible, 2 licence-pending, 16 rejected.** Combined
usable (fully eligible + parameter-configured eligible) = **20 of 20 — the
target is MET**, reached on the third round and the search stopped
immediately at that point, per the pre-declared stop rule (licence-pending
modules do not count toward the 20). See "Final summary" at the end for the
full count breakdown, category mix, and the most common rejection reasons.

**Four dispositions, not two.** A candidate that compiles is not automatically
"eligible" — this manifest distinguishes:
- **FULLY ELIGIBLE** — compiles as shipped, with its own defaults, and has an
  unambiguous, uncontested license.
- **PARAMETER-CONFIGURED ELIGIBLE** — the source is correct and the license is
  clear, but the module's as-shipped defaults do not independently compile (a
  zero-width parameter, typically); it only compiles once given an explicit
  non-zero parameter override. Recorded separately, not folded into "fully
  eligible," because it carries a real caveat for any later use (see below).
- **LICENCE-PENDING** — compiles cleanly and every other rule is met, but the
  license itself is unresolved (e.g. a file-header license conflicts with a
  later project-level license file). Not counted as eligible under either of
  the above until the conflict is resolved by direct inspection or maintainer
  contact — but also not discarded, since the compile result and provenance
  are already known and resolving the license is the *only* remaining blocker.
- **REJECTED** — fails one of the hard rules (no license at all, wrong HDL,
  empty repository, confirmed compile failure, unofficial-source-only, etc.)
  for a reason no further parameter tweak or license lookup would fix.

---

## Screening rule applied (pre-declared, per the task)

A candidate is **FULLY ELIGIBLE** only if all of:
1. clear, named top module;
2. standalone Verilog, or no more than **two** explicitly listed local
   dependencies (`` `include``d files or instantiated sibling modules);
3. no vendor primitives or proprietary IP;
4. a declared, **unambiguous** project/module license;
5. no unclear generated code;
6. intended to compile under Icarus Verilog (VHDL-only projects are excluded
   outright — iverilog does not compile VHDL);
7. compiles under iverilog **with its own shipped defaults** — no parameter
   override required;
8. (screened as a set, not per-module) a **mix where possible** of simple
   combinational, simple sequential/resettable, and small controller/FSM
   modules.

A candidate that meets 1-6 and 8 but needs an explicit non-zero parameter
override to satisfy 7 is **parameter-configured eligible**, not fully eligible.
A candidate that meets 1-3 and 5-8 but has a **contested** license (rule 4) is
**licence-pending**, not eligible under either heading, until resolved.

---

## Fully eligible

| # | Module ID | Project / official URL | Revision | Licence (file/location, status) | Top module | Category | Direct deps | iverilog result | Interface parse |
|---|---|---|---|---|---|---|---|---|---|
| 1 | OC-01 | [priority_encoder](https://opencores.org/projects/priority_encoder) | trunk Rev 2 (2015-09-10) | LGPL, declared on project overview page ("Other project properties"); no separate `LICENSE` file seen in `trunk/` | `prio_encoder` | Combinational | 0 | **PASS** (`iverilog -g2012 -t null prio_encoder.v`, exit 0) | Clean: `in [LINES-1:0]`, `out [WIDTH-1:0]`, both parameterized |
| 2 | OC-02 | [priority_encoder](https://opencores.org/projects/priority_encoder) | trunk Rev 2 (2015-09-10) | Same as OC-01 (same project, same declared LGPL) | `bitscan` | Combinational | 0 | **PASS** (exit 0) | Clean: `in [WIDTH-1:0]`, `out [WIDTH-1:0]` |
| 3 | OC-03 | [freq_div](https://opencores.org/projects/freq_div) | `rtl/even.v` Rev 4, `rtl/defines.v` Rev 4 | LGPL, declared on project overview page; no separate `LICENSE` file seen in `trunk/rtl/` | `even` | Sequential/resettable | 1 (`` `include "defines.v"``) | **PASS** (exit 0) | Clean: `clk`, `out`, `N [SIZE-1:0]`, `reset`, `not_zero`, `enable` |
| 4 | OC-08 | [scalable_arbiter](https://opencores.org/projects/scalable_arbiter) | `rtl/verilog/debouncer.v` + `functions.v` (revisions not shown; headers dated 2008-2009) | ISC, in the file's own header (Copyright Kendall Correll); project page declares "BSD (ISC license)" — consistent | `debouncer` | Sequential/resettable | 1 (`` `include "functions.v"``, pure-function library, not itself a module) | **PASS** (exit 0, default `width=1`) | Clean: `enable, in[width-1:0], out[width-1:0], rising_pulse, falling_pulse, valid, clock, reset` |
| 5 | OC-09 | [scalable_arbiter](https://opencores.org/projects/scalable_arbiter) | `rtl/verilog/pulser.v` + `functions.v` | ISC, same as OC-08 | `pulser` | Sequential/resettable | 1 (`functions.v`) | **PASS** (exit 0) | Clean: `enable, out, clock, reset` |
| 6 | OC-10 | [scalable_arbiter](https://opencores.org/projects/scalable_arbiter) | `rtl/verilog/stretcher.v` + `functions.v` | ISC, same as OC-08 | `stretcher` | Sequential/resettable | 1 (`functions.v`) | **PASS** (exit 0, default `width=1`) | Clean: `enable, in[width-1:0], out[width-1:0], valid, clock, reset` |
| 7 | OC-11 | [scalable_arbiter](https://opencores.org/projects/scalable_arbiter) | `rtl/verilog/arbiter.v`, `arbiter_node` module extracted (revision not shown) | ISC, same as OC-08 | `arbiter_node` (one of three modules in `arbiter.v`; the other two, `arbiter`/`arbiter_x2`, were **not** taken — see note) | **Controller/FSM** | 0 (extracted as its own file) | **PASS** (exit 0) | Clean: `enable, req[1:0], grant[1:0], select, valid, clock, reset` — a genuine 1-bit-state round-robin arbiter FSM |
| 8 | OC-13 | [verilog_fixed_point_math_library](https://opencores.org/projects/verilog_fixed_point_math_library) | trunk Rev 4 (`qadd.v`); project also carries a separate `License.txt` (Rev 4) | LGPL, declared on project overview page **and** a dedicated `License.txt` file in `trunk/` — consistent, no conflict | `qadd` | Combinational | 0 | **PASS** (exit 0, default `Q=15, N=32`) | Clean: `a[N-1:0], b[N-1:0], c[N-1:0]`, fully parameterized |
| 9 | OC-14 | [verilog_fixed_point_math_library](https://opencores.org/projects/verilog_fixed_point_math_library) | trunk Rev 4 (`qmult.v`) | Same as OC-13 | `qmult` | Combinational | 0 | **PASS** (exit 0, default `Q=15, N=32`) | Clean: `i_multiplicand[N-1:0], i_multiplier[N-1:0], o_result[N-1:0], ovr` |
| 10 | OC-15 | [verilog_fixed_point_math_library](https://opencores.org/projects/verilog_fixed_point_math_library) | trunk Rev 7 (`qmults.v`) | Same as OC-13 | `qmults` | Sequential/resettable | 0 | **PASS** (exit 0, default `Q=15, N=32`) | Clean: `i_multiplicand, i_multiplier, i_start, i_clk, o_result_out, o_complete, o_overflow` — start/done handshake |
| 11 | OC-16 | [verilog_fixed_point_math_library](https://opencores.org/projects/verilog_fixed_point_math_library) | trunk Rev 9 (`qdiv.v`) | Same as OC-13 | `qdiv` | Sequential/resettable | 0 | **PASS** (exit 0, default `Q=15, N=32`) | Clean: `i_dividend, i_divisor, i_start, i_clk, o_quotient_out, o_complete, o_overflow` — same start/done pattern as OC-15 |
| 12 | OC-20 | [versatile_fifo](https://opencores.org/projects/versatile_fifo) | `rtl/verilog/dff_sr.v` (Rev unnumbered; header dated 2009) | LGPL, in the file's own OpenCores-classic header (Michael Unneback, ORSoC AB) | `dff_sr` | Sequential/resettable | 0 | **PASS** (exit 0) | Clean: `aclr, aset, clock, data, q` — a plain D flip-flop with async set/clear |
| 13 | OC-21 | [versatile_fifo](https://opencores.org/projects/versatile_fifo) | `rtl/verilog/versatile_fifo_async_cmp.v` + `dff_sr.v` | LGPL, same header as OC-20 | `versatile_fifo_async_cmp` | **Controller/FSM** | 1 (instantiates `dff_sr`, itself accepted as OC-20) | **PASS** (exit 0, default `ADDR_WIDTH=4`) | Clean: `wptr[N:0], rptr[N:0], fifo_empty, fifo_full, wclk, rclk, rst` — genuine async-FIFO full/empty direction-tracking control logic (quadrant-based gray-pointer comparator) |
| 14 | OC-22 | [cdc_ufifo](https://opencores.org/projects/cdc_ufifo) | trunk Rev 2 (`gray2bin.v`) | BSD, declared on project overview page (no in-file header — same "project-page-only" pattern already accepted for OC-01/03/18/19) | `gray2bin` | Combinational | 0 | **PASS** (exit 0, default `lpm_size=4`) | Clean: `bin[lpm_size-1:0], gray[lpm_size-1:0]` — gray-to-binary converter |
| 15 | OC-23 | [cdc_ufifo](https://opencores.org/projects/cdc_ufifo) | trunk Rev 2 (`graycntr.v`) | BSD, same as OC-22 | `graycntr` | Sequential/resettable | 0 | **PASS** (exit 0, default `lpm_width=4`) | Clean: `gray[lpm_width-1:0], clk, inc, rst_n, gnext[lpm_width-1:0]` — a gray-code counter |
| 16 | OC-24 | [cdc_ufifo](https://opencores.org/projects/cdc_ufifo) | trunk Rev 2 (`delay_pulse_ff.v`) | BSD, same as OC-22 | `delay_pulse_ff` | Sequential/resettable | 0 | **PASS** (exit 0, default `delay=1, lpm_width=1`) | Clean: `d[lpm_width-1:0], clock, enable, clrn, q[lpm_width-1:0]` — dual-edge (posedge **and** negedge) delay-line shift register; structurally distinct from OC-09/OC-10's counter-based timers |
| 17 | OC-25 | [pci_express_crc](https://opencores.org/projects/pci_express_crc) | trunk (`crc32d16.v`, CVS `$Revision: 1.1.1.1$`) | GPL, in the file's own header ("This code adheres to the GNU public license") | `crc32d16` | Sequential/resettable | 0 | **PASS** (exit 0) | Clean: `crc[31:0], clk, resetN, load, d[15:0], init[31:0], en` — a registered parallel CRC-32 update, genuinely different arithmetic/checksum function from anything else accepted |
| 18 | OC-26 | [psg16](https://opencores.org/projects/psg16) | `rtl/verilog/mux4to1.v` (Rev 5 project, file revision not shown) | LGPL v3, in the file's own header (Robert T Finch) | `mux4to1` | Combinational | 0 | **PASS** (exit 0, default `WID=4`) | Clean: `e, s[1:0], i0[WID:1], i1[WID:1], i2[WID:1], i3[WID:1], z[WID:1]` — a 4-to-1 multiplexer |

**Note on OC-11 (`arbiter_node`) vs. its siblings:** `arbiter.v` contains three
modules — `arbiter_node` (the primitive, self-contained, 0-dependency 2-input
round-robin arbiter), `arbiter` (a tree of `arbiter_node`s), and `arbiter_x2` (a
tree of `arbiter`s). Only `arbiter_node` was extracted as a pilot candidate: it
is the one with a **clear, single, 0-dependency top module** and genuine FSM
state (`grant_state`); `arbiter` and `arbiter_x2` were left out to avoid the
multi-hop dependency chain (`arbiter_x2` → `arbiter` → `arbiter_node`, 2+ files),
not because they failed a check — they were never attempted.

---

## Parameter-configured eligible

**These two are not independently compilable.** Both fail rule 7 (compile with
own shipped defaults) because their default parameter values are zero-width;
they only elaborate once given an explicit override. They are recorded here,
separately from "fully eligible," because **any future formal-equivalence or
simulation use of either module requires a fixed wrapper or configuration file
that supplies the parameter value** — the module's source alone, as checked out
from OpenCores, is not a complete, self-sufficient compilation unit the way the
"fully eligible" modules are. This is a real, load-bearing distinction for
anything downstream (mutation, formal checking), not a formality.

| # | Module ID | Project / official URL | Revision | Licence | Top module | Category | Direct deps | Default-param result | Exact override that compiles | Interface parse |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | OC-06 | [scalable_arbiter](https://opencores.org/projects/scalable_arbiter) | `rtl/verilog/lfsr.v` (revision not shown; header dated 2009) | ISC, same as OC-08 above | `lfsr` | Sequential/resettable | 0 | **FAIL** at default `parameter width = 0`: `iverilog -g2012 -t null lfsr.v` → `lfsr.v:21: error: Concatenation repeat may not be zero in this context.` (exit 1) | `iverilog -g2012 -t null -Plfsr.width=8 lfsr.v` → exit 0 | Clean once instantiated with a non-zero width: `enable, load, in, out[width-1:0], clock, reset` |
| 2 | OC-07 | [scalable_arbiter](https://opencores.org/projects/scalable_arbiter) | `rtl/verilog/shifter.v` (revision not shown; header dated 2008-2009) | ISC, same as OC-08 above | `shifter` | Sequential/resettable | 0 | **FAIL** at default `depth=0, width=0`: 5× `error: Indexed part select width must be an integral constants greater than zero` (exit 5) | `iverilog -g2012 -t null -Pshifter.depth=4 -Pshifter.width=8 shifter.v` → exit 0 | Clean once instantiated with non-zero depth/width |

---

## Licence-pending

**Compiles cleanly; every rule except license clarity is met.** These are held
separately from "fully eligible" and are **not** counted toward the pilot's
eligible total until the conflict below is actually resolved — but their
provenance and compile results are kept, not discarded, since resolving the
license is the only outstanding question.

| # | Module ID | Project / official URL | Revision | Licence conflict | Top module | Category | Direct deps | iverilog result | Interface parse |
|---|---|---|---|---|---|---|---|---|---|
| 1 | OC-04 | [binary_to_bcd](https://opencores.org/projects/binary_to_bcd) | trunk Rev 2 (2003; license file added Rev 7, 2026-05-11) | **CONFLICTING** — see note below | `binary_to_bcd` | Sequential/resettable | 0 | **PASS** (exit 0) | Clean: `clk_i`, `ce_i`, `rst_i`, `start_i`, `dat_binary_i`, `dat_bcd_o`, `done_o`, all parameterized widths |
| 2 | OC-05 | [binary_to_bcd](https://opencores.org/projects/binary_to_bcd) | trunk Rev 2 (2003; license file added Rev 7, 2026-05-11) | Same conflict as OC-04 (same project) | `bcd_to_binary` | Sequential/resettable | 0 | **PASS** (exit 0) | Clean: mirrors OC-04's interface, reversed direction |

**Note on OC-04/OC-05's licence conflict:** `binary_to_bcd.v` and `bcd_to_binary.v`
each carry a file-header statement of **GNU LGPL v2.1+** (John Clayton /
OPENCORES.ORG, 2002-2003), but the project's `trunk/` also contains
`License_BSD_3_Clause.txt`, added much later (Rev 7, 2026-05-11) — and the
project overview page declares the license as **BSD**. This is a **real,
unresolved conflict between the file header and the project-level/added
license**, not a typo this audit can resolve by inspection alone. Because the
license itself is contested (fails rule 4 under a strict reading), **both
modules are reclassified LICENSE-PENDING, not accepted/eligible**, regardless of
their clean compile result. Reuse must wait on this being resolved by direct
inspection of the project's SVN log / maintainer clarification before any
mutation or training use — flagged, not silently picked one way, and not
discarded either.

---

## Rejected

| # | Candidate | Project / official URL | Stage rejected | Exclusion reason |
|---|---|---|---|---|
| 1 | OC-12 | [versatile_counter](https://opencores.org/projects/versatile_counter), module `vcnt` (`versatile_counter.v`) | Downloaded, compiled | **iverilog FAIL** (confirmed, not predicted): `versatile_counter.v:4: warning: macro let undefined`, then `lfsr_polynom.v:1: syntax error`, `I give up.`, exit 2. `versatile_counter.v` unconditionally `` `include``s `lfsr_polynom.v`, which is **not valid Verilog** — it is a `switch`/`case`/`breaksw`/`` `let `` template block (a non-Verilog scripting-style construct), included regardless of whether the Gray-counter or LFSR-counter mode is selected in `versatile_counter_defines.v`. This is a genuine toolchain-incompatibility finding, not an artifact of default parameters (unlike OC-06/OC-07 above). |
| 2 | — | [8-bit Kogge-Stone Adder](https://opencores.org/projects/8-bit_kogge-stone_adder) | Triage (SVN listing) | Project page and `trunk/` SVN listing both confirm **"No files checked in"** — an empty repository stub (created May 2022, Rev 1, nothing since). No source to screen. |
| 3 | — | [8-bit Brent-Kung Adder](https://opencores.org/projects/8-bit_brent_kung_adder) | Triage (SVN listing) | Same as above — **empty repository**, "No files checked in," created the same day as the Kogge-Stone stub. |
| 4 | — | [High speed adder for large bit size computation](https://opencores.org/projects/adder) ("adder") | Triage (project page + trunk listing) | `trunk/` contains two real `.v` files (`high-speed-adder-128bits-opencore.v`, `high-speed-adder-256bits-opencore.v`), but **no license is declared anywhere** — not on the project overview page, not as a file in `trunk/`. Fails screening rule 4 outright; not downloaded. |
| 5 | — | [Integrated round robin arbiter](https://opencores.org/projects/efficent_integrated_round_robin_arbiter) | Triage (project page) | Official OpenCores SVN repo shows **"No files checked in."** The project page's only working source link points to an **external GitHub repo** (`vikas7268/integrated_round_robin_arbiter.git`), which is exactly the kind of unofficial mirror this pilot was told not to use as source material. Rejected for lack of official-source content, not fetched from GitHub. |
| 6 | — | [Quadrature Decoder / Counter](https://opencores.org/projects/quadraturecount) | Triage (project page) | **VHDL**, not Verilog. iverilog does not compile VHDL; fails screening rule 6 outright. |
| 7 | — | [HCSA adder and Generic ALU based on HCSA](https://opencores.org/projects/hcsa_adder) | Triage (project page) | **VHDL**, not Verilog. Same reason as above. |
| 8 | — | [8b10b Encoder/Decoder](https://opencores.org/projects/8b10b_encdec) | Triage (project page) | **VHDL**, not Verilog. Same reason as above. Also stateful (registered "running disparity"), so would not have been a clean combinational candidate even if it were Verilog. |
| 9 | OC-17 | [fixed_point_arithmetic_parameterized](https://opencores.org/projects/fixed_point_arithmetic_parameterized), module `qtwosComp` | Downloaded, compiled | **iverilog FAIL** (confirmed): `qtwosComp.v:22: error: Unable to bind parameter 'N' ... Check for declaration after use`, 10 errors, exit 10. The module's port list (`input [N-2:0] a`) references parameter `N` on line 22, but `parameter N = 32;` is not declared until line 31 — a genuine source-code ordering defect in the official file, not a default-value artifact. (This is a **different project** from OC-13–16 above, despite similarly-named `qadd.v`/`qmult.v`/`qdiv.v` files also present in its `src/`; only the new `qtwosComp.v` was screened from it, to avoid re-screening likely-duplicate files under a different license umbrella without cause.) |
| 10 | OC-18 | [Simple Programmable Interrupt Controller](https://opencores.org/projects/simple_pic), module `simple_pic` | Downloaded, compiled | **iverilog FAIL** (confirmed): `simple_pic.v:112: Include file timescale.v not found`, `Preprocessor failed with 1 errors`, exit 1. The file wraps `` `include "timescale.v"`` in `// synopsys translate_off` / `// translate_on` pragma comments, which iverilog does **not** honor (unlike some proprietary synthesis tools) — it still tries to resolve the include. `timescale.v` is not present anywhere in the project's official `trunk/rtl/` listing (confirmed by directory listing before download). This is a missing-dependency defect in the official repository itself, not a fabricated or hypothetical failure. License was otherwise clear (a standard permissive OpenCores-classic header, Richard Herveille, 2002) and the design is a genuine controller (interrupt priority/pending/mask registers) — rejected on the compile finding alone. |
| 11 | — | [Simple Asynchronous Serial Controller](https://opencores.org/projects/sasc) (`sasc_top.v`) | Triage (SVN listing) | `rtl/verilog/` contains `sasc_top.v`, `sasc_brg.v` (baud rate generator), `sasc_fifo4.v` (FIFO), `timescale.v` — a top module that, per the project's own description ("dual 4-byte FIFOs... external baud rate generator"), depends on at least 3 sibling files. Exceeds the pilot's ≤2-local-dependency rule; not downloaded to confirm the exact instantiation count, since the file-listing evidence alone (four sibling files, a stated dual-FIFO design) already clears the rejection bar. No license file was visible at the trunk root either, a secondary concern not needed to reach this rejection. |
| 12 | — | [8 bit Vedic Multiplier](https://opencores.org/projects/8bit_vedic_multiplier), modules `half_adder`, `full_adder`, `vedic2x2` | Downloaded (not compiled — license checked first) | **No declared license anywhere** — not on the project overview page (blank), not in any of the three fetched files (`half_adder.v`, `full_adder.v`, `vedic2x2.v` — all bare modules, no header comment of any kind), not as a separate file in the listed `rtl/` directory. Otherwise these are exactly the kind of clean, tiny, 0-to-1-dependency **combinational** primitives (`half_adder`: 0 deps; `full_adder`/`vedic2x2`: 1 dep each, on `half_adder`) this pilot was short of — the rejection is purely on rule 4, license, not on structure or HDL. |
| 13 | OC-19 | [Integer Square Root](https://opencores.org/projects/integer_square_root), module `ISR_FSM` (extracted from `ISR.sv`) | Downloaded, compiled | **iverilog FAIL** (confirmed): `ISR_FSM.sv:57,58,63: error: This assignment requires an explicit cast.` (3 errors), exit 3 — iverilog's SystemVerilog support enforces stricter enum-assignment typing than this file (all three flagged lines assign an enum literal, e.g. `next_state = GUESS;`, to a same-typed `state` variable) was written against. A genuine toolchain-incompatibility, not a license or structure problem: license was LGPL (project overview page) and `ISR_FSM` — the file's own name for it is exactly this, per its Rev 7 commit message "isr to isr_fsm" — is a genuine named-state controller FSM (`typedef enum ... INIT, GUESS, MULT_LOAD, ... DONE`) with **0 dependencies** once extracted from the file's second module (`ISR`, which instantiates a separate pipelined multiplier not screened here). The clean primitive this pilot needed for the controller/FSM category exists in source, but does not clear this toolchain's SystemVerilog strictness as shipped. |
| 14 | — | [Versatile FIFO](https://opencores.org/projects/versatile_fifo) (`sd_fifo.v`) | Triage (downloaded, inspected, not compiled) | Instantiates **three** distinct sibling modules (`sd_counter` ×4, `versatile_fifo_async_cmp` ×4, `vfifo_dual_port_ram_dc_dw` ×1 — confirmed by reading the full file) — exceeds the pilot's ≤2-local-dependency rule outright. (`versatile_fifo_async_cmp`, one of `sd_fifo`'s three dependencies, was itself separately screened and accepted as OC-21 above, since on its own it meets the dependency bound.) |

**Note on candidates deliberately not screened for diversity reasons (final extension round):**
Two further files were fetched from `cdc_ufifo` alongside OC-22–24 but were **not** written to `external_sources/` or compiled, as a deliberate choice, not a failure: `prim_dffe.v` (a D flip-flop with separate async clear/preset and enable) is functionally too close to OC-20's `dff_sr` (a D flip-flop with async set/clear) to count as a genuinely different design under the "no near-duplicate padding" rule, even though it comes from a different project. `StdUtils.vh` is a macro header, not a module, and was never a candidate. Similarly, `generic_fifo_sc_a.v` (from the `generic_fifos` project, Rudolf Usselmann, permissively licensed) was read and found to instantiate a `generic_dpram` memory model **not present in the same project's file set** — a third dependency this pilot could not resolve without pulling in a separate project's RAM model, so it was not pursued further once `` `include "timescale.v"`` plus the missing `generic_dpram` made the true dependency count practically 2+ with an unresolved source; this is recorded here for provenance even though it never became a formal manifest row.

---

## Category mix (final, fully eligible + parameter-configured eligible only)

| Category | Fully eligible | Parameter-configured eligible | Combined |
|---|---|---|---|
| Combinational | 6 (OC-01, OC-02, OC-13, OC-14, OC-22, OC-26) | 0 | 6 |
| Sequential / resettable | 10 (OC-03, OC-08, OC-09, OC-10, OC-15, OC-16, OC-20, OC-23, OC-24, OC-25) | 2 (OC-06, OC-07) | 12 |
| Controller / FSM | 2 (OC-11, OC-21) | 0 | 2 |

**On the imbalance:** the final mix (6 / 12 / 2 of 20) is still sequential-heavy
and controller/FSM is still the thinnest category, but both improved across the
third round — combinational went 4→6 (`gray2bin`, a converter; `mux4to1`, a
multiplexer — two genuinely different combinational shapes, not two adders) and
controller/FSM went 1→2 (`versatile_fifo_async_cmp`, a real async-FIFO
full/empty direction-tracking comparator, structurally distinct from
`arbiter_node`'s round-robin grant logic). This remains an **observation about
the 22 distinct OpenCores projects actually screened across three rounds**, not
a demonstrated property of OpenCores' full catalogue, which is far larger (the
Arithmetic Core category alone was reported at ~119 projects; this pilot
touched 5 of them across all rounds). The controller/FSM category specifically
is corroborated, not just inferred: three separate genuine named-state or
control-logic sources were found in official projects across this search
(`arbiter_node` and `versatile_fifo_async_cmp`, both accepted, plus `ISR_FSM`,
confirmed present in source but rejected on a SystemVerilog toolchain-strictness
compile failure) — clean, independently-compilable, clearly licensed examples
of it are real but were consistently the hardest of the three categories to
find.

---

## Final summary — counts, target status, and next step

**38 candidates screened across three bounded rounds** (19 first pass, 11 in
the first expansion, 8 in this final extension) spanning **22 distinct
official OpenCores projects** (12 + 6 + 4):

| Disposition | Count | Modules |
|---|---|---|
| **Fully eligible** | **18** | OC-01, OC-02, OC-03, OC-08, OC-09, OC-10, OC-11, OC-13, OC-14, OC-15, OC-16, OC-20, OC-21, OC-22, OC-23, OC-24, OC-25, OC-26 |
| **Parameter-configured eligible** | **2** | OC-06, OC-07 |
| **Licence-pending** | **2** | OC-04, OC-05 (not counted toward the 20, per the pre-declared rule) |
| **Rejected** | **16** | see "Rejected" table above |

**Combined usable (fully eligible + parameter-configured eligible): 20 of
20 — the target IS MET.** Reached on this third round; screening stopped
immediately at that point, using 8 of the up to 19 additional candidates this
round was allowed, and 38 of the maximum 49 total across all rounds. Licence-
pending modules were deliberately excluded from this count, per instruction —
if they were counted the total would be 22, but they are not eligible until
their license conflict (OC-04/OC-05, file-header LGPL vs. project-level BSD)
is actually resolved.

**Most common rejection reasons** (of 16 rejected, final — each candidate
counted once, under its primary/first-reached rejection reason):
1. **Confirmed iverilog compile failure on real, downloaded source** — **4 of
   16**, tied for most common (versatile_counter: non-Verilog included syntax;
   qtwosComp: parameter used before declaration; simple_pic: missing include
   file in the official repo; ISR_FSM: SystemVerilog enum-assignment
   strictness). Every one is an actual captured `iverilog` error, not a
   predicted or inferred failure.
1. **No declared license** — **4 of 16**, tied for most common (the `adder`
   project, plus `half_adder`/`full_adder`/`vedic2x2` from
   `8bit_vedic_multiplier` — three separate modules from one project, one
   manifest row). These would otherwise have been three more excellent
   combinational candidates; license was the *only* blocker.
3. **Wrong HDL (VHDL, not Verilog)** — 3 of 16, tied (quadraturecount,
   hcsa_adder, 8b10b_encdec). A hard, unambiguous screen-out.
3. **Empty official repository ("No files checked in")** — 3 of 16, tied (the
   two 2022 adder stubs, plus the round-robin arbiter whose only real source
   lives on an unofficial GitHub mirror this pilot was told not to use).
5. **Dependency count exceeded (>2 local dependencies)** — 2 of 16 (`sasc_top.v`
   and `sd_fifo.v`; `sasc` also lacked a visible license, but dependency count
   alone already cleared the rejection bar, so it is counted here, not under
   "no declared license," to keep each candidate in exactly one bucket).

**Outcome, stated plainly per instruction: OpenCores supplied a complete
20-module usable pilot set under the pre-declared rules, without relaxing
license, dependency, vendor-IP, or compile requirements at any point** — the
18 fully eligible plus 2 parameter-configured modules above. This is not the
same claim as "OpenCores is a good source for the full training corpus" or
"these 20 are golden references" (neither is asserted — see the "Compiling is
not golden" note at the top); it is the narrower claim this pilot was scoped
to test, and that claim now holds.

**Because the target was met, "select and audit a new source" is not the next
decision.** (That instruction applied to the case where OpenCores failed to
supply a complete pilot set — it did not fail.) The next decision is instead
whether to proceed to the actual compilation/interface feasibility work this
pilot exists to gate — still bounded to compilation and interface inspection
only; mutation-engine construction, formal-equivalence tooling, and any LLM
agent involvement remain explicitly out of scope until a further, separate
decision authorizes them.
