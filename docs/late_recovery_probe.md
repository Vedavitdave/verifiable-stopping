# Small late-recovery probe — proposed, 2 November 2026

Status: offline verification complete; collection plan only. No runner, job, model call or fitting has been started.

## Why this experiment

Across the current 43 external-task runs, all 22 verified successes occurred by attempt 8. Fifteen successful runs supplied failed-attempt training states; seven successes were immediate. The fitting dataset contains 434 labelled states from 35 histories, including 220 states after attempt 8, all negative, from 20 capped tasks. These are 20 correlated histories, not 220 independent trials.

This is evidence of missing late-success examples in our collected sample. It does not prove late recovery is impossible or establish the sole reason the GBT stops early. Feature importance describes model splits; changing a token count while holding everything else fixed is a diagnostic, potentially unrealistic input combination, not a causal experiment.

## Development-repeat correction

All four development repeats used base seed 0. Nineteen of 30 tasks have byte-identical full candidate sequences in every repeat. Prob079 has FOUR distinct complete sequences, both before and after code normalization, with successes at 18/18/19/18. Its substantial shared candidates do not justify the claim of two independent runs.

sequence_grouped_replay.json groups complete normalized candidate sequences separately within each problem. It reports both any-loss and all-loss counts when identical-code groups have different stopping outcomes. It does not choose an arbitrary representative or describe sequence groups as independent experiments. Raw token accounting stays over all four actual runs; grouped diagnostics do not invent a new aggregate token-savings rate.

No observed label flips from the formal success gate in the labelled external data does not establish that the target mismatch is irrelevant to transfer. Unsupported cases were censored and the gate affects the repair process. Keep this limitation.

## Proposed task sample

Purposeful diagnostic sample, chosen after inspecting existing external outcomes and checker telemetry. It is not a random or representative estimate of all tasks. Keep these selection reasons visible.

| Task | Project/family | Reason | Old run tokens |
|---|---|---|---:|
| c906_booth_code33 | openc906 / T-Head | Sampled near miss; no language rejection or truncated generation | 82,661 |
| uhd_float_to_fixed | UHD / Ettus | Different family with sampled near miss; no language rejection or truncation | 85,632 |
| ot_hamming_enc22 | OpenTitan | Coding task; no language rejection or truncation | 106,936 |
| cvw_comparator16 | CVW | Comparison task; no truncation, two language rejections | 65,476 |

Sampled mismatch fractions have different denominators and test distributions across tasks: they are not distances from correct code. The first two are selected because their own tests exposed relatively few mismatches, not because they are proved nearly correct.

Exclude qadd from this probe because of its earlier description ambiguity. Exclude the repeatedly truncated decoder and language-dominated histories from this initial probe; their bottlenecks need separate treatment. This is a scope decision, not deletion of their training data.

## Frozen run settings

Use each task's exact existing package, description, test vectors, reference, gate/checker settings and model digest. Pin the eventual launch commit and all inputs before any model call. Verify original task manifest hashes against proposed_tasks.json and the B7 dataset manifest.

- Four tasks, base seeds 1 and 2: eight NEW complete runs, fresh folders only.
- Existing seed scheme v2 and existing baseline repair ladder.
- Initial temperature 0 and all later temperatures/actions unchanged. Changing a seed at temperature 0 need not change the initial answer. Audit actual derived seeds and the later nonzero-temperature actions.
- No learned stopping; fixed/hard cap 20 candidates. Success, checker-unknown halts and any existing action exhaustion retain their normal handling.
- Same model and 2048-token output limit; no tool or prompt changes.
- No VerilogEval/CVDP/ResBench examples enter collection or fitting.

The runner must support seeds 1/2 explicitly and be tested; do not reuse a seed-0 batch lock while silently overriding its settings. Give the probe a distinct batch contract/config identity while retaining the existing success and checker contracts.

## Two operational stages

Stage A: one seed-1 run for each task (four runs). Before Stage B, audit completion/halting records, package and commit pins, actual seed provenance, output truncation, and candidate hashes.

Do not decide Stage B based on whether Stage A succeeded. Continue to seed 2 only if the operational audit passes and at least two tasks show some candidate-sequence divergence from their original seed-0 run. If not, report the lack of diversity and review how randomness reaches the existing actions; do not silently raise temperature or repeatedly search seeds until success occurs. An expected unresolved outcome is reported and censored; a tool/configuration fault requires review.

Stage B: the same four tasks at seed 2, unchanged settings. Preserve every attempted run, including unresolved, interrupted and duplicate histories.

## Outcomes fixed before collection

Primary: number of NEW runs first achieving verified success at attempts 9–20. Report numerator and denominator over all attempted runs, plus a separate count among runs that actually reached attempt 9. Report tasks and source families involved. This small selected sample cannot estimate a general late-recovery rate.

Secondary: success after more than 30,000 tokens were ALREADY spent at the preceding failed-decision state. Do not include the successful generation's tokens in that threshold. Also report solve attempt, total tokens, checker time, model time, language rejects, output truncations and unknown halts.

Diversity: compare complete sequences with seed 0 and each other, record overlap and duplicate sequences, and verify changed derived seeds for corresponding action invocations. Different seeds or different code alone do not prove statistical independence.

If there are no late successes, conclude only that this bounded probe found none. Do not automatically endorse stopping or relax the required success-retention target. Rare late successes have value depending on the research objective and accepted token/success tradeoff.

If there are late successes, do not immediately tune a cutoff or claim success. Audit the records, rebuild the adapter, and propose the same fixed GBT comparison with task-balanced weighting across repeat runs. Keep all runs and states of each source family in the same held-out group; handle duplicate states and conflicting empirical labels explicitly. Extra seeds add trajectories, not new independent tasks or families.

Do not stop at attempt 8 based on the existing model: that would prevent observing the event this experiment measures. The cap of 20 means the probe says nothing about recovery after attempt 20.

## Cost and launch work

Two repeats of the four original token totals project 681,410 tokens (about 0.68M); Stage A projects 340,705. This is an extrapolation, not a hard bound. New histories may cost more or solve earlier. Do not promise a GPU duration from these token counts alone.

Before submission: implement a small separately tested runner/config, pin code and packages, validate seed provenance offline, rehearse immutable output handling and adapter ingestion, and prepare a concrete reviewable transfer. No installation or model download is needed. This document does not submit a job or authorize a different model, policy or success definition.

## Evidence

verify.py, verified_counts.json, proposed_tasks.json, sequence_audit.json and sequence_grouped_replay.json. Earlier raw records, labels and trained artifacts were not edited.

## Stage A launch implementation

Prepared on branch late-recovery-a-launch, based on the B7 launch commit. Stage A is the only registered new batch, late_recovery_a, allowing seed 1 only. Stage B has no runner and cannot be automatically submitted. The four packages are byte-identical to their originally collected packages. The lock covers 24 files (20 package files and four source files); the input tar SHA-256 is 35b073d4cea16beb8aa9bcee34d678a1900b116c2291c11d2f2b3ee825f6cc43.

Mac real-tool package validation passes all four tasks: reference checks, one correct and three wrong controls per task, gate preflight and scripted loop/adapter. Targeted harness, default-record golden, seed, batch and runner checks pass. Legacy tests whose old package inputs are absent skip; this is not a full-suite claim.

The deployment uses a fresh verifiable-stopping-late-recovery-a checkout, reading B7 only as a code source. It never updates or resets earlier checkouts. RUN_NSCC verifies the transfer checksums, exact commit, tracked cleanliness and the 24 inputs before submission. A submission claim prevents retrying qsub after an ambiguous connection failure. NSCC then repeats its own tool/model/package preflight before the first live generation.

Build the transfer with deploy/late_recovery_a/make_transfer.sh. Run its generated UPLOAD_AND_RUN.sh on the Mac to authenticate and launch stage A. After completion, download results/ace/late_recovery_a from the new checkout. Review actual seed provenance and sequence diversity before preparing stage B.
