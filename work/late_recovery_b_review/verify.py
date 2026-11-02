from pathlib import Path
import json,sys,hashlib,importlib.util,collections
R=Path(__file__).resolve().parents[2];W=R.parent/'vs-launch-late-recovery-b';sys.path.insert(0,str(W/'verilog_eval_demo'))
import pilot_batch as P
from ace import trajectory as TR
from ace._reuse import candidate_hash,candidate_hash_norm
from ace.seeds import derive_seed
ROOT=R/'results/ace/late_recovery_b/late-recovery-b-r1';OUT=Path(__file__).parent
read=lambda p:json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inventory():return {str(p.relative_to(R)):sha(p) for p in ROOT.rglob('*') if p.is_file()}
def save(n,d):(OUT/n).write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
before=inventory();P.use('late_recovery_b');lock=P.load_lock();rep=read(ROOT/'report/report.json');pre=read(ROOT/'preflight.json');cfg=read(ROOT/'seed_2/config.json')
expected='49caac0ce9e8e630dffeac38a46dce09765360f2';digest='dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364'
assert rep['pipeline_ok'] and pre['passed'] and rep['expected_commit']==rep['git_head']==expected
assert rep['model_digest']==digest and pre['checks']['ollama']['model_digest']==digest
assert pre['checks']['lock']['sha256']==sha(P.CFG.lock_path)
assert rep['policy']==P.CFG.policy
for k,v in P._expected_config(2,cfg['problems_dir']).items(): assert cfg[k]==v,k
assert cfg['termination']=={'policy':'fixed','n':20} and cfg['hard_cap']==20 and cfg['success_gate']['contract']=='formal_gate/v4'
base=R/'results/gbt/checker-information-b1-b7-2026-11-02-r2';inv=read(base/'input_hash_inventory.json');oldpaths={Path(p).parent.name:R/p for p in inv if p.endswith('/trajectory.jsonl') and '/seed_0/' in p}
outcomes={};audits=[];candidate_count=0;seed_checks=0
for task in P.CFG.tasks:
 folder=ROOT/'seed_2'/task;traj=folder/'trajectory.jsonl';rs=TR.iterations(traj);old=TR.iterations(oldpaths[task]);assert sha(oldpaths[task])==inv[str(oldpaths[task].relative_to(R))]
 assert not P.identity_problems(traj,task,lock)
 assert [r['iteration'] for r in rs]==list(range(1,len(rs)+1))
 assert read(folder/'task_identity.json')['manifest_sha256']==next(r for r in read(base/'dataset_snapshot.json')['runs'] if r['task_id']==task)['manifest_sha256']
 for r in rs:
  code=(folder/'candidates'/f"iter_{r['iteration']:03d}.v").read_text();assert candidate_hash(code)==r['candidate_hash'] and candidate_hash_norm(code)==r['candidate_hash_norm'];candidate_count+=1
  assert r['base_seed']==r['seed']==2 and r['seed_scheme_version']==2 and r['formal_gate']['contract']=='formal_gate/v4'
  for attempt in r['generation_attempts']:
   assert attempt['seed_provenance']
   for prov in attempt['seed_provenance']:
    assert prov['base_seed']==2 and prov['seed_scheme_version']==2 and prov['problem_id']==task
    args=dict(base_seed=2,problem_id=task,stream=prov['stream'],invocation_index=prov['action_invocation_index'],retry_index=prov['retry_index'],role=prov['role'])
    assert prov['derived_seed']==derive_seed(**args);args['base_seed']=0;assert prov['derived_seed']!=derive_seed(**args);seed_checks+=1
 o=P.run_outcome(traj);saved=rep['runs']['seed_2/'+task];assert set(o)==set(saved)
 for k in o:
  if o[k]!=saved[k]: assert k.endswith('_s') and abs(o[k]-saved[k])<=.001000001,(task,k,o[k],saved[k])
 outcomes['seed_2/'+task]=o
 seq=[r['candidate_hash_norm'] for r in rs];oldseq=[r['candidate_hash_norm'] for r in old];common=0
 for a,b in zip(seq,oldseq):
  if a!=b:break
  common+=1
 audits.append({'task':task,'seed0_attempts':len(old),'seed2_attempts':len(rs),'seed0_solved':any(r['pass'] for r in old),'seed2_solved':any(r['pass'] for r in rs),'seed2_solve_iteration':next((r['iteration'] for r in rs if r['pass']),None),'different_sequence_from_seed0':seq!=oldseq,'different_candidate_within_shared_attempt_range':any(a!=b for a,b in zip(seq,oldseq)),'identical_initial_prefix_attempts':common,'seed2_candidates_also_in_seed0':sum(x in set(oldseq) for x in seq),'nonzero_temperature_generation_attempts':sum(a['temperature']>0 for r in rs for a in r['generation_attempts'])})
audit,data=P.validate_adapter([ROOT/'seed_2'],lock,outcomes);assert audit==rep['adapter'] and audit['ok'];saveddata=read(ROOT/'report/adapter_dataset.json');assert data['rows']==saveddata['rows'];assert data['labelled_states']==63 and data['censored_states']==0
late=[r for r in data['rows'] if r['state_index']>8];positive=[r for r in data['rows'] if r['label']==1]
assert len(positive)==6 and all(r['state_index']<8 for r in positive)
assert inventory()==before
summary={'verified':True,'batch':'late-recovery-b-r1','commit':expected,'candidate_hashes_verified':candidate_count,'generation_seed_provenance_checks':seed_checks,'raw_files_unchanged':len(before),'raw_inventory_scope':'Local download inventoried before/after review; no independently supplied remote hash inventory.','new_labelled_states':63,'new_positive':6,'new_negative':57,'late_positive_states_after_attempt8':sum(r['label'] for r in late),'states_after_attempt8':len(late),'late_verified_successes_attempt9to20':sum(a['seed2_solve_iteration'] is not None and a['seed2_solve_iteration']>8 for a in audits),'attempted_runs':4,'runs_reaching_attempt9':sum(a['seed2_attempts']>=9 for a in audits),'tasks_with_divergent_candidates':sum(a['different_candidate_within_shared_attempt_range'] for a in audits),'stage_b_operational_gate_passed':sum(a['different_candidate_within_shared_attempt_range'] for a in audits)>=2 and not rep['totals']['truncated_calls'] and not rep['unresolved_runs'],'totals':rep['totals'],'models_retrained':False}
save('input_inventory.json',before);save('audit.json',summary);save('seed_diversity.json',audits);save('adapter_rebuilt.json',data)
print(json.dumps(summary,indent=2));print(json.dumps(audits,indent=2))
