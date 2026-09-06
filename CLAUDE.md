# CLAUDE.md — project context for Claude Code

Read this first. It's the map of the project so you can help without re-deriving everything.
**Last updated 2026-09-02.**

## Who

NTU URECA undergraduate research. Supervisor **Prof. Anupam Chattopadhyay** (hardware/chip design),
TA **Lim Yan Rui**, AI engineer **Aneesh Bendale** advising.

Vedavit is a 2nd-year CS undergrad. Intermediate Python. **No RL background — never assume it;
define jargon the moment you use it.** He wants to be taught, not handed answers: if he can derive
something, ask instead of telling. Be honest about what is toy, heuristic, or scientifically weak —
don't flatter the work. Concise and direct.

## What this project is

**A learned reward/value model that, inside an LLM Verilog repair loop, decides (a) which repair
strategy to escalate to next and (b) when to stop — optimised for tokens per solved problem, not
solve rate alone.** Published repair techniques are the *action space*; we are not inventing new
repair operators.

- **RQ1 (value):** can an explicit process-value estimate beat confidence- and stability-based stopping?
- **RQ2 (verifier, the novel bit):** does gating termination on an external independent verifier
  reduce confident-but-wrong stopping, especially under distribution shift?
- **Core thesis (hypothesis, ours):** a PRM is a *backward-looking* validity check, not a
  *forward-looking* stopping signal. "Stop when score > τ" is a selection process over the score's
  false positives — Goodhart on the time axis. The repair is an exogenous verifier whose errors are
  independent of the generator's.

> **History:** this began as "when should an agent stop?" over a knowledge-graph task. Anupam
> redirected it (~2026-08) toward **escalating RTL debugging loops**: different failure levels need
> different techniques; build an orchestration layer; reset context between levels to avoid "context
> rot"; a value model is the brain deciding retry vs escalate vs give up. He also said to define a value
> model and then a **cost model** — this has since been discussed and is settled; it is not an open
> question. (Earlier notes mis-recorded it as "coarse model".)

## The pipeline

```
spec (_prompt.txt)
  → GENERATE   Qwen2.5-Coder-7B via Ollama (localhost:11434/api/generate)
  → VERIFY     iverilog + vvp on VerilogEval _test.sv + _ref.sv   → PASS iff "Mismatches: 0"
  → REFLECT    separate LLM call → structured JSON
               {root_cause, observed_problem, recommended_change, failure_category, confidence}
  → CONTROLLER currently RULE-BASED  ← this is what the value model replaces
  → REPAIR / ESCALATE → loop (budget 5 evaluated candidates)
```

**Rungs implemented:**

| Rung | Action | Escalation trigger |
|---|---|---|
| 0 | repair in place (Reflexion-style) | `two_consecutive_failures`, `repeated_candidate_hash` |
| 1 | reset + resample (discard context, bumped temp + fresh seed, self-checking) | `rung1_selfcheck_exhausted` |
| 2 | reason-then-generate | (top rung) |

Constants: `L1_TEMPERATURE_BUMP=1.0`, `L1_TEMPERATURE_CAP=1.2`, `L1_RETRY_TEMPERATURE_STEP=0.2`,
`L1_MAX_RETRIES=2`, `L2_TEMPERATURE_BUMP=0.5`, `L2_TEMPERATURE_CAP=0.9`, `MEMORY_CAP=4`.

**Three arms:** `latest` (control — repair sees only the most recent reflection) ·
`memory` (sees up to 4 past failed attempts — Reflexion's actual design) · `escalate` (the ladder).

## Repo layout

- `verilog_eval_demo/verilog_pipeline.py` — shared helpers: `ask_model` (real Ollama telemetry),
  `extract_interface`, `compile_and_simulate`
- `verilog_eval_demo/run_escalation_loop.py` — the 3 arms + the ladder (main experiment)
- `verilog_eval_demo/run_reflexion_loop.py`, `run_reflexion_all.py` — single-arm Reflexion loop
- `verilog_eval_demo/compare_arms.py` — multi-seed arm comparison + McNemar
- `verilog_eval_demo/problems/` — all 156 VerilogEval trios
- `verilog_eval_demo/run_{sampling,revision,reasoning}_baseline.py`, `run_verilogeval.py` — early
  30-problem baselines. **Superseded** (easy subset, unmatched temperatures). Do not change; history.
- `src/` — the original synthetic stopping-policy harness. Superseded; kept for provenance.
- `nscc/*.pbs` — PBS jobs for NSCC ASPIRE 2A
- `results/escalation/seed{0..3}/{latest,memory,escalate}/<problem>/trajectory.jsonl` — **6,313 records**
- `docs/` — see below

## Key results (measured, not estimated)

Pooled over 4 seeds, 624 problem-instances per arm:

| Arm | Solved | Rate | Tokens/solved |
|---|---|---|---|
| `latest` | 270/624 | 43.3% | 15,301 |
| `memory` | 272/624 | 43.6% | 18,239 |
| **`escalate`** | **305/624** | **48.9%** | **14,057** |

- **Escalation wins on both axes** — better solve rate *and* cheaper per solved problem. Beats the
  control in every seed (+7, +8, +11, +9).
- **Reflexion-style memory is a null result that costs 20% more** (p=0.86).
- **~81% cycling** among problems needing >1 trial. Therefore: **"stop when the model repeats a
  candidate" saves 53% of compute and loses 0 solved problems.** *This is the bar the learned value
  model must beat.* If it can't beat a hash, the contribution collapses.
- **Localization is broken: 0/143** — reflections never cite the compiler's line number.
- **The localization signal was already there.** Every testbench prints
  `Hint: Output 'q' has 73 mismatches. First mismatch occurred at time 40.` plus semantic hints
  ("Your reset should be asynchronous, but doesn't appear to be"). Already in 3,734 stored records,
  never parsed.
- **First-divergence time is predictive** (early t≤50: 9.1% vs mid: 28.2% eventual solve).
  **Failure-location stability is null** (6.0% vs 5.8%) — despite being HDLFORGE's headline feature.

Full detail: `docs/reflexion_results.md`, `docs/review_reconciliation.md`.

## Next task

**The ACE-RTL-style harness is BUILT** (`verilog_eval_demo/ace/` + `run_ace_loop.py`,
131 tests passing). See `docs/ace_harness.md` for the data flow, the component mapping,
the deviations and what remains.

**Immediate next step: a LIVE-MODEL smoke test.** Ollama is not reachable from the
desktop workspace VM, so the smoke test so far replays stored candidates against the
real verifier (`smoke_replay.py`). Run `python3 verilog_eval_demo/run_ace_loop.py
--problems Prob085_shift4 --termination saturation` on the laptop shell or an NSCC node
to confirm the model path.

Then, in order: freeze the trajectory schema -> CVDP adapter (first check whether CVDP
emits anything equivalent to VerilogEval's `Hint:` lines, since `failure_signature()`
depends on them) -> trajectory collection until saturation -> AgentPRM baseline
(promise/progress, TD+GAE, **held-out PROBLEM split, not a trial split -- that leaks**)
-> our reward model.

**Do not** build the reward model, the value model or the AgentPRM baseline before the
collection schema is frozen.

## Two implementations, one pipeline

- `run_escalation_loop.py` is **FROZEN** as the **legacy fixed-ladder baseline**. It is
  the reproducible implementation that produced the 6,313-record escalation corpus.
  Tagged **`legacy-fixed-ladder`** at commit `498671c`. Do not modify it; the published
  numbers depend on it staying exactly as it is.
- `verilog_eval_demo/ace/` + `run_ace_loop.py` is a **new control layer over the same
  tested components**, not a competing pipeline. Generation, verification, reflection
  parsing, normalisation, hashing and telemetry are imported unchanged through
  `ace/_reuse.py`.

**Termination is no longer hard-coded to five candidates.** `--termination
saturation|fixed|stop_on_repeat|learned`; saturation (default) stops after N=5
consecutive candidates with no *measurable* improvement; a hard safety cap (default 20)
and stop-on-PASS are enforced regardless of policy. Improvement is structural --
`PASS > compiled functional > compile failure`, mismatch fractions compared only across
equal denominators, and `EQUAL`/`INCOMPARABLE` never count as progress.

## Conventions & gotchas

- **Model:** always `qwen2.5-coder:7b` via Ollama.
- **iverilog:** local install is **v13**, VerilogEval expects **v12**. v13 rejects the testbenches'
  `$dumpfile`/`$dumpvars` lines, so local `_test.sv` copies have them stripped (waveform-only; does
  **not** affect scoring).
- **Compile:** `iverilog -Wall -Winfloop -Wno-timescale -g2012 -s tb -o sim <cand> <test> <ref>`,
  then `vvp sim`. PASS iff `Mismatches: 0`.
- **Parse the interface from `_prompt.txt`, never from the candidate code** — parsing it from the
  candidate reinforces a wrong port list across trials.
- **Bound verifier output before it enters any prompt** (40 lines / 2000 chars). Without this:
  long compile dump → long repair prompt → longer rambling generation → longer next dump.
  Observed blow-up 821 → 8,296 tokens/trial.
- **Cycle detection uses the normalised hash** (strip comments, collapse whitespace, drop whitespace
  around `( ) [ ] , ;`). Exact hashing undercounts cycling.
- **Rung 1 was once a silent no-op:** at temp 0.7 the model produced byte-identical greedy output.
  The diversity threshold sits between 0.7 and 0.9. Any new stochastic rung must be **self-checking**.
- **Git:** `git add -A && git commit -m "..." && git push` (Keychain holds the token).
- **Statistics honesty:** pooling 4 seeds over the same 156 problems inflates McNemar significance —
  seeds are not independent samples. Report the consistent per-seed margin.

## Cross-agent synchronization (standing convention)

After every completed implementation milestone or experiment:

1. Update **`docs/current_state.md`** — the single source of truth for where things
   stand. Keep it concise and **replace** stale content; do not append history.
   It carries: current objective · work completed · files changed · tests and runs ·
   measured results · unresolved problems · decisions needing user input ·
   the exact recommended next step.
2. Record durable research decisions in **`docs/decision_log.md`** (append-only:
   entries are superseded, never deleted, each with its reasoning and what would
   overturn it).
3. Commit both **with** the corresponding code changes, in the same commit.
4. **Do not create separate GPT handoff files** unless explicitly requested.
   `docs/current_state.md` is the handoff.

## Docs in this repo

- `docs/reflexion_results.md` — the Reflexion study results
- `docs/literature_review.md` — systematic review (~795 lines). **Primary lit document.**
- `docs/review_reconciliation.md` — reconciles the Claude Code and Gemini reviews; citation audit
- `docs/research_notes.md` — running "must-know" notes; append as papers are studied
  (legend: plain = established lit, `[HYP]` = our hypothesis, `[ME]` = project implication)
- `docs/proposal.md`, `docs/roadmap.md`, `docs/project_so_far.md` — older; partly superseded

## Positioning (for write-ups)

Nearest prior work is **HDLFORGE (arXiv:2603.04646)** — a *learned* escalation controller in an RTL
loop, but it escalates **models** (7B → Claude 3.5) via a 5-feature logistic score and reports
**latency, not tokens**. A reviewer will raise it; the differentiation must be explicit: heterogeneous
*technique* actions, a trajectory-trained value model, and cost-per-solved as the headline metric.

**⚠ Verify every citation independently.** A Gemini Deep Research review supplied real papers with
fabricated arXiv IDs (one ID reused across four papers). Correct IDs for the ones that matter:
CVDP **2506.14074**, "Why Retrying Fails" **2605.08563**, Veri-Sure **2601.19747**,
SynthFix **2604.17184**, HyDRA **2605.17106**, AgentPRM **2511.08325**, HDLFORGE **2603.04646**.
