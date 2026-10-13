# Checker feasibility audit: Icarus differential simulation versus Yosys formal

**Status, 2026-10-12: RUN on the laptop as `audit-r1`** (user-run; Yosys 0.69+post Homebrew,
Icarus 13.0, macOS; 33 targeted tests passed after the Icarus 13 port-warning fix).
Results in `results/checker_audit/audit-r1/`: exhaustive Icarus and Yosys agreed on all 10
pairs (4 equivalent, 6 counterexample); no unresolved check. Random simulation with 4
vectors missed the `mux4to1` s=01/s=10 swap with seed 1, counted twice because the negative
control and `CBP01` are the same file; 16 or more vectors caught every bug. Measured share of
inputs exposing each bug: 0.234 (swap), 0.938 (`CINV01`), 0.688 (`OPSUB01`), 0.938 (`OBO01`).
Cost: formal median 0.05 s; random check median 0.04 s; exhaustive median 0.75 s, max 1.7 s.
This validates a narrow checker pipeline on two 4-bit modules. It says nothing about model
usefulness or other modules. Sections below were written before the run.

This is the checker feasibility step proposed in `docs/corpus_design_plan.md` §10. It
does **not** define success, choose the full-corpus checker, or decide which checker
features enter the stopping model. Those stay open.

## 1. What is compared

| Checker | Code | What its verdict means |
|---|---|---|
| Formal | `formal_equivalence.py`, reused unchanged (D-48, D-49) | `EQUIVALENT`: proof over all 2-valued inputs. `COUNTEREXAMPLE`: Yosys witness, confirmed by its own Icarus replay. `UNKNOWN/TIMEOUT`: not decided |
| Differential simulation | `diff_sim.py`, new | `SIM_PASS`: no output differed **on the vectors applied**. `SIM_FAIL`: at least one did. `CANDIDATE_COMPILE_ERROR`. `SIM_UNKNOWN`: not decided |

`diff_sim.py` is independent of the formal verifier: no Yosys, no shared code, its own
testbench. It renames the top module of each copy, compiles reference and candidate
together, drives both with the same vectors and compares every output with `!==`. Each
check first runs the **reference against itself**; if that does not give 0 mismatches
and no X/Z output, the result is `SIM_UNKNOWN`, because the harness or the declared
interface is not trusted.

## 2. Pairs

Ten pairs, pinned by the SHA-256 in the committed records; a changed file is refused.

| Source | Pairs | Expected answer established by |
|---|---|---|
| Formal-PoC controls (run 1) | `mux4to1`, `gray2bin` × identical copy, semantic rewrite, one-edit negative | byte identity; exhaustive Icarus comparison; hand-derived witness |
| Accepted D-50 mutants | `CBP01`, `CINV01`, `OPSUB01`, `OBO01` | earlier Yosys verdict with Icarus replay |

Two mutants are byte-identical to the negative controls (`CBP01`, `OPSUB01`), so there
are **8 distinct candidate files**. Records mark this (`same_bytes_as`). Counts should be
read with that in mind.

## 3. Order per pair

Simulation always runs before the formal check, so no stimulus is informed by Yosys.

1. **Random simulation:** 4, 16, 64 and 256 vectors × seeds 1, 2, 3. Vectors come from a
   seeded Python RNG, so they are reproducible and independent of the simulator.
2. **Exhaustive simulation:** every 2-valued input (2^19 for `mux4to1`, 2^4 for
   `gray2bin`). It gives the exact share of inputs that expose a difference. This is
   complete enumeration for a combinational design with 2-valued inputs, not a proof
   in general.
3. **Formal check:** `check_equivalence()` at shipped parameters, including its replay.
   The replay is stored separately (`formal_replay`).
4. **Counterexample-directed simulation:** only for a confirmed counterexample. The
   Yosys witness is driven through the diff-sim harness. This cross-checks the harness;
   it is **never** counted as random-simulation evidence.

## 4. What is recorded

Per pair: both verdicts as returned, mismatch counts per output and the first
mismatching vector, X/Z counts, test seed and vector-set hash, tool versions, and
runtime split into harness self-check, compile and run. Reasons are recorded for every
unsupported check, timeout or unknown.

Each simulation is classified against the formal verdict:

| Class | Simulation | Formal |
|---|---|---|
| `agree_equal` | `SIM_PASS` | `EQUIVALENT` |
| `agree_differ` | `SIM_FAIL` | `COUNTEREXAMPLE` |
| `sim_missed_proven_difference` | `SIM_PASS` | `COUNTEREXAMPLE` |
| `sim_fail_on_proven_equal` | `SIM_FAIL` | `EQUIVALENT` |
| `unresolved_simulation` / `unresolved_formal` | `SIM_UNKNOWN` / any | any / `UNKNOWN/TIMEOUT` |

Unknowns are never folded into pass or fail. Every disagreement and every unresolved
check is listed by name in `summary.json`. A formal verdict that differs from the
expected answer is also listed.

Outputs: `results/checker_audit/<run-id>/{config.json, records.jsonl, summary.json}`.
Work files go to the gitignored `external_sources/checker_audit/<run-id>/`. An existing
run ID is refused. `config.json` records commit, tracked changes, platform and tools.

## 5. How to run (laptop: Yosys 0.69 Homebrew, Icarus 13)

```bash
cd ~/Documents/URECA/verifiable-stopping
python3 -m unittest verilog_eval_demo.tests.test_diff_sim verilog_eval_demo.tests.test_checker_audit -v
python3 verilog_eval_demo/checker_audit.py --run-id audit-r1
```

The first command must show the 6 Icarus tool tests running, not skipped. Expected
cost, not a measurement: the exhaustive `mux4to1` runs drive 524,288 vectors twice
(self-check plus check) for each of 6 pairs, which should be the bulk of the runtime.

## 6. What to expect (hand-model prediction, not a result)

From a hand calculation over the input space, the share of inputs that expose each bug:

| Bug | Share of inputs | Chance 4 random vectors miss it | 16 vectors |
|---|---|---|---|
| `mux4to1` s=01/s=10 swap (`CBP01`, negative control) | 0.234 | 0.34 | 0.014 |
| `mux4to1` enable inverted (`CINV01`) | 0.938 | < 0.001 | ~0 |
| `gray2bin` XOR → OR (`OPSUB01`, negative control) | 0.688 | 0.010 | ~0 |
| `gray2bin` shift off by one (`OBO01`) | 0.938 | < 0.001 | ~0 |

So small budgets may miss the swap bug, and the audit is set up to show exactly that.
The exhaustive run replaces these predictions with measured shares.

## 7. Limitations

- **Combinational only.** Sequential designs are refused (`unsupported_design`); they
  need clock and reset handling that does not exist yet. 14 of the 20 screened
  OpenCores modules are sequential.
- **Tiny, chosen sample.** Two 4-bit modules and four single-edit bugs, two of them
  duplicates. Agreement here says the harness works; it says nothing about bug
  populations or larger designs.
- **Declared interface.** Port names, directions and widths are written in
  `checker_audit.py`, not parsed. A missing port fails compilation and a width
  difference is caught through Icarus's port-width warning. An extra candidate port is
  not detected directly; it would show up only as X/Z or as mismatches.
- **Port-width detection depends on Icarus's warning wording.** Two forms are accepted:
  "expects N bits, got M" and Icarus 13's "expects N bit(s), given M" (found by the
  real-tool test on the laptop, 2026-10-12; now a regression test). A third wording
  would go undetected until a real-tool test fails.
- **2-valued stimulus.** Inputs are never X/Z. An X/Z reference output makes the check
  `SIM_UNKNOWN`.
- **Uniform random vectors.** No coverage-directed stimulus, so bugs on rare inputs are
  missed at small budgets by design.
- **Parameters at shipped defaults only.**
- **The reference is not a proven specification.** Both checkers judge agreement with
  it.
- **Never run against real tools in this session.** The generated testbench and every
  tool path are untested until §5 runs.
