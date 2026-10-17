# Pilot batch A2, run `pilot-a2-r1`: results and review (D-93)

**Status, 2026-10-16:** job `25840839.pbs101` ran commit `2d89ee8` (`pilot-a2-launch`) on NSCC, 17:07–17:16 SGT, exit 0, preflight passed (language probe re-run, 12/12 verdicts as frozen). Evidence copied to the Mac and reviewed **read-only**. This is **pipeline evidence for 3 small tasks × 3 seeds**, not GBT performance and not a stopping result. No model calls, collection, fitting, NSCC jobs, installs, commits or pushes were made for this review.

Status words in this document: **[MEASURED]** read from the recorded artifacts; **[DIAGNOSED]** established from artifacts by a bounded check; **[HYPOTHESIS]** consistent with the artifacts but not yet tested; **[PROPOSED]** awaiting review; production code is unchanged.

## 1. Evidence preserved

| Item | Value |
|---|---|
| Raw batch | `results/ace/pilot_batch_a2/pilot-a2-r1/` (80 MB) and `results/ace/pilot_batch_a2/_logs/pilot-a2-r1/` |
| Inventory | `results/ace/pilot_batch_a2/diagnostics/pilot-a2-r1/batch_inventory.sha256`: 1,206 files, sha256 of the inventory file `c01ab3a2…` |
| Check | `verilog_eval_demo/pilot_review.py` re-hashes all 1,206 files before and after its analysis: unchanged, nothing added or missing. The review writes only to `diagnostics/pilot-a2-r1/review.json`. |
| Write protection | Not available: the connected folder ignores permission changes, so the inventory is the protection. Re-run `pilot_review.py` (or `sha256sum -c`) after any step that touches the folder. It has already caught one stray file: an empty `.wtest` created during a permission test was flagged as added, moved out to `URECA/_to_delete/`, and the inventory then matched again. |
| Git | The whole `results/ace/pilot_batch_a2/` tree is untracked; nothing staged. |

## 2. What happened [MEASURED]

| Run | Status | Candidates | Language rejects | Compile failures | Evaluated | Formal rejects | Tokens |
|---|---|---|---|---|---|---|---|
| seed_0 bitscan | solved at 12 | 12 | 9 | 2 | 1 | 0 | 28,654 |
| seed_1 bitscan | **cap (20)** | 20 | 14 | 1 | 5 | 2 | 57,434 |
| seed_2 bitscan | solved at 12 | 12 | 8 | 2 | 2 | 0 | 37,856 |
| gray2bin × 3 | solved at 3, 4, 4 | 11 | 0 | 0 | 11 | 0 | 30,990 |
| mux4to1 × 3 | solved at 1 | 3 | 0 | 0 | 3 | 0 | 1,516 |
| **Total** | 8 solved, 1 cap, **0 unresolved** | **58** | **31** | **5** | **22** | **2** | **156,450** |

Wall time: seed processes 89 s, 367 s, 88 s. Model 294.7 s; Icarus 2.4 s; Yosys/formal 242.6 s, of which **240.2 s were the two replay timeouts** (§4). Every other formal check took 0.05–0.35 s (median 0.12 s).

**Compared with pilot-a-r1** (same tasks, same seeds, `formal_gate/v1`, package v2): bitscan went from 3/3 unresolved halts to 2 solved + 1 cap. The restriction removed the `break` halts as intended. gray2bin went from 1/3 to 3/3 solved; that difference is **not** attributable to A2 (the prompts differ by the restriction paragraph, so generations differ). With 3 seeds per task it is anecdote.

## 3. The two formal rejections: the gate did its job [MEASURED]

seed_1 bitscan candidates 10 and 11 passed all 512 sampled Icarus vectors. Yosys found the counterexample `in = 0000000000000001` (gold `…0001`, candidate `…0000`), and Icarus replay confirmed it. The bug: `msb_pos = 0` means both "bit 0 is set" and "input is zero", so the candidate outputs 0 for every input whose highest set bit is 0. The live `formal-reject-notice/v1` was exercised for the first time.

**Why sampled simulation missed it (coverage) [MEASURED]:** the 512 pinned bitscan vectors are uniform random 16-bit values. Their highest set bit is position 15 in 267 vectors, 14 in 123, … and **positions 0–4 never, input zero never**. Output bits 0–4 are never expected to be 1 in the sampled test. The Python re-implementation used for this count agrees with all 6 gold outputs Yosys recorded in the batch.

**What followed:** after the two formal rejects the run produced 9 more candidates, **all language rejects** (`$clog2`, `while`, `break`, `return`), until the cap. The one-line fix (test `in[0]`) was never found.

**A counterfactual, not a label error [MEASURED counterfactual; corrected in D-94]:** the recorded labels follow the formal-gated success definition, and they are correct under it. If one instead asks "did Icarus accept any later candidate in this recorded run?" (the adapter's `diagnostic_icarus_pass_later`), the answer differs from the label for 10 of the 49 states (seed_1 bitscan states 1–10), because candidates 10 and 11 passed Icarus. That is a different success definition applied to this history, not a set of wrong labels. It also does not reconstruct a simulation-only policy: under such a policy the run would have stopped as "solved" at candidate 10, so the later history (the formal-reject notice, candidates 11–20) would never have happened, and the states would not be the same states.

## 4. The two replay timeouts (seed_1 bitscan candidates 7 and 8) [DIAGNOSED, with one HYPOTHESIS]

**Recorded outcome:** `UNKNOWN/TIMEOUT`, reason `wall_timeout`, "vvp exceeded the wall-clock budget", 120.1 s each. Both candidates had already **failed** Icarus (512/512 mismatches), so the gate decision was `continue_fail`: no halt, no label effect. The verdicts stay UNKNOWN; nothing was relabelled.

**What the artifacts establish:**

1. **The time went to replaying the candidate, not to SAT.** The recorded `formal.log` shows Yosys's whole proof script took **0.01 s** and found a counterexample (`in = 0000000000000101`). The reference replay compiled and ran (its log is present). The candidate replay compiled (`replay_candidate_iverilog.log`, exit 0), but `replay_candidate_vvp.log` was **never written**: the 120 s wall budget, which covers elaboration, proof and replay together (`formal_equivalence.check_equivalence`), ran out inside the candidate's `vvp` run. So "solver difficulty" is ruled out for these two.
2. **The candidates have self-referential, multiply driven outputs.** Each has `assign out = 16'b0;` plus sixteen `assign out[i] = cond ? 1'b1 : out[i];`. `out` is a net (a port with no `reg`), so Icarus accepts the 17 drivers and resolves them; each bit also reads itself, a combinational loop. (`pilot_review.structure()` flags both; neither formal-reject candidate is flagged.)
3. **Yosys and Icarus simulate different circuits here.** Yosys elaborated both candidates to **zero cells with `out` tied to constant 0**, silently (no warning in `candidate_elab.log`). Icarus, in the sampled test, produced **X on every output for all 512 vectors** (`x_cand_samples=512`). So Yosys's counterexample is about "constant 0", a circuit Icarus does not simulate. Even if replay had finished, it could not have reproduced Yosys's output and would have ended `replay_mismatch`: **UNKNOWN is the correct class either way.** The timeout only made it expensive.
4. **Why the sampled simulation finished but the directed replay did not:** the two testbenches start the circuit differently. The sampled testbench leaves the inputs X for one time unit (`#1` before the first vector) and only then applies vectors; every bit of the loop settles to X and stays there. The replay testbench assigns the counterexample input at time 0, in the same instant the continuous assignments start, and reads the output at `#1`. The replay never reached `#1`.
   - **[HYPOTHESIS]:** with that initialisation the 0-driver, the feedback drivers and the resolved net keep re-triggering one another in zero time, so simulated time never advances. This fits every artifact, but it has not been reproduced. A non-settling zero-delay loop is a simulator-scheduling property of this candidate, not a property of the correct design.

**Bounded local check (not run here; ready for the Mac):** this environment has neither Icarus nor Yosys, and installs are not authorised. `verilog_eval_demo/replay_timeout_probe.py` re-runs only the candidate replay, with a 10 s limit per variant, in four ways: as recorded; inputs X for `#1` first (as the sampled test does); inputs 0 for `#1` first; and the pinned 512-vector test as a control. It writes outside the batch. Expected if the hypothesis holds: as-recorded times out; both settle-first variants finish with X outputs; the control finishes.

```bash
for i in 007 008; do
python3 verilog_eval_demo/replay_timeout_probe.py \
  results/ace/pilot_batch_a2/pilot-a2-r1/seed_1/oc02_bitscan/candidates/iter_$i.v \
  --test external_sources/task_packages/v3/oc02_bitscan_test.sv \
  --ref external_sources/task_packages/v3/oc02_bitscan_ref.sv \
  --out results/ace/pilot_batch_a2/diagnostics/pilot-a2-r1/replay_probe/iter_$i --timeout 10
done
```

**Other compile failures:** the 5 non-language compile failures (all bitscan) are all about how `out` is driven: a procedural assignment to a continuously assigned `out`, a redeclared `out`, a procedural assignment to a wire, and "Variable 'out' cannot have multiple drivers" (×2). The multiple-driver error appears when `out` is a variable; when it is a net, the same pattern compiles, which is how candidates 7 and 8 got through.

## 5. The 31 language rejections [MEASURED]

| | |
|---|---|
| Records / distinct candidates | 31 / 27. The first two bitscan candidates are identical in all three seeds (temperature 0, shared opening), so 4 records are copies. |
| Constructs (candidates containing) | `break` 15, `while` 7, `$clog2` 5, `return` 2, `$countones` 1, `$countz` 1, `initial` 1 (32 violations in total) |
| Tasks affected | bitscan only. gray2bin and mux4to1: 0. |
| Budget share | 75%, 70% and 67% of the bitscan runs' candidates; 31 of 44 bitscan candidates overall |
| After a language reject, the next candidate was | another language reject 23, an ordinary compile failure 4, a permitted candidate that compiled 3 (of 30 transitions) |
| Same construct again | 5 of the 23 reject→reject transitions repeat a construct; mostly the model **swaps one prohibited idiom for another** (`$clog2 → while → break → $countones …`) |
| Sequences | seed_0: `L L L L L C L L L C L E✓`; seed_1: `L L L L C L E E E E(fr) E(fr) L L L L L L L L L`; seed_2: `L L L L C C L L L L E E✓` (L language reject, C compile failure, E evaluated, ✓ solved, fr formal reject) |

**Did the feedback lead to permitted code?** Eventually yes in all three runs (first permitted, compiling candidate at 12, 7 and 11), but slowly: the notice changes *which* prohibited idiom is used far more often than it removes them. In seed_1 the model went **back** to prohibited idioms after the formal-reject notice, and spent its last 9 candidates there.

**Compatibility learning vs functional repair.** Two different things are being learned in these runs:

- **Compatibility learning:** getting past the pilot's language restriction. All 31 language rejects and most compile failures. In seed_0 bitscan the first permitted, compiling candidate was already correct, so that run contains **no functional repair at all**.
- **Functional repair:** improving a design that compiles and is checked. 22 evaluated candidates, 14 of them failing. Runs that solved after at least one functional failure: **4** (gray2bin × 3, seed_2 bitscan with one failure). One run (seed_1 bitscan) failed functionally 5 times and did not recover.

In the adapter rows (§6): 30 of 49 states come right after a language reject, 5 after a compile failure, and **14 after an evaluated candidate**: 8 gray2bin (all label 1) and 6 bitscan (5 label 0, 1 label 1). Only those 14 states carry simulation and formal features about functional progress.

## 6. Labels, censoring, weights and features [MEASURED]

| | Rows | Independent units |
|---|---|---|
| Labelled states | 49 (30 positive, 19 negative), 0 censored | 1 source (OpenCores), **2 projects** (`priority_encoder`, `cdc_ufifo`), **2 tasks** with rows |
| Runs | 9 in batch; 6 with rows | mux4to1's 3 runs solved at candidate 1 and contribute **no states** |
| Negative labels | 19 | **all from one run** (seed_1 bitscan); 1 task, 1 project |
| Positive labels | 30 | 5 runs, 2 tasks |

- **Label correctness:** labels follow `icarus_and_formal` success. Every positive state is followed by an accepted (Icarus PASS and Yosys EQUIVALENT) candidate in the same run, and every negative state by the cap with no acceptance. Language-reject states are labelled by the run's later outcome, as designed; they are never treated as functional failures. The two UNKNOWN formal results are on Icarus-failing candidates, so no label depends on them.
- **Censoring:** none. The unresolved path did not occur, so its handling is still only tested with scripts.
- **Weights:** each task totals weight 1, spread evenly over its rows. Within bitscan the cap run carries 0.46 of the task's weight because it has the most rows (19 of 41); within gray2bin the runs carry 0.25/0.375/0.375.
- **Duplicates:** 44 distinct feature vectors among 49 rows. Bitscan states 1 and 2 are identical in all three seeds but labelled 1, 0, 1 (two conflicting groups); gray2bin state 1 is identical in two seeds. Seeds are not independent samples, as the corpus plan already says.
- **Feature availability:** the simulation and formal features are null whenever the last candidate was not evaluated: 35 of 49 rows for `formal_unknown_last`, `formal_cex_output_bit_fraction` and `sim_outputs_mismatching_fraction`, and 37 for `sim_mismatch_fraction`. `formal_unknown_last = 1` appears twice (the replay timeouts). Every feature uses only information available at the time of the state; none uses the future.
- **What this dataset can and cannot support:** it validates the adapter end to end on live records. It cannot support any fit or any claim about stopping: 2 tasks, 2 projects, one negative run.

## 7. Proposed fixes [PROPOSED; production unchanged]

| # | Fix | Why (evidence) | Changes behaviour? |
|---|---|---|---|
| F1 | **Separate replay budget**: give each replay `vvp` run its own short limit (e.g. 10 s), still inside the overall wall budget, and record `replay_timeout` as its own reason. | 240 of 243 s of checker time went to two replays; the proof itself took 0.01 s. | Yes: checker contract (`formal_gate/v3` or a `formal_equivalence` version bump). Verdict classes unchanged (still UNKNOWN). |
| F2 | **Structural pre-check**: after `proc`, run Yosys `check` and record multiple drivers / logic loops. If found: formal result UNKNOWN with reason `structural_multiply_driven` or `structural_logic_loop`, no replay. Whether the agent gets a factual notice is a separate decision (open question O1). | Yosys silently turned the candidates into constant 0, a circuit Icarus does not simulate; any counterexample on such a netlist is about the wrong circuit. | Yes, as above. |
| F3 | **Package v4 vector coverage**: exhaustive vectors whenever the inputs are ≤ 16 bits (bitscan 65,536 via a loop, not a 65,536-line table); otherwise random **plus** directed corners (all-zero, all-one, each one-hot input, each highest-bit position) for priority-style tasks. Prompts unchanged. | bitscan's 512 random vectors never set output bits 0–4 and never test zero; both formal rejects were exactly this gap. | Yes: package version, lock, bundle. Runtime of a 65,536-vector Icarus run to be measured on the Mac (expected around a second, not measured). |
| F4 | **Report and adapter additions** (no label change): per run, tokens and candidates spent on language rejects; distinct candidates; a `phase` column (after language reject / after compile failure / after evaluated) so that compatibility and functional states can be analysed separately; duplicate-state groups flagged. | §5–6. | Report/adapter versions only; labels unchanged. |
| F5 | **One contract per dataset and per evaluation.** Training trajectories collected under `rtl_language/v1` must be evaluated under the same contract (same prompt paragraph, same gate), or the evaluation reports the contract mismatch as a separate condition. Never pool runs from different contracts. | The restriction changes difficulty task by task (bitscan only) and adds a feature (`language_reject_*`) absent in unrestricted runs. | Policy decision; the adapter already refuses mixed contracts within a run. |

## 8. Broader external-task collection [PROPOSED]

**The bottleneck is tasks, not runs.** The formal gate covers combinational designs only. The OpenCores manifest has **6 combinational modules from 4 projects** (`prio_encoder`, `bitscan`, `qadd`, `qmult`, `gray2bin`, `mux4to1`). The corpus plan's gate 2 needs at least 20 tasks with a state that later succeeds and 20 that do not, across 6 or more projects and 2 or more sources. Repeating the same three tasks cannot reach that.

**Stages and readiness gates:**

| Stage | Work | Gate to pass before the next stage | Cost |
|---|---|---|---|
| S0 | Review F1–F5; implement F1–F4 with tests; golden test byte-identical | Suite green on the Mac with real tools | Engineering only |
| S1 | **Offline checker re-check (no model):** re-run the new gate and v4 tests on all **84 recorded candidates** (58 from A2, 26 from A1) | Every recorded verdict identical except: candidates 7/8 end UNKNOWN in about 10 s (or structurally); candidates 10/11 now **fail Icarus** under v4 vectors; no new disagreements | About 5–10 minutes on the Mac |
| S2 | **Task sourcing and packaging (no model):** 40 combinational tasks from at least 2 sources and 10 projects (OpenCores combinational modules plus a second source, per `corpus_design_plan.md` §1); each package passes self-equivalence, mutation controls (a known-wrong mutant must be caught by Icarus **and** Yosys), the coverage report and the language probe on its own reference (a reference that itself violates the restriction is excluded or flagged) | ≥ 40 packaged tasks, ≥ 10 projects, ≥ 2 sources; per-task checker time ≤ 5 s for the reference; descriptions reviewed | Mostly human/AI review time; checker minutes only |
| S3 | **First collection batch:** 40 tasks × 2 seeds = 80 runs, cap 20, same model and policy | Corpus gate 2: ≥ 20 tasks with a later-success state and ≥ 20 with a later-failure state, ≥ 6 projects | See below |

**Cost estimate for S3 (from A2's measured rates; an extrapolation, not a measurement):** A2 averaged 2,700 tokens and 5.1 s of model time per candidate, and 6.4 candidates per run. 80 runs × 6–10 candidates ≈ 480–800 candidates ≈ **1.3–2.2 M tokens and 40–70 minutes of model time**, plus checkers (seconds per task once F1 bounds replay at 10 s). Worst case (every run reaches the cap): 1,600 candidates ≈ 4.3 M tokens, about 2.3 hours. One A100 job with walltime 4 h covers it, or two jobs of 40 runs. The corpus plan's earlier estimate (about 70 A100-minutes) is consistent.

**Specific risks for collection:**

- **Coverage:** apply F3's coverage report to every new task; refuse a package whose vectors leave an output bit never exercised, unless it is exhaustive or formally justified.
- **The restriction's effect on difficulty:** report each task's language-reject share. Tasks whose natural idiom is a loop with early exit (scans, searches, counters) will be harder under `rtl_language/v1`; the A2 bitscan runs spent around 70% of their budget on it. Do not drop such tasks silently (that biases the dataset toward easy idioms); keep them, label the phase, and analyse functional states separately.
- **Checker cost:** wide arithmetic (`qmult`, 32-bit multiply) may push SAT toward its 60 s limit; S2 measures every reference before admission.
- **Training/evaluation consistency:** F5. The evaluation panel (VerilogEval etc.) runs without the restriction today; either it adopts the same contract and gate for the learned-stopping comparison, or the learned model is trained without language features and the mismatch is reported.

## 9. Recommendation

**Do not repeat the nine A2 runs.** They did their job: the language gate and the formal-reject path both worked live, nothing halted unresolved, and the adapter produced labelled states. Repeating them would give the same three tasks and mostly the same opening candidates.

**Another *model* validation is not needed before collection; a no-model checker validation is.** Proceed in this order:

1. Run the replay probe on the Mac (§4) to settle the one open hypothesis (minutes, no model).
2. Review F1–F5. Answer O1 and O2 below.
3. Implement F1–F4, then the **offline re-check of all 84 recorded candidates (S1)**. This is the validation the fixes need: it exercises exactly the cases A2 exposed, with no model calls.
4. Source and package the 40-task set (S2). The first live step after that is the 80-run collection batch (S3). The first 10 tasks of S3 could be submitted as a separate job and inspected before the rest, which costs nothing extra.

**Open questions for you (O):**

- **O1:** after a structural finding (F2), should the agent see a factual notice ("out has 17 drivers and reads itself"), or only the ordinary Icarus result? A notice is feedback the restriction did not promise; the Icarus result already says the outputs are X.
- **O2:** keep `rtl_language/v1` for collection (consistency with A2) or relax `$clog2` for constant expressions (5 of 31 rejects) via a new probe and contract version? Relaxing changes the contract, so it would start a new dataset.

## 10. Files added by this review

- `verilog_eval_demo/pilot_review.py`: read-only batch review; writes `diagnostics/<batch>/review.json`; checks the inventory before and after.
- `verilog_eval_demo/replay_timeout_probe.py`: bounded Mac probe for replay timeouts (needs Icarus; not run here).
- `verilog_eval_demo/tests/test_pilot_review.py`: 15 tests (structure report, language/repair split, inventory, coverage, the probe's testbench builder, and the recorded A2 numbers).
- `results/ace/pilot_batch_a2/diagnostics/pilot-a2-r1/{batch_inventory.sha256, review.json}`.

**Tests (desktop VM, no tools):** full suite 553 run, 33 skipped, OK (538 before plus the 15 new); the default-path golden test passes.
