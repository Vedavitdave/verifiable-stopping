# Learned stopping model — training plan (v1)

**Status: DRAFT for review, 2026-10-05. Planning only. Nothing here is authorized.** No training,
trajectory collection, NSCC job, tool install or change to `baseline-v1` follows from this file.
Each gate in §8 needs its own decision. This file replaces the 2026-10-04 "Training corpus v0"
draft in place (same path, so there is one training plan); what changed is listed in §0.

Tags used throughout: **[BUILT]** exists in the repo and is tested · **[PROPOSED]** a choice
recommended here, not approved · **[OPEN]** needs evidence or a supervisor decision.

**Objective.** After an unsuccessful repair attempt, decide whether continuing is worth the
computation. Success = fewer tokens without abandoning too many runs that the reference
continuation policy would have solved. Version 1 trains a small stopping predictor. The Qwen
generator is not fine-tuned.

## 0. What changed from the v0 draft, and what the evidence actually is

| Topic | v0 draft / older docs said | Evidence now | Consequence |
|---|---|---|---|
| Source | OpenCores only; 6 combinational modules from 4 projects | Supervisor side: do not rely on OpenCores alone; audit OpenRTLSet and DeepCircuitX | §1: multi-source pilot |
| Judge | Yosys formal equivalence only | Formal judge covers 6 of 20 screened modules (D-49); it gives one counterexample, while evaluation gives mismatch counts | §2: checker is re-opened, one feasibility experiment first |
| Task | Repair a mutant, no specification text | Evaluation is "write from a specification". The harness reads a `prompt / test / ref` triple (`run_ace_loop.py:70`) and its own failure signature parses VerilogEval `Hint:` lines (`ace/context.py:81`) | §3: package corpus tasks as triples so the harness runs unchanged |
| Reference runs | Four September runs (D-70) | D-75: September (schema v2) and current (schema v3) runs differ from the first candidate. The four long runs (D-72, D-74) are the reference | Never pooled; D-70's table is historical |
| Run length | Protocol §3.1: "natural termination (saturation, cap or PASS)" | D-73: baseline runs are long runs | Collection runs to the cap, §3 |
| Final panel | Protocol §2.2: 10 tasks per suite | D-68: full benchmark through the frozen setup | §7: recommend 126 as headline; supersedes §2.2 for VerilogEval if approved |
| Feature findings | `feature_extraction.md` | Measured on the legacy 6,313-record corpus (fixed budget of 5, legacy seed regime) | Treated as hypotheses for the current system, not facts about it |

Also stale, not edited here: `current_state.md` "Current objective" and "Exact recommended next
step" predate D-68, and its test count (232) predates D-71's 349; `ace/schema.py`'s docstring
still says v2 and v3 runs "remain policy-comparable" (withdrawn by D-75); `CLAUDE.md` is dated
2026-09-02 and still describes CVDP training and a budget of 5.

**Evidence limits that bound this plan.** The long-run trajectories are on NSCC only
(`results/ace/longrun/` is absent from the laptop checkout), so every long-run number below is
from pasted job reports. No learned model, feature table for the current system, differential
testbench, mutation engine beyond four hand mutants, or sequential formal flow exists.

## 1. Training-task sources

**Plain English.** We need many small hardware designs that we can trust as "the right answer",
from places that do not overlap with the benchmarks we are judged on. No single source is enough,
and none of them hands us ready-made tasks: each gives code, and we must check everything else.

| | OpenCores | OpenRTLSet | DeepCircuitX |
|---|---|---|---|
| Status here | **[BUILT]** 38 screened, 20 usable from 22 projects (`opencores_pilot_manifest.md`) | **[OPEN]** dataset card read 2026-10-05; no row inspected | **[OPEN]** paper summary only; data not inspected |
| Unit | Project; we extract modules | Single module (about 131k rows) | Repository (over 4,000, GitHub) |
| Code | Hand-written RTL | `ioheader`, `verilog_code`, `full_code`. Mix of GitHub Verilog, VHDL/SystemVerilog translations and HLS-generated RTL | Repository, file, module and block level RTL |
| Description | None | `llm_response`, written by DeepSeek-R1-Distill-Llama-70B from the code | GPT-4 / Claude annotations at several levels |
| Dependencies | We resolved by hand | `children_index`, labelled experimental with no correctness guarantee | Whole repository present, so resolvable in principle |
| Tests | Rare, project-specific | None | Some repositories include testbenches; how many is not stated |
| Provenance | Project, revision, URL recorded | `Repo_url`; no commit hash | Repository list; hosting via the authors' site |
| Licence | Per project, checked individually | Card says Apache-2.0 for the dataset; `lic_name` gives each source repository's licence | No licence statement found in the paper |
| Compile status | We compiled each | Not stated | Synthesised with Synopsys tools; success rate not stated |

None of the three states that examples are standalone, correct, deduplicated or free of benchmark
overlap. Treat every one of those as unknown until our own check says otherwise. Figures in the
two right-hand columns need verifying against the primary source before they are cited (D-06).

**Pilot [PROPOSED]: about 24 modules.** 8 from the already-screened OpenCores set (4 combinational,
4 sequential, at least 4 projects) · 10 from OpenRTLSet's GitHub-origin rows, at least 8 distinct
repositories · 6 from DeepCircuitX repositories that ship a testbench. At most 2 modules per
repository. Translated and HLS-generated rows are excluded from version 1 (machine-shaped code,
handshake interfaces). Stop screening when the count is met or after 80 candidates.

**Eligibility, declared before screening** (same discipline as the OpenCores pilot):

1. **Licence** — an explicit licence confirmed at the upstream repository, not only in a dataset
   field; recorded per module. No licence or conflicting licences = rejected.
2. **Provenance** — repository URL plus a commit or revision we pin ourselves, and a SHA-256 of
   every file used.
3. **Dependencies** — compiles standalone under `iverilog -g2012`, or with at most 2 local files
   from the same repository. No vendor primitives, unresolved includes or external IP.
4. **HDL** — Verilog-2001/2005 or the SystemVerilog subset that both Icarus and Yosys read. No
   delays, no behaviour that depends on `initial` values or X.
5. **Interface** — one unambiguous top module; no `inout`; at most one clock and one reset; port
   ranges parseable; parameters at shipped defaults; a declared bound on total input bits.
6. **Size** — 10 to 150 logic lines, so tasks resemble the evaluation problems in scale.
7. **Checker compatibility** — passes the §2 audit: the chosen checker says "same" for the
   reference against itself and "different" for known-different variants.
8. **Description** — passes the leakage audit in §5.

**Keeping the benchmarks out.** VerilogEval, CVDP and ResBench are never training data (D-46).
GitHub is full of HDLBits solutions, so overlap is expected, not hypothetical. Checks, in order
of cost: (a) normalised-source hash (the harness's existing `normalize_code`) against the 156
VerilogEval reference files; (b) interface match (same port directions and widths) to shortlist
pairs; (c) token-similarity on normalised code for shortlisted pairs, exclude at or above 0.8,
read by hand between 0.6 and 0.8; (d) for same-interface combinational pairs, formal equivalence
with the existing verifier, which catches rewrites that text similarity misses; (e) keyword
screen on repository and module names (`hdlbits`, `verilog-eval`, `top_module`, `TopModule`,
course-assignment names). A hit excludes the **whole repository**. **[OPEN]** CVDP and ResBench
reference designs are not on disk, so only (e) can run against them today.

## 2. Checking method

**Plain English.** A checker answers "is this candidate right?". Ours currently uses Yosys to
*prove* a candidate behaves the same as the reference for every possible input. It was chosen
(D-46, D-48) because outside code arrives without tests, a proof needs no test to be written or
trusted, and every counterexample can be replayed in Icarus. Its limits are now binding: it is
validated only for small combinational designs with 2-valued logic, so 14 of the 20 screened
modules have no judge, and it tells the agent one failing input rather than how wrong it is.

| | A. Audited project testbenches | B. Reference-vs-candidate simulation (Icarus / Verilator) | C. Formal equivalence |
|---|---|---|---|
| Correctness evidence | Only what that testbench checks; many are waveform-only | Agreement on the stimulus applied. **Simulation-tested, not proven** | Proof over all inputs where supported; bounded checks on sequential designs are not proofs |
| Repair feedback | Different text per project | Mismatch counts and first mismatch per output, printable in VerilogEval's `Hint:` format | One counterexample |
| Measurable features | Not uniform | Mismatch fraction, first-divergence sample, per-output counts: the same as evaluation | Verdict and counterexample size only |
| Effort | High: audit each testbench | Medium: one testbench generator plus an audit | Built for combinational; a sequential flow is a new tool and a large step |
| Coverage gaps | Few projects have self-checking tests | Clock/reset conventions; state random stimulus never reaches; 4-state (Icarus) versus 2-state (Verilator) differences; false passes | Sequential, X/Z, large arithmetic (timeouts), under-specified inputs |
| Status | Not built | Not built | **[BUILT]** `formal_equivalence.py`, combinational only |

**Changing the tool does not by itself fix the training/evaluation mismatch.** There are two
separate gaps:

- **Feedback gap.** Evaluation prints mismatch counts; the formal checker prints one
  counterexample. The agent would be repaired by different text, and the strongest features would
  be missing in training. Option B can close this, but only if its output really matches the
  evaluation grammar and its numbers are comparable (same sampling convention). That is checked,
  not assumed.
- **Task gap.** Repairing a one-edit synthetic bug in otherwise correct code is not the same job
  as writing a module from a description and fixing your own mistakes. No checker changes this.
  It is addressed by the task format in §3, and what remains is measured as a transfer gap in §7.

**Recommendation [PROPOSED].** B is the loop's checker (what the agent sees, what features come
from); C runs alongside wherever it is supported, as an independent audit of B. Every success is
recorded as one of: *simulation-tested and formally equivalent* · *simulation-tested only (no
formal support)* · *simulation-tested but formally different* (a false pass, counted and
reported). Compilation alone is never success. **[OPEN]** whether a false pass counts as a
positive training label (matches evaluation, which is simulation-only) or is excluded.

**One feasibility experiment before choosing the full-corpus checker** — this is the next task,
§10. No model calls. Build a differential testbench generator, then test it on pairs whose answer
is already known.

## 3. Trajectory collection

**Plain English.** Run the same agent loop we will later evaluate, on the new tasks, and let it
keep going past where the baseline would give up, so we can see which give-ups would have
recovered.

- **Task format [PROPOSED]: specification-start.** Each task is a VerilogEval-shaped triple:
  `_prompt.txt` (description plus exact interface), `_test.sv` (generated differential testbench),
  `_ref.sv` (the reference, renamed `RefModule`). The agent writes the module from the prompt, as
  in evaluation; its own failed attempts are the "bugs".
- **Adapter needed:** a task packager, and one harness change: a `--problems-dir` option in
  `run_ace_loop.py` (`PROB_DIR` is a constant today). Gate: a `baseline-v1` run on VerilogEval
  still produces byte-identical records. The frozen `run_escalation_loop.py` is not touched.
- **Remaining differences from evaluation:** descriptions are machine-written from the code;
  testbenches use random stimulus rather than hand-written cases and carry no semantic hints;
  designs come from a different population.
- **Mutant-start is the fallback, not the default [OPEN — changes D-46's wording].** D-46 says
  golden RTL plus synthetic mutations. Mutants are kept for two jobs: auditing the checker (§2),
  and, only if specification-start yields too few useful runs (§8), as injected first candidates.
  The second needs a larger adapter and a schema decision, and keeps the task gap.
- **Initial prompt:** the harness's existing generation prompt, unchanged. The reference is never
  in any prompt.
- **Repair policy:** the `baseline-v1` ladder exactly (threshold 2, seed scheme v2, generation
  cap 2,048, `qwen2.5-coder:7b`, base temperature 0.0), with the give-up rule off:
  `--termination fixed --termination-n 20 --hard-cap 20`, as in the long reference runs.
- **Decision point [BUILT, D-69]:** after a candidate fails verification and has been reflected
  on. A stop there has already paid for the reflection.
- **Budget:** hard cap of 20 evaluated candidates; remaining budget at candidate *t* is 20 − *t*.
  Verified success stops the run immediately.
- **Seeds [PROPOSED]:** 2 base seeds per task in the first batch, to measure how often the same
  task ends differently. The number for the larger corpus is set from that measurement.
- **Logging:** trajectory schema v3 unchanged, one immutable directory per run (existing output
  is refused, as in `formal_repair_poc.py`), `config.json` written before any call with git
  commit, clean-worktree check, tool versions (Icarus, Yosys, Ollama), model digest, task
  manifest hash. Unsuccessful runs are kept. Recorded as separate outcomes, never merged into
  "failed": tool error · verifier unknown or timeout · invalid model output (interface changed,
  no code extracted) · truncated generation (`done_reason`) · simulation timeout.

Cost estimate, not a measurement: the long runs averaged about 27,000 tokens and 51 s per
problem-run. 40 tasks × 2 seeds is roughly 70 A100-minutes.

## 4. Prediction target and labels

**Target, version 1 [PROPOSED]:** *the probability that the fixed continuation policy reaches
verified success within the remaining budget, given the history observable so far.*
"Fixed continuation policy" = the `baseline-v1` ladder with the give-up rule off. "Verified
success" = the §2 success class in force.

**This predicts continuation success. It is not yet the cost-adjusted value of one more step.**
It says nothing about how many tokens the continuation will cost. Cost prediction is version 2.

**Labels come from the recorded continuation.** For a failed candidate at step *t*, label 1 if
the same run later reaches verified success by step 20, else 0. `stopping_eval.decision_states`
**[BUILT]** already does this, with one needed change: it currently includes the state at the cap.

- **One failed continuation does not prove the task impossible.** A 0 is one draw from a process
  that varies between runs (D-34). In the long runs `Prob028` recovered in 1 of 4. With repeated
  seeds the label for a shared history is the observed fraction, and disagreement between seeds
  is reported as label noise.
- **Genuine policy-budget failure (label 0):** the run reached the cap unsolved, or the policy
  ran out of new actions (`top_action_exhausted_repeat`). The second is flagged and results are
  also reported without it.
- **Missing evidence (no label, excluded from fitting, counted in every table):** tool error or
  crash before the cap; a run that ends unsolved after any later candidate got a verifier
  unknown/timeout, since one of those may have been correct.
- **Invalid or truncated model output** is policy behaviour, not missing evidence: it consumes an
  attempt and the run continues.
- **Forced stops are excluded.** A state with no remaining budget is not a decision.

## 5. Features and splits

Only what the agent can observe at the decision point.

| Group | Features | In training and evaluation? |
|---|---|---|
| Static task / difficulty | Prompt length; port count; input and output bits; has clock; has reset. From try 1: compiled or not, mismatch fraction, first-divergence sample index | Yes for interface features. Try-1 verifier features only if §2's audit shows the generated testbench is comparable |
| Repair history and code change | Candidate index; remaining budget; current and highest rung; action counts; no-improvement streak; compile failures so far; distinct candidates; repeat flag; duplicate generations routed; cumulative tokens; tokens of the last step; truncations; novelty of the latest candidate (minimum edit distance to all earlier ones, `code_delta_probe.py`); size of the last edit | Yes: all come from the harness, independent of the checker |
| Verifier-specific | Current and best mismatch fraction; change since the previous candidate; outputs mismatching out of total; compile-error count | Only under checker B with the evaluation grammar |
| Evaluation-only | VerilogEval's semantic hints (reset type, `next_state`, cycle counts) | No. Hand-written per problem. **Excluded**; Hint parsing is not assumed to transfer |
| Training-only | Formal verdict, counterexample | No. Logged, **never a model input** |

**What earlier analysis says, as hypotheses for the current system.** First-divergence index was
close to a per-problem constant (it varied in 1 of 58 problems), so it is a difficulty prior that
says the same thing at try 5 as at try 1. Verifier output barely moved between tries (diverging
signal set identical in 98% of runs; the change in divergence index did not predict solving,
p = 0.54). The variation was in the code: 43% of successive candidates were exact repeats, and
small edits succeeded more often than large rewrites. So the history group, not the verifier
group, is where a progress signal is expected, and it may turn out that static difficulty carries
most of the result. §7 is built to show which.

**Never model inputs:** reference source; mutation metadata; task, module, project or dataset
identifiers; the description text itself; anything recorded after the decision point.

**Description audit.** A description written from the code can give the implementation away
(internal signal names, constants, line-by-line paraphrase) or under-specify it so the reference
is not the only right answer. Checks: internal identifiers appearing in the description; n-gram
overlap with the module body; code blocks in the text; a manual read of every pilot description
against a three-level rubric. **[OPEN]** use dataset descriptions as they are, or rewrite to one
template.

**Split [PROPOSED].** By source repository or project. A project's modules, and every run, seed
and mutant derived from them, stay on one side. Individual attempts are never split at random.
While there are few projects: leave-one-project-out, reported per held-out project and pooled.
Repositories flagged as related by the §1 similarity check are merged into one group.

**Repeated states.** One run yields up to 19 decision states that share a task and a label, and
two seeds share their opening candidates. They are not independent samples. Each task carries
total weight 1 in fitting, and uncertainty comes from resampling whole projects, not rows. The
honest sample size is the number of projects.

## 6. Model

**Update 2026-10-12:** GBT first (user direction); neural models deferred. Logistic
regression stays an optional transparent check, not a gate. Adapter, arms and the
first-batch plan: `docs/gbt_stopping_scaffold.md`, `docs/first_batch_plan.md`. The
rows below are kept as the earlier draft.

| | 1. Logistic regression | 2. Gradient-boosted trees |
|---|---|---|
| Role | Transparent learned baseline | Only if step 1 clears its gate (§8) |
| Input | About 10 to 15 numeric features from §5 | Same features |
| Output | Probability of continuation success | Same |
| Preprocessing | Scaling fitted on training projects only; log for token and count features; an explicit "undefined" indicator (for example mismatch fraction after a compile failure) | Minimal; missing values handled natively |
| Regularisation | L2, strength chosen by project-grouped cross-validation on Brier score | Shallow trees (depth 3 or less), small learning rate, large minimum leaf, early stopping on a grouped validation fold |
| Calibration | Reliability table on held-out projects; sigmoid recalibration on out-of-fold predictions only if needed | Sigmoid on out-of-fold predictions; isotonic only with enough data |

Trees are not assumed to win: with few projects they can memorise project quirks. Both need
scikit-learn, which is not in `requirements.txt` (an install, needing its own approval).

**Deferred:** neural networks and reinforcement learning, unless the small models show a signal
they cannot capture. **Bootstrapped targets are not used.** Every run goes to success or the cap,
so each decision state has an observed outcome, and with at most 20 steps there is no long horizon
to bridge. They would be reconsidered only if label noise between seeds is high *and* data is too
scarce to average it out, shown on the first batch.

## 7. Evaluation

Two separate questions. A good predictor can still make a poor stopping rule.

**A. Predictor quality** — on held-out projects: Brier score against a constant predictor fitted
on training data, reliability table, results per held-out project. `stopping_eval.score`
**[BUILT]**.

**B. Whole-loop stopping usefulness** — total tokens including unsolved problems; verified
success rate; successes retained and lost against the reference; tokens per verified solve;
recoveries observed after each rule's stops; controller overhead (feature and model time; it uses
no tokens). Parts A to D of the evaluator are **[BUILT]**; the live comparison is not.

**Comparison arms:** frozen harness (stop after 5 non-improving) · fixed caps · stop-on-repeat ·
difficulty-only predictor · static-only, history-only and combined feature sets · hindsight
oracle as the ceiling (stops at the first decision of every run that never solves).

**Matched retention, not tokens-per-solve alone.** Tokens per solve can be improved simply by
abandoning hard problems. Each method's knob is swept and methods are compared on tokens at the
same share of reference solves kept. Development numbers from the four long runs, reference =
run to the cap (80 solves, 3,238,237 tokens):

| Rule | Solves kept | Tokens, share of reference |
|---|---|---|
| cap of 5 candidates | 59 (73.8%) | 29.3% |
| frozen harness | 71 (88.8%) | 43.2% |
| cap of 8 candidates | 74 (92.5%) | 48.4% |
| stop after 6 non-improving | 75 (93.8%) | 49.9% |
| stop after 8 non-improving | 76 (95.0%) | 68.8% |

**Retention target for supervisor approval [PROPOSED]: keep at least 90% of the reference
policy's verified solves**, with 85% and 95% also reported. Reason: the frozen harness itself
keeps about 89% on the development problems, so 90% asks the learned rule to be at least as safe
as today's harness while spending less than the best simple rule at that level.

**Retention is a property of the whole run.** A run is kept only if the rule says "continue" at
*every* decision before its solve, so risk accumulates over repeated checks. The threshold is
chosen from each solved run's lowest prediction before its solve, not from per-state accuracy.

**Threshold selection.** Chosen on development data, then frozen before any final evaluation.
**[OPEN]** which development data: held-out corpus projects (cleanest separation) or the 30
VerilogEval development problems' long runs (closer to the test distribution; uses them for one
number, not for fitting). Recommended: the second, reported next to the first.

**All 156 or the 126? [PROPOSED]** Run all 156 as long runs (the full-benchmark baseline needs
them anyway, D-68, D-73). Report the learned-rule comparison on the **126** not used for
development as the headline, and the 30 separately as development numbers. The 30 shaped the
baseline threshold, the replay rules and possibly the stop threshold, so including them would
flatter any method tuned with them in view. This replaces protocol §2.2's 10-task panel for
VerilogEval, if approved.

**Replay, then live.** Replay on the long runs is exact for a rule that only stops, because
stopping never changes which action comes next. Promising results are then confirmed live with
the existing protocol: three matched repeats per arm (D-43), per-repeat and paired per-problem
results. Three repeats do not by themselves establish significance; the run-to-run noise of the
current system has not been re-measured since D-75.

## 8. Gates

| Gate | Passes when | If it fails |
|---|---|---|
| 1. Checker feasibility | §10 acceptance criteria | Keep formal-only on combinational modules and widen that pool; or accept shared features only |
| 2. Small trajectory batch (about 40 tasks × 2 seeds) | Records complete; no systematic prompt failure; at least 20 tasks with a decision state that later succeed and 20 that do not, across 6 or more projects and 2 or more sources | See "too few successful repairs" |
| 3. First logistic-regression fit | Beats the constant predictor on Brier score in most held-out projects; reliability table not badly off | See "weak history" and "poor transfer" |
| 4. Boosted trees | Only attempted after gate 3. Kept only if better than logistic regression on held-out projects | Keep logistic regression |
| 5. Larger corpus | Combined features beat difficulty-only and the simple-rule frontier in replay on development data at the approved retention | Report the negative result; do not scale |
| 6. Frozen final evaluation | Features, model, threshold and metric code tagged before the 126 are scored | — |

**If there are too few successful repairs after a failure:** change the task mix, not the row
count. Select tasks by first-attempt outcome so that hopeless and trivial tasks do not dominate;
check descriptions for under-specification; only then consider mutant-start tasks.

**If history adds nothing over static difficulty:** say so. The result is then "early triage of
hopeless problems", which `feature_extraction.md` already named as a reportable outcome. Next
steps are better code-change features or the version-2 cost target, not a bigger model.

**If predictions do not transfer across projects:** compare feature distributions between
projects and between corpus and VerilogEval; drop features that shift; prefer features relative
to the run's own history; add projects rather than rows per project. If the gap remains, report
it as the transfer result.

## 9. Pipeline

```mermaid
flowchart TD
    S["Sources: OpenCores, OpenRTLSet, DeepCircuitX"] --> E["Eligibility and benchmark-overlap screen"]
    E --> P["Task packager: prompt + differential testbench + reference"]
    P --> A{"Checker audit on known-same and known-different pairs"}
    A -->|pass| H["ACE harness, baseline-v1 actions, give-up off, cap 20"]
    H --> R["Immutable run directories with provenance"]
    P -.-> F["Formal equivalence where supported: audit of each success"]
    F -.-> R
    R --> L["Decision states, labels, features"]
    L --> X["Split by project"]
    X --> M["Logistic regression, then boosted trees"]
    M --> Q["A. Predictor quality on held-out projects"]
    Q --> T["Threshold chosen on development data, then frozen"]
    V["VerilogEval long runs: 30 development, 126 final. Never training data"] --> T
    T --> B["B. Replay on the 126"]
    B --> K["Live confirmation, three matched repeats"]
```

## 10. Next implementation task

**Checker feasibility experiment: a differential testbench generator, audited on known pairs.**
Laptop only, no model calls, no new tools, no NSCC.

Build `verilog_eval_demo/diff_testbench.py`: from a reference module, emit a testbench in
VerilogEval's structure (stimulus generator, `RefModule`, `TopModule`, final `Hint:` and
`Mismatches: N in M samples` lines). Run it on modules already on disk under
`external_sources/opencores_pilot/`.

Acceptance criteria:

1. **Agreement with known answers.** On the 12 existing formal controls (`mux4to1`, `gray2bin`:
   identical, rewritten, different) and the 4 accepted mutants, the testbench reports 0
   mismatches exactly where the formal verdict is `EQUIVALENT` and more than 0 where it is
   `COUNTEREXAMPLE`. Any disagreement is listed, not averaged away.
2. **Sequential coverage.** For 4 sequential modules from 3 or more projects: reference against
   itself gives 0 mismatches; 2 hand-written wrong variants per module are each detected.
3. **Grammar.** The existing `extract_features.py` parses every output with `hint_unparsed = 0`,
   and `compile_and_simulate` returns PASS and FAIL correctly, with no change to either file.
4. **Automation rate reported.** For how many of the 20 screened modules a testbench was
   generated without hand editing, and the reason for each failure.
5. **Determinism and cost.** Same stimulus seed gives identical output twice; seconds per check
   recorded.
6. **Nothing frozen is touched.** Existing test suite still passes; new unit tests cover the
   generator.

The result decides gate 1 and is written up before anything else is built.

## 11. Decisions

| # | Proposed decision | Evidence required | Still unresolved |
|---|---|---|---|
| 1 | Multi-source pilot of about 24 modules | Eligibility table per module; overlap screen results | DeepCircuitX licence terms; OpenRTLSet row quality; CVDP/ResBench references for overlap checks |
| 2 | Simulation checker for the loop, formal as audit | §10 experiment | Whether a simulation pass that is formally different counts as success; any sequential formal flow |
| 3 | Specification-start tasks through the unchanged harness | Byte-identical `baseline-v1` records with `--problems-dir`; description audit | Supervisor view, since D-46 names mutations; dataset descriptions or a rewritten template |
| 4 | Collect to the cap of 20, 2 seeds per task at first | Label disagreement between seeds on the first batch | Seeds per task for the larger corpus |
| 5 | Target = continuation success within remaining budget | — | When to add the cost target |
| 6 | Shared features only; split by project; task-level weights | Feature-shift report, corpus against VerilogEval | Whether try-1 verifier features are comparable across testbench styles |
| 7 | Logistic regression, then boosted trees | Gates 3 and 4 | scikit-learn install |
| 8 | Retention target 90% of reference solves | Supervisor approval | The number itself |
| 9 | Threshold from the 30 development problems' long runs | Supervisor approval | Whether this use is acceptable under D-46 |
| 10 | Headline on the 126; all 156 run and the 30 shown separately | Supervisor approval | Supersedes protocol §2.2 for VerilogEval |
| 11 | Long-run trajectories copied off NSCC, read-only | Hash-checked copy | Needed before any feature can be computed for the reference runs |

## 12. What this plan cannot show

- Generalisation beyond one generator model and small single-clock designs.
- Correctness against a specification: "success" means agreement with a reference, by simulation
  or by proof, and the reference is not a proven specification.
- That a corpus-trained predictor transfers to VerilogEval. That is the main risk and is measured
  in §7, not assumed away.
