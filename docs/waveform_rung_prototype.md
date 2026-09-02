# Waveform rung — feasibility prototype

**Date:** 2026-09-03 · **Code:** `verilog_eval_demo/vcd_to_json.py`, `verilog_eval_demo/dumper.v`
· Verified end-to-end on `Prob085_shift4`, iverilog v12.

## The blocker nobody had checked

**0 of the 156 testbenches still contain `$dumpfile`/`$dumpvars`.** They were stripped because the
local iverilog is v13 and VerilogEval targets v12. So **nothing in the pipeline currently emits a
waveform at all** — a VCD-based rung could not have been built without noticing this first.

**Fix: don't edit the testbenches.** `dumper.v` is a separate module carrying the dump directives,
compiled alongside with `-s tb -s dumper`. All 156 testbenches stay byte-identical to the official
release, and the v13/v12 issue is sidestepped rather than worked around. Confirmed: the run
reproduces the stored trajectory exactly (73 mismatches, first at t=40, finish 2136 ps) and now also
writes a VCD.

## What the VCD already contains

The VerilogEval testbenches expose **`q_ref` and `q_dut` in the same scope**. The golden-model diff
is already in the waveform — there is nothing to build for it.

## The recipe, with step 1 for free

The waveform literature (VerilogCoder 2408.08927, VeriPilot 2606.23759, BluesFL 2605.17290) agrees
on: (1) find the first divergence time against a reference, (2) slice back from the diverging
signal, (3) hand the LLM a short path of (signal, value, time) tuples — never the raw dump.

**We get step 1 free.** The testbench already prints `First mismatch occurred at time 40`, and
`extract_features.py` already parses it into `first_div_time_raw`. No AST tracer is needed to know
*where* to look — only, possibly, to know *why*.

## Cost

| Representation | Bytes | ≈ tokens |
|---|---|---|
| Full VCD dump | 75,964 | 18,991 |
| Window, pretty JSON | 1,246 | 311 |
| **Window, compact JSON** | **839** | **209** |

**98.9% reduction**, and ~10% of one trial's average budget (~2,120 tokens). Affordable as a rung.

## The evidence that it carries information the hints do not

`Prob085_shift4`, trial 1. The candidate has **two** bugs:

```verilog
always @(posedge clk) begin          // BUG 1: synchronous reset; reference is async
  ...
  q <= {q[2:0], 1'b0};               // BUG 2: shifts LEFT; reference shifts RIGHT (q <= q[3:1])
```

The testbench hint catches only the first: *"Your reset should be asynchronous, but doesn't appear
to be."* On the shift direction it says only `Output 'q' has 73 mismatches. First mismatch occurred
at time 40.`

The 209-token window shows the second one plainly:

```
 t=25   dut 1111   ref 1111   ok
 t=35   dut 1110   ref 0111   ✗
 t=45   dut 1100   ref 0011   ✗
```

The reference shifts right (`1111 → 0111 → 0011`), the candidate shifts left
(`1111 → 1110 → 1100`). **The direction of the bug is readable off four rows.**

> **The hint line and the waveform window are complementary, not redundant.** The hint diagnoses the
> reset; the window diagnoses the direction. Neither alone surfaces both bugs. That is the empirical
> case for a waveform rung — on a real failing candidate, with the token cost measured.

## What this does not yet establish

One example is not a result. WaveformQA (2607.20638) found one-shot-with-waveform beats zero-shot on
only 8 of 21 models, so **a 7B may still fail to use this even when it is legible to us**. The rung
must be self-checking — measured against rung 0 on the same problems — exactly as rung 1 had to be
after it silently ran as a no-op at temperature 0.7.

Next cheap step: generate windows for the ~60 problems whose trial-1 failure is functional (not
compile), and check whether the diverging behaviour is visually diagnosable in each — before
spending any GPU on a rung.
