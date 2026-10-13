# External-RTL task packages (formal-gated combinational pilot)

**Status, 2026-10-13.** Three tasks are packaged as package v2 with packager `task_packager/v2`:

- `oc26_mux4to1`
- `oc22_gray2bin`
- `oc02_bitscan`

All three pass the offline checks on the desktop VM **and the real-tool checks on the Mac** (user-reported, run by Codex):

- 39/39 package tests passed with no skips;
- all three v2 package validations passed (`results/task_packages/*_v2_validation_r1.json`); on bitscan, W2 and W3 passed sampled simulation and Yosys caught both, as predicted;
- the earlier v1 mux4to1 validation also passed (`results/task_packages/oc26_mux4to1_validation_r1.json`);
- full suite 505 tests, no failures, one skip (scikit-learn absent).

Nothing has been collected, no model has been called and nothing has been fitted.

Decisions: D-81 and D-82. The gate contract is in `formal_gate_proposal.md` §11. The description review checklist is in `docs/task_description_review.md`.

## What a package is

`verilog_eval_demo/task_packager.py` turns a tracked spec, `verilog_eval_demo/task_specs/<task_id>.json`, into five files under the gitignored `external_sources/task_packages/v2/`.

| File | Contents |
|---|---|
| `<id>_prompt.txt` | A prompt in VerilogEval form. It names `TopModule` and gives the port list, using zero-based ranges and no parameters. **It also contains the shared binary-input sentence** and the plain-English behaviour. It contains no reference code. |
| `<id>_ref.sv` | The unmodified source module, renamed `pkg_<id>_core`, plus a zero-based `RefModule` wrapper that fixes its parameters. |
| `<id>_test.sv` | An Icarus testbench, `module tb`. It holds min(512, 2^input bits) vectors written inline and uses seed = the first 8 hex digits of sha256(task id). |
| `<id>_gate.json` | The formal-gate settings: `RefModule` vs `TopModule`, 60 s solver, 120 s wall. |
| `<id>_package.json` | Provenance, the SHA-256 of every file, the seed and vector hash, the gated success contract (including `input_scope`), the automated audit and the review record. |

Packages are deterministic and immutable. A changed prompt therefore requires a new package version, which is why v1 is kept and v2 is new.

The loop reads the packages with:

```
run_ace_loop.py --success-gate formal --problems-dir external_sources/task_packages/v2
```

## Binary-input scope (v2)

Every prompt carries the same packager-level sentence:

> Every input is a binary value (0 or 1, never X or Z); the behaviour below is specified only for such inputs.

The same scope holds across the pipeline:

- the testbench drives only 0 and 1;
- the formal check uses 2-valued semantics;
- the manifest's `success_contract.input_scope` records it.

The sentence lives in the packager header rather than in each description, so it is identical for every task.

## The three tasks

| Task | Source (licence) | Ports | Pinned test | Notes |
|---|---|---|---|---|
| `oc26_mux4to1` | psg16, OC-26 (LGPL v3, in the file header) | e, s[1:0], i0-i3[3:0] → z[3:0] | 512 random from 2^19 | Wrapper re-indexes `[WID:1]` ports to zero-based. Used in prompt tuning r1-r3. **AI review: Codex, unambiguous for binary inputs and matches the reference (not human approval).** |
| `oc22_gray2bin` | cdc_ufifo, OC-22 (BSD, project page; no header) | gray[3:0] → bin[3:0] | **all 16 inputs** | Used in the formal PoC, mutation pilot and repair runs r1-r3. Its old mutants are not reused. |
| `oc02_bitscan` | priority_encoder, OC-02 (LGPL, project page; no header) | in[15:0] → out[15:0] | 512 random from 2^16 | First checker contact. Not in audit-r1. |

The upstream subdirectory is not recorded in the screening manifest for gray2bin or bitscan. The specs say so rather than guessing.

## Validation candidates and predicted exposure

The candidates below were declared in the specs before any tool run. Their exposure was computed beforehand with a Python model of the reference and candidate over every input. The bugs are injected only for validation. Real collection starts from the description.

**gray2bin:** the pinned test covers every input, so any wrong candidate fails Icarus.

| ID | Bug | Inputs exposing it |
|---|---|---|
| P1 | MSB-first XOR chain (correct) | none |
| W1 | binary-to-Gray instead | 12/16 |
| W2 | parity taken from the wrong end | 15/16 |
| W3 | identity | 14/16 |
| W4 | bit 0 ignores gray bit 0 | 8/16 |

**bitscan:** 512 random vectors.

| ID | Bug | Inputs exposing it | Predicted P(pinned test misses) | Offline check of the actual pinned vectors |
|---|---|---|---|---|
| P1 | ascending loop (correct) | none | n/a | n/a |
| W1 | lowest set bit instead of highest | 65,519 | ~0 | n/a |
| W2 | in = 0 gives bit 15 | **1** | 0.992 | in = 0 is absent, so **it will pass Icarus** |
| W3 | never looks at bit 0 | **1** | 0.992 | in = 1 is absent, so **it will pass Icarus** |
| W4 | scans bits 8-15 only | 255 | 0.136 | 3 pinned vectors have the upper byte zero, so it should fail |
| W5 | marks position 15-k | 65,535 | ~0 | n/a |

**Coverage finding for bitscan (no test setting was changed because of it).**

- The highest set bit of the 512 random vectors is bit 15 in 267 vectors, bit 14 in 123, bit 13 in 57, and only 3 vectors have it below bit 8.
- Output positions 0-4 are never the expected 1 in the pinned test.
- So a candidate that is wrong only for small inputs passes Icarus, and only Yosys catches it. W2 and W3 are declared, natural instances of this.
- For mux4to1, the formal-reject path needed a constructed candidate. For bitscan, the validation candidates show it occurring naturally.
- This also means Icarus feedback on bitscan says little about low-bit behaviour. That is a property of uniform random testing, recorded here as a limitation.

## Scripted gated run

The run goes through the real `run_problem`, gate and adapter.

- **Sampled test (mux4to1, bitscan):** W1, then a constructed candidate that is wrong on one off-test input, then P1.
  - Decisions: `continue_fail`, `formal_reject`, `accept`.
  - Labels: [1, 1].
- **Exhaustive test (gray2bin):** a formal reject cannot happen, so the script is W1 then P1.
  - Decisions: `continue_fail`, `accept`.
  - Labels: [1].
  - No notice is shown and no disagreement is recorded.
  - The report states this as `formal_reject_step: not possible`.

## Evidence (desktop VM, no Icarus/Yosys)

- `tests/test_task_packager.py`: 39 tests, 36 run, 3 skipped (the real-tool validation, one per task).
- The offline scripted run passes for all three tasks.
- Full suite: 478 run, 26 skipped, OK.
- The default-path golden test passes.

**Laptop commands (run on 2026-10-13; all passed):**

```
python3 -m unittest verilog_eval_demo.tests.test_task_packager -v
for t in oc26_mux4to1 oc22_gray2bin oc02_bitscan; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
      --report results/task_packages/${t}_v2_validation_r1.json
done
```

What the bitscan report was predicted to show, and did show:

- `sampled_test_missed: ["W2", "W3"]`;
- all six candidates `ok`;
- W2 and W3 with `formal_class: counterexample` and an exhaustive share of 1/65,536.
