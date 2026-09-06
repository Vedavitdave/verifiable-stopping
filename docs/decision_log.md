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
