# Cold-start hypothesis — result

**The hypothesis is refuted in the form it was stated. A trivial warm-up generation does not
stabilise the pre-policy variation.** The pre-registered reading of this outcome
(`docs/warmstart_test_plan.md`) was "weakens sharply — fall back to choosing k".

**Setup.** NSCC job `20395296`, 15m39s, exit 0. One run of the frozen threshold-2 condition
(`subset30.json`, `qwen2.5-coder:7b`, seed 0, temperature 0.0, `saturation(N=5)`, hard cap 20,
`reset_after_no_improvement = 2`, seed scheme v2, schema v2), preceded by a single discarded
generation issued by `curl` before the harness started. Analyser confirmed all nine pinned
configuration fields identical across all four runs.

**The warm-up did fire, and did what it was supposed to:**

```
result : done_reason=stop eval_count=3 prompt_eval_count=34 total_duration_ms=9548
```

Three tokens in 9.5 s — that is the model loading. So the load happened during a throwaway call
rather than during the first measured candidate, which is exactly what the test intended.

---

## 1. The prediction failed

Predicted: the three unstable first candidates take the **warm** values. Observed: they took the
**cold** values, all three.

| problem | seed | original (warm) | rep_1 (cold) | rep_2 (warm) | **warm-start** |
|---|---|---|---|---|---|
| Prob028_m2014_q4a | 1892956305 | `5c1dd882` | `1cc98a28` | `5c1dd882` | **`1cc98a28`** |
| Prob086_lfsr5 | 1804699788 | `9a16123b` | `37db0667` | `9a16123b` | **`37db0667`** |
| Prob149_ece241_2013_q4 | 2123147346 | `c3a57999` | `3c0727c3` | `c3a57999` | **`3c0727c3`** |

The analyser's own check: **0/3 problems fit a clean cold/warm split** once the warm-start run is
included, down from 3/3 before it existed.

Overall first-candidate agreement is unchanged at **27/30**. The same three problems vary, and only
those three, now across six runs.

## 2. The warm-start run behaves like a cold run

| pair | identical throughout | diverge at iteration 1 |
|---|---|---|
| warm-start vs **rep_1** (cold) | **22/30** | **0** |
| warm-start vs original (warm) | 16/30 | 3 |
| warm-start vs rep_2 (warm) | 15/30 | 3 |

It is closer to the other cold run than any pair of same-state runs in the audit, and shares its
first candidates exactly. A 34-token prompt producing 3 tokens did not move the server into whatever
state the later runs are in.

## 3. The blocker is unchanged

| run | solved | candidates | tokens | tokens/solved |
|---|---|---|---|---|
| original `reset_after_2` | 17/30 | 131 | 358,433 | 21,084 |
| `rep_1` | 17/30 | 144 | 375,884 | 22,111 |
| `rep_2` | 16/30 | 136 | 347,547 | 21,722 |
| **warm-start** | **16/30** | 139 | 357,811 | 22,363 |

Solve count spread across four runs: **±1** (17, 17, 16, 16). Cost spread: 6%.

Solve sets: **14 solved in all four runs, 19 in at least one — still 5 unstable.** Exactly the same
five problems as before:

| problem | original | rep_1 | rep_2 | warm-start |
|---|---|---|---|---|
| Prob028_m2014_q4a | Y | Y | . | Y |
| Prob042_vector4 | . | Y | . | Y |
| Prob075_counter_2bc | Y | . | Y | . |
| Prob083_mt2015_q4b | Y | . | Y | . |
| Prob131_mt2015_q4 | . | Y | . | . |

**D-38 stands unchanged.** The warm-up neither lowered the noise floor nor changed which problems sit
on it.

## 4. One observation worth keeping

The instability is **concentrated, not diffuse**. Across four runs of the frozen condition, 25 of 30
problems are perfectly stable and the same 5 flip. Likewise exactly 3 first candidates vary, and they
are the same 3 every time. Whatever the cause, it attaches to specific problems rather than smearing
across the benchmark — which is why a per-problem repeat protocol is a reasonable way to absorb it.

## 5. What this does not rule out

The warm-up was **trivially small** — a 34-token prompt yielding 3 tokens, against real Verilog
prompts of 200–2,500 tokens producing up to 1,349. A representative-size warm-up might reach a server
state this one did not (KV-cache slot sizing, context-length allocation). That is a *refinement*, not
a rescue: it is a new hypothesis of the same shape as the one just refuted, and testing it costs
another job.

**Recommendation: stop here.** Two jobs have now been spent characterising a 10% pre-policy
disagreement rate that has not moved, on a cause that is in the inference stack and outside our
control. The measured floor is what matters for the research, and it is already measured. Chasing the
mechanism further is a systems investigation, not this project's contribution.

## Limitations

- **One warm-start run.** A single observation refutes the strong form of the hypothesis (which
  predicted a specific, visible change that did not occur) but does not characterise what the warm-up
  *does* do.
- Four observations of one condition, 30 problems, one model, greedy decoding. The floor is measured
  on this sample; it is not bounded.
- Prob089 failed here too, as expected — unpatched, as instructed (D-37).
- No claim of bit-level reproducibility is made, and none is supported.
