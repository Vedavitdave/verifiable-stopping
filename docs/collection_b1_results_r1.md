# collection-b1-r1: results, diagnosis and the next batch (D-100)

**Status, 2026-10-19:** reviewed offline on the desktop VM. The batch is hashed and unchanged, and every original record and label is preserved. No model calls, collection, jobs, installs, fitting, policy changes, staging, commits or pushes.

## 1. The batch, as recorded

| Item | Value |
|---|---|
| Job | `25869811.pbs101` on NSCC, 2026-10-19 01:03:57–01:09:33 (5 min 36 s; seed 0: 290 s) |
| Code | `e5f0da665377…` (= reviewed `collection-b1-launch`; tracked checkout clean) |
| Model | qwen2.5-coder:7b, digest `dae161e2…`, temperature 0 |
| Tools | Icarus 13.0; Yosys `0.69+ (git 9f09efcdb-dirty, conda-forge)` — a post-0.69 build, as on the Mac (`0.69+post`) |
| Inventory | `results/ace/collection_b1/diagnostics/collection-b1-r1/batch_inventory.sha256`: 2,623 files, sha256 `64d309e1517ff70a…`. Made on the VM after the download; there was no NSCC-side inventory to compare against. |
| Outcome | 7 solved, 1 cap (`oc13_qadd`), 1 unresolved (`cvw_prioritythermometer`); 52 candidates, 154,009 tokens, model 275 s, Icarus 5.7 s, Yosys 4.5 s |

**Adapter (`stopping_dataset/v5`):**
- 44 decision states. 29 are labelled: 10 positive (axis_priority_encoder 5, cv32_ff_one 5) and 19 negative (all from oc13_qadd).
- 15 are censored: all of prioritythermometer's, with reason `success_gate_unresolved`.
- 5 tasks were solved by their first candidate and produced no states.

## 2. prioritythermometer #15: a checking limitation, kept censored

- **What happened:**
  - Candidate #15 passed Icarus on all 256 input values, in the testbench's one fixed order. **Correction (D-102):** this establishes only that the observed outputs matched the reference for that tested setup. It does not show that the design has no internal state; V1 in §6a contains a latch and passes the same test.
  - Yosys stopped while reading it: `2nd expression of procedural for-loop is not constant` (line 25).
  - The run halted as `success_gate_unresolved`, exactly as the formal_gate/v4 contract says. **It stays censored; nothing is relabelled.**
  - My Python reading of #15's *intended* behaviour agrees with the reference on all 256 inputs. That is a reading of the code, not a proof about the netlist.
- **Why (established):** Yosys turns a procedural `for` loop into straight-line logic while it reads the design. That needs a loop limit known before any input arrives. #15's second loop runs `for (i = 0; i < lowest_1_bit_pos; …)`, with a limit computed from the input, so Yosys cannot unroll it. Icarus simulates the loop step by step and has no such need.
- **How common (measured):** `loop_bounds.py` scanned all 136 saved candidates (A1 26, A2 58, b1 52).
  - Data-dependent loop limits: **6 candidates, all in this one run** (#8–#11, #14, #15). Only #15 compiled.
  - The `i = 8` "exit the loop" idiom (loop variable assigned in the body): 6 candidates, 5 of them in this run.
- **Hypothesis (not tested):** the run's earlier `break` attempts were language-rejected (#7, #8, #12, #14 carried `break`). The model then switched to `i = 8` exits and data-dependent limits. The `break` ban may be steering the model into a pattern the checker cannot read.
- **Still unknown:** whether Yosys accepts the `i = 8` idiom, and whether rewritten versions prove equivalent. `loop_limit_probe.py` answers both on the Mac (§6).

**Options. None is adopted; each changes something that needs a decision.**

| Option | What it does | Cost / risk |
|---|---|---|
| A. Keep censoring (current) | Nothing changes; such runs give no labels | Loses some runs (1 of 9 here). Honest and simple |
| B. Notice and continue (new gate contract) | On "Icarus pass, Yosys could not read it" the agent gets a factual notice and continues instead of halting | Changes halt behaviour, so it must be a new contract and cannot pool silently with b1. States after a probably-correct candidate need their own censoring rule |
| C. Language rule (rtl_language/v2) | A positively identified data-dependent loop limit becomes a language reject with a notice | A new prohibition. Its precision must be measured first; the scanner is a diagnostic, not yet a validated rule. It could push the model into yet another workaround, as `break` may have done |
| D. Separate evidence class for small inputs | For tasks with ≤ 16 input bits, record "exhaustive Icarus pass, formal unavailable" as its own outcome, never as success. An alternative label rule could be tested as a sensitivity analysis | Exhaustive simulation does not rule out hidden state in general, though a check that runs the vectors in two orders would help. The success rule is unchanged |
| E. A different elaborator | e.g. a SystemVerilog frontend plugin | Requires an install; whether it handles data-dependent limits is unknown (speculative) |

**Recommendation:** keep A for collection_b1 and for the next batch, so the next batch can pool with this one under the same contract. Run the probe, count these loops in the next batch with the scanner, and decide between B, C and D only after that.

## 3. qadd: much of the difficulty is a description problem

- **Description against reference (re-read):** the text matches the reference on every case.
- **But one sentence has unclear scope:**

  > "If the sign bits differ, the magnitude of c is the larger magnitude minus the smaller one. **If the two magnitudes are equal, c is 0 with sign bit 0.**"

  The second sentence is meant only for differing signs, but it does not say so. It also comes right after a paragraph about the same-sign case.
- **Evidence:** I read each compiled candidate by hand (Claude, not a tool; `review_d100.json`):
  - **9 of the 14 compiled candidates apply "equal magnitudes → 0" whatever the signs** (#4, 5, 8, 10, 11, 15, 16, 17, 18);
  - 4 of Yosys's counterexamples are exactly same-sign, equal-magnitude inputs (#5, 16, 17, 18).
- **The other mistakes are ordinary:**
  - a 32-bit magnitude concatenated into a 32-bit output (#9, 17, 18);
  - wires assigned twice (6 candidates), which Yosys reports as multiple drivers, so `unsupported_structure`;
  - an unordered difference or an invented sign rule (#3, 12–14);
  - 6 compile failures.
- **What this means:**
  - **The labels stay correct.** Against its prompt and reference every candidate failed, and the run reached the cap.
  - **qadd's 19 negative states come from one run that probably misread one sentence.** They are strongly correlated: effectively one piece of negative evidence, and not a clean measure of "hard task".
  - The earlier AI review (D-96) checked that a model written from the text agrees with the reference. It did not check whether the text invites a different reading. That is a gap in the review method.
- **Proposed clarification (not applied; it would be a new prompt with its own review):**

  > "If the sign bits differ and the two magnitudes are equal, c is 0 with sign bit 0. Equal magnitudes with the same sign are added like any others."

**The two successful repairs:** both are ordinary model errors on clear descriptions.
- **axis_priority_encoder:** wrong `output_unencoded` construction for 5 candidates, fixed at #6.
- **cv32_ff_one:** a loop that kept the *highest* set bit instead of the lowest (#2), plus two `break` rejects, fixed at #6.

## 4. The next batch (proposal)

**Principles:**
1. **Same contract as b1:** package v5, formal_gate/v4, rtl_language/v1, the same policy, cap and model. The data then stays one collection contract (readiness R1).
2. **New tasks, not repeats.** At temperature 0 a repeat mostly reproduces the same candidates: the 5 instant solves would solve again, and the others would give duplicate states. This is a mechanical argument, not a selection on difficulty.
3. **Choose tasks by rules declared in advance from the spec and source alone:** new function families, new projects, several outputs or explicit edge-case rules, 4–64 input bits. Never by evaluation-set results.
4. **A description ambiguity check before launch:** for each rule in the text, ask whether a reasonable reader could apply it outside its intended case (the qadd lesson).

**Pool (from source audit r1):**

| Tier | Tasks | Work needed | New project? |
|---|---|---|---|
| A, ready or nearly | `ot_ascon_sbox` (validated v5), `PRESENT-SBOX`, `CVW-BINENC`, `CVW-PRIOH` | spec, review and Mac validation (except Ascon) | no |
| B, parameter-configured | `CVW-LZC`, `NYUZI-IDX2OH`, `ZIP-ISCACHE`, `CC-B2G` | packager support for a declared non-default parameter | zipcpu, common_cells |
| C, dependency-blocked | `CC-ECC` (SECDED encode), `CC-LZC`, `OT-LEADONE`, `CC-HEAVISIDE` | packager support for include and package files | common_cells |

**Proposed collection_b2:** 10–12 tasks from tiers A to C, one run each at seed 0, about 0.2–0.4 M tokens and 15–30 min on one A100.

**Optional, recorded separately:** one `oc13_qadd` run with the clarified sentence. It is a diagnostic of the ambiguity hypothesis, not pooled with b1 unless decided; one run at temperature 0 is an anecdote.

**In parallel: source audit r2**, aimed at families the pool lacks (it is mostly encoders): arithmetic with flags or saturation, comparators and min/max, shifters and rotators, CRC and parity, BCD and seven-segment.

## 5. What a first exploratory GBT fit still needs

`fit_readiness.py` on b1 gives **not ready** in both scopes. Failing checks (thresholds were fixed in D-95, before any fit):

| Check | Needed | b1 has |
|---|---|---|
| R2 projects with labelled states | ≥ 6 | 3 |
| R3 positive states | ≥ 10 runs, ≥ 4 projects | 2 runs, 2 projects |
| R3 negative states | ≥ 10 runs, ≥ 4 projects | 1 run, 1 project |
| R4 held-out projects with both labels | ≥ 3 | 0 |
| R6 project weight share (after_evaluated scope) | ≤ 0.34 | 0.46 |

**What that means in runs:** at b1's rates (2 of 9 runs give positives, 1 of 9 negatives), 10 runs of each needs roughly **40–90 more runs**. Better task choice could lower that. A project counts toward R4 only if it has both a solved-after-repair run and a failed run, so several tasks per project are needed. **One more batch will not be enough.** Each batch should still be read before the next is chosen.

## 6. Mac check for Codex (no model calls)

```bash
python3 -m unittest -v verilog_eval_demo.tests.test_collection_b1_review     # 11 tests, incl. the real-tool probe
python3 verilog_eval_demo/loop_limit_probe.py --out results/ace/collection_b1/diagnostics/collection-b1-r1/loop_probe
```

**What the probe reports:**
- V0 (#15 unchanged): tool_error, as recorded.
- V1: constant limit with a guard.
- V2: V1 plus a default value for `lowest_1_bit_pos`.
- V3: V2 without the `i = 8` idiom; this one is expected EQUIVALENT.

V1 and V2 show whether the `i = 8` idiom and the unassigned path matter.

## 6a. Mac probe results (D-101; Codex, 2026-10-19; `loop_probe/probe.json` read back here)

All 11 `test_collection_b1_review` tests passed on the Mac (Icarus 13.0, Yosys `0.69+post` 143eb14). All four variants pass Icarus on all 256 inputs; only V3 is proved.

| Variant | Change from #15 | Icarus (256 inputs) | Formal (checker v3) | What it shows |
|---|---|---|---|---|
| V0 | none (the recorded candidate) | pass | UNKNOWN `tool_error`: "2nd expression of procedural for-loop is not constant" | reproduces the NSCC record |
| V1 | 2nd loop: constant limit 8 with `if (i < pos)` | pass | UNKNOWN `scope_violation`: cells `$dlatch`, `$adlatch` | `lowest_1_bit_pos` is not assigned when `a == 0`, so Yosys builds a latch for it |
| V2 | V1 + `lowest_1_bit_pos = 0;` first | pass | UNKNOWN `replay_mismatch`: Yosys proposed a = `11111111`, gate y = `01111111`; Icarus did not reproduce it | **Yosys and Icarus read the `i = 8` exit differently** |
| V3 | V2 without the `i = 8` exit (scan 7 down to 0) | pass | **EQUIVALENT** | with the three problems removed, the design proves |

**Plain reading.** Correction (D-102): "pass Icarus on all 256 inputs" means the observed outputs matched in this testbench, applying the inputs in one fixed order. It is not evidence that a variant has no internal state; V1 has one.

- **#15 hides three separate checker problems,** not one: a data-dependent loop limit, a variable that becomes a latch, and the `i = 8` exit idiom.
- **The idiom is read two ways.** Icarus treats `i = 8` as leaving the loop. Yosys unrolls the loop and evaluates every iteration, so the last assignment wins, which gives the *highest* set bit for a = `11111111`.
- **The safety net worked.** The replay check refused to call V2 a counterexample, because Icarus could not reproduce it. Without replay, V2 would have been a false proven failure.
- **Consequences for the options in §2:**
  - Option D (exhaustive simulation as separate evidence) would have passed all four variants, including V1, which contains a latch. That is a concrete reason to keep it a separate class, never success.
  - Option C (a language rule) would have to cover the `i = 8` idiom as well as the loop limit.

The original run and its labels are unchanged; this is diagnostic evidence only.

## 7. Files (all new; the batch itself untouched)

- **Results, diagnostics:**
  - `results/ace/collection_b1/diagnostics/collection-b1-r1/batch_inventory.sha256`
  - `results/ace/collection_b1/diagnostics/collection-b1-r1/review_d100.json` (loop scan, qadd reading, readiness)
- **Code:** `verilog_eval_demo/loop_bounds.py`, `verilog_eval_demo/loop_limit_probe.py`
- **Tests:** `verilog_eval_demo/tests/test_collection_b1_review.py` and its fixture `tests/fixtures/collection_b1/b1_seed0_pritherm_iter015.v` (the hash equals the recorded `candidate_hash`)
