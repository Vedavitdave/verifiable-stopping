# URECA — Reading + Build Roadmap
**Project:** Verifier-Calibrated Process-Value Stopping for LLM Agents (Proposal 1)
**Model:** Qwen (fixed) · **Domain:** KG fact verification · _Last updated: 2026-07-24_

## Working thesis (hypothesis, not yet confirmed)
A PRM is a **backward-looking validity check**, not a **forward-looking stopping signal**. Any "stop when score > τ" rule is a *selection process over the score's false positives*, so it enriches confident-wrong stops — Goodhart's law on the time axis. The repair is not a better PRM but an **exogenous verifier** whose errors are independent of the generator's, plus **calibration conditional on the stopped subpopulation**.

## Reading order (sorted by prerequisite concepts)
| Tier | Paper | Read for |
|---|---|---|
| 0 | Let's Verify Step by Step (2305.20050) | ORM vs PRM, best-of-N, Goodhart — the shared vocabulary |
| 1 | CaRT | The stop decision; its admitted "no explicit value" gap |
| 1 | AgentPRM | promise/progress — the value signal that fills CaRT's gap |
| 2 | PRMs for LLM Agents (Practical Framework) | Code, actor-critic framing, MC rollout labels — build from this |
| 3 | PGR | KG claim → graph operations — your first verifier |
| 3 | interwhen | agent ↔ verifier interface, test-time monitors |
| 3 | GLEAN | verifier calibration + incomplete-verifier handling (key risk) |
| 4 | ES-CoT, FlashThink | baselines (comparison only) |
| 4 | Atropos | Proposal 3 (escalation) — parked |

## Build phases (gated on reading)
| Phase | Milestone | Gate |
|---|---|---|
| P0 | Agent loop + logging harness (KG task, Qwen). Log candidate/value/verifier/action/cost/outcome per checkpoint. **Build first — verifier-agnostic.** | Tier 0 + Tier 1 concepts |
| P1 | Process-value scorer (promise/progress via MC rollouts) | AgentPRM + Practical Framework |
| P2 | KG verifier (NL claim → graph query → evidence path) | PGR |
| P3 | Stop policy = value estimate gated by verifier | revisit CaRT |
| P4 | Verifier calibration + incomplete-verifier handling | GLEAN + interwhen |
| P5 | Baselines + evaluation (false-stop rate, cost-accuracy Pareto) | ES-CoT, FlashThink |

## Status
Currently in Tier 0 (Let's Verify), paused mid-introduction on open questions Q4–Q7.
