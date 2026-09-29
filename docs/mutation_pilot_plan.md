# Narrow combinational mutation pilot

**Status: AUTHORIZED (D-50) and run once, 2026-09-30. It's a feasibility pilot, not a training
corpus.** It shows that controlled, formally confirmed buggy RTL starting points can be produced
reproducibly for later agent-repair experiments. It doesn't produce them at any scale.

## What this is and is not

- **It is a feasibility pilot, not a training corpus.** It uses four hand-chosen mutations on two
  modules. Nothing here is a sample of any bug distribution, and no split, collection or labelling
  for training exists.
- **The OpenCores files are reference implementations, not proven specifications.** "Mutant ≠
  golden" means *different from this reference RTL*, not *incorrect against a spec*.
- **The verifier scope stays combinational and 2-valued** (D-48, D-49). This covers only `mux4to1`
  (OC-26, `WID=4`) and `gray2bin` (OC-22, `lpm_size=4`) at the exact shipped parameters the formal
  PoC validated. There's no sequential support, no X/Z semantics and no parameter sweep.
- **No LLM and no stopping model are involved.** No agent was called, no repair trajectory was
  collected, and nothing was trained.
- **Only semantic, compile-valid mutations.** Syntax-error mutations are out of scope for this
  pilot.

## Components

| Piece | Location | Tracked? |
|---|---|---|
| Manifest, edit logic, acceptance rule, CLI | `verilog_eval_demo/mutation_poc.py` | yes |
| Unit tests (no EDA tools, no OpenCores files) | `verilog_eval_demo/tests/test_mutation_poc.py` | yes |
| Compact per-mutation records | `results/mutation_poc/records.jsonl` | yes |
| Mutated RTL | `external_sources/mutation_poc/candidates/` | no (gitignored) |
| Compile and formal logs | `external_sources/mutation_poc/runs/<mutation_id>/` | no (gitignored) |

All formal work goes through the reusable verifier `formal_equivalence.check_equivalence` (D-49).
The pilot doesn't duplicate any Yosys, SAT or replay logic.

Run: `python3 verilog_eval_demo/mutation_poc.py`

## Source pinning

Each golden source is pinned to the SHA-256 the formal PoC validated. A unit test checks the pins
against `results/formal_poc/records.jsonl`.

- `mux4to1.v`: `43130abcca24607a3a063bcb96cb1bfe21c2acffc3ac187afdb31a3d8e965af5`
- `gray2bin.v`: `81a28a217f587c82c0cb04c7a1dc34ca7e43ae6bb67101ad78f5761331055e09`

Each mutation also records a `mutation_key`, which is a SHA-256 over the pinned golden hash plus
its edits. If either the source or the edit changes, the key changes.

## Manifest (four mutations, two per module)

Each `old` string was checked against the pinned golden bytes, tabs included, before being written
into the manifest. `count` is the exact number of occurrences required. Edits are applied
simultaneously against the golden text.

| Mutation ID | Category | Edit (count) | Why it is a meaningful bug |
|---|---|---|---|
| `OC26-mux4to1-CBP01` | `case_branch_permutation` | `2'b01: z <= i1;` ↔ `2'b10: z <= i2;` (1 + 1) | Wrong select-to-input mapping. This reuses the validated formal-PoC negative. |
| `OC26-mux4to1-CINV01` | `condition_inversion` | `if (!e)` → `if (e)` (1) | Enable polarity bug: the output is forced to zero while enabled and passes data while disabled. |
| `OC22-gray2bin-OPSUB01` | `operator_substitution` | `^(gray>>i)` → `\|(gray>>i)` (1) | Wrong fold operator in the gray-to-binary prefix. This reuses the validated formal-PoC negative. |
| `OC22-gray2bin-OBO01` | `index_off_by_one` | `gray>>i` → `gray>>(i+1)` (1) | Off-by-one shift: each `bin[i]` omits its own `gray[i]`, and `bin[MSB]` is stuck at 0. |

## Acceptance and rejection rule

A mutation is **ACCEPTED** only if every step below holds, in order.

1. The golden file is present and its SHA-256 equals the pinned hash.
2. Every edit's `old` string occurs **exactly** `count` times, and no two edits overlap.
3. The result differs from the golden source, so the candidate's SHA-256 differs from the golden
   SHA-256.
4. The candidate compiles under `iverilog -g2012 -t null`.
5. `check_equivalence(golden, candidate)` returns **`COUNTEREXAMPLE` with the replay confirmed**,
   meaning Icarus reproduced Yosys's exact gold and gate outputs and they differ. Interface,
   parameter, statefulness and vacuity checks all apply, as in the verifier.

**Anything else is REJECTED.** The record is kept with its reason; nothing is silently dropped.

| Rejection reason | Trigger |
|---|---|
| `golden_unavailable` / `golden_hash_mismatch` | golden file missing, or its bytes differ from the pin |
| `replacement_count_mismatch` | an edit's `old` occurs a different number of times than `count` (observed counts are recorded) |
| `overlapping_edits` / `no_change` | edits collide, or they produce text identical to the golden source |
| `compile_failure` | iverilog rejects the candidate |
| `equivalent_mutant` | verifier returned `EQUIVALENT`, so the edit didn't change behaviour |
| `verifier_unknown` | verifier returned `UNKNOWN/TIMEOUT` (its own reason code is kept in the record) |
| `replay_not_confirmed` | `COUNTEREXAMPLE` without a confirmed Icarus replay. This is defensive: the verifier already returns `UNKNOWN/TIMEOUT` (`replay_mismatch`) in that case. |

## Results (2026-09-30, Yosys 0.69+post, Icarus Verilog 13.0)

**4 of 4 accepted. None rejected.** Every golden hash matched its pin, every edit matched its
expected count exactly, and every candidate compiled.

| Mutation ID | Candidate SHA-256 | Verifier | Counterexample | Golden → mutant output (Yosys = Icarus replay) |
|---|---|---|---|---|
| `OC26-mux4to1-CBP01` | `4cd207ce…197b8969`¹ | `COUNTEREXAMPLE`, replay ✔ | `e=1, s=10, i1=0001`, others 0 | `z=0000` → `0001` |
| `OC26-mux4to1-CINV01` | `c64f015d…d38e2d98` | `COUNTEREXAMPLE`, replay ✔ | `e=0, s=00, i0=0001`, others 0 | `z=0000` → `0001` |
| `OC22-gray2bin-OPSUB01` | `58939dc0…32067e66`¹ | `COUNTEREXAMPLE`, replay ✔ | `gray=1001` | `bin=1110` → `1111` |
| `OC22-gray2bin-OBO01` | `a7aa2649…a2384ac4` | `COUNTEREXAMPLE`, replay ✔ | `gray=1100` | `bin=1000` → `0100` |

¹ The two reused PoC negatives
produce byte-identical candidates to the PoC fixtures, which is a reproducibility cross-check. Full
hashes are in the records.

All four counterexamples were also checked by hand against the RTL.

## Record format (`mutation_poc/v1`, one JSON object per mutation)

`mutation_id`, `mutation_key`, `module`, `oc_id`, `top`, `category`, `description`, `rationale`,
`golden` {`path`, `sha256_pinned`, `sha256_observed`}, `params`, `edits` [{`old`, `new`, `count`,
`observed_count`}], `candidate` {`path`, `sha256`}, `compile_check` {`cmd`, `passed`}, `verifier`
{`result`, `reason`, `error`, `tool` (verbatim Yosys/Icarus versions), `timeout_s`,
`interface_match`, `params_elaborated`, `output_bits_compared`, `counterexample`, `replay`,
`replay_confirmed`, `elapsed_s`, `log_dir`}, `decision`, `rejection_reason`, `detail`, `elapsed_s`,
`timestamp`.

The records are compact: no Yosys scripts or logs, since those stay in the gitignored run
directory.

## Limits of what this shows

- **Four mutations are a feasibility demonstration, not evidence about any bug population.** Two of
  them reuse the formal-PoC negatives, so they aren't independent evidence of the pipeline.
- **Every accepted mutant is exposed by a simple input** (one or two non-zero bits). "Formally
  confirmed buggy" doesn't mean hard to repair; how difficult these are for an agent is unmeasured.
- **All four are single-location edits in 4-bit modules.** Nothing is claimed about larger,
  sequential or multi-module designs.
- **The rejection paths have been exercised only in unit tests,** covering pin mismatch, missing
  golden, count mismatch, overlapping edits, no change, and every non-accepting verifier outcome.
  No real mutant was rejected in this run.

## Still not authorized

Corpus collection, LLM repair trajectories, LLM calls, model training, sequential equivalence, new
modules, and syntax-error mutations. Each needs its own explicit decision.
