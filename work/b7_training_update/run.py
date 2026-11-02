"""B7 verified ingestion and fixed three-arm GBT update. No source-record edits.
Run with the existing .venv-gbt/bin/python. New immutable output directory only.
"""
from pathlib import Path
import copy,hashlib,importlib.util,json,math,shutil,subprocess,sys,time
from collections import Counter
R=Path(__file__).resolve().parents[2];sys.path.insert(0,str(R/'verilog_eval_demo'))
import pilot_batch as P
import stopping_dataset as S
import fit_readiness as F
import gbt_stopping as G
import joblib,numpy as np,sklearn
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import GradientBoostingClassifier
OUT=R/'results/gbt/checker-information-b1-b7-2026-11-02-r1'
OLD=R/'results/gbt/checker-information-b1-b6-2026-11-01-r2'
BASE=R/'results/gbt/checker-information-b1-b6-2026-11-01-r2'
LAUNCH=R.parent/'vs-launch-b6-retry'
LAUNCH7=R.parent/'vs-launch-b7-wt'
HISTORY=tuple(n for n in S.HISTORY if not n.startswith('language_reject'))
BASIC=('sim_mismatch_fraction','best_mismatch_fraction_so_far','mismatch_fraction_change')
ARMS={'repair_history':HISTORY,'repair_history_tests':HISTORY+BASIC,'repair_history_tests_formal':HISTORY+BASIC+S.FORMAL}
def read(p):return json.loads(p.read_text())
def save(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def inv(roots):return {str(p.relative_to(R)):sha(p) for root in roots for p in sorted(root.rglob('*')) if p.is_file()}
def matrix(rows,names):return [[np.nan if r['features'][n] is None else float(r['features'][n]) for n in names] for r in rows]
def model():return Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,add_indicator=True,keep_empty_features=True)),('gbt',GradientBoostingClassifier(**G.PARAMS))])
def scoped(data,scope):
 d=copy.deepcopy(data)
 if scope=='checked_only':d['rows']=[r for r in d['rows'] if r['diagnostics']['phase']=='after_evaluated']
 if scope=='without_qadd':d['rows']=[r for r in d['rows'] if r['task_id']!='oc13_qadd']
 if scope=='without_near_duplicate':d['rows']=[r for r in d['rows'] if r['task_id']!='hazard3_onehot_encode']
 rows=G.labelled(d);w=F.dedupe_weights(rows);totals=Counter()
 for r in rows:totals[r['task_id']]+=w[r['run_id'],r['state_index']]
 for r in rows:r['weight']=w[r['run_id'],r['state_index']]/totals[r['task_id']]
 assert all(abs(sum(r['weight'] for r in rows if r['task_id']==t)-1)<1e-10 for t in totals)
 return rows

def main():
 OUT.mkdir(exist_ok=False)
 # Import the previous verifier without rerunning its experiment.
 spec=importlib.util.spec_from_file_location('old_fit',R/'work/fit_gbt_b1_b5_2026_10_28.py');v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
 b6tasks=('c910_fadd_close_s0','c910_decd_special','cva5_fp_special','hazard3_shift_barrel','uhd_float_to_fixed','uhd_cic_dec_shifter','j80_jump_test')
 assert set(b6tasks)==set(read(LAUNCH/'verilog_eval_demo/task_specs/collection_b6.lock.json')['tasks'])
 # In-memory registry only: main's tracked pilot_batch.py has no B6 configuration.
 c=P.BatchConfig('collection_b6','v5','formal_gate/v4','rtl_language/v1',P.BATCHES['collection_b5'].policy['policy_id'],'nscc/run_collection_b6.pbs','collection-b6-r',tasks=b6tasks,seeds=(0,),package_dir=LAUNCH/'external_sources/task_packages/v5_collection_b6_r2',checker='formal_equivalence/v3')
 c.lock_path=LAUNCH/'verilog_eval_demo/task_specs/collection_b6.lock.json';P.BATCHES['collection_b6']=c
 v.EXPECTED['collection_b6']='699ac43e448865c303f52c8c2ffd64048b16cc1a'

 b7tasks=('c910_pmp_comp_hit','jku_alu16_flags')
 assert set(b7tasks)==set(read(LAUNCH7/'verilog_eval_demo/task_specs/collection_b7.lock.json')['tasks'])
 c7=P.BatchConfig('collection_b7','v5','formal_gate/v4','rtl_language/v1',P.BATCHES['collection_b5'].policy['policy_id'],'nscc/run_collection_b7.pbs','collection-b7-r',tasks=b7tasks,seeds=(0,),package_dir=LAUNCH7/'external_sources/task_packages/v5_collection_b7_r1',checker='formal_equivalence/v3')
 c7.lock_path=LAUNCH7/'verilog_eval_demo/task_specs/collection_b7.lock.json';P.BATCHES['collection_b7']=c7
 v.EXPECTED['collection_b7']='5beffcc5c4a84274ac3185deae17c40743995118'

 batches=list(v.BATCHES)+['collection_b6','collection_b7'];roots=[R/'results/ace'/b/(b.replace('_','-')+('-r2' if b=='collection_b6' else '-r1')) for b in batches]
 before=inv(roots);old_inv=read(BASE/'input_hash_inventory.json')
 for path,h in old_inv.items():assert sha(R/path)==h,path
 manifest=None;audits=[]
 for b,root in zip(batches,roots):
  m,d,a=v.verify_batch(b,root);audits.append(a)
  if manifest is None:manifest=copy.deepcopy(m)
  else:
   assert manifest['contract']==m['contract'];assert not set(manifest['tasks'])&set(m['tasks']);manifest['tasks'].update(m['tasks'])
 data=S.build([root/'seed_0' for root in roots],manifest)
 assert data['gate_contracts']==['formal_gate/v4'];assert data['labelled_states']==434;assert data['censored_states']==15
 assert len({(x['run_id'],x['state_index']) for x in data['rows']})==len(data['rows'])
 old_data=read(BASE/'dataset_snapshot.json');old_tasks=set(read(BASE/'manifest.json')['tasks'])
 assert [x for x in data['rows'] if x['task_id'] in old_tasks]==old_data['rows']
 groups=read(OLD/'grouping.json')['project_to_test_group'];groups.update({'openc906':'family:thead','openc910':'family:thead','cva5':'family:cva5-sfu','uhd':'family:ettus','jku-tt06-16bit-calculator-muehlb':'family:muehlbachler-jku'})
 assert groups['Hazard3']==groups['NyuziProcessor'];assert groups['openc906']==groups['openc910']
 for r in data['rows']:assert r['project_id'] in groups
 grouping={'project_to_test_group':groups,'task_to_test_group':{t:groups[x['project_id']] for t,x in manifest['tasks'].items()},'rule':'Preserve original family/near-duplicate constraints and merge T-Head projects before testing.'}
 save(OUT/'dataset_snapshot.json',data);save(OUT/'manifest.json',manifest);save(OUT/'verification.json',audits);save(OUT/'grouping.json',grouping);save(OUT/'input_hash_inventory.json',before)
 grouped=copy.deepcopy(data)
 for r in grouped['rows']:r['project_id']=groups[r['project_id']]
 save(OUT/'readiness.json',{'project_criteria':F.readiness(data),'family_criteria':F.readiness(grouped),'note':'Exploratory fitting continues without relaxing readiness criteria.'})
 save(OUT/'feature_contract.json',{'schema':'checker_information_comparison/v1','arms':ARMS,'parameters':G.PARAMS,'training_target':'Icarus AND formal success later under the recorded repair policy and budget','limitations':['Formal inputs unavailable by default on VerilogEval.','Language checks and output cap affect trajectories even if corresponding inputs are omitted.','No new threshold, tuning, benchmark replay or deployed controller.']})
 costs=[];preds=[];folds=[];summary={}
 def fit(rows,names,kind,scope,arm,group=None):
  m=model();x=matrix(rows,names);y=[r['label'] for r in rows];w=[r['weight'] for r in rows]
  wall=time.perf_counter();cpu=time.process_time();m.fit(x,y,gbt__sample_weight=w)
  costs.append({'kind':kind,'scope':scope,'arm':arm,'held_out_group':group,'rows':len(rows),'features':len(names),'wall_s':time.perf_counter()-wall,'cpu_s':time.process_time()-cpu});return m
 # A source-held-out development comparison, not a randomized-row split.
 for scope in ('all_decisions','checked_only','without_qadd','without_near_duplicate'):
  rows=scoped(data,scope);gn=sorted({groups[r['project_id']] for r in rows});scores={}
  for arm,names in ARMS.items():
   ps=[]
   for group in gn:
    train=[r for r in rows if groups[r['project_id']]!=group];test=[r for r in rows if groups[r['project_id']]==group]
    assert {r['label'] for r in train}=={0,1};assert not {r['task_id'] for r in train}&{r['task_id'] for r in test};assert not {r['project_id'] for r in train}&{r['project_id'] for r in test}
    m=fit(train,names,'held_out_fit',scope,arm,group)
    pp=m.predict_proba(matrix(test,names))[:,list(m.classes_).index(1)];constant=sum(r['weight']*r['label'] for r in train)/sum(r['weight'] for r in train)
    ps.extend({'scope':scope,'arm':arm,'group':group,'run_id':r['run_id'],'task_id':r['task_id'],'state_index':r['state_index'],'label':r['label'],'weight':r['weight'],'probability':float(p),'constant_probability':constant} for r,p in zip(test,pp))
    if arm==next(iter(ARMS)):folds.append({'scope':scope,'group':group,'train_tasks':sorted({r['task_id'] for r in train}),'test_tasks':sorted({r['task_id'] for r in test})})
   assert len(ps)==len(rows);den=sum(x['weight'] for x in ps)
   scores[arm]={'brier':sum(x['weight']*(x['probability']-x['label'])**2 for x in ps)/den,'constant_brier':sum(x['weight']*(x['constant_probability']-x['label'])**2 for x in ps)/den};preds+=ps
   if scope=='all_decisions':
    m=fit(rows,names,'final_full_data_fit',scope,arm)
    artifact={'pipeline':m,'feature_names':list(names),'feature_contract':'checker_information_comparison/v1','training_dataset_sha256':sha(OUT/'dataset_snapshot.json'),'parameters':G.PARAMS,'purpose':'development candidate; not benchmark validated'}
    joblib.dump(artifact,OUT/(arm+'.joblib'));loaded=joblib.load(OUT/(arm+'.joblib'))['pipeline'];assert np.array_equal(m.predict_proba(matrix(rows,names)),loaded.predict_proba(matrix(rows,names)))
  summary[scope]={'rows':len(rows),'tasks':len({r['task_id'] for r in rows}),'groups':len(gn),'labels':dict(Counter(str(r['label']) for r in rows)),'scores':scores}
 save(OUT/'predictions.json',preds);save(OUT/'folds.json',folds);save(OUT/'fit_costs.json',costs)
 for scope,s in summary.items():
  for arm,score in s['scores'].items():
   ps=[p for p in read(OUT/'predictions.json') if p['scope']==scope and p['arm']==arm]
   assert len({(p['run_id'],p['state_index']) for p in ps})==s['rows'];assert all(0<=p['probability']<=1 for p in ps)
   rebuilt=sum(p['weight']*(p['probability']-p['label'])**2 for p in ps)/sum(p['weight'] for p in ps);assert abs(rebuilt-score['brier'])<1e-12
 calls=[]
 for task in b7tasks:
  traj=roots[-1]/'seed_0'/task/'trajectory.jsonl'
  for r in v.TR.iterations(traj):
   for c in (r.get('generation_calls') or [])+([r['reflection_call']] if r.get('reflection_call') else []):
    if c.get('done_reason')=='length':calls.append({'task':task,'iteration':r['iteration'],'type':c['call_type'],'output_tokens':c.get('output_tokens')})
 assert len(calls)==1;save(OUT/'truncated_calls_b7.json',calls)
 assert inv(roots)==before,'Raw collection files changed during analysis'
 for path,h in old_inv.items():assert sha(R/path)==h,path
 save(OUT/'summary.json',{'batches':batches,'b6_retry':'collection-b6-r2','b7_run':'collection-b7-r1','runs':len(data['runs']),'raw_rows':len(data['rows']),'labelled':data['labelled_states'],'censored':data['censored_states'],'terminal_counts':data['terminal_counts'],'scopes':summary,'original_files_verified':len(before),'original_files_unchanged':True,'new_b7_labels':24,'new_b7_positive':5,'new_b7_negative':19,'b7_truncated_calls':1,'parameters':G.PARAMS,'sklearn':sklearn.__version__,'benchmark_evaluated':False,'threshold_selected':False,'model_deployed':False,'cost_scope':'Local warm Python process; fit timers include imputation and GBT fitting, exclude matrix preparation/imports/serialization. Not NSCC live overhead.'})
 shutil.copyfile(__file__,OUT/'experiment.py');shutil.copyfile(Path(__file__).with_name('plan.json'),OUT/'plan.json');(OUT/'requirements-frozen.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True))
 print(json.dumps({'output':str(OUT),'rows':data['labelled_states'],'scopes':summary,'final_fit_costs':[x for x in costs if x['kind']=='final_full_data_fit']},indent=2))
if __name__=='__main__':main()
