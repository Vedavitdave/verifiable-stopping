# collection_b1: first live collection batch (D-96, revised by D-97)

**Status, 2026-10-17: PREPARED, NOT SUBMITTED.** D-97 changed the checker **before any launch**: package v5 / `formal_gate/v4` / checker `formal_equivalence/v3` (Yosys `proc -norom`; see `docs/checker_v3_package_v5.md`). It is still the same nine tasks, the same seed, and the same prompts. The D-96 lock and bundle were superseded, never used, and moved to `URECA/_to_delete/d97_superseded_collection_b1_v4/` with their SHA-256 sums. **Mac checks in §7a: DONE (D-98).** All passed: 30/30 checker-v3 tests, 13/13 v5 packages (including `ot_ascon_sbox`, validated but **not added**), recheck 84/84 identical to d94-r1, inventories OK, bundle `bafea8c2…` reproduced. The 5 `test_update_checkout` failures were a path-comparison bug in the root guard, now fixed and covered by tests (`docs/checker_v3_package_v5.md` §9). **Final Mac check (D-99): all 12 update-script tests pass; full suite 658 tests, no failures, 1 scikit-learn skip; no formatting errors in the pending changes.** Commit lists and messages are final (§6). The launch path was rehearsed end to end on scratch copies (§6a). **Remaining:** the §7 steps, each on your go-ahead. Nothing has been committed, pushed, transferred or submitted, and no model has been called. Earlier batches (pilot-a-r1, pilot-a2-r1) and the recheck are unchanged; their inventories still match.

## 1. What the batch is

| Item | Setting |
|---|---|
| Tasks | 9, all of which passed Codex's Mac validation (`results/task_packages/<task>_v4_validation_r1.json`, user-reported): `oc13_qadd`, `cvw_aplusbeq0`, `cvw_prioritythermometer`, `cv32_popcnt`, `cv32_ff_one`, `ot_onehot_enc`, `present_permutation`, `axis_priority_encoder`, `nyuzi_oh_to_idx`. They come from 7 projects and 2 sources. **`ot_ascon_sbox` is excluded** (§3). |
| Runs | **One per task**, seed 0, so 9 runs. Repeats are decided after the histories have been read. |
| Contract | **package v5** (= v4 prompts, references and `vector_rule/v1` tests), **`formal_gate/v4`** (checker **`formal_equivalence/v3`**: v2's structural check and 10 s replay budget, with Yosys `proc -norom` so constant case tables are not refused as ROMs), and `rtl_language/v1` (the `$clog2` ban is kept). Packages: `external_sources/task_packages/v5_collection_r1/`. |
| Policy | `baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1`: ladder, `reset_after_no_improvement=2`, give-up off, **cap 20**, `qwen2.5-coder:7b`, temperature 0, `num_predict` 2048. These are the same settings as A2. |
| Code | `pilot_batch.py --batch collection_b1`. Batch configurations now carry their own task list, seeds, package directory and scope text; batches A and A2 are unchanged and tested. |
| Lock | `verilog_eval_demo/task_specs/collection_b1.lock.json` (sha256 `2f5d07d1dd659439fa12a2abedffc3e8f00886349ca37b82cede2a7f50e199ab`; D-96's `4b5f5fcf…` is superseded). It covers 54 inputs: 45 package files plus 9 pinned sources. Prompt, vector and source hashes are identical to D-96's lock; only the gate, manifest, reference and test package files changed (the checker field and the packager comment headers). |
| Bundle | `external_sources/transfer/collection_b1_inputs.tar` (sha256 `bafea8c26f8ed61616d7af1aff4aaff610533d3db8b0a8fa243518d08330447b`; D-96's `47f899ce…` is superseded), deterministic, 54 files |
| Runner | `nscc/run_collection_b1.pbs`: the A2 runner with the batch name, a `collection-b1-rN` ID, `results/ace/collection_b1/`, seed 0 only, and 2 h walltime. The fail-closed order is unchanged: git → environment → preflight (lock, inputs, rebuild, reviews, language probe, versions, real-tool package validation per task) → run → report. |
| Report | The existing batch report: outcomes, tokens, checker time, language and formal rejections, unresolved runs, and the adapter check. The adapter now also reports phase counts, duplicate groups and counts of independent projects and runs. |

## 2. Description review (recorded honestly)

There are 9 entries in `task_specs/description_reviews.json`, appended only; the existing 10 reviews are untouched. **D-97:** the v5 prompts are byte-identical to the reviewed v4 prompts, so the reviews still bind (`check_reviews` passes against the new lock). Their `package_version` field still reads v4.

- **Who and what:** `kind: ai_technical_review`, `reviewer: Claude (AI model)`, approved for `collection_b1` only, each bound to the exact prompt SHA-256.
- **Method, per task:**
  1. I read the description against the reference RTL.
  2. I wrote a Python model **from the description text only** and compared it with an emulation of the reference RTL. The comparison used every input for the five small tasks; for the 32- and 64-bit tasks it used 100,000 seeded random inputs plus all v4 test vectors. Result: **0 disagreements** on all nine.
  3. I checked every worked example in the text: **0 wrong**.
  4. **Independent of my models:** the Mac validation proved each task's correct validation candidate formally equivalent to the real reference, and every wrong candidate a confirmed counterexample.
- **Limitations, recorded in each entry:** this review is **not independent**. The same AI wrote the descriptions and the reference emulations, and the emulation is cross-checked only through the formal proof of the correct candidate. It is **not human certification**. An independent review is still recommended before results are reported.

## 3. `ot_ascon_sbox`: why it got `scope_violation` (diagnosed in D-96, fixed in D-97)

- **What failed:** on the Mac, package validation failed for 3 of the 4 candidates (P1, W2, W3), each `UNKNOWN/TIMEOUT` with reason `scope_violation`. The scripted run then halted as `halt_unresolved`. The reference itself is fine: in the source audit's tool run its self-equivalence was `EQUIVALENT`.
- **Cause (from the artifacts):**
  - The three failing candidates are written as a 32-entry `case` table with constant outputs.
  - Yosys's `proc` includes the `proc_rom` pass. The validation log shows *"PROC_ROM pass (convert switches to ROMs). Converted 1 switch"*, and the elaborated candidate contains only `$meminit` and `$memrd_v2` cells.
  - The checker's scope guard treats any `$mem…` cell as state, so it refuses the proof.
  - That ROM is a **combinational** read-only table, so the refusal is a **false scope violation**.
  - W1, the identity function, has no table, so it was checked normally.
- **The same cause** explains `PRESENT-SBOX` (OpenCores) in the source audit: its reference is itself a case table.
- **When Yosys does this** (Yosys source, `passes/proc/proc_rom.cc`): it converts a `case` whose cases are fully defined constants and whose outputs are all constants, when there are at least 8 entries and the table is dense enough. `casez` with wildcards is not converted.
- **Risk to this batch:** a model candidate that writes a full constant case table of 8 or more entries hits the same refusal.
  - **What happens:** if Icarus passes such a candidate, the run halts as `success_gate_unresolved` (censored: no label, but no wrong label either). If Icarus fails it, the run simply continues.
  - **Plausible only for** `axis_priority_encoder` and `nyuzi_oh_to_idx`, which a model might write as a 16-entry table.
  - **Not measured.**
- **Fix (D-97, done; Mac confirmation pending):** checker `formal_equivalence/v3` elaborates with `proc -norom`. The option is confirmed in the Yosys 0.69 source; it still has to be confirmed on the installed binaries (§7a). The fix comes with a new gate contract (`formal_gate/v4`), package v5, a recheck of all saved candidates against recheck-d94-r1, and v5 validation of all 10 packages, including `ot_ascon_sbox`. collection_b1 moves to it and **stays at nine tasks**: adding `ot_ascon_sbox` is a separate batch decision, to be made once its v5 validation passes.

## 4. Cost estimate

These are estimates from A2's measured run (job `25840839.pbs101`), not measurements of this batch. A2 used 58 candidates, 156,450 tokens (about 2,700 per candidate), 295 s of model time (about 5.1 s per candidate) and 6.4 candidates per run. The job took 9 min 49 s in total, of which preflight was 23 s. 242 s of A2's 295 s of checker time came from loop candidates that ran into the old 120 s budget. Under checker v3 the same 84 saved candidates took **2.3 s of formal time in total, at most 0.10 s each** (recheck-d97-r1). The 57 v5 validation proofs took 0.04–0.26 s each.

| | Candidates | Tokens | Model time | Checker time |
|---|---|---|---|---|
| Typical (6–12 per run) | 54–108 | 0.15–0.29 M | 5–9 min | seconds |
| Worst case (all 9 runs reach the cap of 20) | 180 | about 0.49 M | about 15 min | normally under a minute; bounded per candidate by the 10 s replay and 60 s solver limits |

The whole job should take about **10–25 minutes on one A100 node**: preflight with 9 real-tool package validations, about 1–2 min, plus the runs. The walltime is 2 h. The model runs locally through Ollama on the node, so there is no API cost; the cost is NSCC node time.

## 5. Safe NSCC update: why the launch branch is built from C1

**The NSCC checkout** `~/verifiable-stopping-pilot-a` sits at **C1 = `2d89ee8`** (`pilot-a2-launch`). It holds pilot-a-r1 and pilot-a2-r1 as **untracked** files.

**Why not `main`:** `main` also contains C2, the pilot-a-r1 evidence. A commit on top of `main` would add those files on NSCC, where they already exist untracked; the fast-forward would collide, and the update script refuses. A test reproduces exactly this: `test_main_based_commit_collides_with_untracked_evidence`.

**So:**
- **C3**, the code commit, is made on `main`.
- It is then **cherry-picked onto `pilot-a2-launch` in a separate git worktree**, giving C3′ on the new branch `collection-b1-launch`. NSCC moves only to C3′, and `EXPECTED_COMMIT` = C3′.
- Use a worktree, not `git switch`: switching branches in the main checkout would remove C2's tracked evidence files from the working tree.

**`nscc/update_pilot_checkout.sh` (D-96 additions; the defaults behave exactly as in D-91):**
- `FROM_COMMITS` names the allowed starting HEAD (here C1).
- `EXTRA_INVENTORIES` adds the pilot-a2-r1 inventory, so **both earlier batches** are checked byte-for-byte before and after the update.
- It still only fetches from the bundle and runs `merge --ff-only`.
- It refuses on tracked changes, a wrong HEAD, a wrong tip, a non-fast-forward, any collision with an untracked file, or any change to either batch.
- 7 scripted-repository tests: fast-forward from C1; idempotent rerun; the default refusing a C1 HEAD; the main-based collision; a changed A2 file; a wrong expected SHA; a tracked change; a malformed inventory entry.

## 6. Commits (final; to be made only when authorised)

| | Commit | Path list | Message | Files | Where it goes |
|---|---|---|---|---|---|
| C3 | `feat: checker v2/v3 (proc -norom), formal_gate v3/v4, packages v4/v5, source audit r1, collection_b1 (D-93..D-98)` | `../commit_paths_d97_c3.txt` | `../commit_msg_d97_c3.txt` | **55** (12 modified, 43 new; 0 under `results/`) | `main`, then cherry-picked onto `pilot-a2-launch` as **C3′ = `collection-b1-launch`**, the only commit NSCC receives |
| C4 | `results: pilot-a2-r1 evidence, recheck-d94-r1/d97-r1, v4/v5 package validations (D-93..D-98)` | `../commit_paths_d97_c4.txt` | `../commit_msg_d97_c4.txt` | **83** (all new evidence) | **`main` only**: these paths exist untracked on NSCC |

**C3, 55 files:**
- 15 code files: 13 modules (checker, gate, schema, loop, packager, validation, adapter, batch, recheck, review, readiness, replay probe, source audit) and the 2 NSCC scripts;
- 6 test files and 9 small fixtures (the real pilot candidates and their Yosys `check` logs);
- 10 task specs, the lock and the reviews file, and 4 source-audit registry and result files;
- 9 documents: 7 topic documents plus the decision log and current state.

**C4, 83 files:**
- pilot-a2-r1, 51 files: the report (4), `preflight.json`, the per-seed config and summary (6), the trajectory, summary, task identity and gate config of each of the 9 runs (36), `review.json`, the batch inventory, and 2 replay probes;
- 8 recheck files: d94-r1 and d97-r1, each with its json, md, reconciliation or comparison, and inventory;
- 23 package-validation reports: 10 for v4 and 13 for v5;
- the source-audit result under checker v3.

**Excluded on purpose:**
- **Server logs:** 5 PBS job/seed logs and `timings.tsv` under `_logs/pilot-a2-r1`, and the Ollama server log. They were dropped from the earlier C4 list on 2026-10-17. Their hashes stay in the batch inventory; the timings are also in `report/timings.tsv`.
- **Scratch:**
  - the recheck work trees: 772 files each for d94-r1 and d97-r1;
  - the preflight and gate-preflight work directories of both batches: 237 files each;
  - 26 replay-probe scratch files;
  - the `outputs/` leftovers: 4 files.
- **Third-party and generated inputs:** everything under `external_sources/`, which is gitignored. That covers the pinned sources, the v4/v5 packages and the transfer bundle; they reach NSCC in the input bundle.
- **Backups and superseded files:** the `$HOME/a3` copies on the VM, and `URECA/_to_delete/` (the superseded D-96 lock, bundle and commit lists). None of these are in the repository.

C4's diff has 4 trailing-whitespace warnings, all in A2's recorded `report/report.md`. They are deliberate Markdown line breaks in original evidence and are left as they are. C3's `git diff --cached --check` is clean.

### 6a. Launch-path rehearsal (2026-10-17, on throwaway clones on the desktop VM; the real repository was not touched)

Each step was run on a throwaway clone, never in the real repository:

1. Clone the repository at `main` (`e71b107`), copy in the 55 C3 paths, then `git add --pathspec-from-file`. The result: 55 staged, `--check` clean, no `results/` paths. Commit C3.
2. Copy in the 83 C4 paths and commit C4.
3. Create a worktree from `pilot-a2-launch` and cherry-pick C3. The pick applied cleanly. C3′ adds the same 55 files and nothing under `results/`. Its tree equals C3's tree everywhere outside `results/`. (C2 touched only `results/` paths, so there are no conflicts.)
4. Bundle `pilot-a2-launch..collection-b1-launch` (159 KB) and verify it.
5. Build an NSCC-like checkout at C1 `2d89ee8`, holding the real pilot-a-r1 and pilot-a2-r1 trees and logs as **untracked** files. Both inventories (1,133 and 1,206 files) were OK.
6. Run `update_pilot_checkout.sh` with `FROM_COMMITS=C1` and `EXTRA_INVENTORIES=A2`, giving a **fast-forward to C3′, exit 0**. HEAD = C3′, no tracked changes, and **both batches byte-identical before and after**. A rerun is idempotent (exit 0).
7. **Negative control:** a main-based commit is **refused** ("would overwrite untracked files"), and HEAD stays at C1.
8. In the updated checkout:
   - `unbundle` of `collection_b1_inputs.tar` (`bafea8c2…`) checked 54 files;
   - `lock` regenerates byte-identically, and `bundle` reproduces `bafea8c2…`;
   - the 9 reviews bind;
   - all 9 packages rebuild identically from spec and source;
   - `test_collection_b1`, `test_checker_v3`, `test_update_checkout`, `test_pilot_batch` and `test_formal_gate` give 86 run, OK (24 tool skips).

**What the rehearsal does not cover:** the real NSCC host, its Yosys binary (the preflight's real-tool validation fails closed if `proc -norom` is missing), Ollama and the model, the PBS scheduler, and the actual commit SHAs. The SHAs depend on author and date, so `EXPECTED_COMMIT` must be read from the real C3′.

## 7. Launch steps (each needs your go-ahead)

1. **Done:** §7a (D-98) and the final Mac suite (D-99). **Mac, review:** read this document, `../commit_msg_d97_c3.txt`, `../commit_msg_d97_c4.txt` and the staged diff of C3.
2. **Mac, commit C3 and C4:**
   ```bash
   git status --porcelain | grep '^[MADR]' && echo "STOP: something is already staged"
   git add --pathspec-from-file=../commit_paths_d97_c3.txt
   test "$(git diff --cached --name-only | wc -l)" -eq 55 && git diff --cached --check && git commit -F ../commit_msg_d97_c3.txt
   C3=$(git rev-parse HEAD)
   git add --pathspec-from-file=../commit_paths_d97_c4.txt
   test "$(git diff --cached --name-only | wc -l)" -eq 83 && git commit -F ../commit_msg_d97_c4.txt   # 4 known whitespace warnings in A2 report.md
   git worktree add -b collection-b1-launch ../vs-launch-b1 pilot-a2-launch   # separate folder; main checkout untouched
   git -C ../vs-launch-b1 cherry-pick "$C3"                         # C3' = collection-b1-launch
   git -C ../vs-launch-b1 diff --name-only pilot-a2-launch HEAD | wc -l   # must print 55
   git -C ../vs-launch-b1 rev-parse HEAD                             # this is <C3' full SHA>
   git -C ../vs-launch-b1 diff --name-only pilot-a2-launch HEAD | grep '^results/' && echo STOP || echo "no results paths"
   git push origin main collection-b1-launch
   ```
3. **Mac, bundle and lock check:**
   ```bash
   python3 verilog_eval_demo/pilot_batch.py --batch collection_b1 bundle        # prints bafea8c2…
   git bundle create ../ureca-collection-b1.bundle pilot-a2-launch..collection-b1-launch
   git bundle verify ../ureca-collection-b1.bundle
   shasum -a 256 ../ureca-collection-b1.bundle external_sources/transfer/collection_b1_inputs.tar
   mkdir -p ../collection-b1-transfer
   cp ../ureca-collection-b1.bundle nscc/update_pilot_checkout.sh external_sources/transfer/collection_b1_inputs.tar ../collection-b1-transfer/
   cp results/ace/pilot_batch_a/diagnostics/pilot-a-r1/batch_inventory.sha256 ../collection-b1-transfer/a1_inventory.sha256
   cp results/ace/pilot_batch_a2/diagnostics/pilot-a2-r1/batch_inventory.sha256 ../collection-b1-transfer/a2_inventory.sha256
   /opt/homebrew/bin/rsync -a ../collection-b1-transfer/ dave0015@aspire2antu.nscc.sg:~/collection-b1-transfer/   # a NEW folder
   ```
4. **NSCC, update and unbundle:**
   ```bash
   cd ~/collection-b1-transfer && sha256sum *
   FROM_COMMITS=2d89ee8fb414c1a5cb7c098f3e8012ae7e2a87ed \
   EXTRA_INVENTORIES="$HOME/collection-b1-transfer/a2_inventory.sha256=results/ace/pilot_batch_a2" \
   bash update_pilot_checkout.sh ~/verifiable-stopping-pilot-a ~/collection-b1-transfer/ureca-collection-b1.bundle \
        collection-b1-launch <C3' full SHA> ~/collection-b1-transfer/a1_inventory.sha256
   cd ~/verifiable-stopping-pilot-a
   cp -n ~/collection-b1-transfer/collection_b1_inputs.tar external_sources/transfer/
   module load miniforge3/25.3.1 && source "$(conda info --base)/etc/profile.d/conda.sh" && conda activate vlsi
   python3 verilog_eval_demo/pilot_batch.py --batch collection_b1 unbundle
   git status --porcelain --untracked-files=no          # must print nothing
   ```
5. **NSCC, submit:**
   ```bash
   qsub -v BATCH_ID=collection-b1-r1,EXPECTED_COMMIT=<C3' full SHA>,EXPECT_MODEL_DIGEST=dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364 nscc/run_collection_b1.pbs
   ```
6. **Retrieve and read:** bring back the report, logs and evidence as for A2, check the inventory, then decide on repeats and the next tasks.

## 7a. Mac checks before any launch (D-97; for Codex; no model calls)

From the repository root, with the usual environment (Icarus 13, Yosys 0.69). Each command writes only new files; none of them touch the original batches.

```bash
# 0. the installed Yosys has the option (Mac now; NSCC preflight later, same command)
yosys -V && yosys -h proc | grep -n -- '-norom'

# 1. tests: the new real-tool tests, then the whole suite
python3 -m unittest -v verilog_eval_demo.tests.test_checker_v3 2>&1 | tail -40
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -5

# 2. recheck all 84 saved candidates under v5 and compare with recheck-d94-r1 (read only)
shasum -a 256 results/ace/recheck/recheck-d94-r1/recheck.json          # expect 002c0392...
python3 verilog_eval_demo/candidate_recheck.py --target-package v5 --recheck-id recheck-d97-r1 \
    --compare-to results/ace/recheck/recheck-d94-r1/recheck.json
shasum -a 256 results/ace/recheck/recheck-d94-r1/recheck.json          # must be unchanged
(cd results/ace/recheck && find recheck-d97-r1 -type f | LC_ALL=C sort | xargs shasum -a 256) \
    > results/ace/recheck/recheck-d97-r1.inventory.sha256   # all files, as for d94-r1

# 3. validate all 13 v5 packages (10 collection, incl. ot_ascon_sbox; 3 pilot)
for t in oc13_qadd cvw_aplusbeq0 cvw_prioritythermometer cv32_popcnt cv32_ff_one ot_onehot_enc \
         ot_ascon_sbox present_permutation axis_priority_encoder nyuzi_oh_to_idx; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
    --out external_sources/task_packages/v5_collection_r1 --package-version v5 \
    --report results/task_packages/${t}_v5_validation_r1.json | tail -3
done
for t in oc02_bitscan oc22_gray2bin oc26_mux4to1; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
    --out external_sources/task_packages/v5 --package-version v5 \
    --report results/task_packages/${t}_v5_validation_r1.json | tail -3
done

# 4. source audit tool pass under v3 (writes r1_tools_checker_v3.json; r1_tools.json untouched)
shasum -a 256 verilog_eval_demo/task_specs/source_audit/r1_tools.json
python3 verilog_eval_demo/source_audit.py tools --checker formal_equivalence/v3
shasum -a 256 verilog_eval_demo/task_specs/source_audit/r1_tools.json   # must be unchanged

# 5. the lock still matches and the reviews still bind
python3 verilog_eval_demo/pilot_batch.py --batch collection_b1 lock      # must not complain
python3 verilog_eval_demo/pilot_batch.py --batch collection_b1 bundle    # prints bafea8c2...

# 6. both earlier batches are unchanged
(cd results/ace/pilot_batch_a && shasum -a 256 -c diagnostics/pilot-a-r1/batch_inventory.sha256 | grep -v ': OK$' ; true)
(cd results/ace/pilot_batch_a2 && shasum -a 256 -c diagnostics/pilot-a2-r1/batch_inventory.sha256 | grep -v ': OK$' ; true)
```

**What to report back:**
- the `-norom` line;
- the test summaries;
- from step 2, the `comparison` block. The prediction is 84 compared, 84 identical, no unexpected differences. **Any** difference is reported, not explained away.
- per-package `all_checks_passed`, and for `ot_ascon_sbox` the four candidate outcomes. The prediction is P1 EQUIVALENT and W1–W3 confirmed counterexamples.
- from step 4, `ok`/`failed`. The prediction is that PRESENT-SBOX moves to ok, while OC-14 and CC-ONEHOT stay failed for their own reasons.
- the lock and bundle messages and the inventory checks (no lines printed).

## 8. Tests

**Mac (Codex):** all 12 update-script tests pass. The final full suite ran **658 tests with no failures and 1 skip** (scikit-learn not installed), including the 12 real-tool checker-v3 tests. There are no formatting errors in the pending changes.

**Desktop VM (no Yosys or Icarus):** 658 run, 51 skipped, OK. The golden test passes.

### Earlier VM detail (D-96/D-97)


**Full suite (D-97):** 653 run, 51 skipped (tools, scikit-learn), OK. The golden test passes. **New in D-97:** `test_checker_v3.py` (30 tests: 18 offline, 12 real-tool for the Mac), and `test_collection_b1.py` updated to v5 / `formal_gate/v4` / checker v3.

**New:**
- `test_collection_b1.py` (6 tests):
  - the configuration;
  - the runner script;
  - the committed lock and bundle;
  - the reviews bound to the exact prompts;
  - preflight and argv;
  - a scripted 9-run batch through the real loop with fake tools, which checks the v3 records, the checker arguments, the report and the adapter phases.
- `test_update_checkout.py` (7 tests).
