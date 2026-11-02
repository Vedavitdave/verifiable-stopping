# Meeting interpretation and restart — 2026-10-28

This is our interpretation of Vedavit's report of the meeting, not a verbatim record or supervisor-approved protocol.

## Meaning of the directions

1. **VerilogEval is the exam.** Continue learning from external-source repair histories. Reserve VerilogEval for testing whether a frozen stopping rule saves tokens while retaining successes. External held-out prediction scores are useful development diagnostics, not benchmark performance or evidence of useful stopping. Do not train on, select features from or pick stopping thresholds using the final evaluation problems. The user called it a training ground; confirm with Yan Rui that he means evaluation ground before any change to this separation.
2. **Asking for information is a distinct action.** A model may stop because it cannot repair its code, because the specification is incomplete, or because it wants clarification. These are different. An answerable clarification can be appropriate; it is not automatically a failure. Candidate study: classify explicit requests, ambiguity reports, unsupported self-reports and plain inability separately; compare continued autonomous repair with clarification under a fixed answer policy and cost budget. Existing runs have no controlled user-answer branch, so cannot establish whether asking improves outcomes. Do not relabel original runs or inject the requested answer into training features from future turns.
3. **Sources:** the user clarified the intended pair is OpenRTLSet and DeepCircuitX, not DeepRTL. They supply potential source tasks, not stopping labels. Verify origin, file licensing, dependencies, duplicate author/function families and benchmark overlap before packaging. Generated descriptions require checking against reference behavior.
4. **See what improves:** change one information source at a time: history; history plus simulation; history plus simulation plus formal. Use the same eligible rows and frozen splits for comparisons. Keep the post-compile-failure and post-language-reject cases visible. A changed score is a local diagnostic, not a VerilogEval claim. Inspect output truncation and repeated histories as possible causes of failure, not proof that a task is intrinsically unsolvable.
5. **See reasoning traces:** inspect stored reflection_raw / parsed diagnosis, proposed changes, candidate diffs and checker feedback. Ask whether the diagnosis is specific, correct, acted on and repeated. Written explanations are observable reports, not direct access to hidden reasoning. Only text available at the actual decision point may become a predictor input. Manual trace review is the next necessary step before defining reliable labels/features for requests for information.
6. **Words/code model:** current GBT consumes numbers, not raw source text. RNN reads a sequence in order; LSTM is an RNN with a learned memory mechanism; a Transformer relates different positions through attention. These are possible ways to encode code and explanations, not a required progression or evidence that they will beat trees. First compare a frozen pretrained text/code representation plus the same GBT against the numeric GBT, with grouped testing. Training a sequence model from scratch on a few hundred correlated states is not justified yet. No new neural model selected or installed.

## Work completed today

- Verified downloaded B5 against reviewed commit, package identity, saved reports and candidate hashes. Rebuilt all five batches' labels/features identically. Ran fixed GBT fits in results/gbt/exploratory-b1-b5-2026-10-28-r1; 328 labelled states from 28 tasks, 15 unresolved states excluded. Each task total weight one; related source families held out together; known Hazard3/Nyuzi OR-encoder near-duplicate grouped together and separately excluded in a sensitivity run. All 11,235 raw input files unchanged. No stopping rule deployed or VerilogEval run claimed.
- GBT scaffold unit tests: 5 passed in existing isolated environment.
- Multi-file extension remains in separate vs-multifile copy. 21 targeted tests passed on Mac with real Icarus/Yosys. Saved j80_jump_test validation report; correct control and three wrong controls all met expected outcomes. Hazard3 priority example is a tooling control, not a new collection task because it overlaps collected functions. Production packager was not modified.
- Downloaded first 20 OpenRTLSet rows, saved raw response and conservative screen. This is an access/schema probe, not a representative sample or usable-task count. Row-level upstream commit and file licence have not been established.
- Read DeepCircuitX public metadata at revision 0677711f32c8117c266feed7a96dd02bd8df01ab. Distribution currently exposes an annotation ZIP; no ZIP contents inspected or tasks qualified yet. GitBook direct fetch returned 403, but official documentation is readable through the web tool. Access is partial, not wholly blocked.
- Created trace_inventory.json: reflection-only phrase search is a preliminary screen, not a classifier and not proof of presence/absence of clarification behavior.

## Next concrete work

A. Benchmark bridge: inspect actual VerilogEval decision states and map training features to information available there. Formal reference-derived features must not silently be supplied where unavailable; use a compatible history/simulation arm. Record mismatch between formal-gated training targets and benchmark testbench success, and restrict combinational transfer claims accordingly. Existing evaluation plan has stale sections; reconcile with actual stopping_eval and termination code before freezing a development-only replay comparison. Pick thresholds on external/development data, then freeze before the reserved benchmark panel. Report tokens saved and successful repairs lost versus the matched reference policy; predictive score alone is insufficient.
B. Source work: reproducible bounded audit with recorded sampling before screening; trace promising OpenRTLSet rows to pinned upstream files, inspect DeepCircuitX archive/index and check overlap. No promise that every source row fits current combinational scope. Adopt multi-file change only after review/full regression; collect j80_jump_test with an appropriate next batch rather than presenting it as already run.
C. Text work: manually review a task-balanced sample of diagnoses and repair sequences, then define clarification/request annotation rules. Test a frozen text representation only after baseline benchmark compatibility is established. Keep original logs/labels intact.

No installation, remote job, commit or push occurred in this restart.

## Primary references checked
- VerilogEval: https://github.com/NVlabs/verilog-eval
- OpenRTLSet: https://huggingface.co/datasets/ESCAD/OpenRTLSet
- DeepCircuitX: https://zeju.gitbook.io/lcm-team/deepcircuitx/introduction-of-our-dataset
- LSTM: https://docs.pytorch.org/docs/stable/generated/torch.nn.LSTM.html
- Transformer: https://arxiv.org/abs/1706.03762
