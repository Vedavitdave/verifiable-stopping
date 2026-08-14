**URECA Research Notes**

Must-Know Foundations — Verifier-Calibrated Process-Value Stopping

*Living document. Updated as we work through the literature. Only the
load-bearing ideas go here.*

**Legend:** Plain text = established fact from the literature.
**\[HYP\]** = working hypothesis of ours, not yet confirmed. **\[ME\]**
= implication for my project to act on.

**1. Core Vocabulary**

**Model.** A neural network (a large language model). A function with
billions of learned numbers (“weights”). You feed it text; it returns
text or a number. “A model” = one trained network doing one job.

**Generator.** The model whose job is to WRITE solutions. Input: a
problem. Output: a full step-by-step solution in text. Analogy: the
student who writes the essay. In Paper 1 it is FROZEN — identical across
every experiment — so any measured difference is due to the grader
alone, not a better writer.

**Reward model.** The model whose job is to JUDGE a solution. Input:
problem + a solution already written. Output: a score (a number).
Analogy: the teacher who grades. Two kinds: ORM and PRM.

**ORM (Outcome Reward Model).** Judges only the FINAL answer. One label
per solution. Labels are MACHINE-made and free: did the final answer
match the answer key? yes/no.

**PRM (Process Reward Model).** Judges EVERY step. One label per step.
Labels are HUMAN-made and expensive: a person reads each line and marks
it good/bad.

**PRM800K.** A DATASET (not a model) of \~800,000 human step-labels.
Built by: frozen generator writes many solutions → humans mark each step
positive / negative / neutral → that pile of labels = PRM800K → used to
TRAIN the PRM.

**Best-of-N.** Sample N solutions from the generator, score all N with
the reward model, keep the top-scored one. Here it is used as a
MEASUREMENT INSTRUMENT: “how good is this grader at recognizing correct
reasoning?” It is also, structurally, an optimizer pointed at the grader
(see §2).

**Verifier.** An EXTERNAL checker whose signal does NOT come from the
model’s own confidence — e.g. a compiler, unit test, proof checker, or a
knowledge-graph query. Partial and sometimes wrong, but its errors are
(mostly) independent of the model’s errors. Distinct from a PRM, which
is itself a model and shares the generator’s blind spots.

**2. The Central Thesis of My Project**

*This is the spine of the whole project. Everything else serves it.*

**Backward-looking vs forward-looking**

A PRM score is **backward-looking**: “has anything gone wrong in the
prefix so far?” Stopping is a **forward-looking** question: “is there
enough value left in continuing to justify the next step?” These are
different quantities. A flawless prefix can still be 20 steps from the
answer, or already committed to an approach that cannot reach the goal.
Neither is visible in “step 12 is correct.”

**\[HYP\]** A PRM is a validity check, not a stopping signal. Using it
directly as “stop when score \> τ” is a category error.

**Goodhart on the time axis (the key danger)**

Best-of-N stops SEARCHING when the score is high, so it preferentially
returns the score’s false positives (selection seeks the grader’s
mistakes, it does not average them out). An adaptive-stopping agent
stops THINKING when the score is high, so it preferentially stops on the
score’s false positives. Same pathology, rotated from the sample axis
onto the time axis.

**\[ME\]** Any rule of the form “stop when confidence \> τ” is a
selection process over the signal’s errors. “Confident-but-wrong early
stopping” is not a bug to patch with a better threshold — it is the
automatic consequence of conditioning a stop on a fallible score.

**What a good stopping signal needs**

  - **Independence.** The signal’s errors must be uncorrelated with the
    generator’s errors. A model grading its own reasoning shares its own
    failure modes; a compiler / KG verifier fails for unrelated
    mechanical reasons, so selecting hard against it does not enrich the
    model’s blind spots.

  - **Conditional calibration.** Not just “P(correct | score=0.9) ≈ 0.9
    on average,” but that this still holds AMONG the trajectories you
    actually stopped on. The stop rule pre-selects a biased
    subpopulation, so marginal calibration is nearly useless.

**\[HYP\]** The repair for confident-wrong stopping is not a better PRM
but an EXOGENOUS verifier to calibrate against. This is what
“verifier-calibrated” in the project title means.

**The premise blind spot**

A per-step correctness label checks INFERENCE (“does this step follow
from the previous ones?”), not PREMISES (“was the starting assumption
ever grounded?”). So one whole class of error is invisible:
**locally-valid reasoning from an ungrounded premise** (and its cousin:
steps that are correct but useless — flawless algebra into a dead end).
Errors of framing are invisible to a validity checker.

**3. Paper 1 — “Let’s Verify Step by Step” (Lightman et al., OpenAI,
2023)**

arXiv:2305.20050. The foundational PRM paper; the ancestor of all the
stopping literature. Question it answers: when you supervise a reasoning
chain, attach the label to the OUTCOME or to every STEP?

**Headline**

  - Process supervision decisively beats outcome supervision on the MATH
    dataset (best PRM solves \~78% of a representative subset).
    Overturns the earlier “roughly equal” result (Uesato et al. 2022) —
    the difference shows up at scale.

  - They release PRM800K (\~800k step labels) and show active learning
    makes process supervision far more label-efficient.

**Method essentials**

  - **Frozen generator, rigid format:** one reasoning step per line,
    ending in a boxed answer. The line structure is what makes “score
    each step” definable. (Your agent trajectories get this for free: a
    step = a tool call / turn.)

  - **Data collection is deliberately adversarial:** humans label
    solutions the model finds CONVINCING but that reach the WRONG answer
    — the near-misses teach the most. (Seed of the active-learning
    result.)

  - **Label to the first error:** labeling stops at the first negative
    step — everything after sits on a poisoned trunk.

**The scoring equation (feel it, then the math)**

A solution is good only if NOTHING in it is broken. So its score =
probability every step is correct at once. Treating steps as
independent, that is the PRODUCT of the per-step probabilities:

**score(solution) = p₁ × p₂ × … × pₙ**

where pᵢ = P(step i is correct). (Using the MINIMUM step probability
instead works similarly — “as weak as the weakest step.”) This product
is the mathematical form of a CHAIN OF LOCKS: the score collapses the
moment any one step is weak.

**Why the PRM is harder to fool (attackable surface)**

  - **Mental model:** ORM = ONE big lock (one holistic number — a wrong
    solution just has to LOOK right overall). PRM = a CHAIN of small
    locks (every step must individually pass). Brute-force sampling
    opens the big lock eventually; it rarely opens all the small ones at
    once.

  - **Large-N result:** as N grows, ORM accuracy rises then bends DOWN
    (enough samples find its false positives); PRM keeps holding up, and
    its lead over ORM and majority-voting WIDENS. This is a statement
    about ERROR QUALITY (rare, hard-to-find false positives), not just
    average accuracy — exactly what a stopping signal needs.

  - **Free bonus:** a low pᵢ localizes the problem to step i. Credit
    assignment falls out of the product; the ORM can only say
    “something’s off somewhere.”

**Three sharp facts worth remembering**

  - **Length bias of the product \[ME\].** A long correct solution
    multiplies many numbers \< 1, so it scores LOWER than a short one —
    the score conflates length with correctness. Mostly washes out here
    (same problem), but in agents (trajectories from 3 to 40 steps) a
    naive product-score stop rule is biased toward stopping EARLY just
    because shorter = higher score. Trap to engineer around.

  - **ORM false-positive class.** A solution can reach the RIGHT answer
    via BROKEN reasoning (error cancels out). Auto-checking stamps it
    POSITIVE, so the ORM trains on broken reasoning labeled “good.”
    “Right for the wrong reasons” is invisible to outcome-checking and
    caught by process-checking. Deepest argument for PRMs.

  - **Recovery blindness \[ME\].** Because they never label steps AFTER
    an error, the PRM never sees examples of RECOVERING from a mistake —
    it implicitly assumes one wrong step = doomed. Fine for math; bad
    for agents, where recovery from a failed tool call is common. A PRM
    would want to condemn a trajectory that is about to fix itself.

  - **What this paper CANNOT show.** The generator is frozen, so
    best-of-N can only SELECT among sampled solutions, never CREATE a
    missing one. Therefore the paper is evidence that process
    supervision builds a better JUDGE (recognizer) — NOT that it makes a
    model GENERATE better reasoning. Recognizing ≠ producing. (Good
    news: judging is exactly my use case.)

**§3 Large-scale comparison — how it is measured & the honesty lesson**

  - **Evaluation instrument (reuse this):** best-of-N accuracy plotted
    against N. N is really a COMPUTE axis, so it is a cost-vs-accuracy
    curve. This is the standard way to evaluate a stopping/selection
    method — I will use the same plot.

  - **Three contenders:** PRM (product/min of step scores) \> ORM (one
    outcome number) \> Majority voting. Ordering holds and PRM’s lead
    WIDENS with N. Best PRM ≈ 78% on MATH-500.

  - **Majority voting = self-consistency \[baseline to beat\].** No
    reward model at all: sample N, take the most COMMON final answer.
    Free and strong. It keeps only the final answer and discards the
    reasoning, so it cannot exploit process quality. Beating it is what
    justifies training a reward model in the first place.

  - **Best-case demo ≠ controlled ablation \[ME\].** The large-scale PRM
    vs ORM comparison is NOT controlled — PRM used human +
    active-learning data, ORM used uniform auto-labeled data, so they
    differ in more than process-vs-outcome. It shows “each method at its
    best,” not a clean causal claim. The controlled comparison is
    deferred to §4. Lesson for my own experiments: keep impressive demos
    and controlled ablations in separate buckets.

**§4 Controlled comparison + active learning (resolves the §3
confound)**

  - **Synthetic supervision trick \[steal this\].** Human step-labels
    are too expensive to re-collect for every experiment. So they use
    the big human-trained PRM as an AUTOMATIC stand-in labeler → cheap,
    unlimited labels → many tightly-controlled runs. Supervising signal
    comes from a model, not a person.

  - **Controlled result.** Now both reward models train on the SAME
    solutions; only outcome-vs-process differs. Process supervision
    still wins and the gap WIDENS with more data. This is the clean
    confirmation Figure 3 could not give — process itself is the cause,
    not the data selection.

  - **Active learning, now isolated.** Choosing WHICH solutions to label
    by surfacing “convincing wrong-answers” (model scores high but
    answer is wrong) is ≈2.6× more label-efficient than uniform
    sampling. The §3 confound, turned into a measured lever.

  - **Caveat.** Synthetic-supervision results are only valid relative to
    the big PRM treated as ground truth — it is not perfect, so these
    are method-vs-method comparisons, not method-vs-truth.

  - **\[ME\]** When I hand-label KG-verification trajectories, spend the
    budget on convincing-but-wrong trajectories (near-misses at the
    model’s decision boundary), not random ones — far more signal per
    label. And consider a strong verifier/oracle as a synthetic labeler
    to scale my own ablations cheaply.

**§5 OOD generalization + §6 Discussion**

  - **OOD test (the honest generalization check).** PRM keeps its
    advantage on FRESH, held-out problems outside the training
    distribution → it learned transferable reasoning quality, not
    MATH-specific memorization. \[ME\] Test my stop-policy on held-out
    TASK FAMILIES / distribution shift, not just a held-out split — a
    controller can cheat via dataset shortcuts.

  - **Credit assignment.** Process feedback says WHERE it went wrong (a
    step), not just THAT it did. A localized signal is easier to learn
    from than one bit spread over 40 steps.

  - **No alignment tax (the surprising result).** Usually
    safety/interpretability COSTS performance. Here process supervision
    is BOTH more accurate AND more aligned — it rewards human-endorsed
    step-by-step reasoning, not the answer by any route. A “negative
    alignment tax.” Rare.

  - **Test-time compute.** A good verifier converts more inference
    (bigger N) into more accuracy. This is the paradigm my whole project
    lives in — a stopping controller is a test-time COMPUTE ALLOCATOR.

  - **Critical caveat \[HYP\].** The alignment benefit is PARTIAL:
    process supervision curbs outcome-style reward hacking but does NOT
    close the premise blind spot (locally-valid reasoning from an
    ungrounded premise still scores high). So “more aligned” is true AND
    confident-wrong stopping survives it — the gap my exogenous verifier
    is meant to fill.

**Paper 1 — one-page synthesis (professor-facing)**

**Core idea (one sentence):** Supervising every reasoning STEP with
human labels yields a reward model that judges solutions far better than
one supervised only on the final ANSWER — with no performance cost and a
gain in alignment.

**What the model uses:** the step-by-step text; outputs P(step correct)
per step, scored by product/min. It JUDGES, does not generate; sees no
ground-truth answer at inference.

**Assumptions (where it breaks):** (1) steps cleanly separable; (2) step
correctness is cheaply human-judgeable — false for agent tool calls; (3)
first error dooms the solution — no recovery; (4) step-correctness
independence (the product).

**Fails when:** labels are expensive / not human-judgeable; solutions
vary in length (length bias); a trajectory recovers from an early error
(recovery-blind); reasoning is locally valid from an ungrounded premise
(premise blind spot = root of confident-wrong stopping). Fundamentally
it is a BACKWARD-looking judge, never a FORWARD-looking stopping signal.

**Authors’ acknowledged limit:** cost/scalability of human process
labels; the large-scale comparison is confounded (hence §4).

**3c. Paper 2 — CaRT: Teaching LLM Agents to Know When They Know
Enough**

Liu, Qu, Schneider, Singh, Kumar (CMU, 2025). arXiv:2510.08517. The
learned STOP-DECISION layer — the middle tier of my project stack. Uses
Qwen models (matches my setup).

**Big picture**

  - **Problem:** multi-round info-gathering agent must decide WHEN to
    stop gathering and commit. Stop too early → fail on incomplete info;
    stop too late → waste compute AND get derailed (extra context lets a
    transformer latch onto spurious detail). This is the FORWARD-looking
    stopping question a PRM cannot answer.

  - **Why prior work fails:** (1) classical optimal-stopping needs an
    explicit value fn + known dynamics — too rigid for open-ended LLM
    tasks; (2) off-the-shelf LLMs can’t predict their own success or
    explore well; (3) length penalties don’t generalize OOD; (4) naive
    SFT on termination labels learns a SPURIOUS SHORTCUT — “stop when
    the dialogue is long / last utterance sounds confident” — not real
    info-sufficiency. (4) is the same shortcut/held-out-task-family trap
    + the length-bias theme from Paper 1.

**Objective (Eq 1):** max over π of E\[ Σ γ^t · 1{terminate at t} · r(x,
y\_t) \]. Reward r (answer quality) is collected ONLY at the terminate
step; γ\<1 discounts later stops. Plain words: stop where the answer is
good but as early as possible; γ is the cost of compute. Needs r(x,y\_t)
= success-if-I-stop-now, which is UNAVAILABLE at deployment → CaRT must
LEARN to approximate the decision, not compute it online.

**\[ME\] The sentence that matters most:** CaRT learns an IMPLICIT /
“verbalized” value function (the model reasons in words), and the
authors explicitly list EXPLICIT VALUE ESTIMATION as missing future
work. That gap = Proposal 1: I supply the explicit value (AgentPRM
promise/progress). CaRT also has NO external verifier → still exposed to
confident-wrong stopping → my verifier gate is the other addition.

**4. Implications for Proposal 1 (running list)**

  - Do NOT use a raw PRM score as the stop rule — pair it with an
    exogenous verifier (start: knowledge-graph fact verification) whose
    errors are independent of the agent’s.

  - Handle the length bias: a stopping signal must not secretly reward
    shorter trajectories. Normalize or use a value estimate, not a raw
    product.

  - Handle recovery: the value/stop signal must allow a trajectory to be
    “temporarily wrong then repaired.” Label design must not stop at
    first error the way PRM800K does.

  - Aim for conditional calibration on the stopped subpopulation, not
    just marginal calibration.

**4b. Research perspective — how Paper 1 maps to my project**

**Role of this paper:** FOUNDATIONAL, not central. It gives vocabulary +
tooling; the artifact it builds (human-labeled backward-looking math
PRM) is NOT what I deploy.

**Will implement (the ideas):** step/trajectory scorer — but via
AgentPRM promise/progress (MC rollouts), not PRM800K humans · best-of-N
cost/accuracy curves in eval · active-learning data selection aimed at
my false-confident stops · optionally a verifier-as-synthetic-labeler to
scale ablations.

**Understand but NOT implement:** the PRM800K human-labeling pipeline
(too costly; steps not cheaply human-judgeable for agents) · the raw
product/min scoring (I need a learned, length-debiased value) ·
GPT-4-scale generator training (I use a fixed Qwen).

**Three-layer separation (keep sharp):**

  - **Established:** a PRM is a BACKWARD-looking validity check (“did a
    step break?”). Blind to ungrounded premises, recovery, and forward
    value.

  - **My proposal:** AgentPRM value (forward signal) + CaRT mechanism
    (stop decision) + external KG verifier (must sign off before
    terminating) — assembled into one termination framework not yet
    evaluated together.

  - **Possible novel contribution:** a PRM-style score can NEVER be a
    safe stop rule alone — “stop when score \> τ” selects for its false
    positives (confident-wrong stopping). Fix = an EXOGENOUS verifier
    with errors independent of the agent’s, used to CALIBRATE the stop
    threshold CONDITIONAL on the stopped trajectories. This paper sets
    up this gap but cannot solve it → that is what makes it mine.

**Extension directions (novel-yet-feasible):** (1) verifier-calibrated
stopping \[core, most defensible\]; (2) recovery-aware value \[drop
“first error dooms”\]; (3) length-debiased process value
\[infrastructure for (1)\].

**5. Open threads / to revisit**

  - How exactly does CaRT generate counterfactual stop/continue pairs,
    and why does it call itself lacking an explicit value estimate?

  - AgentPRM’s “promise” vs “progress” — can they estimate the benefit
    of one more step? (This is meant to fill CaRT’s gap.)

  - Still to teach from Paper 1: §3 large-scale comparison figures, §4
    active learning, §5 OOD generalization, §6 discussion (alignment
    argument).
