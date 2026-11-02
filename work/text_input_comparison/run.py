"""Frozen text-input comparison; never changes source records or prior models."""
from pathlib import Path
import sys,json,hashlib,copy,importlib.util,time
from collections import Counter
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'verilog_eval_demo'))
import stopping_dataset as S,gbt_stopping as G,fit_readiness as F
import numpy as np,joblib
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import GradientBoostingClassifier
BASE=R/'results/gbt/checker-information-b1-b7-2026-11-02-r2'
OUT=R/'results/gbt/text-inputs-b1-b7-2026-11-02-r1'
SRC=Path(__file__).with_name('frozen_text_inputs.py')
spec=importlib.util.spec_from_file_location('frozen_text',SRC);T=importlib.util.module_from_spec(spec);spec.loader.exec_module(T)
# Keep Claude's frozen extractor, permit in-memory prefix checks without writing histories.
text=SRC.read_text().replace('def run_states(path):\n    recs = [json.loads(l) for l in open(path)]','def run_records(recs):')
ns={'__name__':'frozen_in_memory'};exec(compile(text,str(SRC),'exec'),ns)
read=lambda p:json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,x):(OUT/name).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
H=tuple(n for n in S.HISTORY if not n.startswith('language_reject'))
BASIC=('sim_mismatch_fraction','best_mismatch_fraction_so_far','mismatch_fraction_change')
TEXT=('ce_local','ce_constant_index','ce_syntax','ce_seen_before','ce_same_as_previous_failure','refl_max_similarity_to_earlier','refl_same_category_streak','refl_cites_error_identifier')
ARMS={'history':H,'history_text':H+TEXT,'history_text_previous_reflection':H+tuple('lag_'+x if x.startswith('refl_') else x for x in TEXT),'history_sim_formal':H+BASIC+S.FORMAL,'history_sim_formal_text':H+BASIC+S.FORMAL+TEXT}
def eight(state):
 c=state['ce_class'];d={n:state[n] for n in TEXT if not n.startswith('ce_') or n in ('ce_seen_before','ce_same_as_previous_failure')}
 for n,cats in [('ce_local',('driver_kind','declaration','interface')),('ce_constant_index',('constant_expr','index_select')),('ce_syntax',('syntax',))]:d[n]=int(c in cats) if c is not None else None
 return d
def model():return Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,add_indicator=True,keep_empty_features=True)),('gbt',GradientBoostingClassifier(**G.PARAMS))])
def matrix(rows,names):return [[np.nan if r['features'][n] is None else float(r['features'][n]) for n in names] for r in rows]
def main():
 OUT.mkdir(exist_ok=False)
 save('plan.json',{'baseline':str(BASE),'prototype_sha256':sha(SRC),'arms':ARMS,'parameters':G.PARAMS,'scopes':['all_decisions','checked_only','without_qadd','without_near_duplicate'],'rule':'No tuning or label-based feature selection. Same family groups and task weights as B7. Lag reflection arm is a timing sensitivity, not an early-decision cost claim.'})
 data=read(BASE/'dataset_snapshot.json');original=copy.deepcopy(data);grouping=read(BASE/'grouping.json');groups=grouping['project_to_test_group'];rawinv=read(BASE/'input_hash_inventory.json')
 # Verify source records against the inventory already checked during B7 ingestion.
 paths={}
 for path,h in rawinv.items():
  if path.endswith('/trajectory.jsonl'):
   p=R/path;assert sha(p)==h,path
   if '/seed_0/' in path:
    task=p.parent.name; assert task not in paths,task; paths[task]=p
 assert len(paths)==43
 lookup={};available=[];tests=0
 for task,p in paths.items():
  records=[json.loads(line) for line in p.read_text().splitlines() if line.strip()]
  iterations=[r for r in records if r.get('record_type')=='iteration']
  extracted=T.run_states(p)
  assert extracted==ns['run_records'](records)
  for i,(record,state) in enumerate(zip(iterations,extracted)):
   # Future-record exclusion: a prefix must produce exactly the same current inputs.
   prefix=ns['run_records'](iterations[:i+1])
   assert prefix[-1]==state;tests+=1
   # Terminal labels and other outcomes never change text-derived values.
   changed=copy.deepcopy(iterations[:i+1])
   for item in changed:
    item['pass']=not bool(item.get('pass'));item['termination_reason']='DO_NOT_USE';item['label']=999
   check=ns['run_records'](changed)[-1]
   assert {k:v for k,v in check.items() if k!='passed'}=={k:v for k,v in state.items() if k!='passed'}
   current=eight(state)
   # For lag sensitivity only reflection-derived values come from the prior iteration.
   prev=eight(extracted[i-1]) if i else {}
   current.update({'lag_'+n:prev.get(n) for n in TEXT if n.startswith('refl_')})
   lookup[task,record['iteration']]=current
  available.append({'task':task,'iterations':len(iterations),'raw_sha256':sha(p)})
 for row in data['rows']:
  key=row['task_id'],row['state_index'];assert key in lookup
  row['features'].update(lookup[key])
 assert len(data['rows'])==449 and data['labelled_states']==434
 assert all({k:v for k,v in r['features'].items() if k not in TEXT and not k.startswith('lag_')}==o['features'] for r,o in zip(data['rows'],original['rows']))
 save('dataset_snapshot.json',data);save('grouping.json',grouping)
 save('coverage.json',{'prefix_checks':tests,'tasks':available,'labelled':{n:{'defined':sum(r['label'] is not None and r['features'][n] is not None for r in data['rows']),'missing':sum(r['label'] is not None and r['features'][n] is None for r in data['rows'])} for n in TEXT}})
 preds=[];costs=[];scores={};folds=[]
 for scope in ('all_decisions','checked_only','without_qadd','without_near_duplicate'):
  rows=[copy.deepcopy(r) for r in data['rows'] if r['label'] is not None and (scope!='checked_only' or r['diagnostics']['phase']=='after_evaluated') and (scope!='without_qadd' or r['task_id']!='oc13_qadd') and (scope!='without_near_duplicate' or r['task_id']!='hazard3_onehot_encode')]
  weights=F.dedupe_weights(rows);total=Counter()
  for r in rows:total[r['task_id']]+=weights[r['run_id'],r['state_index']]
  for r in rows:r['weight']=weights[r['run_id'],r['state_index']]/total[r['task_id']]
  scores[scope]={'rows':len(rows),'tasks':len(total),'arms':{}}
  for arm,names in ARMS.items():
   arm_preds=[]
   for group in sorted({groups[r['project_id']] for r in rows}):
    train=[r for r in rows if groups[r['project_id']]!=group];test=[r for r in rows if groups[r['project_id']]==group]
    assert not {r['task_id'] for r in train}&{r['task_id'] for r in test};assert {r['label'] for r in train}=={0,1}
    x=matrix(train,names);m=model();start=time.perf_counter();cpu=time.process_time();m.fit(x,[r['label'] for r in train],gbt__sample_weight=[r['weight'] for r in train]);costs.append({'scope':scope,'arm':arm,'group':group,'kind':'held_out','wall_s':time.perf_counter()-start,'cpu_s':time.process_time()-cpu})
    pp=m.predict_proba(matrix(test,names))[:,list(m.classes_).index(1)]
    arm_preds.extend({'scope':scope,'arm':arm,'group':group,'run_id':r['run_id'],'state_index':r['state_index'],'task_id':r['task_id'],'label':r['label'],'weight':r['weight'],'probability':float(p)} for r,p in zip(test,pp))
    if arm=='history':folds.append({'scope':scope,'group':group,'train_tasks':sorted({r['task_id'] for r in train}),'test_tasks':sorted({r['task_id'] for r in test})})
   den=sum(r['weight'] for r in arm_preds);brier=sum(r['weight']*(r['probability']-r['label'])**2 for r in arm_preds)/den
   bygroup={g:sum(r['weight']*(r['probability']-r['label'])**2 for r in arm_preds if r['group']==g)/sum(r['weight'] for r in arm_preds if r['group']==g) for g in sorted({r['group'] for r in arm_preds})}
   scores[scope]['arms'][arm]={'brier':brier,'per_group_brier':bygroup}
   assert len(arm_preds)==len(rows);preds+=arm_preds
   if scope=='all_decisions':
    x=matrix(rows,names);m=model();start=time.perf_counter();m.fit(x,[r['label'] for r in rows],gbt__sample_weight=[r['weight'] for r in rows]);costs.append({'scope':scope,'arm':arm,'kind':'final_full_data_fit','wall_s':time.perf_counter()-start})
    obj={'pipeline':m,'feature_names':list(names),'feature_contract':'text_input_comparison/v1','parameters':G.PARAMS,'purpose':'development-only; not benchmark validated','training_dataset_sha256':sha(OUT/'dataset_snapshot.json')};joblib.dump(obj,OUT/(arm+'.joblib'));assert np.array_equal(joblib.load(OUT/(arm+'.joblib'))['pipeline'].predict_proba(x),m.predict_proba(x))
 old=read(BASE/'summary.json')
 for scope in scores:
  for a,b in [('history','repair_history'),('history_sim_formal','repair_history_tests_formal')]:assert abs(scores[scope]['arms'][a]['brier']-old['scopes'][scope]['scores'][b]['brier'])<1e-12
 # Entire old source inventory is unchanged; compare hashes before reporting success.
 for path,h in rawinv.items():assert sha(R/path)==h,path
 save('predictions.json',preds);save('folds.json',folds);save('fit_costs.json',costs);save('summary.json',{'scores':scores,'baseline_reproduced_exactly':True,'prefix_checks':tests,'original_files_unchanged':True,'prototype_sha256':sha(SRC),'benchmark_evaluated':False,'model_deployed':False})
 import shutil
 shutil.copyfile(__file__,OUT/'experiment.py');shutil.copyfile(SRC,OUT/'frozen_text_inputs.py')
 print(json.dumps(scores,indent=2))
if __name__=='__main__':main()
