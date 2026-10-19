# collection_b2: second collection batch (D-104)

**Status, 2026-10-19: PREPARED, NOT SUBMITTED.** Nothing has been committed, pushed, transferred or submitted, and no model has been called.

## 1. The batch

| Item | Setting |
|---|---|
| Tasks | 6: `ot_ascon_sbox`, `present_sbox`, `ot_hamming_enc22`, `ot_hamming_dec22`, `cvw_clmul`, `cvw_comparator16` (declared WIDTH = 16). They come from 3 projects and 2 sources; none was in b1. |
| Runs | one per task, seed 0, so 6 runs |
| Contract | **identical to collection_b1:** package v5, `formal_gate/v4` (checker `formal_equivalence/v3`), `rtl_language/v1`, policy `baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1`, cap 20, `qwen2.5-coder:7b`, temperature 0. A test asserts the equality, so b1 and b2 pool. |
| Packages | `external_sources/task_packages/v5_collection_b2_r2/`, the D-103 rebuild. The first b2 build is kept and never used. |
| Lock | `verilog_eval_demo/task_specs/collection_b2.lock.json` (sha256 `f83947063c27065f809e051c2d43b96f50efd690cca0bf572ca5ce1a09561a0f`), covering 36 inputs: 30 package files and 6 pinned sources |
| Bundle | `external_sources/transfer/collection_b2_inputs.tar` (sha256 `a36f237883aa3eddaafd12999921c6f6d189d7b0fa6cb2d3cfb892a9021641f6`) |
| Runner | `nscc/run_collection_b2.pbs`: b1's runner with the batch name changed. A test checks that only comments differ. The fail-closed order is unchanged: git, then the environment, then preflight (lock, inputs, rebuild from source, reviews, language probe, versions, real-tool package validation of every task), then the run, then the report. |
| Reviews | 6 AI technical reviews bound to the exact prompts, approved for collection_b2 only. They are NOT independent and NOT human certification. |
| Project cap | 4 per project, counted across b1 and b2: opentitan 4, cvw 4, present_encryptor 2 |

## 2. Evidence before launch (Mac, Codex, user-reported)

- **24 targeted tests passed:** `test_module_rename` (16) and `test_collection_b2_specs` (8).
- **All 6 packages pass real-tool validation** (4/4 candidates each):
  - ascon, present_sbox, clmul and comparator16 in `results/task_packages/*_v5_b2_validation_r1.json`;
  - both Hamming packages in `*_v5_b2r2_validation_r1.json`.
- **Three regression packages pass:** `ot_ascon_sbox`, `cv32_ff_one` and `oc13_qadd` (`*_v5_d103_regression.json`).
- **Full suite:** 697 tests, no failures, 1 skip (scikit-learn not installed).

## 3. Runner test (desktop VM, scripted model, fake tools)

`test_collection_b2` (6 tests) checks:
- the configuration and its equality with b1;
- the runner;
- the committed lock and bundle;
- the reviews;
- preflight and argv.

It also runs a **scripted 6-run batch** through the real loop. Each task gets a language violation, then a wrong design (an Icarus fail with a counterexample), then the correct design. Expected and observed:
- 6/6 solved, 18 candidates, 6 language rejections;
- the `formal_gate/v4` records and terminal fields are present, and the gate receives checker v3 with a 10 s replay budget;
- the adapter's phases come out as 6 after_evaluated and 6 after_language_reject, both labelled 1;
- 3 independent projects.

## 4. Cost estimate

These are estimates from b1's measured rates (job `25869811`: 52 candidates, 154,009 tokens, 275 s of model time, 5 min 36 s in total), not a measurement of this batch.

| | Candidates | Tokens | Model time |
|---|---|---|---|
| Typical (1–12 per run) | 6–72 | 0.02–0.2 M | 0.5–6 min |
| Worst case (all 6 runs reach the cap) | 120 | about 0.36 M | about 11 min |

- **Formal checking:** the 57 b2 validation proofs took 0.04–0.26 s each.
- **Job time:** expect about 5–20 minutes on one A100 node, with a 2 h walltime limit.
- **Cost type:** NSCC node time only; there is no API cost.

## 5. Commits (to be made only when authorised)

| | Commit | Path list | Message | Files | Where it goes |
|---|---|---|---|---|---|
| C5 | code, specs, docs, tests, lock, runner | `../commit_paths_d104_c5.txt` | `../commit_msg_d104_c5.txt` | **31** (9 modified, 22 new; none under `results/`) | `main`, then cherry-picked onto `collection-b1-launch` as **C5′ = `collection-b2-launch`**, the only commit NSCC receives |
| C6 | collection-b1-r1 evidence, the b2 validations | `../commit_paths_d104_c6.txt` | `../commit_msg_d104_c6.txt` | **59** (1.6 MB) | **`main` only.** b1's results exist untracked on NSCC. |

**Excluded on purpose:**
- **Server logs:** b1's job, seed and Ollama logs. Their hashes stay in the batch inventory.
- **Candidate sources:** ignored by the repository.
- **Scratch:** preflight and gate-preflight work directories, and the probe's Yosys and Icarus scratch.
- **Gitignored inputs:** everything under `external_sources/`, which reaches NSCC in the input bundle.
- **Not part of this work:** the `outputs/` leftovers and the earlier batches' scratch.

C5's `git diff --cached --check` is clean. C6 shows 4 trailing-whitespace warnings, all in b1's recorded `report/report.md`. They are deliberate Markdown line breaks in original evidence and are left as they are (the same as A2's in C4).

### 5a. Launch-path rehearsal (VM, throwaway clones; the real repository untouched)

See §8 for the results.

## 6. Safe NSCC update

**Where NSCC is:** the checkout sits at **`e5f0da6`** (`collection-b1-launch`). It holds pilot-a-r1, pilot-a2-r1 and collection-b1-r1 as **untracked** files.

**What it receives:** only C5′, the code commit cherry-picked onto `collection-b1-launch`, which fast-forwards from `e5f0da6`.

**Why not `main`:** a commit on top of `main` would also carry C2, C4 and C6. Those add tracked files at paths that already exist untracked on NSCC, so the update script refuses (rehearsed in §8).

**`update_pilot_checkout.sh`:**
- `FROM_COMMITS=e5f0da665377edb497e82d96119032f559c8bf9f`;
- the pilot-a-r1 inventory as the positional argument;
- `EXTRA_INVENTORIES` set to **both** pilot-a2-r1 and collection-b1-r1.

So all three earlier batches are checked byte-for-byte before and after the update.

**About the b1 inventory:** it was made on the VM after the download. If NSCC's copy differs from the downloaded one in any byte, the script refuses. That is the right outcome; we would then investigate before proceeding.

## 7. Launch steps (each needs your go-ahead)

1. **Mac, review:** this document, both messages, and the staged diff of C5.
2. **Mac, commit and build the launch branch:**
   ```bash
   git status --porcelain | grep '^[MADR]' && echo "STOP: something is already staged"
   git add --pathspec-from-file=../commit_paths_d104_c5.txt
   test "$(git diff --cached --name-only | wc -l)" -eq 31 && git diff --cached --check && git commit -F ../commit_msg_d104_c5.txt
   C5=$(git rev-parse HEAD)
   git add --pathspec-from-file=../commit_paths_d104_c6.txt
   test "$(git diff --cached --name-only | wc -l)" -eq 59 && git commit -F ../commit_msg_d104_c6.txt   # 4 known whitespace warnings in b1 report.md
   git worktree add -b collection-b2-launch ../vs-launch-b2 collection-b1-launch
   git -C ../vs-launch-b2 cherry-pick "$C5"
   git -C ../vs-launch-b2 diff --name-only collection-b1-launch HEAD | grep '^results/' && echo STOP || echo "no results paths"
   git -C ../vs-launch-b2 diff --name-only collection-b1-launch HEAD | wc -l      # must print 31
   git -C ../vs-launch-b2 rev-parse HEAD                                         # = <C5' full SHA>
   git push origin main collection-b2-launch
   ```
3. **Mac, bundle and transfer:**
   ```bash
   python3 verilog_eval_demo/pilot_batch.py --batch collection_b2 bundle            # prints a36f2378...
   git bundle create ../ureca-collection-b2.bundle collection-b1-launch..collection-b2-launch
   git bundle verify ../ureca-collection-b2.bundle
   mkdir -p ../collection-b2-transfer
   cp ../ureca-collection-b2.bundle nscc/update_pilot_checkout.sh external_sources/transfer/collection_b2_inputs.tar ../collection-b2-transfer/
   cp results/ace/pilot_batch_a/diagnostics/pilot-a-r1/batch_inventory.sha256 ../collection-b2-transfer/a1_inventory.sha256
   cp results/ace/pilot_batch_a2/diagnostics/pilot-a2-r1/batch_inventory.sha256 ../collection-b2-transfer/a2_inventory.sha256
   cp results/ace/collection_b1/diagnostics/collection-b1-r1/batch_inventory.sha256 ../collection-b2-transfer/b1_inventory.sha256
   (cd ../collection-b2-transfer && shasum -a 256 *)
   /opt/homebrew/bin/rsync -a ../collection-b2-transfer/ dave0015@aspire2antu.nscc.sg:~/collection-b2-transfer/   # a NEW folder
   ```
4. **NSCC, update and unbundle:**
   ```bash
   cd ~/collection-b2-transfer && sha256sum *
   FROM_COMMITS=e5f0da665377edb497e82d96119032f559c8bf9f \
   EXTRA_INVENTORIES="$HOME/collection-b2-transfer/a2_inventory.sha256=results/ace/pilot_batch_a2 $HOME/collection-b2-transfer/b1_inventory.sha256=results/ace/collection_b1" \
   bash update_pilot_checkout.sh ~/verifiable-stopping-pilot-a ~/collection-b2-transfer/ureca-collection-b2.bundle \
        collection-b2-launch <C5' full SHA> ~/collection-b2-transfer/a1_inventory.sha256
   cd ~/verifiable-stopping-pilot-a
   cp -n ~/collection-b2-transfer/collection_b2_inputs.tar external_sources/transfer/
   module load miniforge3/25.3.1 && source "$(conda info --base)/etc/profile.d/conda.sh" && conda activate vlsi
   python3 verilog_eval_demo/pilot_batch.py --batch collection_b2 unbundle
   git status --porcelain --untracked-files=no          # must print nothing
   ```
5. **NSCC, submit:**
   ```bash
   qsub -v BATCH_ID=collection-b2-r1,EXPECTED_COMMIT=<C5' full SHA>,EXPECT_MODEL_DIGEST=dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364 nscc/run_collection_b2.pbs
   ```
6. **Retrieve and read:** hash the downloaded batch first, as for b1, then review it.

## 8. Launch-path rehearsal results (2026-10-19, VM, throwaway clones; the real repository untouched)

1. **Build the commits.** I cloned the repository at `main` (`9e67fba`), copied in the 31 C5 paths and staged them: 31 staged (22 added, 9 modified), none under `results/`, and `--check` was clean. Then I committed C5, copied in the 59 C6 paths and committed C6. All 59 are under `results/`, and the 4 known whitespace warnings appeared.
2. **Build the launch branch.** I made a worktree from `collection-b1-launch` (`e5f0da6`) and cherry-picked C5. It applied cleanly; C5′ adds 31 files and none under `results/`.
   - C5′ differs from C5 outside `results/` in exactly one file, `task_specs/source_audit/r1_tools_checker_v3.json`. That file is in C4 on `main` only (evidence from D-98) and is not needed for the run.
3. **Bundle.** The bundle `collection-b1-launch..collection-b2-launch` verifies (72 KB).
4. **The NSCC-like checkout.** It sits at `e5f0da6`, holding the real pilot-a-r1, pilot-a2-r1 and collection-b1-r1 trees and logs as untracked files. All three inventories were OK beforehand.
5. **Negative control, a main-based commit:** refused ("not a fast-forward from e5f0da6"), with HEAD unchanged.
6. **The launch update.** `update_pilot_checkout.sh` was run with `FROM_COMMITS=e5f0da6` and `EXTRA_INVENTORIES` set to A2 and b1:
   - exit 0, HEAD = C5′, no tracked changes;
   - **A1, A2 and b1 byte-identical afterwards**;
   - a rerun is idempotent.
7. **Negative control, evidence on the launch branch.** I cherry-picked C6 onto C5′ and offered it as an update. It was refused ("would overwrite untracked files", listing 44 collection_b1 paths), HEAD stayed at C5′ and b1 stayed intact. So the evidence must stay `main`-only, and the script enforces that.
8. **Checks in the updated checkout:**
   - unbundling `collection_b2_inputs.tar` checked 36 files;
   - `lock` regenerates byte-identically, and `bundle` reproduces `a36f2378…`;
   - the 6 reviews bind;
   - the 6 packages rebuild identically from spec and source;
   - no tracked changes;
   - `test_collection_b2`, `test_collection_b2_specs`, `test_module_rename` and `test_collection_b1`: 36 run, OK (7 skipped for tools or for package directories that only exist on the Mac).

**Fix made during the rehearsal:** three package-comparison tests assumed directories that exist only on the Mac, such as the first, discarded b2 build. They now skip where those directories are absent, as on a fresh NSCC checkout. On the Mac and the VM they still run, and they pass.

**What the rehearsal does not cover:** the real NSCC host and its Yosys, Icarus, Ollama, model and PBS; the real commit SHAs, which depend on author and date; and whether NSCC's b1 files match the downloaded copy byte for byte (the update script checks that).
