# Source audit r1 and first collection packages (D-95)

**Status, 2026-10-16:** a bounded screen of a **pre-declared list of 43 candidates** (10 repositories plus the 6 OpenCores combinational modules already on disk), then **10 tasks packaged** for the first collection batch.

- **Done:** source pinning, licence/dependency/size/interface/overlap checks that need no simulator, specs and package v4 builds.
- **Pending on the Mac:** compile, elaboration, structural, self-equivalence, checker-time and overlap-(d) checks (`source_audit.py tools`), and real-tool package validation.
- **Not done:** no model calls, collection, NSCC jobs, fitting, installs, commits or pushes.

**Bottom line:** 18 tasks from 11 projects and 2 sources are eligible pending the tool checks. The targets were about 40 tasks from at least 12 projects. **The audit falls 22 tasks and 1 project short.** No criterion was relaxed to close the gap.

## 1. What could be reached

- **GitHub:** reachable from this machine.
- **opencores.org and huggingface.co:** not reachable, so OpenRTLSet and DeepCircuitX (corpus plan §1) could not be inspected.
- **OpenCores:** used through (a) the 6 combinational modules screened earlier (`opencores_pilot_manifest.md`) and (b) the `freecores` GitHub mirror of OpenCores projects.
- **Second source:** independent GitHub repositories, each with an explicit licence and a commit pinned by SHA.

## 2. Rules, declared before screening

These are corpus plan §1 eligibility rules 1 to 8, made operational:

| Rule | Operational form (r1) |
|---|---|
| R1 licence | An explicit licence at the upstream repository **and** a per-file licence statement for GitHub files. OpenCores files keep their earlier screening record (project-page licence). No statement means rejection. |
| R2 provenance | Repository URL, 40-character commit, file path, and the SHA-256 of the pinned copy under `external_sources/source_audit/<repo>/<commit12>/` (licence file copied alongside). |
| R3 dependencies | **Single file** for this phase, because the packager builds a reference from one source file. A module that needs an include, a package or another module is counted as **packager-blocked**, not eligible. |
| R4 HDL | Combinational only: no `posedge`, `negedge`, `always_ff` or `always_latch`. Icarus/Yosys acceptance is checked on the Mac. |
| R5 interface and parameters | One unambiguous top module; packed, flat ports; parameters at **shipped defaults**; **≤ 64 input bits** (declared bound, for the formal checker). A default that makes the module degenerate (≤ 2 input bits, or the output is just one input bit) is counted as **parameter-configured**, not eligible. |
| R6 size | 10 to 150 logic lines: non-blank, non-comment lines, excluding `timescale`, `resetall` and `default_nettype`. |
| R7 checker | Reference self-equivalent under `formal_equivalence/v2` with a clean structural check; checker time recorded (Mac). |
| R8 description | The packager's leakage audit (no internal identifiers, no code constructs), plus review. |
| Overlap | Against all 156 VerilogEval references: (a) normalised-source hash; (c) token similarity (exclude ≥ 0.8, read by hand from 0.6); (e) keyword screen. Checks (b) same interface and (d) formal equivalence run on the Mac (`source_audit.py tools`). |
| Duplicates | One task per function (first in list order). |
| Language | References that themselves use constructs prohibited for candidates are **flagged, not excluded**. Mostly this is `$clog2` in parameter widths, which a fixed-width candidate does not need. |

## 3. Results

| Status | Candidates |
|---|---|
| eligible, pending tool checks | **18** |
| excluded | 14 |
| parameter-configured (degenerate or no default; not counted) | 5 |
| packager-blocked (needs a second file; not counted) | 6 |

- **Eligible by project:**
  - OpenCores: priority_encoder 1, fixed-point library 2, cdc_ufifo 1, psg16 1, present_encryptor 2;
  - GitHub: cvw 4, cv32e40p 2, opentitan 2, common_cells 1, verilog-axis 1, NyuziProcessor 1.
  - That is 11 projects, none over the cap of 4.
- **Function families:** the eligible set is skewed. There are 7 encoder-type tasks (priority, first-one and position encoders), 4 arithmetic, 2 S-box, and 1 each of code conversion, multiplexer, predicate, decoder and permutation.
- **Overlap with VerilogEval:** no normalised-hash match, and no token similarity at or above 0.8. The highest score is 0.624, for `cc_gray_to_binary` against `vector100r`, a hand-read case that is excluded anyway for its size and as a duplicate.
- **Notable exclusions:**
  - **OC-01** `prio_encoder` (128 inputs, and a `wor` output that the structural check would mark unsupported);
  - **basejump_stl** (no parameter defaults, include dependency, no per-file licence);
  - **common_cells `cc_popcount`** (256 inputs);
  - **cvw `decoder`, `onehotdecoder` and `csa`** (fewer than 10 lines);
  - **ZipCPU `iscachable`** (at its defaults the output is one input bit).
- **Checker-cost risks** to be measured on the Mac:
  - `qmult` (multiplier equivalence) and `cv32_popcnt` (popcount equivalence): SAT time may be long;
  - `nyuzi_oh_to_idx` (SystemVerilog compound assignment) and `axis_priority_encoder` (arrays of nets): Yosys support needs confirming.

| Id | Project | Function | Input bits | Lines | Status | Reasons / flags |
|---|---|---|---|---|---|---|
| OC-01 | priority_encoder | priority encoder (wired-OR) | 128 | 16 | excluded | R5 input-bit bound <= 64; R7 checker: multiply driven output (unsupported structure) |
| OC-02 | priority_encoder | isolate highest set bit | 16 | 16 | eligible pending tools |  |
| OC-13 | verilog_fixed_point_math_library | sign-magnitude fixed-point add | 64 | 44 | eligible pending tools |  |
| OC-14 | verilog_fixed_point_math_library | sign-magnitude fixed-point multiply | 64 | 24 | eligible pending tools |  |
| OC-22 | cdc_ufifo | Gray to binary | 4 | 10 | eligible pending tools |  |
| OC-26 | psg16 | 4:1 mux with enable | 19 | 22 | eligible pending tools |  |
| CC-B2G | common_cells | binary to Gray | 1 | 10 | parameter configured | R5 parameters: shipped default is degenerate |
| CC-G2B | common_cells | Gray to binary | 1 | 9 | excluded | R6 size: 9 logic lines outside 10-150; R5 parameters: shipped default is degenerate; duplicate function of an earlier candidate |
| CC-ONEHOT | common_cells | is exactly one bit set | 4 | 24 | eligible pending tools | reference uses $clog2 |
| CC-OH2BIN | common_cells | one-hot to binary | 16 | 22 | packager blocked | R3 dependency: needs an include file |
| CC-POPCOUNT | common_cells | population count | 256 | 16 | excluded | R5 input-bit bound <= 64 |
| CC-LZC | common_cells | leading/trailing zero count | - | 66 | packager blocked | R3 dependency: needs an include file; R3 dependency: needs a package |
| CC-HEAVISIDE | common_cells | index to thermometer mask | 5 | 11 | packager blocked | R3 dependency: needs a package |
| CC-DEMUX | common_cells | valid/ready demux | - | 16 | parameter configured | R5 parameters: shipped default is degenerate |
| CC-ECC | common_cells | SECDED encode | - | 43 | packager blocked | R3 dependency: needs a package |
| CVW-BINENC | cvw | index of highest set bit (one-hot to binary) | 8 | 11 | eligible pending tools | reference uses $clog2 |
| CVW-DECODER | cvw | binary decoder | - | 6 | excluded | R6 size: 6 logic lines outside 10-150 |
| CVW-OHDEC | cvw | binary to one-hot | - | 9 | excluded | R6 size: 9 logic lines outside 10-150 |
| CVW-PRIOH | cvw | isolate lowest set bit | 8 | 10 | eligible pending tools |  |
| CVW-PRITHERM | cvw | mask of bits below the lowest set bit | 8 | 10 | eligible pending tools |  |
| CVW-APLUSB0 | cvw | a + b == 0 (mod 2^8) without an adder | 16 | 10 | eligible pending tools |  |
| CVW-LZC | cvw | leading zero count | 1 | 13 | parameter configured | R5 parameters: shipped default is degenerate |
| CVW-ORROWS | cvw | OR of array rows | 16 | 15 | excluded | R5 interface: unpacked array port |
| CVW-CSA | cvw | carry-save adder | - | 8 | excluded | R6 size: 8 logic lines outside 10-150 |
| CVW-MUX | cvw | muxes (6 modules in one file) | - | 36 | excluded | R5 interface: no unambiguous top |
| AXIS-PRIENC | verilog-axis | priority encoder (index, valid, one-hot) | 4 | 41 | eligible pending tools | reference uses $clog2 |
| NYUZI-OH2IDX | NyuziProcessor | OR of indices of set bits | 4 | 21 | eligible pending tools | reference uses $clog2 |
| NYUZI-IDX2OH | NyuziProcessor | index to one-hot | 2 | 15 | parameter configured | R5 parameters: shipped default is degenerate |
| CV32-POPCNT | cv32e40p | 32-bit population count | 32 | 31 | eligible pending tools |  |
| CV32-FFONE | cv32e40p | index of lowest set bit + none flag | 32 | 51 | eligible pending tools | reference uses $clog2, $unsigned |
| OT-ASCONSBOX | opentitan | Ascon 5-bit S-box | 5 | 26 | eligible pending tools |  |
| OT-OHENC | opentitan | index to one-hot with enable | 6 | 12 | eligible pending tools | reference uses $clog2 |
| OT-LEADONE | opentitan | leading-one parallel prefix | - | 27 | packager blocked | R3 dependency: needs a package |
| BSG-POPCOUNT | basejump_stl | population count | - | 41 | excluded | R5 parameters: no shipped default; R3 dependency: needs an include file; R1 licence: no per-file licence statement |
| BSG-CLZ | basejump_stl | leading zero count | - | 25 | excluded | R5 parameters: no shipped default; R3 dependency: needs an include file; R3 dependency: needs another module file; R1 licence: no per-file licence statement |
| BSG-PRIOH | basejump_stl | priority one-hot | - | 35 | excluded | R5 parameters: no shipped default; R3 dependency: needs an include file; R3 dependency: needs another module file; R1 licence: no per-file licence statement |
| BSG-THERMCNT | basejump_stl | thermometer to count | - | 28 | excluded | R5 parameters: no shipped default; R3 dependency: needs an include file; R3 dependency: needs another module file; R1 licence: no per-file licence statement |
| BSG-IMOD | basejump_stl | integer modulo | - | 36 | excluded | R5 parameters: no shipped default; R1 licence: no per-file licence statement |
| PRESENT-SBOX | present_encryptor | PRESENT 4-bit S-box | 4 | 23 | eligible pending tools |  |
| PRESENT-PERM | present_encryptor | PRESENT 64-bit bit permutation | 64 | 68 | eligible pending tools |  |
| PRESENT-SUBST | present_encryptor | 16 parallel S-boxes | 64 | 11 | packager blocked | R3 dependency: needs another module file |
| ADDER-128 | adder | 128-bit adder | 256 | 93 | excluded | R5 input-bit bound <= 64; R1 licence: no per-file licence statement |
| ZIP-ISCACHE | zipcpu | address-range predicate | 32 | 22 | parameter configured | R5 parameters: shipped default is degenerate |

## 4. The shortage, and what would close it

| Gap | Size | Ways to close it (each needs a decision; none taken here) |
|---|---|---|
| Tasks | 22 | (1) **Multi-file references:** extend the packager to pin up to 2 local files (corpus rule R3 allows this). That unblocks 6 screened candidates (`cc_onehot_to_bin`, `cc_lzc`, `cc_heaviside`, `cc_ecc_encode`, `prim_leading_one_ppc`, `present substitution`), minus any that then fail other rules. (2) **A declared parameter policy** for parameter-configured modules (the OpenCores pilot's "parameter-configured eligible" category); 5 screened candidates. (3) **A second bounded screen** of more repositories, for example other OpenTitan IP blocks, other freecores projects with per-file licences, CVA6/CVFPU, and VeeR, under the same rules. (4) **Access to OpenRTLSet** (Hugging Face is not reachable here). |
| Projects | 1 | Any of the above that adds one more project. Option (3) is the most direct. |
| Families | encoder-heavy | Prefer non-encoder modules in the next screen (arithmetic, comparison, code conversion, checksum/ECC, permutation). |

## 5. First 10 tasks, packaged as v4

Specs are in `verilog_eval_demo/task_specs/<task>.json`. Packages are in `external_sources/task_packages/v4_collection_r1/` (package v4, `formal_gate/v3`, `rtl_language/v1`, `vector_rule/v1`).

| Task | Project | Inputs → outputs | Test vectors | Why it is in the first ten |
|---|---|---|---|---|
| `oc13_qadd` | OpenCores fixed-point library | 64 → 32 | 372 directed + 512 | sign-magnitude rules with several boundary cases |
| `cvw_aplusbeq0` | cvw | 16 → 1 | 84 directed + 512 | arithmetic predicate; wrong ideas are caught only by boundary pairs |
| `cvw_prioritythermometer` | cvw | 8 → 8 | 256 (every input) | mask semantics |
| `cv32_popcnt` | cv32e40p | 32 → 6 | 94 directed + 512 | counting; checker-cost risk measured |
| `cv32_ff_one` | cv32e40p | 32 → 5 + 1 | 94 directed + 512 | the zero-input output must be exactly right |
| `ot_onehot_enc` | opentitan | 6 → 32 | 64 (every input) | decoder with enable |
| `ot_ascon_sbox` | opentitan | 5 → 5 | 32 (every input) | table task |
| `present_permutation` | present_encryptor (OpenCores) | 64 → 64 | 190 directed + 512 | bit routing |
| `axis_priority_encoder` | verilog-axis | 4 → 1 + 2 + 4 | 16 (every input) | several outputs |
| `nyuzi_oh_to_idx` | NyuziProcessor | 4 → 2 | 16 (every input) | non-one-hot inputs must be handled as specified |

- **Spread:** 7 projects, 2 sources, at most 2 tasks per project, and none of the three pilot tasks.
- **Behaviour:** each description specifies behaviour for **every** binary input, including the cases a natural implementation leaves undefined: the zero input for `ff_one` and the priority encoder, and multi-hot input for `oh_to_idx`.
- **Leakage audit:** all ten pass. They are **not yet reviewed**; an AI or human description review is required before collection.
- **Validation candidates:** each spec carries 1 correct rewrite and 3 wrong candidates, with exposure predicted by Python models of the reference and the candidate, fixed before any tool run.
  - **v4 vectors:** in every task the first wrong candidate fails on the v4 test vectors.
  - **Directed vectors only:** five wrong candidates are caught *only* by the directed vectors, not by the old random ones: `qadd` W2, `aplusbeq0` W2 and W3, `popcnt` W2, `ff_one` W2. This is independent evidence that `vector_rule/v1` matters.

**Mac commands (Codex):**

```bash
python3 verilog_eval_demo/source_audit.py tools            # compile, elaborate, structure, self-equivalence, time, overlap (b)+(d)
for t in oc13_qadd cvw_aplusbeq0 cvw_prioritythermometer cv32_popcnt cv32_ff_one ot_onehot_enc \
         ot_ascon_sbox present_permutation axis_priority_encoder nyuzi_oh_to_idx; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json --package-version v4 \
    --out external_sources/task_packages/v4_collection_r1 --report results/task_packages/${t}_v4_validation_r1.json
done
```

A task enters the first batch only if:
- its package validation passes (reference self-check, validation candidates, scripted gated run);
- `source_audit.py tools` shows it compiles, is self-equivalent and structurally clean, with no VerilogEval equivalence;
- its reference checker time is ≤ 5 s;
- its description has been reviewed.

A failing task is replaced from the eligible list, not repaired by editing its source.
