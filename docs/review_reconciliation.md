# Reconciling the two literature reviews (Gemini Deep Research vs Claude Code)

*Compiled 2026-09-02. Companion to `docs/literature_review.md`.*

Two independent reviews were run. This document (1) verifies their citations, (2) resolves where
they disagree, and (3) records a **new empirical finding from our own trajectory data** that
overrides part of what both reviews recommended.

---

## 1. Citation verification

Every paper Gemini described in depth was checked against arXiv/publisher records.

**Finding: the papers are real; most of Gemini's arXiv IDs are not.**

| Paper | Gemini's ID | Verified ID | Content accurate? |
|---|---|---|---|
| AgentPRM (promise/progress) | 2511.08325 | **2511.08325 ✅** | **Yes** — TD+GAE labelling, 8× compute efficiency, Fudan/Ant Group, Nov 2025 |
| Location is Key (LiK) | 2409.15186 | **2409.15186 ✅** | Yes — 93.3% loc pass@1; repair 40.4→58.9%; testbench-free |
| Why Retrying Fails (CCRM) | 2405.08563 ❌ | **2605.08563** | Yes — R1–R5 incl. cascade-overhead + clean-restart dominance; SWE-bench fit err <0.001 |
| Veri-Sure | 2405.16731 ❌ / 2601.19747 | **2601.19747** | Yes — contract-aware, temporal tracing, dependency slicing. **Code: github.com/xyjoey/Veri-Sure** |
| CVDP | 2406.14074 ❌ | **2506.14074** | Yes — 783 problems, agentic + non-agentic, `nvidia/cvdp-benchmark-dataset` |
| SynthFix | 2402.08998 ❌ | **2604.17184** | Yes — router picks SFT vs RFT on AST complexity / CFG depth / code length. **Code: github.com/CoderDoge1108/SynthFix** |
| CNFL | 2402.08998 ❌ | **not arXiv** — MDPI *Appl. Sci.*, doi:10.3390/app16094416 | Yes — naturalness-weighted coverage matrix; +60.8%/56.8% Top-1 on Jaccard/Ochiai |
| HyDRA | none given | **2605.17106** | Yes — ModernBERT, K=4 sigmoid heads, 50,159 Copilot labels, 54.1% cost saving |
| HDLFORGE | 2405.16731 ❌ | **2603.04646** | **No — Gemini describes it wrongly** (see §2) |

`arXiv:2405.16731` was assigned to **four** different papers; `2402.08998` to two. Gemini gave
Veri-Sure two conflicting IDs in its own output. Its entire bibliography is authored "Anonymous."

> **Rule going forward: Gemini's prose may be used as a lead. Not one of its IDs enters a document
> without independent verification.**

---

## 2. Where the two reviews disagree — and who is right

**(a) HDLFORGE.** Gemini calls it a fixed sequence doing BMC micro-tests and does not treat it as a
novelty threat. Claude Code calls it a *learned* L2-regularised logistic escalation score over five
signals. **Claude Code is right** (verified independently). This is the single most consequential
disagreement: HDLFORGE is the nearest prior work and Gemini misses it entirely.

**(b) Novelty verdict.** Gemini: clean gap. Claude Code: narrower, three-axis conjunction
(learned selection × heterogeneous repair actions × cost-per-solved). **Claude Code's is the honest
one** and is what we defend.

**(c) SBFL.** Gemini recommends Ochiai over a Verilator coverage matrix. Claude Code says classic
SBFL doesn't port because we have one failing trace, not a coverage matrix over many tests.
**Claude Code is right, and §3 shows why it doesn't matter.**

**(d) Baselines.** Gemini adds fixed-sequential-ladder, random-rung, and rung-only ablations.
**Gemini is right and Claude Code's list is incomplete without them** — these are what isolate the
*learned* part of the contribution from the *ladder*. Adopt.

**Net: Claude Code is the primary document. Gemini contributes the router framing, the
SynthFix/HyDRA/E-APR precedents, and the ablation set.**

---

## 3. What our own data says (new — overrides both reviews)

Both reviews recommended building localization infrastructure. **We already have it and never
parsed it.**

### 3.1 The VerilogEval testbenches already emit per-signal localization

Every one of the 156 testbenches prints, per output signal:

```
Hint: Output 'q' has 73 mismatches. First mismatch occurred at time 40.
Hint: Your reset should be asynchronous, but doesn't appear to be.
```

This is the **earliest-divergence-time + diverging-signal** artifact that Veri-Sure and VeriPilot
build multi-agent pipelines to compute. It is free. **3,734 of 6,313 existing trajectory records
already contain it.** It reaches the prompt (inside the 40-line cap) but is never extracted as a
feature, and the 0/143 localization result says the model does not act on it.

### 3.2 Failure-location stability does NOT transfer

HDLFORGE's headline feature, measured on our multi-trial runs:

| Trial-to-trial behaviour | n | eventually solved |
|---|---|---|
| diverging signal + time **identical** | 481 | 29 (**6.0%**) |
| diverging signal or time **changed** | 364 | 21 (**5.8%**) |

**No signal.** Both reviews recommended adopting this feature; our data says don't. This is a
publishable negative result about a 7B model on VerilogEval.

### 3.3 First-divergence *time* IS strongly predictive

| Trial-1 first divergence | n | eventually solved |
|---|---|---|
| early (0 < t ≤ 50) | 508 | 46 (**9.1%**) |
| mid (50 < t ≤ 500) | 181 | 51 (**28.2%**) |

**3.1× separation** — early divergence means a structural/reset bug the 7B model rarely recovers
from; late divergence means a corner case it often can. Mismatch *fraction* is weaker and
non-monotonic (peaks at 19.6% in the 25–60% band).

Neither review proposed this feature. It is the strongest cheap predictor found so far and costs
zero GPU time to extract.

**Caveats:** correlational; pooled across arms and seeds, so "eventually solved" is partly a
property of the arm; needs a per-arm, per-seed replication and a proper held-out split before it
goes in a paper.

---

## 4. Verdict — adopt / defer / reject

### Adopt now (no GPU time)

1. **Parse the `Hint:` lines into structured features.** Diverging signal set, first-divergence
   time per signal, mismatch fraction, and the semantic hints ("reset should be synchronous" —
   245 occurrences; "reset doesn't seem to be working" — 222). Retroactive over all 6,313 records.
2. **First-divergence-time bucket as a value-model feature** (§3.3).
3. **Gemini's ablation set** as baselines: fixed sequential ladder, random rung policy, rung-0-only,
   rung-1-only — alongside stop-on-repeat and HDLFORGE's logistic score.
4. **AgentPRM's promise/progress formulation** (2511.08325) as the value model's target definition:
   promise = Q(s,a) = P(eventual solve); progress = advantage A(s,a) = Q − V. TD+GAE labelling is
   more sample-efficient than MC rollouts — this matters, we have ~1,900 trajectories, not millions.
5. **"Learned router" framing** for the write-up, citing RouteLLM (2406.18665), HyDRA (2605.17106),
   SynthFix (2604.17184), E-APR. Our axis: routes **repair strategies**, not models or training modes.

### Defer

6. **A localization rung** — justified by LiK's +18.5 pp, but build it on the free Hint lines first
   and only escalate to VerilogCoder's AST tracer if that is insufficient.
7. **Veri-Sure's structured design contract** (code is public) — a cleaner memory record than
   Reflexion-style prose, and converges with MechMem-RTL's finding.

### Reject

8. **SBFL / Ochiai / CNFL.** Requires a coverage matrix over many pass/fail tests. We have one
   testbench producing one aggregate count. Porting it means instrumenting Verilator and
   partitioning the stimulus — weeks of work for a signal the Hint lines give us free.
9. **Failure-location stability as a feature** — measured null (§3.2).
10. **Every arXiv ID Gemini supplied.**

---

## 5. Positioning statement (draft)

> We study **which repair strategy an LLM agent should try next, and when it should stop**, in an
> RTL debugging loop where correctness is objectively checkable by simulation. Prior RTL repair
> systems fix the pipeline (RTLFixer, MEIC, VerilogCoder, VeriPilot, Veri-Sure) or, in the single
> learned case, escalate between *models* on a five-feature linear score (HDLFORGE). Prior learned
> routers select among *models* (RouteLLM, HyDRA) or *training modes* (SynthFix). We instead train a
> value model on repair-loop trajectories to route among **structurally distinct, separately
> published repair strategies**, and to issue the stop decision, optimising **tokens per solved
> problem** — a metric the RTL repair literature does not report. Our controller must beat a free
> stop-on-repeat hash rule that already saves 53% of compute at zero solve-rate cost.
