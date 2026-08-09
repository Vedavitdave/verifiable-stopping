# Verilog verifier demo

The smallest possible version of "an executable verifier" — the thing that will
replace the made-up `success_prob` in our harness with a real pass/fail.

- `full_adder.v` — a *correct* candidate module (pretend an LLM wrote it).
- `full_adder_buggy.v` — a *wrong* candidate (same name, has bugs).
- `tb_full_adder.v` — the **verifier**: drives all 8 inputs, computes the right
  answer independently (`a + b + cin`), compares, prints `RESULT: PASS/FAIL`.

## Install the simulator (Icarus Verilog) on macOS

```bash
brew install icarus-verilog
```
(If you don't have Homebrew: install it from https://brew.sh first.)

## Run the verifier

```bash
cd ~/Documents/URECA/verifiable-stopping/verilog_verifier_demo

# correct answer -> should print RESULT: PASS
iverilog -o fa_good tb_full_adder.v full_adder.v && vvp fa_good

# buggy answer -> should print mismatches then RESULT: FAIL
iverilog -o fa_bad  tb_full_adder.v full_adder_buggy.v && vvp fa_bad
```

`iverilog` compiles the testbench + candidate into a simulation; `vvp` runs it.

## Why this matters

This pass/fail is the **external verifier** at the heart of the project:
its judgment does not depend on how the model "reasoned" — it just runs the
circuit and checks it. That independence is exactly what a stopping signal
needs. VerilogEval is the same idea at scale (156 problems, real testbenches).
