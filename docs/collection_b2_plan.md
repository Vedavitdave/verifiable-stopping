# collection_b2: proposed task list and source audit r2 (D-101)

**Status, 2026-10-19: list FIXED (D-102, §7); specs, descriptions, reviews and v5 packages prepared; Mac validation pending. Earlier sections (§1–§6) are the D-101 proposal, kept as written.** No specs, descriptions or packages have been written for the new tasks yet; no runner exists. No model calls, collection, jobs, installs, training, commits or pushes.

**Constraints carried over:**
- **Same contract as collection_b1:** package v5, formal_gate/v4 (checker formal_equivalence/v3), rtl_language/v1, the same policy, cap 20 and model.
- One run per task at seed 0, so b1 and b2 pool as one collection.
- **Not included:** the five instant-solve tasks (cv32_popcnt, cvw_aplusbeq0, nyuzi_oh_to_idx, ot_onehot_enc, present_permutation), the other four b1 tasks, and the clarified qadd (any qadd rerun is a separate diagnostic).

## 1. Source audit r2 (done offline; tools pending on the Mac)

**Aim:** the function families r1 lacked: arithmetic, comparison, shifts and checksums.

**Method:**
1. Shallow clones of cvw, opentitan, common_cells, zipcpu and ice-chips-verilog (plus ibex, cva6, fpnew, verilog-ethernet, biriscv, ultraembedded riscv, picorv32 and 11 freecores repositories that were scanned but contributed nothing usable).
2. A keyword and structure scan for single-file combinational modules with no packages or includes.
3. **18 candidates picked by hand and declared in `task_specs/source_audit/r2_candidates.json` before any check.**
- **Rules:** r1's, unchanged, plus two flags:
  - `default_over_input_bound_configured`: a smaller parameter value is declared in the registry, and the candidate is counted as parameter-configured, not eligible;
  - `functional_duplicate_of_r1`.
- Pinned to r1's commits for the four shared repositories; ice-chips at `370c1e54`.
- **Result (`r2_offline.json`, reproducible by test):** 8 eligible pending tools, 4 parameter-configured, 6 excluded.

| ID | Function | Family | Status | Note |
|---|---|---|---|---|
| CVW-CLMUL | carry-less multiply (low 32 bits) | arithmetic | eligible | 64 input bits |
| CVW-RESULTSIGN | FMA result-sign selection | arithmetic | eligible | 14 bits |
| CVW-SATCNT2 | 2-bit saturating counter update | arithmetic | eligible | 3 bits; probably trivial |
| CVW-SHA256SIG | SHA-256 σ/Σ functions (rotate, shift, xor) | shift | eligible | unpacked internal array; may elaborate as memory (tools will show) |
| CVW-PACKER | half/byte packing | shift | eligible | |
| OT-HAMDEC22 | Hamming SECDED (22,16) decode | checksum | eligible | |
| OT-HAMENC22 | Hamming SECDED (22,16) encode | checksum | eligible | |
| CC-SUBPERHASH | substitution-permutation hash | checksum | eligible | **the reference uses `return`** (Yosys-unsupported in the pilot probe); likely to fail tools |
| CVW-CMP16 | eq and signed/unsigned less-than | comparison | parameter-configured | WIDTH 64 → 16 |
| CVW-ADRDEC12 | address base/mask match + size check | comparison | parameter-configured | PA_BITS (no default) = 12 |
| CVW-ENDIAN32 | byte-order swap | shift | parameter-configured | LEN = 32 |
| CVW-SUBWW32 | store-data replication | shift | parameter-configured | LLEN = 32 |
| CVW-GALOIS8 | GF(2^8) ×2 | arithmetic | excluded | 8 logic lines (< 10) |
| CVW-POPCNT | popcount | arithmetic | excluded | duplicate of an r1 task |
| OT-SECDEC28 | Hsiao SECDED decode | checksum | excluded | duplicate function of OT-HAMDEC22 |
| ICE-74283 | 4-bit adder with carry | arithmetic | excluded | **R1: no per-file licence statement** (repository GPL-3.0 only) |
| ICE-7485 | 4-bit magnitude comparator with cascade | comparison | excluded | same |
| ICE-74181 | 4-bit 74181 ALU | arithmetic | excluded | same |

**Honest limits:**
- **Concentration:** 5 of the 8 eligible tasks are cvw, over the 4-per-project cap, and the eligible set spans only 3 projects.
- **Shortfall against the 40-task, 12-project target:** 32 tasks and 9 projects.
- **Sources:** OpenCores mirrors contributed nothing clean. The few combinational files found were sequential, used `initial` blocks, or were mid-edit.
- **Rule cost:** the per-file licence rule (R1) removes the three cleanest new-project arithmetic and comparison tasks (ice-chips).

## 2. Proposed collection_b2: 12 tasks, no encoders

| # | Task | Project | Family | Why it suits repair histories | Ready? |
|---|---|---|---|---|---|
| 1 | `ot_ascon_sbox` | opentitan | S-box | 32-entry table; easy to get one entry wrong | **ready** (v5 validated 4/4) |
| 2 | PRESENT-SBOX | present_encryptor (OpenCores) | S-box | 16-entry table; second source | eligible (tools ok under v3); spec, package and validation needed |
| 3 | OT-HAMDEC22 | opentitan | checksum | syndrome, correction and two error flags interact; many places to slip | needs Mac tools, spec, package, validation |
| 4 | OT-HAMENC22 | opentitan | checksum | 6 parity masks; bit-order slips likely | same |
| 5 | CVW-CLMUL | cvw | arithmetic | carry-less vs ordinary multiply is a classic confusion | same |
| 6 | CVW-RESULTSIGN | cvw | arithmetic (sign rules) | three-way priority with a rounding-mode special case | same |
| 7 | CVW-SHA256SIG | cvw | shift | four rotate/shift/xor functions chosen by a select; off-by-one rotations | same (array → possible memory refusal) |
| 8 | CVW-CMP16 | cvw | comparison | signed vs unsigned less-than and flag order | parameter-configured: package validation needed |
| 9 | ZIP-ISCACHE | zipcpu | comparison (masks) | three masked address regions, with "base 0 disables a region" | parameter-configured (r1); **region values must be declared** |
| 10 | CC-SUBPERHASH | common_cells | checksum (hash) | permutation plus xor stages | **at risk**: `return` in the reference |
| 11 | ICE-74283 | ice-chips | arithmetic | carry in and out | **blocked by R1**; needs your decision |
| 12 | ICE-7485 | ice-chips | comparison | cascade inputs, including the datasheet's odd combinations | **blocked by R1**; needs your decision |

**Mix:** 3 arithmetic, 3 comparison, 1 shift, 3 checksum/hash, 2 S-box. No encoders.

**Projects:** opentitan 3, cvw 4 (at the cap), present 1, zipcpu 1, common_cells 1, ice-chips 2. That makes 6 projects, of which zipcpu, common_cells and ice-chips are new to collections, and 2 sources.

**Alternates, if #10–#12 drop out:** CVW-ADRDEC12 and CVW-PACKER (would put cvw over the cap), CVW-SATCNT2, NYUZI-IDX2OH (decoder), CVW-ENDIAN32. Without ice-chips and the hash, b2 has 9 tasks unless cvw goes over the cap.

**Why these, and not by results:**
- They were chosen by family, project and spec features declared before any run: several outputs or explicit edge-case rules, and 3–64 input bits.
- No evaluation-set result was used.
- Collection_b1 outcomes were used only mechanically: the instant-solve tasks are not repeated, and no task was chosen *because* a model failed it.

## 3. Description review (the qadd lesson)

Every description gets a **scope check before its AI review**:
- every conditional sentence names its full condition ("when the signs differ and …"), never relying on the paragraph it sits in;
- outputs are defined by exact conditions, not by intended meaning;
- an explicit "otherwise" for every case split.

The review records which sentences were checked.

Known traps to write around:
- **SECDED decode:** say exactly when each error flag is 1, as formulas (in this variant `err_o[0]` is the overall parity bit, so a triple error looks single). Say which syndrome flips which data bit (a table), and that check-bit errors leave the data unchanged.
- **CLMUL:** XOR instead of addition, the bit-index orientation, and low 32 bits only.
- **RESULTSIGN:** the priority of the three cases; only `Frm[1:0] == 10` matters; the `Mult` condition.
- **SHA256SIG:** which select value picks which function, and rotate vs shift for each term.
- **CMP16:** `eq` ignores signedness; the flag bit order is {eq, lt}.
- **ISCACHE:** a region whose base is 0 never matches, even for address 0.
- **7485:** the cascade-input combinations for equal A and B, as a full table.

## 4. Packager support

**Nothing new is needed for the 12 above.** The package wrapper already passes declared parameter values (`reference.parameters`). Parameter-configured tasks need only a policy decision: accept declared values, record them in the spec with the reason, and count them separately in reports.

**Proposed for later, not to be built now:** single-dependency packaging for r1's packager-blocked tasks (CC-LZC, CC-ECC, OT-LEADONE, CC-HEAVISIDE). The packager would copy each named, pinned dependency file into the reference unchanged. That needs hash pinning per dependency, a rename rule for each module, and tests that the default and v5 packages stay byte-identical.

## 5. Decisions needed from you

1. **Parameter-configured tasks** (CVW-CMP16, ZIP-ISCACHE): accept declared non-default values, yes or no. For ZIP-ISCACHE, I would propose three non-zero region bases and masks.
2. **ice-chips:** keep R1 (per-file licence) and drop them, or accept a repository-level licence for this one repository, recorded as a rule change. A rule change would let three ice-chips tasks in.
3. Approve or trim the 12-task list.

## 6. Mac checks for Codex now (no model calls)

```bash
python3 -m unittest -v verilog_eval_demo.tests.test_source_audit_r2
python3 verilog_eval_demo/source_audit.py tools --audit r2 --checker formal_equivalence/v3   # 8 eligible: self-equivalence, structure, overlap
```

Clones are needed for `pin` only; it has already been done here, and the pinned files are under `external_sources/source_audit/` (gitignored). If the Mac lacks them, rerun `pin --audit r2 --clones <dir>` with clones at the registry commits.

**After the list is approved:**
- specs, descriptions, scope checks and AI reviews;
- v5 packages, each with validation candidates (one correct, three wrong);
- real-tool validation on the Mac, reporting any skipped checks;
- only then a lock and a runner.

## 7. Final collection_b2 list (D-102)

**Your decisions:** declared non-default parameters are allowed (one meaningful configuration per task, frozen before runs, kept in the same task-family group); ice-chips stays excluded; the cap of 4 tasks per project is respected and the count is not forced.

**How I applied the cap:** across collection_b1 and collection_b2 together, because they pool into one dataset. b1 already holds cvw ×2, opentitan ×1 and present_encryptor ×1.
- So cvw gets **2** more and opentitan **3**.
- If you meant 4 per batch instead, the next additions would be CVW-SHA256SIG (shift) and CVW-RESULTSIGN (arithmetic), both already tool-checked.

**Dropped:**
- CC-SUBPERHASH: failed the Mac tools.
- ZIP-ISCACHE: its source sets `` `default_nettype none ``, so the package wrapper's ports would need explicit `wire`. That is new packager support, proposed in §8 and not built.
- CVW-SATCNT2: 3 input bits, probably trivial.
- CVW-PACKER, CVW-SHA256SIG, CVW-RESULTSIGN: the cvw cap.

**6 tasks, one run each, seed 0. Contract as b1:** package v5, formal_gate/v4, checker formal_equivalence/v3, rtl_language/v1, cap 20, the same model and policy. Packages are in `external_sources/task_packages/v5_collection_b2/`.

| Task | Project | Family | Input bits | Prompt sha256 | Tool status | Wrong candidates: v5 vectors that distinguish |
|---|---|---|---|---|---|---|
| `ot_ascon_sbox` | opentitan | S-box | 5 | `65cb0ab5e5b4` | validated in D-98 (4/4); package byte-identical | W1 32, W2 2, W3 32 |
| `present_sbox` | present_encryptor (OpenCores) | S-box | 4 | `7bdea4edb615` | r1 tools ok under v3 | W1 16, W2 2, W3 14 |
| `ot_hamming_enc22` | opentitan | checksum (SECDED encode) | 16 | `b6ef9c1d89fe` | r2 tools ok | W1 267, W2 267, W3 545 |
| `ot_hamming_dec22` | opentitan | checksum (SECDED decode) | 22 | `63b751b26e89` | r2 tools ok | W1 161, W2 568, W3 18 |
| `cvw_clmul` | cvw | arithmetic (carry-less multiply) | 64 | `adc1afd45e61` | r2 tools ok; shipped default WIDTH=32 | W1 631, W2 633, W3 368 |
| `cvw_comparator16` | cvw | comparison | 33 | `f3d0a9686840` | parameter-configured WIDTH=16; NOT tool-checked yet | W1 203, W2 347, W3 4 |

**Mix:** 2 S-boxes, 2 checksum, 1 arithmetic, 1 comparison. No encoders, and none of the nine b1 tasks.

**Projects:**

| Project | b1 | b2 | Pooled |
|---|---|---|---|
| opentitan | 1 | 3 | 4 |
| cvw | 2 | 2 | 4 |
| present_encryptor | 1 | 1 | 2 |

All are at or under the cap. No new project is added; that was the cost of dropping ZIP-ISCACHE.

**Declared configuration:** `cvw_comparator16`, WIDTH = 16 (shipped default 64).
- **Why:** the default gives 129 input bits, over the 64-bit bound. 16 is the widest power of two that stays within the bound (33 bits) and still exercises both signed and unsigned comparison.
- Frozen in the spec's `parameter_configuration` before any model run. Task-family group: "cvw comparator".
- `cvw_clmul` uses its shipped default (WIDTH = 32).

**Description checks.** For each spec:
1. **Agreement with the reference:** a Python model written from the description text alone was compared with a Python emulation of the reference RTL. There were **0 disagreements** on every task:
   - exhaustive for the 4-, 5- and 16-bit tasks;
   - 100,000 seeded random inputs for the 22-, 33- and 64-bit tasks, plus every 0-, 1- and 2-bit corruption of 64 code words for the decoder;
   - every v5 vector, for all tasks.
2. **Worked examples:** every one was checked against the emulation.
3. **Scope check:** every conditional rule names its full condition and its "otherwise". Each rule is listed in `description_audit.scope_check`. Examples: "err_o[1] is 1 exactly when syndrome_o[5] is 0 and at least one of syndrome_o[4:0] is 1; otherwise 0"; "sgnd has no effect on flags[1]"; "data_o[21] … of the 16 data bits and the five check bits".
4. **Reviews:** six AI technical reviews were appended to `description_reviews.json` (approved for collection_b2 only). They are recorded as NOT independent and NOT human certification.

**Validation candidates:** each task has one correct rewrite (P1) and three wrong designs (W1–W3), fixed before any tool run, with predicted exposure from Python models.
- Every candidate passes the `rtl_language/v1` scan.
- `cvw_comparator16` W3 (`<=` instead of `<`) differs only when a = b, about 1 in 65,536 random inputs; the directed vectors still catch it on 4 vectors.

**Checked here:**
- specs load;
- the packages rebuild byte-identically; ascon is identical to its validated v5 package;
- the reviews bind to the exact prompt bytes;
- the project cap holds and no b1 task is reused (`test_collection_b2_specs`, 8 tests);
- full offline suite: 681 run, 53 skipped, OK.

**Not checked here (no Icarus or Yosys):**
- the Icarus and formal validation of all 6 packages: P1 equivalent, W1–W3 confirmed counterexamples;
- the first real-tool check of the configured comparator;
- that `cvw_clmul`'s W1 (an ordinary `*`) gets its counterexample quickly.

## 8. Packager support proposed, not built

**ZIP-ISCACHE**, and any source that sets `` `default_nettype none ``:
- Only when the pinned source contains that directive, the wrapper would declare its ports as `input wire` / `output wire`.
- Existing packages contain no such directive and would stay byte-identical; a test would pin that.
- Its region configuration would be declared and frozen like the comparator's.

## 9. Mac commands for Codex (no model calls)

```bash
python3 -m unittest -v verilog_eval_demo.tests.test_collection_b2_specs          # includes real-tool validation of all 6
for t in ot_ascon_sbox present_sbox ot_hamming_enc22 ot_hamming_dec22 cvw_clmul cvw_comparator16; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
    --out external_sources/task_packages/v5_collection_b2 --package-version v5 \
    --report results/task_packages/${t}_v5_b2_validation_r1.json | tail -4
done
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
```

**Report back:** `all_checks_passed` per task, each candidate's formal result, and any skipped check.

## 10. Still needed before launch (none of it built yet, by your instruction)

1. Mac validation (§9) passes for all 6 tasks; any failure drops or fixes that task.
2. A `collection_b2` batch configuration in `pilot_batch.py` (same contract; 6 tasks; seed 0), then its lock and input bundle.
3. `nscc/run_collection_b2.pbs`, derived from b1's runner.
4. Commit lists for the code and the b1 evidence. b1's results must stay out of the launch branch: they exist untracked on NSCC.
5. The launch branch built from `collection-b1-launch` (`e5f0da6`), so NSCC fast-forwards from the commit it is on.
6. The update script run with `FROM_COMMITS=e5f0da6…` and `EXTRA_INVENTORIES` covering A2 **and** b1. b1's inventory was made after the download; NSCC's copy must match it byte for byte.
7. Then unbundle, preflight (which validates all 6 packages again with real tools on NSCC) and `qsub`.

**Estimate:** 6 runs at b1's rates is about 0.05–0.2 M tokens and roughly 5–15 minutes on one A100.

## 11. Hamming packages: end-label fix and repackaging (D-103)

**Mac results, user-reported (Codex):**
- Four packages passed every check: `ot_ascon_sbox`, `present_sbox`, `cvw_clmul`, `cvw_comparator16`. Their reports are in `results/task_packages/*_v5_b2_validation_r1.json`.
- `ot_hamming_enc22` and `ot_hamming_dec22` failed the scripted preflight, and no report was written for them.

**Cause (confirmed on the Mac, and in the Yosys logs left in `external_sources/task_validation/ot_hamming_*`):** the packager renames the source's top module to `pkg_<task>_core`, but the source ends with a SystemVerilog label, `endmodule : prim_secded_hamming_22_16_enc`. That label was left unchanged. Yosys and Icarus both reject a label that does not match its module ("Module name … and end label … don't match"). The same stale label was in the gate's reference copy and in the reference-as-candidate self-check, because both are made from the package reference.

**Fix (`module_rename/v2`):**
- `diff_sim.rename_top` now also renames the matching end label of the module it renames. It is used by the packager, the gate's reference copy and the VerilogEval diff path.
- `formal_gate.reference_as_candidate` does the same for the top module; helper modules' labels were already renamed with their names.
- The scan is code-aware: labels inside `//` or `/* */` comments and inside strings are left alone. So are labels of other modules, labels naming a different module, and longer names that merely start with the same text.
- Text without such a label is renamed exactly as before. Two tests check this: every VerilogEval reference renames byte-identically, and so do the unlabelled cases.

**Versions and bytes:**
- The package version stays **v5**, because the gate, contract, prompt and vectors are unchanged.
- Only the two Hamming packages change. Each changes its `_ref.sv` and its manifest, which gains a `module_rename: {rule: module_rename/v2}` record. No earlier package has such a label.
- A test rebuilds every package directory under the current packager (v2–v5, the v4/v5 collection sets, and the four passing b2 tasks) and gets byte-identical results. The legacy `v1` directory is outside the current packager's versions and untouched.
- The regenerated set is in a **new directory, `external_sources/task_packages/v5_collection_b2_r2/`.**
  - The four passing packages are byte-identical copies, so their Mac reports still apply to these bytes.
  - The first build, `v5_collection_b2/`, is kept unchanged as the record of the failure.
- The prompts did not change, so the six reviews still bind.

**Validation now always writes a report:**
- `package_validation.validate` records any stage that raises (integrity and setup, the self-check, each candidate, the scripted run) as a failed check with its error.
- The summary gains `stage_errors`, and `all_checks_passed` is false.

**Tests:**
- `test_module_rename` has 16 tests: labelled and unlabelled endings, spacing variants, comments, strings, multi-module files, mismatched labels, the self-check path, the gate copy, the package versions, and the validation report.
- `test_collection_b2_specs` now points at the r2 directory.
- Full offline suite: 697 run, 53 skipped, OK. The golden test passes.

**Mac commands for Codex (no model calls):**

```bash
python3 -m unittest -v verilog_eval_demo.tests.test_module_rename verilog_eval_demo.tests.test_collection_b2_specs
for t in ot_hamming_enc22 ot_hamming_dec22; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
    --out external_sources/task_packages/v5_collection_b2_r2 --package-version v5 \
    --report results/task_packages/${t}_v5_b2r2_validation_r1.json | tail -6
done
# regressions: one earlier set on the new renamer (should all still pass)
for t in ot_ascon_sbox cv32_ff_one oc13_qadd; do d=v5_collection_r1; \
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
    --out external_sources/task_packages/$d --package-version v5 \
    --report results/task_packages/${t}_v5_d103_regression.json | tail -3; done
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
```

**Expected:** both Hamming packages pass all checks (P1 equivalent, W1–W3 confirmed counterexamples, scripted run ok). `validate` rebuilds into its `--out` directory and refuses if the bytes would differ, so the r2 and r1 directories are never overwritten.

**Launch requirements (unchanged otherwise, §10):** b2's batch configuration must point at `v5_collection_b2_r2`.
