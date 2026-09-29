# Learned-stopping evaluation protocol

**Status: planning document. Nothing in this file has been run.** It defines the
protocol for the eventual reward/value-model comparison; it does not collect a
corpus, train a model, alter the frozen `baseline-v1` policy, or modify benchmark
data. Per the standing rule in `CLAUDE.md`, this is not a GPT handoff file — it
supplements `docs/current_state.md`, it does not replace it.

**Scope note on citations.** Two sources named in the request that produced this
document — the golden-RTL corpus sources ("VerilogDB/OpenCores") and the benchmark
named "ResBench" — are not yet verified against a primary source or present
anywhere else in this repo's `docs/`. Per **D-06** ("No citation enters a document
unverified"), they are treated below as **provisional placeholders**: named, but
**not yet audited for (a) an exact accessible source (repository/dataset URL,
current and reachable), (b) a license permitting reuse in this research, and
(c) harness compatibility** (interface parsing, verifier feedback format — see the
§2.2 pilot and §5 checklist). Every use of either name below carries this same
provisional status; it is not repeated at each mention. Before this protocol
governs an actual run, whoever executes it must complete that three-part audit for
each name and record the result in `docs/decision_log.md` — silently treating a
provisional name as confirmed would itself violate D-06.

---

## 1. Training environment

The training environment is a **new, separate corpus** from the VerilogEval-based
harness that produced `baseline-v1`. It does not reuse VerilogEval, CVDP, or
ResBench problems — those are evaluation-only (§2).

### 1.1 Golden RTL source

Golden (bug-free) RTL modules are sourced from external open code repositories
(provisional: VerilogDB, OpenCores — see the citation note above). Each module
must carry:

- a clear top module and pin-accurate interface (parsed from the module header,
  never inferred from a candidate — same discipline as the existing pipeline's
  interface rule in `CLAUDE.md`: "Parse the interface from `_prompt.txt`, never
  from the candidate code");
- a license permitting reuse in a research corpus;
- provenance (repository name, commit/version, URL) recorded per module, so a
  later leakage or licensing audit is possible.

### 1.2 Synthetic bug injection

No mutation/bug-injection engine exists in this repo today (checked: no
mutation, bug-injection, or fault-injection code under `verilog_eval_demo/` or
`verilog_eval_demo/ace/`). This protocol assumes one will be built as a
prerequisite, not that it exists. It must:

- apply **controlled, categorized mutations** to golden RTL (e.g. off-by-one in a
  width/index, wrong operator, missing reset, flipped condition, dropped case
  branch) — categories chosen so mutation difficulty and type are known labels,
  not inferred after the fact;
- record the mutation category and the golden/mutated diff alongside the module,
  so a later analysis can condition results on bug type;
- avoid mutations that are trivially uncompilable in a way unrelated to the
  intended bug class (a syntax-breaking mutation is a compile-failure test, not a
  functional-bug test, unless that is the deliberately targeted category).

### 1.3 Repair trajectories

Multi-step repair trajectories are produced by the **existing ACE-RTL-style
harness** (`verilog_eval_demo/ace/` + `run_ace_loop.py`), reused unchanged through
`ace/_reuse.py` per **D-12**. No new agent loop is built for this. The harness's
generator, reflector, verifier-call structure, and trajectory schema (**v3**,
`ace/schema.py`) are the same components already covered by the project's test
suite (`verilog_eval_demo/tests/`; see `docs/current_state.md` for the current
passing count) — only the *judging* step (§1.4), the *corpus source* (§1.1–1.2),
and the *feature schema* (§1.6) are new relative to the VerilogEval-based
collection this harness has run so far.

### 1.4 Formal equivalence judging

Candidate repairs are judged against the golden RTL using **formal equivalence
where feasible**, not simulation-based testbench PASS/FAIL. This is a new
capability, and this section's own requirement is that **any formal tool is
chosen, and its exact version recorded in `docs/decision_log.md`, before it
judges anything**. For combinational modules that is **D-48** (Yosys 0.69,
Homebrew, laptop; the exact `yosys -V` string is recorded there and in every
proof-of-concept record). It is a system tool, not a `requirements.txt`
dependency. No tool is chosen yet for sequential modules (e.g. SymbiYosys/`eqy`);
the same record-before-use requirement applies. *(Correction: an earlier
version of this paragraph cited D-06 for tool pinning. D-06 concerns citation
verification, not tools.)*

**Pre-formal outcome is a separate, earlier stage.** Compilation/parser failure
is its own outcome, checked before a candidate ever reaches the formal checker —
a candidate that does not compile never gets a formal call at all, and is
labeled as a compile failure, not as any of the three formal outcomes below. The
three-way contract in this section applies **only** to candidates that reach the
formal checker.

Every formal-judging call, once reached, must resolve to exactly one of three
outcomes, recorded verbatim — **never collapsed to a binary pass/fail**:

| Outcome | Meaning | Must NOT be treated as |
|---|---|---|
| `EQUIVALENT` | prover established candidate ≡ golden RTL over the checked scope | — |
| `COUNTEREXAMPLE` | prover found an input trace on which candidate and golden diverge | the *only* failure mode — see below |
| `UNKNOWN/TIMEOUT` | prover did not resolve (timeout, unsupported construct, capacity limit, non-synthesizable golden RTL) | **silently equal to failure** |

`UNKNOWN/TIMEOUT` must be reported as its own bucket in every result table that
uses formal outcomes (see the terminal-reason-distribution metric, §3). Folding it
into "failed" overstates the model's failure rate on exactly the modules where the
checker itself could not judge; folding it into "passed" is worse.

**There is no automatic simulation fallback.** The existing VerilogEval verifier
(iverilog + vvp, PASS iff `Mismatches: 0` — `CLAUDE.md` and D-13) is built around
VerilogEval's own `_test.sv` testbenches, one per problem. External golden RTL
modules (§1.1) generally arrive with **no compatible provided testbench**, so
that verifier is not portable to them by default — reusing it here would mean
either fabricating a testbench per module (an unaudited, error-prone step this
document does not specify) or silently comparing against nothing.

A simulation fallback is permitted **only** after a **separately implemented and
audited differential simulation harness** exists for the module: one that drives
an identical, logged set of inputs into both the golden and the candidate design
and compares their outputs. "Audited" means the harness itself has been checked
against at least one known-equivalent and one known-divergent pair before it is
trusted to label real candidates — the same discipline as this project's existing
verifier, which is trusted only because its PASS/FAIL definition and toolchain
version are pinned and documented, not assumed correct on arrival. This harness
does not exist yet; building and auditing it is a prerequisite, not part of this
protocol.

**If formal equivalence returns `UNKNOWN/TIMEOUT` and no validated differential
harness exists for that module, the outcome stays `UNKNOWN/TIMEOUT`.** The module
must **not** receive a binary functional label (PASS or FAIL) by default in that
case — an absent fallback is not a license to guess. Every module's row must say
which judge actually produced its label: the formal checker, or a named, audited
differential harness — never "the verifier" unqualified.

### 1.5 Train/dev split

Splitting is **by source repository/project, never by random file**. A random
file-level split risks near-duplicate leakage (two modules from the same project
sharing boilerplate, coding style, or even the same bug pattern intentionally
reused across a codebase) landing on both sides of the split. This extends the
same leakage discipline the project has already committed to at the
problem-instance level: `docs/current_state.md`'s "Exact recommended next step"
calls for a "genuine held-out PROBLEM split, not a trial split — that leaks,"
citing **D-08** (first-divergence time is `f(problem)`, so a trial-level split lets
a model read problem identity off it). Splitting by source repository is the same
principle one level up: a project-level split, not a module-level one, is what
prevents a model from reading project identity off near-duplicate files.

### 1.6 Feature schema

**`extract_features.py`'s `failure_signature()` is not assumed to transfer to
this corpus.** It is parsed entirely from VerilogEval's `Hint:` line grammar
(`CLAUDE.md`); external golden RTL modules have no reason to produce anything in
that format, and this protocol does not assume they do. Treating it as a given
would repeat, inside the training corpus itself, exactly the unverified-transfer
risk `docs/current_state.md`'s unresolved problem #2 already flags for CVDP at
evaluation time.

Instead, a **new, verifier-agnostic structured feature layer** is a prerequisite
for training-corpus collection — not built yet, and not designed further than
this list here. It must be derivable from the harness's existing trajectory
schema (`ace/schema.py`) and the judging stage (§1.4) without depending on any
benchmark-specific text grammar, and must cover at minimum:

- **compile status / error category** — compiles, or a categorized parse/compile
  failure (§1.4's pre-formal stage);
- **formal result** — `EQUIVALENT` / `COUNTEREXAMPLE` / `UNKNOWN-TIMEOUT` (§1.4),
  recorded as the categorical label, not collapsed to a scalar;
- **counterexample metadata, when available** — whatever the formal tool actually
  emits for a `COUNTEREXAMPLE` (e.g. the diverging signal(s) and the input trace
  length), recorded as structured data, not prose, and left absent (not
  fabricated) when the tool doesn't provide it;
- **action / rung history** — which repair actions and rungs the trajectory has
  taken so far, reusing the harness's own `current_rung` / action-log fields;
- **no-improvement streak** — the same structural-improvement counter the
  existing saturation termination policy already tracks (`ace/termination.py`);
- **candidate count** — evaluated candidates so far;
- **duplicate status** — whether the most recent candidate was a duplicate under
  the existing normalized-hash check (`CLAUDE.md`);
- **tokens / budget spent** — cumulative tokens and remaining budget against the
  hard cap.

**`failure_signature()` is demoted to an optional, benchmark-specific feature.**
Where a benchmark's problems do emit something equivalent to VerilogEval's
`Hint:` lines (to be checked per suite by the §2.2 pilot), it may be added as an
extra feature for that suite's evaluation-time use — but it is never a mandatory
cross-dataset dependency, and no metric or model in this protocol may require it
to be present.

---

## 2. Evaluation environment

**VerilogEval, CVDP, and ResBench are evaluation-only.** None of the three is a
final-training source; §1's training corpus is entirely separate, external golden
RTL with synthetic mutations. **D-46** (supervisor direction, 2026-09-29) formally
supersedes the training clause of the original **D-04** ("the reward model trains
on CVDP; the policy is built on the escalation arm"): CVDP moves from a training
source to a third evaluation suite alongside VerilogEval and ResBench.

### 2.1 Exclude the baseline-v1 calibration tasks

The 30 VerilogEval tasks used for `baseline-v1` calibration
(`verilog_eval_demo/subset30.json`, generated by `make_subset.py`, stratified by
design type/difficulty/failure mode — see D-31/D-33) **must be excluded** from the
final learned-model evaluation subset. Those 30 problem IDs already have measured,
published statistics (`docs/calibration_results.md`,
`docs/reliability_audit_results.md`) tied to the frozen baseline; reusing them to
evaluate a learned policy would let a new policy's headline number reflect
familiarity with problems whose difficulty profile is already known and reported,
not genuine held-out performance. The exclusion list is exactly
`subset30.json`'s 30 `problem_id` values, checked programmatically against the
candidate evaluation panel before freezing it (§2.2).

### 2.2 Two-stage panel: proposed pilot, then proposed frozen panel

Neither stage below has been run. Both are **proposed** — a pilot design and a
panel-freezing procedure, not a completed pilot or an already-frozen panel.

1. **Proposed: 5-task-per-suite compatibility pilot.** Before committing to an
   evaluation panel, run 5 tasks from each of VerilogEval (excluding the 30
   above), CVDP, and ResBench through the harness end-to-end (generate → verify →
   reflect → decide), confirming: the harness's interface-extraction step works on
   that suite's problem format, the verifier produces a real PASS/FAIL signal, and
   (per **unresolved problem #2** in `docs/current_state.md`) whether CVDP and
   ResBench emit something the existing `failure_signature()` parser
   (`verilog_eval_demo/extract_features.py`) can use as an optional,
   benchmark-specific feature (§1.6 — it is never required) — or, if not, that
   the gap is characterized rather than discovered later. This is the same
   "check before collecting" discipline `docs/current_state.md` already calls
   for regarding CVDP feature transfer. For ResBench specifically, the pilot is
   also where the §-top provisional-source audit (exact accessible source,
   license, harness compatibility) gets its compatibility evidence.
2. **Proposed: 10-task-per-suite frozen panel, created only after the pilot
   passes.** The panel does not exist until stage 1 above has actually run and
   confirmed compatibility for all three suites; this document specifies its
   composition rule, not a freeze that has happened. Once created, it is an
   **untouched** 10-task-per-suite panel (30 tasks total across the three suites)
   for all subsequent learned-model evaluation. "Untouched" means: not used for
   any hyperparameter tuning, prompt iteration, or feature selection for the
   learned models under comparison — the same role `subset30.json` played for
   calibrating `reset_after_no_improvement`, but this panel must stay reserved for
   final comparison only, never for tuning (subset30.json was explicitly a
   *calibration* set; this panel is explicitly *not*).

### 2.3 Cross-benchmark reporting

Results from VerilogEval, CVDP, and ResBench panels are **always reported
separately**, never pooled into one combined number. This follows **D-45**'s
precedent directly: local-vs-NSCC token counts were "reported on their own... and
are not silently merged," because pooling measurements taken under different
conditions (there: hardware environment; here: benchmark distribution) hides
exactly the distribution-shift signal RQ2 is asking about. A single pooled
cross-benchmark number would erase the thing this protocol exists to measure.

---

## 3. Pre-registered policy metrics

All metrics are computed per policy (`baseline-v1`, logistic regression, GBT — see
§4) per benchmark panel (§2.3), never pooled across benchmarks.

| Metric | Definition | Notes |
|---|---|---|
| **Verified solve rate** | (# problems with a `verifier_pass` terminal outcome) / (# problems attempted) | Existing PASS definition: iverilog + vvp, `Mismatches: 0`. |
| **Total tokens per verified solve** | (sum of tokens across *all* attempts, solved or not, in the panel) / (# verified solves) | **Pooled, not averaged-of-ratios** — same rule as D-43's tokens/solved reporting: divide the sums, don't average each problem's own ratio. |
| **Total tokens per problem** | (sum of tokens for a problem's full trajectory, regardless of outcome) | Reported as a distribution (median + spread), not just a mean — `docs/calibration_results.md` §3 shows a mean can be dominated by one pathological trajectory (Prob149). |
| **Unique verified candidates per problem** | count of distinct (post-normalization-hash) candidates that were actually compiled and simulated, excluding duplicates caught before consuming a candidate slot | Uses the existing normalized-hash duplicate detection (`CLAUDE.md`: strip comments, collapse whitespace) and the existing rule that "a duplicate is never written, compiled, simulated, or reflected on" (`docs/current_state.md`, action exhaustion). This measures real search diversity, not attempt count. |
| **Terminal reason distribution** | histogram over `termination_reason` values (`verifier_pass`, `saturated(...)`, `top_action_exhausted_repeat`, `hard_safety_cap(...)`, `generation_failed`, plus any policy-specific reason a learned stop adds) | Field already exists in the trajectory schema (`ace/coordinator.py`, `ace/schema.py`); this metric is a straight tabulation, no new instrumentation required beyond a policy-specific stop reason if the learned model adds one. |
| **Cross-benchmark results** | §2.3 — reported per suite, never pooled | |
| **Learned value prediction quality** | Brier score + reliability (calibration) analysis, evaluated primarily on held-out synthetic trajectory states with observed continuation outcomes — see §3.1 | New metric; not computed anywhere in this repo today. |
| **Premature-stop rescue audit** | see §3.2 — a separate safety audit on evaluation-panel stops, not the Brier ground truth | New metric; explicitly *not* a ground-truth necessity claim. |

### 3.1 Brier score and calibration

**What the learned value prediction means.** The value model outputs, at a given
trajectory state, a predicted probability `p` that a **fixed, pre-registered
continuation policy**, run for the **remaining budget** from that exact state,
reaches verified PASS. This is a claim about a *specified* continuation
procedure and a *specified* budget, not an unconditional claim about the
problem's eventual solvability — the same discipline §3.2 already applies to the
rescue probe, generalized to the value prediction itself: the target is always
"does *this* continuation policy, given *this much* budget, reach PASS," never an
unqualified counterfactual.

**Primary evidence: held-out synthetic trajectory states.** Brier score and
calibration are evaluated **primarily** on states drawn from the held-out
(problem/repository-split, §1.5) portion of the synthetic training corpus (§1),
using each trajectory's own **observed continuation** as the label `y ∈ {0, 1}`
— since corpus collection runs each trajectory to its own natural termination
(saturation, hard cap, or PASS), every intermediate state already has a real,
already-collected observed outcome for continuing under whatever policy actually
produced that trajectory. This is preferred over probe-based labeling wherever
the corpus provides it directly, because it costs no extra probe runs and reuses
data already collected for training. Where the trajectory's own continuation
does not match the specific continuation policy the value model is being scored
against, that state is excluded from this evidence set, not relabeled or
approximated.

- **Brier score** = mean over evaluated held-out states of `(p − y)²`. Lower is
  better; report alongside the trivial baselines (always-predict-base-rate,
  always-predict-0) so the number is interpretable relative to a floor.
- **Calibration / reliability analysis**: bin predictions into deciles of `p`,
  plot/report observed frequency of `y=1` in each bin against the bin's mean `p`
  (a standard reliability diagram). Report **conditional** calibration on the
  stopped subpopulation specifically (states where the policy under evaluation
  actually chose to stop), not just marginal calibration over all predicted
  states — `docs/research_notes.md` already identifies this distinction
  ("Conditional calibration... not just marginal calibration... aim for
  conditional calibration on the stopped subpopulation") as the one that matters
  for this project's thesis (a PRM/value estimate is backward-looking; Goodhart
  risk lives specifically in the stopped subpopulation, not the marginal
  distribution).

### 3.2 Premature-stop rescue audit — a separate safety audit, not the Brier ground truth

The stopped-only continuation probe (below) is **retained**, but strictly as a
**secondary safety audit** on the evaluation panels (§2, §4) — it is **not** the
(sole or primary) ground-truth source for the Brier score / calibration analysis
in §3.1, which draws primarily on the corpus's own observed continuations. The
probe exists because the evaluation-panel comparison (§4) produces real
trajectories that stop once, under whatever policy is being evaluated, with no
second observed continuation to fall back on — §3.1's held-out-corpus evidence
does not cover those specific stopped instances, so the probe fills that
specific gap, and only that gap.

For every evaluation-panel trajectory that ends in a **terminal non-PASS stop**
(any `termination_reason` other than `verifier_pass`), run a **pre-defined
continuation probe**: resume the trajectory from its stopped state under a fixed,
pre-registered extension policy (e.g. N additional candidates under the top rung,
same seed-derivation scheme) and record whether the probe reaches
`verifier_pass`.

- **Probe parameters must be fixed before the probe is run.** Extension budget,
  temperature/seed policy, and which rung it resumes at are all decided and
  recorded *before* the audit runs, not tuned after seeing how many rescues it
  finds — an untuned probe is what keeps its result an honest, reproducible
  number rather than a knob for a better-looking headline.
- Report the proportion of stopped trajectories the probe rescues, **explicitly
  labeled "rescued under the probe"** — never as "should not have stopped" or any
  phrasing implying ground-truth counterfactual necessity. The probe answers "did
  *this specific* continuation policy, given more budget, reach PASS," not
  "was stopping the wrong decision" — those are different claims, and only the
  first is measured.
- This label discipline is a direct extension of two existing project
  conventions: **D-08** ("first-divergence time is a DIFFICULTY PRIOR, not a
  progress signal" — resist reading a correlational measurement as a causal
  claim) and **D-32** ("External reporting states the calibration question as
  open... [reports a finding] explicitly not as a solve-rate improvement"). The
  rescue audit is exactly this same discipline applied to a new measurement.

---

## 4. Comparison protocol

**`baseline-v1` versus logistic regression, then gradient-boosted trees.** This
model ladder is already the one `docs/build_learned_model_options.py` recommends
("the practical first implementation is gradient-boosted trees over structured
verifier and trajectory features, compared against logistic regression... Use
[logistic regression] as [a] sanity baseline... [GBT as] the first main learned
process-value controller") — this protocol is the evaluation procedure for
exactly that ladder, not a new model choice.

Rules, all direct reuse of **D-43** (already adopted, governs every future method
comparison in this project):

- **All compared methods share:** the same generator, the same reflector, the
  same verifier, the same hard cap, the same task set (the proposed frozen panel
  from §2.2, once it has actually been created), the same seeds, and the same
  prompt setup. Only the stopping/escalation policy differs between arms.
- **k = 3 matched repeats** per arm, using three matched base seeds (not three
  arbitrary seeds chosen independently per arm) — same protocol D-43 defines and
  the same reasoning D-43 gives for why 3 (the measured noise floor from
  D-38/D-42: identical-policy reruns alone produce a solve-count spread and
  discordant-problem count comparable to the largest policy-vs-policy gap
  observed so far).
- **Report:** the pooled result across the k repeats (aggregate solve rate,
  tokens ÷ solves pooled not averaged), the per-repeat variation (solve-count
  spread and which specific problems were unstable, in the shape of the D-38
  table), and per-problem **paired** outcomes between arms — not aggregate counts
  alone.
- **No comparison may claim a win from a single run.** If wall-clock or compute
  forces an interim single-run check, it is reported as exactly that — informal,
  non-decisive — never as a comparison result.

---

## 5. Immediate feasibility audit — 20-module golden RTL pilot

Checklist to run over a small (20-module) sample of the golden RTL source before
committing to full-scale corpus collection. Each module gets one row; the audit's
job is to surface what fraction of the intended source is actually usable, not to
process the full corpus.

- [ ] **Independent compilation** — module compiles standalone (or with a
      documented, bounded dependency set) under the project's iverilog toolchain,
      without modification beyond the existing waveform-stripping fix already
      applied project-wide (`CLAUDE.md`: v13 vs v12 `$dumpfile`/`$dumpvars`
      handling).
- [ ] **Clear top module and interface** — a single, unambiguous top module with a
      parseable port list (parsed from source/header, per §1.1 — never inferred
      from a mutated candidate).
- [ ] **Manageable dependencies** — submodule/include count and depth stay within
      a pre-declared bound (state the bound before auditing, not after seeing the
      numbers); flag anything requiring an external IP block or vendor primitive.
- [ ] **Successful controlled mutation** — the (to-be-built, §1.2) mutation
      engine can apply at least one bug from each intended category to this
      module without producing an unrelated syntax break.
- [ ] **Formal checker result** — the formal equivalence tool (§1.4) returns
      `EQUIVALENT`, `COUNTEREXAMPLE`, or `UNKNOWN/TIMEOUT` on this module within a
      pre-declared time budget; record which outcome, never silently drop
      `UNKNOWN/TIMEOUT` rows from the audit.
- [ ] **Timeouts / unsupported syntax** — record any construct the formal tool
      rejects or hangs on (per §1.4 this labels the module `UNKNOWN/TIMEOUT`; a
      per-module note of *why*, not just *that*, is also recorded, since that
      note is what a later differential-harness audit would need to decide
      whether a fallback is worth building for this construct class).
- [ ] **Mutation category and difficulty** — the applied mutation's category
      (§1.2) and an initial difficulty read (e.g. does a validated differential
      harness for this module, if one has been built and audited per §1.4, catch
      the mutation at all, before formal judging is even attempted) are recorded
      per module.
- [ ] **Useful verifier feedback available** — for this module, does the formal
      checker's `COUNTEREXAMPLE` output carry localizable metadata (§1.6), and/or
      does a validated differential harness (§1.4), if one exists for this
      module, produce more than a bare pass/fail? Neither is assumed present by
      default (§1.4) — the audit records what is actually available, not what a
      VerilogEval-shaped pipeline would normally provide. `failure_signature()`
      is not expected here at all (§1.6: it is a VerilogEval-specific, optional
      feature, not a cross-dataset dependency); this bullet is about the §1.6
      feature layer's coverage, not about that parser.

Report the checklist as a per-module pass/fail table plus an aggregate usable-rate
(e.g. "14/20 modules cleared every box"), and stop before scaling past 20 modules
if the usable rate is low enough that source selection, not corpus size, is the
binding constraint.

---

## Open items this document deliberately leaves unresolved

- The exact identity/provenance of "VerilogDB/OpenCores" and "ResBench" — named but
  **provisional** (citation note, top of document): source URL, license, and
  harness compatibility are all still unaudited and must be resolved and logged
  before execution, per D-06.
- Which formal-equivalence tool is added, and its version/licensing — a build
  prerequisite for §1.4. Combinational modules: decided as D-48 (Yosys 0.69),
  with a proof of concept in progress (`docs/formal_equivalence_preflight.md`).
  Sequential modules: still open.
- The mutation engine's exact category taxonomy — a build prerequisite for §1.2.

None of these block writing this protocol; they block *running* it.
