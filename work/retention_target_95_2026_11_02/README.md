# Provisional 95% retention decision — 2 November 2026

The next useful step is a fixed prospective comparison, not more fitting on these development histories. Use 95% retention as a provisional working target, pending research-team agreement. It is not a literature standard or a safety guarantee.

## Existing development comparison

Pick the largest token saving among the PREVIOUSLY evaluated grid points retaining at least 76 of the 80 recorded successes. Break equal-saving ties by fewer inputs, then smaller cutoff. This selection rule and target were set after the curves had been seen, so the selection is development tuning.

| Trained model | Cutoff | Saved tokens | Successful runs kept |
|---|---:|---:|---:|
| B1-B5/repair_history | 0.05 | 53.59% | 76/80 |
| B1-B5/repair_history_tests | 0.05 | 47.18% | 76/80 |
| B1-B7+repeats/history | 0.2 | 57.86% | 76/80 |
| B1-B7+repeats/history_text | 0.2 | 57.86% | 76/80 |
| B1-B7/history | 0.15 | 57.50% | 76/80 |
| B1-B7/history_text | 0.2 | 57.45% | 76/80 |

Provisional candidate: **latest history-only GBT, cutoff 0.2**. It and latest history+text give identical total savings and success retention here; choose history for fewer inputs and no text-extraction work. The result is 57.86% token saving with 76/80 successful runs retained. All four lost runs are repeats of the same late-success task. These are four repeats of 30 problems, not 120 independent tasks. This is empirical development retention, not a confidence bound for future tasks.

The existing saturation(5) rule saves 56.84% but keeps 71/80 and misses the provisional target. Saturation(8), among the already explored simple rules, keeps 76/80 and saves 31.18%; include it as a retention-matched rule baseline alongside the frozen saturation(5) baseline. Do not claim the GBT beats every possible rule.

## Exposure limitation

An audit of existing folder names finds historical runs for all 156 VerilogEval problems under both results/reflexion_full and results/escalation. Thus the remaining 126 problems outside subset30 cannot be certified as untouched. This does not mean VerilogEval entered GBT fitting. It means a future full-VerilogEval result must be described as prospective evaluation after prior benchmark exposure, not an independent unseen-problem test.

No problem content or new outcomes were examined for this audit. A genuinely unseen-task claim needs a separately audited benchmark, such as an agreed subset of another evaluation-only source, or another justified held-out corpus. Do not silently relabel old tasks as clean. Audit compatibility before promising a new benchmark.

## Concrete implementation next

1. Add an opt-in learned stopping controller in an isolated launch checkout. Reuse the reviewed prefix-only history adapter and trusted pinned model. Preserve the default harness and testbench success rule. No formal input is supplied.
2. Test with scripted model outputs: pass priority, reflection already paid, exact feature parity to replay, model hash and contract refusal, no access to later records, repeated seed provenance, and recording feature/preparation/prediction cost. Confirm all prefix features can be obtained from the live context. LearnedPolicy is currently unimplemented; do not submit a job pretending the offline bridge is already live.
3. Freeze the generator/model digest, checker, action ladder, hard cap, candidate and cutoff in a run manifest before any new outcomes. Propose three matched base seeds (0, 1, 2), following D-43. A changed stopping decision may change inference-cache state; same seeds alone do not guarantee identical continuations.
4. First run a small declared development smoke test to verify live/offline agreement. It is a harness check, not final performance evidence. Never tune the cutoff on its losses while describing it as frozen evaluation.
5. Then run a prospective comparison on a declared task list: full-budget reference, saturation(5), retention-matched saturation(8), and the provisional GBT. Keep action/model/checker settings identical. Count successes and tokens by task and seed, controller overhead separately, unknowns/interrupted runs explicitly, and the pooled ratio of total tokens to total solves. Report whether 95% retention was achieved; do not adjust the cutoff after seeing results.

A full-budget reference plus offline replay supplies matched stopping counterfactuals within that reference, cheaply and with identical prefixes. A separate live GBT arm is still needed to measure actual controller behavior and runtime effects. Do not substitute replay for live evidence silently.

The final task list, execution budget and any new benchmark audit still need a concrete plan. This document does not launch experiments, reserve tasks, train a model, commit or deploy. The candidate remains provisional until the research objective is agreed.
