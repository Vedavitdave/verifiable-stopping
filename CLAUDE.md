# CLAUDE.md — project context for Claude Code

Read this first. It's the map of the project so you (Claude Code) can help without re-deriving everything.

## What this project is

NTU URECA undergraduate research: **Verifier-Calibrated Process-Value Stopping for LLM Agents.**
Goal: teach an LLM agent to decide *when to stop* (stop generating / revising / sampling) at the
right moment — not so early it's wrong, not so late it wastes compute — and crucially, avoid
**confident-but-wrong early stopping**.

- **RQ1 (value):** can an explicit process-value estimate ("is one more step worth it?") beat
  confidence-based and trajectory-based stopping?
- **RQ2 (verifier — the novel contribution):** does gating termination with an external,
  independent verifier reduce confident-wrong stopping beyond any internal signal, esp. under
  distribution shift?
- **Hypothesis:** explicit value beats confidence stopping (less compute, same/better accuracy);
  the verifier gate helps further.

## The pipeline (all local, no GPU needed yet)

`prompt -> local LLM writes Verilog -> iverilog runs the testbench -> PASS/FAIL`

- **Agent:** `qwen2.5-coder:7b` via **Ollama** (HTTP API at `http://localhost:11434/api/generate`).
- **Verifier:** Icarus Verilog (`iverilog` + `vvp`) running **VerilogEval** testbenches.
- **Task/benchmark:** VerilogEval spec-to-RTL (model must produce a module named `TopModule`;
  each problem ships `_prompt.txt`, `_ref.sv` (reference = `RefModule`), `_test.sv` (testbench)).

## Repo layout

- `src/` — the toy stopping-policy comparison harness (synthetic task; demonstrates the hypothesis).
- `verilog_verifier_demo/` — minimal "verifier works" demo (full adder + testbench + model->verify loop).
- `verilog_eval_demo/problems/` — real VerilogEval problems (Prob001..Prob030 trios).
- `verilog_eval_demo/run_verilogeval.py` — single-shot pass@1 runner.
- `verilog_eval_demo/run_sampling_baseline.py` — best-of-N sampling baseline (step-type #3).
- `results/` — generated plots/data (gitignored).

## Current status

Base foundation works end-to-end on an M4/16GB laptop. Got 92% pass@1 on 12 problems; scaled to 30.
The loop is currently **single-shot / sampling** — a genuine stop/continue decision doesn't exist yet.

## The plan (what to build next)

Supervisor (Lim) asked to try **all three "step" definitions**, measure a **baseline** for each,
then build the **value model**:
1. **Sampling** (a step = one more independent attempt) — `run_sampling_baseline.py`. IN PROGRESS.
2. **Revision rounds** (write -> see failing tests -> revise -> repeat) — NEXT.
3. **Reasoning steps** (think in segments before committing code) — LAST.
For each: build the loop, collect trajectories, measure baseline (accuracy vs steps). Then train a
process-value model to beat the baselines, then add the verifier-calibrated stopping (RQ2).

## Conventions & gotchas

- **Model:** always `qwen2.5-coder:7b` via Ollama. Temperature 0 for deterministic, ~0.8 for sampling diversity.
- **iverilog version:** local install is **v13**, but VerilogEval expects **v12**. v13 rejects the
  testbenches' waveform-dump lines, so the local `_test.sv` copies have had `$dumpfile`/`$dumpvars`
  stripped (waveform-only; does NOT affect scoring). For an "official" run use iverilog v12.
- **Compile:** `iverilog -Wall -Winfloop -Wno-timescale -g2012 -s tb -o sim <cand> <test> <ref>`;
  run `vvp sim`; PASS iff output has `Mismatches: 0`.
- **Git:** normal loop — `git add -A && git commit -m "..." && git push` (Keychain stores the token).

## Research notes (in this repo, docs/)

- `docs/research_notes.md` — must-know foundations, updated as papers are read
- `docs/proposal.md` — the original research proposal (Proposal 1 is primary)
- `docs/roadmap.md` — interleaved reading + build roadmap
- `docs/project_so_far.md` — plain-language summary of progress

Papers: Let's Verify Step by Step (done), CaRT (in progress), AgentPRM (next) — these design the value model.
Keep `docs/research_notes.md` updated as new papers are studied.
