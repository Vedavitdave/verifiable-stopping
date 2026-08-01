# Verifier-Calibrated Process-Value Stopping for LLM Agents

NTU URECA research project. **Author:** Vedavit (Dave Vedavit Amit) · **Supervisors:** Anupam Chattopadhyay, Lim Yan Rui.

## Core thesis (primary contribution)

A process-reward signal (PRM-style) is a *backward-looking validity check* ("did anything break so far?"), not a *forward-looking stopping signal* ("is another step worth it?"). Any "stop when confidence > τ" rule is a selection process over that signal's false positives → **confident-but-wrong early stopping**.

The **distinctive contribution** of this project is **verifier calibration**: gating termination with an **external verifier whose errors are independent of the agent's**, and calibrating the stop threshold on the subpopulation of trajectories actually stopped on. This is what "verifier-calibrated" means, and it is the part **not covered by prior work** — CaRT learns a stopping policy but has no verifier; AgentPRM supplies only a value signal. The explicit process-value estimate is the *enabling* component; the verifier gate is the *novel* one.

## Research questions

*Refined from the project proposal.*

**RQ1 (value).** Can an **explicit process-value estimate** improve learned stopping decisions **beyond confidence-based and trajectory-based** stopping policies?

**RQ2 (verifier — the primary novelty).** Does **gating termination with an external, independent verifier** reduce confident-but-wrong early stopping beyond what any *internal* signal (value or confidence) achieves alone — especially under distribution shift?

## Hypotheses

**H1.** An explicit estimate of the *expected value of one additional reasoning step* yields better stopping than confidence-based stopping — reducing unnecessary computation while maintaining or improving final accuracy.

**H2.** Calibrating the stop decision against an **independent verifier** further reduces false-confident stops beyond H1, and this gap widens under distribution shift.

## Where this sits in the literature

```
POSSIBLE NOVEL CONTRIBUTION   verifier-calibrated stopping (independent verifier + conditional calibration)
        ▲
MY PROPOSAL                   explicit process-value  →  stop decision  →  verifier gate
        ▲
ESTABLISHED LITERATURE        Let's Verify (PRM)   AgentPRM (promise/progress)   CaRT (learned stopping)   KG verifiers (PGR/GLEAN)
```

## Roadmap (build phases)

| Phase | Milestone | Status |
|---|---|---|
| **P0** | Stopping-policy comparison harness (mock agent, logging schema, baseline policies) — *this repo, day 1* | in progress |
| P1 | Explicit process-value model (AgentPRM promise/progress via MC rollouts) | planned |
| P2 | KG fact-verification verifier (PGR-style) | planned |
| P3 | Stopping controller = value estimate gated by verifier (CaRT-style mechanism) | planned |
| P4 | Verifier calibration + incomplete-verifier handling (GLEAN) | planned |
| P5 | Full evaluation: cost-accuracy Pareto, false-stop rate, distribution-shift tests | planned |

## What's in the repo today (P0)

A runnable framework that compares stopping policies on a synthetic information-gathering task — **no GPU / no LLM required yet** (a mock agent stands in for Qwen). It exists to establish the *evaluation skeleton* the whole project plugs into: a common logging schema, a `StopPolicy` interface, baseline policies, and a cost-vs-accuracy comparison.

```
src/
  task.py        synthetic multi-step info-gathering task (has an optimal stop point)
  agent.py       mock agent: per-step confidence (deliberately miscalibrated), answer, true success prob
  policies.py    StopPolicy interface + FixedBudget, ConfidenceThreshold, TrajectoryStability,
                 OracleValue (upper bound), ExplicitValueStub (where the trained model will go)
  harness.py     runs episodes, logs checkpoints, scores CaRT-style discounted objective
experiments/
  run_compare.py runs all policies over many tasks -> results/summary.csv + results/cost_vs_accuracy.png
```

The mock agent's confidence is **deliberately tied to conversation length, not to true information sufficiency** — reproducing the exact spurious cue CaRT warns about ("stop when the dialogue is long"). This lets P0 already *demonstrate* why confidence-based stopping is beaten by a value-based rule.

## Quick start

```bash
pip install -r requirements.txt
python experiments/run_compare.py
# -> prints a comparison table, writes results/summary.csv and results/cost_vs_accuracy.png
```

## Model & domain choices

- Agent model (later phases): **Qwen** (fixed).
- Controlled verification domain: **knowledge-graph fact verification**.

## References

Lightman et al. 2023, *Let's Verify Step by Step* (PRM). · Liu et al. 2025, *CaRT: Teaching LLM Agents to Know When They Know Enough*. · Xi et al. 2025, *AgentPRM*. · plus KG-verifier work (PGR, GLEAN) and stopping baselines (ES-CoT, FlashThink).
