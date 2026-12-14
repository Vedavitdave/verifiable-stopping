# Decision log

**Durable research and engineering decisions, with the reasoning that produced them.**
Append-only: entries are superseded, never deleted, so a later reader can see why a
choice was made and what evidence would overturn it. Current status lives in
`docs/current_state.md`.

Format: **D-nn — decision** · date · *why* · *what would change it*

---

## Scope and contribution

**D-01 — The reward model is the contribution.** 2026-09
A reward model, trained on repair-loop trajectories, that selects among structurally
distinct repair strategies *and* issues the stop decision, optimised for tokens per
solved problem. Published repair techniques are the action space; we are not inventing
repair operators.
*Why:* the unclaimed cell is the conjunction of three individually-precedented axes —
learned selection × heterogeneous repair actions × cost-per-solved.
*Overturned by:* someone publishing that conjunction first.

**D-02 — ACE-RTL is the nearest competitor, not HDLFORGE.** 2026-09-06
arXiv:2602.10218, code at NVlabs/ACE-RTL. Its Coordinator is **prompted**
(Claude4-Sonnet); ours will be **trained**. That is the differentiator to defend.
*Why:* ACE-RTL has the exact orchestration layer Anupam described. HDLFORGE remains
the nearest *learned* work but escalates between models on a 5-feature linear score.
*Note:* ACE-RTL reports relative token usage, so "cost-per-solved is absent from the
RTL literature" must be softened, not claimed flatly.

**D-03 — Anupam's second model is a COST model, not a "coarse model".** 2026-09-03
Earlier notes mis-recorded it. Settled; not an open question.

**D-04 — The reward model trains on CVDP; the policy is built on the escalation arm.**
2026-09-06. Settled by the supervisor.

**D-05 — Harness before reward model.** 2026-09-06
No value model, AgentPRM baseline or large experiment until the harness is signed off.
*Why:* a clean, literature-backed harness is the phase deliverable; optimising results
first would bake in an unexamined controller.

## Evidence handling

**D-06 — No citation enters a document unverified.** 2026-09-02
A Gemini Deep Research review supplied real papers with fabricated arXiv IDs — one ID
reused across four papers. Every ID is checked against arXiv/publisher records.
*Consequence:* Claude Code's review is the primary document; Gemini contributed the
router framing, the SynthFix/HyDRA precedents and the ablation set.

**D-07 — Report first-divergence time in SAMPLE INDEX, never picoseconds.** 2026-09-02
Testbench length is a per-problem constant spanning 97 ps to 1,000,000 ps, but the
sampling period is a near-universal 5 ps. In samples the effect is monotone and
stronger: 2.9% / 14.4% / 28.2% eventual solve (z = −7.41).

**D-08 — First-divergence time is a DIFFICULTY PRIOR, not a progress signal.**
2026-09-02. It varies across arms and seeds in 1 of 58 problems, so it is `f(problem)`.
*Consequence:* a held-out **problem** split is mandatory — under a random trial split
the model reads problem identity straight off this feature.

**D-09 — The "saves 53% of compute" figure does not reproduce.** 2026-09-03
Token accounting gives 35.4%. The "loses 0 solved" half replicates exactly on the
corpus it was measured on but does **not** generalise (6/14/18 solves lost per arm on
the escalation corpus). Must be corrected before it reaches a report.

**D-10 — Rejected: failure-location stability as a feature.** 2026-09-02
HDLFORGE's headline feature measured null (6.0% vs 5.8%) because the diverging signal
set is identical across trials in 830 of 845 runs — it has no variance to predict with.
*Value:* explaining *why* a competitor's key feature fails is stronger than a bare null.

**D-11 — Rejected: the divergence-delta feature.** 2026-09-03
A forward move in divergence index does not predict solve (p = 0.54). Tested before
anything was built on it.

## Harness architecture

**D-12 — Freeze the legacy ladder; build a new control layer over the same components.**
2026-09-06. `run_escalation_loop.py` is untouched and tagged `legacy-fixed-ladder` at
`498671c`.
*Why:* it produced the committed 6,313-record corpus; refactoring it in place would
mean those published numbers came from code that no longer exists in that form.
*Not a parallel pipeline:* generation, verification, reflection, normalisation and
telemetry are imported unchanged through one file, `ace/_reuse.py`.

**D-13 — Improvement is STRUCTURAL, never one mixed scalar.** 2026-09-06
`PASS > compiled functional result > compile failure`; mismatch **fractions** compared
only when both denominators are present, non-zero and equal; two compile failures and
any timeout are INCOMPARABLE; **EQUAL and INCOMPARABLE both count as no measurable
improvement**.
*Why:* "3 compile errors" and "3 mismatches" are not points on one axis, and raw counts
are meaningless across different testbench totals. An unknown must never be recorded as
progress.

**D-14 — Termination is configurable; saturation is the default.** 2026-09-06
`saturation` (N=5 consecutive non-improving) / `fixed`(5, legacy only) /
`stop_on_repeat` / `learned` (reserved). Stop-on-PASS and a hard safety cap apply
regardless of policy.
*Why:* Yan Rui asked for collection until saturation, not a fixed trial count.

**D-15 — The deterministic ladder is MONOTONIC.** 2026-09-07
`current_rung` is explicit context state, never inferred from `latest_action`, and never
decreases. Each rung's entry action runs once; the top rung's entry action is not re-run.
*Why:* a memoryless policy was observed live alternating
`reset → reason → reset → reason` forever. The frozen legacy loop had a monotonic rung
counter and this preserves that semantics.
*Scope:* a future **learned** router may be non-monotonic. This baseline is not.

**D-16 — Action exhaustion, not weighted repeats.** 2026-09-07
Rejected "repeats count double" as arbitrary. A duplicate is caught at *generation* time
and routed to an unused, meaningfully different action; at the top rung it gets one
self-checking diversity retry (fresh seed, bounded temperature bump) before terminating
with `top_action_exhausted_repeat`.
*Why:* live, Prob083 regenerated the identical candidate six times, spending 40% of the
run for zero gain — the deterministic baseline losing to the free hash rule it must beat.
*Extensible:* routing reads `max_rung()`, so a waveform action placed above reasoning
receives the escalation instead of terminating.

**D-17 — A duplicate never consumes an evaluated-candidate slot.** 2026-09-07
Not written, compiled, simulated or reflected on. If a generation phase ends with no
novel candidate, **no iteration record is written**; the attempt detail rides on the
terminal event under `failed_generation`.
*Invariant this protects:* an iteration record always means an evaluated candidate.

**D-18 — Trajectory schema FROZEN at version 1.** 2026-09-07
`ace/schema.py` holds required/optional field sets for iteration records, terminal
records, context, telemetry, decisions and generation attempts, asserted in tests and
against live records.
*Why:* the reward model's training set will be built from these files; a silent field
change would split the corpus into incompatible halves with nothing failing.
*Changing it:* bump `TRAJECTORY_SCHEMA_VERSION` and decide what happens to
already-collected data.

**D-19 — Every record carries `record_type`; always load via `ace/trajectory.py`.**
2026-09-07. A terminal record fed to `extract_features.extract()` yields a bogus
`stage="compile_error"` row — a silent, plausible-looking garbage trial.

**D-20 — A reflection is a HYPOTHESIS until evidence confirms it.** 2026-09-06
Promoted to `confirmed` only on measured improvement; demoted to `refuted` otherwise.
Only confirmed lessons are stated to the model as fact.
*Why:* on this corpus the reflector emits confident diagnoses (0.95–1.0) that cite 0
line numbers in 143 chances. Live, it correctly diagnosed a bug at confidence 1.0 for
five iterations running while repair kept failing.

## Deferred

**D-21 — Waveform rung deferred; extension point registered.** 2026-09-07
`vcd_to_json.py` and `dumper.v` exist and are costed (209-token window, 98.9% smaller
than a raw dump, carrying information the Hint lines do not). `waveform_window` is
registered but unimplemented and never selected.
*Blocker to answer first:* ACE-RTL deliberately excludes waveforms, citing overfitting
to test behaviour. WaveformQA found one-shot-with-waveform beats zero-shot on only 8 of
21 models, so a 7B may not benefit. Any waveform rung must be self-checking.

**D-22 — Budget deviates from ACE-RTL deliberately.** 2026-09-06
They run 30 iterations × 5 parallel on a 550B model; we run a hard cap of 20 × 1 process
on a 7B.
*Why:* on our corpus trials 3–5 already consume 61% of compute to rescue 4 problems and
trial 5 rescued nothing. Single-process is a genuine gap, left as an extension point.

## Reproducibility

**D-23 — Seed scheme v2: policy-independent per-action seed streams.** 2026-09-07
Generation seeds no longer derive from the global iteration number. They derive from a
stable key — `base_seed | problem_id | role | stream | invocation_index | retry_index`
— hashed with **SHA-256** (not Python's `hash()`, which is randomised per process) and
folded into the backend's seed range. `invocation_index` counts invocations *of that
action*, so the first `reset_resample` for a given (base seed, problem) draws the same
sample whether it lands at global iteration 2, 3 or 8. Streams are independent per
action and per role, so adding a reflection call cannot shift a future generation seed.
Reflection seeds key on the **candidate hash**, not a call counter.

*Why:* seeds derived from position made termination policies **non-comparable** — a
difference could never be attributed to the policy rather than to reshuffled sampling.
Observed live: the same `reset_resample` gave a compile failure at internal seed 6
(reached at iteration 3) and a PASS at seed 4 (reached at iteration 2). That looked
like a policy win and was not.

*Scope:* the ACE harness only. The frozen legacy pipeline and its results are
untouched and must not be reinterpreted.

**D-24 — Three seed regimes exist; never compare across them.** 2026-09-07

| Regime | Seeding | Comparable with |
|---|---|---|
| Legacy pipeline (frozen, `legacy-fixed-ladder`) | iteration-derived | itself only |
| ACE schema **v1** smoke runs | iteration-derived | itself only |
| ACE schema **v2** onward | policy-independent per-action | itself only |

**No performance comparison may mix regimes.** The `seed_scheme_version` field is on
every record and every provenance entry so the regime is always identifiable.

**D-25 — Schema bumped to v2 deliberately, not silently.** 2026-09-07
v2 adds `base_seed`, `seed_scheme_version`, `action_invocations`, per-attempt
`action_invocation_index` / `retry_index` / `seed_provenance`, and
`reflection_seed_provenance`. `SEED_PROVENANCE_REQUIRED` is its own contract: every
model call can be reproduced from its record alone.
*Why the bump rather than an edit:* v1 and v2 runs sample differently, so silently
sharing a version number would let them be pooled into one corpus.

**D-26 — The two multi-call actions are now ACE-native.** 2026-09-07
`reset_resample` and `reason_then_generate` no longer delegate to the frozen
`_rung1_generate` / `_l2_generate`, because those compute their own seeds from the loop
position — exactly what v2 removes, in a file that must not change. The ACE versions
mirror their logic step for step and still import the frozen **prompt templates,
temperature constants and telemetry merging** through `ace/_reuse.py`; only the seeding
differs. Internal self-check retries occupy a sub-range of `retry_index` so they can
never collide with outer diversity retries.

**D-27 — RESOLVED (see D-28): exhaustion fired while an unused action instance remained.** 2026-09-07
Live, Prob083 terminated `top_action_exhausted_repeat` with `no_improvement_streak = 0`
— it had just improved to its best value. `repair_in_place` at rung 2 could not produce
a novel candidate even at a fresh seed and +0.3 temperature (the model has a strong
mode; the bump does work — Prob102's retry produced a novel candidate under identical
machinery). But `reason_then_generate` had been invoked only once, and under seed
scheme v2 a second invocation is a genuinely different sample.
*The conflict:* the general principle says terminate only when no unused, meaningfully
different action remains; **D-16** says the top rung's entry action is not re-run, which
was adopted on cost grounds against re-running it *every turn* — not once at exhaustion.
*Awaiting Vedavit's decision.* Recorded rather than resolved unilaterally because it
changes what the deterministic baseline does, and therefore what gets collected.

**D-28 — The diversity retry uses the rung's ENTRY action, not the steady action.**
2026-09-07 · resolves D-27, option (c).
At the top rung a duplicate now spends its single self-checking retry on the rung's
**entry action at a fresh invocation index** — `reason_then_generate` invocation 2 —
rather than re-running the steady `repair_in_place` that just proved it cannot
diversify. Under seed scheme v2 a fresh invocation of a different action is a genuinely
different sample, so this honours the general principle ("terminate only when no
unused, meaningfully different action remains") at the cost of one call, while keeping
D-16's guarantee that the entry action is not re-run *every turn*.
*Evidence:* live, Prob083 terminated as exhausted with `no_improvement_streak = 0` —
it had just improved to its best value — because `repair_in_place` returned the
identical candidate at both retry seeds. The bump does work (Prob102's retry produced a
novel candidate at the same +0.3), so the fault was spending the retry on the wrong
action.
*Escalation routes also name their target action now*, and `entry_action()` tolerates a
rung above the current table, so registering a waveform rung above reasoning needs no
change to the routing.

**D-29 — Seed scheme v2 delivered a genuine paired comparison.** 2026-09-07
The D-16 → D-28 change was validated as a controlled A/B, the first valid one in this
project. Same base seed, same seed regime, one policy change:

| | it1–6 candidate hashes | it7 onwards |
|---|---|---|
| Prob083 | **identical** | exhausted (D-16) vs **SOLVED via the entry-action retry** (D-28) |
| Prob102 | **identical** | diverges; both saturate at 9 iterations, best 0.248 either way |

Identical prefixes with divergence exactly at the policy's point of action is what
policy-independent seeding was built to produce, and it worked.
*Honest reading:* n = 2 problems, 1 solve. This shows the mechanism had its intended
effect on the single case that exercised it — the entry action produced a novel
candidate where repeating the steady action had not. It is **not** evidence of a
solve-rate improvement, and must not be reported as one.

**D-30 — A validator assertion outlived the decision it encoded.** 2026-09-07
The live run reported FAIL on "each rung entry action ran at most once" — a check
written under D-16, contradicted by D-28, which makes the entry action run twice by
design (once on entry, once as the retry). The harness was correct; the check was
stale. Replaced with three narrower assertions: the entry action runs once *on entry*,
every *diversity retry* uses an entry action, and the retry count matches the terminal
record.
*Lesson:* checks encode decisions. When a decision changes, its checks must be
revisited in the same commit, or the next run reports a false alarm.

## Baseline calibration

**D-31 — `reset_after_no_improvement` is fixed by a pre-registered calibration sweep, not inheritance.** 2026-09-07
The escalation threshold — consecutive evaluated candidates with no measurable
improvement before the deterministic ladder climbs a rung — is currently 2, inherited
unexamined from the frozen legacy ladder. Before main trajectory collection it is
chosen by a controlled sweep over `{1, 2, 3}` on the stratified 30-problem subset
(`verilog_eval_demo/subset30.json`), everything else held fixed: model, subset, base
seed 0, base temperature 0.0, saturation N=5, hard cap 20, verifier, seed scheme v2,
trajectory schema v2. Script: `nscc/run_ace_calibration.pbs`; one run directory per
threshold (`results/ace/calibration/<RUN_TAG>/reset_after_<k>/run`), which
`run_ace_loop.py` refuses to overwrite, so runs cannot mix.
*Why:* D-05 (harness before reward model) requires the hand-written controller not to
bake in unexamined choices; this is the last one. Deliberately a **small** sweep of one
integer, not a hyperparameter search — the deliverable is a defensible frozen baseline.
*Distinct from:* saturation N=5 (whole-run stop, D-14) and the hard cap of 20 (safety,
D-22), neither of which is under calibration.
*Not yet decided:* which value. No threshold is "best" until the runs exist and are
read; the entry that picks one is a follow-up.
*Overturned by:* the metric being flat across `{1, 2, 3}` (keep 2, and say why), or the
subset later proving unrepresentative of the collection set.

**D-32 — External reporting states the calibration question as open, and claims no
solve-rate result.** 2026-09-07
The supervisor brief (`docs/progress_brief_2026-09-07.md` / `.pdf`) is written to the
evidence: the D-28 paired comparison is presented as *mechanism validated* (n = 2
problems, 1 rescue) and explicitly not as a solve-rate improvement (D-29), and
`reset_after_no_improvement` is presented as **inherited and still open**, with the
pre-registered `{1, 2, 3}` sweep (D-31) described as planned rather than run. Waveform
is named once, as deferred (D-21).
*Why:* the brief's purpose is to get the calibration and freeze protocol reviewed
before trajectory collection commits us to it. Overstating a two-problem result would
have made the question look answered and lost the review.
*Standing constraint:* the research policy is never adjusted to make a brief read
better; the brief is regenerated from the repository state instead.

**D-33 — `reset_after_no_improvement` is frozen at 2, by measurement rather than inheritance.** 2026-09-12
The D-31 sweep ran on NSCC (job `18960026.pbs101`, 46m16s, all three arms exit 0) over the stratified
30-problem subset, varying only the escalation threshold.

| threshold | solved | tokens/solved (all 30) | tokens/solved (minus Prob149) | median tokens/problem |
|---|---|---|---|---|
| 1 | 15/30 | 23,687 | 21,570 | 7,696 |
| **2** | **17/30** | 21,084 | **14,740** | 4,122 |
| 3 | 17/30 | 17,613 | 15,404 | 4,122 |

Thresholds 2 and 3 solved **exactly the same 17 problems** (McNemar p = 1.00, zero discordant pairs)
despite diverging trajectories on 7 of 30. Threshold 1 lost two problems, p = 0.625 — suggestive, not
significant. Threshold 3's apparent cost advantage is carried entirely by one run: Prob149 under
threshold 2 hit the hard cap and spent 107,856 tokens, 30% of that arm's total; removing it reverses
the ranking, and the medians for 2 and 3 are identical.
*Decision:* keep **2** and freeze it. This is the outcome D-31 pre-registered as "the metric being
flat across {1, 2, 3} — keep 2, and say why". The value is unchanged; its status is not — it is now
measured rather than inherited, which was the point.
*Unblocks:* main trajectory collection under a frozen deterministic baseline.
*Overturned by:* a larger or differently stratified problem set, a different model, or multi-seed runs
showing a real separation.
Full analysis: `docs/calibration_results.md`.

**D-34 — Inference is not bit-deterministic at temperature 0; "reproducible" is narrowed accordingly.** 2026-09-12
Three problems (Prob028, Prob086, Prob149) produced different *first* candidates across arms from
**identical derived seeds and identical actions**. Iteration 1 is `initial_generation`, before any
policy divergence, so these were required to match. The seed scheme is correct — the same seed was
derived and passed every time; the nondeterminism is in the inference stack (Ollama/GPU numerics or
batching) and is invisible to the harness.
*Consequence:* paired runs are **approximately**, not exactly, paired. D-29's "identical prefixes"
result holds for most problems but is not a guarantee, and a one- or two-problem gap between arms
cannot be attributed to policy with confidence. Claims of exact reproducibility are withdrawn until
this is characterised; claims of *controlled* comparison stand, since the effect favours no arm.
*Next:* repeat one arm twice under identical settings and measure how often first candidates differ.

**D-35 — Prob089 is lost to a generation timeout, not to the policy.** 2026-09-12
`Prob089_ece241_2014_q5a` terminated `generation_failed: timed out` at 0 iterations in all three arms:
the model never returned a first candidate. Identical across arms, so the sweep is unaffected, but it
discards 1 problem in 30 before the loop starts.
*Next:* a bounded retry (or a longer timeout) on first generation, before main trajectory collection.

## Baseline reliability audit

**D-36 — Reliability is audited before collection, not assumed.** 2026-09-13
D-33 froze the policy; it did not establish that the frozen baseline behaves the same way twice.
Before any trajectory corpus is collected, the frozen threshold-2 condition is repeated **twice**
under `nscc/run_ace_repeatability.pbs`, changing nothing, into an isolated
`results/ace/repeatability/` tree. With the original calibration arm that gives three observations of
one condition. `verilog_eval_demo/analyze_repeatability.py` reports first-candidate agreement (the
pre-policy measure — iteration 1 is `initial_generation` with an identical derived seed, so a
disagreement there cannot be policy), solve-*set* agreement rather than solve count, per-run cost and
stop reasons, and pairwise divergence points. It refuses to compare runs whose pinned configuration
differs, so a sweep arm can never be mistaken for a repeat.
*Why:* every future claim about a learned stopping policy is a comparison between runs. The size of
the noise floor determines what such a comparison can support, and we do not currently know it.
*Rule adopted:* zero observed disagreement is reported as low variation over the sample, never as
bit-level reproducibility. The analyser enforces this in its own output and a test pins it.
*Blocks:* main trajectory collection, and the `baseline-v1` tag.
Plan: `docs/reliability_audit_plan.md`.

**D-37 — Prob089 is a runaway generation hitting the client timeout; the fix is a length cap, applied later.** 2026-09-13
Diagnosed from the existing trajectories, logs and code — **not patched** (`docs/prob089_diagnosis.md`).
The only timeout is `verilog_pipeline.py:56`, a 300 s client socket timeout on Ollama's
`/api/generate`. The request never returned: telemetry is written only after a response is parsed and
`generation_calls` is empty, so it is not a parser failure; later problems ran normally on the same
long-lived server, so it is not a crash; the prompt is 755 bytes, among the benchmark's smallest, so
it is not size. Across 926 successful calls the slowest was 10.46 s — 29× under the timeout. No
`num_predict` is sent, so generation is bounded only by the context window, and at temperature 0 with
a deterministic derived seed the same degenerate continuation recurs identically in all three arms.
*Smallest safe repair:* `num_predict = 2048` in `ask_model()` options, plus `done_reason` in
telemetry. The largest completion ever observed was 1,349 tokens, so the cap sits 52% above it and
cannot alter any call that succeeded; it converts an unbounded generation into a truncated one, which
fails to compile and enters the normal repair ladder.
*Rejected:* retry on timeout (identical seed reissues an identical hanging request), raising or
lowering the timeout alone (neither recovers the problem), special-casing the problem id.
*Rerun scope:* **Prob089 only, across all three arms** — the cap cannot change a completion shorter
than itself. Qualified by D-34: "would reproduce" is a strong expectation, not a guarantee, which is
what the D-36 audit measures. Sequence: audit first (unpatched, so Prob089 fails there too and gives
a third observation), then cap, then rerun Prob089, then footnote `docs/calibration_results.md`.
D-33 does not move — Prob089 failed identically in all three arms, so recovering it cannot change
their relative ranking, only absolute counts, by at most one. If it ever would change the ranking,
the sweep is rerun in full rather than patched in place.
*Not yet confirmed:* the cluster's `ollama_serve_*.log` was not retrieved with the results, and no
direct reproduction has been attempted. Both are cheap and are step one of applying the fix.

**D-38 — Single-run policy comparison is invalid for this project; `baseline-v1` is not tagged.** 2026-09-13
The D-36 audit ran (NSCC `19929854.pbs101`, 32m14s, both repeats exit 0). Repeating the frozen
threshold-2 condition twice, varying nothing:

| | solved | candidates | tokens/solved |
|---|---|---|---|
| original `reset_after_2` | 17/30 | 131 | 21,084 |
| `rep_1` | 17/30 | 144 | 22,111 |
| `rep_2` | 16/30 | 136 | 21,722 |

First candidates agreed on **27/30**; the three exceptions are the same problems D-34 named, now
across five runs with identical derived seeds. But **solve sets are not stable**: 14 problems solved
in all three runs, 19 in at least one — **5 of 30 flip with no policy change**. Two runs scoring
17/30 solved different sets.

Discordant pairs, *identical* policy: 4, 1, 5. Discordant pairs, *different* thresholds in the
calibration sweep: 4, 4, 0. **The noise floor equals or exceeds the policy signal.**
*Decision:* `baseline-v1` is **not** tagged. The criterion was pre-registered before the numbers were
seen — moving solve sets is a blocker — and they moved.
*Rule adopted:* no policy comparison in this project may rest on one run per arm. Every future
comparison needs k repeats per arm with paired testing pooled across repeats, k chosen against the
measured floor rather than guessed.
*Does not overturn D-33.* It strengthens it: a 4-problem threshold difference is exactly what two
identical runs produce, which is a better reason to keep 2 than p = 0.625 was.
*Open sequencing question:* trajectory collection needs a fixed policy producing a corpus, not
run-to-run determinism, so it is not blocked by this on its own — the *evaluation* after it is.
Whether to collect now or fix the floor first is not yet decided.
Evidence: `docs/reliability_audit_results.md`.

**D-39 — The pre-policy variation looks state-dependent (cold server), not random.** 2026-09-13
The three unstable first candidates each take one of exactly **two** values, and which one correlates
with whether the run was the **first after `ollama serve` started**. Across five runs (calibration
arms 1-3, rep_1, rep_2): Prob028 and Prob086 fit a clean cold/warm split perfectly; Prob149 fits four
of five (calibration arm 3, warm, took the cold value). Two attractors rather than a continuum is not
the signature of free-floating GPU nondeterminism; it suggests model-load, first-allocation or
KV-cache/slot state on a freshly started server.
*If it holds:* a discarded warm-up generation before the first measured call may remove most of the
pre-policy variation, which would lower the D-38 floor and reduce the k that future comparisons need.
*Status:* hypothesis with 5 observations and one visible exception. **Not a conclusion.**
*Test:* one short job — start the server, issue a discarded warm-up generation, run the frozen
condition, compare first candidates against the warm runs. This is a harness-level change outside the
frozen experimental policy (it adds no action, changes no seed, alters no prompt used for a scored
candidate), but it must be versioned and recorded before any collection run uses it.

**D-40 — The cold-start hypothesis gets one pre-registered test, outside the harness.** 2026-09-14
`nscc/run_ace_warmstart.pbs` runs the frozen threshold-2 condition once, cold in every respect except
that a single generation has already been issued to the server. The warm-up is a direct `curl` to
`/api/generate` **before `run_ace_loop.py` is invoked at all**, so it enters no trajectory, consumes
no candidate slot, is never compiled, simulated, verified or reflected on, and touches no harness
seed, invocation index or retry counter. It uses a fixed seed (999999) that the seed scheme never
derives, and a `num_predict: 32` cap that applies to that one call only — `verilog_pipeline.py` stays
unpatched and Prob089 still fails in this run, as expected.
*Prediction:* the three unstable first candidates take the WARM values.
*Reading fixed in advance* (`docs/warmstart_test_plan.md`): all three warm and agreement ≥ 27/30 =
supports, and earns 2-3 more warm-start repeats; cold values = weakens sharply, fall back to choosing
k; mixed or a new third value = insufficient, more repeats before any conclusion.
*Limit stated up front:* one run cannot settle this either way, and it says nothing about whether
solve **sets** stabilise — which is the actual D-38 blocker. A clean pass is one consistent
observation, not a demonstrated cause.
*Analysis:* `analyze_repeatability.py --cold LABEL[,LABEL]` reports whether the differing problems
split cleanly by cold vs warm, as a check rather than an assumption. The flag is comma-separated on
purpose: a variadic option before positional run paths swallows them, and a test pins that.
*Boundaries honoured:* threshold stays 2, no further 1/2/3 calibration, no tag, no Prob089 patch, no
collection, no learned model.

**D-41 — Test-count drift corrected; dated artefacts left alone.** 2026-09-14
`docs/current_state.md` and `docs/ace_harness.md` claimed 214 tests after the suite had grown. Both
now state the measured figure, **224 passed, 9 subtests**. A duplicated heading in `current_state.md`
was removed. `docs/progress_brief_2026-09-07.md` still says 214 and is **deliberately unchanged**: it
is a dated snapshot that was accurate when issued, and editing it would misrepresent what was shown
to the supervisor.
*Rule:* living documents track the current measurement; dated artefacts are never retro-edited.

**D-42 — The cold-start hypothesis is refuted; stop chasing the mechanism.** 2026-09-14
NSCC job `20395296`, 15m39s, exit 0. The warm-up fired correctly (`done_reason=stop`,
`eval_count=3`, 9,548 ms — three tokens in nine seconds is the model load, moved off the first
measured candidate as intended). The prediction still failed: all three unstable first candidates
took the **cold** values (`1cc98a28`, `37db0667`, `3c0727c3`). The analyser's own check went from
3/3 fitting a clean cold/warm split to **0/3** once the warm-start run was included.

The warm-start run behaves like a cold run: 22/30 trajectories identical to `rep_1` with zero
pre-policy divergence, against 16/30 and 15/30 versus the two warm runs.

*Blocker unchanged.* Four runs of the frozen condition: 17, 17, 16, 16 solved; 14 solved in all four,
19 in at least one; the **same 5 problems** unstable. First-candidate agreement still 27/30, the same
3 problems. D-38 stands exactly as written.
*Reading was pre-registered* (`docs/warmstart_test_plan.md`): cold values = weakens sharply, fall back
to choosing k. Honoured.
*Not ruled out:* the warm-up was trivially small (34-token prompt, 3 tokens out) against real prompts
of 200-2,500 tokens. A representative-size warm-up might reach a state this one did not. That is a new
hypothesis of the same shape, not a rescue of this one.
*Decision:* **stop investigating the mechanism.** Two jobs have characterised a 10% pre-policy
disagreement rate that has not moved, with a cause inside the inference stack and outside our control.
The measured floor is what the research needs, and it is measured. Further mechanism work is a systems
investigation, not this project's contribution.
*Kept:* the instability is concentrated, not diffuse — 25 of 30 problems are perfectly stable across
four runs and the same 5 flip; the same 3 first candidates vary every time. That is why a per-problem
repeat protocol can absorb it.
Evidence: `docs/warmstart_test_results.md`.

## Evaluation protocol

**D-43 — Every future reported method comparison uses k = 3 repeated runs per arm.** 2026-09-15
`Every future reported method comparison uses k = 3 repeated runs per arm.`
This is an **evaluation rule**, not a change to the frozen baseline stopping policy (D-33: threshold
2, saturation N=5, hard cap 20 all stand unchanged).

Each arm in a comparison must use: the same held-out tasks, **three matched base seeds** (not three
arbitrary seeds chosen per arm), the same model, the same verifier, the same token/candidate budgets,
and the same server-start protocol (D-42 found no warm-up effect, so this is about running the same
startup sequence, not compensating for one). A report must give: aggregate solve rate across the k
repeats, total tokens divided by total solves (pooled, not averaged-of-ratios), the variation across
repeats (solve-count spread and which problems were unstable, in the shape of D-38's table), and
paired **problem-level** outcomes between arms, not just the aggregate counts. **No comparison may
claim a win from a single run per arm.**

*Why k = 3, not 2 or 5:* D-38 measured the noise floor directly — repeating the identical frozen
condition (4 total observations, D-38 + D-42) produced a solve-count spread of ±1 (16/17/17/16) with
4-5 discordant problems between *any two* of those identical runs, against 4 discordant problems
between the *most different* calibration thresholds (1 vs 2). One run per arm cannot separate a policy
effect from this floor at all: D-38 showed the calibration sweep's own signal (4 discordant pairs)
sits inside the range produced by rerunning nothing (1-5 discordant pairs). k = 3 does not make the
floor disappear, but it triples the paired evidence per arm and lets solve-count spread be reported
as data rather than discovered by accident, which is what actually happened here. k is deliberately
small: this is a hand-frozen baseline evaluation protocol, not a well-powered statistical study, and
the limitations section of every comparison must say so.
*Why not chase the floor to zero first:* D-42 closed the mechanism investigation — two jobs
characterised the disagreement rate without moving it, and its cause is inside the inference stack,
outside this project's control and outside its contribution. k absorbs a floor that further
investigation is not expected to shrink.
*Consequence:* the D-33 calibration sweep and the D-38/D-42 reliability audit — every one-run and
two-run comparison so far — remain correctly read as **not meeting this bar**. That reading was
already stated honestly in `docs/calibration_results.md` and `docs/reliability_audit_results.md`
(McNemar p-values, "suggestive not significant", "does not overturn D-33") and does not change; D-43
formalises the rule those documents were already following, and binds every comparison *from here on*,
in particular the eventual reward-model-vs-baseline comparison this whole project is building toward.
*Overturned by:* a materially different noise floor being measured later (a different model, a
different subset, or a fix to the inference-stack cause D-42 left uninvestigated) — then k is
reconsidered against the new floor, not kept by default.

## Runaway generation

**D-44 — `num_predict = 2048` applied centrally to every normal generation call; trajectory schema bumped to v3 for `done_reason`.** 2026-09-15
D-37 diagnosed Prob089 as runaway generation (~36,700 tokens, confirmed by the D-38 audit's server log
against a largest legitimate completion of 1,258-1,349 tokens across 926+ successful calls) hitting the
300s client timeout in `verilog_pipeline.py`'s `ask_model()` because no `num_predict` was ever sent.
The repair lands in `ask_model()` itself — the one function every caller shares (ACE harness, Reflexion
loop, and the frozen legacy escalation loop, should it ever be rerun) — not as a Prob089 special case:
`options["num_predict"]` defaults to `MAX_OUTPUT_TOKENS = 2048`, overridable to `None` only for a
one-off diagnostic call outside the normal loop (no caller in this repo does that).
*Why 2048 is safe:* it is a stop-**length**, not a quality change — at fixed temperature and seed the
emitted tokens up to the cap are identical to what an uncapped call would emit. The largest completion
that ever succeeded across every calibration and repeatability run was 1,349 output tokens; 2048 sits
52% above it, so no call that would have succeeded is altered. A runaway is now truncated into a
compile failure in seconds instead of exhausting the 300s timeout in minutes, and a compile failure is
already a first-class outcome the repair ladder handles.
*Telemetry:* `ask_model()`'s return dict gains `done_reason` (Ollama's stop reason — `"stop"` for a
normal end-of-sequence, `"length"` if the cap was hit), read via `.get()` so a server that omits it
yields `None` rather than a crash. `output_tokens` (generated-token count) was already recorded; no
change needed there.
*Schema:* `done_reason` is always present as a *key* (never conditionally omitted), so it is added to
`TELEMETRY_REQUIRED`, which changes the frozen v2 contract — per the schema file's own rule, this
requires a version bump. Bumped to **v3**, deliberately narrower than the v1->v2 bump: v3 changes
telemetry only — sampling, prompts, actions, thresholds and seed scheme v2 are all unchanged, so
**a v2 run and a v3 run remain policy-comparable**, unlike v1 vs v2. `run_ace_loop.TRAJECTORY_SCHEMA_VERSION`
is now imported from `ace.schema.VERSION` instead of being hand-duplicated, closing a small
drift risk the two constants had carried since D-25.
*Already-collected data:* the D-31 calibration, D-36/D-38 repeatability and D-40/D-42 warm-start runs
stay stamped v2 and are not retroactively edited or reinterpreted; they are audit artefacts, not corpus
data, and the fields they lack (`done_reason`) are optional-by-absence in the sense that no consumer of
those trajectories reads it.
*Rejected alternatives (from D-37, unchanged):* retry on timeout (identical seed reissues an identical
hang), raising or lowering the timeout alone (loses the problem or wastes wall-clock either way),
special-casing Prob089's problem id (hides a general failure mode).
*Scope:* prompts, actions, the duplicate/exhaustion policy, the ladder thresholds, the verifier and the
seed scheme are all untouched. Only `ask_model()`'s options and telemetry, and the schema version that
telemetry addition forces, changed.
Tests: `verilog_eval_demo/tests/test_verilog_pipeline.py` (new) proves the cap is on the wire for every
`call_type`, that `done_reason` is recorded and survives a server that omits it, and that a captured
telemetry dict satisfies the (now v3) `TELEMETRY` contract.

**D-45 — Prob089 recovery run locally because NSCC was down; completed normally under the cap in
all three runs; `baseline-v1` is tag-ready.** 2026-09-15
`nscc/run_ace_prob089_recovery.pbs` was written for NSCC (D-44), but NSCC was unavailable when it
came time to run it. The identical three commands (`Prob089_ece241_2014_q5a` only, thresholds 1/2/3,
D-44 cap live) were instead run against a local Ollama instance, using the same configured model
name (`qwen2.5-coder:7b`), seed, temperature, and code path, into
`results/ace/prob089_recovery/prob089_recovery_local_20260915T122037_seed0/`.

| threshold | solved | termination | iterations | tokens | done_reason (all calls) | largest completion |
|---|---|---|---|---|---|---|
| 1 | No | `saturated(5≥5)` | 12 | 43,796 | all `stop` (36 calls) | 864 tokens |
| 2 | No | `saturated(5≥5)` | 9 | 27,824 | all `stop` (22 calls) | 977 tokens |
| 3 | No | `saturated(5≥5)` | 9 | 29,003 | all `stop` (23 calls) | 977 tokens |

*Confirmed:* every one of 81 calls across the three thresholds returned `done_reason: "stop"` (a
normal, self-chosen end of generation) with the largest completion at 977 tokens — well under the
2048 cap — and every threshold's run reached the external verifier repeatedly (real `iverilog`
compiles and `vvp` mismatch counts: 209/436, 208/436, 208/436, all `tier_name: "FUNCTIONAL"`). Before
the patch this problem produced zero iterations and never reached the verifier once, in any of the
three original calibration arms. With the cap-enabled code path, Prob089 completed normally and
reached the verifier in all three recovery runs; no new runaway occurred. The cap's request-level
enforcement is covered by the D-44 unit tests, but this recovery did not observe the cap binding
because every call ended naturally with `done_reason='stop'` below 2,048 generated tokens.
*Not solved:* Prob089 remains unsolved under all three thresholds. The fix repairs the infrastructure
failure (never getting a candidate); it does not make the model better at this specific FSM problem.
*Ranking unaffected:* an unsolved outcome cannot move a threshold's solve count — Prob089 contributed
0 solves before (never attempted) and 0 solves now (attempted, failed) — so D-33's frozen ranking
(2 and 3 tie at 17/30, both ahead of 1's 15/30, not statistically distinguishable per
`docs/calibration_results.md` §2) is unchanged under either metric checked: solve count, and an
illustrative tokens/solved recalculation that folds this run's tokens into the original totals (still
3 cheapest, 2 middle, 1 priciest, same order as before).
*On the calibration result's phrasing, going forward:* thresholds 2 and 3 achieved more verified
solves than threshold 1 in this calibration, but the difference was **not statistically significant**
and sits within the measured run-to-run variation (D-38: repeating the identical frozen condition
alone produced 4-5 discordant problems, the same size as the 1-vs-2 gap). Neither threshold 2 nor 3
is to be described as having "beaten" threshold 1 as a definitive statistical claim.
*On the local-vs-NSCC substitution, stated plainly:* this run (a) shows Prob089 completing normally
and reaching the verifier under the cap-enabled code path, with no new runaway, and (b) supports
"Prob089 does not overturn the solve ranking." It is **not** an official NSCC A100 token-cost
measurement. Its token counts are reported on their own in
`docs/calibration_results.md` §7 and are **not** silently merged into the NSCC calibration totals —
token *counts* depend on the model and prompt rather than the hardware's speed, but D-34 already
established that even identical NSCC hardware doesn't reproduce token-for-token at temperature 0, so
a cross-environment measurement is reported as a separate, clearly labelled line, never pooled.
*Decision:* both pre-registered blockers to tagging are resolved (Prob089 completes normally and
reaches the verifier under the cap-enabled code path with no new runaway, ranking unchanged), so
**`baseline-v1` is tag-ready**: threshold 2 (D-33), saturation N=5 (D-14), hard cap 20
(D-22), seed scheme v2 (D-23), generation cap 2048 / schema v3 (D-44), k=3 evaluation protocol (D-43).
*Overturned by:* a rerun (local or NSCC) showing Prob089 solved under some but not all thresholds, or
a `done_reason: "length"` appearing anywhere in a future run of this problem (would mean the cap is
now binding, which changes the safety argument in D-44).

## Learned-model scope

**D-46 — CVDP portion of D-04 superseded: CVDP is evaluation-only; training uses a separate golden-RTL-plus-mutation corpus.** 2026-09-29
Supervisor direction, received 2026-09-29. D-04 ("The reward model trains on CVDP; the policy is
built on the escalation arm") is **partially superseded**: the training clause no longer holds.

**New scope, as directed:**
- **VerilogEval, CVDP, and ResBench are the three evaluation suites** — all evaluation-only, none a
  final-training source. This extends D-04's existing exclusion of VerilogEval (already
  evaluation-only in practice, per `baseline-v1`'s calibration/evaluation split) to CVDP as well,
  closing the gap D-04 had left open.
- **Training data comes from separate golden RTL sources plus synthetic mutations** — external RTL
  (provisional sourcing: VerilogDB/OpenCores, unverified per D-06, see
  `docs/learned_stopping_evaluation_protocol.md`) with controlled bug injection, judged against the
  golden reference by formal equivalence where feasible. This corpus does not exist yet; this entry
  records the scope decision, not a completed collection.
- Full protocol: `docs/learned_stopping_evaluation_protocol.md`.

*Why:* keeping every evaluation suite — including CVDP — untouched by training removes the one
channel (D-04's original CVDP-training plan) through which the final learned-model comparison could
have shared distribution with an evaluation suite. A separate synthetic-mutation corpus gives a
training source with no overlap, by construction, with any of the three suites the model is later
judged against.
*What does NOT change:* `baseline-v1` (D-33 threshold 2, D-14 saturation N=5, D-22 hard cap 20, D-23
seed scheme v2, D-44 generation cap/schema v3, D-43 k=3 evaluation protocol) — untouched. No corpus
has been collected, no model trained, no benchmark data modified under this entry; it is a scope
decision only.
*Overturned by:* a future supervisor direction reopening CVDP (or another evaluation suite) as a
training source.

**D-47 — OpenCores selected as the source for the 20-module feasibility pilot; not a final
training-corpus decision.** 2026-09-29
Per the read-only audit in `docs/golden_rtl_source_audit.md`: of the two provisional sources named
in D-46/`docs/learned_stopping_evaluation_protocol.md` (VerilogDB, OpenCores), **OpenCores is
selected for the 20-module feasibility pilot** because its official access is confirmed (the site,
per-project downloads, and SVN/WebSVN browsing were all reached directly during the audit).
**VerilogDB remains a future revisit option**, blocked on unresolved public dataset access — no
download location (GitHub, HuggingFace, or otherwise) could be found for it during the audit, so it
cannot be used for anything hands-on until that is resolved.

*This is not a final selection for the full training corpus.* It selects OpenCores only for the
bounded 20-module pilot §5 of the protocol calls for. A full-corpus source decision is a separate,
later step and may still favor VerilogDB (or a mix) if its access question resolves favorably —
nothing here forecloses that.

*Every module remains individually conditional.* Selecting OpenCores as the pilot's source does not
pre-clear any specific module. Each module the pilot actually picks is separately checked against its
own license, provenance, interface, dependency, and toolchain compatibility (the pilot's own
screening rule and manifest, `docs/opencores_pilot_manifest.md`) before being counted as eligible —
site-level accessibility answers "can we reach this source," not "is this specific module usable."

*Why:* an audit that cannot confirm a source is downloadable cannot responsibly be used to plan
hands-on work against it (`docs/golden_rtl_source_audit.md` §4). Between the two provisional names,
only one clears that bar today.
*Scope:* documentation and source-selection only. No corpus collected, no mutation engine built, no
formal-equivalence tool installed, no model trained, `baseline-v1` untouched.
*Overturned by:* VerilogDB's dataset access being confirmed and audited, at which point it is
re-evaluated as a primary candidate for the full corpus (not automatically for a re-run pilot, since
OpenCores' pilot results stand as their own evidence once collected).

**D-48 — Yosys 0.69 (Homebrew, laptop) chosen as the initial combinational-equivalence tool.** 2026-09-30
User decision, taken after the read-only preflight (`docs/formal_equivalence_preflight.md` §1 found
no formal tool installed anywhere; NSCC was unreachable). Installed with `brew install yosys` on the
laptop (macOS 15.5, arm64) — bottle `yosys--0.69.arm64_sequoia`, pulling `libtommath 1.3.0`,
`tcl-tk 9.0.4_1`, `tomlplusplus 3.4.0`. Exact `yosys -V`:
`Yosys 0.69+post (git sha1 143eb14f9cc55d6f8927e68523b0c9d2166ed02c, Release, AppleClang clang++ 17.0.0.17000604)`.

*Flow:* Yosys alone — elaborate both sides at shipped parameters, `miter -equiv -flatten
-make_outputs -make_assert`, then the built-in SAT solver (`sat -prove-asserts -timeout 60`, minisat
backend). For a combinational module one SAT query over the miter is a complete proof over all
2-valued inputs; no external SMT solver is involved.
*Explicitly not chosen (now):* eqy, SymbiYosys, z3, Boolector, OSS CAD Suite; NSCC is not used.
*Scope:* **combinational modules only.** This does not choose a tool for the 12 sequential pilot
modules, and it does not authorize a mutation engine. It is the tool under test in the formal
proof of concept (`verilog_eval_demo/formal_poc.py`), which is in progress.

*Why:* it is the minimum toolchain that can prove combinational equivalence — one binary, same flow
on laptop and (later, if ever needed) NSCC — and its outcomes can be cross-checked by the
already-installed Icarus Verilog 13.0 replaying every counterexample.
*Known weakness:* Homebrew versions float. Every PoC record carries the verbatim `yosys -V`, and the
formal-PoC control gate must be re-run after any Yosys upgrade before new outcomes are trusted.
*Overturned by:* a control failing on this version; sequential modules requiring bounded/inductive
proofs (SymbiYosys/eqy); designs too large for a single flat SAT query; or a need for
laptop/NSCC version parity (OSS CAD Suite, pinned by release date).

**D-49 — Reusable combinational formal verifier approved; formal PoC complete for the validated narrow scope only.** 2026-09-30
User approval, after the refactor that moved the PoC's checking logic into
`verilog_eval_demo/formal_equivalence.py` (`check_equivalence` → `EquivalenceResult`), with
`formal_poc.py` reduced to a thin runner over it. The three-control gate was rerun on the refactored
code before approval.

*Evidence:*
- **12/12 PoC controls correct** (`mux4to1`, `gray2bin` × byte-identical positive, semantic-rewrite
  positive, negative × 2 runs). Verdicts were repeat-consistent and identical to the pre-refactor
  records.
- **Every negative was replay-confirmed:** Icarus reproduced Yosys's exact gold and gate outputs.
- **247 local unittest tests pass**, including 23 new verifier result-contract tests.

*Scope:* **only the validated combinational setting**: small combinational RTL, 2-valued semantics,
shipped parameters. The reference RTL is reference RTL for checker validation, not a proven
specification. This is the one verifier later pipelines must call, rather than copying its logic.

*Does NOT authorize:* sequential equivalence (no tool chosen), X/Z semantics, a mutation engine,
full corpus collection, LLM calls or training. Each needs its own explicit decision.

*Overturned by:* any control failing on a rerun (including after a Yosys upgrade, per D-48), or a
verifier change that alters verdicts on the committed PoC records.

**D-50 — Narrow combinational mutation pilot authorized: formally confirmed buggy starting points, feasibility only.** 2026-09-30
User authorization. Implemented as `verilog_eval_demo/mutation_poc.py` (plan and results:
`docs/mutation_pilot_plan.md`).

*Scope:*
- Only `mux4to1` (OC-26) and `gray2bin` (OC-22), at the exact shipped parameters the formal PoC
  validated, with golden sources pinned by SHA-256.
- Two to four hand-chosen **semantic, compile-valid** mutations from a declarative manifest.
  Syntax-error mutations are excluded.
- All formal judging goes through the D-49 verifier (`check_equivalence`), with no duplicated
  Yosys/SAT/replay logic.
- Mutated RTL and logs stay in gitignored `external_sources/mutation_poc/`; only compact JSONL
  records are tracked.

*Acceptance rule:* a mutation is kept only if the pin matches, every edit matches its exact expected
replacement count, the candidate differs from the golden source and compiles, and the verifier
returns `COUNTEREXAMPLE` with the Icarus replay confirmed. `EQUIVALENT`, `UNKNOWN/TIMEOUT`, a count
mismatch, a compile failure or an unconfirmed replay means the mutation is rejected and recorded,
never silently dropped.

*Result:* 4/4 accepted:
- `OC26-mux4to1-CBP01`, case-branch permutation;
- `OC26-mux4to1-CINV01`, enable-condition inversion;
- `OC22-gray2bin-OPSUB01`, XOR→OR;
- `OC22-gray2bin-OBO01`, shift off-by-one.

Each has a replay-confirmed counterexample. Two of the four reuse the formal-PoC negatives.

*Why:* later agent-repair experiments need buggy starting points whose bugginess is *proven*
against a reference rather than assumed, and whose provenance is reproducible byte for byte.

*Does NOT authorize:* a training corpus or corpus collection, LLM calls, repair trajectories, a
stopping model, training, sequential equivalence, X/Z semantics, new modules, or syntax-error
mutations. The OpenCores files remain reference implementations, not proven specifications.

*Overturned by:* a pinned golden source changing, a verifier change that alters these verdicts, or
evidence that the accepted mutants are unsuitable as repair starting points.

**D-51 — Formal-repair harness: dry-run implementation authorized and tested; live calls still need a separate decision; two terminal-policy rules confirmed.** 2026-09-30
User decision. `verilog_eval_demo/formal_repair_poc.py` (plan: `docs/formal_repair_poc_plan.md`)
implements `known mutant → repair attempt → compile → formal verifier → counterexample feedback →
next attempt or terminal outcome` for the four accepted D-50 mutants. It uses one fixed, temporary
policy: `revise_latest`, at most 3 repair attempts, stop on `EQUIVALENT`, with terminal outcomes
`SOLVED` / `REPAIR_BUDGET_EXHAUSTED` / `MODEL_OUTPUT_INVALID` / `VERIFIER_UNKNOWN`. This is a
trajectory-collection cap, **not** the learned stopping policy and **not** a research baseline.

*Authorized:* the dry-run/mock implementation and its offline tests. Without `--live` nothing is
generated.

*Confirmed terminal-policy rules:*
1. A compile failure consumes an attempt but is repairable: the compiler feedback drives the next
   attempt.
2. An interface or parameter change is `MODEL_OUTPUT_INVALID`, because it breaks the prompt's
   preserve-interface requirement.

*Provenance:*
- `--live` requires a safe `--run-id`.
- `--live` requires a **clean tracked worktree** (`git status --untracked-files=no`), checked
  before the mutation records are read or anything is created. Modified, staged or deleted
  tracked files, or an unreadable git status, refuse the run, so the recorded Git HEAD
  reproduces the code that ran (`tracked_changes: false`). Untracked files, such as the
  ledger-inspection `.ndjson`, are ignored.
- Each live run writes to its own immutable `results/formal_repair_poc/<run-id>/` (with
  `config.json` written before any model call, and `trajectories.jsonl`) and
  `external_sources/formal_repair_poc/<run-id>/`. A run refuses to start if either exists, and
  never appends.
- Every record carries `run_id`.
- The seed (`formal-repair-poc/v1 | mutation ID | model | trial | attempt`) deliberately excludes
  the run ID, so a repeated run measures model/server variation.

*Isolation:* golden RTL reaches only `check_equivalence()`. Prompts carry only the module name,
the latest candidate and bounded verifier feedback, and are checked against mutation metadata and
golden text before any call.

*Does NOT authorize:* any live LLM/Ollama call, trajectory collection, corpus collection or
training. Live runs need their own explicit decision.

*Overturned by:* a live-run decision that changes the policy or cap, or evidence (for example the
known OpenCores-header contamination risk, recorded in the plan) that the starting points or the
prompt design are unsuitable.

**D-52 — Pre-registered: exactly one live formal-repair feasibility pilot, on NSCC (A100), not the laptop.** 2026-09-30
User authorization. The pilot runs once, as the NSCC batch job `nscc/run_formal_repair_poc.pbs`
(1 GPU, 16 CPUs, 110 GB, 2 h, `personal-dave0015`, `normal` queue). Local work stays dry-run and
testing only.

*Pre-registered configuration:*
- **Run ID:** `qwen25coder7b-t0-poc-r1`.
- **Mutants:** the four accepted D-50 mutants (`OC26-mux4to1-CBP01`, `OC26-mux4to1-CINV01`,
  `OC22-gray2bin-OPSUB01`, `OC22-gray2bin-OBO01`).
- **Model:** `qwen2.5-coder:7b`, temperature `0.0`, one trial per mutant.
- **Policy:** the temporary cap of 3 repair attempts, with the D-51 terminal rules.
- **Command:** exactly
  `formal_repair_poc.py --live --run-id qwen25coder7b-t0-poc-r1 --trials 1 --model qwen2.5-coder:7b --temperature 0.0`.
  No retries, no other run ID, model, temperature or trial count.

*NSCC tool compatibility is validated in the same job, before any LLM call.* The job fails closed
unless each of these holds:
1. the checkout is clean (tracked files);
2. `python3`, `yosys`, `iverilog`, `vvp` and `ollama` are present;
3. the run ID has no existing output;
4. the gitignored golden and mutant inputs match the committed records byte for byte;
5. the 12-control formal gate (`formal_poc.py --runs 2`) passes on NSCC's own Yosys/Icarus. It
   runs in a temporary copy of the working tree, so its rewrite of
   `results/formal_poc/records.jsonl` cannot dirty the checkout;
6. `qwen2.5-coder:7b` is already installed.

*Purpose:* verify end-to-end repair-trajectory collection on the official venue, and inspect the
outcomes.

*What this pilot is not:* one four-mutant, one-trial feasibility run. It does **not** estimate model
quality or stopping-policy performance, compare policies, claim a solve rate, or produce training
data.

*No second run is authorized.* Any further live run, including a re-run after a failure, needs
review and a new decision.

*Overturned by:* failure of any preflight guard (the pilot then doesn't run, and the cause is
reviewed before anything else), or review of this pilot's outcome.

**D-53 — The D-52 pilot job failed at preflight with zero model calls; any retry needs an explicit decision.** 2026-09-30
The one D-52 job, `25637270.pbs101` (started 14:30, as reported), exited at the first preflight
step with `PREFLIGHT FAILED: not inside a git checkout`.

*What did not happen:* that step runs before `module load`, before any log or output directory is
created, before the formal gate, and before `ollama serve` starts. So:
- **zero model calls**, and no Ollama server;
- no formal gate on NSCC;
- no `config.json` or trajectory record;
- no `results/formal_repair_poc/` or `external_sources/formal_repair_poc/` directory for run ID
  `qwen25coder7b-t0-poc-r1`.

*What is known:* on the login node, the same clean checkout
(`/home/users/ntu/dave0015/verifiable-stopping-formal-pilot`, `/usr/bin/git` 2.43.7) passes
`git rev-parse --show-toplevel`. The live runner discards `git rev-parse`'s stderr, so the compute
node's actual git error was not captured. **The cause is unknown**, and no cause is assumed here.

*Next:* a separate read-only diagnostic, `nscc/diag_git_preflight.pbs`, has been prepared. It is
CPU-only, requests no GPU, and makes no Ollama, model or formal call. It prints the compute node's
identity, `PATH`, directory and `.git` ownership, the git version, the `safe.directory`
configuration, and the full stderr and exit code of `git rev-parse --show-toplevel` and
`git status`. It has not been submitted.

*Rule:* D-52's "no second run" stands. **Any retry of the live pilot needs an explicit decision.**
That includes:
- whether to change the live runner, for example to surface git's stderr;
- whether to reuse run ID `qwen25coder7b-t0-poc-r1`, which is possible because no output was
  created for it.

**D-54 — Cause of the D-52 preflight failure found: `/usr/bin` missing from the compute node's batch PATH. Fix prepared; no retry yet.** 2026-09-30
*Finding (from the user's NSCC investigation):* on the compute node, the batch PATH doesn't
include `/usr/bin`, so `git` (`/usr/bin/git` on the login node) wasn't found. The runner then
reported the misleading "not inside a git checkout".

*Fix, in `nscc/run_formal_repair_poc.pbs`:*
- Directly after `set -euo pipefail`, before *any* external command (the runner also calls `date`
  and `hostname` first), it runs `export PATH="${PATH:+$PATH:}/usr/bin:/bin"`. The directories are
  **appended**, so nothing already on the batch PATH, and nothing `module load`/`conda activate`
  adds later, changes precedence.
- Before the first git command, `command -v git` must succeed; otherwise the job fails with a
  clear "git is not on PATH even after adding /usr/bin and /bin" message.
- `git rev-parse` no longer discards its stderr.

*Diagnostic, in `nscc/diag_git_preflight.pbs`:* it now records which tools resolve on the batch
PATH before the fix, applies the **identical** line, records them again, and runs both git checks.
It exits 0 only if git resolves after the fix and both checks pass.

*Local evidence, simulated with a PATH lacking `/usr/bin` and `/bin`:*
- the committed runner reproduces `PREFLIGHT FAILED: not inside a git checkout` (and
  `hostname: command not found`);
- the fixed runner resolves git and proceeds to the next guard;
- the diagnostic reports "PATH fix CONFIRMED".

**Not yet shown on an NSCC compute node.**

*Status:* the runner fix and the diagnostic are committed together with this entry, so the NSCC
checkout receives both through `git pull`. Nothing has been copied to NSCC or submitted. Run ID
`qwen25coder7b-t0-poc-r1` is unchanged and still has no output. **D-53 stands: any retry of the
live pilot needs an explicit decision.** Suggested order:
1. pull on NSCC;
2. run the diagnostic on a compute node;
3. only then decide on a retry.

**D-55 — D-54 refuted: git is not usable in the default compute-node environment; the cause is not just a missing PATH entry. A live retry remains unauthorized.** 2026-09-30
*Evidence (reported from the committed `nscc/diag_git_preflight.pbs` on a compute node):* git was
not found before appending `/usr/bin:/bin`, **and still not found after**. Both git checks
(`rev-parse --show-toplevel`, `status --porcelain`) exited **127**, "command not found".

*Finding:* D-54's explanation, that git exists but `/usr/bin` was missing from the batch PATH, is
**refuted**. **git is not usable in the default compute-node environment** — not on the batch PATH,
and not after appending `/usr/bin:/bin` — although the login node has `/usr/bin/git` 2.43.7. This
is what stopped the D-52 job (`25637270.pbs101`, zero model calls, D-53). Whether the
Miniforge/`vlsi` environment or an NSCC module provides git is not yet known; that is what
`nscc/diag_git_env.pbs` determines.

*Consequences for the committed runner (`a123226`):*
- Its appended `/usr/bin:/bin` had no effect, so it is **removed** in the commit that records this
  entry. The explicit git-availability check and git's unsuppressed stderr stay.
- Its git checks run **before** `module load` / `conda activate`. So even if the runner's
  environment provides git, the runner would still fail as it stands.

Beyond removing that line, any change to the runner (for example moving the git checks after
environment activation) is a later decision.

*Next (prepared, not committed or submitted):* `nscc/diag_git_env.pbs`, CPU-only. It makes no
model, formal or mutation call, and installs or loads nothing beyond `miniforge3/25.3.1`. It:
- records the raw compute-node environment using shell builtins;
- looks for an NSCC git module (`module avail` / `module spider`) without loading one;
- loads the runner's exact environment (`module load miniforge3/25.3.1`, conda hook,
  `conda activate vlsi`);
- then checks whether git resolves, and runs `rev-parse` plus the clean-tracked `status`.

Possible remedies are **options, not decisions**, and none is taken:
- git from the runner's conda environment, if present, with the check moved after activation;
- an NSCC git module;
- verifying the clean checkout on the login node at submission time.

*Rule:* **a live retry remains unauthorized** (D-53). Run ID `qwen25coder7b-t0-poc-r1` is
unchanged and still has no output.

**D-56 — Use NSCC's explicit `git/2.39.2` module before provenance checks; confirm on a CPU node before retrying the live pilot.** 2026-10-01

*Evidence reported by the user:* diagnostic job `25639157.pbs101` loaded
`miniforge3/25.3.1` and activated `vlsi` successfully (exit 0), but Git remained unavailable and
both Git checks exited 127. Subsequently, `module avail git` on the login node listed
`git/2.39.2`. The unsupported `module spider` command is not used in the new check.

*Decision:* load exactly `git/2.39.2` in `nscc/run_formal_repair_poc.pbs` before its first Git
command. Preserve the clean-tracked-worktree rule and Git's stderr; check Git again after
Miniforge/`vlsi` activation so the Python harness inherits a working command. This is an
environment correction, with no changes to prompts, seeds, actions, attempt budgets or verifier
semantics. Correct the summary's control count to 12 total (2 modules × 3 controls × 2 runs).

*Confirmation:* the revised `nscc/diag_git_env.pbs` requests 1 CPU, 2 GB, 10 minutes and no GPU.
It loads the two exact modules, checks Git before and after conda activation, and requires a
clean tracked checkout. It also lists every required runner tool, including Yosys and Ollama,
and reports all missing tools in one result. Those checks are lookups only; it executes no
Ollama, model, formal-verification or mutation call and writes no tracked file. It does not dump
the full exported environment. `GIT MODULE CONFIRMED` proves only the Git checks; full readiness
requires `DIAGNOSTIC: READY` as well. Lookup success does not prove formal correctness or model
weights availability; the existing live formal gate and model check remain required.

*Status:* code prepared locally; compute-node confirmation is pending. No new NSCC job has been
submitted from this workspace. The user's request to fix NSCC authorizes this preparation and
the CPU check; it does not supersede D-53's requirement to review evidence before a live retry.
The live run ID remains `qwen25coder7b-t0-poc-r1`. Its directories must still be absent before
any explicit retry decision. Earlier diagnostic logs and the old NSCC checkout are preserved.

*What would overturn this:* the explicit module fails to load or Git fails after either
activation step on a compute node. Report that specific error rather than remove provenance
checks or silently run a different policy.

**D-57 — NSCC Git-module remedy confirmed; tool readiness still blocked only by missing Yosys.** 2026-10-04

*Evidence reported by the user:* CPU diagnostic `25678829.pbs101`, submitted from the pilot
checkout after updating to `302848b`, printed `GIT MODULE CONFIRMED`. It loaded `git/2.39.2`
and `miniforge3/25.3.1`, activated `vlsi`, resolved Git to `/app/apps/git/2.39.2/bin/git`, and
both repository discovery and clean tracked status exited 0. All listed runner tools resolved
except `yosys`; the final verdict was `DIAGNOSTIC: FAILED -- missing runner tools: yosys`.

*Conclusion:* the Git blocker is resolved in this tested compute-node environment, not just
on the login node. The repair pilot is not ready yet. No formal gate or model call happened in
this CPU diagnostic. Its pasted output is the current evidence; a full raw log has not been
copied into the local repository. D-56's selected module remains in the runner.

**D-58 — Select an isolated, exact conda-forge Yosys package for NSCC; preserve the existing `vlsi` environment.** 2026-10-04

*Evidence reported by the user:* `module avail yosys` listed no module. A conda-forge package
search on the NSCC login node listed Linux build `yosys=0.69=py311h8e178e3_0`.

*Selected setup:* create a NEW tool environment at
`/home/users/ntu/dave0015/.conda/envs/ureca-yosys-069` using only the conda-forge channel and
that exact version/build. Review a `conda create --dry-run` plan before installing. Check that
the target does not already exist; do not delete, replace, clone over or update an existing
environment. The existing `vlsi` environment, its Python and Icarus remain unchanged.

The two PBS scripts append this tool environment's `bin` directory after activating `vlsi`.
They do not activate the Yosys environment or source the OSS CAD Suite environment. A Yosys
that resolves to a different earlier PATH entry is refused. This is an environment-loading
change only: repair prompts, seeds, verifier logic, model, temperature and attempt cap stay
unchanged. No package is installed by either PBS script.

*Validation boundary:* the Linux conda package shares release number 0.69 with the laptop's
Homebrew installation, but its binary/build is different. No parity claim is made. Record
the actual `yosys -V` before formal judging. Require compute-node `DIAGNOSTIC: READY`, then
the existing 12-control formal gate and counterexample replay on NSCC tools before any model
call. Tool lookup is not a proof of runtime or verifier compatibility.

*Status:* installation and NSCC validation are pending. No new GPU job or live repair run has
been submitted from this workspace. D-53's evidence-review requirement before a live retry
remains; this setup does not authorize corpus collection, training or sequential equivalence.

*Local checks:* both PBS scripts pass `bash -n`; `git diff --check` passes; the documented
unittest runner passes all 301 tests. A local PATH smoke check confirms that appending a tool
directory retains the earlier Python selection while making Yosys available. None of these
checks establishes that the isolated Linux package can run on NSCC; that remains pending.

*What would overturn this:* the package cannot solve for NSCC's platform, Yosys cannot run
without changing `vlsi`, or the formal gate fails. Report that evidence and select a new pinned
route rather than relax the verifier gate or silently change package versions.

**D-59 — Isolated Yosys installation completed and login-node startup reported; verify compute-node startup before the live pilot.** 2026-10-04

*Evidence reported by the user:* the D-58 dry-run solved for the specified new prefix and
exact Yosys version/build, with all packages listed as NEW (74.8 MB of downloads). The user
then ran the installation and reported preparation, verification and execution of the conda
transaction as `done`. Calling the isolated binary by absolute path on the NSCC login node
returned this version string:

```text
Yosys 0.69+ (git sha1 9f09efcdb-dirty, Release, GNU /home/conda/feedstock_root/build_artifacts/bld/rattler-build_yosys_1788957625/build_env/bin/x86_64-conda-linux-gnu-c++ 15.3.0) [github.com/conda-forge/yosys-feedstock at main]
```

This records the package's reported build provenance, not the state of the research Git
checkout. It does not imply exact binary parity with the Homebrew tool or formal correctness.
The previous `vlsi` environment was not the target of this conda transaction.

*Next confirmation:* keep the existing CPU diagnostic and add one selected-binary `yosys -V`
startup check after all path/checkout checks. Nonzero exit refuses readiness and prints the
error; successful startup is reported alongside `DIAGNOSTIC: READY`. This executes no design
or proof, makes no model call, and preserves the existing live 12-control formal gate.

*Status:* compute-node startup and formal compatibility remain pending. No new GPU pilot,
corpus collection or training is authorized by this entry. D-53's live-retry review remains.

*Local checks:* PBS syntax and diff checks pass; all 301 unittest tests pass. Smoke tests of
the diagnostic's startup block confirm that nonzero `yosys -V` refuses readiness and exit 0
records its version before readiness. These are not NSCC compute-node evidence.

**D-60 — NSCC compute-node tool readiness and isolated Yosys startup confirmed; formal compatibility is still pending.** 2026-10-04

*Evidence reported by the user:* CPU diagnostic `25679008.pbs101`, submitted after pulling
`02abb3b`, printed `DIAGNOSTIC: READY -- clean checkout, all required tools found, Yosys
startup passed`. Module loading and `vlsi` activation exited 0. Git resolved to
`/app/apps/git/2.39.2/bin/git`; repository discovery and clean tracked status exited 0.
Python, Icarus and `vvp` remained in `vlsi`; Yosys resolved to the selected isolated
`ureca-yosys-069` environment. `yosys -V` exited 0 with the full version string recorded in
D-59. All required runner tools resolved.

*Boundary:* this CPU diagnostic did not run a formal proof, inspect model weights or call
the model. The evidence is the user's pasted compute-node output; the raw log has not been
copied to this local checkout. D-53's requirement to review one live retry remains. Before
reusing `qwen25coder7b-t0-poc-r1`, check that both output directories are still absent and
no duplicate pilot is active. Keep the live job's 12-control formal gate and model check.
No GPU pilot, corpus collection or training was submitted by this step.

**D-61 — Avoid a locally reproduced SIGPIPE in the live launcher's Icarus version logging.** 2026-10-04

*Evidence:* while reviewing the ready-to-submit launcher, executing its version pipeline
against local Icarus 13 under Bash `pipefail` returned exit **141**:
`IVERILOG_VER="$(iverilog -V 2>&1 | head -n 1)"`. `head` closes the pipe after one line;
Icarus still has verbose version/license output to write. Under the runner's `set -e`,
that logging step can abort before the formal gate or model call. This was reproduced
locally, not observed in an NSCC pilot.

*Correction:* capture the complete `iverilog -V` output first, refusing preflight on a
nonzero tool exit, then select the first line with Bash parameter expansion. No pipe is
closed early. This changes version telemetry only, not prompts, seeds, actions, model,
budgets, verdicts or tool selection. The user's ongoing request to fix NSCC governs this
launcher preparation; it does not broaden the D-52 experiment scope.

*Checks:* three tests execute the actual PBS block with a verbose fake tool, a tool that
fails, and a single-line tool. Also check the corrected block with real local Icarus,
PBS syntax, the full available unittest suite and whitespace. The baseline before this
change was 301 passing unittest tests. Actual post-change results are recorded in
`current_state.md`; no model calls are involved in these checks.

*Boundary:* this does not claim NSCC Icarus had already failed with SIGPIPE or that the
live formal gate now passes. No new GPU job has been submitted. Readiness needs no
repeat CPU lookup diagnostic solely for this logging correction; the existing formal
gate remains the runtime acceptance check in the explicitly approved narrow retry.

**D-62 — User-submitted narrow NSCC repair-pilot retry completed; two verified repairs, two invalid outputs, no stopping-performance claim.** 2026-10-04

*Submission and scope:* after CPU job `25679008.pbs101` passed readiness, the user pulled
`3f10e66`, reported an empty active-job listing, confirmed both run-ID directories absent,
and manually submitted the existing D-52 runner once as `25679126.pbs101`. This records the
human-executed narrow retry after D-53's evidence review, not an automatic retry or broader
experiment. Run ID, four mutants, one trial each, model, temperature and three-repair cap
were unchanged. No additional live run is authorized.

*Evidence:* the user's pasted job stdout reports a clean checkout at
`3f10e66d2d05616428c8f49c0105cf14b0a935e2`, host `x1000c0s2b0n0`, A100-SXM4-40GB,
Python 3.11.15, Icarus 13.0 and the isolated Yosys build recorded in D-59. All four starting
input hashes passed. The NSCC formal gate produced twelve records, repeat-consistent verdicts
and `GATE: PASSED` before model calls. Ollama listed `qwen2.5-coder:7b` with model ID
`dae161e27b0e`; the version command reported client 0.33.1 as a warning, not an independently
verified server version. Live execution ran from 15:42:05 to 15:42:24 +08, exited 0, and
reported 19 seconds.

*Outcomes:* both `gray2bin` mutants (`OPSUB01`, `OBO01`) were `SOLVED` on the first repair.
Both `mux4to1` mutants (`CBP01`, `CINV01`) terminated `MODEL_OUTPUT_INVALID` on the first
repair. There were four model calls, 1,849 input tokens and 626 output tokens (2,475 combined).
Twelve JSONL records comprise four known-mutant attempt-0 records, four model-attempt-1
records and four terminals. The initial records do not represent extra model calls.

*Evidence boundary:* the pasted stdout is user-reported evidence. The raw `config.json`,
`trajectories.jsonl`, prompts/responses and formal logs remain on NSCC and have not yet been
copied to or audited from this local checkout. The existing gate covers only the validated
two small combinational modules and their shipped configurations, not sequential RTL or
general tool equivalence. The invalid-output cause is not inferable from this summary:
the code uses that terminal label for extraction/name failure and forbidden interface or
parameter changes. Diagnose from records/responses before attributing the cause or changing
the policy. Exit 0 means the harness completed, not that all repairs were correct.

*Research interpretation:* this shows the live generation, formal verification and trajectory
logging path executing on NSCC, with two verified repairs. Four selected mutants of two tiny
modules are not a solve-rate benchmark or evidence of useful learned stopping. Every trial
ended at its first repair, so no multi-repair continuation benefit was demonstrated. Do not
use these outcomes to select a learned model or make a statistical improvement claim.

*Next action:* inspect invalid records/responses read-only and preserve/retrieve raw artifacts.
Do not overwrite or rerun this run ID. Any new live run or policy change needs a new scoped
decision. Corpus-scale collection and training have not started; the small stopping-effectiveness
evaluation requested by Yan Rui is still required before training.

**D-63 — Both live `mux4to1` rejections diagnosed: port indexing changed, and each response retained its original logic bug.** 2026-10-04

*Evidence:* following D-62, the user ran a read-only query of the remote trajectory JSONL and
pasted the two attempt-1 diagnostics, then printed and pasted each `response.txt`. Both
records report `candidate.extracted: true` and formal reason `interface_mismatch`. At WID=4,
reference data ports `i0`–`i3` and output `z` have width 4, offset 1; candidate ports have
width 4, offset 0. Direction, range direction and signedness match in the reported metadata.
The pasted sources explicitly change `[WID:1]` to `[WID-1:0]` in those declarations.

*Diagnosis:* the verifier's declared exact-interface guard correctly rejects the shifted
indices before constructing/running the SAT logic proof. This is not a compute-environment
failure, failed extraction, or evidence that the SAT solver returned a functional
counterexample for these particular candidates. The original immutable outcomes remain
`MODEL_OUTPUT_INVALID`.

Comparing the responses with the locally available pinned reference and mutation records:
- `CBP01` retains `s=01 -> i2`, `s=10 -> i1`, rather than the reference's `01 -> i1`, `10 -> i2`;
- `CINV01` retains `if (e)` rather than the reference's `if (!e)`.

These retained bugs are established by source inspection, not a fresh simulation/formal
experiment. Neither response repaired its original mutation merely while adopting different
port indexing. No repair verdict, training label, artifact, or historical outcome is rewritten.
The raw remote files have not been copied locally or hash-checked against these pasted
excerpts; actual live prompts/feedback remain to be inspected. The model's internal reason
for choosing these edits is unknown.

*Next:* inspect saved live counterexample feedback read-only. Then review a narrowly scoped
follow-up: explicitly preserve exact ranges in the prompt, and/or allow an interface
violation to consume a repair attempt and receive actionable feedback while retaining a
fixed total cap. These are options, not selected implementations, and neither is assumed
to solve the logic bugs. Keep the strict verifier contract; do not automatically patch
model outputs or feed golden source/mutation answers into repair prompts. A prompt/policy
change would require recorded configuration changes and a fresh immutable run ID.

No model was called, no candidate was modified, and no new NSCC job was submitted during
this diagnosis. No corpus-scale collection or training is authorized. The first pilot
contains no multi-repair trajectory, so it cannot yet demonstrate the value of continuing.

**D-64 — One four-mutant follow-up prepared: a fixed starting-module interface in every prompt, and interface mismatches retried inside the same cap of 3. Not submitted.** 2026-10-04

*Authorization and scope:* the user approved (2026-10-04) implementing these two changes and
preparing **one** four-mutant NSCC follow-up. Preparation only. Nothing has been copied to NSCC or
submitted; submission is the user's step. No extra trials, models, temperatures, corpus collection,
training, or stopping-performance claim is authorized by this entry.

*Evidence that motivated it:* D-63 established that both `mux4to1` attempt-1 responses changed
`[WID:1]` to `[WID-1:0]` and kept their original bug. The user then printed the live feedback that
had been sent with the `CINV01` attempt-1 prompt: compile OK, not equivalent, counterexample
`e=0, i0=0001, s=00`, `z` expected `0000` and got `0001`. The failing input and expected output
therefore reached the model; the response still kept `if (e)`. Under the r1 policy an interface
violation was terminal (`MODEL_OUTPUT_INVALID` at attempt 1), so attempts 2 and 3 were never used
and we do not know whether further feedback would have recovered either case.

*What changed (`verilog_eval_demo/formal_repair_poc.py`):*
- **Prompt `fixed-starting-interface/v1`.** Every prompt now carries a fixed interface contract —
  exact port directions, widths, bit indices, signedness and parameters — derived **only** from the
  starting mutant's own attempt-0 elaboration (`make_interface_contract`), never from the reference
  and never re-derived from a model-generated candidate. The contract is frozen for the whole trial,
  written to `<mutation>/trial<k>/interface_contract.json`, and hashed into every record as
  `interface_contract_sha256`. A trial whose starting mutant yields no contract is refused rather
  than run with a weaker prompt.
- **Policy `bounded-interface-retry/v1`.** An `interface_mismatch` now consumes an attempt and is
  fed back as a diagnostic, and the loop continues **within the same total cap of 3**. If the final
  attempt is still mismatched the trial ends `MODEL_OUTPUT_INVALID`, as before. `parameter_mismatch`,
  unextractable output and every other verifier `UNKNOWN` keep their previous terminal behaviour.
- **Record schema `formal_repair_poc/v2`** (adds `interface_contract_sha256`), config schema v2.
- **The verifier is unchanged and stays strict.** No candidate is auto-patched; no golden source,
  mutation ID, category, description or original edit enters a prompt.

*Launcher:* `nscc/run_formal_repair_followup.pbs` sets run ID `qwen25coder7b-t0-poc-r2` and
delegates to the shared `nscc/run_formal_repair_poc.pbs`, which now pins the record schema to the
run ID (r1 -> v1, r2 -> v2) and refuses any other run ID. r1's results are preserved untouched; r2
writes to new exclusive directories. Same resources, same fail-closed preflight and formal gate.

*Verification:* `test_formal_repair_poc.py` and `test_nscc_runner_versions.py` pass. The two
real-tool integration tests are skipped wherever yosys/iverilog are absent, so they were run
separately against real tools (Yosys 0.33, Icarus 12.0 — **older than NSCC's 0.69 / 13.0**): 50
tests, 0 skipped, all passing, including the scripted sequence *changed indices rejected -> retry
with diagnostic -> remaining logic bug found by a replay-confirmed counterexample -> correct repair
accepted at attempt 3*. That validates the plumbing with a scripted model. It says nothing about
whether Qwen recovers live.

*How r2 must be read — fixed before it runs:*
1. **r2 is not "r1 plus retries".** The prompt changed for all four mutants, including the two
   `gray2bin` cases that were `SOLVED` in r1. They can regress. A regression there is a prompt
   effect and is reported as one.
2. **The cap is tight for a case that drifts.** On an interface-mismatch retry the equivalence proof
   is not run, so the next prompt carries the interface diagnostic but **no functional
   counterexample**. A mutant whose attempt 1 both drifts and keeps its bug — which is what r1 saw
   for both `mux4to1` cases — needs attempt 2 to restore the interface and attempt 3 to fix the
   logic, with nothing to spare. A failure in r2 is therefore **ambiguous between "the model cannot
   recover" and "three attempts is too few"**, and must not be read as the former.
3. **Seeds.** The seed formula excludes the run ID, so r2's attempt-1 seeds equal r1's. A different
   attempt-1 output is attributable to the prompt change — subject to D-34: inference is not
   bit-deterministic at temperature 0, so one run cannot separate the two cleanly.
4. **n = 4 mutants, one trial, one model, temperature 0.** No solve rate, no model-quality estimate,
   no evidence about a learned stopping method.

*Known bounded exception to prompt isolation:* the interface diagnostic appended to feedback is the
verifier's own error string, which quotes the **reference's** port metadata alongside the
candidate's. For these four mutants it reveals nothing the fixed contract does not already state —
every D-50 mutation is logic-only, so reference interface = starting-mutant interface — and it is
port metadata, not source. It is nonetheless reference-derived text in a prompt, which the fixed
contract was specifically built to avoid. **Before any corpus-scale use**, the diagnostic should be
rebuilt as *fixed contract vs candidate* so that no reference-derived value reaches a prompt even in
principle. Not changed here: it would alter the reviewed prompt immediately before the run.

*Overturned by:* a mutation that changes the interface entering the pilot set (the exception above
would then leak real information); or evidence that the contract differs from the reference
interface for any accepted mutant.

**D-65 — Follow-up `r2` completed: one verified repair instead of two; the fixed-interface prompt introduced compile failures. No stopping-performance claim.** 2026-10-04

*Run (user-submitted, user-reported):* NSCC job `25679534.pbs101` at commit `1ab6997`, A100,
Yosys 0.69, Icarus 13.0, `qwen2.5-coder:7b`, temperature 0.0, run ID `qwen25coder7b-t0-poc-r2`.
Formal gate PASSED (12 controls). Live run exit 0 after 28 s. 19 records: 4 initial, 11 repair,
4 terminal. Tokens: input 6,639, output 1,696. Raw artifacts remain on NSCC; nothing below has
been hash-checked against them locally.

| Mutant | r1 (D-62) | r2 terminal | r2 attempts 1 -> 2 -> 3 |
|---|---|---|---|
| `OC26-mux4to1-CBP01` | `MODEL_OUTPUT_INVALID`, 1 | `MODEL_OUTPUT_INVALID`, 3 | interface mismatch -> compile failure -> interface mismatch |
| `OC26-mux4to1-CINV01` | `MODEL_OUTPUT_INVALID`, 1 | `MODEL_OUTPUT_INVALID`, 3 | interface mismatch -> compile failure -> interface mismatch |
| `OC22-gray2bin-OPSUB01` | `SOLVED`, 1 | `REPAIR_BUDGET_EXHAUSTED`, 3 | compile failure -> counterexample -> compile failure |
| `OC22-gray2bin-OBO01` | `SOLVED`, 1 | `SOLVED`, 2 | compile failure -> equivalent |

*What the run shows:*
- The retry plumbing works live: interface mismatches consumed attempts and were retried inside
  the cap, and compile failures fed the next attempt, as designed.
- **5 of 11 repair attempts failed to compile; in r1 it was 0 of 4.** Both `gray2bin` attempt-1
  calls, which produced verified repairs in r1, failed to compile in r2.
- Neither `mux4to1` case produced a compiling candidate with the fixed port ranges in any attempt,
  so the SAT logic proof never ran for them in r2. Stating the exact ranges in the prompt and
  feeding the mismatch back did not stop the model re-indexing the ports.

*Diagnosis of one compile failure (source inspection):* the user printed the `OBO01` attempt-1
response. The starting mutant declares `output [lpm_size-1:0] bin;`, `input [lpm_size-1:0] gray;`
and, on a separate line, `reg [lpm_size-1:0] bin;`. The response keeps the first two and **drops
the `reg` line** while still assigning `bin` inside an `always` block, which is not legal Verilog.
The r2 prompt's interface contract renders the ports inside a `verilog` code block as
`output [3:0] bin;` / `input [3:0] gray;` — port direction and range only, with no `reg`. The
response's declarations have exactly that shape. The compiler's own message for this attempt was
not captured in what the user pasted, and the other four compile failures have not been inspected.

*Reading, within the limits D-64 fixed in advance:*
- This is the regression D-64 item 1 named: the prompt changed for all four mutants and the two
  previously solved cases got harder. The contract block is the only prompt change and the one
  inspected failure mirrors its form, so it is the **likely** cause. It is not established: one
  trial at temperature 0 cannot separate a prompt effect from run-to-run variation (D-34), and the
  model's reason for dropping the line is unknown.
- For `mux4to1`, D-64 item 2 applies: the outcome does not show the model "cannot recover".
- n = 4 mutants, one trial. No solve rate, no model-quality estimate, nothing about learned stopping.

*Review miss, recorded plainly:* the contract block was reviewed before submission (D-64) and the
review did not notice that it presents `reg`-less declarations in a form the model could take as
the module's complete declaration list. The scripted-model integration tests could not have caught
it; only a live model reveals how a prompt is read.

*Historical outcomes are not rewritten.* r1 and r2 both stand as recorded. No run is authorized by
this entry.

*Open decision (the user's):* either (a) one further narrowly scoped prompt revision — express the
fixed interface as prose rather than a code block, and say that it constrains port ranges only and
that existing `reg`/`wire` declarations must be kept — under a new prompt version and a fresh run
ID; or (b) stop revising the prompt on four mutants, treat end-to-end trajectory collection as
demonstrated, and move to the corpus-design question. Three prompt variants tuned on n = 4 would be
overfitting a pilot, so (a) is at most one more run.

**D-66 — One final prompt revision `r3` prepared: the fixed interface as prose, and mismatch feedback built from the contract. Not submitted. No `r4`.** 2026-10-04

*Authorization, stated exactly:* D-65 put two options to the user — (a) one more narrowly scoped
prompt revision, or (b) stop revising and move to corpus design — with (a) recommended. The user
replied "what next" without naming an option. Preparation of (a) proceeded on that basis. It is
preparation only: nothing is copied to NSCC or submitted, and submitting `r3` remains the user's
explicit step. If the user prefers (b), this commit is simply not run.

*What changed (`verilog_eval_demo/formal_repair_poc.py`, prompt `fixed-starting-interface/v2`):*
- **The contract is prose, not a code block.** D-65: `output [3:0] bin;` lines inside a `verilog`
  block read as the module's complete declaration list, and a live response reproduced that shape
  and dropped a needed `reg`. Ports are now listed as `- bin: output, 4 bits, bit indices [3:0]`,
  followed by a sentence saying the list fixes ports only, is not the declaration list, that
  `reg`/`wire` lines must be kept, and that a parameterised range is fine when it evaluates to the
  stated indices. The requirements block says the same.
- **Interface-mismatch feedback is a per-port diff of the candidate against the fixed contract**
  (`describe_interface_violation`), e.g. `- i0: required input, 4 bits, bit indices [4:1]; your
  candidate declares input, 4 bits, bit indices [3:0]`, plus missing and extra ports. The verifier's
  own error string is no longer placed in any prompt. **This closes the D-64 isolation exception:**
  no reference-derived value now reaches a prompt, even in principle.
- Unchanged: the contract's source (starting mutant's attempt-0 elaboration only), the retry
  policy `bounded-interface-retry/v1`, the cap of 3, record schema `formal_repair_poc/v2`, the seed
  formula, and the verifier.

*Launcher:* `nscc/run_formal_repair_r3.pbs` sets run ID `qwen25coder7b-t0-poc-r3` and delegates to
the shared launcher. Because r2 and r3 share a record schema but not a prompt, the shared launcher
now also pins the **prompt version** to the run ID (r2 -> v1, r3 -> v2) and refuses a mismatch. r1
and r2 results are preserved.

*Verification:* full suite 315 passed, 15 skipped where yosys/iverilog are absent. Against real
tools (Yosys 0.33, Icarus 12.0 — older than NSCC's 0.69 / 13.0): `test_formal_repair_poc.py` 53
tests, 0 skipped, passing. Additionally the real pilot inputs were exercised: the pinned `mux4to1`
reference and the `CBP01` mutant give a replay-confirmed counterexample; the contract derived from
the mutant lists `i0`-`i3` and `z` at `[4:1]`; a candidate re-indexed to `[WID-1:0]`, as the live
model produced, is rejected `interface_mismatch` and yields the five-line per-port diff with no
reference text. A scripted model, again: plumbing, not live recovery.

*How r3 must be read — fixed before it runs:*
1. **r3 changes two things relative to r2** (contract rendering, mismatch feedback). They cannot be
   separated by this run and no attempt will be made to.
2. **The comparison that matters is with r1, on `gray2bin`.** r1 solved both at attempt 1 with no
   interface contract at all. If either `gray2bin` attempt-1 call again fails to compile, the
   interface contract is costing more than it buys for this model and the r1 prompt (with the retry
   policy) becomes the default for corpus work.
3. **`mux4to1` remains the hard case.** If the ports are still re-indexed with the difference
   spelled out per port, that is a property of this model on this module, recorded as such. D-64
   item 2 still applies: an unsolved outcome is ambiguous between "cannot recover" and "three
   attempts is too few".
4. **n = 4 mutants, one trial, temperature 0** (D-34: not bit-deterministic). No solve rate, no
   model-quality estimate, nothing about learned stopping.

*Stop rule:* **there is no `r4`.** Whatever r3 shows, prompt revision on these four mutants ends
here; a third variant tuned on n = 4 would be fitting a pilot. The prompt for corpus work is then
chosen from the r1/r2/r3 record with that limitation stated, and the next work item is corpus
design.

**D-67 — Final revision `r3` completed: both `gray2bin` repairs verified at attempt 1 again; both `mux4to1` cases reached the logic proof and stayed wrong. Prompt revision on these four mutants ends.** 2026-10-04

*Run (user-submitted, user-reported):* NSCC job `25679760.pbs101` at commit `117921e`, run ID
`qwen25coder7b-t0-poc-r3`, prompt `fixed-starting-interface/v2`, `qwen2.5-coder:7b`, temperature
0.0. 16 records: 4 initial, 8 repair, 4 terminal. Tokens: input 5,863, output 1,412. **The user's
paste began partway through the end-of-job summary, so the formal-gate line and the live-run exit
code for this job have not been seen**; the presence of a complete summary and four terminal records
is consistent with a normal exit but does not establish it. Raw artifacts remain on NSCC.

| Mutant | r1 | r2 | r3 terminal | r3 attempts 1 -> 2 -> 3 |
|---|---|---|---|---|
| `OC22-gray2bin-OPSUB01` | `SOLVED`, 1 | `REPAIR_BUDGET_EXHAUSTED`, 3 | `SOLVED`, 1 | equivalent |
| `OC22-gray2bin-OBO01` | `SOLVED`, 1 | `SOLVED`, 2 | `SOLVED`, 1 | equivalent |
| `OC26-mux4to1-CBP01` | `MODEL_OUTPUT_INVALID`, 1 | `MODEL_OUTPUT_INVALID`, 3 | `REPAIR_BUDGET_EXHAUSTED`, 3 | interface mismatch -> counterexample -> counterexample |
| `OC26-mux4to1-CINV01` | `MODEL_OUTPUT_INVALID`, 1 | `MODEL_OUTPUT_INVALID`, 3 | `REPAIR_BUDGET_EXHAUSTED`, 3 | counterexample -> interface mismatch -> counterexample |

*Read against D-66, as fixed in advance:*
- **Item 2, the `gray2bin` test: met.** Both attempt-1 calls compiled and were proven equivalent,
  as in r1. **0 of 8 r3 repair attempts failed to compile** (r2: 5 of 11; r1: 0 of 4). The prose
  contract does not reproduce the r2 regression in this run.
- **Item 3, `mux4to1`:** the fixed port ranges were kept in 4 of 6 attempts (r2: 0 of 6 compiling
  candidates kept them), so for the first time since attempt 0 the SAT proof ran on model output
  for these mutants — four times — and returned a counterexample each time. The model now mostly
  keeps the interface and still does not repair either bug within three attempts. Per D-64 item 2
  this remains ambiguous between "cannot recover" and "three attempts is too few"; what r3 removes
  is the earlier uncertainty about whether the interface guard was hiding correct repairs. It was not,
  in these attempts.
- **Item 1:** r3 changed contract rendering and mismatch feedback together; nothing here says
  which mattered.
- **Item 4:** n = 4 mutants, one trial, temperature 0 (D-34). No solve rate, no model-quality
  estimate, nothing about learned stopping. The r2 -> r3 difference is one observation per prompt.

*Decision:* the D-66 stop rule applies — **no `r4`**. Prompt `fixed-starting-interface/v2` with
policy `bounded-interface-retry/v1` is the working default for corpus design: it is the only variant
that both retries interface drift and did not break compilation, and it carries no reference-derived
text. That choice rests on four mutants and one trial each and is to be re-examined on the first
larger batch rather than treated as validated.

*What the three pilots established, and nothing more:* the NSCC pipeline — pinned inputs, formal
gate, live model, strict verifier, retries, immutable per-run records — runs end to end; and the
four mutants split into two the model repairs immediately and two it does not repair in three
attempts. A corpus needs both kinds of trajectory.

*Next:* corpus design (D-46/D-47): how many modules and mutants, which mutation operators, the
held-out problem split, and the attempt cap. Not started. Corpus-scale collection and training
remain unauthorized.

**D-68 — Supervisor direction: build the full measuring setup first, shake it out on the 30 calibration problems, freeze it, then run the full benchmark through it for the baseline.** 2026-10-04
Direction from Yan Rui, reported by the user from messages dated 2026-10-02 and 2026-10-04:
- the measuring setup is built **before** any model is trained, and must be built **full scale** —
  only the set of problems it is exercised on may be reduced;
- the reduced subset is for shaking out the whole evaluation harness; **after it is frozen, the full
  benchmark is run through it to obtain the baseline**;
- the 30 VerilogEval calibration problems (`subset30.json`) may serve as that reduced subset. They
  are already excluded from the final learned-model evaluation set (protocol §2.1), and this use is
  development of the evaluator and replay of simple stopping rules — not model training.
*Consequence for ordering:* the stopping-evaluation setup (`docs/stopping_evaluation_setup_plan.md`,
DRAFT) precedes the training-corpus work (`docs/corpus_design_plan.md`, DRAFT). Neither is
authorized to be built by this entry; it records direction and order.
*Scope first:* the learned controller changes **stopping only**, with escalation unchanged, so its
effect can be isolated (user's stated plan; not contradicted by the supervisor).
*Assumption recorded, not confirmed:* "full benchmark" is read as all 156 VerilogEval problems, the
only suite the harness runs today.
*What does not change:* `baseline-v1`, the k = 3 protocol (D-43), and D-46's rule that VerilogEval,
CVDP and ResBench are never training sources.

**D-69 — Stage 1 of the stopping-evaluation setup built: metrics, replay, recovery check and prediction scoring; the replay engine reproduces every recorded baseline stop.** 2026-10-04
*Authorization:* the user approved building after reviewing `docs/stopping_evaluation_setup_plan.md`
("ok lets build"), following D-68. Scope taken: Stage 1 only.

*Built:* `verilog_eval_demo/stopping_eval.py` — read-only; it calls no model, runs no verifier and
writes into no results directory.
- **A. Metrics:** verified solves, total tokens including unsolved problems, pooled tokens per
  verified solve, terminal-reason counts, and a paired comparison naming the baseline solves lost.
- **B. Replay:** applies a stopping rule to a completed run. The rule is consulted after each
  non-passing candidate and receives only the candidates evaluated so far. A rule more permissive
  than the reference's own saturation setting is refused, because replay cannot evaluate continuing
  past where the reference stopped. Rules provided: `saturation(n)`, `fixed_budget(n)`,
  `stop_on_duplicate`, and `reference`.
- **C. Recovery check:** for each unsuccessful stop, what the reference's recorded continuation did —
  recovered (with the candidates and tokens it took), not recovered within the recorded
  continuation, or *needs a live probe* where the stop coincides with the reference's own end. The
  live probe itself is not built; it needs the harness and belongs with part E.
- **D. Prediction scoring:** Brier score beside the always-base-rate and always-zero floors, and a
  reliability table. Decision states are labelled by the observed continuation of the run that
  produced them.

*Verification:* `tests/test_stopping_eval.py`, 18 tests against a four-problem hand-made run whose
answers are worked out by hand in the test file's header — tokens, stops, lost solves, recovery
costs, labels, and known predictors (oracle 0.0, base rate 0.16, confidently wrong 1.0). Full suite
333 passed, 15 skipped.

*Self-check on real data:* replaying each run's own `saturation(5)` rule reproduced **every**
recorded stop, solve, candidate count and token total on all six 30-problem runs on disk (the four
frozen-condition runs and the threshold-1 and threshold-3 arms; 180 problem-runs). This is the
Stage 2 gate, met early as verification of Stage 1. **The Stage 2 replay report — the token/solve
trade-off for the simple rules — has not been produced.**

*Finding — earlier token totals omit some calls.* Every token total reported so far (D-33, D-38,
D-42 and their documents) summed model calls on evaluated candidates only. Generation calls made
after the last evaluated candidate that never yielded a novel one — recorded in the terminal
record's `failed_generation` — were not counted. Measured: **3,148 to 8,242 tokens per run, 0.8% to
2.7%**. The evaluator counts them and reports the two parts separately; its "evaluated candidates"
figure matches each previously published total exactly (358,433; 375,884; 347,547; 357,811;
355,304; 299,417). Including them does not change the threshold ordering of D-33 (tokens per solve
23,897 / 21,568 / 18,096 for thresholds 1 / 2 / 3). Historical documents are not rewritten; from
here on, totals are stated with both parts.

*Not done, not authorized:* Stage 2's report, part E (live matched comparison and live probe), the
freeze, and the full-benchmark baseline.

**D-70 — Stage 2 replay on the development problems: a five-candidate cap saves 42.7% of tokens for 3 of 66 solves; the simple-rule frontier, not only `baseline-v1`, is what a learned rule must beat.** 2026-10-04
*Authorization:* the user asked for the next step after D-69 ("next step"). Read-only analysis of
runs already on disk; no model call, no GPU time.

*Result* (`docs/stopping_replay_results.md`), four runs of the frozen condition on the 30 calibration
problems, pooled: the baseline solved 66/120 for 1,462,432 tokens, **85.2% of them on problem-runs
never solved**; 63 of 66 solves arrived within five candidates.

| Rule | Solved | Tokens saved | Solves lost |
|---|---|---|---|
| baseline (5 non-improving) | 66/120 | — | — |
| 4 non-improving | 64/120 | 24.8% | 2 |
| at most 5 candidates | 63/120 | 42.7% | 3 |
| 3 non-improving | 58/120 | 39.0% | 8 |
| at most 3 candidates | 54/120 | 65.7% | 12 |

What the baseline spent beyond the fifth candidate, 625,184 tokens, bought 3 solves — about 208,000
tokens each, against 13,290 per solve up to that point. Under the five-candidate cap the runs solve
16, 15, 16, 16 against the baseline's own 17, 17, 16, 16, i.e. a loss the size of its run-to-run
variation (D-38).

*Consequence for the project:* on these runs a plain candidate cap saves more and loses fewer solves
than the stricter improvement-aware rules. A learned stop rule therefore has to beat the
**simple-rule frontier**, and the simple rules are to be carried as comparison arms of their own in
the eventual evaluation, alongside `baseline-v1`.

*What this is not:* an evaluation result. These are the development problems; the four runs share
problems and base seed, so no significance is claimed; choosing a rule from this table is tuning on
it and needs live confirmation on other problems with three matched repeats (D-43). Replay cannot
test continuing past the baseline's own stop: all 54 of the baseline's unsuccessful stops are marked
"needs a live probe", which is not built.

*Not done, not authorized:* part E (live comparison and probe), the freeze, the full-benchmark
baseline.

**D-71 — A long reference run on the development problems, so the setup can measure past the baseline's stop. Prepared; one repeat authorized; not yet run.** 2026-10-04
*Direction:* Yan Rui, 2026-10-04, reported by the user: measuring must go beyond the baseline's
give-up point — it is not enough to record whether a problem succeeded or failed by then. The user
then asked to run it ("ok lets run it").

*Gap this closes:* replay only cuts runs shorter (D-69). Every run on disk ends where `baseline-v1`
ends, so all 54 of the baseline's unsuccessful stops in D-70 were "needs a live probe".

*What is run:* `nscc/run_ace_longrun.pbs` — the 30 calibration problems under `baseline-v1` with one
change: the give-up rule is off. A problem ends on verifier PASS, the hard cap of 20 evaluated
candidates, or action exhaustion. Expressed with existing flags (`--termination fixed
--termination-n 20 --hard-cap 20`); **no harness code changed**, `run_escalation_loop.py` and the
`ace/` package untouched. Output under `results/ace/longrun/`. One repeat by default
(`qsub -v REPEATS=3` for up to three).

*Why it still measures the baseline:* the termination policy decides when to stop and never which
action comes next, so a long run's opening candidates are what `baseline-v1` produces, and cutting it
with saturation(5) recovers the baseline. Verified end to end through the real loop with a scripted
model (`tests/test_longrun_end_to_end.py`): the cut equals a live saturation(5) run in solve, stop
candidate, tokens and action sequence, for never-solved, late-solved and early-solved scripts.

*Report:* `stopping_eval.py longrun RUN_ROOT` — long-run totals; the baseline cut; for each of the
baseline's unsuccessful stops whether the continuation solved it, at what further cost, or spent
tokens without a solve; and every rule (now including ones longer than the baseline: saturation 6,
8, 10 and caps of 8, 10, 15) against the baseline cut, with solves lost **and gained**. It refuses a
run that is not longer than the baseline. 5 tests on a hand-worked long run, 4 end-to-end; suite 349
run, 15 skipped (no EDA tools on the laptop VM).

*Limits, stated in advance:* development problems, so not an evaluation result. One repeat is one
sample of a process that varies run to run (D-38); no comparison is reported from it (D-43). "Still
unsolved at 20" does not mean unsolvable. Action exhaustion can still end a problem early; those
stops stay "nothing recorded after". Cost estimate, not a measurement: roughly two to three times a
baseline run, i.e. 35-50 minutes on the A100.

*Not done, not authorized:* the live two-rule comparison (part E), the freeze, the full-benchmark
baseline, corpus collection, training.

**D-72 — Long reference run COMPLETED on the development problems (first repeat): 2 of the baseline's 12 give-ups solve later, for 32,474 tokens; the other continuations cost 423,058 tokens without a solve.** 2026-10-04
*Run:* NSCC job `25680423.pbs101` at `9bd19a6`, `nscc/run_ace_longrun.pbs`, one repeat, 1,522 s, clean end (user-reported). Output `results/ace/longrun/longrun_20261004T181353_seed0_reset2/rep_1` on NSCC.

*Result* (`docs/stopping_longrun_results.md`): long run 20/30 solved, 792,445 tokens, 258 candidates; baseline cut 18/30, 336,913 tokens, 127 candidates. Late solves: `Prob075_counter_2bc` (stop at 6, solved at 7, 1,000 tokens) and `Prob079_fsm3onehot` (stop at 7, solved at 18, 31,474 tokens); 9 still unsolved at the cap; 1 with nothing recorded after.

*What this is not:* an evaluation result. Development problems, one repeat.

**D-73 — Supervisor direction: baseline runs are recorded as long runs.** 2026-10-04
*Direction:* Yan Rui, 2026-10-04 17:55 SGT, in reply to the user's description ("for the baseline runs i let the agent keep going past where it would normally give up (up to the 20-try cap), so we can see what stopping early would have missed"): "Yup can", "Build it out and let it run", "Then in the meantime do ur lit reviews see all the SOTAs in this area and how they do the evaluations".

*Consequence:* the open question "record the full-benchmark baseline as long runs too?" is answered yes. The D-68 order (shake out on the 30 problems, freeze, then the full benchmark) is unchanged. A first-pass literature review of how current work evaluates stopping was started the same day.

*Not authorized by this entry:* starting any remaining stage.

**D-74 — Three further repeats of the long reference run: authorized, one submission cancelled by mistake, then COMPLETED. Pooled over four runs: 9 of 49 give-ups solve later for 167,468 tokens; 36 never solve and cost 1,673,117.** 2026-10-04
*Authorization:* the user ("ok lets submit"), after the first report was read.

*Jobs:* `25681159.pbs101` (`qsub -v REPEATS=3`) was cancelled by the user by mistake after about 7 minutes; its partial output folder is not a result and has not been inspected. Resubmitted as `25681205.pbs101`: three repeats, 4,691 s, clean end, output `results/ace/longrun/longrun_20261004T195108_seed0_reset2/rep_{1,2,3}`.

*Result* (`docs/stopping_longrun_results.md`): every long run solved 20/30 and ended the same way (20 pass, 9 hard cap, 1 action exhaustion). Baseline cuts 18, 18, 17, 18. Pooled over the four runs: long runs 80/120 for 3,238,237 tokens; baseline cut 71/120 for 1,397,652; 56.8% of long-run tokens are spent after the baseline's stop. `Prob075` and `Prob079` recover in all four runs; `Prob028` in one. saturation(6) reaches 75/120 for 15.7% more tokens; a cap of 5 candidates reaches 59/120 for 32.1% fewer.

*What this is not:* an evaluation result. The four runs share problems and base seed; no significance is claimed; no rule is selected.

**D-75 — The September reference runs (schema v2) and the current runs (schema v3) are NOT comparable: first candidates differ systematically. The claim that they remain policy-comparable is withdrawn.** 2026-10-04
*Trigger:* a cap of 5 candidates lost 3 of 66 solves in D-70 but 12 of 71 on the long runs.

*Evidence* (read-only queries on NSCC, run by the user): comparing September `repeatability/…/rep_1` with `longrun_20261004T195108/rep_1`, candidate code diverges on 16 of 30 problems, on four at the first candidate. For `Prob100`, `Prob102` and `Prob139`, all six September runs on disk share one first-candidate hash and all four long runs share another. For `Prob149`, September gives two hashes and the long runs a third. `Prob100` candidate 1: same model, seed 607718075, temperature 0.0, 272 input tokens in both; 285 output tokens then, 286 now. Both job logs report Ollama 0.33.1.

*Reading:* candidates are counted consistently, so the evaluator is not at fault. The outputs changed between schema v2 and v3. The D-44 generation cap is the known change in the request and the likely cause; this is not shown.

*Consequences:* (1) `current_state.md`'s statement that v2 and v3 runs remain policy-comparable is withdrawn. (2) D-33 (threshold calibration), D-38 (noise floor) and D-70 (replay table) describe the system before the `baseline-v1` tag; the long runs of D-72 and D-74 are the first measurements of the tagged baseline. Those earlier entries are not rewritten. (3) Old and new runs are not pooled; the long runs are the reference from here on. (4) Whether the D-38 noise floor still holds for the current system is unmeasured.

*Not done, not authorized:* a controlled test of the cause (needs model calls), re-measuring the noise floor, the live two-rule comparison, the freeze, the full-benchmark baseline, corpus collection, training.

**D-76 — Checker feasibility audit built and unit-tested: independent Icarus differential simulation against the unchanged Yosys formal verifier. Not run.** 2026-10-12
*Authorization:* user request to build the first bounded Yosys + Icarus checker audit (no model calls, installs, NSCC jobs, commits or pushes).

*Built:* `verilog_eval_demo/diff_sim.py`, a reference-versus-candidate testbench generator that shares no code with `formal_equivalence.py` (renamed copies compiled together, seeded vectors, `!==` comparison, reference-against-itself self-check, explicit unknown reasons); `verilog_eval_demo/checker_audit.py`, which runs, per pair, random simulation (4/16/64/256 vectors × seeds 1-3), then exhaustive simulation, then `check_equivalence()` unchanged, then counterexample-directed simulation kept separate. Ten pairs (6 formal-PoC controls, 4 accepted mutants; 8 distinct files), pinned to the committed records. Immutable per-run output under `results/checker_audit/<run-id>/`. Plan and limits: `docs/checker_audit.md`.

*Verification:* 32 new tests (26 tool-free, 6 Icarus tests skipped where Icarus is absent). Full suite on the desktop VM: 381 run, 21 skipped, OK.

*Not run:* neither agent environment has Yosys or Icarus, and no install was authorized. The generated testbench has not been compiled by a real Icarus yet. The run is one laptop command (`docs/checker_audit.md` §5).

*Does not decide:* the success definition, the full-corpus checker, or which checker features enter the stopping model.
*Overturned by:* the real-tool tests failing, or the audit showing simulation reporting a difference on a proven-equivalent pair.

**D-77 — Checker audit `audit-r1` run on the laptop: exhaustive Icarus and Yosys agree on all 10 pairs; 4-vector random simulation missed one distinct bug.** 2026-10-12
*Run (user-run, user-reported, records in `results/checker_audit/audit-r1/`):* Yosys 0.69+post (Homebrew), Icarus 13.0, macOS 15.5; 33 targeted tests passed after the D-76 follow-up fix for Icarus 13's port-width warning wording ("expects N bit(s), given M"). Formal: 4 EQUIVALENT, 6 COUNTEREXAMPLE, matching every expected answer. Exhaustive simulation agreed with formal on all 10; every Yosys witness reproduced in the diff-sim harness. Random simulation: at 4 vectors, seed 1 missed the `mux4to1` s=01/s=10 swap (2 records, one distinct file); from 16 vectors on, no miss. No unknowns.
*Reading:* a narrow checker pipeline works on two small combinational modules and single-edit bugs. Small random budgets can pass a wrong candidate. No claim about other modules, model-written candidates or stopping.

**D-78 — GBT first; external-RTL trajectory adapter built; first-batch plan drafted. Nothing collected or fitted.** 2026-10-12
*Direction (user):* gradient-boosted trees are the first stopping model; neural models deferred; logistic regression is no longer a gate.
*Built:* `verilog_eval_demo/stopping_dataset.py` (ACE schema-v3 trajectories + task manifest + post-hoc formal side file → decision states; labels from the later continuation with formal EQUIVALENT as success; interrupted runs, other stop rules, checker disagreements and later unknown formal checks censored with reasons; forced stops at the cap excluded; evaluation benchmarks and checker-audit pairs refused). `gbt_stopping.py` rewritten over it: three nested arms (history/code/budget; + simulation; + formal), a feature variance audit, exploratory leave-one-project-out `evaluate` (needs scikit-learn, not installed). Codex's earlier versions kept in `outputs/superseded_2026-10-12/`.
*Verification:* 23 tests (22 run, 1 skipped: scikit-learn), including a leakage test that a deliberately leaky adapter fails. Full suite 405 run, 22 skipped, OK on the desktop VM. ACE harness, `run_escalation_loop.py`, `formal_equivalence.py` and benchmark files unchanged.
*Plan:* `docs/first_batch_plan.md` — at most 3-4 tasks from 3-4 projects (`mux4to1`, `gray2bin`, `bitscan`, optionally a configured `qadd`); a pipeline shakedown, too small for a GBT comparison. Seven readiness gates; none met.
*Flags:* Icarus PASS ends a run but Yosys defines success, so the pilot needs exhaustive feedback (≤ 20 input bits); specification-start still differs from D-46's mutation wording; formal features barely vary among failed states and are available at evaluation only for combinational problems.
*Not authorized:* collection, installs, NSCC jobs, fitting.

**D-79 — Proposed main-pipeline contract: simulation defines success; Yosys is an audit. Adapter and plan revised. Not frozen; nothing collected or fitted.** 2026-10-12
*Proposal (user):* Icarus simulation against a pinned sampled testbench defines success and ends the run; GBT predicts eventual simulation-tested success within the remaining budget; Yosys is a separate audit on supported designs whose verdict never replaces the simulation label; exhaustive simulation is not required for collection. Supersedes D-78's formal-success labelling.
*Adapter (`stopping_dataset.py`, schema v2):* label 1/0 from simulation; censoring only for interrupted runs, other stop rules, and later simulation unknowns; simulation/formal disagreements (`simulation_false_pass`, `simulation_fail_formal_equivalent`, `pass_formal_unconfirmed`) reported per run and per dataset, never censoring; a separate `label_formal_audit` column for sensitivity checks only; Yosys out-of-scope results recorded as `NOT_SUPPORTED`. `gbt_stopping.py`: main comparison history vs history+simulation on all rows; formal arm only on tasks flagged `formal_available_at_evaluation`, with all arms refitted on that subset.
*Verification:* 28 adapter/GBT tests (27 run, 1 skipped: scikit-learn); the leakage test still catches a deliberately leaky adapter; full suite 410 run, 22 skipped, OK on the desktop VM.
*Plan (`docs/first_batch_plan.md`):* per-task pinned sampled test (min(512, 2^bits) vectors, seed from the task ID, hashes pinned); a six-step per-module checker gate; Batch A (4 tasks, 4 projects, 12 runs, pipeline validation, no fit) separated from Batch B (about 60-80 tasks across 6 or more projects and 2 or more sources, needing new sources and probably sequential `diff_sim` support).
*Still open:* task format (specification-start vs mutant-start, D-46); undetected false passes on unsupported designs; feedback differs from VerilogEval testbenches.
*Not authorized:* collection, installs, NSCC jobs, fitting.

**D-80 — Formal-gated combinational pilot implemented: Yosys is the final success gate; Icarus gives feedback. Scripted tests only; nothing run with real tools or a model.** 2026-10-12
*Contract (user):* success = Icarus PASS and Yosys EQUIVALENT on the same candidate; an Icarus pass alone never ends a run; Yosys on every compiled candidate; fixed notice after a formal reject; halt unresolved Icarus passes and checker disagreements; default VerilogEval path unchanged; any pilot stopping comparison uses the same gated success on supported combinational tasks; simulation passes are a separate diagnostic. Supersedes D-79 for this pilot.
*Built:* `formal_gate.py`; `run_ace_loop.run_problem(success_gate=..., problems_dir=...)` and CLI flags; gate record contract `formal_gate/v1` in `ace/schema.py` (VERSION stays 3); two guarded branches in `ace/context.py` (a formally rejected zero-mismatch candidate is never progress: not best, streak +1, hypothesis not confirmed, signature `formal_reject`); `stopping_dataset` v3 with explicit `success_definition`. Notice policy `formal-reject-notice/v1`, text and SHA-256 recorded everywhere. Details: `docs/formal_gate_proposal.md` §11.
*Verification:* default-path records identical to a golden fixture written by the unmodified code; 57 targeted tests (55 run, 2 skipped); full suite 439 run, 23 skipped, OK on the desktop VM. **No real Yosys/Icarus run of the gate** (tools absent in both agent environments).
*Overturned by:* the real-tool gate test failing on the laptop, or live behaviour showing the notice misleads the agent.
*Not authorized:* collection, live model runs, NSCC jobs, fitting, installs.

**D-81 — External-RTL task packager built; `oc26_mux4to1` packaged and validated offline. Real-tool validation pending on the laptop. Pipeline validation only, not evidence about GBT.** 2026-10-12
*Built:* `task_packager.py` (tracked spec `task_specs/<id>.json` → `_prompt.txt`, `_ref.sv`, `_test.sv`, `_gate.json`, `_package.json` under gitignored `external_sources/task_packages/v1/`; deterministic, immutable, provenance + every file hash + seed + vector hash + gated success contract + automated description audit); `package_validation.py` (integrity/rebuild, reference self-check, gate preflight, known candidates against pinned Icarus + Yosys + exhaustive Icarus, scripted gated run through the real loop and adapter). Small supporting changes: `diff_sim.build_testbench(module_name=, vectors=)` (default output unchanged); `formal_gate.reference_as_candidate` and `FormalGate.candidate_form_reference`, now used by the loop's gate preflight so a wrapped reference does not define its core module twice. Details: `docs/task_packager.md`.
*Packaging choices:* zero-based `RefModule` wrapper over the unmodified source (`WID=4`), so the D-63 port re-indexing confound is avoided rather than measured; 512 random vectors, seed from the task ID (rule from D-79, fixed before any validation candidate was written).
*Coverage note:* the wrong validation candidates (W1-W5) are each exposed on 12-94% of inputs, so the pinned test catches them; the scripted formal-reject case uses a constructed candidate that differs on one input chosen off the pinned vectors. It exercises the gate path and says nothing about how often real candidates will slip past Icarus.
*Verification:* `test_task_packager.py` 13 tests (12 run, 1 skipped: real tools); full suite 452 run, 24 skipped, OK on the desktop VM; default-path golden test still passes. Description human review pending.
*Not authorized:* live model runs, collection, NSCC jobs, fitting, installs.

**D-82 — gray2bin and bitscan packaged; package v2 adds a shared binary-input scope; mux4to1 real-tool validation recorded. Offline evidence only for the new tasks. Not evidence that these tasks give enough data for GBT.** 2026-10-13
*Laptop result (user-run):* `oc26_mux4to1` package v1 validated with real Icarus/Yosys: all checks passed, 6/6 candidates, scripted gated run OK (`results/task_packages/oc26_mux4to1_validation_r1.json`; formal 0.03-0.06 s per candidate).
*Review:* Codex reviewed the v1 mux4to1 prompt against the source: unambiguous for binary inputs, matches the reference. Recorded in the spec as an **AI review, not human approval**; human review pending for all three tasks (`docs/task_description_review.md`).
*Binary scope:* the packager header now states that every input is 0/1, never X/Z, and that behaviour is specified only for such inputs; the manifest records `input_scope`. Prompt change, so `task_packager/v2` and package v2; v1 kept unchanged.
*New tasks:* `oc22_gray2bin` (4 input bits; pinned test = all 16 inputs, so a formal reject cannot occur and the scripted run is fail → accept) and `oc02_bitscan` (16 bits; 512 random vectors). Validation candidates and their exposure were fixed in the specs before any tool run.
*Coverage finding:* in bitscan's pinned vectors the highest set bit is below bit 8 in only 3 of 512 vectors and never below bit 5. Pre-declared W2 (in=0 case) and W3 (bit 0 ignored) each differ on one input absent from the pinned vectors, so they are expected to pass Icarus and be rejected only by Yosys. Settings unchanged; recorded as a limitation of uniform random testing for this module.
*Verification:* `test_task_packager.py` 39 tests (36 run, 3 skipped: real tools); full suite 478 run, 26 skipped, OK on the desktop VM; default-path golden test passes.
*Not authorized:* live model runs, collection, NSCC jobs, fitting, installs.

**D-83 — Pilot batch A prepared (3 packaged tasks x seeds 0-2 = 9 formal-gated runs). NOT submitted. Pipeline validation only; not a GBT dataset.** 2026-10-13
*Laptop results (user-reported, run by Codex):* all 39 package tests ran with no skips; all three v2 packages passed real-tool `validate`; on bitscan, W2 and W3 passed sampled simulation and Yosys caught both.
*Reviews:* Codex reviewed the three v2 descriptions against their references at the user's request and approved them for this pilot. Recorded in `task_specs/description_reviews.json` as **AI technical reviews bound to each prompt's SHA-256, not independent human certification**; preflight refuses a prompt without an approving review for `pilot_batch_a`.
*Built:* `pilot_batch.py` (fixed policy: formal_gate/v1, baseline-v1 ladder reset 2, give-up off, fixed 20, hard cap 20, qwen2.5-coder:7b, temperature 0, num_predict 2048; subcommands lock / bundle / unbundle / preflight / run / report); tracked lock `task_specs/pilot_batch_a.lock.json` (18 gitignored inputs + deterministic transfer tar, sha256 bc3a68e3bd5e3914...); `nscc/run_pilot_batch_a.pbs` (git module, clean tracked checkout, vlsi + D-58 Yosys env, Ollama, preflight with pinned versions Python 3.11 / Icarus 13.0 / Yosys 0.69 / Ollama 0.33.1, a full real-tool package validation on NSCC tools, three seeds into new run directories, complete logs, report with adapter validation, no fitting). Procedure and cost: `docs/pilot_batch_a.md`.
*Verification (desktop VM, scripted, no real tools or model):* `test_pilot_batch.py` 11 tests OK, including a complete scripted nine-run batch through the real loop, report and adapter (formal rejections, a cap run, a gate halt); full suite 489 run, 26 skipped, OK; default-path golden test passes.
*Estimate:* likely 0.05-0.25M tokens and 5-15 A100 minutes; worst case about 0.5M tokens and about 1 h; walltime 3 h.
*Open:* commit/push of D-76..D-83 work; model digest not pinned; first live use of the gated loop and notice; prior exposure of mux4to1/gray2bin; human certification of descriptions.
*Not authorized:* submission, live model calls, collection, fitting, installs, commits, pushes.

**D-84 — Pilot batch A readiness fixes: external-task identity in records, reviewed-code pin, required model-digest pin; review-requirement wording corrected. Still not committed or submitted.** 2026-10-13
*Mac (user-reported):* Codex ran the 11 D-83 pilot_batch tests; all passed. No live calls or submissions.
*Task identity:* with `--problems-dir`, `run_ace_loop.run_problem` now labels the context `dataset` as `external:<source>/<project>/<task_id>` (from the package manifest; `external:unpackaged/<dir>/<id>` without one), writes `task_identity.json` before any model call, and adds `task_identity` (`task_identity/v1`: manifest, spec, source and prompt SHA-256, package and packager versions) to the terminal record (`TERMINAL_OPTIONAL`). A package whose files differ from its manifest is refused before any model call. The default VerilogEval path is untouched: golden records byte-identical, label `verilog-eval-spec-to-rtl`, no identity field. The adapter rejects a recorded identity that does not match its manifest task; the batch report checks identity and manifest hash against the lock.
*Code pin:* `pilot_batch.code_integrity(expected_commit)` — HEAD must equal the full reviewed SHA; every project module loaded in the process plus the PBS script must be tracked and unmodified; no untracked or ignored `.py/.pyc/.so/.pbs/.sh` in `verilog_eval_demo/` or `nscc/` (could shadow a module; a clean tracked checkout does not see these). Checked in preflight and again before each seed's model calls; the PBS script also compares HEAD with `EXPECTED_COMMIT` first. `EXPECTED_COMMIT` and `EXPECT_MODEL_DIGEST` are now required (`qsub -v`); the digest is read read-only from the installed manifest on the login node — nothing downloaded.
*Correction:* independent human certification of the descriptions is **not** a requirement for this authorised pipeline pilot (D-82/D-83 wording superseded). Attribution stays truthful: Codex (AI) reviewed and approved them at the user's request.
*Verification (desktop VM, scripted):* `test_pilot_batch.py` 20 tests OK (wrong/abbreviated commit, moved HEAD, modified tracked code, untracked loaded module, untracked shadowing file, ignored .py and sourceless .pyc all refused; real-repo preflight with a wrong commit fails before validation); `test_task_identity.py` 7 tests OK (both paths); full suite 505 run, 26 skipped, OK; default-path golden test passes. On the current uncommitted tree the real code check refuses, as it should (untracked executed modules).
*Not authorized:* commit, push, transfer, submission, live model calls.

**D-85 — Pre-commit documentation corrections for the formal-gated pilot. No code change.** 2026-10-13
*Evidence recorded (Mac, user-reported, run by Codex with real Yosys/Icarus):* 18/18 formal-gate tests passed, none skipped, including the real-tool gate test; 39/39 package tests passed with no skips; all three v2 package validations passed; full suite 505 tests, no failures, one skip (scikit-learn absent). Statements that the gate had not run with real tools (`current_state.md`, `formal_gate_proposal.md`, `task_packager.md`) are replaced. It has still not run with a live model or on NSCC.
*Model digest (supersedes D-84's wording):* the pinned value is the full `digest` that Ollama's `/api/tags` reports for `qwen2.5-coder:7b`, the value preflight compares. The manifest file hash is only an optional cross-check and is never assumed equivalent. Procedure: `docs/pilot_batch_a.md`.
*Corpus plan:* `docs/corpus_design_plan.md` (training plan v1) goes into the pilot commit unchanged in status: DRAFT for review, planning only, nothing authorized by it. The pilot docs cite its §8 and §10.

**D-86 (PROPOSED, for review) — pilot-a-r1 bitscan incompatibility diagnosed: Yosys cannot elaborate candidates that use the SystemVerilog `break` statement. Generated-code language contract and `language_reject` handling proposed; nothing implemented in the loop, gate, packager or adapter.** 2026-10-14
*Observed (user-reported):* in `pilot-a-r1`, the three unresolved runs (bitscan) each had a candidate that passed Icarus while Yosys failed candidate elaboration with "ERROR: Can't resolve task name `\break'"; no equivalence verdict; v1 gate halted each as `success_gate_unresolved`. The batch directory has not yet been retrieved to the Mac, so the actual candidates and the other six runs have not been inspected here.
*Diagnosis:* `break` is IEEE 1800 SystemVerilog; Icarus (`-g2012`) accepts it, Yosys `read_verilog -sv` parses it as an unknown task call; candidate-side frontend failure only (reference preflight passed); the verifier reports UNKNOWN/tool_error, which v1 cannot distinguish from other tool failures.
*Kept:* pilot-a-r1 records, censored labels and report are not modified or relabelled; a separate diagnostic side file is proposed for causes.
*Added now (no behaviour change):* `language_probe.py` (read-only construct probe: Icarus flags and the verifier's own Yosys frontend steps); `tests/test_language_contract.py` with fixtures (a reconstructed `break` bitscan candidate, a control without jump statements, 12 construct probes; hashes pinned) — real-tool tests pin the v1 behaviour (Icarus PASS, 0/65,536 exhaustive differences, Yosys UNKNOWN/tool_error, decision halt_unresolved) and the control's EQUIVALENT/accept. Desktop VM: 6 tests, 2 run, 4 skipped (tools).
*Proposed:* `rtl_language/v1` frozen from probe reports on the Mac and NSCC builds; prohibitions-only prompt sentence; `formal_gate/v2` with a pre-Icarus contract lint and a Yosys candidate-frontend backstop (`F_CANDIDATE_UNSUPPORTED`), both giving decision `language_reject` + fixed notice, not progress, run continues, never conflated with a proven counterexample; other UNKNOWNs still halt. Requires task_packager/v3 and package v3, new prompt reviews, gate/schema/context/adapter (v4) updates, a new batch `pilot_batch_a2` with its own lock. Details: `docs/language_contract_proposal.md`.
*Overturned by:* the actual pilot candidates showing a different construct or cause; the probe showing Yosys accepts `break` on the NSCC build.
*Not authorized:* implementation of v2/v3, submission, collection, fitting, installs, commits, pushes.

**D-87 (PROPOSED, for review) — Language-contract proposal tightened after the Mac probe; regression tests fixed. Supersedes D-86's backstop. Nothing implemented in gate/loop/packager/adapter.** 2026-10-14
*Mac probe (user-run, `results/language_contract/probe_mac_r1.json`; Icarus 13.0, Yosys 0.69+post Homebrew):* Icarus-only = `break`, `continue`, function `return`, `while` in `always` (Yosys: unknown task `\break` / `\continue`; syntax error; "While loops are only allowed in constant functions"); both = `always_comb`/`logic`, `casez`, plain function, `generate for`, `int`/`++`/`+=`, `unique case`, `initial`, `$display`. NSCC build not yet probed.
*Tightened:* (1) only a positively identified contract violation from a token-level lint (comments AND string literals stripped; escaped identifiers and keyword-prefixed identifiers are not keywords; attributes vs `@(*)`, `#(` vs delays) produces `language_reject` feedback; (2) an unexplained Yosys candidate-elaboration failure stays `F_UNKNOWN` and Icarus PASS + that still halts as unresolved -- the D-86 `F_CANDIDATE_UNSUPPORTED` backstop is withdrawn; (3) frontend acceptance is necessary, not sufficient: the contract has frontend-unsupported (probe, union over Mac and NSCC builds), policy-excluded (`initial`, system tasks/functions, delays, `fork`/`join`, `wait`, `force`/`release`) and permitted entries. `docs/language_contract_proposal.md` §4-§5.
*Tests fixed (Mac run had 2 failures):* `compile_and_simulate` was a class attribute called via `self.sim`, binding `self` -- now a `staticmethod`; expected UNKNOWN constant is `formal_equivalence.UNKNOWN` (`"UNKNOWN/TIMEOUT"`), EQUIVALENT via `FE.EQUIVALENT`. Desktop VM: 6 tests, 2 run, 4 skipped (tools).
*Real records:* pilot-a-r1 ran from NSCC `~/verifiable-stopping-pilot-a/`; not yet retrieved, so not reviewed. pilot-a-r1 and its censored labels are preserved.
*Not authorized:* implementation, rerun, collection, fitting, installs, commits, pushes.

**D-88 — pilot-a-r1 results recorded (pipeline validation, not GBT evidence); real bitscan candidates pinned as fixtures; causes recorded separately. Batch and labels unchanged. Language-contract fix remains a proposal.** 2026-10-14
*Run (NSCC job 25799002.pbs101, from `~/verifiable-stopping-pilot-a/`, copied locally to `results/ace/pilot_batch_a/`):* commit 3f0d2f74…, model digest dae161e2…, Python 3.11.15, Icarus 13.0, Yosys 0.69+ conda 9f09efcdb; preflight passed including NSCC real-tool re-validation of all three packages; 2 min 41 s. 9/9 runs: mux4to1 3/3 proved at candidate 1 (identical generations); gray2bin 1/3 solved (seed 1, candidate 5), 2 ended by action exhaustion after 7 and 3 candidates; bitscan 3/3 halted `success_gate_unresolved`. 26 candidates, 0 formal rejections, 56,035 tokens, 122.5 s model, Icarus 2.5 s, Yosys 1.7 s; no truncation, missing runs, errors, config or identity problems. Adapter: 22 states, 14 labelled (all gray2bin: 10 zero, 4 one), 8 censored (bitscan).
*Causes (`results/ace/pilot_batch_a/diagnostics/pilot-a-r1/`, written by `pilot_diagnostics.py`; batch inventory of 1,133 files identical before and after):* each halted bitscan candidate passed the pinned Icarus test and contains a `break` keyword token named by the Yosys error (seed 0 iter 4, seeds 1-2 iter 2); candidate 1 in every seed (identical) used non-constant `$clog2`, failed Icarus and Yosys elaboration -> `continue_fail` without a formal verdict. Labels and trajectories untouched; the diagnostics are not read by the adapter.
*Fixtures:* the four real candidates copied byte-for-byte to `tests/fixtures/language_contract/pilot_a_r1/` (sha256 = recorded candidate_hash, checked against the batch); real-tool tests expect the recorded outcomes (break: Icarus pass, 0/65,536 exhaustive differences, Yosys UNKNOWN/tool_error, halt; `$clog2`: Icarus fail, Yosys UNKNOWN, continue_fail). Desktop VM: 11 tests, 5 run, 6 skipped (tools).
*Not shown:* the formal-reject path live; any GBT-relevant signal (14 labelled states from one task). *New for the contract proposal:* non-constant `$clog2` (policy question in `docs/language_contract_proposal.md` §4).
*Not authorized:* contract implementation, rerun, collection, fitting, commits, pushes.

**D-89 — Pilot language restriction approved (all `$`-names incl. constant `$clog2`, plus identified unsupported constructs and policy exclusions), described as a pilot restriction, not invalid Verilog; NSCC probe and Git evidence list prepared. Production gate not implemented.** 2026-10-14
*Mac (user-run):* language tests 11/11, none skipped, including the real pilot candidates.
*Approved (user):* prohibit system tasks/functions (any `$`-name) alongside `break`, `continue`, `return`, `while` and the policy exclusions; scanner must tell system names from escaped identifiers, comments and strings. Wording in `docs/language_contract_proposal.md` §4 ("Approved for the narrow pilot").
*Probe prepared (not run):* `language_probe.py` schema v2 (manifest-checked probe set; host, conda env, tool paths/versions, script/manifest/probe SHA-256s, exact commands); `nscc/run_language_probe.sh` (job's Icarus/Yosys environment, separate folder, refuses the pilot checkouts, SHA256SUMS check, no overwrite); deterministic bundle `external_sources/transfer/language_probe_r1.tar` sha256 97fd9379...; commands in `docs/pilot_a_r1_evidence.md` §3.
*Evidence list:* 109 paths (`../git_evidence_pilot_a_r1.txt`): 80 pilot-a-r1 files (~0.66 MB: reports, preflight.json, configs, trajectories, task identities, gate configs, 26 candidate sources, job/seed logs, diagnostics incl. the 1,133-file hash inventory), fixtures, code/docs, Mac probe. Full 78 MB batch kept outside Git on the Mac and NSCC (inventory check passed on the Mac); preflight work dirs, checker scratch, reference copies and the Ollama server log excluded; `.gitignore` guard proposed.
*Not authorized:* production gate, rerun, GBT fitting, commits, pushes.

**D-90 — Restricted-language pilot contract implemented (`rtl_language/v1`, `formal_gate/v2`, package v3) and pilot_batch_a2 prepared. Scripted local tests only; nothing submitted; v3 prompt reviews pending.** 2026-10-14
*Probe evidence (user-reported):* NSCC probe passed all hash checks; all 12 verdicts equal probe_mac_r2 (sha256 8e076f86...); NSCC report sha256 04bb2acb31a4bfd86d045929744eec7ae4aa0772d0f013e4b5899f87b0478c76 (verified locally). Frozen as `language_contract.EXPECTED_PROBE_VERDICTS`.
*Contract:* pilot restriction, not a definition of valid Verilog: frontend-unsupported `break`/`continue`/`return`/`while`; pilot policy `initial`, fork/join family, `wait`, `force`, `release`, delays; all `$`-names. "Permitted" = not prohibited, no guarantee of support; probes establish acceptance for specific fixtures only. Token-level scanner (comments, strings, escaped identifiers, keyword-vs-identifier, `#(` parameters vs delays, attributes vs `@(*)`), read-only.
*Gate v2:* a positively identified violation -> decision `language_reject`: not simulated or proved, consumes an attempt, factual notice `language-contract-notice/v1` (sha 44bf54b1...), never success/progress (context guard), never a formal or functional failure (no formal result, adapter label `NOT_RUN_LANGUAGE_REJECT`, excluded from compile failures, no disagreement). Unexplained tool errors still halt unresolved. Package v2 / formal_gate/v1 byte-identical; default VerilogEval path unchanged (golden).
*Records/adapter/report:* v2 gate records carry `language`; terminal adds contract and notice fields; `stopping_dataset/v4` reads v1+v2, refuses mixed contracts, adds `language_reject_last`/`language_rejects_so_far` (null without the contract); batch report counts language rejections per run and in total.
*Batch A2:* `pilot_batch.py --batch pilot_batch_a2` (batch A remains the default and unchanged; lock sha 1bac08e3... unchanged); v3 lock sha 61604aca...; bundle sha 974b8a08...; v3 prompts mux4to1 3ea63563..., gray2bin afa40008..., bitscan 2ccd92e5...; `nscc/run_pilot_batch_a2.pbs`; preflight re-runs the language probe; package validation exercises a scripted language reject. Reviews of the v3 prompts PENDING (recorded as review requests; preflight refuses until approved).
*Verification (desktop VM):* `test_language_gate.py` 22 tests (21 run, 1 skipped: real tools); full suite 538 run, 33 skipped, OK; default-path golden passes. Plan and cost: `docs/pilot_batch_a2.md`.
*Not authorized:* submission, live calls, collection, fitting, installs, commits, pushes.

**D-91 — v3 prompt reviews recorded; NSCC deployment corrected to a Git-bundle fast-forward; two-commit plan (A2 code, then A1 evidence). Nothing staged, committed, transferred or submitted.** 2026-10-14
*Reviews (user-reported):* Codex verified that each v3 prompt differs from its reviewed v2 prompt only by the restriction paragraph and approved all three for `pilot_batch_a2`; Codex also ran the language-gate/contract tests on the Mac including real-tool v3 package validation, successfully. Recorded as AI technical reviews bound to the exact prompt SHA-256s (mux4to1 3ea63563..., gray2bin afa40008..., bitscan 2ccd92e5...); not independent human certification; the earlier review requests are kept.
*Deployment correction:* the NSCC checkout `~/verifiable-stopping-pilot-a` was cloned from `~/ureca-pilot-a.bundle`, so `git pull` cannot see GitHub commits (the D-83/D-90 instructions were wrong on this). New `nscc/update_pilot_checkout.sh` applies a Git bundle by `git fetch` + `git merge --ff-only` only, after refusing on tracked changes, an in-progress operation, a HEAD other than 3f0d2f74..., an unverifiable bundle, a tip other than the expected SHA, a non-fast-forward, any added path that exists untracked, or a pilot-a-r1 that differs from its 1,133-file inventory (checked before and after). Tested on a scripted repository: fast-forward, idempotent rerun, and four refusals.
*Two commits:* the pilot-a-r1 evidence files already exist untracked on NSCC, so a commit adding them cannot be fast-forwarded there. C1 = A2 implementation, tests, fixtures, specs, reviews, lock, scripts, docs, probe reports (launch branch `pilot-a2-launch`, `EXPECTED_COMMIT` = C1); C2 = the 80 pilot-a-r1 evidence files on `main` only. Procedure: `docs/pilot_batch_a2.md` section 6.
*Not authorized:* staging, commits, pushes, transfer, submission, live calls.

**D-92 — A2 commit plan revised: the 26 pilot-a-r1 candidate sources are removed from C2 (user decision). Nothing staged or committed.** 2026-10-14
The candidate sources stay in the raw batch outside Git (Mac and NSCC), consistent with the existing `results/ace/**/candidates/` ignore rule; no force-add is needed. The four decisive bitscan candidates remain in C1 as regression fixtures, and the trajectories keep every candidate hash. C1 = 48 paths, C2 = 54 paths. Checked: no duplicates; no overlap; none missing; none ignored; no C1 path exists untracked on NSCC (checked against the 1,133-file inventory); 52 of C2's paths exist untracked on NSCC (why C2 is never applied there) and the other 2 are Mac-only diagnostics. `pilot-a2-launch` is to point to C1 once the commits are authorised. Supersedes the C2 parts of D-89's evidence list and D-91.

**D-93 — pilot-a2-r1 reviewed (read-only); fixes and a collection plan PROPOSED. Nothing relabelled, rerun, committed or submitted.** 2026-10-16
*Run (user-reported, verified from the artifacts):* job `25840839.pbs101` at `2d89ee8`: 8 solved, 1 cap, 0 unresolved; 58 candidates (31 language rejects, 5 compile failures, 22 evaluated); 2 formal rejects; 156,450 tokens. Adapter: 49 labelled states (30 positive, 19 negative), 0 censored. Pipeline evidence only, not GBT performance.
*Preserved:* 1,206-file inventory `results/ace/pilot_batch_a2/diagnostics/pilot-a2-r1/batch_inventory.sha256` (sha256 `c01ab3a2...`); re-hashed before and after the review, unchanged (the folder ignores permission changes, so the inventory is the protection).
*Formal rejects:* seed_1 bitscan candidates 10/11 passed 512 sampled vectors but fail on `in = 0x0001` (replay-confirmed). The pinned bitscan vectors never exercise output bits 0-4 or the zero input. (Wording corrected in D-94: under a different, Icarus-only success definition the diagnostic answer differs for 10 of the 49 states; this is a counterfactual, not wrong labels, and the formal-gated history does not reconstruct a simulation-only policy.)
*Replay timeouts (candidates 7/8):* Yosys finished its proof in 0.01 s; the candidate replay's vvp ran out the shared 120 s wall budget (its log was never written). The candidates' outputs are multiply driven and read themselves; Yosys silently elaborated them to constant 0 while Icarus simulates X, so the counterexample could never have been confirmed. UNKNOWN is the correct class; the verdicts stay as recorded. Why the replay does not settle while the sampled test does (inputs applied at time 0 versus X for #1 first) is a HYPOTHESIS; `replay_timeout_probe.py` tests it on the Mac with a 10 s limit per variant.
*Language rejects:* bitscan only; 27 distinct candidates; `break` 15, `while` 7, `$clog2` 5, others 4; after a reject, 23 of 30 next candidates were rejected again, mostly with a different construct. Compatibility learning (getting past the restriction) and functional repair (improving checked designs: 22 evaluated candidates, 4 runs repaired after a functional failure) are reported separately.
*Independent counts:* 1 source, 2 projects, 2 tasks with rows (mux4to1 contributes none); all 19 negatives come from one run.
*Proposed (not implemented):* F1 separate replay budget; F2 structural pre-check (multiple drivers, logic loops); F3 package v4 coverage (exhaustive at <= 16 input bits, otherwise directed corners plus random); F4 report/adapter phase and duplicate columns; F5 one language contract per dataset and evaluation. Stages: S1 offline re-check of all 84 recorded candidates (no model), S2 package 40 combinational tasks from >= 10 projects and >= 2 sources, S3 40 tasks x 2 seeds (estimated 1.3-2.2 M tokens; worst case 4.3 M). Recommendation: do not repeat the nine runs; no further model validation before collection, but S1 is required after the fixes. Open: O1 notice after a structural finding; O2 keep or relax constant `$clog2`.
*Added:* `verilog_eval_demo/pilot_review.py`, `verilog_eval_demo/replay_timeout_probe.py`, `verilog_eval_demo/tests/test_pilot_review.py` (15 tests). Full suite 553 run, 33 skipped, OK; golden passes. Production behaviour unchanged. Details: `docs/pilot_batch_a2_results_r1.md`.
*Not authorized:* fixes, live calls, collection, NSCC jobs, installs, fitting, commits, pushes.

**D-94 — Reviewed checker improvements IMPLEMENTED as new versions (checker formal_equivalence/v2, formal_gate/v3, package v4, stopping_dataset/v5); offline re-check of the 84 saved candidates PREPARED for the Mac. Original batches, records and labels unchanged.** 2026-10-16
*Mac replay probe (user-reported):* candidates 7/8: recorded replay and zeros-first time out at 10 s; X-first finishes with all-X outputs; pinned sampled test finishes. The replay does not terminate with defined inputs; not a solver problem. Probe path bug fixed (relative paths; regression-tested).
*Approved scope, implemented:* (1) separate replay budget (10 s, inside the 120 s wall budget), reason `replay_timeout`, still UNKNOWN; (2) Yosys `check` after proc and after flatten, before any optimisation; multiple/conflicting drivers or logic loop -> UNKNOWN `unsupported_structure` (class `unsupported_structure`), never a proven functional error; undriven/other warnings recorded only; detection NOT assumed complete — placement is tested against the real candidates on the Mac; (3) O1: no structural notice, ordinary Icarus feedback, existing halt policy for unresolved apparent passes; (4) O2: `rtl_language/v1` kept, `$clog2` still banned; (5) `vector_rule/v1`: all-zero, all-one, per-port zero/all-ones/one-hot/low and high thermometers on all-0 and all-1 backgrounds, then exactly the v3 seeded random vectors; inputs <= 512 vectors stay exhaustive (bitscan +46, mux4to1 +82, gray2bin unchanged; v4 prompts byte-identical to v3); (6) adapter v5 `diagnostics.phase` and `duplicate_group`, phase/duplicate summaries, pooling across gate contracts refused without a named reviewed decision; A2 rows rebuilt identical apart from diagnostics, A1 labels/censoring/weights identical; (7) D-93's "10 labels would flip/be wrong" corrected to a counterfactual under a different success definition that the formal-gated history does not reconstruct.
*Versions:* v1/v2 checker and gate behaviour and records unchanged (stub tests; golden passes). Gate v3 only for package v4 settings `checker_version: formal_equivalence/v2`, `replay_timeout_s: 10`. v4 packages built locally (gitignored).
*Re-check:* `candidate_recheck.py` — 84 candidates; 39 language rejects under v4 (31 A2 + 8 A1, determined offline); the other 45 need Icarus/Yosys, not available on the desktop VM (installs not authorised), so the real-tool tests and the re-check are PENDING on the Mac. Expected changes and the unexpected-difference rule: `docs/checker_v2_package_v4.md` §7.
*Tests (desktop VM):* full suite 590 run, 38 skipped (tools), OK; golden passes; both batch inventories unchanged, nothing added.
*Proposed:* collection plan in `docs/checker_v2_package_v4.md` §8 (>= 40 tasks, >= 12 projects, >= 2 sources, <= 4 tasks/project; useful-outcome gate on after_evaluated states; first 10 tasks x 2 seeds inspected separately). No rerun of the nine pilot runs.
*Not authorized:* live calls, collection, NSCC jobs, installs, fitting, commits, pushes.

**D-95 — recheck-d94-r1 documented and reconciled; bounded source audit r1 (18 eligible-pending tasks / 11 projects: short of 40 / 12); first 10 tasks packaged; GBT readiness check and scikit-learn setup PROPOSED. No model calls, collection, NSCC jobs, fitting, installs, commits or pushes.** 2026-10-16
*Recheck (user-reported, Codex, Mac):* suite 590, no failures, 1 sklearn skip; 84 candidates; originals unchanged; 70 unchanged, 8 expected language rejects (A1 bitscan), 2 previously missed bugs now fail Icarus (A2 #10/#11), 2 replay timeouts now unsupported_structure (A2 #7/#8), 2 unexpected (A1 seed_0 gray2bin #4/#6, counterexample -> unsupported_structure). Formal time 4.1 s vs 244.2 s historically: not a controlled comparison. Results preserved with an inventory (774 files); recheck.json unchanged.
*Reconciled from the artifacts:* both gray2bin candidates have conflicting continuous drivers; Yosys merged the conflicting nets, shorting input bits (#4: conflicting drivers on gray[0] = gray[0..3]; #6: gray[0] merged with an XOR output, hence also a reported logic loop). The recorded counterexamples were confirmed only because the solver had to pick inputs on which all drivers agree. Valid failure witnesses, but proofs about a different circuit. Checker v2 withholds them by design; decision (continue_fail) and labels unchanged. New classifier category `expected:structure_rule_withholds_counterexample_on_icarus_fail`, added AFTER seeing the result; `--reconcile` writes reconciliation.json without touching recheck.json; no unexpected changes remain. Regression evidence: the two candidate fixtures (hashes as recorded), four real Yosys `check` logs (sanitised) with parser tests, a real-tool v2-vs-v1 test, classifier/reconcile tests. `docs/recheck_d94_r1.md`.
*Source audit r1:* 43 candidates declared before checks (6 OpenCores on disk, freecores mirror, 8 GitHub repositories at pinned commits); OpenCores site and Hugging Face unreachable from here (OpenRTLSet/DeepCircuitX not inspected). Rules = corpus plan §1 R1-R8 made operational (per-file licence; single-file for this packager; <= 64 input bits; shipped defaults, degenerate defaults counted separately; 10-150 logic lines; overlap checks (a)(c)(e) offline, (b)(d) on the Mac). Result: 18 eligible pending tool checks from 11 projects and 2 sources; 14 excluded; 5 parameter-configured and 6 packager-blocked counted separately. Shortfall 22 tasks, 1 project; encoder-heavy (7 of 18). No criterion relaxed. `docs/source_audit_r1.md`, `verilog_eval_demo/source_audit.py`, `task_specs/source_audit/`.
*First 10 tasks:* specs + package v4 builds (`external_sources/task_packages/v4_collection_r1`): oc13_qadd, cvw_aplusbeq0, cvw_prioritythermometer, cv32_popcnt, cv32_ff_one, ot_onehot_enc, ot_ascon_sbox, present_permutation, axis_priority_encoder, nyuzi_oh_to_idx (7 projects, 2 sources, <= 2 per project). Descriptions pass the leakage audit; reviews PENDING. Validation candidates fixed before tool runs; 5 wrong candidates are caught only by directed vectors. Admission on the Mac: package validation + `source_audit.py tools` + reference checker time <= 5 s + description review.
*Proposed:* first batch 10 tasks x seeds 0,1 under package v4 / formal_gate/v3 (about 0.3-0.65 M tokens; worst 1.1 M) with a stop-and-revise rule; GBT readiness criteria R1-R7 implemented as `fit_readiness.py` (A2: not ready); fitting scope (all states vs after checked candidates) reported per experiment, whole-loop evaluation keeps every state; scikit-learn absent on VM and Mac, isolated venv proposed, not installed. `docs/first_collection_plan.md`.
*Tests:* full suite 610 run, 39 skipped (tools/sklearn), OK; golden passes; both batch inventories and the recheck inventory unchanged.
*Not authorized:* live calls, collection, NSCC jobs, fitting, installs, commits, pushes.

**D-96 — First live collection batch collection_b1 PREPARED (9 tasks x seed 0); ot_ascon_sbox excluded and its scope_violation diagnosed; descriptions AI-reviewed (self-review, recorded as such); safe NSCC update extended. Nothing committed, pushed, transferred or submitted; no model calls.** 2026-10-17
*Mac validation (user-reported, Codex):* 9 of the 10 packages passed (`results/task_packages/*_v4_validation_r1.json`); `source_audit.py tools` passed 15 references, failed OC-14 qmult (reference multiply driven), CC-ONEHOT (elaboration error), PRESENT-SBOX (ROM, below); no VerilogEval formal equivalence among same-interface pairs.
*ot_ascon_sbox:* its case-table candidates are turned into a ROM by Yosys `proc_rom` ("Converted 1 switch"; cells $meminit/$memrd_v2), which the scope guard treats as state -> UNKNOWN scope_violation (a false scope violation: the ROM is combinational). The reference (bit-sliced) is self-equivalent. Same cause for PRESENT-SBOX. proc_rom converts fully defined constant case tables of >= 8 entries; a live candidate written that way and passing Icarus would halt as success_gate_unresolved (censored, not mislabelled); plausible for axis_priority_encoder and nyuzi_oh_to_idx; not measured. Fix (PROPOSED): checker with `proc -norom` or ROM cells accepted as combinational, as a new version with recheck and validation. Decision pending: launch as is (assumed here) or fix first.
*Batch:* `pilot_batch.py --batch collection_b1` (BatchConfig now carries tasks, seeds, package dir, scope, checker; A and A2 unchanged and tested); 9 tasks / 7 projects / 2 sources; seed 0 only; package v4, formal_gate/v3, rtl_language/v1, cap 20, A2's model and policy. Lock `collection_b1.lock.json` (4b5f5fcf...), bundle 47f899ce... (54 files); `nscc/run_collection_b1.pbs`.
*Reviews:* 9 appended AI technical reviews (Claude), approved for collection_b1 only: description-only models vs reference emulation, 0 disagreements (exhaustive for small tasks; 100k random + all v4 vectors for 32/64-bit); all worked examples correct; plus Codex's formal P1 proofs. Recorded as NOT independent (same AI wrote the descriptions) and NOT human certification.
*NSCC update:* the launch branch must be built from C1 (pilot-a2-launch) by cherry-picking the new code commit in a separate worktree; a main-based commit would collide with NSCC's untracked pilot-a-r1 files (tested). `update_pilot_checkout.sh` gains FROM_COMMITS and EXTRA_INVENTORIES (defaults unchanged) so both earlier batches are checked before and after; 7 scripted-repository tests.
*Cost (extrapolated from A2):* 0.15-0.29 M tokens, 5-9 min model time; worst case 0.49 M tokens, ~15 min; walltime 2 h.
*Commits proposed:* C3 code/specs/docs/tests (main; cherry-picked as C3' = collection-b1-launch for NSCC) and C4 evidence (main only). `docs/collection_b1.md`.
*Tests:* full suite 623 run, 39 skipped, OK; golden passes; all inventories unchanged.
*Not authorized:* submission, live calls, installs, fitting, commits, pushes.

**D-97 — Constant lookup tables no longer refused as ROMs: checker formal_equivalence/v3 (`proc -norom`), formal_gate/v4, package v5; collection_b1 moved to them before launch (still 9 tasks). Offline only; Mac confirmation pending. No model calls, collection, submission, installs, fitting, staging, commits or pushes.** 2026-10-17
*Why:* D-96's diagnosis. Yosys `proc` includes `proc_rom`, which turns a fully defined constant case table (>= 8 entries) into $meminit/$memrd_v2; the scope guard treats $mem* as state, so correct table candidates (ot_ascon_sbox P1/W2/W3, PRESENT-SBOX) ended UNKNOWN scope_violation. In collection_b1 a table-style candidate that passed Icarus would halt the run unresolved. Fixed before launch, not after.
*Change:* checker v3 = v2 with every Yosys elaboration (alone, structural check, miter) run as `proc -norom`. Yosys 0.69 source (tag v0.69, passes/proc/proc.cc) has `-norom` and it skips only proc_rom; proc_mux/dlatch/dff/memwr still run, and the state markers are unchanged. proc_rmdead marks a fully covered case without default as full_case (no latch). Still refused: flip-flops, latches (including an incomplete case), written memories, initialised arrays (memories in Yosys; conservative, and `initial` is language-rejected anyway), clocked tables. New gate contract formal_gate/v4 (record fields = v3; a separate id so runs are not pooled silently); package v5 = v4 byte-identical except `checker_version` and the packager comment headers (13 packages built: v5/ pilot 3, v5_collection_r1/ 10 incl. ot_ascon_sbox). v1/v2 call paths and scripts byte-identical (tested); formal_gate/v3 settings unchanged; default checker v1; golden passes. candidate_recheck gains `--target-package v5` and `--compare-to` (a difference is expected only for a lifted ROM refusal; anything else is reported as unexpected); source_audit `tools --checker formal_equivalence/v3` writes a separate r1_tools_checker_v3.json.
*Prediction for the recheck (hypothesis):* the 84 saved candidates contain only 3 case statements, all < 8 entries, so recheck-d97-r1 should match recheck-d94-r1 on every compared field (84/84). Any difference is to be reported.
*collection_b1:* package v5 / formal_gate/v4 / checker v3 / policy `...formal-gate-v4+rtl_language-v1`, packages v5_collection_r1, same 9 tasks and seed 0; ot_ascon_sbox NOT added (separate batch decision). The unused D-96 lock (4b5f5fcf) and bundle (47f899ce) were moved to `URECA/_to_delete/d97_superseded_collection_b1_v4/` with their sums; new lock 2f5d07d1..., bundle bafea8c2... (54 files). Prompt, vector and source hashes identical to D-96's lock, so the 9 AI reviews still bind (check_reviews passes). Commit lists: `commit_paths_d97_c3.txt` (55) and `_c4.txt` (88, of which 18 come from the Mac run); the d96 lists moved to `_to_delete/d97_superseded_commit_lists/`.
*Tests:* `test_checker_v3.py`, 30 tests: 18 offline pass here; 12 real-tool for the Mac (correct/incorrect tables, table vs logic both ways, genuine state and unsupported structure still refused, ascon and PRESENT). `test_collection_b1.py` updated to v5. Full offline suite 653 run, 51 skipped, OK.
*Not authorized:* submission, live calls, installs, fitting, staging, commits, pushes. Next: the Mac checks in `docs/collection_b1.md` §7a.

**D-98 — D-97 Mac evidence recorded; update_pilot_checkout.sh repository-root guard fixed (physical path comparison). collection_b1 unchanged at nine tasks. No staging, commits, pushes, transfers, model calls or submissions.** 2026-10-17
*Mac (Codex, user-reported; result files read back on the VM):*
- Icarus 13.0; Yosys `0.69+post` (git 143eb14), not the 0.69 release tag, so NSCC's `-norom` is still to be confirmed in preflight.
- Tests: test_checker_v3 30/30 (12 real-tool). Full suite 653 run, 1 skip, 5 failures, all in test_update_checkout.
- recheck-d97-r1 (v5, formal_gate/v4, checker v3): **84 compared, 84 identical to recheck-d94-r1, 0 unexpected**; d94-r1's recheck.json is unchanged (002c0392); batch inventories OK before and after; formal time 2.3 s in total. The D-97 prediction held.
- Its inventory was not made on the Mac. Generated on the VM afterwards (775 files, b3fd2e1e) and labelled as such.
- v5 validation 13/13 passed; ot_ascon_sbox 4/4 (P1 EQUIVALENT; W1–W3 COUNTEREXAMPLE).
- Source audit under v3: 16 ok and 2 failed (PRESENT-SBOX now ok; OC-14, CC-ONEHOT unchanged). The newly possible overlap check NYUZI-OH2IDX vs Prob112 is a COUNTEREXAMPLE (no overlap).
- Bundle bafea8c2 reproduced.
*Decision:* ot_ascon_sbox is validated but NOT added to collection_b1; that remains a separate batch choice.
*Root-guard bug:* the guard compared `git rev-parse --show-toplevel` (physical path) with bash `pwd` (logical path); test repositories under macOS `$TMPDIR` (/var -> /private/var) were refused as "not the repository root".
- Mechanism reproduced on the VM with a symlinked directory. The new symlink test fails on the old script with the Mac message and passes on the fixed one.
- The Mac specifics (/var vs /private/var) are still to be confirmed by Codex with `pwd; pwd -P; git rev-parse --show-toplevel`.
- Fix: compare `pwd -P` of the top level with `pwd -P` of the given directory, plus explicit refusal outside a repository. Not weakened: subdirectories, symlinks to subdirectories and non-repositories are still refused (tested).
- test_update_checkout: 7 -> 12 tests. Existing refusal tests now assert that the root guard was not the reason; the wrong-SHA test asserts its own message.
*Side note:* test_source_audit rewrites r1_offline.json; the rewrite is deterministic (46e30e8f, equal to a fresh build).
*Next:* Mac rerun of test_update_checkout (and the full suite); then commits C3/C4 and the §7 launch steps, each only when authorised.

**D-99 — collection_b1 commit lists and messages FINAL; launch path rehearsed on throwaway clones. Nothing staged, committed, pushed, transferred or submitted; no model calls.** 2026-10-17
*Mac (Codex, user-reported):*
- test_update_checkout 12/12.
- Final full suite: 658 tests, no failures, 1 skip (scikit-learn not installed).
- No formatting errors in the pending changes.
*C3* (`../commit_paths_d97_c3.txt`, message `../commit_msg_d97_c3.txt`):
- 55 files: 12 modified and 43 new; 0 under results/.
- Contents: 15 code files, 6 test files plus 9 fixtures, 10 specs, lock and reviews, 4 source-audit files, 9 documents.
- Goes to main, then is cherry-picked onto pilot-a2-launch as C3' = collection-b1-launch. C3' is the only commit NSCC gets.
*C4* (`../commit_paths_d97_c4.txt`, message `../commit_msg_d97_c4.txt`):
- 83 evidence files, main only: pilot-a2-r1 (51), the recheck d94-r1/d97-r1 files (8), 23 package validations, and the source-audit result under v3.
- Changed from the D-97 list: the 5 `_logs/pilot-a2-r1` files (PBS job and seed logs, timings) are removed per the user's "exclude server logs". Their hashes stay in the batch inventory.
*Excluded:*
- the recheck work trees (772 files each);
- the batch preflight work directories (237 each);
- replay-probe scratch (26);
- `outputs/` leftovers (4);
- `external_sources/` (gitignored: third-party sources, packages, bundle);
- backups and `_to_delete/`.
- C4 carries 4 known trailing-whitespace warnings: Markdown line breaks in A2's recorded report.md, left as recorded.
*Rehearsal on VM scratch clones; the real repository was not touched:*
- C3 staged 55, `--check` clean.
- The cherry-pick onto pilot-a2-launch is clean, and C3' equals C3 outside results/.
- The bundle verifies.
- An NSCC-like checkout at C1, holding the real A1 and A2 trees untracked, updates by fast-forward to C3' (exit 0). Both inventories are identical before and after, with no tracked changes. A rerun is idempotent.
- A main-based commit is refused for colliding with the untracked files.
- In the updated checkout: unbundle checks 54 files; the lock regenerates byte-identically; the bundle reproduces bafea8c2; the reviews bind; all 9 packages rebuild identically; 86 targeted tests pass.
- Not covered by the rehearsal: the NSCC host, its Yosys/Ollama/model/PBS, and the real SHAs.
*Cost estimate:*
- From A2's rates: typically 54–108 candidates, 0.15–0.29 M tokens, 5–9 min model time.
- Worst case: 180 candidates, about 0.49 M tokens, about 15 min.
- Job time: about 10–25 min on one A100 node, walltime 2 h. Checker time is now seconds (2.3 s for the 84 recheck candidates).
*Next:* the `docs/collection_b1.md` §7 steps: commits, push, bundle, transfer, NSCC update, unbundle, qsub. Each needs explicit authorisation.

**D-100 — collection-b1-r1 reviewed: batch hashed (2,623 files, 64d309e1); prioritythermometer stays censored (Yosys cannot unroll a data-dependent loop limit); qadd failures traced largely to an ambiguous sentence; next batch proposed. No model calls, jobs, installs, fitting, policy changes, staging, commits or pushes.** 2026-10-19
*Outcome as recorded:* 7 solved, 1 cap, 1 unresolved. 44 states: 29 labelled (10 positive from 2 runs, 19 negative from 1 run), 15 censored; 5 tasks solved at candidate 1. NSCC Yosys is `0.69+ (9f09efcdb, conda-forge)`.
*Loop limit:*
- #15 passes Icarus on all 256 inputs, but Yosys refuses the data-dependent `for` limit, so the run is censored under its original contract (unchanged).
- Scanner over all 136 saved candidates: 6 have data-dependent limits, all in this run.
- Hypothesis: the `break` ban pushed the model to `i = 8` exits and data-dependent limits.
- Options A–E are recorded (`docs/collection_b1_results_r1.md` §2). Recommended: keep censoring and keep the contract for the next batch; decide after the Mac probe and the next batch's scan.
*qadd:*
- The description matches the reference, but "If the two magnitudes are equal, c is 0" does not say it applies only when the signs differ.
- 9 of 14 compiled candidates applied it to same-sign inputs (manual reading by Claude).
- Labels unchanged. The 19 negatives are one correlated run.
- A clarification was proposed, not applied. The D-96 review method missed this kind of ambiguity.
*Repairs:* axis_priority_encoder and cv32_ff_one are genuine model errors on clear descriptions.
*Readiness:* not ready. 3 projects with states (6 needed); positive states from 2 runs and negative from 1 (10 of each needed); 0 projects with both labels (3 needed). Roughly 40–90 more runs are needed at b1 rates.
*Next batch (proposal):* collection_b2, 10–12 new tasks (tiers A–C from audit r1, adding zipcpu and common_cells), same contract, one run each, plus a description-ambiguity check. Optional separate qadd-clarified diagnostic. Source audit r2 for missing families.
*Added:* batch inventory, review_d100.json, loop_bounds.py, loop_limit_probe.py, test_collection_b1_review.py (11 tests; 10 pass here, 1 real-tool for the Mac), and the #15 fixture.

**D-101 — Loop-probe results recorded; source audit r2 declared, pinned and screened offline; collection_b2 proposed (12 tasks, no encoders). No model calls, collection, jobs, installs, training, commits or pushes.** 2026-10-19
*Mac (Codex, user-reported, probe.json read back):*
- test_collection_b1_review 11/11.
- Loop probe: all four variants pass Icarus on all 256 inputs. V0 tool_error (non-constant limit); V1 scope_violation ($dlatch/$adlatch: lowest_1_bit_pos unassigned when a == 0); V2 replay_mismatch (Yosys read the `i = 8` exit as no exit: a = ff gives 7f; Icarus did not reproduce); V3 EQUIVALENT.
- #15 hides three checker problems. Replay prevented a false counterexample.
- Exhaustive simulation alone would have passed a latch design.
- The collection-b1-r1 records and labels are unchanged.
*Audit r2:*
- 18 candidates declared before checks (`task_specs/source_audit/r2_candidates.json`): cvw, opentitan, common_cells, zipcpu at r1 commits; ice-chips-verilog at 370c1e54.
- Two flags added to source_audit.py (default_over_input_bound_configured -> parameter_configured; functional_duplicate_of_r1). ice-chips clone mapping added; r1 behaviour and files unchanged (r1_offline 46e30e8f).
- Offline: 8 eligible pending tools, 4 parameter-configured, 6 excluded. ice-chips 74283/7485/74181 excluded by R1 (no per-file licence).
- cvw over the 4-per-project cap; shortfall 32 tasks and 9 projects.
*Proposal (`docs/collection_b2_plan.md`):*
- 12 tasks: ascon (ready), PRESENT-SBOX, OT-HAMDEC22, OT-HAMENC22, CVW-CLMUL, CVW-RESULTSIGN, CVW-SHA256SIG, CVW-CMP16 (configured), ZIP-ISCACHE (configured), CC-SUBPERHASH (at risk: `return` in the reference), ICE-74283 and ICE-7485 (need an R1 decision).
- Same contract as b1. A scope check of every description before review.
- No new packager support needed; dependency packaging proposed for later.
*Decisions needed:* parameter-configured tasks; the R1 exception for ice-chips; the list itself. Next: Mac `source_audit.py tools --audit r2 --checker formal_equivalence/v3`.
*Tests:* test_source_audit_r2 (4; offline reproducible) pass here.

**D-102 — collection_b2 fixed at 6 tasks and prepared (specs, descriptions, scope checks, AI reviews, v5 packages); loop-probe wording corrected. Mac validation pending; no runner, lock or bundle yet. No model calls, jobs, installs, fitting, staging, commits or pushes.** 2026-10-19
*Mac (Codex, user-reported):*
- test_source_audit_r2 4/4.
- r2 tools passed for CVW-CLMUL, CVW-SHA256SIG, CVW-RESULTSIGN, CVW-SATCNT2, CVW-PACKER, OT-HAMDEC22, OT-HAMENC22; CC-SUBPERHASH failed.
- Parameter-configured tasks were not validated by that run.
*User decisions:* declared non-default parameters allowed (one meaningful configuration per task, frozen before runs, same task-family group); ice-chips stays excluded; the 4-per-project cap is respected without forcing the count.
*Cap applied across b1 and b2 together, because they pool.*
*List:* ot_ascon_sbox, present_sbox, ot_hamming_enc22, ot_hamming_dec22, cvw_clmul, cvw_comparator16 (WIDTH 16, frozen with its reason).
*Dropped:* CC-SUBPERHASH (tools failed); ZIP-ISCACHE (`default_nettype none` needs wrapper support, proposed and not built); SATCNT2 (trivial); PACKER, SHA256SIG and RESULTSIGN (cvw cap; next if the cap is meant per batch).
*Checks done:*
- Description models vs reference emulations: 0 disagreements (exhaustive or 100k random, plus decoder corruptions, plus all v5 vectors).
- Worked examples checked; conditional-rule scope recorded per spec.
- Six AI reviews appended (not independent).
- Validation candidates P1 and W1–W3 fixed before tools, all passing the language scan.
- Packages in `external_sources/task_packages/v5_collection_b2/`; ascon byte-identical to its validated package.
- test_collection_b2_specs 8 tests (1 real-tool for the Mac); full offline suite 681 run, 53 skipped, OK.
*Correction:* the loop-probe and b1 #15 statements now say that exhaustive Icarus simulation shows matching observed outputs for the tested setup (one vector order), not absence of internal state (V1 has a latch and passes). Records and labels are unchanged.
*Next:* Mac package validation (`docs/collection_b2_plan.md` §9); then the b2 batch configuration, lock, bundle and runner (§10).

**D-103 — Module renaming keeps end labels consistent (module_rename/v2); the two Hamming packages regenerated in a new directory; validation always writes a report. No model calls, submissions, installs, fitting, staging, commits or pushes.** 2026-10-19
*Mac (Codex, user-reported):* b2 validation passed for ot_ascon_sbox, present_sbox, cvw_clmul and cvw_comparator16. ot_hamming_enc22 and ot_hamming_dec22 failed the scripted preflight, with no report written.
*Cause:* the renamed core kept the source's `endmodule : prim_secded_hamming_22_16_*` label. Yosys and Icarus reject a mismatched end label. The same label reached the gate reference copy and the reference-as-candidate self-check.
*Fix:*
- `diff_sim.rename_top` renames the matching `endmodule : <old>` label of the module it renames (code-aware: comments, strings, other modules and non-matching labels untouched). `formal_gate.reference_as_candidate` does the same for its top.
- Unlabelled text is renamed byte-identically (VerilogEval refs tested; golden passes).
*Bytes:*
- Only the two Hamming packages change: `_ref.sv`, plus a manifest record `module_rename/v2`. Package version stays v5, because the gate, prompts and vectors are unchanged and the reviews still bind.
- Every earlier package directory (v2–v5 and the collection sets) rebuilds byte-identically; tested.
- The regenerated set is in `v5_collection_b2_r2` (4 packages byte-identical to the validated ones). The failed first build `v5_collection_b2` is kept.
*Validation:* stage exceptions are recorded as failed checks with errors (`summary.stage_errors`), so a report is always written.
*Tests:* test_module_rename (16). Full offline suite 697 run, 53 skipped, OK.
*Next:* Mac validation of the two Hamming packages and the regressions (`docs/collection_b2_plan.md` §11); then the b2 batch configuration (packages from v5_collection_b2_r2), lock, bundle and runner.

**D-104 — collection_b2 launch-ready but NOT submitted: batch settings, lock, bundle and runner; commit lists and messages; launch path rehearsed. No submission, live model calls, installs, GBT fitting, staging, commits or pushes.** 2026-10-19
*Mac (Codex, user-reported):*
- 24 targeted tests passed (test_module_rename 16, test_collection_b2_specs 8).
- ot_hamming_enc22 and ot_hamming_dec22 pass all checks from v5_collection_b2_r2 (4/4 each; `results/task_packages/*_v5_b2r2_validation_r1.json`). Regression packages ot_ascon_sbox, cv32_ff_one and oc13_qadd pass (`*_v5_d103_regression.json`). With the four from D-103, all six b2 packages are validated.
- Full suite 697 tests, no failures, 1 skip (scikit-learn).
*Batch:*
- `pilot_batch.py --batch collection_b2`: 6 tasks, seed 0, packages v5_collection_b2_r2, and exactly b1's contract and policy (tested equal), so b1 and b2 pool.
- Lock f8394706 (36 inputs); bundle a36f2378.
- `nscc/run_collection_b2.pbs` is b1's runner with the batch name changed (tested: only comments differ).
- Reviews bind (6, AI, not independent).
*Runner test:* test_collection_b2 (6 tests). The scripted 6-run batch through the real loop gives 6/6 solved, 18 candidates and 6 language rejects; formal_gate/v4 records; the checker receives v3 with a 10 s replay budget; adapter phases 6+6; 3 projects.
*Commits:*
- C5 code: 31 files (9 modified, 22 new), none under results/; main, then cherry-picked onto collection-b1-launch as collection-b2-launch.
- C6 evidence: 59 files (collection-b1-r1 report and trajectories, inventory, review, loop probe, nine package validations); main only.
- Server logs, candidate sources and scratch excluded.
- Messages in `../commit_msg_d104_c5.txt` and `../commit_msg_d104_c6.txt`.
*Rehearsal (VM scratch clones):*
- The cherry-pick is clean. The NSCC-like checkout at e5f0da6 with A1, A2 and b1 untracked fast-forwards to C5′ with all three inventories identical before and after; a rerun is idempotent.
- A main-based commit is refused (not a fast-forward). Evidence on the launch branch is refused (would overwrite 44 untracked b1 paths).
- After the update: unbundle 36, lock regenerates, bundle reproduced, packages rebuild identically, 36 tests OK.
- Three Mac-only package-comparison tests now skip where their directories are absent.
*Also:* removed the extra blank line at the end of this log.
*Estimate:* 0.02–0.2 M tokens typical (worst about 0.36 M); 5–20 min on one A100; walltime 2 h.
*Next:* the `docs/collection_b2.md` §7 steps, each on explicit authorisation.

**D-105 — collection_b3 PREPARED (4 tasks, 3 new projects), Mac validation pending. Source audit r3; packager rule `nettype_restore/v1`; BSD licence detection. No model calls, jobs, installs, fitting, commits or pushes.** 2026-10-23
*Context:* Codex fitted exploratory GBT models on b1 (29 labelled states, training only, no validated claim). The repair policy is NOT changed on that basis; complete histories are still needed.
*Audit r3:* 10 candidates declared before screening; 6 eligible pending tools, 4 excluded (duplicate; two over R6 size; one submodule/licence).
*Selected:* nyuzi_reciprocal_rom, secworks_sha256_k, caliptra_axi_addr (r3) and zipcpu_iscachable (r1, parameter-configured; regions frozen 2026-10-23: FLASH 01000000/FF000000, BKRAM 10000000/FFF00000, SDRAM 40000000/C0000000, as sized literals). Not selected: CAL-ECCADD8 (trivial), CAL-ECCMUL (checker cost), SECWORKS-SHA512K (reserve).
*Packager:* `nettype_restore/v1` declares wrapper ports as `wire` and restores `default_nettype wire` only when the source leaves `none` in force (`resetall` counts as a restore). Applies to secworks_sha256_k and zipcpu_iscachable. All earlier packages byte-identical (tested).
*Audit code:* BSD licence text recognised; r1/r2 offline results unchanged.
*Specs:* description models agree with source emulations on all inputs or 100,000+ samples and all v5 vectors (0 disagreements); P1 + W1-W3 per task, all in rtl_language/v1, each wrong candidate exposed by at least one v5 vector. Four AI reviews appended (collection_b3 only; NOT independent; NOT human certification).
*Drafts:* three draft spec/package versions (a forbidden word in a description, unsized parameter values, example number bases) were moved to `URECA/_to_delete/d105/` before any tool run.
*Packages:* `external_sources/task_packages/v5_collection_b3` (20 files).
*Tests:* test_collection_b3_specs (13; r3 offline reproducible; 1 skip here: real-tool validation needs Icarus/Yosys). VM suite 716 tests, OK, 54 skips.
*Next:* Mac validation and r3 tools (`docs/collection_b3_plan.md` section 8). Then, on authorisation only, the b3 batch settings, lock, bundle and runner.

**D-106 — B3 Mac qualification and launch setup.** 2026-10-23
*Authorisation:* user asked Codex to fix the packaging and proceed to live NSCC runs.
*Fix:* optional explicit source-port mapping; SHA-256 maps task `K_val` to source `K`. Original failed package preserved. Corrected set `v5_collection_b3_r2`; other three packages byte-identical. Prompt reviews still bind.
*Evidence:* four real-tool validations pass; 75 targeted packaging/default-path tests passed. B3 batch tests pass, including four scripted runs through the real loop/report/adapter with fake model/checkers (12 candidates, four language rejections, four solves). This is pipeline testing, not live results.
*Launch:* collection_b3 uses the exact b1/b2 contract and repair policy, four tasks, seed 0, max 20 candidates. The 24-file input bundle SHA-256 is `1786e4bc7c38d341ac233340c932951ac4f49b34e94aad7e14f0036eb9dc6c94`.
*Scope:* collection supplies additional histories for exploratory GBT fits; GBT predictions do not control these runs. B3 has not been submitted.

**D-107 — Rolling pool r4 recovered and eight B4 tasks Mac-qualified.** 2026-10-24
*Recovery:* only gen_r4.py was found in Claude outputs; the 52-repository search plan/results and crcchk.py were unavailable. Retrieved eight source files and five repository licences at exact draft commits. Do not claim the broad search was reproduced.
*Tasks:* jt12_pg_detune, jt12_eg_final, jt12_pg_inc, jt51_lin2exp, usbh_crc16, c906_booth_code33, c906_plic_arb4, serv_rf_if. Five new projects; jt12/jt51 share author group jotego (four tasks) for held-out testing. Per-project caps remain satisfied across B1–B4. Existing GBT splitter does not automatically consume relationship_group; future fitting must explicitly use those groups.
*Evidence:* all eight pass offline audit, Icarus/Yosys source checks and complete package validations (correct control proved, three wrong controls caught, self-check and scripted gate loop). Draft model comparisons retained, with correlated-AI limitations. Per-file licences inspected; raw source/licence files remain ignored.
*Prose:* SERV temporary names replaced to avoid internal identifier reuse; natural-language 'always' removed from arbiter prose to satisfy the existing filter. No checker changes or multi-file extension needed. Eight prompt-hash-bound Codex AI reviews, not human certification.
*Batch:* collection_b4 uses v5_collection_b4_r1, seed 0, same contract and policy as B1–B3. Lock and 48-file bundle generated; SHA-256 8cba3b6f1044d8d5e98a857cfc20227b250a3481037b0bdf01a052014d5e172b. Six batch tests including eight scripted runs pass; five provenance/package tests pass. Twenty-one targeted tests pass in total.
*Deployment:* separate NSCC checkout planned, so B3 job 25934993.pbs101 and its queued/running code cannot be disturbed. B3 submission is confirmed by user terminal output; no current scheduler state inferred. No B4 live model call, fit, job, install, commit or push in this step.

Final Mac regression run (2026-10-24): 737 tests, no failures, one skip. The first run exposed a missing explicit human-certification disclaimer in the new review status notes; those notes were corrected and the complete rerun passed.

**D-108 — Commit and prepare separate-folder B4 deployment.** 2026-10-24
*Authorisation:* user said "ok next" after the qualified B4 setup and the proposed commit/transfer step.
*Deployment:* code-only B4 launch branch derives from B3 launch 9ff0242d368aff35cfeff862a1304bebc7257604. New helper clones tracked files into a new sibling checkout; original B3 checkout and raw results are never modified. Expected source base/tip and a clean tracked source are checked; existing destinations are refused. Five deployment tests pass; 16 deployment/B4 targeted tests pass together. Prior full suite: 737 tests, one skip.
*Scope:* commit only the explicit B4 code/spec/test/doc list. Source packages and raw evidence remain outside this launch commit. No fitting, installation, live model call or remote submission during local preparation.

**D-109 — Adopt qualified r5 tasks as collection B5 and prepare launch.** 2026-10-25
*Authorisation:* user said "ok next" after the successful seven-task Mac review and proposed B5 preparation/NSCC launch step.
*Inputs:* seven tasks, six projects, one seed-0 run each; exact B1–B4 repair/checking/model contract unchanged. Canonical specs change only the screening-record metadata; prompt, reference, testbench and gate bytes are identical to the already validated drafts. AI review attribution stays Claude, with Codex Mac qualification recorded, not independent human certification. Drafts retained.
*Family rules:* source_families.json records jotego, Gisselquist and PULP links, plus new jamieiles/wren6991 families. No existing task spec, package or raw record is edited to add those links. Training must apply this explicit grouping manifest; the production project-only GBT splitter is unchanged.
*Checks:* seven real-tool draft package validations passed; canonical qualification repeated in new reports. Six batch tests pass including a scripted seven-run pipeline, plus three spec/family and five checkout-guard tests. Full Mac main suite: 751 tests, no failures, one skip. No GBT fit in this launch step.
*Transfer:* lock pins 42 input files; bundle SHA-256 c0f549ed9c5bcd47310a5ea2eca1d6df730edc882631f99649595401f1d11cee. B5 uses a new sibling NSCC checkout cloned from B4's launch commit, preserving all older code/results. No remote submission during local preparation.

**D-110 — Fix inherited deployment branch collision; retry B5 in a fresh folder.** 2026-10-25
*Observed:* user terminal output verifies transfer/bundle, then fails at `checkout -b collection-run` because cloning the B4 checkout inherited that branch. Setup stopped before prepared marker, input unpacking and qsub. No B5 model call or submission occurred in this attempt.
*Cause/test:* prior tests used a detached source; new regression recreates a source already named collection-run and fails with the same fatal message on the old helper. The helper now checks out the pinned base with detached HEAD; all six deployment tests and nine B5 batch/spec tests pass (15 total).
*Recovery:* fresh transfer folder collection-b5-retry-transfer and fresh NSCC checkout verifiable-stopping-b5-r2. Preserve the failed partial clone and all old results. Only deployment code/docs/tests change; package inputs, policy, model and BATCH_ID=collection-b5-r1 are unchanged. No raw data, training, installs or deletion.


**D-111 — Prepare eight-task B6 collection with bounded multi-file inputs.** 2026-11-01
User requested resuming runs. Seven r6 tasks and the previously validated j80_jump_test form B6; the three packed-array-package failures stay excluded. Fresh canonical Mac validation passed all eight packages, including P1 equivalence, three wrong controls and the scripted loop. Source/prompt/test/checker bytes are unchanged from qualification. Multi-file packaging and measured wrong-control selection are adopted; all 11 unique upstream top/dependency files travel in the 51-file locked input tar. The policy remains seed 0, fixed/hard cap 20, Qwen2.5-Coder 7B, package v5 / formal_gate/v4 / checker v3 / rtl_language/v1; learned stopping is off. Reviews are hash-bound AI reviews, not independent human certification.
B6 is prepared in an isolated checkout; main and all original run records remain untouched. The new launch branch starts at B5's launch commit. Deployment uses a fresh NSCC checkout, and preflight repeats real-tool validation. Direct SSH lacks password authentication from this session; submission therefore requires the user's terminal. No live model call or job submission occurred during local preparation.


**D-112 — B6 preflight timeout; exclude Barrett for a seven-task retry.** 2026-11-01
Downloaded job 26083531.pbs101 at dc7a56c: all code/input/version/review checks passed, but abr_barrett P1 and the scripted correct candidate reached solver_timeout under the fixed 60 s budget. There is no live seed folder and zero new training data. Wrong controls and self-equivalence worked. Mac qualification had passed, but its proof time was near the limit; NSCC's result takes precedence for launch eligibility. Preserve this UNKNOWN and all failed-run artifacts.
Prepare collection-b6-r2 in a fresh checkout from the original B6 launch commit. Exclude Barrett without changing its controls or timeouts; retain the other seven package bytes and the existing collection contract. Lock the 45 required inputs in a new bundle. This is an explicit pre-collection tool-cost exclusion, not selection on model success. No original labels or GBT artifacts change.

**D-113 — Prepare collection B7 (PMP + ALU).** 2026-11-02
*Inputs:* c910_pmp_comp_hit (r7) and jku_alu16_flags (r8). Both are sourced probe-first and fully validated on the Mac with the unchanged B6-retry checker: P1 equivalent, W1–W5 counterexamples with measured mismatches exactly as predicted (PMP 385/2/1/2/81; ALU 8/18/38/39/121), scripted loop/adapter pass. Codex's prompt-hash-bound AI reviews were appended; these are not human certification.
*Settings:* B6 contract and policy unchanged; one seed-0 run per task. 13 locked inputs; bundle 7323ab83…. Task specs and package bytes are the validated ones.
*Grouping:* openc910 → family:thead (3/4 project tasks, 7 family tasks); new family:muehlbachler-jku. The JKU-course link is metadata only, because it cannot change any current split.
*Excluded:* cva5_fp_sticky and uhd_fixed_to_float (Icarus failures on unchanged sources); no patching.
*Overturn if:* NSCC preflight fails for either task. Then drop that task without changing budgets or controls.

**D-114 — Late-recovery stages A and B, pooled 545-decision dataset (recorded retrospectively).** 2026-11-02
*What:* B7 and late-recovery stages A (seed 1) and B (seed 2) on four capped tasks were collected and pooled with B1-B7 at seed 0. The pool has 545 labelled states (70 positive, 475 negative) and 15 censored, from 43 histories of 35 tasks in 16 families (`work/late_recovery_b_review/pooled_dataset_unfitted.json`). The Mac-refit history GBT (`results/gbt/late-recovery-refit-mac-2026-11-02-r1`) became the comparator.
*Finding:* every training success came by attempt 8, so there were no late positives to learn from. On the replay, GBTs saved about 55-58% of tokens while losing the four Prob079 repeats.
*Note:* reconstructed from the 2 Nov and 7 Dec session handoffs; the stage folders and `docs/late_recovery_probe.md` and `docs/late_recovery_stage_b.md` hold the primary record.

**D-115 — Neural stopping comparisons (MLP, text inputs, next-attempt target): no fix for late recovery.** 2026-12-08
*Setup:* all offline on the Mac, on the same 545 decisions, folds and weights as the GBT, with VerilogEval evaluation-only and settings frozen before scoring. Folders: `work/neural_mlp_history_2026_12_07`, `work/neural_text_2026_12_07` and `work/neural_hazard_2026_12_08`; results in `results/neural/*`.
*Results:*
- 1x16 MLP: Brier 0.1381 vs GBT 0.1542; 80/80 saves 10.91% vs 2.15%; 76/80 saves 46.94% vs 57.86%.
- Text inputs (8 features vs TF-IDF): Brier 0.1351 vs 0.1454. TF-IDF saves 11.30% at 80/80 and 51.42% at 76/80. Text shifts between training and VerilogEval reflections.
- Next-attempt target: Brier 0.151 vs an attempt-bucket baseline at 0.144.

Every model still lost Prob079 at 76/80.
*Decision:* the bottleneck is data (no late positives), not architecture, so a bounded late-recovery collection followed (D-116).

**D-116 — Wave C late-recovery collection (C1, C2) and audits.** 2026-12-09
*Design:* `work/late_recovery_wave_c/PLAN.md` (v2; v1 superseded). Ten hard capped tasks under the unchanged collection contract (package v5, formal_gate/v4, checker v3, rtl_language/v1, fixed 20). New seeds only: C1 used seeds 1 and 3 (launch commit 2cfc364), C2 seeds 2 and 4 (c6678f8, C2 job 26440784.pbs101). The C2 divergence gate, the expansion rule and the end-on-zero rule (record the denominator and end the campaign) were fixed in PLAN.md before outcomes. Launch reviews are in `work/late_recovery_wave_c/launch_reviews/`.
*Audits:* both clean. C1: 472 seed checks, 184 candidate hashes, 7 truncations; serv_rf_if stays censored. C2: 324 seed checks, 123 candidate hashes, 2 truncations, 114 labelled decisions.
*Result:* 5 late successes in the 16 runs that reached attempt 9, across 4 tasks and 4 families: c906_plic_arb4 s1@14, cvw_clmul s1@19, jt12_pg_inc s2@9, ot_hamming_enc22 s3@18 and s4@14. Late training examples come from only 3 tasks, and late successes did not reliably repeat across seeds.

**D-117 — Frozen Wave C refit: prediction only, no stopping gain; rule conflict open.** 2026-12-09
*Plan:* frozen before C2 outcomes (`work/wave_c_refit/plan.json`). GBT and MLP were each trained on original vs original+Wave C data, scored on the same rows with the same weights, and replayed on the frozen grid. An implementation correction made before fitting (`diagnostics.duplicate_group` IDs renumbered per build scope) was recorded in `plan.json`; it involved strict membership checks and a C1+C2 regression check. Design and thresholds were unchanged.
*Result:* `prediction_only_no_stopping_gain`. The GBT's 80/80 savings rose 2.15% → 23.83% and the MLP's 10.91% → 20.99%, but both failed the no-harm rule: original-row Brier +0.0079 (GBT) and +0.0254 (MLP), against a limit of 0.005. The models became less pessimistic about every late attempt instead of identifying recoveries; GBT's mean late-negative score rose 0.033 → 0.070.
*Open:* the wave-level collection rule says "expand". The user and supervisor must choose between expanding the collection, a fresh evaluation, or a write-up.

**D-118 — LSTM sequence experiment: no evidence that attempt order helps.** 2026-12-10
*Plan:* frozen before any fit on real labels (`work/lstm_sequence_2026_12_10/plan.json`).
- One-layer numpy LSTM, hidden size 4, fitted with L-BFGS.
- Each decision sees states 1..k of its own run, with memory reset per run.
- Control: the same architecture on the current vector only.
- Comparators: the pooled GBT and MLP, on the same 821 decisions, folds and weights.
- Prefix-invariance checks on training and replay.
*Result:* `no_evidence_order_helps`. At 80/80, LSTM-sequence saves 0.00% in all 5 seeds, against GBT 23.83%, MLP 20.99% and the control 17.75%. Pooled Brier: sequence 0.2398, control 0.1738. Mac run and reload verification passed.

**D-119 — Failure diagnostics of the stopping controllers (diagnostic only).** 2026-12-14
*Scope:* from saved predictions, models and trajectories only. No new variant was trained; seed-0 fold refits were used only as checked reconstructions. Folder: `work/failure_diagnostics_2026_12_14/` (REPORT.md, scripts, `out/`); `run_all.py` regenerates it (it needs pandas, tabulate and matplotlib, which `.venv-gbt` lacks).
*Verified:*
- All five of Codex's observations reproduce.
- The pipeline is correct: preprocessing, state resets, masking, weights and output extraction.
- **LSTM-sequence collapse.** In all 5 seeds the input, forget and output gates are always open (|w| ≤ 0.011, biases 4-15), so the cell is an unforgetting integrator. It saturates in 35 of 39 runs that reach attempt 9, after which late scores ignore all inputs. 60% of late predictions are frozen. It memorises runs: Brier at attempts 9-19 is 0.004 in-sample against 0.261 held-out.
- **All models.** No model ranks late recoveries above late failures. GBT is dominated by `cumulative_tokens` and `candidate_lines` (exact TreeSHAP by enumeration). The replay's late positives are 37 of 40 from Prob079.
- **Next action.** The planned next rung and action are fixed in `context_after` before the stop decision, so they are leakage-free, but they differ from the current rung in about 7% of decisions and in none after attempt 8. 33% of next actions are rerouted by duplicates, and 6 of 9 late successes came from a rerouted `reason_then_generate`.
*Recommended, not run:*
1. Bounded state (GRU, or a clipped or normalised LSTM with a gate-bias penalty).
2. Incremental vs cumulative inputs.
3. A history-window ablation.
4. Inner-fold capacity and regularisation selection.
5. An Adam optimiser with early stopping.

A Transformer only if these show a sequence signal; GBT plus a small language model needs new model calls.
*Overturn if:* the diagnostics fail to reproduce on the Mac's saved artifacts, or bounded-state models also saturate.
