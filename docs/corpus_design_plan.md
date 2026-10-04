# Training corpus v0 — design plan

**Status: DRAFT for review, 2026-10-04. Nothing in this document is authorized.** No mutation
engine, corpus, trajectory collection or model training exists or may be started on the strength of
this draft. Each stage in §7 needs its own explicit decision.

**Order (D-68):** the stopping-evaluation setup in `docs/stopping_evaluation_setup_plan.md` is built
and frozen first. This corpus is the later, training-data step.

## 1. What v0 is for

The learned stopping model needs recorded repair attempts with a trustworthy label. D-46 fixed where
those come from: known-good RTL, broken on purpose, repaired by the agent, each attempt judged by
formal equivalence. D-62 to D-67 rehearsed that pipeline on four mutants.

**v0 is the first corpus large enough to fit a model on at all.** Its job is to answer one question:
*is there a learnable signal in these trajectories about whether continuing will pay off?* It is not
the final training set, and nothing fitted on it is evaluated against `baseline-v1` until the
evaluation protocol's own gates are met (`docs/learned_stopping_evaluation_protocol.md` §2-§4).

## 2. The constraint that shapes everything: six modules, four projects

The formal verifier is validated only for **small combinational RTL with 2-valued semantics**
(D-49). Of the 20 screened OpenCores modules, **6 are combinational** — the other 14 are sequential
or FSMs and have no judge today (no sequential tool chosen, no audited differential harness).

| Module | Project | Logic lines | Formal gate passed? | Note |
|---|---|---|---|---|
| `mux4to1` (OC-26) | psg16 | 22 | **yes** (D-49) | used to tune the prompt in r1-r3 |
| `gray2bin` (OC-22) | cdc_ufifo | 10 | **yes** (D-49) | used to tune the prompt in r1-r3 |
| `qadd` (OC-13) | fixed_point_math | 45 | no | richest in mutation sites: comparisons, add/subtract, sign logic |
| `bitscan` (OC-02) | priority_encoder | 16 | no | one real expression; few mutation sites |
| `prio_encoder` (OC-01) | priority_encoder | 16 | no | `wor` output and nested `generate`; verifier support unknown |
| `qmult` (OC-14) | fixed_point_math | 25 | no | 31x31 multiply and a reg driven from two `always` blocks; may be out of verifier scope |

So v0 draws on **at most six modules from four projects, and possibly four from three.** That is
small, and no design choice below hides it. It bounds what v0 can show: whether the method works
mechanically and whether a signal exists — not how well a model generalises to unseen designs.

## 3. Mutants: generate, then filter

The pilot's four mutants were written by hand. v0 needs a systematic generator, but the acceptance
rule already exists and is reused unchanged (`mutation_poc.py`, `docs/mutation_pilot_plan.md`): a
mutant is kept only if it compiles **and** the verifier returns a replay-confirmed counterexample.
Equivalent mutants, compile failures and verifier `UNKNOWN`s are rejected with a recorded reason.

**Engine:** for each operator, enumerate every site in the golden source where it applies, apply it
at **one site** per mutant, and pass the result through the acceptance rule. One edit per mutant, so
every bug has a known category and location.

| Category | Example edit |
|---|---|
| `condition_inversion` | `if (!e)` -> `if (e)` |
| `operator_substitution` | `&` <-> `\|`, `^` <-> `\|`, `+` <-> `-`, `==` <-> `!=`, `>` <-> `<` |
| `index_off_by_one` | `[k]` -> `[k+1]`, `>>i` -> `>>(i+1)`, loop bound `<` -> `<=` |
| `case_branch_permutation` | swap the targets of two `case` arms |
| `constant_substitution` | `1'b0` <-> `1'b1`, literal `n` -> `n+1` |
| `operand_swap` | `a - b` -> `b - a`, swap ternary arms |

**How many mutants this yields is not known.** A rough guess is 50-100 accepted, most of them from
`qadd`; that guess is exactly what Stage 1 replaces with a count. To stop one module dominating,
v0 takes **at most 25 accepted mutants per module**, sampled evenly across categories with a fixed
seed, and records every mutant that was generated, accepted or rejected.

## 4. Trajectories: which loop, and how long it runs

**Generator.** Two options:

- **(A) The `baseline-v1` ACE harness with a formal judge plugged in.** This is what the protocol
  specifies (§1.3) and it is what the learned model will later be compared against, so the features
  it produces — action and rung history, no-improvement streak, duplicate status — exist at
  evaluation time too. It needs an adapter: the harness currently assumes a VerilogEval
  prompt/testbench/reference triple and starts by generating from a specification; a corpus task
  starts from a buggy module and has no specification text.
- **(B) Extend the pilot loop** (`formal_repair_poc.py`: one action, "revise"). Much less to build,
  but it has no rungs and no action choice, so a model trained on it would learn from states the
  evaluation harness never produces.

**Recommended: (A).** The adapter must leave the VerilogEval path byte-for-byte unchanged, proven by
the existing suite plus a test that a `baseline-v1` run still produces identical records.

**Run to the cap, not to the baseline's stop rule.** To label a state "continuing would have
worked" we have to see what happens when the agent continues. If collection stopped where
`baseline-v1` stops, no trajectory would ever show a repair found after saturation, and the model
could never learn that one exists. So collection disables the saturation stop and runs every
trajectory to verified-equivalent, action exhaustion, or the existing hard cap of 20.

**Settings.** `qwen2.5-coder:7b`, the `baseline-v1` ladder, thresholds, seeds and temperature (0.0),
generation cap 2,048. **One trajectory per mutant.** At temperature 0 a second trial of the same
mutant is close to a copy of the first (D-34 puts first-candidate agreement at 27/30), so repeats
would inflate the row count without adding independent data.

**Prompt.** The r1-r3 lessons carry over: the interface is stated as a prose port list derived from
the starting mutant, and no reference-derived text enters a prompt (D-66).

## 5. Labels and features

- **Decision point:** every evaluated candidate that is not yet equivalent.
- **Label:** did this trajectory later reach `EQUIVALENT`? (1 or 0.) Trajectories that end in
  verifier `UNKNOWN` are kept and reported as their own bucket, never folded into 0 (protocol §1.4).
- **Features:** the verifier-agnostic set in protocol §1.6 — compile status, formal result,
  counterexample metadata, action/rung history, no-improvement streak, candidate count, duplicate
  status, tokens spent. No mutation category, module identity or anything else the agent could not
  observe at decision time.

## 6. Split

By **project**, never by file or by row (protocol §1.5, D-08). With four projects there is no room
for a fixed dev set, so v0 uses **leave-one-project-out**: fit on three projects, test on the
fourth, four times. Every result is reported per held-out project, not only pooled.

## 7. Stages — each one a separate decision

| Stage | What | Needs | Cost | Gate to the next stage |
|---|---|---|---|---|
| 1 | **Verifier check on the four unvalidated modules**: run the three-control formal gate on `qadd`, `bitscan`, `prio_encoder`, `qmult` | laptop or one NSCC CPU job; no LLM | minutes | a module enters v0 only if it passes the gate |
| 2 | **Mutant census**: build the generate-and-filter engine, run it on the modules that passed | no LLM | hours of build, minutes to run | fewer than ~40 accepted mutants, or fewer than 3 projects -> stop and widen the module set first (§8) |
| 3 | **ACE-on-formal adapter** | build and test; no live run | the largest build in this plan | `baseline-v1` records unchanged; scripted-model end-to-end test passes |
| 4 | **One small live batch**: about 10 mutants across at least 3 modules | NSCC A100 | minutes | records complete; no systematic prompt failure of the D-65 kind |
| 5 | **v0 collection** | NSCC A100 | worst case ~100 mutants x 20 attempts: a few A100-hours, a few hundred SU against the 100,000 SU originally allocated (remaining balance not checked) | — |
| 6 | **First fit**: logistic regression, leave-one-project-out | laptop | — | reported with calibration and per-project results |

## 8. If the census comes back too small

Two ways to widen, neither started:

- **More combinational modules.** A further bounded OpenCores screening round aimed at combinational
  cores. The manifest notes the Arithmetic category alone has roughly 119 projects, of which the
  pilot touched 5.
- **A sequential judge.** Choosing and gating a sequential-equivalence tool would unlock the 14
  screened sequential/FSM modules. This is a new verifier and a much larger step.

## 9. What v0 cannot show

- **Generalisation.** Four projects, small single-file modules, one model.
- **Transfer to the evaluation suites.** Training tasks are *repair a buggy module, judged by
  proof*; evaluation tasks are *write a module from a specification, judged by testbench*. The
  feature set is chosen to be common to both, but whether a model fitted on one predicts well on
  the other is an open empirical question and the largest risk in the whole approach.
- **Correctness against a specification.** The OpenCores files are reference implementations, not
  proven specifications; "equivalent" means "same as this reference".
- **Bug realism.** Single-site synthetic edits are not a sample of real design bugs.
- `mux4to1` and `gray2bin` were used to choose the prompt wording, so results on them are not
  independent of that choice.

## 10. Decisions needed before anything is built

1. **Proceed with Stage 1 and Stage 2?** Both are LLM-free and cheap, and Stage 2's count decides
   whether v0 is viable as scoped.
2. **Generator: (A) ACE harness with a formal judge, or (B) the pilot loop?** Recommended: (A).
3. **For the supervisors:** is a combinational-only v0 on four to six small modules an acceptable
   first corpus, or should widening (§8) come first? And which widening — more combinational
   modules, or a sequential judge?
