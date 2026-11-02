# Native Mac review — 2 November 2026

Claude's reported replay results reproduce on the Mac. All 22 bridge/adapter tests pass, 971 failed decisions were checked, all 2,095 source-history files remain unchanged, and replay totals match exactly. Maximum score difference: 2.220446049250313e-16. No model was retrained or deployed.

## What the results mean

The text inputs improved the external-source development prediction score, but they do not clearly improve the conservative token-saving tradeoff on these VerilogEval development histories. Prediction error and safe stopping are different measurements.

| Cutoff | History: saved / kept | History + text: saved / kept |
|---|---|---|
| 0.01 | 1.94% / 79/80 | 0.26% / 80/80 |
| 0.1 | 56.58% / 76/80 | 55.88% / 76/80 |
| 0.2 | 59.09% / 74/80 | 57.45% / 76/80 |
| 0.5 | 64.88% / 68/80 | 68.07% / 68/80 |

The cutoff grid was fixed for this comparison, but these histories were already used in development. No cutoff is selected here. The 80 successful runs are four repeats of the same 20 solved tasks among 30 tasks, not 80 independent problems.

## Corrections to the handoff

- It is incorrect that text always saves the same or fewer tokens at every cutoff: at 0.5 it saves 68.07% versus 64.88%, with 12 lost successes for each. At 0.75 it also saves more, but changes which successful runs are lost. The narrower conclusion is that the text model does not clearly improve the low-loss tradeoff, not that there is no benefit anywhere.
- Savings increase as the cutoff rises, while tokens spent and successes retained decrease. The delivered README sentence saying savings never increase is reversed; the actual replay code checks tokens spent correctly.
- A few hundredths of score difference can change stopping. We cannot infer from that alone whether the text model ranks all decisions better. Its secondary all-cutoff frontier was examined on these same histories, so it is exploratory.
- The inherited runner hardcodes a Linux/cloud description in cost.json. The rerun numeric timings were measured on this Mac. cost_native_mac.json supplies corrected metadata, and the raw runner output is preserved.

At cutoff 0.1, both models keep 76/80 successes; all four lost successes are repeats of Prob079_fsm3onehot, which eventually succeeds late. The existing saturation(5) rule keeps 71/80 and saves 56.84%. These are development observations, not evidence validating a safe deployment cutoff.

The training target is formal-gated success on combinational external tasks; this replay scores default VerilogEval testbench success with a different task mix. More data did not automatically improve transfer: the older B1–B5 history model had a better zero-loss point on this development set. Keep that earlier model for comparisons.

Next: investigate the late-success task and the success-definition/task-mix mismatch before making further architecture changes or selecting a controller. Preserve a genuinely unused evaluation set for the final comparison.

No new model calls, checker calls, jobs, fits, commits or pushes were made. Sources, trained artifacts and Claude's delivered result folder are preserved.
