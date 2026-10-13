# Task description review checklist

Complete this checklist for every packaged task before it is used in a live batch.

- The review that authorises a task for a batch is recorded in `verilog_eval_demo/task_specs/description_reviews.json`. It is bound to the exact prompt SHA-256 and names the batch it approves.
- Every review is attributed truthfully: an AI technical review is recorded as such, with the model that performed it and who requested it. It is never described as human certification.
- **For the authorised pipeline-validation pilot (`pilot_batch_a`), the AI technical review is the required review. Independent human certification is not a requirement for it.** Whether a later batch (for example, a dataset meant for model claims) needs human certification is a separate decision.
- A changed prompt means a new package version, and the review must be repeated.
- The specs' `description_audit.human_review` field (`status: pending`) is frozen inside package v2, because changing it would change the package hashes. It means only "no human review performed". It is not an open requirement for this pilot.

Review the generated `<id>_prompt.txt` next to the source file. Do not review the spec alone.

## Checklist

**A. Interface**

1. Port names, directions and widths match the reference wrapper (`RefModule`) exactly.
2. Multi-bit ports are zero-based. The prompt does not ask for parameters.

**B. Completeness, for binary inputs**

3. For every combination of 0/1 inputs, the text determines every output bit. Check by mentally evaluating at least:
   - all-zeros;
   - all-ones;
   - one "edge" input, such as in = 0 or select = max;
   - one ordinary input.
4. The special cases the reference handles are stated explicitly, for example zero input or the disabled case.
5. Bit ordering is unambiguous: which bit is "highest", and how output bit k relates to input bits.
6. Each worked example in the text matches the reference. Re-derive it by hand, or check it with the validation report.

**C. No leakage**

7. No reference code, no internal signal or module names, and no parameter names.
8. The description states behaviour, not the reference's implementation trick. A defining formula is acceptable; the source's construction is not. For example, bitscan must not describe the source's reverse-and-isolate trick.

**D. Scope and consistency**

9. The shared binary-input sentence is present, and the description adds no X/Z behaviour.
10. The description says "purely combinational" when that is the case and mentions no clock or state.
11. The wording style matches the other packaged tasks (VerilogEval-like, plain English).

**E. Record**

12. Reviewer, date, the prompt SHA-256 reviewed, findings and any requested edits are written into the spec.

## Current status

| Task | Prompt reviewed (v2 sha256, first 16) | Review authorising `pilot_batch_a` | Independent human certification |
|---|---|---|---|
| `oc26_mux4to1` | `70b5bf71b16ecbc2` | Codex (AI technical review, at the user's request), 2026-10-13: approved. Also reviewed v1. | not performed; not required for this pilot |
| `oc22_gray2bin` | `97771f3b943fed28` | Codex (AI technical review, at the user's request), 2026-10-13: approved | not performed; not required for this pilot |
| `oc02_bitscan` | `b8f11efa4ffab4be` | Codex (AI technical review, at the user's request), 2026-10-13: approved | not performed; not required for this pilot |

The machine-readable records are in `verilog_eval_demo/task_specs/description_reviews.json`, bound to the full prompt SHA-256.
Codex's approval was given at the user's request for this pipeline-validation pilot. It is **not** independent human certification.

Points for the reviewer to look at specifically:

- **gray2bin:** the text gives both "the binary number this Gray code represents" and the XOR formula. Confirm that the two agree and that this is not too much of a hint.
- **bitscan:** the port is named `in`. Check that this does not confuse the model.
- **bitscan:** confirm that "highest-numbered bit" is unambiguous about direction.
