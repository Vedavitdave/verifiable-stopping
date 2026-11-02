from pathlib import Path
import json,sys,hashlib,collections
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'verilog_eval_demo'));import stopping_dataset as S
B=R/'results/gbt/checker-information-b1-b7-2026-11-02-r2';OUT=Path(__file__).parent
read=lambda p:json.loads(p.read_text())
def save(n,x):(OUT/n).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
a_dir=R/'work/late_recovery_a_review';a=read(a_dir/'audit.json');b=read(OUT/'audit.json');assert a['verified'] and b['verified']
for path,h in read(a_dir/'input_inventory.json').items():assert sha(R/path)==h,path
roots=[R/'results/ace'/f'collection_b{i}'/(f'collection-b{i}-r2' if i==6 else f'collection-b{i}-r1')/'seed_0' for i in range(1,8)]
roots.extend([R/'results/ace/late_recovery_a/late-recovery-a-r1/seed_1',R/'results/ace/late_recovery_b/late-recovery-b-r1/seed_2'])
data=S.build(roots,read(B/'manifest.json'));old=read(B/'dataset_snapshot.json')
oldkeys={(r['run_id'],r['state_index']):r for r in old['rows']}
for r in data['rows']:
 k=r['run_id'],r['state_index']
 if k in oldkeys:
  o=oldkeys[k];assert r['features']==o['features'] and r['label']==o['label'] and r['censor_reason']==o['censor_reason']
assert data['labelled_states']==545 and data['censored_states']==15 and len(data['runs'])==51
save('pooled_dataset_unfitted.json',data)
new=[r for r in data['runs'] if r['run_id'].startswith(('seed_1/','seed_2/'))];rows=[r for r in data['rows'] if r['run_id'].startswith(('seed_1/','seed_2/'))]
tasks=['c906_booth_code33','uhd_float_to_fixed','ot_hamming_enc22','cvw_comparator16'];table=[];sequences={}
for task in tasks:
 item={'task':task,'seeds':{}}
 for seed in (0,1,2):
  run=next(r for r in data['runs'] if r['task_id']==task and r['base_seed']==seed)
  trajectory=next(rd/task/'trajectory.jsonl' for rd in roots if rd.name==f'seed_{seed}' and (rd/task/'trajectory.jsonl').exists())
  rs=[r for r in map(json.loads,trajectory.read_text().splitlines()) if r.get('record_type')=='iteration'];sequences[task,seed]=[r['candidate_hash_norm'] for r in rs]
  item['seeds'][str(seed)]={'terminal_class':run['terminal_class'],'candidates':run['candidates'],'tokens':run['cost']['model_tokens']}
 item['distinct_complete_candidate_sequences']=len({tuple(sequences[task,s]) for s in (0,1,2)})
 item['seed2_differs_from_seed1_within_shared_attempt_range']=any(x!=y for x,y in zip(sequences[task,1],sequences[task,2]));table.append(item)
late=[r for r in rows if r['state_index']>8];secondary=[]
for run in new:
 if run['terminal_class']=='success':
  last=max((r for r in rows if r['run_id']==run['run_id']),key=lambda r:r['state_index'])
  secondary.append({'run':run['run_id'],'solve_attempt':run['candidates'],'tokens_already_spent_at_last_failed_decision':last['features']['cumulative_tokens'],'above_30000_before_success':last['features']['cumulative_tokens']>30000})
summary={'stages_verified':True,'new_runs':8,'new_distinct_tasks':0,'task_families':4,'new_successes':sum(r['terminal_class']=='success' for r in new),'new_caps':sum(r['terminal_class']=='cap' for r in new),'new_late_successes_attempt9to20':sum(r['terminal_class']=='success' and r['candidates']>8 for r in new),'runs_reaching_attempt9':sum(r['candidates']>=9 for r in new),'new_late_states':len(late),'positive_new_late_states':sum(r['label'] for r in late),'new_labelled':len(rows),'new_positive':sum(r['label']==1 for r in rows),'new_negative':sum(r['label']==0 for r in rows),'new_tokens':sum(r['cost']['model_tokens'] for r in new),'pooled_labelled':data['labelled_states'],'pooled_positive':sum(r['label']==1 for r in data['rows']),'pooled_negative':sum(r['label']==0 for r in data['rows']),'pooled_censored':data['censored_states'],'pooled_labelled_histories':len({r['run_id'] for r in data['rows'] if r['label'] is not None}),'pooled_tasks_with_labelled_states':len({r['task_id'] for r in data['rows'] if r['label'] is not None}),'duplicate_numeric_state_groups':len(data['duplicate_state_groups']),'duplicate_numeric_groups_with_conflicting_labels':sum(g['conflicting_labels'] for g in data['duplicate_state_groups']),'secondary_token_threshold':secondary,'models_retrained':False,'current_models_training_rows':434}
save('combined_audit.json',summary);save('seed_comparison.json',table)
lines=['# Completed late-recovery probe — 2 November 2026','','Stage A (seed 1) and stage B (seed 2) are complete and verified. Both used the same four existing external tasks, pinned packages, model and repair/checker policies. The original seed-0 runs all hit the cap.','','| Task | Seed 0 | Seed 1 | Seed 2 |','|---|---|---|---|']
for t in table:
 values=[('Solved at '+str(t['seeds'][str(s)]['candidates'])) if t['seeds'][str(s)]['terminal_class']=='success' else 'Cap 20' for s in (0,1,2)]
 lines.append('| '+t['task']+' | '+' | '.join(values)+' |')
lines+=['','## Findings','','- Three of eight new runs succeeded, at attempts 5, 7 and 7. There were zero successes at attempts 9–20. Five runs reached attempt 9; none subsequently succeeded. These five histories cover only three distinct tasks and are not a large independent sample.', '- All four tasks have different complete candidate histories across seeds 0, 1 and 2. Seed 2 also differs from seed 1 within their shared attempt range. Recorded derived generation seeds recompute correctly. Different sequences do not establish statistical independence.', '- This supports the idea that one failed run is not a permanent negative label for a task. Labels describe what happened in that particular run. It does not provide the late-positive examples missing from the current training data.', '- No output truncations, unknown halts, task-identity/configuration problems or missing runs occurred in either new stage. All 119 new candidate files match recorded raw and normalized hashes; saved adapter rows rebuild identically.', '- Total cost: 453,152 tokens, 795.5 seconds of model time across the two stages. This is below the 681,410-token projection because some runs solved early. No general cost bound follows.', '', '## Data ready for a future fit','', 'The probe adds 111 labelled states: 16 positive, 95 negative. A separately rebuilt pooled dataset has 545 labelled states (70 positive, 475 negative) across 43 labelled histories of the same 35 distinct problems. Another 15 states remain censored. No earlier label or numeric feature value changed. Pooling recomputes per-task weights and duplicate-state diagnostics in this new derived file only.', '', f"Numeric duplicate-state groups: {len(data['duplicate_state_groups'])}; groups with conflicting labels: {summary['duplicate_numeric_groups_with_conflicting_labels']}. If fitting next, keep each related-source family together, give each task a fixed total weight across all its seeds, and handle duplicates explicitly. Different outcomes for identical observed states are possible because future samples differ; do not delete inconvenient outcomes.", '', '**The current GBT artifacts remain trained on 434 states. No retraining, cutoff selection, benchmark replay or model deployment was performed here.**', '', '## Interpretation and next step','', 'Do not expand automatically to all 20 capped tasks or declare early stopping safe from zero late successes in this small, deliberately selected probe. The probe did not fix the absence of late-positive training examples. A fixed-setting comparison with the 111 extra states is possible, but any improvement must be measured rather than assumed. Preserve VerilogEval as development/evaluation evidence; do not train on its late-success cases.', '', 'Evidence: audit.json, combined_audit.json, seed_comparison.json, seed_diversity.json, input_inventory.json, adapter_rebuilt.json and pooled_dataset_unfitted.json. Local downloads were inventoried; no independently supplied remote checksum inventories were available. Original raw records and existing model files were not edited.']
(OUT/'README.md').write_text('\n'.join(lines)+'\n');print(json.dumps(summary,indent=2))
