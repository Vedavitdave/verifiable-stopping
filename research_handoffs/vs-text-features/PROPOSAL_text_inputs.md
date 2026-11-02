# Text-derived inputs for the next GBT comparison — proposal (Claude, 2026-11-02)

**Status: proposal only.** No record, label, checker rule or model was changed. No model call, training,
job, install, commit or push. TinyTapeout sourcing is paused; r9 candidates stay excluded; the licence
policy is unchanged.

## Data and method

- **Source:** the stored repair histories of B1–B6, seed 0. That is 41 runs, 465 iteration records and
  444 failed-candidate states (213 compile failures, 48 language rejects, 183 evaluated). B7 was excluded
  because it is still running. Archived as `_inputs/histories_b1_b6.tar`.
- **Manual sample:** 11 runs across 9 source families: axis, cv32, cvw, OpenTitan, T-Head ×2, serv, jt51,
  Hazard3, UHD and j80. I read these record by record. The examples are in `examples_text_inputs.csv`.
- **Prototype:** `text_inputs.py` computes every input for every state and writes
  `text_inputs_all.json`. It is read-only.
- **No later outcomes.** Each value uses only the current record and earlier records of the same run.
  - No label, pass flag of a later candidate, or end-of-run field is read.
  - I deliberately did **not** correlate any input with labels. That would turn the GBT comparison into
    a post-hoc selection.
  - The vocabulary for the error classes was chosen by reading compiler messages, not outcomes.

## Is the input available at the decision?

In `run_ace_loop.py`, the reflection on candidate *i* is written before `coord.decide()` runs for state
*i*. So these are all available when the stopping decision is made:

- the compiler, simulation and language output for candidate *i*;
- the reflection on candidate *i*;
- everything from earlier candidates.

**Caveat.** If a future controller decides *before* paying for the reflection, it would only see the
reflection on candidate *i−1*. Compute T3 and T5 in both forms: lag 0 (current design) and lag 1.

## Proposed inputs

| # | Input (prototype field) | Built from | Coverage in B1–B6 | What it might tell us |
|---|---|---|---|---|
| T1 | `ce_class` ∈ {driver_kind, constant_expr, index_select, declaration, interface, syntax, other} | compiler error lines of *i* (identifiers and numbers masked) | 213 compile failures: syntax 72, driver_kind 59, constant_expr 39, declaration 30, index 6, interface 2, other 5 | Some error types are one-edit fixes (wire/reg, a missing declaration). Others, like constant-context misuse, suggest the model doesn't understand the construct. Proposed: 3 one-hot groups to limit inputs (driver+declaration+interface / constant+index / syntax). |
| T2 | `ce_seen_before`, `ce_same_as_previous_failure` | fingerprint set of *i* vs earlier failures | 103/213 repeat an earlier fingerprint; 72 repeat the immediately previous one | The repair is circling on a compile error. This is a text-level version of cycling. Existing features count compile failures but do not say whether the error is the **same**. |
| T3 | `refl_max_similarity_to_earlier` (token Jaccard), `refl_same_category_streak` | reflection *i* vs earlier reflections | median similarity 0.32; 44 states ≥ 0.8; streaks up to 6 | The repair explanation has stopped adding information. The existing `min_novelty` measures code novelty, not advice novelty. Hazard3 it3 and c906_plic it5 repeat advice verbatim. |
| T5 | `refl_cites_error_identifier` | identifiers quoted in compiler output of *i* vs reflection *i* | 55 cite / 30 do not (of 85 compile failures with quoted identifiers) | Whether the advice is localised to what the compiler actually complained about. It echoes the earlier "localisation 0/143" finding. |
| T4 | `refl_confidence`, `refl_hedge_words` | reflection *i* | confidence ∈ {1.0, 0.95} only; hedges in 8/441 | Ordinary uncertainty. **Recommended: report it, but do not add it.** It is near-constant. |
| T6 | `refl_info_request` | reflection *i* + raw reflection | **0 genuine cases** (3 keyword hits, all false positives) | Not measurable in existing data (see below). |

**Recommended set for the comparison:** T1 (3 groups) + T2 (2) + T3 (2) + T5 (1) = **8 inputs**.
This is a deliberately small set, because there are only 410 labelled decisions from 33 problems.

## Asking for information vs ordinary uncertainty

**Asking for information** means:
- an explicit statement that the *specification* lacks something needed ("the description does not
  specify the reset value"); or
- an explicit request to the user.

It is about the task being under-specified, and it calls for a different action: ask, or stop and flag.
Another repair attempt does not address it.

**Ordinary uncertainty** means hedging about the model's own diagnosis ("the current logic **may** be
incorrectly using q") or a lower confidence number. The task is assumed complete; only the diagnosis is
unsure.

**Finding:** the existing histories contain no genuine information requests.
- Keyword hits are about code: "ambiguous" multiple drivers, "clarify order of operations",
  "insufficient bit width".
- The reflector is constrained to a JSON schema with no question field.
- The generator's prose is not stored (only token counts).
- So T6 **cannot be built retrospectively**. Proposal for *future* collections, with no change to past
  records: log an optional `spec_gap` field (`{missing: <text>, quote: <spec span or null>}`) from the
  reflector, and keep the generator's non-code text. Until then, T6 must not enter the comparison.

## Testing plan (keep related sources together)

- **Folds.** Use the same leave-one-related-source-group-out folds as the current GBTs.
  - Families come from `source_families.json`.
  - Overlap constraints (Hazard3/Nyuzi; muehlbachler-jku when B7 lands) are merged transitively.
  - All states of one task, and all tasks of one group, stay in the same fold.
- **Models.** The same GBT settings: 100 trees, learning rate 0.05, depth 2, minimum leaf 10,
  task-balanced weights.
- **Arms:**
  1. the existing 22-input baseline;
  2. baseline + the 8 text inputs;
  3. baseline + each group alone (T1, T2, T3, T5);
  4. text inputs + candidate_index/remaining_budget only, to see whether text carries signal on its own.
- **Freeze before the run.** Freeze the regexes, masking and similarity measure as they are in
  `text_inputs.py` now. Do not tune them on fold results. If B7 histories arrive, use them only to
  check the classifier's coverage (share of compile failures classed "other"), never outcomes.
- **Report:** the existing metrics per fold group, plus how many states each input is defined for.
  T1, T2 and T5 are undefined outside compile failures and are encoded as 0 with an indicator.

## Limitations

- These are crude text measures: regex classes and bag-of-words similarity. Paraphrased repeats are
  missed (ot_hamming it8: similarity 0.39, but the same category six times). Verbatim repeats with
  different intent would be over-counted.
- The error vocabulary is Icarus-specific. A different compiler needs new patterns.
- T2/T3 partly overlap the existing `no_improvement_streak`, `compile_failures_so_far` and
  `min_novelty`. Gains may be small. Check the correlations within training folds only.
- 33 problems is small. Any difference should be read per fold group, not as one pooled number.
- Reflection text comes from the same 7B model as the generator. These inputs measure the loop's own
  narration, not an independent check.

## Files

- `PROPOSAL_text_inputs.md`: this proposal.
- `examples_text_inputs.csv`: real examples per input, with values and interpretation.
- `text_inputs.py`: read-only prototype; run as `python3 -I text_inputs.py <histories> <out.json>`.
- `text_inputs_all.json`: computed inputs for all 41 runs (no labels).
- `_inputs/histories_b1_b6.tar`: the records read.
- `INVENTORY.sha256`: checksums.
