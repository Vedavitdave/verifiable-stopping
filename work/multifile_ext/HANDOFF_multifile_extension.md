# support_files/v1 — bounded multi-file packaging: handoff, 2026-10-26

Prepared by Claude while B5 collects on NSCC. No model calls, NSCC submissions, fitting, installs, commits or pushes.
Not touched: GBT code, raw run records, B5's launch branch, existing packages, pilot_batch.py, decision logs, current_state.md,
description_reviews.json, and every file in the main checkout (`verifiable-stopping/` git status unchanged).

## Where the work is

- `URECA/vs-multifile/` is a separate working copy exported from main HEAD `5abbf59` with `git archive` (BASE_COMMIT.txt).
  It is not a git worktree: git commands in the mounted folder cannot remove lock files, so no git state was written.
  `external_sources` is a symlink to the main checkout's gitignored folder (read-only use, plus new pins below).
- `work/multifile_ext/support_files_v1.patch` holds the code change against `5abbf59`; `git apply --check` passes on a
  fresh clone. Apply it in main only after review.

## Design (rule `support_files/v1`)

A spec may add `reference.support_files`: at most **three** entries `{path, local_file, sha256, role, license_evidence}`.

| Check | Rule |
|---|---|
| Same commit | each `local_file` must equal `<top file's pinned commit folder>/<path>`; nothing from another commit or repository |
| Hash | each file's SHA-256 must match the spec (as for the top file) |
| Licence | each file needs a per-file licence statement (existing `source_audit.license_header`) and recorded evidence |
| Roles | `include` (inlined in place at a matching `` `include "<basename>" `` in code), `unit_prelude` (compilation-unit typedefs/enums/guards; may not declare modules or packages), `package` (one package per file), `submodule` (one module per file) |
| Missing dependency | refused: an `` `include `` in code with no declared file; a `pkg::` / import of an undeclared package; an instantiated module with no declared submodule; a declared submodule that is never instantiated |
| Names | packages and submodules are renamed `pkg_<task>__<name>` **only at identifier tokens in code** (comments and strings untouched; whole tokens only). Refused: two files declaring the same module/package, a support module named like the top, a new name already used anywhere, prelude names equal to a port, TopModule, RefModule, the core name or a renamed module |
| Order | fixed: header comment listing every file and hash, unit preludes, packages, submodules (each in declared order, between begin/end markers), the top (renamed core, includes expanded), then the unchanged wrapper |
| Prompt | built only from the description and interface, as before; supporting code never enters it. The description audit now also checks supporting identifiers for leaks |
| Manifest | only when used: `support_files` with rule, order, files (path, role, hash, licence evidence and detected header), renames and prelude names |
| Unused | when `support_files` is absent, no new code runs; every existing package rebuilds byte-identically (existing test) |

Package version stays v5; the checker, formal gate (v4), checker contract (v3) and language contract are unchanged,
because the reference is still one self-contained file.

## The two examples

| Task | Support | Verdict |
|---|---|---|
| **j80_jump_test** (80x86, family jamieiles) | `rtl/FlagsEnum.sv` as unit_prelude (upstream `rtl/CMakeLists.txt` lists it before JumpTest.sv) | **Qualified**: x86 jump-condition decision from opcode + flags (24 inputs); no existing task does this; 80x86 becomes 2/4 |
| hazard3_priority_encode (Hazard3, family wren6991) | hazard3_onehot_priority.v, hazard3_onehot_encode.v as submodules | **Packaged, not qualified**: with shipped HIGHEST_WINS=0 it reports the lowest set bit, the same function as b1 cv32_ff_one (the other setting would be b1 axis_priority_encoder). Kept as the working submodule example |

Both: description-only model = source emulation with 0 disagreements (Hazard3 every input; JumpTest every opcode x 400
flag words = 102,400 inputs); fixed P1 + W1–W3 inside rtl_language/v1, each wrong control caught by >=1 v5 vector
(JumpTest W1 11, W2 45, W3 1; Hazard3 541/541/557); offline source screen eligible (`mf_offline.json`).
JumpTest controls: W1 signed less-than inverted; W2 compares only opcode[6:0]; W3 parity read from flags[4].

Correction found while checking distinctness: B5's **hazard3_onehot_encode is the same function as b1
nyuzi_oh_to_idx** (OR of set-bit positions, 16 vs 4 bits). The r5 hand screen missed this; it is already
collected, so treat it as a near-duplicate in analysis.

## Screening of the remaining proposed candidates (`multifile_screen.json`)

Actual useful yield: **1 task (j80_jump_test)**. The rest:
- Berkeley HardFloat compare/convert: needs a three-module file plus two include files (4 > 3) and a declared precision.
- e200 ALU/branch/dispatch/write-back: 68–431 inputs after the headers are resolved (> 64).
- e200 ifu_minidec: technically fits (3 files, 32 inputs) but its outputs come from a 1,400-line RV32IMC decoder; a
  complete, checkable description is not credible now. Deferred.
- OH carry-save chain: the existing licence detector does not recognise its per-file MIT statement. Not relaxed.
- Hazard3 shifter/branch compare, cv32e40s/x, kronos: > 64 inputs.
- cvw, opentitan, openc906 items: projects at the cap. Caliptra/e200 leftovers: trivial or clock cells.
The extension is sound but adds little yield under the current scope (combinational, <= 64 inputs, per-file licence).

## Tests run here (VM, no Icarus/Yosys)

- New `verilog_eval_demo/tests/test_support_files.py`: 17 tests, all pass. They cover assembly order, token-only renames
  (comments/strings untouched, end labels renamed), include inlining, prompt free of supporting code, reproducible
  builds, prelude ordering, missing submodule/include/file, unused submodule, changed file and wrong declared hash,
  duplicate module, renamed-name collision, prelude/port conflict, the three-file limit, same-commit rule, licence
  requirement and unknown role.
- Full suite with the patch, in a scratch git clone of main (results and external_sources linked read-only):
  **769 tests, OK, 54 skips** (752 existing + 17 new). That includes the rebuild of every existing package directory
  byte-identically. The main checkout itself: 752 OK. (Running inside the exported copy gives 20 environment errors:
  no `.git` and untracked run records absent — not code failures.)
- `work/multifile_ext/test_multifile_examples.py`: 3 pass, 1 skipped (real tools).
- **Not run (Mac): real-tool package validation of the two examples.** Do not run `source_audit.py tools` on them:
  that check compiles the top file alone and will fail by design; package validation compiles the assembled reference.

Mac risks to watch: SystemVerilog `typedef enum` at compilation-unit scope and `unique casez` (JumpTest) under Yosys;
the formal self-check compiles the reference twice in one run, which relies on FlagsEnum.sv's own
`` `ifndef FLAGSENUM `` guard. Any failure means the example is dropped or the rule revised, not a source edit.

## Changed and new files

In `URECA/vs-multifile/` (separate copy):
- `verilog_eval_demo/task_packager.py` (modified: +~210 lines; SHA-256 f5d28b87…)
- `verilog_eval_demo/tests/test_support_files.py` (new)
- `work/multifile_ext/`: HANDOFF_multifile_extension.md, gen_mf.py, test_multifile_examples.py, support_files_v1.patch,
  specs/{j80_jump_test,hazard3_priority_encode}.json, packages_v5/ (10 files), mf_candidates.json, mf_pinned.json,
  mf_offline.json, multifile_screen.json, build_report.json, description_reviews_mf.json (AI, not independent)
- `BASE_COMMIT.txt`, and the symlink `external_sources`.
New gitignored pins in the main checkout: `external_sources/source_audit/80x86/a12778b40ae9/rtl/{JumpTest.sv,FlagsEnum.sv}`
and `external_sources/source_audit/Hazard3/8af992930f71/hdl/arith/{hazard3_priority_encode.v,hazard3_onehot_priority.v}`.

## Exact Mac commands (no model calls)

```bash
cd ~/Documents/URECA/vs-multifile
python3 -m unittest -v verilog_eval_demo.tests.test_support_files
python3 -m unittest -v work/multifile_ext/test_multifile_examples.py      # includes real-tool validation of both
mkdir -p work/multifile_ext/validation
for t in j80_jump_test hazard3_priority_encode; do
  python3 verilog_eval_demo/task_packager.py validate work/multifile_ext/specs/$t.json \
    --out work/multifile_ext/packages_v5 --package-version v5 \
    --report work/multifile_ext/validation/${t}_v5_mf_validation.json | tail -4
done
# full regression with the patch, in a git checkout (the exported copy has no .git):
cd ~/Documents/URECA/verifiable-stopping
git worktree add ../vs-mf-check 5abbf59 && cd ../vs-mf-check && git apply ../vs-multifile/work/multifile_ext/support_files_v1.patch
ln -s ../verifiable-stopping/external_sources external_sources && rm -rf results && ln -s ../verifiable-stopping/results results
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
```
(The last block creates a throwaway worktree on the Mac, where git can remove its own lock files.)
