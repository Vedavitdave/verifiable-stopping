# Formal-equivalence preflight and proof-of-concept plan

**Status: proof of concept COMPLETE for the validated narrow scope (D-49),
2026-09-30.** That scope is small combinational RTL with 2-valued semantics at
shipped parameters (`mux4to1`, `gray2bin`). It covers no sequential designs, no
X/Z semantics and no large designs. The reference RTL is not a proven
specification. No mutation engine, corpus collection, LLM calls or model
training have started or been authorized. §1–§6 are the original plan, and §1
describes the machine *before* installation. What was actually
decided and run is in **§0**, which overrides §2–§6 wherever they differ. No
benchmark, harness or corpus file has changed. The document implements the
"next task" named in `docs/current_state.md` and the judging contract in
`docs/learned_stopping_evaluation_protocol.md` §1.4.

---

## 0. Execution (2026-09-30)

### Decisions taken

- **Toolchain: option L1, Homebrew Yosys only (D-48).** No eqy, SymbiYosys,
  z3, Boolector or OSS CAD Suite was installed, and NSCC wasn't used.
- **Install:** `brew install yosys` poured `yosys--0.69.arm64_sequoia`, plus
  the dependencies `libtommath 1.3.0`, `tcl-tk 9.0.4_1` and `tomlplusplus 3.4.0`.
- **`yosys -V`:** `Yosys 0.69+post (git sha1 143eb14f9cc55d6f8927e68523b0c9d2166ed02c, Release, AppleClang clang++ 17.0.0.17000604)`.
- **Modules: `mux4to1` (OC-26) and `gray2bin` (OC-22).** Both are fully
  eligible and combinational, with shipped defaults `WID=4` and `lpm_size=4`.
  `prio_encoder` was **excluded**: its multi-hot behaviour (§2) isn't specified
  well enough yet. `qadd` wasn't needed.
- **Both files are reference RTL for validating the checker**, not proven-correct
  specifications.

### What was run

**Verifier:** `verilog_eval_demo/formal_equivalence.py`. This is the reusable
component, `check_equivalence(reference_path, candidate_path, top_module,
parameter_overrides, output_dir, solver_timeout_s=60, wall_timeout_s=120, *,
expected_parameters=None)`, which returns an `EquivalenceResult`. Later consumers,
such as the mutation pipeline, call this rather than copying logic.

**PoC runner:** `verilog_eval_demo/formal_poc.py` (record schema `formal_poc/v2`).
It builds the fixtures, runs the Yosys-independent pre-checks, calls
`check_equivalence` with no overrides and `expected_parameters` = the shipped
values, and writes the records. Command:
`python3 verilog_eval_demo/formal_poc.py --runs 2`.

**Where files live:**
- fixtures and logs: `external_sources/formal_poc/` (gitignored);
- records: `results/formal_poc/records.jsonl`, 12 rows.

**Three controls per module.** Each control's expected answer is established
*before* Yosys runs, by a means independent of Yosys:

| Control | Candidate | Expected | Established beforehand by |
|---|---|---|---|
| **byte-identical positive** (`positive_identical`) | renamed copy of the reference | `EQUIVALENT` | SHA-256 equal to the reference |
| **semantic-rewrite positive** (`positive_semantic`) | hand-written, structurally different implementation with the same interface and parameter | `EQUIVALENT` | SHA-256 **must differ** from the reference, **and** exhaustive iverilog simulation over every 2-valued input vector gives output streams with identical SHA-256 |
| **negative counterexample** (`negative`) | reference with one hand-made functional edit | `COUNTEREXAMPLE`, replay-confirmed | a hand-derived witness input on which iverilog shows the outputs differ |

**Fixtures.** All are checker tests only: not LLM-generated, not training data.

| Module | Semantic rewrite (description as recorded) | Rewrite SHA-256 (reference SHA-256) | Elaborated cells: reference → rewrite | Exhaustive pre-check |
|---|---|---|---|---|
| `mux4to1` | `always`/`case` with non-blocking assignments replaced by continuous assignments: two `s[0]`-selected 2:1 muxes (`lo`=i0/i1, `hi`=i2/i3), an `s[1]`-selected 2:1 mux between them, and the enable applied as a bitwise AND mask `{WID{e}}` instead of an if/else zeroing branch | `20f148061d227a61e9f55f810c603bb1c81e37c8022eb25e86e1019ff993389a` (ref `43130abc…8e965af5`) | `$eq $logic_not $mux $pmux` → `$and $mux` | 2^19 = 524,288 vectors, identical output hash ✔ |
| `gray2bin` | per-bit reduction XOR of the shifted input (`bin[i] = ^(gray>>i)`, procedural for-loop) replaced by the MSB-first recurrence `bin[MSB] = gray[MSB]`, `bin[k] = bin[k+1] ^ gray[k]`, built as a `generate` chain of 2-input XORs on continuous assignments | `2eee63dbf6d7e7a348dc2adaa558a1e1d8caa59b8aabf0baaa6181327909c2c2` (ref `81a28a21…31055e09`) | `$reduce_xor` → `$xor` | 2^4 = 16 vectors, identical output hash ✔ |

| Module | Negative fixture (one edit) | Witness pre-check (iverilog, before formal) |
|---|---|---|
| `mux4to1` | `s=01` and `s=10` paths swapped (`i1`↔`i2`) | `e=1,s=01,i1=0001,i2=0010` → ref `z=0001`, fixture `z=0010` ✔ |
| `gray2bin` | `bin[i] = ^(gray>>i)` → `bin[i] = \|(gray>>i)` (reduction XOR → OR) | `gray=0011` → ref `bin=0010`, fixture `bin=0011` ✔ |

**Order of steps inside each check (fail-closed at every step):**

1. Fixture byte check: an identical copy must match the reference hash; a
   semantic rewrite or negative fixture must *not* match it.
2. Elaborate each side. Interface match on port name, direction, width, offset,
   `upto` and signedness. Elaborated parameters must equal the shipped values on
   both sides. There must be no stateful cells after `proc`. The elaborated cell
   types of both sides are recorded.
3. Pre-check: exhaustive simulation (semantic rewrite) or witness (negative).
4. `miter -equiv -flatten -make_outputs -make_assert` followed by
   `sat -prove-asserts -show-inputs -show-outputs -timeout 60`.
5. Vacuity guard: the miter carries exactly 4 gold and 4 gate output bits.
6. Classify from exactly one verdict line plus exit code 0.
7. Replay every counterexample through iverilog on both designs. iverilog must
   reproduce Yosys's exact gold and gate output values, and they must differ.
   Otherwise the verifier returns `UNKNOWN/TIMEOUT` with reason
   `replay_mismatch`, never `COUNTEREXAMPLE`. This is §4 step 4's "a
   counterexample that doesn't replay is a checker defect".

Step 1 and the step-3 pre-checks run in the PoC runner, under their own 120 s
wall-clock budget. Steps 2 and 4–7 run inside `check_equivalence`, whose 120 s
budget covers elaboration, proof and replay. Logs go to `<log_dir>/precheck/`
and `<log_dir>/verify/` respectively.

**Changes from the §4 draft:**
- `-make_outputs` and `-show-outputs` were added for the exact-value replay.
- Extra `UNKNOWN/TIMEOUT` reason codes: `parameter_mismatch`, `fixture_error`
  and `vacuity_guard`.
- The §3.4 semantic-rewrite control, originally optional, is now part of the gate.

**Gate (as implemented in `main()`):**
- all 12 records present (2 modules × 3 controls × 2 runs);
- every control passes, and every negative additionally needs a replay-confirmed
  counterexample;
- no `UNKNOWN/TIMEOUT`;
- at least one repeat;
- **the same verdict for every (module, control) in every run.**

Counterexample *values* aren't compared across runs, and the gate doesn't
require them to match.

### Results: gate PASSED on both modules (run 1 + one repeat)

| Module | Control | Expected | Run 1 | Run 2 | Evidence |
|---|---|---|---|---|---|
| `mux4to1` | byte-identical positive | `EQUIVALENT` | `EQUIVALENT` (0.03 s) | `EQUIVALENT` (0.03 s) | hashes equal |
| `mux4to1` | semantic-rewrite positive | `EQUIVALENT` | `EQUIVALENT` (1.41 s) | `EQUIVALENT` (1.45 s) | exhaustive pre-check ✔; SAT 260 vars / 663 clauses |
| `mux4to1` | negative counterexample | `COUNTEREXAMPLE` | `COUNTEREXAMPLE` (0.08 s) | `COUNTEREXAMPLE` (0.08 s) | replay ✔ (below) |
| `gray2bin` | byte-identical positive | `EQUIVALENT` | `EQUIVALENT` (0.03 s) | `EQUIVALENT` (0.03 s) | hashes equal |
| `gray2bin` | semantic-rewrite positive | `EQUIVALENT` | `EQUIVALENT` (0.05 s) | `EQUIVALENT` (0.05 s) | exhaustive pre-check ✔; SAT 76 vars / 198 clauses |
| `gray2bin` | negative counterexample | `COUNTEREXAMPLE` | `COUNTEREXAMPLE` (0.09 s) | `COUNTEREXAMPLE` (0.08 s) | replay ✔ (below) |

Most of the `mux4to1` semantic-control time is the 524,288-vector exhaustive
simulation, not the proof.

**Counterexample replay** (Icarus Verilog 13.0; the same values in both runs,
observed rather than required by the gate):

| Module | Counterexample | Reference output (Yosys = iverilog) | Fixture output (Yosys = iverilog) |
|---|---|---|---|
| `mux4to1` | `e=1, s=10, i1=0001`, others 0 | `z=0000` | `z=0001` |
| `gray2bin` | `gray=1001` | `bin=1110` | `bin=1111` |

Both counterexamples were also checked by hand:
- `mux4to1`: `s=10` selects `i2` in the reference but `i1` in the fixture.
- `gray2bin`: 1⊕0⊕0⊕1 = 0 for `bin[0]`, whereas the OR gives 1.

### Exploratory checks, not evidence for the gate

These ran once, on scratchpad fixtures, and are **not in the records**. They
were not used to pass the gate and should not be cited as gate evidence.

- **Fail-closed probes, run against the earlier two-control version of the
  checker:**
  - a width change → reason `interface_mismatch`;
  - a dropped case arm → reason `scope_violation` (inferred `$adlatch`);
  - a syntax error → reason `tool_error`;
  - a 0 s wall budget → reason `wall_timeout`.

  Each returned `UNKNOWN/TIMEOUT` with that reason.
- **Exhaustive pre-check discrimination:** reference vs each *negative* fixture
  gave different output hashes on both modules. So the pre-check isn't
  trivially "always equal".
- **`solver_timeout` has not been exercised at all.** The only check is that the
  log string `Interrupted SAT solver: TIMEOUT!` exists in the 0.69 binary.

### What this does and does not show

- **It shows** that, on two combinational modules, the checker:
  - proves a byte-identical copy and a structurally different hand-written
    rewrite `EQUIVALENT`;
  - finds a replay-confirmed `COUNTEREXAMPLE` for a one-edit functional change;
  - gives the same verdicts on a repeat run.

  Each expected answer was established independently of Yosys.
- **It does not show:**
  - correctness on sequential modules (12 of the 20) or larger designs;
  - behaviour on rewrites whose equivalence can't be settled by exhaustive
    simulation;
  - anything about X/Z semantics;
  - that the reference RTL is correct.
- **Next step:** proceeding past this PoC (a mutation engine, or sequential
  equivalence) needs a separate explicit decision.

**Terms used below:**
- **Formal equivalence**: a proof that two designs give the same outputs for
  *every* input, as opposed to the inputs a testbench happens to try.
- **Gold / gate**: the reference design (gold) and the design being judged (gate).
- **Miter**: a wrapper circuit that feeds the same inputs to gold and gate and
  raises one output if any gold output bit differs from the matching gate bit.
  The two designs are equivalent iff that output can never be 1.
- **SAT solver**: a program that searches for an input setting that makes a
  boolean formula true. On a miter, "no such input exists" (UNSAT) means
  `EQUIVALENT`, and a found input is a **counterexample**.

---

## 1. Tool availability (measured 2026-09-30, not inferred)

### Laptop: macOS 15.5, arm64 (Apple Silicon)

Probe: `command -v <tool>` for each name, plus `brew list --versions`, plus
`python3 -c "import z3"`.

| Tool | Status | Exact version / evidence |
|---|---|---|
| `yosys` | **not installed** | not on PATH; not in `brew list` |
| `eqy` | **not installed** | not on PATH |
| `sby` (SymbiYosys) | **not installed** | not on PATH (also no `yosys-smtbmc`, `yosys-abc`) |
| `iverilog` / `vvp` | **installed** | `Icarus Verilog version 13.0 (stable) (v13_0)`, Homebrew `icarus-verilog 13.0`, `/opt/homebrew/bin` |
| `z3` | **not installed** | no binary on PATH; `import z3` → `ModuleNotFoundError` |
| `boolector` | **not installed** | not on PATH |
| `bitwuzla`, `yices`/`yices-smt2`, `cvc5`, `abc` | **not installed** | none on PATH |
| OSS CAD Suite | **not present** | no `~/oss-cad-suite` or `/opt/oss-cad-suite` |
| GNU `timeout` / `gtimeout` | **not installed** | relevant to §3.3: wall-clock limits must be enforced another way |

**What Homebrew offers** (metadata from `brew info --json=v2`; nothing installed):

| Formula | Stable version | Dependencies |
|---|---|---|
| `yosys` | 0.69 | libtommath, readline, tcl-tk, tomlplusplus |
| `sby` | 0.69 | python@3.14, yosys |
| `z3` | 5.1.0 | none |
| `bitwuzla` | 0.9.1 | gmp, mpfr |
| `yices2` | 2.7.0 | gmp |
| `eqy`, `symbiyosys`, `boolector`, `yices` | **no such formula** | eqy isn't in Homebrew core |

### NSCC ASPIRE 2A: **unavailable, not checked**

`ssh aspire2antu.nscc.sg` → `connect to host aspire2antu.nscc.sg port 22:
Operation timed out` (no live ControlMaster socket). This is most likely the
network or VPN, not the cluster, but nothing about NSCC's toolchain is known.
**No NSCC availability is claimed.** To repeat the probe once connected, run this
read-only command:

```
ssh aspire2antu.nscc.sg 'for t in yosys eqy sby yosys-smtbmc iverilog z3 boolector bitwuzla yices-smt2; do printf "%s: " $t; command -v $t || echo MISSING; done; module avail 2>&1 | grep -iE "yosys|oss|formal|z3|verilog|conda|apptainer|singularity"'
```

**Conclusion:** there's no usable formal-equivalence tool anywhere yet. The
only verification tool present is iverilog 13.0, a simulator, which proves
nothing about all inputs. It still has a real role in §4: independently
confirming counterexamples.

---

## 2. Modules for the proof-of-concept

These are all **fully eligible** under `docs/opencores_pilot_manifest.md`,
combinational, and have zero dependencies. They're all compared at **shipped
parameter defaults**, with no override (so the "parameter-configured" caveat
doesn't apply).

| Role | OC id | Top | Fixed parameters | Interface (identical on both sides) | Output bits compared | gold sha256 (local copy) |
|---|---|---|---|---|---|---|
| Primary A | OC-01 | `prio_encoder` | `LINES=128`, `WIDTH=$clog2(128)=7` | `in[127:0]` → `out[6:0]` (`wor`) | 7 | `1acc3d37…d18e7311` |
| Primary B | OC-26 | `mux4to1` | `WID=4` | `e`, `s[1:0]`, `i0..i3[4:1]` → `z[4:1]` | 4 | `43130abc…8e965af5` |
| Reserve | OC-13 | `qadd` | `Q=15`, `N=32` (`Q` unused in body) | `a[31:0]`, `b[31:0]` → `c[31:0]` | 32 | `81f4836e…cc769a46` |

Full hashes are in §5's record format. The source files are in
`external_sources/opencores_pilot/` (gitignored; LGPL).

**Why these three:** there are three different combinational shapes (a
generate-built OR network with a resolved `wor` net, a `case`-in-`always`
multiplexer, and sign-magnitude arithmetic with comparators). Each one stresses a
different part of the Yosys frontend. `qadd` is the reserve because its 32-bit
subtractors make the SAT problem the hardest of the three, and because B carries
a frontend risk (§6).

**`prio_encoder` isn't a priority encoder.** This was measured in a
scratchpad simulation of the unmodified gold file on iverilog 13.0:
`in={2}` → 2 (correct), but `in={1,2}` → **3** and `in={5,10}` → **15**. Each
output bit is the OR of every asserted input whose index has that bit set, so the
module is only correct for one-hot input. **This doesn't affect equivalence
checking**, which asks "same as gold?", not "is gold correct?". It does
reinforce the manifest's warning that *compiling isn't golden*. Anyone who later
writes an NL spec for this module must describe the actual OR behaviour, not
"priority encoder".

---

## 3. The proof-of-concept

Two controls per module. A **control** is a comparison whose correct answer is
known *before* the checker runs, so the checker is the thing under test, not
the design.

### 3.1 Positive control: expected `EQUIVALENT`

- **Gold:** the unmodified OpenCores file.
- **Gate:** a byte-identical local copy under a different path. Confirm it with
  `sha256(gold) == sha256(gate)` and record both hashes.
- **Expected outcome:** `EQUIVALENT`.
- **What it proves:** the flow can read, elaborate and prove this module without
  erroring or timing out, and it doesn't raise a false alarm on a true pair.
- **Its limitation:** an identical copy is the easiest possible proof. A checker
  that answered "EQUIVALENT" to everything would pass it. That's exactly why the
  negative control is mandatory, and why §3.4 recommends a stronger positive
  control before real candidates are judged.

### 3.2 Negative control: expected `COUNTEREXAMPLE`

- **Gold:** the unmodified file.
- **Gate:** a **temporary, hand-written fixture**, which is the gold file with
  **one** small functional edit. It's a checker test only: not training data,
  not a mutation-engine output, not an LLM-created bug. It lives in a gitignored
  scratch directory (§6, decision 3) and is deleted after the PoC.
- **Expected outcome:** `COUNTEREXAMPLE`.

| Module | The one edit | Known witness (an input where outputs differ) | gold → gate output |
|---|---|---|---|
| `prio_encoder` | `assign out[gj] = in[gi];` → `assign out[gj] = ~in[gi];` | `in = 0` | `out = 0` → `out = 7'h7f` |
| `mux4to1` | swap two input paths: `2'b01: z <= i1;` / `2'b10: z <= i2;` → `2'b01: z <= i2;` / `2'b10: z <= i1;` | `e=1, s=2'b01, i1=4'h1, i2=4'h2` | `z = 1` → `z = 2` |
| `qadd` (reserve) | same-sign branch `a[N-2:0] + b[N-2:0]` → `a[N-2:0] - b[N-2:0]` | `a = 1, b = 1` | `c = 2` → `c = 0` |

**The witness is confirmed by simulation *before* the formal run** (§4, step 2).
That makes "these two designs really differ" a measured fact, not an
assumption. The checker then has to find *a* counterexample, not necessarily
this one.

**Two negative edits that were considered and rejected:**
- `prio_encoder`: changing `wor` → `wand`. This mixes up "the checker failed"
  with "Yosys handles `wand` differently from `wor`". A single-token logic
  inversion is unambiguous.
- `qadd`: `a[N-2:0] > b[N-2:0]` → `>=`, or `res[N-1] = a[N-1]` → `b[N-1]` in
  the same-sign branch. **Worked through by hand, both of these look
  *equivalent*.** With equal magnitudes, both branches produce `0` with sign `0`,
  and in the same-sign branch `a[N-1] == b[N-1]` by construction. Neither has
  been machine-checked yet. If they really are equivalent, using either as a
  negative control would make a *correct* checker look broken. This is the
  **equivalent-mutant** problem a future mutation engine will meet all the time,
  and one reason formal judging is needed at all: "I changed the code" doesn't
  mean "I introduced a bug."

### 3.3 Formal scope (fixed before any run)

1. **Same interface on both sides.** Before building the miter, check that the
   port names, directions and bit widths match exactly between gold and gate
   after elaboration. A mismatch → `UNKNOWN/TIMEOUT`, reason
   `interface_mismatch`, and no proof is attempted.
2. **Fixed parameters, identical on both sides.** Shipped defaults (§2), with no
   `chparam` on either side. The values are written into every record.
3. **All inputs free and unconstrained.** Every primary input is an arbitrary
   2-valued bit, the same signal on both sides of the miter, with **no
   assumptions**. Every output bit is compared. For a combinational module, one
   SAT query over the miter is a complete proof. No bound, depth or induction is
   involved.
4. **2-valued semantics.** Formal treats every bit as 0/1. Simulation-only X/Z
   behaviour is **out of scope**. For example, in iverilog `mux4to1` holds `z`
   when `s` is `X`, and no proof covers that. Any use of these results must say
   so.
5. **Combinational only in this PoC.** A latch or flip-flop inferred in either
   side after elaboration is a **scope violation** → `UNKNOWN/TIMEOUT`, reason
   `scope_violation`. It isn't `EQUIVALENT`. Sequential modules (12 of the 20)
   need a separate plan: reset handling, initial state, bounded vs. inductive
   proof.
6. **Vacuity guard.** Before proving, confirm that the miter compares exactly
   the expected number of output bits (7 / 4 / 32). A miter that compares 0 bits
   is "equivalent" for free. That's the most likely *silent* failure, and the
   positive control can't detect it.
7. **Timeout budget.** Two layers:
   - **Solver limit:** 60 s per SAT query. Yosys `sat -timeout 60` is the
     intended mechanism; check that the flag exists in the installed version
     before relying on it.
   - **Wall-clock limit:** 120 s per check, enforced by the calling Python
     process (`subprocess.run(..., timeout=120)`), since GNU `timeout` isn't
     installed.
   - **Expected run time:** a few seconds per check for designs this small. Hitting
     either limit on these modules is itself a failed control.
   - **PoC ceiling:** 6 checks (4 required + 2 reserve) × 2 repeats × 120 s ≈ 24
     min worst case.

### 3.4 Stronger positive control (planned as optional; now part of the gate, see §0)

This is an **equivalence-preserving rewrite**: the same function written
differently, so the proof isn't trivial. For example, `mux4to1` as
`assign z = !e ? 0 : s[1] ? (s[0] ? i3 : i2) : (s[0] ? i1 : i0);`. Its expected
outcome is `EQUIVALENT`, confirmed beforehand by exhaustive simulation if
feasible (`mux4to1` has 19 input bits, 2^19 cases, which is cheap). The two
hand-derived `qadd` equivalent mutants in §3.2 are natural second candidates
*once they're machine-checked*. This control isn't required to pass the §4 gate,
but it should pass before `EQUIVALENT` is trusted on real candidates.

---

## 4. Procedure and success criterion

**Steps, per module:**

1. Record the tool versions (`yosys -V`, plus `eqy --version` and `sby --version`
   if used) and the sha256 of every input file.
2. **Pre-check (iverilog, independent of the formal tool).** Both sides compile
   with `iverilog -g2012 -t null`. For the negative control, a directed testbench
   applies the §3.2 witness to gold and gate and shows the outputs differ. If
   the witness *doesn't* differ, the fixture is wrong: fix it, don't run formal.
3. Run the positive control, then the negative control, each producing one
   record (§5).
4. **Replay the counterexample.** Feed the checker's counterexample input into
   iverilog on both gold and gate and confirm the outputs really differ. A
   counterexample that doesn't replay is recorded as a checker defect, not as
   `COUNTEREXAMPLE`.
5. Repeat the whole module once and require the same outcomes (determinism).

**Candidate Yosys flow for one check (a draft, not yet executed; confirm every
command against the installed version):**

```
read_verilog -sv <gold.v>;  hierarchy -top <top>; proc; flatten; rename <top> gold; design -stash gold
read_verilog -sv <gate.v>;  hierarchy -top <top>; proc; flatten; rename <top> gate; design -stash gate
design -copy-from gold -as gold gold
design -copy-from gate -as gate gate
select -assert-none t:$dff t:$adff t:$dlatch t:$sr     # scope guard (§3.3 item 5)
miter -equiv -flatten -make_assert gold gate miter
hierarchy -top miter
sat -verify -prove-asserts -show-inputs -timeout 60 miter
```

Outcome mapping, from the log **and** the exit code, never from one alone:
- `SAT proof finished - no model found: SUCCESS!` → `EQUIVALENT`
- `SAT proof finished - model found: FAIL!` → `COUNTEREXAMPLE` (parse `-show-inputs`)
- a solver-timeout message, a Python wall-clock timeout, a failed `select -assert-none`,
  or any other nonzero exit → `UNKNOWN/TIMEOUT` with a `reason`

The exact log strings must be confirmed against the installed Yosys. If they
don't match, the parser fails closed to `UNKNOWN/TIMEOUT`, reason `tool_error`.

This flow needs **only Yosys**. `eqy` does the same job with partitioning,
which matters for larger or sequential designs. If `eqy` is installed as well,
running both and requiring agreement is a cheap cross-check, but it isn't
required for the gate.

### Success criterion (the gate)

**Don't start a mutation engine unless all of the following hold:**

- On **at least two modules** (A and B, or A and the reserve if B has a scope
  violation):
  - the positive control → `EQUIVALENT`;
  - the negative control → `COUNTEREXAMPLE`, and the counterexample replays in
    iverilog (gold ≠ gate).
- The iverilog witness pre-check (step 2) passed for every negative control.
- Zero `UNKNOWN/TIMEOUT` among the gating checks, the vacuity guard passed on
  every check, and the repeat run matched.

**If any of these fail, stop.** The result is "the checker isn't validated". Record
it, diagnose it, and don't route around it by swapping in easier modules
without stating that the swap happened.

---

## 5. Record format

This is one JSON object per check, in a JSONL file that each invocation rewrites. Outcomes follow
the three-way contract in `learned_stopping_evaluation_protocol.md` §1.4.
`UNKNOWN/TIMEOUT` is never folded into pass or fail, and it always carries a
`reason`.

```json
{
  "schema": "formal_poc/v2",
  "check_id": "OC-26_mux4to1__negative__run1",
  "run": 1,
  "module": "mux4to1", "oc_id": "OC-26", "top": "mux4to1",
  "control": "positive_identical | positive_semantic | negative",
  "expected": "EQUIVALENT | COUNTEREXAMPLE",
  "reference": {"path": "external_sources/opencores_pilot/OC-26_mux4to1/mux4to1.v",
                "sha256": "43130abcca24607a3a063bcb96cb1bfe21c2acffc3ac187afdb31a3d8e965af5"},
  "candidate": {"path": "external_sources/formal_poc/fixtures/OC-26_mux4to1/negative_fixture_mux4to1.v",
                "sha256": "4cd207cef6e278aae59cf92ce780bb93520d96ec791da4e474ba3929197b8969",
                "kind": "byte_identical_copy | semantic_rewrite | one_edit_bug",
                "description": "s=01 and s=10 paths swapped (i1 <-> i2)"},
  "params_expected": {"WID": 4},
  "params_elaborated": {"reference": {"WID": 4}, "candidate": {"WID": 4}},
  "tool": {"yosys": "<yosys -V verbatim>", "iverilog": "<iverilog -V first line>",
           "flow": "miter -equiv + sat -prove-asserts"},
  "timeout_s": {"solver": 60, "wall": 120},
  "commands": [{"cmd": "yosys -s formal.ys", "script": "<full Yosys script>"}],
  "interface": {"z": {"direction": "output", "width": 4, "offset": 1, "upto": 0, "signed": 0}},
  "interface_match": true,
  "output_bits_compared": 4,
  "cell_types": {"reference": ["$eq", "$logic_not", "$mux", "$pmux"],
                 "candidate": ["$eq", "$logic_not", "$mux", "$pmux"]},
  "result": "EQUIVALENT | COUNTEREXAMPLE | UNKNOWN/TIMEOUT",
  "reason": null,
  "error": null,
  "witness_precheck": {"inputs": {"e": "1", "s": "01", "i1": "0001", "i2": "0010"},
                       "expected": {"reference": {"z": "0001"}, "candidate": {"z": "0010"}},
                       "observed": {"reference": {"z": "0001"}, "candidate": {"z": "0010"}},
                       "passed": true},
  "exhaustive_precheck": null,
  "counterexample": {"inputs": {"e": "1", "s": "10", "i0": "0000", "i1": "0001", "i2": "0000", "i3": "0000"},
                     "yosys_gold_outputs": {"z": "0000"}, "yosys_gate_outputs": {"z": "0001"}},
  "replay": {"simulator": "<iverilog -V first line>",
             "reference_outputs": {"z": "0000"}, "candidate_outputs": {"z": "0001"},
             "outputs_differ": true, "matches_yosys": true, "confirmed": true},
  "log_dir": "external_sources/formal_poc/runs/run1/OC-26_mux4to1__negative__run1",
  "elapsed_s": 0.08,
  "control_passed": true,
  "timestamp": "<ISO-8601, UTC>"
}
```

The example is abridged: `interface` lists every port in real records, and the
`witness_precheck` inputs include every input port.

- `reason` and `error` are `null` unless `result` is `UNKNOWN/TIMEOUT`. In that
  case `reason` is one of `formal_equivalence.REASON_CODES`: `solver_timeout`,
  `wall_timeout`, `tool_error`, `interface_mismatch`, `parameter_mismatch`,
  `scope_violation`, `vacuity_guard` or `replay_mismatch` (from the verifier),
  or `fixture_error` (from the PoC runner's pre-checks).
- `counterexample` and `replay` are `null` unless Yosys found a model. They are
  set for `COUNTEREXAMPLE`, and kept for audit on a `replay_mismatch`.
- `witness_precheck` is set only for `negative`.
- `exhaustive_precheck` is set only for `positive_semantic`, in the form
  `{"reference": {"input_bits", "vectors", "outputs_sha256"}, "candidate": {…}, "passed"}`.
- `control_passed` is computed, never hand-entered. It is `result == expected`,
  and a negative additionally needs `replay.confirmed`.

Full gold hashes (sha256):

```
1acc3d375a6d61bf553dc5eb533a0975e82e311c863ec2e755b3e795d18e7311  OC-01_prio_encoder/prio_encoder.v
43130abcca24607a3a063bcb96cb1bfe21c2acffc3ac187afdb31a3d8e965af5  OC-26_mux4to1/mux4to1.v
81f4836e271aa4d8f021d2e9e02ce3963644237e7aa3f2f2216eb7a1cc769a46  OC-13_qadd/qadd.v
```

---

## 6. Tooling is absent: install options and approvals needed

### Minimum toolchain for this PoC

**Yosys alone** (its built-in SAT solver covers combinational miters), plus the
iverilog 13.0 that's already installed, for the pre-checks and counterexample
replay. `eqy`, `sby` and external SMT solvers (z3, bitwuzla, yices) are **not
needed for the gate**. They become necessary for the sequential modules and for
larger designs, which is a later decision.

### Laptop options (macOS arm64)

| Option | Command | Gives | Trade-off |
|---|---|---|---|
| **L1: minimal (recommended for the PoC)** | `brew install yosys` | yosys 0.69 (+ libtommath, readline, tcl-tk, tomlplusplus) | One command. Homebrew versions float, so record `yosys -V` in every record. No eqy. |
| L2: + SymbiYosys and solvers | `brew install yosys sby bitwuzla yices2 z3` | adds sby 0.69, bitwuzla 0.9.1, yices2 2.7.0, z3 5.1.0 | Only needed for sequential/bounded proofs. Still no eqy. |
| L3: OSS CAD Suite (YosysHQ prebuilt bundle) | Download the dated `darwin-arm64` release from `github.com/YosysHQ/oss-cad-suite-build/releases`, clear the macOS quarantine flag on the archive, extract to e.g. `~/tools/`, then `source <dir>/environment` per session | yosys, **eqy**, sby and solvers from one dated build, with no Homebrew changes | The only packaged route to eqy found here. Large download. Asset name, size and quarantine step are from upstream docs and must be confirmed at download time. Pinned by release date, and the same release exists for Linux (see N1). |
| L4: eqy from source | clone `YosysHQ/eqy`, `make install PREFIX=~/.local` on top of L1 | eqy against Homebrew yosys | Not verified here. eqy and yosys versions must match. |

### NSCC options (unverified: the cluster couldn't be reached)

| Option | Approach | Notes |
|---|---|---|
| N0 (recommended) | **Don't use NSCC for this PoC** | Six combinational SAT checks take seconds on the laptop. NSCC matters only if later sequential proofs are heavy. |
| N1 | OSS CAD Suite `linux-x64` tarball extracted into `$HOME` or project storage; no root needed | The same dated release as L3 would give laptop/cluster version parity. Run inside a PBS job, not on the login node. |
| N2 | A site module or conda environment, if `module avail` shows one | Unknown until the §1 probe is re-run. |

### Approvals needed from you before the PoC starts

1. **Install:** choose L1 (recommended), L2 or L3 on the laptop. Every option
   changes the machine: Homebrew packages, or a large download in `~/tools`.
2. **Tool choice recorded:** per `learned_stopping_evaluation_protocol.md` §1.4,
   the chosen tool and its exact version go into `docs/decision_log.md` before
   the tool is used. Done as **D-48**. *Correction:* the protocol's "per D-06"
   pointer is a mis-reference. D-06 concerns **citation verification** (no
   citation enters a document unverified), not tool pinning. Tool pinning rests
   on §1.4 itself and on D-48.
3. **Where things live:**
   - fixtures and logs in a gitignored directory, recommended
     `external_sources/formal_poc/`, since the fixtures are derived from LGPL
     files and are meant to be temporary;
   - the checker script, e.g. `verilog_eval_demo/formal/`, tracked, with tests;
   - PoC records, e.g. `results/formal_poc/records.jsonl`, tracked or not.
4. **NSCC:** reconnect (VPN) only if N1 or N2 is wanted. Nothing in this PoC needs it.

**Explicitly out of scope until the §4 gate passes and a further decision
authorizes it:** mutation engine, sequential-module equivalence, trajectory
collection, LLM calls, model training, and any change to the ACE harness or to
`verilog_eval_demo/problems/`.
