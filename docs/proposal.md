|                                                                                                                                                                                                                                                                                                                                           |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Core objective.** Develop termination controllers that stop LLM agents when further work is unlikely to help, while avoiding confident termination on wrong answers. The programme begins with an explicit process-value signal, then adapts decisions to instance difficulty, and finally expands stopping into cost-aware escalation. |

# 1\. Problem and Research Gap

Current agent systems often rely on fixed turn limits, fixed thresholds,
or the model's own confidence. These approaches can waste compute on
easy cases and stop too early on difficult or misleading cases. More
importantly, a high internal score does not guarantee that the final
answer is correct.

The reviewed literature provides separate pieces of a solution: AgentPRM
supplies step-level promise and progress signals \[1\]; CaRT learns when
to stop but identifies explicit value estimation as missing \[2\];
verifier frameworks show that partial and final outputs can be checked
against external rules or evidence \[3-6\]; and Atropos shows that
predicted failure can trigger model escalation rather than simple
termination \[9\]. These pieces have not been evaluated as one coherent
termination framework.

# 2\. Proposal Map

| **Proposal** | **Main idea**                              | **Practical gap addressed**                                                                  | **RQs**  |
| ------------ | ------------------------------------------ | -------------------------------------------------------------------------------------------- | -------- |
| **1**        | Verifier-calibrated process-value stopping | Stop decisions lack an explicit value estimate and may be confidently wrong.                 | RQ1, RQ2 |
| **2**        | Difficulty-adaptive termination            | One global threshold or policy cannot allocate compute well across easy and hard instances.  | RQ3      |
| **3**        | Graded termination and escalation          | Binary stop/continue cannot rescue cases that need a stronger model, more evidence, or help. | RQ5      |

# 3\. Proposal 1: Verifier-Calibrated Process-Value Stopping

**Targeted questions:** RQ1 and RQ2. RQ4 is used as a shared evaluation
question, not as the main contribution.

**Research aim:** Use an AgentPRM-style promise/progress score as the
explicit value signal for a CaRT-style stop policy, then require
external verification before the agent is allowed to terminate.

**Central idea:** The controller should estimate whether another step is
likely to improve the outcome enough to justify its cost. A separate
verifier then checks whether the proposed answer is sufficiently
grounded. The agent stops only when continued work has low expected
value and verification risk is acceptable.

**Why this is non-trivial:** A raw high PRM score is not a safe stopping
rule. The score may be miscalibrated or exploited by the agent. The
research problem is to learn the value of continuing, distinguish
progress from confidence, and combine this with a verifier that may
itself be incomplete.

  - > **Method.** Collect successful and failed trajectories with
    > labelled prefixes. Train a process-value model from promise and
    > progress signals, and train a stop head using counterfactual
    > prefixes where one additional step changes the correct decision.

  - > **Verification.** Start in a domain with structured evidence, such
    > as knowledge-graph fact verification. The verifier checks the
    > claim and its evidence path; a later extension can use
    > guideline-based or executable verifiers.

  - > **Baselines.** Fixed turn budget, CaRT, ES-CoT, a raw PRM
    > threshold, verifier-only stopping, and an oracle derived from
    > complete trajectories.

  - > **Measures.** Task success, tokens or interaction steps,
    > false-stop rate, unnecessary continuation, stop-signal
    > calibration, verifier coverage, and cost-accuracy Pareto
    > performance.

  - > **Main contribution.** A clean separation between process value,
    > the stopping decision, and external correctness checking. This
    > directly tests whether PRM signals can supply the explicit value
    > function missing from current learned termination policies.

  - > **Key risk.** A strict but incomplete verifier may block correct
    > answers. Results must separate wrong-answer prevention from
    > verifier failure or missing knowledge.
    
    ![](media/image4.png)![](media/image5.png)But tbh u dun rly need to
    test, just choose qwen or smth similar and stick with it

# ![](media/image6.png)

**Understand the stopping problem**

CaRT

Read:

  - abstract and introduction

  - problem formulation

  - how counterfactual stop/continue examples are generated

  - main results

  - limitations and future work

Understand what information does CaRT use to decide whether to stop, and
why is this not yet an explicit continuation-value estimate?

**Understand the value signal**

AgentPRM: Step-Wise Promise and Progress

Focus on:

  - definitions of promise and progress

  - how labels are generated

  - why promise alone is insufficient

  - test-time search

  - ablations and failure cases

Understand if these signals can estimate the benefit of one more agent
step

Process Reward Models for LLM Agents: Practical Framework and Directions

Focus on:

  - actor–critic interpretation

  - Monte Carlo rollout labels

  - reward hacking

  - available code

This paper is useful for implementation because its AgentPRM framework
and code are aimed at practical agent training.

U**nderstand verification**

PGR

Focus on:

  - how a natural-language claim becomes graph operations

  - how evidence paths are executed

  - where verification errors originate

Reference for implementing the first KG verifier.

Interwhen

Focus on:

  - how partial reasoning is monitored

  - when the verifier is invoked

  - how verification feedback changes the trajectory

Useful for designing the interface between your agent and verifier.

GLEAN

Focus on:

  - verifier calibration

  - uncertainty

  - active verification

  - what happens when guidelines or evidence are incomplete

GLEAN is relevant to your incomplete-verifier risk because it treats
verification as calibrated evidence accumulation and triggers additional
checking when uncertainty is high.

# 4\. Proposal 2: Difficulty-Adaptive Termination

**Targeted question:** RQ3. RQ4 again supports common evaluation.

**Research aim:** Replace one-size-fits-all stopping with a controller
that changes its threshold or policy using early signals from each
individual trajectory.

**Central idea:** Easy instances should stop quickly, while difficult or
unstable instances should receive more compute. Difficulty is inferred
online rather than assigned from a dataset label.

**Why this is non-trivial:** Changing a threshold based only on prompt
length or a static difficulty label would be weak. The useful
contribution is to predict the marginal benefit of further interaction
from agent-specific signals available at runtime.

  - > **Candidate signals.** Early PRM slope and variance, verifier
    > uncertainty, disagreement between value and verifier scores,
    > novelty of new evidence, repeated tool outputs, and instability
    > across candidate actions.

  - > **Controller.** Learn a contextual threshold or small policy that
    > estimates whether the next step is worth its cost. Training labels
    > come from completed trajectories by measuring how often later
    > steps repair or damage the answer.

  - > **Evaluation.** Compare global thresholds, CaRT, ES-CoT, and the
    > adaptive controller across easy, medium, hard, and
    > out-of-distribution instances. Report both aggregate performance
    > and performance within difficulty strata.

  - > **Measures.** Accuracy, cost, premature stopping by difficulty,
    > excess computation on easy cases, calibration, and robustness when
    > the task distribution changes.

  - > **Main contribution.** Instance-level compute allocation for
    > interactive agents, rather than a minor threshold-tuning result.

  - > **Key risk.** The controller may learn dataset shortcuts. Only
    > prefix information should be available, and evaluation should
    > include distribution shifts and held-out task families.

# 5\. Proposal 3: Graded Termination and Escalation

**Targeted question:** RQ5. This proposal can reuse the value and
verification signals developed in Proposal 1.

**Research aim:** Expand termination from stop/continue into a small set
of practical actions: continue, stop and answer, or escalate to a
stronger model. Asking for targeted evidence or human help can be added
after the core three-action study.

**Central idea:** A likely failure should not always cause termination.
Some cases are worth rescuing through a stronger model or extra
verification, while others should be stopped cheaply.

**Why this is non-trivial:** The policy must predict not only failure,
but whether escalation is likely to repair that failure enough to
justify additional cost. Unnecessary escalation can be as harmful
economically as premature stopping is technically.

  - > **Method.** Run a lower-cost agent first. At checkpoints, a
    > cost-sensitive policy selects continue, stop, or transfer the
    > current context to a stronger model. The policy uses process
    > value, verifier confidence, uncertainty, and estimated escalation
    > gain.

  - > **Baselines.** Always use the cheap model, always use the strong
    > model, fixed-budget escalation, confidence thresholding, binary
    > stopping, and Atropos-style predicted-failure hotswapping.

  - > **Measures.** Final success, total cost and latency, rescued
    > failures, destructive escalations, unnecessary escalations, missed
    > rescue opportunities, and risk-coverage or cost-coverage curves.

  - > **Main contribution.** A deployment-oriented termination policy
    > that treats stopping as resource routing rather than a single
    > binary decision.

  - > **Key risk.** The action space can grow too quickly. The first
    > study should remain limited to continue, stop, and escalate;
    > clarification and human handoff are later extensions.

# 6\. Shared Experimental Plan

  - > **Stage 1 - controlled domain.** Use knowledge-graph fact
    > verification or another task with clear external evidence. This
    > makes false stopping measurable and supports verifier ablations.

  - > **Stage 2 - common stopping interface.** Log candidate answers,
    > value scores, verifier scores, actions, costs, and final outcomes
    > at fixed checkpoints so all methods can be compared fairly.

  - > **Stage 3 - transfer.** Test whether the learned controller
    > transfers to a less structured agent task. The aim is not
    > universal generality, but evidence that the policy captures more
    > than one dataset-specific stopping rule.

  - > **Required ablations.** Promise-only versus promise-plus-progress;
    > implicit versus explicit value; no verifier versus verifier;
    > global versus adaptive policy; binary versus graded actions.

# 7\. Recommended Research Sequence

|                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Primary project: Proposal 1.** It addresses the clearest algorithmic and reliability gap and creates the signals needed by the later work. Proposal 2 is the most natural extension and can form a second study or a strong ablation section. Proposal 3 has high deployment value but should follow once value estimation and verification are stable. Full joint optimization of exploration and termination (RQ6) should remain future work. |

# References

\[1\] Zhiheng Xi et al. (2025). [<span class="underline">AgentPRM:
Process Reward Models for LLM Agents via Step-Wise Promise and
Progress.</span>](https://arxiv.org/abs/2511.08325)

\[2\] Grace Liu et al. (2025). [<span class="underline">CaRT: Teaching
LLM Agents to Know When They Know
Enough.</span>](https://arxiv.org/abs/2510.08517)

\[3\] Vishak K. Bhat et al. (2026). [<span class="underline">interwhen:
A Generalizable Framework for Verifiable Reasoning with Test-time
Monitors.</span>](https://arxiv.org/abs/2602.11202)

\[4\] Yichi Zhang et al. (2026).
[<span class="underline">Guideline-Grounded Evidence Accumulation for
High-Stakes Agent
Verification.</span>](https://arxiv.org/abs/2603.02798)

\[5\] Shuzhi Gong et al. (2026). [<span class="underline">Multi-Sourced,
Multi-Agent Evidence Retrieval for
Fact-Checking.</span>](https://arxiv.org/abs/2603.00267)

\[6\] Yuanzhen Hao and Desheng Wu (2025). [<span class="underline">Fact
Verification on Knowledge Graph via Programmatic Graph
Reasoning.</span>](https://aclanthology.org/2025.findings-emnlp.293/)

\[7\] Minjia Mao et al. (2025). [<span class="underline">Early Stopping
Chain-of-thoughts in Large Language
Models.</span>](https://arxiv.org/abs/2509.14004)

\[8\] Chenxu Yang et al. (2025). [<span class="underline">Dynamic Early
Exit in Reasoning Models.</span>](https://arxiv.org/abs/2504.15895)

\[9\] Naryeong Kim and Shin Yoo (2026).
[<span class="underline">Atropos: Improving Cost-Benefit Trade-off of
LLM-based Agents under Self-Consistency with Early Termination and Model
Hotswap.</span>](https://arxiv.org/abs/2604.15075)

\[10\] João Sedoc, Baotong Zhang, and Dean Foster (2026).
[<span class="underline">Trust but Verify: Prover-Verifier Deliberation
for Selective LLM Prediction.</span>](https://arxiv.org/abs/2605.25133)
