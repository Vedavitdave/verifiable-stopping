# Interpretation of Yan Rui's reply and comparison conditions — 2026-10-28

User relayed: "Try all and put results side by side / As long as doesn't mess up ur setup".
This is an interpretation and experiment plan, not a claim that any new benchmark condition has run.

## Preserve the setup

Keep default VerilogEval checker, prompts, repair ladder, stop slot and original outputs unchanged. New behavior must be opt-in and separately versioned. Use new output folders. No training, feature selection or threshold selection on reserved evaluation problems. No new benchmark task access, NSCC submission, install, commit or push in this step.

## Compare information separately from checking policy

A. **Predictor input comparison (local development):** fixed B1–B5 data and formal-gated target; same task weights, source-family held-out folds and fixed GBT settings. Three arms: 15 history inputs; those + 3 basic simulation inputs; those + 4 formal inputs. Language-rejection fields excluded from all. Include checked-only and exclusion sensitivities. This isolates input information, not a new checker or success definition. Run output: results/gbt/checker-information-b1-b5-2026-10-28-r1.

B. **Standard VerilogEval condition:** official testbench success; compatible history/history+simulation predictors. Formal inputs absent, never fabricated as actual check results. Existing full-budget subset30 histories support development replay only. Candidate cutoff 0.01 is development-selected, not an already validated safe policy.

C. **Matched supported-subset comparison:** qualify a combinational subset BEFORE using model outcomes to choose tasks. Record every exclusion and formal UNKNOWN separately. On the exact same tasks/model/repair budget/seeds, compare standard testbench checking with the opt-in formal condition. Report both testbench success and formal confirmation where measured, and cost of every formal call. Do not compare this subset's solve percentage directly against the full benchmark's percentage as evidence that Yosys helps.

To isolate input features on that subset, collect formal observations in shadow mode: no formal-derived repair feedback, gate halt, candidate score or action change, and retain testbench success as the stopping contract for all input arms. The formal-input predictor then gets additional observations at failed-candidate decision points; the other predictors do not. This is distinct from a formal SUCCESS GATE, which changes when a repair run ends and may change feedback. Separate those conditions rather than attributing the whole change to the GBT.

D. **Training-target comparison (not implemented in this step):** simulation-tested continuation success versus simulation+formal success. Derived labels must have a separate manifest, full provenance and explicit contract. Never overwrite original labels or recategorise an UNKNOWN as functional failure. Any simulation-only counterfactual must end at the FIRST simulation pass and cannot use states after that point. Language-check policy must be stated separately; dropping the formal gate does not automatically remove pilot language restrictions. Check whether pre-pass feedback/policy changed before treating a recorded trajectory as the alternative policy.

## Initial data limitation

B1–B5 have zero formal-reject events across all five reports. Formal-rejection flags/counts therefore cannot demonstrate a benefit here. Other formal inputs (unknown status or counterexample-output-bit fraction) may vary; audit them explicitly. Keep formal-gated and simulation targets distinct even if most observed final verdicts agree. B1 has one unresolved run; the current formal-target fit censors its states.

## Decision and reporting discipline

Show aligned rows with inputs, training target, runtime checker, task scope, split and stopping cutoff. Report token use, model/checker wall time, successes retained/lost, unknowns, and task IDs affected. A feature-comparison predictive score is not a token-saving result. Development comparisons do not count as reserved evaluation. No performance claim from a feature with no measured variation. Avoid task-specific fixes based on the two already inspected early-stop failures.

## Local work now

Run panel A with fixed settings and save all three artifacts/predictions. Prepare panels B/C as isolated opt-in development work before any benchmark run. Continue packaging/qualifying B6 separately under the existing collection contract; the source-qualification reports are not new repair data or a trained controller.
