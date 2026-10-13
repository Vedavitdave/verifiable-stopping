# Trajectory collection plan: pipeline-validation batch, then GBT dataset

> **SUPERSEDED for the combinational pilot, 2026-10-12.** Yosys is now the final success gate and an Icarus pass alone does not end a run; implemented as described in `docs/formal_gate_proposal.md` §11. This document describes the earlier simulation-success contract (D-79), still supported by the adapter as `success_definition = simulation`.

**Status, 2026-10-12 (revised for the simulation-success contract): PLAN ONLY. Not
authorized; nothing collected.** Adapter and contract: `docs/gbt_stopping_scaffold.md`.

There are two separate batches:

- **Batch A, pipeline validation:** a few tasks run end to end to prove the records,
  checkers and adapter work. It is not for fitting.
- **Batch B, the GBT dataset:** large enough to compare feature arms on held-out
  projects. It needs sources and checker coverage that do not exist yet.

## 1. Checker settings (both batches)

**Success and feedback.** Each task has one pinned, sampled testbench built by
`diff_sim`:

- reference renamed `RefModule`, candidate `TopModule`;
- outputs compared with `!==`;
- VerilogEval-style `Hint:` and `Mismatches:` lines.

The harness's PASS (0 mismatches) is success and ends the run.

**Reproducible sampling:**

| Setting | Value |
|---|---|
| Vectors | `min(512, 2^input_bits)`. If the input space is that small, every vector, in order; otherwise 512 uniform random vectors |
| Test seed | fixed **per task**, the first 8 hex digits of SHA-256(task_id) as an integer, recorded in the manifest. Every run and every agent seed of a task sees the same test, so "success" means one thing per task |
| Pinning | vector-set SHA-256 and the generated `_test.sv` SHA-256 in the manifest; vectors written into the testbench, not read from a file |
| Change control | a testbench change makes a new task version; runs on different versions are never pooled |

**Why 512.** In the audit, 16 random vectors caught every bug, including one exposed by
only 23% of inputs. Bugs exposed by a far smaller share can still slip through. That is
what the formal audit measures, on supported designs only.

**Formal audit.** `formal_equivalence.check_equivalence`, unchanged:

- Yosys 0.69 laptop build, solver 60 s, wall 120 s, shipped parameters;
- run **after** each run on every compiled candidate, into `formal.jsonl`;
- out-of-scope designs are recorded as `NOT_SUPPORTED`;
- it never ends a run, never feeds the agent, and never changes a label.

## 2. Per-module checker gate (every module, before any run)

| Step | Pass condition |
|---|---|
| 1. Reference builds | compiles alone under Icarus 13; Yosys reads it, if a formal audit is wanted |
| 2. Harness self-check | the pinned test, reference against itself: 0 mismatches, no X/Z |
| 3. Sensitivity | at least 3 hand-written wrong variants from different categories, each shown different **independently of the pinned test** (formal counterexample where supported; else exhaustive simulation if 20 input bits or fewer; else a hand witness). The pinned test must flag every one. A miss means raising the vector count or adding directed vectors, re-pinning, and re-running the gate |
| 4. Formal qualification | only for modules flagged `formal_available_at_evaluation`: the three-control gate (identical, rewrite, negative) passes. Otherwise formal is `NOT_SUPPORTED` for that module |
| 5. Cost | one simulation check under 5 s on the laptop |
| 6. Record | a gate file per module: hashes, variant results, timings, tool versions |

## 3. Batch A: pipeline validation

| Module | Project | Input bits | Exhaustive possible | Formal audit | In checker audit | Note |
|---|---|---|---|---|---|---|
| `mux4to1` | psg16 | 19 | yes | yes, combinational | yes | used to tune the repair prompt; its audit fixtures and mutants are not reused |
| `gray2bin` | cdc_ufifo | 4 | yes (16 vectors = the whole space) | yes | yes | likely solved at the first try, giving no decision states |
| `bitscan` | priority_encoder | 16 | yes | yes, after gate step 4 | **no** | first checking here |
| `qadd` | fixed_point_math | 64 | no; 512 sampled | yes, after gate step 4 (32-bit adder) | **no** | sign-magnitude, no negative zero: the description must say so |

**Excluded:**
- `prio_encoder`, because on several active inputs it ORs their indices, which is hard
  to describe unambiguously.
- `qmult`, whose overflow flag is driven from two `always` blocks.

**Mismatch with the checker audit.** The audit validated two modules and single-edit
bugs only. `bitscan` and `qadd` get their first checks at gate step 3.

**Size:**
- 4 tasks from 4 projects × base seeds 0, 1, 2, giving 12 problem-runs.
- At temperature 0, seeds share early candidates until the first reset-and-resample,
  so they are not independent.

**Policy and model:**
- `baseline-v1` ladder (threshold 2), give-up off: `--termination fixed --termination-n
  20 --hard-cap 20`.
- `qwen2.5-coder:7b`, base temperature 0, `num_predict` 2048, Ollama 0.33.1, schema v3.

**Cost (estimate):**
- about 0.3M tokens and 10-15 A100 minutes;
- simulation and formal checks a few minutes in total.

**What Batch A must show:**
- every run has config, trajectory, candidates and formal records joined by hash;
- the adapter builds rows, censors only for the reasons it states, and reports
  disagreements;
- costs are recorded.

**After Batch A:**
- Any `simulation_false_pass` is investigated before Batch B: it means the 512-vector
  test missed a bug.
- **No model fit.**

## 4. Batch B: the GBT dataset

**Requirement** (gate in `corpus_design_plan.md` §8):
- at least 20 tasks that recover after a failure and 20 that do not;
- across 6 or more projects and 2 or more sources;
- counted in distinct tasks, not seeds.

**Rough size.** On the VerilogEval development long runs:
- 30% of problem-runs passed at the first candidate;
- about half of the rest recovered later.

If external tasks behave similarly, that means **about 60-80 tasks**. This is an
assumption to replace with Batch A's rates.

**Sources this needs, none ready:**
- Only 6 combinational modules exist in the screened OpenCores set, and 4 are in
  Batch A.
- More needs one or more of:
  - a further combinational OpenCores round;
  - an OpenRTLSet audit (licence, standalone modules, overlap screen);
  - DeepCircuitX licence resolution;
  - **sequential support in `diff_sim`** (clock, reset, cycle-by-cycle comparison) with
    its own gate. 14 of the 20 screened OpenCores modules are sequential, and Yosys
    would not audit them.

**Cost (estimate):** 60-80 tasks × 3 seeds × about 27,000 tokens, which is 5-6.5M
tokens and 2.5-3.5 A100 hours.

## 5. Readiness gates

| Gate | Batch A | Batch B |
|---|---|---|
| G1 per-module checker gate (§2) | 4 modules | every module |
| G2 task packager: `_prompt.txt` / `_test.sv` / `_ref.sv`, pinned settings from §1, nothing left unparsed by `extract_features` | yes | yes |
| G3 `--problems-dir` in `run_ace_loop.py`; scripted VerilogEval records byte-identical; full suite passes | yes | yes |
| G4 task descriptions audited for leakage and ambiguity | yes | yes |
| G5 post-hoc formal runner writing `formal.jsonl` | yes | yes |
| G6 scripted dry run through the adapter | yes | yes |
| G7 sequential `diff_sim` support and its gate | no | if sequential modules are used |
| G8 new sources audited (licence, provenance, overlap with evaluation suites) | no | yes |
| G9 authorization | one NSCC job | separate decision |

## 6. Still open

1. **Task format.** Specification-start (write the module from a description, as in
   evaluation) or mutant-start (repair an injected bug, the wording of D-46). Not
   decided; the supervisors' view is needed.
2. **Coverage limits:**
   - **Uniform random vectors miss rare-input bugs.** The formal audit measures this
     only on supported, combinational designs; on sequential designs a false pass would
     go unmeasured.
   - **Feedback differs from evaluation.** Sampled `diff_sim` tests differ from
     VerilogEval's hand-written testbenches, which carry semantic hints.
   - **Small modules only.**
   - **One generator model.**
