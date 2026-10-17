# Checker formal_equivalence/v2, gate formal_gate/v3, package v4 (D-94)

**Status, 2026-10-16: IMPLEMENTED and tested offline (desktop VM, no Icarus or Yosys). The real-tool tests and the re-check of the 84 saved candidates are READY TO RUN ON THE MAC and have NOT been run.** No model calls, collection, NSCC jobs, installs, fitting, commits or pushes. pilot-a-r1 and pilot-a2-r1, their records and labels are unchanged: both inventories (1,133 and 1,206 files) re-hash identically with nothing added.

Words used below: **[IMPLEMENTED]** code and offline tests exist; **[PENDING MAC]** needs the real tools; **[PROPOSED]** awaiting review.

## 1. What changed, and what did not

| Version | What it is | Who gets it |
|---|---|---|
| `formal_equivalence/v1` | the existing verifier | default; byte-identical behaviour and result keys |
| `formal_equivalence/v2` | v1 + structural check + replay budget | only when asked (`checker=CHECKER_V2`) |
| `formal_gate/v1`, `/v2` | unchanged | packages v2, v3 (pilot A, A2) |
| `formal_gate/v3` | `/v2` (language contract `rtl_language/v1`, `$clog2` still banned: O2) + checker v2 | package v4 gate settings `checker_version: formal_equivalence/v2`, `replay_timeout_s: 10` |
| package `v4` (`task_packager/v4`) | v3 prompts and references unchanged; test vectors by `vector_rule/v1`; v3 gate | built locally in `external_sources/task_packages/v4/` (gitignored) |
| `stopping_dataset/v5` | v4 rows, labels and features unchanged + diagnostics + pooling guard | all rebuilds |

Prompts: the three v4 prompts are byte-identical to v3 (so the recorded v3 prompt reviews still describe them). References differ from v3 only in the packager name inside one comment line. Tests: gray2bin (4 input bits) is still exhaustive and unchanged; bitscan and mux4to1 get directed vectors in front of exactly the v3 random vectors.

## 2. Replay budget [IMPLEMENTED; PENDING MAC]

Each counterexample replay (iverilog compile + vvp run, reference and candidate separately) gets its own deadline: `min(overall deadline, now + 10 s)`. Running out of it is UNKNOWN with reason **`replay_timeout`**, and a log is now written for the cut-off step. Running out of the overall 120 s budget stays `wall_timeout`. Both remain UNKNOWN: an Icarus PASS with an unknown formal result still halts the run as `success_gate_unresolved`; an Icarus FAIL continues as an ordinary failure.

**Mac probe evidence for the 10 s choice (user-reported, D-94):** for seed_1 bitscan candidates 7 and 8, the recorded replay testbench timed out at 10 s, and so did "inputs 0 for one step first"; "inputs X for one step first" finished at once with all-X outputs; the pinned sampled test finished. So the candidates' zero-delay loops settle only from an all-X start. This settles the D-93 hypothesis: the replay itself does not terminate with defined inputs; it is not a slow solver.

Probe bug fixed: `replay_timeout_probe.py` now resolves every path before changing directory, so relative `--test/--ref/--out` work (regression test `ProbeRelativePathTest`).

## 3. Structural check [IMPLEMENTED; placement PENDING MAC]

Before any proof, each side (reference and candidate) is read, `proc`essed and run through Yosys **`check` twice: after `proc`, and again after `flatten`**, before any optimisation (the old elaboration's `opt_clean` is what silently turned the pilot candidates' output into constant 0). Warnings are parsed into `multiple_drivers`, `logic_loop`, `undriven` and `other_warnings`, per placement.

- **Decisive:** `multiple_drivers` or `logic_loop` → formal result UNKNOWN, reason **`unsupported_structure`**, gate class `unsupported_structure`. No proof is attempted.
- **Recorded, not decisive:** undriven wires and any other `check` warning.
- **Meaning:** unsupported structure, **not a proven functional error**. The gate treats it like any unknown. Icarus PASS → halt (`success_gate_unresolved`, the existing policy). Icarus FAIL → ordinary failure.
- **Agent feedback (O1):** only the ordinary Icarus feedback. No structural notice is shown, and none was added.
- **Not claimed:** that `check` finds every such structure. Whether it reports candidates 7 and 8 at all, and at which placement, is the open placement question. Two real-tool tests answer it:
  - `test_structural_check_flags_the_pilot_loop_candidates`: strict; fails if `check` does not report them.
  - `test_pilot_loop_candidates_end_unknown_quickly`: passes either way, as long as they end UNKNOWN within 40 s through the structure check or the replay budget.

  The re-check also records a token-level scan of continuous assignments (`pilot_review.structure`) beside the Yosys findings, so any disagreement between the two detectors is visible. That scan is diagnostic only.
- **Safety check:** all three references must be structurally clean and self-equivalent under v2 (`test_references_are_structurally_clean_and_self_equivalent`).

## 4. Test vectors: `vector_rule/v1` [IMPLEMENTED]

One shared rule, fixed before looking at any task:

1. If the whole input space has ≤ 512 vectors: every input, as before. Exhaustive testing is kept for such small tasks only. It is not the collection strategy.
2. Otherwise **directed vectors first**: all-zero; all-one; then, for each input port and each background (every other input all-0, then all-1): zero, all-ones, every one-hot value, every low thermometer `0…01…1` and every high thermometer `1…10…0`. Duplicates are dropped, and more than 4,096 directed vectors are refused.
3. **Then exactly the v3 seeded random vectors** (512, same seed rule), so v4 ⊇ v3 and v4 results can be compared candidate by candidate.

| Task | Input bits | v3 | v4 | Coverage change (computed from the vectors, no simulator) |
|---|---|---|---|---|
| bitscan | 16 | 512 random | 46 directed + 512 | output bits never expected to be 1: v3 bits 0–4 → v4 none; zero input: v3 no → v4 yes |
| mux4to1 | 19 | 512 random | 82 directed + 512 | enabled vectors whose selected data input is 0000 or 1111: 34 → 67 |
| gray2bin | 4 | 16 (every input) | same 16 | unchanged |

The formally rejected candidate 10 passes all 512 v3 vectors and fails the v4 vector `in = 0x0001`. A Python model of that candidate checks this offline; the Mac re-check confirms it with Icarus.

**Limitations:** the rule targets per-port boundary values. It does not target relations between ports, such as equal operands, carry chains or overflow at mixed values, or long-range interactions. Random vectors remain the only source for those, and formal equivalence remains the success gate. Directed vectors make the simulation feedback and the features more informative; they do not replace the proof.

**Checker runtime:** about 46–82 extra vectors per task (+9 % and +16 %). Icarus time per candidate is a fraction of a second on these tasks (A2 recorded 2.4 s of Icarus for 58 candidates); the Mac re-check measures the v4 cost per candidate. The structural check adds two short Yosys runs per formal check (reference and candidate).

## 5. Dataset diagnostics and pooling guard [IMPLEMENTED]

- **Every row gets `diagnostics.phase`:** `after_language_reject` (compatibility), `after_compile_failure`, or `after_evaluated` (functional-repair evidence). Datasets report `phase_counts` by label.
- **Every row gets `diagnostics.duplicate_group`:** rows of one task with identical features share a group id. Datasets list `duplicate_state_groups`, with conflicting labels flagged.
- **Pooling guard:** one build is one collection contract. Runs with different gate contracts are refused unless `allow_contract_pooling="D-…"` names a reviewed decision; the decision is then recorded in the output.
- **The batch report's adapter section** now also prints phase counts, duplicate groups and independent counts (sources, projects, tasks with states, runs with states, runs with negative states).
- **Labels unchanged (tested):**
  - **A2:** rebuilt from the raw batch, every row is identical to the recorded `adapter_dataset.json` apart from the new `diagnostics` field. Phase × label counts: after a language reject 17 positive / 13 negative; after a compile failure 4 / 1; after an evaluated candidate 9 / 5. 3 duplicate groups, 2 with conflicting labels.
  - **A1:** labels, censoring and weights are identical. Its recorded report predates the adapter's v4 language features (null for A1), the only other difference.

## 6. Correction to D-93 (item 7)

D-93 said 10 labels "would flip / be wrong" under simulation-only success. That was wrong framing. The labels are correct under the recorded formal-gated definition. `diagnostic_icarus_pass_later` differs from the label for 10 states. That is a counterfactual under a different success definition. It does not reconstruct a simulation-only policy: such a policy would have stopped at candidate 10, and the later history would not exist. `docs/pilot_batch_a2_results_r1.md` §3, D-93 and `pilot_review.py` (key renamed `icarus_only_diagnostic_differs_from_label`) are corrected.

## 7. The offline re-check of the 84 saved candidates

`verilog_eval_demo/candidate_recheck.py` re-evaluates every saved candidate as the loop would under package v4 / `formal_gate/v3`, without any model:

1. The language scan comes first (no tools). 39 of the 84 are language rejects under v4: all 31 A2 rejects, and 8 A1 candidates (3 × `$clog2`, 5 × `break`), which A1 never checked.
2. The other 45 candidates go through:
   - Icarus on the **recorded** package's test, which must reproduce the recorded verdict;
   - Icarus on the v4 test;
   - `formal_gate/v3` on every compiled candidate;
   - the gate decision.
3. Every difference from the record is classified as `unchanged`, `expected:<reason>` or `unexpected:<what>`.

The output goes to a new directory (`results/ace/recheck/<id>/`, refused if it exists, refused inside a batch). Each original batch's inventory is checked before and after.

**Expected results, if the hypotheses hold:**

| Candidates | Recorded | Expected under v4 / gate v3 |
|---|---|---|
| A1 bitscan, 8 | `continue_fail` / `not_run` / `halt_unresolved` | `language_reject` (expected: contract not in the recorded run) |
| A2 seed_1 bitscan #10, #11 | `formal_reject` (Icarus PASS, counterexample) | Icarus FAIL on `0x0001` → `continue_fail` (expected: directed vectors) |
| A2 seed_1 bitscan #7, #8 | `continue_fail`, UNKNOWN `wall_timeout`, 120 s each | `continue_fail`, UNKNOWN `unsupported_structure` (or `replay_timeout` if `check` misses them), seconds |
| everything else | as recorded | unchanged |

Anything else is listed under "Unexpected" in `recheck.md` and is to be investigated before collection.

**Mac commands (Codex):**

```bash
cd ~/Documents/URECA/verifiable-stopping
python3 -m unittest verilog_eval_demo.tests.test_checker_v2 -v          # 5 real-tool tests run here
python3 -m unittest discover -s verilog_eval_demo/tests -p 'test_*.py'  # full suite
python3 verilog_eval_demo/candidate_recheck.py --recheck-id recheck-d94-r1
# then read results/ace/recheck/recheck-d94-r1/recheck.md
```

## 8. Broader collection plan [PROPOSED]

The aim is **independent tasks and projects, and useful repair outcomes**, not more rows. Do not rerun the nine pilot runs.

**What A1/A2 taught:**

- Independence is the project, not the row. A2's 49 rows are 2 tasks from 2 projects, and every negative comes from one run.
- Easy tasks produce no states. mux4to1 solved at candidate 1 in all six runs.
- Under the language restriction, loop-shaped tasks spend most of their budget on compatibility, not on functional repair: 30 of 49 A2 states follow a language reject.
- The two seeds share their opening candidates at temperature 0, which creates duplicate states.

**Targets for the first collection batch:**

| Target | Value | Why |
|---|---|---|
| Tasks | ≥ 40 combinational tasks | corpus plan gate 2 |
| Projects / sources | ≥ 12 projects, ≥ 2 sources, ≤ 4 tasks per project | the honest sample size is projects |
| Useful outcomes | ≥ 20 tasks with an `after_evaluated` state labelled 1 and ≥ 20 with one labelled 0, from ≥ 6 projects | counts functional-repair evidence, not language or compile states |
| Seeds | 2 per task, same policy | as the corpus plan. Duplicate groups are reported. Seed diversity, such as temperature > 0, would be a policy change; it is an open question, not part of this plan. |
| Contract | package v4, `formal_gate/v3`, `rtl_language/v1` | one contract for collection **and** for evaluating the learned stopper; never pooled with A1/A2 (adapter guard) |

**Readiness gates, in order:**

1. **Mac:** real-tool tests pass; the re-check has no unexpected changes, or each one is explained.
2. **Sourcing (no model):** today only 6 OpenCores combinational modules in 4 projects are eligible (3 packaged). A second source must be audited, per `corpus_design_plan.md` §1. Bounded screening as in the OpenCores pilot: licence, compiles, combinational, 10–150 lines.
3. **Packaging and admission (no model), per task, on package v4:**
   - the reference is self-equivalent and structurally clean;
   - the reference passes the language scan, or the task is flagged;
   - known-wrong mutants are caught by Icarus and Yosys;
   - the reference checker time is ≤ 5 s;
   - the description is reviewed.

   Record the vector coverage and the directed-vector count.
4. **Difficulty spread:** before the full run, inspect the first 10 tasks × 2 seeds as a separate job. If most solve at candidate 1, or most spend the whole budget on language rejects, stop and revise task selection rather than continue. Report each task's language-reject share; do not silently drop loop-shaped tasks.
5. **Full batch** of the remaining tasks.

**Cost:** extrapolated from A2's measured 2,700 tokens and 5 s of model time per candidate, so not a measurement. 80 runs is about 1.3–2.2 M tokens and 40–70 minutes of model time; the worst case, every run at the cap, is about 4.3 M tokens and 2.3 hours. Checker time is now bounded: a pathological replay costs at most 10 s, not 120 s.

## 9. Files

- **Code:**
  - `formal_equivalence.py`: v2 options, `parse_structure_log`, `structural_check`, replay budget, new reason codes.
  - `formal_gate.py`: v3 contract, `contract_for`, `checker_settings`, class `unsupported_structure`, v3 record fields.
  - `ace/schema.py`: v3 field sets.
  - `run_ace_loop.py`: v3 terminal fields; the CLI refuses tasks that disagree on the checker.
  - `task_packager.py`: v4, `vector_rule/v1`.
  - `package_validation.py`: versioned vectors and the actual gate contract.
  - `stopping_dataset.py`: v5 diagnostics and pooling guard.
  - `pilot_batch.py`: report diagnostics.
  - `candidate_recheck.py`: new.
  - `replay_timeout_probe.py`: path fix.
- **Tests:** `tests/test_checker_v2.py` (37 tests: 32 offline + 5 real-tool) and fixtures `tests/fixtures/checker_v2/` (the three real pilot candidates, hashes pinned).
- **Offline suite:** 590 run, 38 skipped (tools), OK. The default-path golden test passes.
