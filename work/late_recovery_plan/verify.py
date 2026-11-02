from pathlib import Path
import json,sys,hashlib,collections
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'work/benchmark_bridge'));import full_budget as F,replay as B
BASE=R/'results/gbt/checker-information-b1-b7-2026-11-02-r2';OUT=Path(__file__).parent
read=lambda p:json.loads(p.read_text());save=lambda n,x:(OUT/n).write_text(json.dumps(x,indent=2)+'\n')
d=read(BASE/'dataset_snapshot.json');labelled=[r for r in d['rows'] if r['label'] is not None];late=[r for r in labelled if r['state_index']>8]
assert len(late)==220 and sum(r['label'] for r in late)==0
successful=[r for r in d['runs'] if r['terminal_class']=='success'];assert max(r['candidates'] for r in successful)==8
summary={'labelled':len(labelled),'histories_with_labelled_states':len({r['task_id'] for r in labelled}),'all_successful_runs':len(successful),'successful_runs_with_decisions':sum(r['labelled']>0 for r in successful),'latest_success_attempt':max(r['candidates'] for r in successful),'states_after_8':len(late),'positive_states_after_8':sum(r['label'] for r in late),'tasks_with_states_after_8':len({r['task_id'] for r in late}),'warning':'220 states are repeated observations within 20 histories, not 220 independent trials.'}
inv=read(BASE/'input_hash_inventory.json');paths={Path(p).parent.name:R/p for p in inv if p.endswith('/trajectory.jsonl') and '/seed_0/' in p}
selected=['c906_booth_code33','uhd_float_to_fixed','ot_hamming_enc22','cvw_comparator16'];stats=[]
for task in selected:
 run=next(r for r in d['runs'] if r['task_id']==task);p=paths[task];assert hashlib.sha256(p.read_bytes()).hexdigest()==inv[str(p.relative_to(R))]
 rs=B.TR.iterations(p);rr=[r for r in labelled if r['task_id']==task];best=min((r['features']['best_mismatch_fraction_so_far'] for r in rr if r['features']['best_mismatch_fraction_so_far'] is not None),default=None)
 trunc=sum(c.get('done_reason')=='length' for r in rs for c in r.get('generation_calls') or [])
 assert run['terminal_class']=='cap' and run['candidates']==20 and trunc==0
 stats.append({'task':task,'project':run['project_id'],'old_tokens':run['cost']['model_tokens'],'best_sampled_mismatch_fraction':best,'language_rejections':run['language_rejects'],'truncated_generations':trunc,'original_trajectory':str(p.relative_to(R)),'trajectory_sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
seqs={};bytask=collections.defaultdict(list);seedlist=[]
for i,run in enumerate(F.RUNS,1):
 folder=R/'results/ace/longrun'/run;seedlist.append(read(folder/'config.json').get('seed'))
 for p in sorted(folder.glob('*/trajectory.jsonl')):
  rs=B.TR.iterations(p);raw=[];norm=[]
  for r in rs:
   code=B.code_for(p,r);assert code is not None
   raw.append(B.candidate_hash(code));norm.append(B.candidate_hash(B.normalize_code(code)))
  # Deduplication describes observed sequences, not statistical independence.
  solved=any(r.get('pass') for r in rs)
  item={'reference':f'reference_{i}','task':p.parent.name,'raw_sequence':raw,'normalized_sequence':norm,'solved':solved,'solve_iteration':next((r['iteration'] for r in rs if r.get('pass')),None)}
  seqs[i,p.parent.name]=item;bytask[p.parent.name].append(item)
replay=read(R/'results/gbt/text-dev-replay-mac-2026-11-02-r1/replay.json');dedup=[]
for arm,grid in replay['gbt'].items():
 for point in grid:
  lost={(r['reference'],r['task']) for r in point['losses']};clusters=[]
  for task,items in bytask.items():
   groups=collections.defaultdict(list)
   for item in items:groups[tuple(item['normalized_sequence'])].append(item)
   for members in groups.values():
    if not any(m['solved'] for m in members):continue
    assert all(m['solved'] for m in members)
    n=sum((m['reference'],m['task']) in lost for m in members)
    clusters.append({'task':task,'members':[m['reference'] for m in members],'lost_members':n,'any_lost':n>0,'all_lost':n==len(members)})
  dedup.append({'arm':arm,'cutoff':point['cutoff'],'successful_sequence_groups':len(clusters),'groups_any_loss':sum(c['any_lost'] for c in clusters),'groups_all_loss':sum(c['all_lost'] for c in clusters),'mixed_stop_groups':sum(c['any_lost']!=c['all_lost'] for c in clusters),'clusters':clusters})
identical=sum(len({tuple(x['raw_sequence']) for x in xs})==1 for xs in bytask.values())
summary.update({'development_base_seeds':seedlist,'tasks_with_byte_identical_full_sequences_across_four_repeats':identical,'prob079_distinct_full_raw_sequences':len({tuple(x['raw_sequence']) for x in bytask['Prob079_fsm3onehot']}),'prob079_distinct_full_normalized_sequences':len({tuple(x['normalized_sequence']) for x in bytask['Prob079_fsm3onehot']}),'prob079_solve_attempts':[x['solve_iteration'] for x in bytask['Prob079_fsm3onehot']],'independence_claim':'Neither distinct sequences nor different seeds prove statistical independence. Do not call these two independent runs.'})
save('verified_counts.json',summary);save('sequence_audit.json',list(seqs.values()));save('sequence_grouped_replay.json',dedup);save('proposed_tasks.json',stats)
print(json.dumps(summary,indent=2));print('historical_token_projection_8_runs',2*sum(r['old_tokens'] for r in stats))
