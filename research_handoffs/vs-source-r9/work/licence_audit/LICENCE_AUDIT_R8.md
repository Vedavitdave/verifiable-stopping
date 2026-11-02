# Audit of the r8 files excluded only for missing per-file licence headers (evidence only)

Claude (AI), 2026-11-02. Not legal advice; no exception is granted and no rule is changed. Per-file data:
`licence_only_files_r8.json` (68 rows, with hashes, dependencies and rule outcomes).

## 1. Recount

- **Count confirmed: 68 files.** They are the `excluded_licence` rows of `enum_r8.json` (46, keyword-filtered
  TinyTapeout upstreams) plus `enum_r8_A3.json` (22, clock_hz = 0 upstreams).
- **Spread:** 26 repositories, 23 author families (GitHub owners; arghunter alone owns 4 repositories).
- **What "only for A5" means:** these files passed A1–A3 and A6. The enumerator stops at A5, so A4, A7 and
  the hand rules were never applied. Applying them now:

| Outcome after applying the remaining rules | Files |
|---|---|
| A4 fails (>64 inputs) or width unknown | 6 |
| A7 fails (dependency sequential, multi-module, absent, or >3 files) | 29 |
| Pass A4 and A7 (27 single-file, 6 resolvable only if their dependencies were also admitted) | 33 |
| …of those 33, fail a hand rule (trivial gate/adder/mux, duplicate ALU/popcount/Gray/decoder class, tables, Wokwi-generated, defines-only, simulation-only) | 31 |
| **Distinct useful tasks** | **2 files, 1 author family (afasolino/tt06_posit)**: posit addition core (`add.v`) and posit encoder (`data_posit_encoder.v`) |

**Files are not tasks.** The 68 files collapse to two plausible tasks, and both come from one repository.
The pool is far smaller than the raw count suggests.

## 2. Ten strongest candidates, one per author family

All ten share the same licence evidence:
- the repository `LICENSE` is the **unmodified TinyTapeout template Apache-2.0 text**, sha256 `c71d239d…`,
  identical in all 26 repositories;
- `info.yaml` has no licence field;
- the README has no licence statement;
- the file itself has no SPDX or licence line.

"Ownership" below is what the repository shows. It is not verified identity.

| # | Repository @ commit / file | Function | Ownership / provenance evidence | Vendored / generated? Conflicting notices | Other rules |
|---|---|---|---|---|---|
| 1 | afasolino/tt06_posit @7d8d4bdf / `src/add.v` (+`normalizer_16.v`, `right_shifter_sticky_16.v`) | 16-bit posit adder core, 40 inputs | HEAD commit by "Andrea Fasolino"; info.yaml lists 5 academic authors | Header says "Based on paper … Customized Posit Adders and Multipliers using the **FloPoCo** Core Generator"; signal names (`level5`, `stk4`, `Xpadded`) resemble FloPoCo-generated operators (not verified against FloPoCo output), so it is **possibly derived from generator output under another licence**. The wrapper keeps the template "Copyright (c) 2024 Your Name" | A1–A4, A6 pass; A7 passes structurally (2 submodules), but they lack licence evidence too. New class. **Fails only A5 plus the provenance question** |
| 2 | kb2ghz/tt_um_kb2ghz_xalu @6c158572 / `src/tt_um_kb2ghz_xalu.v` | 4-bit bit-slice ALU: L/R carries, ones'-complement mode, equality, ±zero | Commit and in-file comment by "Mike McCann 7/5/2024" | Says "tested on an Altera/Intel Cyclone II", so likely the author's own; no conflict seen | A5; H2 borderline (ALU class collected in B7); wrapper has unused clk/rst |
| 3 | HHRB98/UACJ-MIE-booth4 @3bcd282f / `src/tt_um_BoothMulti_hhrb98.v` | 4×4 Booth multiply, then absolute value | Account HHRB98; info.yaml "UACJ Group A" (course group) | Template `project.v` beside it still says "Your Name" | A5; H1/H2 (multiplier, Booth class); 8 functional inputs |
| 4 | sreeramtirumalasetty/major @6b0a6abe / `src/cla.v` | 15-bit carry-lookahead adder | **Mismatch**: account "sreeramtirumalasetty" vs info.yaml author "Varun Chandra Pendyala" | Two files keep "Your Name" | A5; H1 plain adder |
| 5 | Revenantx86/tt07-tinytpu @cdc35f35 / `src/systolic.v` | 2×2 systolic MAC array | Account Revenantx86; info.yaml "Refik" | Wrapper "Your Name" | A5; A2/A7: depends on sequential `mac.v` |
| 6 | DianaNatali/tt06_grayscale_sobel @eaf1b96e / `src/sobel_core.sv` | Sobel gradient | info.yaml "Diana Natali Maldonado Ramirez"; HEAD commit by a different person (team) | None in-file | A5; A4 (72 inputs in the ihp version); include of `parameters.svh` |
| 7 | calsokk/tt6_drEEm_tEEm_ppca @29e98323 / `src/trajectory_calc.v` | projectile trajectory arithmetic | 4 listed authors (team) | `project.v` "Your Name" | A5; A7 (sequential `dffre`); 136 lines |
| 8 | dgkaminski/tto6-submission @775e1244 / `src/alu.v` | 4-bit ALU (Cornell ECE2300 opcodes) | `project.v` header "Copyright (c) 2024 Daniel Kaminski", SPDX in a different file | Course opcode set (course material origin unclear) | A5; A7 (4 submodules > 3); H2 ALU |
| 9 | arghunter/CIC-Filter-Verilog @dbdd7c07 / `src/adder5bit16way.v` | count of ones in 16 bits | Account "arghunter"; a header elsewhere says "Copyright (c) 2024 Armaan Gomes" (**name differs from the account**) | Same code family across 4 repositories (`demux.v` duplicated) | A5; H2 popcount |
| 10 | matztron/tt06-PAL @f0a64eb7 / `src/PAL.v` | configurable PAL | Account matztron | `project.v` "Your Name" | A5; A7/A2 (depends on shift-register config `sr.v`) |

**Bottom line:** even if repository-level licence evidence were accepted, only #1 (and its sibling encoder)
would currently qualify. #1 carries an unresolved provenance question. Every other file fails an
independent rule.

## 3. Proposed repository-level licence-evidence policy (for review; NOT adopted)

Proposed rule A5-R:

1. **Scope.** A5-R applies only when a file has no per-file licence statement. Everything else (A1–A4, A6,
   A7, H1–H7, caps) is unchanged and must already pass.
2. **Repository licence.** The repository at the pinned commit contains a recognised OSI licence file
   (Apache-2.0, MIT, BSD-2/3, ISC, LGPL/GPL family). It is pinned by SHA-256 with the task.
3. **Ownership signals agree.** The repository owner, the commit author of the file, and any in-file or
   metadata author name are the same person or group. Any disagreement goes to a human, as in rows 4, 6 and 9.
4. **Not vendored or generated.** The file must not:
   - be byte-identical to a file in another repository;
   - carry a third-party copyright or header;
   - name a generator ("generated by", Wokwi, FloPoCo or another generator mentioned as the source);
   - have a structure that matches a known generator's output.

   "Based on paper X" is allowed only when the code is not a translation of a generator's output. If that
   cannot be shown, the file is not eligible (row 1 currently falls here).
5. **No conflicting notices.** No other licence text exists in the repository or in the file's directory.
   Template placeholders ("Your Name") count as **absence of attribution, not a conflict**. They must be
   recorded, and they are never treated as evidence of ownership.
6. **Template inheritance is recorded.** If the LICENSE is byte-identical to a known template (the
   TinyTapeout template, `c71d239d…`), record that, because the author may not have chosen it deliberately.
   Admit such a file only if the README, info.yaml or commit history shows the author kept the licence
   knowingly. **The user decides whether template inheritance alone is enough.**
7. **Recording.** The spec stores `license_evidence: "repository-level (A5-R)"`, the LICENSE hash, the
   ownership evidence fields, and the reviewer of the A5-R decision (human, not AI).
8. **Accounting.** A5-R tasks are marked in the lock and reports so they can be dropped wholesale if the
   policy is reversed.

No legal certainty is claimed. The policy records evidence; it does not prove licensing.

## 4. Optional evidence probe (does not admit anything)

`probe_shortlist_licence_evidence.json` pins `add.v` and its two submodules at 7d8d4bdf. If the policy is
ever considered, Codex can check tool compatibility with:

```bash
cd ~/Documents/URECA/vs-source-r9/work/licence_audit && python3 probe_tools_licence_evidence.py --repo ~/Documents/URECA/vs-launch-b6-retry
```
