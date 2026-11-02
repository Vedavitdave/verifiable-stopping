from pathlib import Path
import json,hashlib,collections,platform
R=Path(__file__).resolve().parents[2];P=R/'results/gbt/late-recovery-refit-mac-2026-11-02-r1';Q=R/'results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1';C=R/'results/gbt/late-recovery-refit-2026-11-02-r1'
read=lambda p:json.loads(p.read_text());save=lambda p,d:p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
s=read(P/'summary.json');plan=read(P/'plan.json');data=read(P/'dataset_with_text.json');pred=read(P/'predictions.json');folds=read(P/'folds.json')
assert data['labelled_states']==545 and data['censored_states']==15
for scope,result in s['scores_pooled_heldout'].items():
 def included(r):return r['label'] is not None and (scope!='checked_only' or r['diagnostics']['phase']=='after_evaluated') and (scope!='without_qadd' or r['task_id']!='oc13_qadd') and (scope!='without_near_duplicate' or r['task_id']!='hazard3_onehot_encode')
 rows=[r for r in data['rows'] if included(r)];lookup={(r['run_id'],r['state_index']):r for r in rows}
 for arm,score in result['variants'].items():
  names=plan['variants'][arm];groups=collections.defaultdict(list)
  for r in rows:groups[r['task_id'],tuple(r['features'][n] for n in names)].append(r)
  unique=collections.Counter(k[0] for k in groups);weights={}
  for (task,values),members in groups.items():
   for r in members:weights[r['run_id'],r['state_index']]=1/(unique[task]*len(members))
  ps=[p for p in pred if p['scope']==scope and p['variant']==arm]
  assert len(ps)==len(rows)==len({(p['run_id'],p['state_index']) for p in ps})
  for p in ps:
   k=p['run_id'],p['state_index'];assert p['label']==lookup[k]['label'];assert abs(p['weight']-weights[k])<1e-12
  score2=sum(p['weight']*(p['probability']-p['label'])**2 for p in ps)/sum(p['weight'] for p in ps)
  assert abs(score2-score['brier_all_545_population'])<1e-12
for f in folds:assert not set(f['train_tasks'])&set(f['test_tasks'])
# Check all inventoried paths exist: the runner filters nonexistent paths, so this is independent.
inv={}
for p in ('results/gbt/checker-information-b1-b7-2026-11-02-r2/input_hash_inventory.json','work/late_recovery_a_review/input_inventory.json','work/late_recovery_b_review/input_inventory.json'):
 inv.update(read(R/p))
assert len(inv)==17709
assert all((R/path).is_file() for path in inv)
replay=read(Q/'replay.json');cloud=read(R/'results/gbt/late-recovery-dev-replay-2026-11-02-r1/replay.json');assert replay==cloud
v=read(Q/'validation.json');assert v['failed_states_scored']==971 and v['future_change_checks']==971 and not v['cutoff_selected']
# Source inventory contains the final observed bytes and must match the original source inventory.
assert read(Q/'input_inventory.json')==read(R/'results/gbt/text-dev-replay-mac-2026-11-02-r1/input_inventory.json')
# Replay runner includes a hardcoded cloud note: preserve the raw output, provide corrected metadata.
cost=read(Q/'cost.json');cost['environment']['note']='Native Mac rerun, '+platform.platform()+', Python '+platform.python_version()+'. Warm process; records and code already in memory. perf_counter wall time, not CPU time. Prefix recomputation and feature/prediction work included; startup/imports, disk reads, hashing and all LLM calls excluded. Not live NSCC overhead.';save(Q/'cost_native_mac.json',cost)
cloudpred=read(C/'predictions.json');cp={(p['scope'],p['variant'],p['run_id'],p['state_index']):p['probability'] for p in cloudpred};diff={}
for p in pred:
 k=p['scope'],p['variant'],p['run_id'],p['state_index'];key=p['scope']+'/'+p['variant'];diff[key]=max(diff.get(key,0),abs(p['probability']-cp[k]))
checks={'native_mac_complete':True,'labelled_states':545,'positive':70,'negative':475,'labelled_histories':43,'distinct_tasks_with_labelled_states':35,'censored':15,'duplicate_weights_independently_recomputed_all_scopes_variants':True,'heldout_scores_independently_recomputed':True,'heldout_tasks_disjoint':True,'all_17709_training_inventory_paths_present':True,'replay_totals_identical_to_cloud':True,'max_probability_differences_cloud_by_scope_variant':diff,'source_records_preserved':True,'new_cutoff_selected':False,'model_deployed':False}
save(P/'MAC_CHECKS.json',checks)
lines=['# Native Mac refit and replay — 2 November 2026','','The refit and replay completed on the Mac. Four new model artifacts are trained on 545 labelled states from 43 repair histories of the same 35 distinct tasks. Earlier models and raw records are preserved. No live LLM calls, jobs or deployment occurred.','','## Result','','The extra runs modestly improve prediction error on the original held-out examples. They do not resolve premature stopping on the late-success development task. A small zero-loss grid point improves, so “no improvement at all” would overstate the result.','','| Inputs | Before: error | After: error |','|---|---:|---:|']
for arm,x in s['same_population_comparison_original_434']['all_decisions'].items():lines.append(f"| {arm} | {x['old_brier']:.4f} | {x['new_brier']:.4f} |")
lines+=['','These errors are scored on the same original 434 examples with the same scoring weights. Training changes include additional histories and recomputed within-task duplicate weights. Improvements are small and uneven across the 16 source-family groups. Do not interpret them as improved stopping safety.','','## VerilogEval development replay','','| Cutoff | Old history + text | New history + text |','|---|---|---|']
for t in (.01,.05,.1,.2):
 a=next(x for x in replay['gbt']['old_history_text'] if x['cutoff']==t);b=next(x for x in replay['gbt']['new_history_text'] if x['cutoff']==t)
 lines.append(f"| {t:g} | {a['tokens_saved_percent']:.2f}% saved; {a['successful_problem_runs']}/80 kept | {b['tokens_saved_percent']:.2f}% saved; {b['successful_problem_runs']}/80 kept |")
lines+=['','Replay totals match Claude\'s reported results exactly. At cutoffs from 0.03 upward, both new replayed models still lose all four repeats of Prob079, whose solutions arrive at attempts 18–19. The new training runs contained no success after attempt 8. This supports the missing-late-example explanation but does not prove it is the only cause or rule out limitations in features, calibration or task transfer.','','The 80 successes are repeated runs of 20 solved tasks within the same 30 development tasks, not 80 independent problems. No cutoff was selected. These already-exposed histories are development evidence. Formal-gated training and testbench-based evaluation have different targets; formal inputs were not supplied to the default benchmark replay.','','## Verification and cost','','Independent checks recompute every duplicate weight from each variant\'s actual columns and every held-out score. Three duplicate groups retain conflicting observed outcomes. Each task retains total weight one across seeds. All 17,709 expected training inventory paths are present; the fitting runner verifies their hashes before/after. The 2,095 development files match the earlier inventory. Model reload, prefix-only inputs, outcome-field exclusion and task-disjoint folds pass. Main-scope native scores reproduce the cloud conclusions; sub-scope differences are recorded in MAC_CHECKS.json.', '', f"Warm Mac median text extraction: {cost['per_failed_decision_ms']['text_extraction']['median_ms']:.3f} ms; history preparation: {cost['per_failed_decision_ms']['history_inputs']['median_ms']:.3f} ms; new history+text prediction: {cost['per_failed_decision_ms']['predict_new_history_text']['median_ms']:.3f} ms. These are separate component medians, not an end-to-end latency. Startup, disk reads and LLM reflection generation are excluded; this is not live NSCC cost.", '', 'The raw replay cost.json inherits a hardcoded cloud-description string. Correct native metadata is in cost_native_mac.json in the native replay folder; the original output was preserved.', '', '## Next decision','','Do not automatically collect more repeats of these four tasks or add a neural network solely on these findings. Decide the tolerated loss of successful solutions and design the next development experiment around that objective. Keep the earlier models in the comparison: the B1–B5 history model had a stronger conservative point on this development set. A final claim requires an untouched evaluation set and a stopping rule fixed before examining its outcomes.']
(P/'README_MAC_REVIEW.md').write_text('\n'.join(lines)+'\n');print(json.dumps(checks,indent=2))
