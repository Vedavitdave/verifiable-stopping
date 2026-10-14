# Generated-code language contract and handling of unsupported candidates (proposal)

**Status, 2026-10-14: IMPLEMENTED as `rtl_language/v1` / `formal_gate/v2` / package v3 (D-90); see `docs/pilot_batch_a2.md` for the implemented contract, which supersedes the drafts below where they differ.** History: D-86, D-87 (proposals), D-89 (approved restriction).

- Nothing is implemented in the loop, gate, packager or adapter.
- Regression fixtures and a read-only construct probe are added; their real-tool layer runs on the Mac.
- `pilot-a-r1` is preserved and is not relabelled.
- Nothing has been submitted, collected, fitted, installed or committed.

## 1. What happened in pilot-a-r1 (user-reported)

- Three bitscan runs ended `success_gate_unresolved`. In each, a candidate **passed the pinned Icarus test**. Yosys then **failed to elaborate the candidate**:

  ```
  ERROR: Can't resolve task name `\break'.
  ```

- No equivalence verdict was obtained.
- **Reviewed 2026-10-14** from the local copy of the NSCC results (`results/ace/pilot_batch_a/pilot-a-r1/`). The three halted candidates contain real `break` keyword tokens. They are pinned as fixtures in `tests/fixtures/language_contract/pilot_a_r1/`. Causes are recorded separately in `results/ace/pilot_batch_a/diagnostics/pilot-a-r1/`. The full nine-run results are in `docs/pilot_batch_a_results_r1.md`.

## 2. Diagnosis

- `break` is a SystemVerilog jump statement (IEEE 1800). It is not part of Verilog-2005.
  - **Icarus** runs with `-g2012` (the ACE verifier's flags) and accepts it.
  - **Yosys** `read_verilog -sv` does not implement it and parses `break;` as a call to a task named `break`. The error message names that task.
- The verifier's `elaborate()` therefore fails on the **candidate side only**. The reference elaborates, and its preflight passed.
- The verifier reports this as result `UNKNOWN/TIMEOUT` (`formal_equivalence.UNKNOWN`), reason `tool_error`, with detail `elaboration of candidate failed: …`.
- formal_gate/v1 has no separate class for this case. Icarus PASS plus an unknown formal result means `halt_unresolved`, so each run stopped at its first apparent pass.

This is a **language-support gap between the two checkers**. It is neither a functional result nor a checker disagreement about behaviour. Under Icarus semantics, a `break` scan of this kind can be completely correct: the reconstructed fixture differs from the reference on 0 of 65,536 inputs.

## 3. Old runs: preserved, never relabelled

- The trajectories, censored labels (`success_gate_unresolved`), report and logs of `pilot-a-r1` stay exactly as written.
- These runs are **not** ordinary failures. They are **not** successes either: the candidate was never proven equivalent.
- The cause will be recorded in a separate, read-only diagnostic side file, `results/ace/pilot_batch_a/pilot-a-r1/diagnostics/unresolved_causes.json`. Each entry gives the run, iteration, candidate hash, Yosys error line and cause `candidate_frontend_unsupported:break`.
  - The adapter never reads this file for labels. It may only be used for reporting.
- Nothing in the batch directory is overwritten.

## 4. Proposed language contract (`rtl_language/v1`), revised 2026-10-14

The contract has **three kinds** of entries. Frontend acceptance is necessary, never sufficient.

| Kind | Meaning | How decided |
|---|---|---|
| **Frontend-unsupported** | The Yosys frontend used by the formal flow cannot read the construct. | Probe: rejected by Yosys on **any** build that runs the batch. |
| **Policy-excluded** | Both frontends read it, but it has no place in a combinational, formally checked design, or its simulation and formal meanings can differ. | Written policy, independent of the probe. |
| **Permitted** | Neither of the above. | Probe result "both" **and** not policy-excluded. |

Permitted does not mean "will be proved". Scope checks (for example, stateful cells give `scope_violation`), timeouts and other unknowns still apply as they do today.

**Mac probe, `results/language_contract/probe_mac_r1.json`** (Icarus 13.0, Yosys 0.69+post Homebrew 143eb14):

| Construct | Verdict | Yosys message |
|---|---|---|
| `break` | Icarus only | `Can't resolve task name '\break'` |
| `continue` | Icarus only | `Can't resolve task name '\continue'` |
| function with `return` | Icarus only | `syntax error, unexpected TOK_ID` |
| `while` inside `always` | Icarus only | `While loops are only allowed in constant functions!` |
| `always_comb`/`logic`, `casez`, plain function, `generate for`, `int` + `++`/`+=`, `unique case` | both | — |
| `initial` block, `$display` | both | — (accepted by the frontend, but see policy) |
| `$clog2` with a non-constant argument (from pilot-a-r1, not probed) | Icarus only | `Failed to evaluate system function '\$clog2' with non-constant value` |

**Second gap found in the real records (pilot-a-r1):** non-constant `$clog2`. In all three seeds, candidate 1 used `$clog2(in + 1)` on a signal. Yosys refused it (`Failed to evaluate system function '\$clog2' with non-constant value`); Icarus ran it and failed the test. The gate correctly continued, but no formal verdict was obtained. Constant use of `$clog2`, such as in parameters, is ordinary Verilog. **Policy question for review:** the draft excludes all system tasks and functions, which would also exclude constant `$clog2`. The alternative is to exclude system *tasks* and only non-constant uses of system *functions*. A lexical check cannot tell a constant argument from a non-constant one. So the simple, checkable rule is to exclude every `$`-name in candidate code. That is the recommendation, but it is your call.

**NSCC probe still required.** The NSCC Yosys is a different build (conda `0.69+`, 9f09efcdb). The frontend-unsupported list is the union of both machines' rejections. Preflight re-runs the probe and refuses if any verdict differs from the frozen file.

**Proposed entries:**

- **Frontend-unsupported:** the keywords `break`, `continue` and `return`, and `while` used outside a function. The prompt prohibits `while` everywhere, for simplicity; this is a policy choice to review.
- **Policy-excluded:**
  - `initial` blocks: the simulation start value is invisible to a combinational proof, and the two checkers can disagree.
  - System tasks and functions (`$display`, `$finish`, and others): Yosys ignores them; they have no hardware meaning.
  - Delays (`#`): not synthesizable, and they are timing that the formal check ignores.
  - `fork`/`join`, `wait`, `force`/`release`, `deassign`: not synthesizable.
- **Permitted:** everything else that is in today's combinational scope.

**Prompt sentence.** This goes in the packager header, identical for every task. It lists prohibitions only and gives no hints:

> Write synthesizable Verilog. Do not use `break`, `continue`, `return` or `while` statements, `initial` blocks, delays, `fork`/`join`, `wait`, `force`/`release`, or system tasks and functions such as `$display`.

### Approved for the narrow pilot (2026-10-14, D-89)

**Pilot restriction (user-approved):**

- **System names:** prohibit **all system tasks and functions**, meaning any `$`-name in candidate code. This includes constant `$clog2`.
- **Unsupported constructs:** prohibit the frontend-unsupported constructs identified so far: `break`, `continue`, `return`, and `while`.
- **Policy exclusions:** prohibit `initial` blocks, delays, `fork`/`join`, `wait`, and `force`/`release`.

**How this is described:** as a restriction of this pilot's checking setup, **not** as invalid Verilog. Constant `$clog2`, for example, is ordinary Verilog. It is excluded only because a simple, checkable rule is needed and the pilot's formal flow cannot read every use. The prompt sentence and the language notice must both say "for this pilot". Neither may say or imply that the construct is wrong Verilog.

**Revised prompt sentence (draft):**

> For this pilot, use synthesizable Verilog without `break`, `continue`, `return` or `while` statements, `initial` blocks, delays, `fork`/`join`, `wait`, `force`/`release`, or any system task or function (any name beginning with `$`, such as `$display` or `$clog2`). These are restrictions of this pilot's checking setup.

**Scanner requirements (implementation pending):**

- A **system name** is a token that starts with `$` at a token boundary.
- These are **not** system names:
  - `$` inside an identifier (`a$b` is one identifier);
  - anything inside an escaped identifier (`\$x` and `\break` are identifiers);
  - comments (`//`, `/* */`);
  - string literals (with `\"` escapes).
- Keywords match only whole simple-identifier tokens.
- Every hit records the construct, its kind (frontend-unsupported / policy / system name), and the line and column.
- `pilot_diagnostics.code_tokens` already implements this tokenization for the diagnostics, and its test covers comments, strings, escaped identifiers and `$display`. The production lint will reuse or mirror it, with the full unit-test set from §5.

The NSCC probe (`docs/pilot_a_r1_evidence.md` §3) is still needed before the frontend-unsupported list is frozen. The policy part does not depend on it.

## 5. Proposed handling (`formal_gate/v2`), revised 2026-10-14

**Rule: only a *positively identified* contract violation gets language-reject feedback.** A Yosys elaboration failure on its own is never taken as evidence of unsupported language.

1. **Contract lint (before Icarus) is the only source of `language_reject`.** It works on tokens, not substrings:
   - **Lexing:** it strips `//` and `/* */` comments, and string literals `"…"` (with `\"` escapes).
   - **Escaped identifiers** such as `\break` are identifiers, not keywords. Attributes `(* … *)` are skipped, except the sensitivity list `@(*)`.
   - **Keywords** match only as whole simple-identifier tokens. `break_count`, `my_return` and `whiley` are identifiers and are not flagged.
   - **System tasks** are `$`-prefixed tokens; **delays** are `#` outside a parameter override `#(`.
   - **Records:** each hit records the construct, its contract kind, and the line and column. The fixed notice `language-contract-notice/v1` names the construct and line. The candidate is neither simulated nor proved, never counts as success or progress, and the run continues.
   - **Unit tests cover:**
     - comments containing keywords;
     - strings containing keywords;
     - escaped identifiers;
     - keyword-prefixed identifiers;
     - `@(*)` versus attributes;
     - `#(` parameter overrides versus delays;
     - each prohibited construct.
2. **The Yosys candidate-frontend failure stays unresolved.** If a candidate passes the lint, then fails Yosys elaboration while the reference elaborated, it stays `F_UNKNOWN`. Icarus PASS plus that result is **`halt_unresolved` as today**, with the full bounded error recorded. Such a halt is a signal to extend the contract, after a probe and a review. It is never turned into language feedback automatically.
3. **Separation of outcomes:**

| Outcome | Meaning | Decision |
|---|---|---|
| `language_reject` | lint, positively identified | continue, with the language notice |
| `formal_reject` | a replay-confirmed counterexample | continue, with the formal notice |
| unexplained `UNKNOWN` | tool error, timeout, unexplained frontend failure | halt as unresolved |

   The adapter reports `language_reject` under its own field and never as a disagreement or a counterexample.
4. **The pilot-a-r1 halts stay `success_gate_unresolved`.** Their cause can be documented: the real candidates can be shown, after retrieval, to contain a `break` keyword token. That goes in the read-only diagnostic side file only.

## 6. Versions, hashes, reviews and policy changes needed before any re-run

| Item | Change |
|---|---|
| Packager | `task_packager/v3`: the prompt header gains the contract sentence. Package **v3** for all three tasks, with new prompt and manifest hashes. Specs are unchanged. |
| Reviews | New approving reviews of the three v3 prompts in `description_reviews.json`, bound to the new prompt SHA-256s. AI technical review (Codex), attributed as such. |
| Contract | `rtl_language/v1` file with three kinds of entry (frontend-unsupported from the probe on the Mac **and** NSCC; policy-excluded by written policy; permitted), plus the probe report hashes. |
| Gate | `formal_gate/v2`: a token-level contract lint before Icarus is the **only** source of decision `language_reject`, with notice `language-contract-notice/v1` (text and SHA-256). An unexplained Yosys frontend failure stays `F_UNKNOWN`, and Icarus PASS plus that is still a halt. `ace/schema.py` gate sets bump with the contract version. `ace/context.py`: `language_reject` is not progress, like `formal_reject`. |
| Adapter | `stopping_dataset` v4: reads v1 and v2 gate records. v1 halts stay censored. New disagreement kind and features. |
| Batch | A new batch name, `pilot_batch_a2`, so that `pilot_batch_a`/`pilot-a-r1` provenance is untouched. Also: a new lock `pilot_batch_a2.lock.json` and bundle; `POLICY.policy_id` `…/formal-gate-v2`; preflight runs the probe on NSCC tools; the reviewed commit and model digest are pinned as before. |
| Tests | Fixtures from the real pilot candidates (copied byte for byte, pinned by `candidate_hash`). Gate, lint and adapter tests for both layers. The v1 regression tests (this change) are kept. |

**Re-run, after review and implementation:** `pilot-a2-r1`, with all three tasks × seeds 0, 1 and 2 under v3/v2. The prompt changes for every task, so results under v2 and v3 must not be mixed. The cost estimate is the same as pilot A.

## 7. Live pilot results

Recorded in `docs/pilot_batch_a_results_r1.md` (D-88).
