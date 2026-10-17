# Checker formal_equivalence/v3, formal_gate/v4, package v5 (D-97)

**Status, 2026-10-17: implemented; Mac real-tool evidence COMPLETE (D-98, §8).** Nothing has been committed, pushed, transferred or submitted, and no model has been called.

## 1. The problem in one paragraph

The checker proves a candidate equal to the reference by asking Yosys to build both into gates and then asking a SAT solver whether any input makes them differ. Before it does that, a *scope guard* refuses anything with memory (flip-flops, latches, RAMs), because a single SAT query can only reason about combinational logic. Yosys's `proc` command includes a pass called `proc_rom`. That pass turns a constant `case` table of 8 or more fully defined entries into a ROM: a `$meminit` cell that holds the table and a `$memrd_v2` cell that reads it. The scope guard sees `$mem…` and refuses, although the table is pure combinational logic. So a correct S-box written as a table got `UNKNOWN` with reason `scope_violation`. In a live run a candidate like that, once it passes Icarus, halts the run as `success_gate_unresolved`. The run is censored, not mislabelled, but the label is lost.

Affected so far: `ot_ascon_sbox`'s P1, W2 and W3 validation candidates and the `PRESENT-SBOX` reference (D-96). At risk in collection_b1: `axis_priority_encoder` and `nyuzi_oh_to_idx`, if the model writes them as 16-entry tables.

## 2. The fix

Checker **`formal_equivalence/v3`** = v2 with every Yosys elaboration run as `proc -norom` instead of `proc`. That covers the elaboration of each side alone (which feeds the scope guard), the structural `check` script, and the miter. Nothing else changes.

- **Established:** in Yosys 0.69's source (`passes/proc/proc.cc`, tag `v0.69`), `-norom` only skips `proc_rom`. `proc_mux`, `proc_dlatch`, `proc_dff` and `proc_memwr` still run, so flip-flops, latches and memory writes are still created and the guard still sees them. The scope guard's list of state markers is unchanged.
- **Established (Yosys source, `proc_rmdead.cc`):** a `case` that covers all 2^n values but has no `default` is marked `full_case`, so it does not become a latch (the PRESENT S-box is written this way). A `case` that misses a value and has no `default` still becomes a latch, and is still refused.
- **Still refused, deliberately:** arrays declared as memories (`reg [..] t [..]`) are memories in Yosys whether or not they are written. An `initial`-filled constant array therefore still gives `scope_violation`. That is conservative: we refuse what we cannot yet check soundly. (`rtl_language/v1` also rejects `initial` blocks before any tool runs.)
- **Hypothesis, to be confirmed on the Mac:** with `-norom`, every case-table candidate that v2 refused gets a real verdict (EQUIVALENT or a replay-confirmed COUNTEREXAMPLE), and every earlier verdict stays the same. An offline scan of the 84 saved pilot candidates found only 3 `case` statements, all with fewer than 8 entries, so `proc_rom` never fired on them. The prediction is therefore **84/84 identical** to recheck-d94-r1.

## 3. Versions (old ones unchanged)

| Layer | Old (unchanged) | New (D-97) |
|---|---|---|
| Checker | `formal_equivalence/v1` (default, VerilogEval), `/v2` (D-94) | `/v3`: v2 + `proc -norom` |
| Gate contract | `formal_gate/v1`, `/v2`, `/v3` (checker v2) | `formal_gate/v4` (checker v3; same record fields as v3, a separate id so runs are never pooled silently) |
| Package | v2, v3, v4 | **v5** = v4 byte-for-byte (prompts, references, vectors) except `checker_version` in the gate file and the packager string in two comment headers |
| Recheck | `--target-package v4` (default) | `--target-package v5`, `--compare-to <earlier recheck.json>` |
| Source audit | `tools` → `r1_tools.json` (checker v2) | `tools --checker formal_equivalence/v3` → `r1_tools_checker_v3.json` (the v2 file is never overwritten) |

How the old behaviour is protected:

- The default checker is still v1, and the VerilogEval golden test passes.
- v1 and v2 call `elaborate`/`structural_check` exactly as before: no new argument at all, which a test checks.
- The v1/v2 Yosys scripts are byte-identical to before.
- The `formal_gate/v3` gate settings carry no new key.
- Every existing test passes unmodified.

## 4. Packages built (gitignored; they go to NSCC in the bundle)

- `external_sources/task_packages/v5/`: the 3 pilot tasks, for the recheck.
- `external_sources/task_packages/v5_collection_r1/`: the 10 collection tasks, **including `ot_ascon_sbox`**, for validation.

For all 13 tasks: the prompt is byte-identical to v4, the vectors are identical, and the gate files differ only in `checker_version`. The D-96 description reviews bind to the exact prompt SHA-256, so they still apply to collection_b1. Their `package_version` field says v4; the bytes they reviewed are the same.

## 5. Tests (`verilog_eval_demo/tests/test_checker_v3.py`, 30 tests)

**Offline (18, pass here):**
- version strings and the proc command per checker; the default is still v1;
- the exact Yosys scripts (only the `proc` line differs, and only for v3);
- the arguments each helper receives per checker;
- the state markers are unchanged;
- gate v4 contract, settings, validation, and record fields;
- v5 = v4 except the checker, for all 13 tasks, and the built directories equal a fresh build;
- the v4 directories are untouched;
- recheck target checks and the comparison classifier (a lifted ROM refusal is "expected", anything else, including a lifted latch refusal, is "unexpected");
- the separate v3 source-audit file.

**Real tools (12, Mac):**
- Yosys has `proc -norom`.
- The diagnosis itself: `$mem` cells appear only without `-norom`.
- **Correct tables** (Ascon 32, PRESENT 16, popcount 8, Gray→binary 16): EQUIVALENT under v3, `scope_violation` under v2.
- A full case without a default is not a latch.
- **Incorrect tables:** the changed entry is found as a replay-confirmed counterexample; two swapped entries are caught.
- **Table vs ordinary logic,** in both directions (Gray→binary XOR chain, popcount adder).
- **Genuine state is still refused:** a flip-flop, a latch, an incomplete case (latch), a written memory, an initialised array, and a clocked table.
- Unsupported structure is still refused (gray2bin #4/#6, bitscan #7/#8), and bitscan #10 is still a counterexample.
- `ot_ascon_sbox` P1 EQUIVALENT and W1–W3 confirmed counterexamples under v5, with the recorded v4 refusals reproduced.
- The PRESENT-SBOX source is self-equivalent under v3.
- All 13 v5 packages validate.

## 6. Mac commands

See `docs/collection_b1.md` §7a. Codex should run them before any launch and report every output.

## 7. Open questions

- **Speculative:** should a *read-only, initialised* array also be accepted as a ROM, by recognising `$meminit` + `$memrd_v2` with no write port as combinational? That would be checker v4 and is not needed now, because the language contract forbids `initial`.
- Whether `ot_ascon_sbox` joins a batch is a separate decision (collection_b1 stays at nine tasks).

## 8. Mac evidence (D-98, 2026-10-17; Codex run, user-reported, result files read back here)

Tools: Icarus Verilog 13.0; `Yosys 0.69+post (git sha1 143eb14f…, AppleClang 17)`. This is a post-0.69 Homebrew build, not the 0.69 release tag, so NSCC's own Yosys must still show `-norom` in its preflight. Code: HEAD `e71b107` plus the uncommitted D-93..D-97 changes.

- **Tests:** all 30 `test_checker_v3` tests passed, including the 12 real-tool ones. Full suite: 653 run, 1 scikit-learn skip, **5 failures, all in `test_update_checkout.py`** (root-guard path comparison; fixed in D-98, §9).
- **Recheck recheck-d97-r1** (`results/ace/recheck/recheck-d97-r1/`; files read here):
  - target v5 / `formal_gate/v4` / checker v3, 84 candidates;
  - **comparison with recheck-d94-r1 (sha `002c0392…`, unchanged): 84 compared, 84 identical, 0 differences, 0 unexpected.** The hypothesis in §2 held.
  - Under the current classifier: 70 unchanged, 14 expected, 0 unexpected. This is the same picture as d94-r1 after its D-95 reconciliation.
  - Both original batch inventories were OK before and after.
  - Formal time: 2.3 s in total, at most 0.10 s per candidate.
  - The inventory `recheck-d97-r1.inventory.sha256` (775 files, sha `b3fd2e1e…`) was **not** produced on the Mac. I generated it here afterwards, from the synced files, with the same format as d94-r1's.
- **Package validation, v5:** all 13 `all_checks_passed`. **`ot_ascon_sbox` 4/4:** P1 EQUIVALENT, while W1 (identity), W2 (entries 7/8 swapped; 2 of 32 vectors differ) and W3 are COUNTEREXAMPLE. Under v4 these were 1/4.
- **Source audit, tools under v3** (`r1_tools_checker_v3.json`; `r1_tools.json` unchanged):
  - 16 ok and 2 failed. **PRESENT-SBOX moved to ok**: EQUIVALENT, cells `$eq/$logic_not/$pmux`, no ROM.
  - OC-14 (multiply driven) and CC-ONEHOT (elaboration error) still fail for their own reasons.
  - One new overlap comparison now runs: NYUZI-OH2IDX vs VerilogEval `Prob112_always_case2`. That reference was previously skipped as "stateful" because of its ROM. Result: COUNTEREXAMPLE, so it does not overlap.
- **Lock/bundle:** bundle `bafea8c2…` reproduced (user-reported, matches the file here). Both earlier batches match their inventories (user-reported, consistent with the recheck's own checks).
- **Side note:** `test_source_audit` regenerates `r1_offline.json` deterministically. The rewritten file is byte-identical to a fresh `offline()` build (`46e30e8f…`).

**Decision unchanged:** collection_b1 stays at nine tasks. `ot_ascon_sbox` is now validated under v5 but is **not** added; adding it is a separate batch decision.

## 9. The five `test_update_checkout` failures (D-98)

- **Symptom:** `REFUSED: not the repository root`, before any of the intended checks.
- **Cause (confirmed):** the guard compared `git rev-parse --show-toplevel` with bash's `pwd`.
  - git prints the **physical** path, with symlinks resolved; `pwd` prints the **logical** path the directory was reached by.
  - The tests build their repositories under `tempfile.mkdtemp()`, which on macOS is under `/var/folders/…`, and `/var` is a symlink to `/private/var`.
  - I reproduced the mechanism here with a symlinked directory: `pwd` gave `…/alias/r`, while `pwd -P` and git both gave `…/real/r`.
  - The new regression test fails against the old script with exactly the Mac message, and passes against the fixed one.
  - **To confirm the Mac specifics,** Codex can run in any repository under `$TMPDIR`: `pwd; pwd -P; git rev-parse --show-toplevel` (expect `/var/…` vs `/private/var/…`).
- **Why exactly 5:** the five tests that need to get past the root check failed. `wrong_expected_sha` passed for the wrong reason (any refusal), and `bad_extra_inventory` fails before the `cd`.
- **Fix:** both sides are compared physically (`cd "$TOPLEVEL" && pwd -P` vs `pwd -P`), plus explicit refusals for a directory outside any repository. Still refused: a subdirectory, a symlink to a subdirectory, a directory outside any repository.
- **Tests:** `test_update_checkout.py` now has 12 (was 7). New tests:
  - a checkout reached through a symlink is accepted;
  - the two sides of the comparison are checked directly;
  - a subdirectory is refused;
  - a symlink to a subdirectory is refused;
  - a non-repository is refused.

  Every existing refusal test now also asserts that it was **not** the root guard that refused, and the wrong-SHA test asserts its own message.
- **NSCC:** the same fix also covers a checkout whose path contains a symlink there.
