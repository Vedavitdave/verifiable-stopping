# Literature Review — Verifier-Calibrated Process-Value Stopping / Learned Escalation for LLM RTL Debugging

*Compiled 2026-09-02. Living document. Companion to `docs/research_notes.md` and `docs/reflexion_results.md`.*

---

## 0. Scope and method

### 0.1 What this review is for

My URECA contribution, stated sharply: **a learned reward/value model that, inside an LLM RTL
debugging loop, decides (a) which repair strategy to escalate to next and (b) when to stop**, judged
primarily by *tokens (or dollars) per solved problem*, not solve rate alone. Existing repair
techniques are the **action space** — I want to *incorporate published methods as rungs*, not invent
new repair operators. RQ2 adds an external verifier gate on the *stop* decision to suppress
confident-but-wrong early stopping, especially under distribution shift.

So the review has two jobs:

1. **Novelty audit.** Has anyone built a learned policy that selects among *multiple distinct* repair
   strategies in an LLM code-repair loop? For RTL specifically? Is cost-per-solved a standard axis?
2. **Component mining.** Which published techniques are validated enough to adopt as rungs/actions,
   and which have usable open-source code? With a first-class focus on **software** code-repair
   agents, per supervisor's instruction to mine the more-mature software literature.

### 0.2 Method

- Search across arXiv (cs.AR, cs.SE, cs.AI, cs.LG, cs.CL), Google Scholar, Semantic Scholar,
  ResearchGate, HuggingFace, alphaXiv; forward and backward citation following from the seed papers
  the proposal names.
- ~45 distinct searches, ~10 full-text fetches, across the six areas below plus the software
  deep-dive. Coverage is broad but not exhaustive; the RTL-agent literature is growing weekly
  (many cited papers are from 2026).
- For every relevant paper I record: citation + arXiv ID; 2-sentence summary; **its action space**;
  whether action choice is **fixed/heuristic or learned**; **the decision signal**; **code
  availability**; **what I could directly reuse**.
- Honesty policy: where my contribution is less novel than hoped, this document says so in plain
  language (see §8 and §10) and proposes how to sharpen it.

### 0.3 A caveat on dates

Many of the most relevant papers (VeriPilot, HDLFORGE, MechMem-RTL, "Why Retrying Fails", the
Stackelberg framework, "To Run or Not to Run", Trace2Skill, VRR-Stop) were posted between **March and
August 2026** — i.e. *while this project was already running*. The field is moving fast and several
of these were not visible when the proposal was written. This is the main reason the novelty picture
below is tighter than the proposal assumes.

---

## 1. Area-by-area summaries

### 1.1 LLM / agentic RTL and Verilog repair

| Work (arXiv) | What it does (2 sent.) | Action space | Fixed or **Learned** choice? | Decision signal | Code | Directly reusable |
|---|---|---|---|---|---|---|
| **RTLFixer** — Tsai et al., DAC'24 (2311.16543) | Fixes *syntax/compile* errors in LLM Verilog via RAG over a human-authored error-handbook + ReAct loop. Corrects ~98.5% of compile errors; +32.3/+10.1 pp pass@1 on VerilogEval Machine/Human. | {retrieve handbook entry for this compiler error, apply suggested edit, recompile} | **Fixed** ReAct loop; retrieval is similarity-based | compiler error string → RAG key | **Yes**, NVlabs/RTLFixer (incl. error-handbook DB) | The **error handbook + retrieval** *as a syntax-repair rung*; the compile-error taxonomy |
| **MEIC** — Xu et al., ICCAD'24 (2405.06840) | Dual-agent (fix agent + scoring agent) iterative loop over compiler + simulator feedback for syntax *and* function bugs. "Make Each Iteration Count." | {diagnose, patch, score patch, iterate/stop} | **Fixed** iteration cap; scoring agent is an LLM judge, not learned | compiler/sim logs + LLM score | Not clearly public | The **fix/score two-agent split**; iteration-count framing (their headline is that debug is *not* one-shot) |
| **VerilogCoder** — Ho et al., AAAI'25 (2408.08927) | Multi-agent Verilog *writer* with graph-based task planning + an **AST-based waveform-tracing tool** that pinpoints the signal/line responsible for a functional mismatch. | {plan sub-task, write, syntax-check, simulate, **AST-trace waveform to a suspect expression**, fix} | **Fixed** planner + tool-use; no learned selector | task-relation graph + waveform trace | **Yes**, NVlabs/VerilogCoder | The **AST waveform tracer** — a concrete answer to "don't dump the whole VCD"; port as a localization rung |
| **VeriPilot** — Wn et al. (2606.23759) | Golden-model-guided 4-agent debugger: co-simulate DUT vs Python golden model, halt at first divergence, align variables across languages via CDFG + Hungarian matching, deterministic BackTrace to a **minimal suspicious region**, then LLM patch. GPT-4o repair 57→86% on CVDP-cid16. | {gen testbench, co-sim, CDFG variable-map, BackTrace localize, patch, re-sim} | **Fixed / deterministic** algorithms throughout; LLM only scores similarity + writes patches | first output divergence + CDFG dependency trace | **Yes**, github.com/YihanWn/VeriPilot | The **BackTrace → minimal suspicious region → structured 4-part repair prompt** (frontier signals, stop boundary, suspect code, aligned golden snippet). Requires a golden reference model. |
| **VeriDebug** — (2504.19099) | Single fine-tuned LLM that unifies *bug detection + localization + type classification + correction* in one parameter space via contrastive retrieval embedding. 64.7% Acc@1 fixing vs 11.3% prior open SOTA. | {embed → retrieve buggy region, classify bug type, generate fix} | **Learned** (the model is trained), but it is one monolithic model, not a *selector over strategies* | contrastive similarity in embedding space | Models on HF (LLM-EDA collection) | The **bug-type taxonomy** and the idea of predicting *(location, type)* jointly as features for a policy |
| **"Location is Key" (LiK)** — Bu et al. (2409.15186) | Fine-tuned DeepSeek-Coder-V2-Lite (LoRA + SFT + SimPO) that, from **spec + buggy snippet only** (no testbench, no EDA tools), emits the buggy line's content. 93.3% loc pass@1; feeding its location lifts GPT-3.5 repair pass@1 **40.4 → 58.9%**. | localization only (not a loop) | **Learned** localizer; downstream repair is a separate fixed call | spec ↔ code mismatch, learned | Promised "later", **not yet public** as of paper | The **+18.5 pp repair uplift from good localization** is the single strongest argument for a localization rung. Reproduce the bug-injection recipe (5 patterns over RTLLM) for training data. |
| **"Understanding & Mitigating Errors of LLM-Generated RTL Code"** — Zhang et al., TCAD (2508.05266) | Root-causes RTL errors: mostly *missing RTL/circuit knowledge*, ambiguous specs, multimodal misreads — **not reasoning limits**. Proposes RAG knowledge-injection + spec rule-checking + multimodal meta-formatting + a classic sim/localize/correct loop. | {RAG-inject knowledge, spec-clarify, reformat inputs, iterative debug} | **Fixed** pipeline | error class → matching mitigation | Not clearly public | The **error-cause taxonomy** as the justification for *why different rungs are needed* (different causes ⇒ different fixes) |
| **"How LLMs Fail and Generalize in RTL Coding"** — (2606.19347) | Failure taxonomy: **L1 syntactic → L2 semantic → L3S solvable-functional → L3U unsolvable-functional**, a solvability hierarchy. L3S is recoverable by best-of-N; L3U (4–17%, irreducible) needs a better model. | analysis paper | n/a | n/a | Taxonomy only | **This is a ready-made rung ladder.** L1→RTLFixer/handbook; L2→knowledge-inject; L3S→resample/localize+repair; L3U→escalate model or abstain. Also gives an *abstain* justification for the stop policy. |
| **HDLFORGE** — Abdollahi et al. (2603.04646) | Two-stage Verilog pipeline: cheap coder (Qwen2.5-Coder-7B) by default, **escalate to Claude 3.5 Sonnet only when a calibrated score says so**. Score = L2-regularized **logistic regression** over 5 cheap signals: compile, lint, smoke-test pass rate, **failure-location stability**, remaining budget. Escalates ≤15% of tasks. | {stage-A generate/repair, **escalate to stage-B**, formal-agent micro-tests from BMC traces} | **Learned** (logistic regression) escalation score, **fixed threshold τ** | 5-signal calibrated score | **Not stated** (no repo mentioned) | **This is the closest prior work to my contribution — see §3 (Answer A).** Reuse: the 5-signal feature set (esp. *failure-location stability* — directly related to my cycling result); the "portable controller wraps any pipeline" framing. |
| **Open-Source LLM-Driven Formal Verification for RTL Repair** — Tran (2607.28877) | Couples an LLM with Yosys + SymbiYosys + Z3; repairs RTL by **counterexample-guided iteration** until k-induction proves it or budget runs out. Correctness is a proof, not a simulation pass. | {gen properties, formal-verify, feed SMT counterexample trace to LLM, patch, re-verify} | **Fixed** CEGIS-style loop | SMT counterexample waveform | Open-source toolchain; repo unclear | The **counterexample-as-repair-signal** rung; an all-open formal backend for a stronger verifier gate (RQ2) |
| **MechMem-RTL** — Cheng et al. (2607.17053) | Repairs sequential-logic bugs by reusing **verifier-confirmed repair *mechanisms*** (trigger evidence → diagnosed mechanism → local action → preservation constraints → verification summary), *not* text-similarity RAG. Explicit claim: NL memory "poorly reflects cycle-level hardware execution semantics." | {match by mechanism, apply stored repair action under constraints} | **Fixed** retrieval by structured mechanism key | cycle-level trigger evidence, not text | Repo unclear | **Pre-empts part of my null-memory finding — see §7.2.** Reuse: the *structured mechanism record* schema as a better memory rung than Reflexion-style verbal memory. |
| **R3A** — (2511.20090) | Multi-agent fault localization + **stochastic Tree-of-Thoughts** patch generation. 90.6% of RTL-Repair-dataset bugs within budget; 86.7% pass@5. | {multi-agent localize, ToT-sample patches, verify} | **Fixed** ToT search | testbench pass | Repo unclear | ToT patch-sampling as a high-budget rung |
| **RTL-Repair** — Laeufer et al., ASPLOS'24 (10.1145/3620666.3651346) | *Non-LLM* baseline: SMT-based one-step localization + minimal-edit repair with adaptive windowing. Seconds, not minutes; 9/12 real bugs. | symbolic synthesis | **Fixed** (search space defined by templates) | testbench + SMT | **Yes** (artifact) | A **fast symbolic rung** for template-shaped bugs; also the standard *non-LLM* comparison point |
| **BugGen** (2506.10501), **Fixbench-RTL**, **HWE-Bench** (2604.14709), **Wit-HW** (2508.14414) | Bug-synthesis pipelines and RTL-debug benchmarks (realistic injected bugs, real-world hardware repair tasks, witness-test localization). | n/a (benchmarks/data) | n/a | n/a | Mostly yes | **Evaluation targets** and **training-data generators** for the value model |

**Takeaways for area 1.**
- Every LLM RTL *repair loop* published so far uses a **fixed pipeline or a frozen-LLM ReAct/ToT
  policy**. The only *learned* controller in the RTL space is **HDLFORGE's logistic-regression
  escalation score**, and it escalates **models**, not **strategies**, and does **not** meter tokens.
- Localization is universally identified as the bottleneck (LiK, VeriPilot, VeriDebug, VerilogCoder,
  BluesFL). LiK quantifies the payoff: **+18.5 pp** downstream repair from good localization alone.
- The **L1/L2/L3S/L3U** taxonomy (2606.19347) and the two-class split in my own trajectories
  (functional mismatch 55 / compile error 49 at trial 1) independently motivate a **rung ladder**.

### 1.2 Waveform / VCD / simulation-trace debugging with LLMs

| Work (arXiv) | What it does | How it avoids dumping whole VCDs | Fixed/Learned | Code |
|---|---|---|---|---|
| **VerilogCoder** (2408.08927) | AST-based waveform tracer: from a failing signal, walk the AST/dataflow backward to the offending expression. | Never serializes the VCD; returns a *path* of expressions + values at the mismatch time. | Fixed | NVlabs/VerilogCoder |
| **VeriPilot** (2606.23759) | CDFG "state frontier" + guarded BackTrace to a minimal suspect region (~60% code reduction), plus only the *aligned* golden-model snippet. | Sends 4 structured artifacts (frontier signals, stop boundary, suspect code, golden snippet), not raw traces. | Fixed / deterministic | YihanWn/VeriPilot |
| **BluesFL / "Debug Like a Human"** (2605.17290) | Processor-scale FL: **block-level instruction-oriented slicing** — chain instruction-covered blocks with time annotations so the LLM reads only signal values along one instruction's path. +242.9% Top-1 over baselines on a RISC-V core. | Slices the waveform by *instruction execution path*; LLM sees per-block signal values, not the full dump. | Fixed slicing + LLM reasoning | Unclear |
| **FVDebug** (2510.15906) | Root-cause analysis of *formal* verification failures; builds a **causal graph** where nodes = signal events, edges = immediate causal dependencies. | Causal graph over events, then LLM reasons over the graph. | Fixed | Unclear |
| **WaveformQA** (2607.20638) | Benchmark for LLM temporal reasoning on digital waveforms; converts VCD to **text time-series + screenshots**. Finding: **one-shot-with-waveform beats zero-shot on only 8/21 models** — most LLMs can't read waveforms yet. | Studies representations (event list vs screenshot); notes token cost per transition. | n/a (benchmark) | Likely |
| **TraceWeave** (GitHub) | MCP server: parse sim logs + FSDB/VCD, do root-cause analysis, detect off-by-one-cycle / wrong-edge bugs by testing small shifts. | Log parsing + targeted waveform queries via tool calls. | Fixed heuristics | Yes (GitHub) |
| Time-aware **SBFL for HDL** / **Canal** (ACM TACO 10.1145/3678009) | Spectrum-based FL adapted to HDL with *time-aware* spectra + program slicing + data purification to handle parallelism and error propagation. | Coverage matrix + slicing, not raw traces. | Fixed statistical | Some artifacts |

**Takeaways for area 2.**
- The consensus recipe for "don't dump the whole VCD" is: **(1) find the first divergence time by
  co-simulating against a reference; (2) backward-slice from the diverging signal along the AST/CDFG;
  (3) hand the LLM a short path of (signal, value, time) tuples + the corresponding reference code.**
  VerilogCoder and VeriPilot are the reference implementations; both are open (VerilogCoder fully).
- WaveformQA is a direct warning for my setup: **a 7B model may not benefit from waveform context at
  all.** Any waveform rung should be validated as *self-checking* (does it actually improve repair?)
  before being trusted, exactly as I made rung 1 self-checking.
- My testbench setup gives **one failing trace vs a reference**, not a coverage matrix over many
  tests — so classic SBFL doesn't port directly (see §2.8). Waveform-divergence tracing is the right
  analogue.

### 1.3 Agentic self-repair in software

| Work (arXiv) | What it does | Action space | Fixed/Learned | Decision signal | Code |
|---|---|---|---|---|---|
| **Reflexion** — Shinn et al., NeurIPS'23 (2303.11366) | Agent verbally reflects on failure, stores reflections in an **episodic memory buffer**, retries with memory in context. 91% HumanEval pass@1. | {act, reflect, store reflection, retry} | **Fixed** loop; memory is verbal, not learned | binary/again feedback + self-reflection | Yes, noahshinn/reflexion |
| **Self-Debugging** — Chen et al. (2304.05128) | "Rubber-duck": model explains its own code line-by-line + reads execution results, no human feedback, to find its bug. | {explain code, inspect execution, revise} | **Fixed** | execution output + self-explanation | Partial |
| **Self-Refine** — Madaan et al. (2303.17651) | Same model generates → critiques → refines, looped; no training. ~20% preference gain across 7 tasks. | {generate, self-feedback, refine} | **Fixed** | self-generated critique | selfrefine.info |
| **AlphaCodium** — Ridnik et al. (2401.08500) | Test-based multi-stage flow for competitive programming: reflect on problem → **generate more tests** → code → run public+AI tests → iteratively fix. GPT-4 pass@5 19→44% on CodeContests. | {reason, gen extra tests, code, run tests, fix on failure} | **Fixed** flow ("flow engineering") | public + generated test results | Yes, Codium-ai/AlphaCodium |
| **SWE-agent** — Yang et al., NeurIPS'24 (2405.15793) | Custom **agent-computer interface** (scoped file view, lint-on-edit, targeted search commands) lets an LM navigate a repo and fix issues. Showed the *interface*, not the model, drives success. | {open/scroll file, edit (with lint feedback), search, run tests, submit} | **Fixed** ACI; frozen-LLM policy | tool observations | Yes |
| **LATS** — Zhou et al., ICML'24 (2310.04406) | MCTS over agent trajectories with an **LM value function + self-reflection** at nodes; 92.7% HumanEval pass@1 (GPT-4). | {expand action, evaluate node (LM value), simulate, backprop, reflect} | **Learned-ish**: LM-as-value-function, but the LM is *prompted*, not trained | LM value estimate + env reward | Yes, lapisrocks/LanguageAgentTreeSearch |
| **RepairAgent** — Bouzenia et al., ICSE'25 (2403.17134) | Autonomous APR agent: **FSM-guided** free interleaving of {read code, search codebase, gather repair ingredients, propose fix, run tests}. Fixes 164 Defects4J bugs (39 new). | ~14 tools across understand/ingredient/fix/validate | **Fixed** FSM + frozen-LLM tool choice | gathered info + test feedback | Yes |
| **Abstain and Validate** (2510.03217) | Dual-LLM policy for agentic program repair: one LLM **abstains** on out-of-scope bugs, another **validates** patches; a fine-tuned LLM picks the best patch per bug from the trajectory. | {abstain, repair, validate, select patch} | **Partly learned** (fine-tuned patch selector) | trajectory features | Unclear |
| **"Why Retrying Fails: Context Contamination"** — Yang (2605.08563) | Formalizes why naive retry degrades: the failed attempt stays in context and **raises per-step error rate ~7×** (measured ε₁/ε₀ = 7.1 on SWE-bench). **Theorem: clean-restart strictly dominates.** Same budget → +21% tasks solved by clearing context. | analysis + CCRM model | n/a | n/a | n/a |
| **"To Run or Not to Run"** — Lin et al., ISSTA'26 (2606.26978) | Empirical cost-effectiveness of code execution in LLM repair over 7,745 SWE-bench traces + 3,000 attempts. Execution is universal (avg **8.8 test runs/task**); studies when the runs pay for themselves. | {execute tests or not, how often} | analysis | n/a | Likely |
| **EET** — Guo et al. (2601.05777) | **Experience-driven early termination** for SE agents: mine structured experience from past runs, use it to stop unproductive patch-gen/selection iterations early. Cuts cost, preserves solve rate on SWE-bench Verified. | {continue, terminate} | **Learned-from-experience** stop policy | trajectory + retrieved experience | Unclear |
| **VRR-Stop — "Verify, Repair, Repeat, or Stop?"** (2607.17641) | Robust stopping for **noisy** verify-repair loops: belief-filter plan validity from repeated verifier votes, stop on a **marginal-gain** test (commit if belief ≥ α/(α+β)). Guards against a noisy repairer damaging already-correct code. | {verify (M votes), repair, commit/stop} | **Fixed** statistical test (calibrated 4-param noise model) | verifier vote counts + ~300 labeled transitions | anonymous 4open.science |
| Context compaction: **CompactionRL** (2607.05378), **Parallel Context Compaction** (2605.23296), **Beyond Compaction / structured eviction** (2606.11213), **Context-Folding** (2510.11967) | Keep long agent loops within the window by summarizing/evicting/folding history; RL-train the summarizer; structured records beat prose summaries. | {summarize, evict, fold sub-trajectory} | mixed (one is RL-trained) | salience heuristics / learned | Some |

**Takeaways for area 3.**
- The software field has **explicitly identified my two biggest failure modes** and published fixes:
  context contamination → **clean restart** ("Why Retrying Fails"); unproductive iteration →
  **early termination** (EET, VRR-Stop). My "escalate = discard poisoned context and regenerate
  fresh" arm *is* clean-restart; I should cite these rather than present it as new.
- **No software repair agent uses a trained value model to pick among distinct repair *strategies*.**
  RepairAgent and SWE-agent use a *frozen* LLM to pick *tools*; LATS uses a *prompted* LM value
  function over a *homogeneous* action space; EET/VRR-Stop learn/calibrate only the *stop* bit.
- Execution feedback is standard and cheap in software (8.8 runs/task) — the RTL analogue (iverilog
  + testbench) is even cheaper, which strengthens the case for an execution-heavy loop.

### 1.4 Stopping / budget / resource-allocation policies for LLM agents

| Work (arXiv) | What it does | Learned? | Decision signal | Cost-aware? | Code |
|---|---|---|---|---|---|
| **CaRT** — (2510.08517) | Fine-tune an LLM to *know when it knows enough*, using **counterfactual trajectory pairs** (stop-appropriate vs minimally-modified stop-inappropriate) + verbal rationale. Beats confidence-module SFT on medical Dx and AIME. | **Learned** (SFT on counterfactuals) | learned verbal termination rationale | implicitly (overthinking) | Unclear |
| **A Stackelberg Framework for Resource-Aware LLM Agents** — Wang (2606.23026) | Resource governance as a contextual **Stackelberg game**: a controller commits to a quality target + cost incentive, an executor picks resource actions (context, verbosity, tool access). Learn follower model → optimize leader → repair with real-API calibration. **−17.4% token cost** (p=0.022), quality flat. | **Learned** leader policy | quality target + cost incentive | **Yes, explicitly** (token cost is the objective) | Unclear |
| **"To Run or Not to Run"** (2606.26978) | (see §1.3) cost-effectiveness of execution in repair. | analysis | n/a | **Yes** | Likely |
| **Scaling LLM Test-Time Compute Optimally** — Snell et al. (2408.03314) | "Compute-optimal" scaling: pick the TTC strategy (beam vs best-of-N vs revisions) **per prompt by predicted difficulty**. 2–4× compute efficiency; beam better on hard/low-budget, best-of-N better on easy/high-budget. | **Learned** difficulty predictor drives a fixed decision table | predicted difficulty + budget | **Yes** | Partial |
| **Strategic Scaling of TTC: A Bandit Approach** (2506.12721) | Estimate query difficulty *on the fly* and allocate samples to maximize solved-fraction under a fixed budget. | **Learned** (bandit) | online difficulty estimate | **Yes** | Unclear |
| **Adaptive-Solver** — Zhou et al. (2310.01446) | Dynamically adapts **model / #attempts / prompt method / decomposition granularity** to problem difficulty. Model-adaptation: big gains but 20–30× cost; prompt-adaptation: small gains, 1–2× cost. | **Heuristic** (difficulty probed via self-consistency agreement) | answer-consistency across samples | **Yes** (cost/perf trade-off is the point) | Yes |
| **BAGEN: Are LLM Agents Budget-Aware?** (2606.00198) | Benchmark: agents are **over-optimistic**, keep spending on doomed tasks; proposes **Progressive Interval Estimation** (predict upper/lower budget-to-completion bounds, alert early). | benchmark + method | budget-to-go interval | **Yes** | ragen-ai/bagen |
| **Agentic Abstention** (2606.28733) | Do agents know when to stop instead of act? They **abstain too late or never**; training early-stop saves **28–64% tokens on failed trajectories**. | benchmark + SFT/RL | learned stop/alert | **Yes** | Unclear |
| **Budget-Aware LLM Agents: Evaluation, Failure Modes, Trainable Cost Control** (ResearchGate 2026) | Trainable cost-control head over agent actions; catalogs budget-blind failure modes. | **Learned** | budget state | **Yes** | Unclear |
| **xRouter** (2510.08439) | RL-trained cost-aware **orchestration**: answer directly or delegate to an external model; balance performance vs budget. | **Learned (RL)** | query + budget | **Yes** | Unclear |
| **RouteLLM** — Ong et al. (2406.18665) | Learn a router (from preference data) to send each query to a **strong or weak** model; >2× cost reduction at fixed quality. | **Learned** router | query complexity | **Yes** | Yes, lm-sys/RouteLLM |

**Takeaways for area 4.**
- **Cost-aware allocation is now a mainstream research axis** for *general* LLM agents (Stackelberg,
  xRouter, RouteLLM, Snell, the bandit paper, BAGEN, Agentic Abstention, Adaptive-Solver). Metrics
  like *tokens per solved instance* and *cost per resolved issue* (SWE-Effi, "To Run or Not to Run")
  are established in **software**.
- **It is not yet standard in RTL repair** (see §5, Answer C): RTLFixer, MEIC, VeriPilot, VerilogCoder,
  AutoVeriFix, R3A all report pass@k / repair-success only. HDLFORGE reports **latency**, not tokens.
  So *"tokens per solved Verilog problem"* as a headline metric is a genuine (if modest) framing gap
  I can occupy.
- CaRT and the Stackelberg framework are the two closest "learned stopping/allocation" works; both
  are recent (Oct 2025 / Jun 2026) and neither touches code repair or a heterogeneous repair-action
  space.

### 1.5 Process reward / value models for agents

| Work (arXiv) | What it does | Action space it scores | Learned? | Code |
|---|---|---|---|---|
| **Let's Verify Step by Step** — Lightman et al. (2305.20050) | Process supervision (label every reasoning step) beats outcome supervision for training a reward model on MATH; releases **PRM800K** (~800k human step labels). | reasoning steps (homogeneous) | **Learned PRM** | Yes, openai/prm800k |
| **Rewarding Progress** — Setlur et al. (2410.08146) | Automates process verifiers by scoring a step by how much it **advances the probability of a correct final answer** (progress), no human labels. | reasoning steps | **Learned** | Partial |
| **AgentPRM / "Process Reward Models for LLM Agents"** — Choudhury (2502.10325; ACM Web Conf'26 2511.08325) | Lightweight actor-critic: **Monte-Carlo rollouts → process-reward targets → policy improvement**. Also **InversePRM** (process rewards from demos, no outcome labels). 3B + AgentPRM > GPT-4o on ALFWorld; 8× more compute-efficient. | environment actions (navigation etc., **fixed action set**) | **Learned PRM** (MC rollouts) | Unclear |
| **MASPRM** (2510.24803) | Process reward model for **multi-agent systems**: per-agent, per-step value to guide inference-time search. | agent/step choices | **Learned** | Unclear |
| **Reward models for code selection**: **CodeRM** (8B scalar code RM), **CodeScaler** (2602.17684), **RM-RF** (run-free unit-test RM, 2601.13097), **DOCE** (2408.13745), **The Cream Rises / VCD-RNK** (2509.20215, Verilog), **VRank** (2502.00028, Verilog self-consistency) | Learned or execution-free scorers that rank code candidates without running all tests; VCD-RNK and VRank are Verilog-specific. | code candidates (homogeneous) | **Learned** (VRank: consistency-based) | VCD-RNK/VRank partial |
| **Trace2Skill** — Du & Pinckney, NVIDIA (2605.21810) | **Verifier-guided** test-time scaling for CVDP agents: mine success+failure traces → dense diagnostics + "oracle lessons" → oracle-mutator-selector loop produces task-specific NL skills for later search/edit/validate/recovery. 0/8 → 6/8 on hard CVDP tasks. | skill/prompt evolution over a fixed agent | **Learned-ish** (evolutionary, verifier-scored) | NVIDIA, unclear |

**Takeaways for area 5.**
- The PRM/value-model machinery I need (MC-rollout targets à la AgentPRM; progress-based rewards à la
  Setlur; counterfactual pairs à la CaRT) is **well-developed and directly borrowable**.
- **But every learned value model for agents scores a *homogeneous* action space** — reasoning steps,
  navigation moves, code candidates from one generator. **None scores a choice among structurally
  distinct repair strategies.** That is the specific gap (§3, Answer A).
- Trace2Skill is the closest "verifier-guided, learned-ish, RTL" work, but it evolves *prompts/skills*
  for a fixed agent, not a *selector over repair techniques*, and not a *stopping* policy.

### 1.6 Benchmarks

| Benchmark (arXiv) | Format | Size / difficulty | Agentic tasks? | Debug/repair tasks? | Notes for me |
|---|---|---|---|---|---|
| **VerilogEval** — Liu et al. (2309.07544); **Revisiting VerilogEval** (2408.11053); **v2** | spec→RTL, `TopModule` + testbench | 156 (human) / larger (machine) | v2 adds spec-to-RTL + a **debug** variant | v2: yes | **My current bench.** v2's debug split is a natural repair target; "Revisiting" tracks the moving SOTA. |
| **RTLLM** — Lu et al. (2308.05345) | NL→design RTL, synth + sim | ~30 designs, larger scale than VerilogEval units | no | no | Standard **distribution-shift** target (bigger designs) for RQ2 |
| **CVDP** — Pinckney et al., NVIDIA (2506.14074) | **13 task categories** incl. RTL gen, **bug-fixing**, verification, spec-align, Q&A; **agentic + non-agentic** formats | 783 problems, engineer-authored | **Yes** | **Yes (bug-fixing category)** | The realistic bench. **SOTA ≤34% pass@1** (Claude 3.7). Baseline CVDP agent 9/24 on the open agentic subset; Claude Code / Codex 12/24. Code: NVlabs/cvdp_benchmark; data: HF nvidia/cvdp-benchmark-dataset. |
| **"Exploring the Agentic Frontier of Verilog"** (2603.19347) | Open-source **agent harnesses** for CVDP; systematic study | — | Yes | Yes | **Reusable model-agnostic agent harness** — a ready baseline scaffold. Finding: naive agent wrappers can *hurt*; structured harnesses match/beat non-agentic. |
| **Fixbench-RTL**, **HWE-Bench** (2604.14709), **RTL-Repair dataset**, **Wit-HW** (2508.14414), **FIXME** (2507.04276) | RTL debugging / real-world HW bug repair / verification benchmarking | varied | some | **Yes** | Additional repair evaluation + realistic bug distributions |
| **WaveformQA** (2607.20638) | waveform temporal-reasoning QA | — | no | localization-adjacent | Diagnostic for whether my model can read traces at all |

**Takeaways for area 6.**
- Use **VerilogEval v2 (+ its debug split)** and **RTLLM** for the controlled study; **CVDP
  bug-fixing (agentic subset)** for the realism/OOD claim and for a credible external baseline
  (Claude Code / Codex numbers exist).
- The **"Agentic Frontier" open harnesses** and **CVDP baseline agent** save me building a scaffold
  and give a defensible "we compared against the community baseline" line.

---

## 2. Software-agentic deep-dive (supervisor's emphasis)

Supervisor's thesis: software repair agents are more mature; mine them for mechanisms to port. My
counter-evidence, kept front of mind throughout: **transfer is not automatic** — Reflexion's
episodic memory (standard in software) was **statistically null in my RTL experiment (16–14,
p=0.86)** and produced the **highest cycling rate** of the three arms.

For each technique: **(1) transferable mechanism** (language-independent), **(2) RTL analogue**,
**(3) integration difficulty** in my existing loop, **(4) open-source code**.

### 2.1 Reflexion (episodic reflection memory) — 2303.11366

1. **Mechanism.** After a failed trial, write a natural-language post-mortem; accumulate post-mortems
   in a buffer; prepend the buffer on retry so the agent "remembers" what it already tried.
2. **RTL analogue.** Buffer of "attempt k failed because X; I changed Y" notes across repair rounds.
3. **Difficulty.** Trivial — I already built and tested it (this is the `memory` arm).
4. **Code.** Yes (noahshinn/reflexion).
5. **Transfer verdict — NEGATIVE, with a published explanation.** My A/B says it doesn't help RTL
   and *worsens* cycling. **MechMem-RTL (2607.17053)** independently argues *why*: NL memory "poorly
   reflects cycle-level hardware execution semantics", so text-keyed recall misguides the model.
   HumanEval (where Reflexion shines) has rich NL-describable bug semantics ("off-by-one in the
   loop"); a Verilog timing bug ("`walk_left_reg` updates on the wrong edge relative to
   `bump_right`") does not compress to useful prose for a 7B model. **Port only the *structured*
   version** (MechMem-style mechanism records: trigger evidence → mechanism → local action →
   preservation constraints), not verbal reflection.

### 2.2 Self-Debugging / rubber-duck — 2304.05128

1. **Mechanism.** Model explains its own code line-by-line and inspects execution output; the act of
   explanation surfaces the bug without external feedback.
2. **RTL analogue.** "Explain what each `always` block does, then compare to the spec clause it
   implements"; inspect the mismatch vector.
3. **Difficulty.** Low (a prompt template) — it *is* roughly what my reflection call does.
4. **Code.** Partial.
5. **Transfer verdict — WEAK for a 7B model.** Rubber-duck relies on the model's ability to
   *mentally simulate* the language. My evidence it can't: **0/143 line-number citations**, and the
   `Prob030` case where it "fixed" a *valid* line (`out = out + 1;`) at confidence 0.95–1.0 while
   ignoring the actual malformed declaration on line 8. Mental simulation of Verilog *timing* is
   much harder than Python control flow. Only worth keeping if paired with a *real* execution/trace
   signal (see 2.4, 2.8).

### 2.3 Self-Refine — 2303.17651

1. **Mechanism.** generate → self-critique → refine, no external signal, looped.
2. **RTL analogue.** critique the RTL against the spec, revise.
3. **Difficulty.** Low.
4. **Code.** Yes.
5. **Transfer verdict — WEAK alone.** Intrinsic self-correction without a verifier is known to
   plateau or degrade (Kamoi et al. survey; Self-Verification Dilemma 2602.03485). My loop already
   has a real verifier (iverilog) — use *that*, not self-critique, as the signal. Self-Refine's value
   here is only as the "no-tool" ablation.

### 2.4 AlphaCodium — 2401.08500

1. **Mechanism.** *Flow engineering*: (a) reason about the spec in structured form; (b) **generate
   additional tests** before coding; (c) iterate fixes against public + generated tests; (d) keep
   the run bounded and structured rather than free-form.
2. **RTL analogue.** (a) parse the spec into an I/O + timing table (I already parse the interface);
   (b) **generate extra stimulus vectors / a small Python golden model** to get signal beyond the
   single official testbench; (c) iterate against that richer signal.
3. **Difficulty.** Medium. Test/stimulus generation for Verilog is the real work, but **AutoVeriFix
   (2509.08416)** and **VeriPilot** show the "LLM writes a Python reference model, diff against RTL"
   pattern works and lifts pass@10 to 85–90%.
4. **Code.** Yes (Codium-ai/AlphaCodium); AutoVeriFix code unclear.
5. **Transfer verdict — POSITIVE.** This directly attacks my **functional-mismatch class (55
   problems)**: the official testbench tells you *pass/fail* but a Python golden model + extra
   stimuli tells you *where and when* the outputs diverge. Strong candidate rung.

### 2.5 SWE-agent / agent-computer interface — 2405.15793

1. **Mechanism.** The *interface* (bounded views, lint-on-edit, targeted commands) matters more than
   the model. Give the agent feedback at the moment of action.
2. **RTL analogue.** Lint/compile the candidate *at edit time*; show only the relevant module
   region; a `simulate(signal)` command that returns one signal's trace, not the VCD.
3. **Difficulty.** Medium — it's engineering, not research, and partly overlaps VerilogCoder's tools.
4. **Code.** Yes (SWE-agent; VerilogCoder for the RTL tools).
5. **Transfer verdict — POSITIVE but orthogonal.** This improves *every* rung rather than being a
   rung. Worth doing (lint-on-edit is cheap) but not the core contribution.

### 2.6 LATS / tree search over repairs — 2310.04406

1. **Mechanism.** MCTS over trajectories with an LM value function + node-level reflection; explore
   several repair branches, back up value, commit the best.
2. **RTL analogue.** Branch on candidate patches, score each partially (compile? smoke tests?),
   expand the promising branch. R3A's stochastic ToT is the RTL instance.
3. **Difficulty.** High. MCTS needs many rollouts; my budget is **5 evaluated candidates/problem**.
4. **Code.** Yes (LATS; R3A unclear).
5. **Transfer verdict — LOW PRIORITY.** Wrong regime for my compute budget. If the value model works,
   a *shallow* best-first expansion (not full MCTS) is the realistic version — and that shallow
   version is basically "the value model picks the next rung", i.e. my contribution.

### 2.7 Execution-guided reranking & self-consistency for code — CodeT (2207.10397), MBR-exec, AlphaCode, DOCE (2408.13745), Semantic Voting (2605.08680), VRank (2502.00028)

1. **Mechanism.** Sample N candidates; execute them on shared/generated inputs; **cluster by
   execution behaviour**; pick from the largest agreeing cluster (optionally weighted by a learned
   RM). Robust because functionally-equivalent programs that look different still cluster.
2. **RTL analogue.** Sample N modules; run each on the testbench (and on extra generated stimuli);
   cluster by output-vector signature; pick the majority cluster. **VRank and VCD-RNK already do
   this for Verilog.**
3. **Difficulty.** Low–medium. I already sample; I just need to cluster by testbench output vectors
   instead of taking first-pass.
4. **Code.** CodeT yes; VRank/VCD-RNK partial.
5. **Transfer verdict — POSITIVE.** Cheap, well-validated, Verilog-proven. A natural "sampling" rung
   and a natural *tiebreak* for the stop decision (stop when the majority cluster is stable).

### 2.8 Spectrum-based fault localization + LLMs — LLMAO (2310.01726), CNFL, Canal/time-aware HDL SBFL (10.1145/3678009)

1. **Mechanism.** Build a coverage matrix (which statements run under which passing/failing tests),
   compute per-statement suspiciousness (Ochiai/Jaccard), feed the ranked list to the LLM (or fuse
   with an LLM "code naturalness" prior).
2. **RTL analogue.** **This is where transfer breaks.** Classic SBFL needs *many* tests to
   populate the coverage matrix; VerilogEval ships **one** testbench per problem. The genuine RTL
   analogue is **waveform-divergence tracing**: co-sim vs a reference, first divergence time,
   backward slice — i.e. VerilogCoder/VeriPilot/BluesFL, not Ochiai. Time-aware HDL SBFL exists but
   assumes a real test suite + coverage instrumentation I don't have.
3. **Difficulty.** SBFL proper: high (need coverage infra + multiple tests). Waveform-divergence
   analogue: medium (VerilogCoder's tracer is open).
4. **Code.** LLMAO yes; VerilogCoder yes.
5. **Transfer verdict — MECHANISM YES, IMPLEMENTATION MUST CHANGE.** "Give the model a ranked
   suspicion list" transfers; "compute it from a spectrum" does not. Use dataflow slicing from the
   diverging signal.

### 2.9 Context compaction / summarization for long loops — 2607.05378, 2605.23296, 2606.11213, 2510.11967

1. **Mechanism.** Keep the loop within the window by summarizing/evicting/folding old history;
   *structured* records beat prose summaries.
2. **RTL analogue.** After each failed round, replace the raw (RTL, verifier-dump, reflection) triple
   with a compact structured record (bug hypothesis tried, edit made, outcome).
3. **Difficulty.** Low.
4. **Code.** Some.
5. **Transfer verdict — POSITIVE and it doubles as the cycling fix.** "Beyond Compaction"'s point —
   prose collapses causal structure — is exactly my `Prob030` failure. A structured per-round record
   (a) bounds context and (b) makes "have I tried this fix already?" checkable. Converges with the
   MechMem-RTL recommendation (2.1).

### 2.10 "Why Retrying Fails" / context contamination — 2605.08563

1. **Mechanism.** Failed attempts left in context raise the error rate ~7×; **clean restart strictly
   dominates**; there's an optimal pipeline depth T* before you should restart.
2. **RTL analogue.** My "escalate" arm's "discard poisoned context, regenerate fresh" *is* clean
   restart. The T* formula gives a principled max-rounds-before-reset.
3. **Difficulty.** Trivial (it's a `context.clear()`).
4. **Code.** n/a (theory).
5. **Transfer verdict — POSITIVE; also a partial pre-emption (§7.1).** Cite it as the theoretical
   backing for the reset rung and for a non-trivial stop/reset threshold.

### 2.11 Ranked shortlist — software techniques to port to RTL first

Ranked by (expected accuracy/compute benefit) × (ease of integration), with a note on whether my
*existing trajectory data* predicts a payoff.

| # | Technique | Port as | Why first | My data says | Effort | Code |
|---|---|---|---|---|---|---|
| **1** | **Explicit fault localization rung** (LiK-style learned localizer *or* VerilogCoder-style dataflow slice from the diverging signal) | a rung: "produce a ranked suspect-line list, then repair conditioned on it" | LiK: localization alone lifts repair pass@1 **+18.5 pp**. Localization is the universal RTL bottleneck. | **Directly: 0/143 line citations; the `Prob030` wrong-line fix.** This is my single clearest deficiency. | Medium (slicer) / Medium-High (train a localizer) | VerilogCoder ✓; LiK model not yet released, but its bug-injection recipe is reproducible |
| **2** | **Clean restart on stall** ("Why Retrying Fails") + **structured per-round record** (context compaction / MechMem) | replace raw history with a compact structured record; hard-reset context when the stop/escalate signal fires | Attacks the **~81% cycling rate** at its root cause (context rot). Theoretically backed (clean-restart dominance). Nearly free. | **Directly: 80.8% normalised cycle rate; cause identified as "repair prompt sees only the latest reflection".** | Low | n/a (theory) + compaction repos |
| **3** | **Execution-guided clustering / self-consistency** (CodeT / VRank / VCD-RNK) | the "sampling" rung *and* a stop tiebreak: sample N, cluster by testbench-output signature, commit the stable majority | Cheap, Verilog-proven, no new infra. Turns my existing sampling into a signal. | Indirectly: helps the **functional-mismatch class (55)**; my sampling baseline already exists to build on. | Low-Medium | CodeT ✓; VRank/VCD-RNK partial |
| **4** | **Test/stimulus amplification before repair** (AlphaCodium "generate more tests" / AutoVeriFix Python golden model) | a rung: synthesize a Python reference + extra stimuli, diff to localize *when/where* outputs diverge | Converts pass/fail into a positional signal; feeds rung #1. AutoVeriFix reports pass@10 ~85–90%. | Indirectly: **functional-mismatch class (55)**; my loop currently has only the single official testbench. | Medium | AlphaCodium ✓; AutoVeriFix unclear |
| **5** | **Lint/compile-on-edit ACI** (SWE-agent) + **counterexample-guided repair** (formal, 2607.28877) as the top rung | edit-time lint feedback for all rungs; a formal CEX rung for the hardest functional bugs | Improves every rung; the formal rung is a strong OOD-robust verifier for RQ2. | Indirectly: **compile-error class (49)** benefits from edit-time lint. | Medium (ACI) / High (formal) | SWE-agent ✓; Yosys/SymbiYosys ✓ |

**Do not port:** verbal Reflexion memory (null + harmful here), intrinsic Self-Refine as a
standalone signal (plateaus without a verifier), full MCTS/LATS (wrong compute regime).

---

## 3. Answer A — Has anyone built a *learned* policy that selects among *multiple distinct* repair strategies in an LLM code-repair loop?

**Short answer: not in the specific form I propose. The nearest miss is HDLFORGE.**

**What exists:**

- **HDLFORGE (2603.04646)** — *learned* (L2-regularized logistic regression) escalation controller,
  in an RTL loop, using cheap diagnostics (compile, lint, smoke-test pass rate, **failure-location
  stability**, remaining budget). But: (i) it escalates **between models** (7B → Claude 3.5), not
  between **repair techniques**; (ii) the "policy" is a 5-feature linear classifier with a **fixed
  threshold**, not a value model trained on trajectories; (iii) it optimizes **accuracy–latency**,
  and **does not meter tokens/cost**; (iv) no verifier gate / distribution-shift study.
- **Adaptive-Solver (2310.01446)** — selects among *genuinely distinct* strategies (switch model,
  change #attempts, change prompting method, change decomposition). But: (i) the selector is a
  **heuristic** (difficulty probed by self-consistency agreement), not learned; (ii) it targets
  **math/QA reasoning**, not code repair; (iii) not RTL.
- **AgentPRM (2502.10325 / 2511.08325)** — a genuinely *learned* process value model (MC-rollout
  targets, actor-critic) for agents. But the action space is **homogeneous** environment actions
  (ALFWorld navigation); it does not choose among repair strategies.
- **LATS (2310.04406)** — LM value function over trajectories, applied to code. But the value
  function is **prompted, not trained**, and the actions are homogeneous (next reasoning/coding
  step), not distinct strategies.
- **P-EPR (2309.08211)** — a **portfolio** APR system that *selects which repair tool to run* for a
  bug across up to 21 tools. But it is **classical/pre-LLM**, feature-based, and does **offline tool
  selection**, not in-loop escalation inside an LLM agent.
- **RepairAgent (2403.17134)** / **SWE-agent (2405.15793)** — a *frozen* LLM chooses tools/actions
  via an FSM or ACI. The "policy" is in-context prompting of an untrained model, not a learned
  external value model, and there is no cost objective.
- **EET (2601.05777)** / **VRR-Stop (2607.17641)** / **CaRT (2510.08517)** — learn or calibrate the
  **stop** decision only, over a **single** repair operator.
- **RouteLLM / xRouter / Stackelberg (2406.18665 / 2510.08439 / 2606.23026)** — learned cost-aware
  routing/allocation, but between **models** or **resource levels**, not repair strategies, and not
  in a repair loop.

**The unclaimed cell:** *a value/reward model, trained on repair-loop trajectories, that selects
among **structurally distinct, separately-published** repair strategies (a rung ladder) **and**
issues the stop decision, optimized for **tokens/dollars per solved problem**.* Each of the three
axes (learned selection; heterogeneous repair actions; cost-per-solved objective) is individually
well-precedented; **their conjunction, in an LLM code-repair loop, is not**.

**Honest caveat:** HDLFORGE is close enough that a reviewer *will* raise it. My differentiation must
be explicit and defensible (see §10.2): heterogeneous *technique* actions (not model swaps), a
trajectory-trained value model (not a 5-feature linear score), and cost-per-solved as the headline
metric (which HDLFORGE does not report).

---

## 4. Answer B — Has anyone done this for RTL / hardware specifically?

**Learned control in an RTL repair loop: only HDLFORGE (2603.04646), and only as model-escalation
via a linear score.** Everything else in RTL repair is a fixed pipeline or frozen-LLM agent:
RTLFixer, MEIC, VeriPilot, VerilogCoder, AutoVeriFix, R3A, MechMem-RTL, the formal-CEGIS pipeline.

**Adjacent RTL work worth citing as "closest":**

- **HDLFORGE (2603.04646)** — learned escalation, RTL. (Model-escalation, linear, latency not
  tokens.)
- **Trace2Skill (2605.21810)** — verifier-guided, learned-ish test-time scaling for CVDP agents.
  (Evolves prompts/skills, not a strategy selector; no stop policy.)
- **"How LLMs Fail and Generalize in RTL Coding" (2606.19347)** — provides the L1/L2/L3S/L3U rung
  ladder my policy would traverse, but proposes no controller.
- **HDLFORGE's "failure-location stability" signal** and my own **normalised-candidate-hash cycle
  detector** are essentially the same idea discovered independently — good corroboration, and a
  reason to include location-stability as a value-model feature.

So: **for RTL, the learned-selector-over-repair-strategies idea is essentially open**, with HDLFORGE
occupying the neighbouring "learned model-escalation" cell.

---

## 5. Answer C — Is cost-aware stopping (tokens per solved problem) standard, or unusual?

**Standard in software / general-agent literature; unusual in RTL repair.**

- **Software / general agents — standard and growing:** SWE-Effi and "To Run or Not to Run"
  (2606.26978) rank systems by cost-under-constraint; "effectiveness-aware cost per issue fixed" is
  a reported metric ($32.5 vs $10.0 for SWE-agent vs RAG on GPT-4). The Stackelberg framework
  (2606.23026), xRouter, RouteLLM, Snell et al. (2408.03314), the bandit paper (2506.12721),
  Adaptive-Solver, BAGEN (2606.00198), Agentic Abstention (2606.28733), EET (2601.05777) all treat
  tokens/cost as a first-class objective.
- **RTL repair — unusual.** RTLFixer, MEIC, VeriPilot, VerilogCoder, AutoVeriFix, R3A, MechMem-RTL
  report **pass@k / repair-success only**. **HDLFORGE** is the exception that proves the rule: it
  optimizes efficiency but reports **wall-clock latency and escalation frequency**, *not* token or
  dollar cost per solved problem.
- My `reflexion_results.md` already computes the right thing ("trials 3–5: 61% of compute to rescue
  4 problems"; "stop-on-repeat saves 53% of compute, loses 0 solved"). **Framing RTL repair around
  tokens-per-solved is a real, defensible framing gap** — modest, but genuine, and it aligns with
  where software has already gone.

---

## 6. Answer D — Which published techniques should I ADOPT as rungs/actions?

Ranked by (usefulness × ease of integration). "✓ code" = usable open source I can start from.

| Rank | Rung / action | Source(s) | Usefulness | Integration | Code |
|---|---|---|---|---|---|
| 1 | **Syntax-repair via error-handbook RAG** | RTLFixer (2311.16543) | High for the **compile-error class (49)**; ~98.5% compile-fix rate | Low — it's a retrieval call + recompile | **✓ NVlabs/RTLFixer** (incl. handbook DB) |
| 2 | **Localization rung: dataflow slice from the diverging signal → ranked suspect lines** | VerilogCoder (2408.08927), VeriPilot (2606.23759), BluesFL (2605.17290) | High — LiK shows +18.5 pp downstream; fixes my 0/143 | Medium — adapt VerilogCoder's AST tracer | **✓ NVlabs/VerilogCoder**; ✓ YihanWn/VeriPilot |
| 3 | **Clean restart + structured round record** | "Why Retrying Fails" (2605.08563), Beyond Compaction (2606.11213), MechMem-RTL (2607.17053) | High — attacks 81% cycling; nearly free | Low | n/a (mechanism) |
| 4 | **Execution-clustered sampling (self-consistency)** | CodeT (2207.10397), VRank (2502.00028), VCD-RNK (2509.20215) | Medium-High for **functional-mismatch (55)**; also a stop tiebreak | Low-Medium — cluster my existing samples by output vector | ✓ CodeT; partial VRank/VCD-RNK |
| 5 | **Python golden-model + stimulus amplification** | AlphaCodium (2401.08500), AutoVeriFix (2509.08416), VeriPilot | Medium-High — denser signal than one testbench | Medium — LLM writes + validates a reference model | ✓ AlphaCodium; AutoVeriFix unclear |
| 6 | **Knowledge-injection RAG (RTL/circuit facts)** | "Understanding & Mitigating…" (2508.05266) | Medium for **L2 semantic** errors | Low-Medium — needs a knowledge corpus | Not public (corpus rebuildable from HDLBits etc.) |
| 7 | **Model escalation (7B → frontier) as the top rung** | HDLFORGE (2603.04646), Adaptive-Solver (2310.01446), RouteLLM (2406.18665) | High ceiling for **L3U**; expensive (20–30× cost per Adaptive-Solver) | Low mechanically; it's the escalation *decision* that's the research | ✓ RouteLLM (router training) |
| 8 | **Counterexample-guided formal repair** | Open formal pipeline (2607.28877), HDLFORGE formal agent | High correctness, strong OOD verifier for **RQ2** | High — Yosys/SymbiYosys/Z3 integration | ✓ toolchain; pipeline repo unclear |
| 9 | **ToT / stochastic patch sampling** | R3A (2511.20090), LATS (2310.04406) | Medium; only at high budget | High — many rollouts | ✓ LATS |
| 10 | **Edit-time lint ACI** | SWE-agent (2405.15793) | Medium — improves all rungs | Medium | ✓ SWE-agent |

**Minimum viable ladder** (matches the L1/L2/L3S/L3U hierarchy and my trial-1 failure classes):
`R0 resample →  R1 syntax-handbook RAG (RTLFixer) → R2 localize+repair (VerilogCoder slice) →
R3 golden-model diff + stimulus amp → R4 clean-restart/regenerate → R5 model escalation`, with the
learned value model choosing the jump and the verifier gating the stop.

---

## 7. Answer E — Strongest existing baseline I'd be expected to compare against

**For the repair loop (accuracy):**
- **RTLFixer** (2311.16543, open) — the standard syntax-repair baseline.
- **MEIC** (2405.06840) / **VerilogCoder** (2408.08927, open) — functional-repair baselines.
- On CVDP: the **CVDP baseline agent** (9/24 open agentic subset) and **Claude Code / Codex**
  (12/24) — published, credible external numbers.

**For the stopping / escalation contribution specifically (the real comparison):**
1. **Fixed-budget Reflexion loop** — my own `reflexion` arm (5 candidates, no early stop). The
   "do nothing smart" baseline.
2. **Stop-on-repeat (normalised-hash) rule** — my own free baseline: **saves 53% compute, loses 0
   solved**. *This is the bar the learned policy must clear* — stated as such in
   `reflexion_results.md`. If the value model can't beat a hash, the contribution collapses.
3. **HDLFORGE's 5-signal logistic escalation score** (2603.04646) — reimplement it as a baseline
   controller. This is the closest learned competitor; beating it (on tokens-per-solved, with a
   heterogeneous action space) is the headline result.
4. **Confidence-threshold stopping** — stop when the model's self-reported confidence exceeds τ (the
   "confident-wrong" strawman RQ2 targets).
5. **Adaptive-Solver-style difficulty probing** (2310.01446) — heuristic self-consistency-agreement
   allocation, no training.
6. **CaRT** (2510.08517) — if feasible, the counterfactual-SFT termination model, as the learned-stop
   comparison.
7. **Compute-optimal / bandit TTC allocation** (2408.03314 / 2506.12721) — difficulty-predicted
   allocation as an allocation baseline.

**Benchmark:** VerilogEval v2 (+ debug split) and RTLLM for the controlled study; CVDP bug-fixing
(agentic subset) for realism/OOD.

---

## 8. Flags — work that contradicts, pre-empts, or overlaps my findings

### 8.1 The ~80% cycling result

- **Partially pre-empted (mechanism + fix), not the number.**
  **"Why Retrying Fails: Context Contamination in LLM Agent Pipelines" (2605.08563, May 2026)**
  formalizes exactly my diagnosed cause ("the repair prompt sees only the latest reflection"):
  failed attempts left in context raise the per-step error rate (**ε₁/ε₀ = 7.1** on SWE-bench) and
  **clean restart provably dominates**. My "escalate/reset" arm is their clean-restart. **Cite it as
  the theoretical backing; do not claim the mechanism or the reset fix as novel.**
- **Also noted elsewhere:** LLM-APR surveys (2506.23749) explicitly mention repair loops
  "oscillating"; "How Many Tries…" (2604.10508) and IMPROVE (2502.18530) note models "repeat or
  overwrite past decisions"; the multi-agent test-repair case study (2605.01471) reports 113
  consecutive non-converging retries.
- **What is still mine:** the **quantified ~81% byte-identical / 80.8% normalised cycle rate on
  VerilogEval spec-to-RTL with a structured diagnosis→repair loop**, and the exact-vs-normalised-hash
  comparison. I found no paper reporting a cycle-rate number for an RTL repair loop. Positioned
  against 2605.08563 as "the software theory predicts this; here is how bad it is for RTL, measured."

### 8.2 The null result for Reflexion-style memory

- **The *insight* is pre-empted; the *controlled measurement* is not.**
  **MechMem-RTL (2607.17053, July 2026)**: "text-based [RAG memory] often misguides the model
  because natural language poorly reflects cycle-level hardware execution semantics." That is my
  finding, published, with a proposed fix (structured mechanism records). **Cite prominently.**
- **What is still mine:** a **controlled A/B on the same benchmark, model, seed, and budget**
  (`memory` vs `latest` vs `escalate`), with a **statistical result (16–14, p=0.86)** *and* the
  observation that memory produced the **highest cycling rate**. MechMem-RTL argues from mechanism
  and shows their method wins; it does not report a clean null for vanilla Reflexion memory on a
  standard bench. My contribution is the negative controlled result + the cycling correlation.
- **Adjacent:** Reflexion itself (2303.11366) claims memory + self-reflection > refinement-only by
  8 pp — **on software**. The contrast (works on HumanEval, null on VerilogEval) *is* a citable
  point about non-transfer.

### 8.3 Stop-on-repeat saving 53% at zero cost

- **The principle is not novel; the number is.**
  - **"Is Three the Magic Number?" (2607.05197)** and **"How Many Tries Does It Take?" (2604.10508)**:
    the first **2–3 repair rounds capture 76–95%** of achievable gains — independently establishes
    my "trials 3–5 = 61% of compute for 4 problems".
  - **EET (2601.05777)** and patch-dedup work (AST-normalized dedup; PSearch 2507.01827): candidate
    deduplication + experience-driven early termination to cut unproductive iterations is an active,
    named sub-area.
  - **Agentic Abstention (2606.28733)**: training early-stop saves **28–64% tokens** on failed
    trajectories — same order as my 53%.
- **What is still mine:** the specific rule *"stop the moment the model regenerates a
  normalised-identical candidate"*, the **53% / 0-solved-lost** figure on VerilogEval, and the
  argument that this is **deployable (hash computable at generation time), not an oracle**. Frame as:
  "consistent with the software 2–3-round plateau; here is a concrete, free, deployable rule for RTL
  and what it saves." **Do not** present "stopping early saves compute" as a discovery.

### 8.4 The 0/143 line-localization result

- **Not contradicted — strongly supported, and it points at the highest-value rung.**
  The entire RTL-FL literature (LiK 2409.15186, VeriPilot, VeriDebug, VerilogCoder, BluesFL, Wit-HW,
  FVDebug) exists *because* localization is the bottleneck. LiK quantifies it: giving GPT-3.5 the bug
  location lifts repair pass@1 **40.4 → 58.9%**. My 0/143 is a clean demonstration of the same gap
  in a diagnosis-repair loop. **Use it as the motivation for rung #2; cite LiK for the payoff size.**

### 8.5 Other overlaps to disclose

- **HDLFORGE's "failure-location stability" signal** ≈ my normalised-hash cycle detector. Independent
  rediscovery; cite and use as a value-model feature.
- **VRR-Stop (2607.17641)**: robust stopping for noisy verify-repair loops. My verifier (iverilog)
  is near-deterministic so their noise model is less relevant, but their **"a noisy repairer can
  damage already-correct code"** point is exactly the confident-wrong risk RQ2 targets — cite in the
  RQ2 framing.
- **"Over-correction" in code verification** (2508.12358, 2606.31159): LLMs told to "explain and fix"
  develop a bias that a bug exists even when the code is correct — direct support for RQ2's
  "confident-but-wrong stopping" and for a verifier gate on *both* directions of the stop decision.

---

## 9. Components to adopt (consolidated)

**Adopt as rungs (open code, high value):**
1. **RTLFixer** error-handbook RAG — syntax rung. `NVlabs/RTLFixer`.
2. **VerilogCoder** AST waveform tracer — localization rung + the "no whole-VCD" answer.
   `NVlabs/VerilogCoder`.
3. **CodeT / VRank** execution clustering — sampling rung + stop tiebreak. `microsoft/CodeT`.
4. **AlphaCodium** flow (test amplification) + **AutoVeriFix** Python-golden-model pattern —
   functional-signal rung. `Codium-ai/AlphaCodium`.
5. **VeriPilot** BackTrace → minimal-suspect-region → 4-part structured repair prompt (if a golden
   model is available). `YihanWn/VeriPilot`.

**Adopt as mechanisms (no code needed):**
6. **Clean restart** ("Why Retrying Fails") + **structured round records** (Beyond Compaction /
   MechMem-RTL schema) — the cycling fix.
7. **L1/L2/L3S/L3U taxonomy** (2606.19347) — the rung ladder's backbone and the *abstain*
   justification.
8. **HDLFORGE's 5 cheap diagnostic signals** — value-model features (compile, lint, smoke-pass,
   location-stability, budget-left).

**Adopt as method for the value model:**
9. **AgentPRM** MC-rollout reward targets / actor-critic; **Setlur et al.** progress-based rewards;
   **CaRT** counterfactual stop-pairs; **Let's Verify** process-vs-outcome framing + PRM800K as a
   template.

**Adopt as baselines:** RTLFixer, VerilogCoder, CVDP baseline agent, HDLFORGE score, stop-on-repeat
hash, confidence threshold, Adaptive-Solver probing, CaRT.

**Adopt as evaluation:** VerilogEval v2 (+debug), RTLLM, CVDP bug-fixing agentic subset; the
"Agentic Frontier" open harnesses (2603.19347) as the agent scaffold.

**Explicitly reject for RTL:** verbal Reflexion memory (null + worsens cycling here; MechMem-RTL
explains why); intrinsic Self-Refine as a standalone signal; classical spectrum-based FL (needs a
multi-test coverage matrix I don't have — use waveform divergence instead); full MCTS/LATS (wrong
compute budget).

---

## 10. Gap and positioning

### 10.1 Honest verdict on novelty

**The contribution is partially novel. The precise combination is unclaimed, but it is narrower than
the proposal implies, and two 2026 papers pre-empt pieces of the empirical story.**

- **Pre-empted:** the *mechanism* behind cycling (2605.08563) and the *insight* that NL memory fails
  for RTL (2607.17053); the *principle* that early stopping saves compute (2604.10508, 2607.05197,
  2606.28733); the existence of a *learned escalation controller for RTL* (HDLFORGE 2603.04646).
- **Not pre-empted (the actual gap):** a **trajectory-trained value/reward model that selects among
  structurally distinct, separately-published repair techniques** (a heterogeneous rung ladder)
  **and** emits the stop decision, **evaluated on tokens/dollars per solved problem**, **with an
  external verifier gate studied under distribution shift (RQ2)**. HDLFORGE escalates *models* with a
  *linear* score and reports *latency*; Adaptive-Solver's selector is *heuristic* and targets
  *reasoning*; AgentPRM's value model scores a *homogeneous* action set; CaRT/EET/VRR-Stop learn only
  the *stop* bit over a *single* operator. No one has put all four together, and no one has done it
  for RTL.

### 10.2 How to sharpen it (concrete)

1. **Make the action space unambiguously heterogeneous.** Not "temperature 0.2 vs 0.8" and not "7B
   vs frontier" — those are HDLFORGE/RouteLLM territory. Use *distinct published techniques*:
   RTLFixer-RAG, VerilogCoder-slice-then-repair, golden-model-diff, clean-restart, formal-CEX,
   model-escalation. The selector's job is "which *kind of help* does this stuck trajectory need",
   which maps onto the L1/L2/L3S/L3U causes. This is the framing HDLFORGE explicitly does *not* do.
2. **Put tokens-per-solved in the title/abstract.** RTL repair papers don't report it; make it the
   headline metric and report solve-rate as the constraint. This is a small but clean framing gap
   (§5).
3. **Lean on RQ2.** The verifier-gated stop under distribution shift (VerilogEval → RTLLM → CVDP) is
   the least crowded part. "Over-correction" (2508.12358) and VRR-Stop (2607.17641) give it teeth:
   confident-wrong stopping is real and measurable.
4. **Reframe the empirical results as confirmation + quantification, not discovery.** "The software
   literature predicts cycling and memory-failure; we show, in a controlled RTL A/B, *how severe*
   (81% / p=0.86) and *what it costs* (53% of compute), and we give a deployable free baseline that
   any learned policy must beat." This is a *defensible, honest* contribution even with the
   pre-emptions.
5. **Reimplement HDLFORGE's controller as your primary baseline** and beat it. If the learned value
   model with a heterogeneous action space doesn't beat a 5-feature linear model that only swaps
   models, there is no paper.
6. **If the value model can't beat the stop-on-repeat hash** (my own stated bar), pivot the
   contribution to "a rigorous negative result + the free baseline + the rung ladder" — still
   publishable at a workshop, and honest.

### 10.3 One-paragraph positioning statement (draft)

> LLM-based RTL repair loops are stuck: on VerilogEval spec-to-RTL, a structured diagnosis→repair
> loop regenerates a byte-identical candidate in ~81% of multi-trial problems, wastes 61% of its
> compute on the last three of five trials, and — unlike in software — gains nothing from
> Reflexion-style episodic memory (16–14, p=0.86). Prior RTL work fixes the *loop* (RTLFixer,
> VerilogCoder, VeriPilot, MechMem-RTL) or escalates the *model* with a fixed calibrated score
> (HDLFORGE); prior agent work learns *when to stop* over a *single* repair operator (CaRT, EET,
> VRR-Stop) or routes between *models* (RouteLLM, xRouter). We instead learn a process-value model
> that selects among a ladder of *structurally distinct, previously-published* repair strategies and
> issues the stop decision, optimizing **tokens per solved problem** rather than solve rate alone,
> and we gate the stop with an independent verifier to suppress confident-but-wrong early stopping
> under distribution shift (VerilogEval → RTLLM → CVDP). The action space is entirely borrowed; the
> contribution is the calibrated controller over it.

---

## 11. Bibliography

*arXiv IDs verified via search on 2026-09-02 where shown. Some 2026 IDs are recent preprints.*

### RTL / Verilog generation, repair, debugging
- Liu et al. **VerilogEval: Evaluating LLMs for Verilog Code Generation.** arXiv:2309.07544. (v2 + debug split subsequently.)
- Pinckney et al. **Revisiting VerilogEval: A Year of Improvements…** ACM TODAES / arXiv:2408.11053.
- Lu et al. **RTLLM: An Open-Source Benchmark for Design RTL Generation with Natural Language.** arXiv:2308.05345. Code: `hkust-zhiyao/RTLLM`.
- Liu et al. **RTLCoder: Fully Open-Source and Efficient LLM-Assisted RTL Code Generation.** IEEE TCAD. Code available.
- Pinckney et al. (NVIDIA). **Comprehensive Verilog Design Problems (CVDP).** arXiv:2506.14074. Code: `NVlabs/cvdp_benchmark`; data: HF `nvidia/cvdp-benchmark-dataset`.
- Yubeaton, Garg, Hegde. **Exploring the Agentic Frontier of Verilog Code Generation.** arXiv:2603.19347. Open agent harnesses.
- Tsai et al. **RTLFixer: Automatically Fixing RTL Syntax Errors with LLMs.** DAC 2024. arXiv:2311.16543. Code: `NVlabs/RTLFixer`.
- Xu et al. **MEIC: Re-thinking RTL Debug Automation using LLMs.** ICCAD 2024. arXiv:2405.06840.
- Ho et al. **VerilogCoder: Autonomous Verilog Coding Agents with Graph-based Planning and AST-based Waveform Tracing.** AAAI 2025. arXiv:2408.08927. Code: `NVlabs/VerilogCoder`.
- Wn et al. **VeriPilot: An LLM-Powered Verilog Debugging Framework.** arXiv:2606.23759. Code: `github.com/YihanWn/VeriPilot`.
- **VeriDebug: A Unified LLM for Verilog Debugging via Contrastive Embedding and Guided Correction.** arXiv:2504.19099. Models: HF `LLM-EDA/veridebug`.
- Bu et al. **Location is Key: Leveraging LLM for Functional Bug Localization in Verilog.** arXiv:2409.15186. Model release promised (not yet public).
- Zhang et al. **Understanding and Mitigating Errors of LLM-Generated RTL Code.** IEEE TCAD. arXiv:2508.05266.
- **How LLMs Fail and Generalize in RTL Coding for Hardware Design?** arXiv:2606.19347. (L1/L2/L3S/L3U taxonomy.)
- Abdollahi et al. **HDLFORGE: A Two-Stage Multi-Agent Framework for Efficient Verilog Code Generation with Adaptive Model Escalation.** arXiv:2603.04646.
- Tran. **Open-Source LLM-Driven Formal Verification: A Multi-Agent Pipeline for RTL Repair.** arXiv:2607.28877. (Yosys/SymbiYosys/Z3, counterexample-guided.)
- Cheng et al. **MechMem-RTL: Reusing Verified Mechanism Memories for LLM-Based RTL Repair.** arXiv:2607.17053.
- **R3A: Reliable RTL Repair Framework with Multi-Agent Fault Localization and Stochastic Tree-of-Thoughts Patch Generation.** arXiv:2511.20090.
- Laeufer et al. **RTL-Repair: Fast Symbolic Repair of Hardware Design Code.** ASPLOS 2024. doi:10.1145/3620666.3651346.
- Tan et al. **AutoVeriFix: Automatically Correcting Errors and Enhancing Functional Correctness in LLM-Generated Verilog Code.** arXiv:2509.08416.
- Yang et al. **The Cream Rises to the Top: Efficient Reranking Method for Verilog Code Generation (VCD-RNK).** arXiv:2509.20215.
- **VRank: Enhancing Verilog Code Generation from LLMs via Self-Consistency.** arXiv:2502.00028.
- **BugGen: A Self-Correcting Multi-Agent LLM Pipeline for Realistic RTL Bug Synthesis.** arXiv:2506.10501.
- **HWE-Bench: Benchmarking LLM Agents on Real-World Hardware Bug Repair Tasks.** arXiv:2604.14709.
- **Wit-HW: Bug Localization in Hardware Design Code via Witness Test Case Generation.** arXiv:2508.14414.
- Du, Pinckney (NVIDIA). **Trace2Skill: Verifier-Guided Skill Evolution for Long-Context EDA Agents.** arXiv:2605.21810.

### Waveform / trace debugging with LLMs
- **BluesFL — Debug Like a Human: Scaling LLM-based Fault Localization to Processor Design via Block-Level Instruction-Oriented Slicing.** arXiv:2605.17290.
- **FVDebug: An LLM-Driven Debugging Assistant for Automated Root Cause Analysis of Formal Verification Failures.** arXiv:2510.15906.
- **WaveformQA: Benchmarking LLM Temporal Reasoning on Digital Waveforms.** arXiv:2607.20638.
- **FIXME: Towards End-to-End Benchmarking of LLM-Aided Design Verification.** arXiv:2507.04276.
- Time-Aware Spectrum-Based Bug Localization for Hardware Design Code with Data Purification (**Canal**). ACM TACO. doi:10.1145/3678009.
- `TraceWeave` — MCP server for testbench-log + FSDB/VCD root-cause analysis. GitHub.

### Software agentic repair / self-correction
- Shinn et al. **Reflexion: Language Agents with Verbal Reinforcement Learning.** NeurIPS 2023. arXiv:2303.11366. Code: `noahshinn/reflexion`.
- Chen et al. **Teaching Large Language Models to Self-Debug.** arXiv:2304.05128.
- Madaan et al. **Self-Refine: Iterative Refinement with Self-Feedback.** arXiv:2303.17651. `selfrefine.info`.
- Ridnik et al. **Code Generation with AlphaCodium: From Prompt Engineering to Flow Engineering.** arXiv:2401.08500. Code: `Codium-ai/AlphaCodium`.
- Yang et al. **SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering.** NeurIPS 2024. arXiv:2405.15793. Code available.
- Zhou et al. **Language Agent Tree Search (LATS).** ICML 2024. arXiv:2310.04406. Code: `lapisrocks/LanguageAgentTreeSearch`.
- Bouzenia et al. **RepairAgent: An Autonomous, LLM-Based Agent for Program Repair.** ICSE 2025. arXiv:2403.17134. Code available.
- **Abstain and Validate: A Dual-LLM Policy for Reducing Noise in Agentic Program Repair.** arXiv:2510.03217.
- Yang (Rutgers). **Why Retrying Fails: Context Contamination in LLM Agent Pipelines.** arXiv:2605.08563.
- Lin et al. **To Run or Not to Run: Analyzing the Cost-Effectiveness of Code Execution in LLM-Based Program Repair.** ISSTA 2026. arXiv:2606.26978.
- Guo et al. **EET: Experience-Driven Early Termination for Cost-Efficient Software Engineering Agents.** arXiv:2601.05777.
- **VRR-Stop — Verify, Repair, Repeat, or Stop? Robust Stopping for Noisy Verify-Repair Loops in LLM Agents.** arXiv:2607.17641.
- **Is Three the Magic Number? An Empirical Evaluation of LLM-Based Repair Loops.** arXiv:2607.05197.
- Arimbur. **How Many Tries Does It Take? Iterative Self-Repair in LLM Code Generation Across Model Scales and Benchmarks.** arXiv:2604.10508.
- **A Survey of LLM-based Automated Program Repair: Taxonomies, Design Paradigms, and Applications.** arXiv:2506.23749.
- Xiang et al. **Practical Program Repair via Preference-based Ensemble Strategy (P-EPR).** arXiv:2309.08211.
- **Practical Limits of Autonomous Test Repair: A Multi-Agent Case Study…** arXiv:2605.01471.
- Context compaction: **CompactionRL** (arXiv:2607.05378); **Parallel Context Compaction for Long-Horizon LLM Agent Serving** (arXiv:2605.23296); **Beyond Compaction: Structured Context Eviction for Long-Horizon Agents** (arXiv:2606.11213); **Scaling Long-Horizon LLM Agent via Context-Folding** (arXiv:2510.11967).

### Execution-guided selection / self-consistency for code
- Chen et al. **CodeT: Code Generation with Generated Tests.** arXiv:2207.10397.
- **DOCE: Finding the Sweet Spot for Execution-Based Code Generation.** arXiv:2408.13745.
- **Semantic Voting: Execution-Grounded Consensus for LLM Code Generation.** arXiv:2605.08680.
- (MBR-exec, AlphaCode clustering — see DOCE / Semantic Voting for pointers.)

### Fault localization + LLMs (software)
- Yang, Le Goues et al. **Large Language Models for Test-Free Fault Localization (LLMAO).** arXiv:2310.01726. Code available.
- **Software Fault Localization with Coverage Matrix Optimization Boosted by LLM-Based Code Naturalness (CNFL).** MDPI Applied Sciences, doi:10.3390/app16094416.
- **Order Matters! …Input Order Bias in Software Fault Localization.** arXiv:2412.18750.

### Stopping / budget / resource-allocation for LLM agents
- **CaRT: Teaching LLM Agents to Know When They Know Enough.** arXiv:2510.08517.
- Wang. **A Stackelberg Framework for Resource-Aware LLM Agents: Learning, Repair, and Conditional Guarantees.** arXiv:2606.23026.
- Snell et al. **Scaling LLM Test-Time Compute Optimally can be More Effective than Scaling Model Parameters.** ICLR 2025. arXiv:2408.03314.
- **Strategic Scaling of Test-Time Compute: A Bandit Learning Approach.** arXiv:2506.12721.
- Zhou et al. **Adaptive-Solver Framework for Dynamic Strategy Selection in LLM Reasoning.** arXiv:2310.01446. Code available.
- **BAGEN: Are LLM Agents Budget-Aware?** arXiv:2606.00198. `ragen-ai/bagen`.
- **Agentic Abstention: Do Agents Know When to Stop Instead of Act?** arXiv:2606.28733.
- **Budget-Aware LLM Agents: Evaluation, Failure Modes, and Trainable Cost Control.** (2026; ResearchGate.)
- **xRouter: Training Cost-Aware LLMs Orchestration System via Reinforcement Learning.** arXiv:2510.08439.
- Ong et al. **RouteLLM: Learning to Route LLMs with Preference Data.** arXiv:2406.18665. Code: `lm-sys/RouteLLM`.

### Process reward / value models
- Lightman et al. **Let's Verify Step by Step.** arXiv:2305.20050. Data: `openai/prm800k`.
- Setlur et al. **Rewarding Progress: Scaling Automated Process Verifiers for LLM Reasoning.** arXiv:2410.08146.
- Choudhury. **Process Reward Models for LLM Agents: Practical Framework and Directions (AgentPRM / InversePRM).** arXiv:2502.10325. Also **AgentPRM: …via Step-Wise Promise and Progress**, ACM Web Conf 2026, arXiv:2511.08325.
- **MASPRM: Multi-Agent System Process Reward Model.** arXiv:2510.24803.
- Code reward models: **CodeRM** (see "Pareto Optimal Code Generation" arXiv:2506.10056); **CodeScaler** arXiv:2602.17684; **RM-RF: Reward Model for Run-Free Unit Test Evaluation** arXiv:2601.13097.

### Self-correction limits / calibration
- Kamoi et al. **When Can LLMs Actually Correct Their Own Mistakes? A Critical Survey.** (TACL 2024.)
- **Self-Verification Dilemma: Experience-Driven Suppression of Overused Checking in LLM Reasoning.** arXiv:2602.03485.
- **Uncovering Systematic Failures of LLMs in Verifying Code Against Natural Language Specifications.** arXiv:2508.12358.
- **An Empirical Study of Security Calibration in LLMs for Code.** arXiv:2606.31159.
- **Know When You're Wrong: Aligning Confidence with Correctness for LLM Error Detection.** arXiv:2603.06604.

---

## 12. Immediate next actions implied by this review

1. **Reimplement HDLFORGE's 5-signal logistic escalation score** as the primary baseline controller
   (`compare_arms.py` already computes location-stability; add compile/lint/smoke/budget).
2. **Build rung #2 (localization)** by porting VerilogCoder's AST waveform tracer; measure whether it
   moves the 0/143 number and whether it lifts repair like LiK's +18.5 pp.
3. **Add clean-restart** to the escalate arm properly (full `context.clear()` + structured round
   record) and re-run the 3-arm comparison; check whether cycling drops from 80.8%.
4. **Switch the sampling baseline to execution-clustered selection** (CodeT/VRank style) so "sampling"
   becomes a real rung with a signal.
5. **Add tokens-per-solved as the headline metric** everywhere results are reported.
6. Draft the positioning paragraph (§10.3) into `proposal.md` and flag the three pre-emptions
   (2605.08563, 2607.17053, HDLFORGE) for the supervisor.
