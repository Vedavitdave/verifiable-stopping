"""Reduced-input GBT development fit. No benchmark tuning or stopping threshold.
Run from repository root with .venv-gbt/bin/python work/transfer_training/train.py.
"""
from pathlib import Path
import copy, hashlib, json, math, shutil, subprocess, sys
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'verilog_eval_demo/stopping_dataset.py').is_file())
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import gbt_stopping as GS
import stopping_dataset as SD
import fit_readiness as FR
import joblib
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import GradientBoostingClassifier

SOURCE=ROOT/'results/gbt/exploratory-b1-b5-2026-10-28-r1'
OUT=ROOT/'results/gbt/checker-information-b1-b5-2026-10-28-r1'
HISTORY=tuple(n for n in SD.HISTORY if not n.startswith('language_reject'))
BASIC_SIM=('sim_mismatch_fraction','best_mismatch_fraction_so_far','mismatch_fraction_change')
ARMS={'repair_history':HISTORY,'repair_history_tests':HISTORY+BASIC_SIM,'repair_history_tests_formal':HISTORY+BASIC_SIM+SD.FORMAL}

def read(p):return json.loads(p.read_text())
def save(p,v):p.write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def matrix(rows,names):return [[math.nan if r['features'][n] is None else float(r['features'][n]) for n in names] for r in rows]
def make_model():return Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,add_indicator=True,keep_empty_features=True)),('gbt',GradientBoostingClassifier(**GS.PARAMS))])
def probability(model,x):return model.predict_proba(x)[:,list(model.classes_).index(1)]

def scoped(data,scope):
 d=copy.deepcopy(data)
 if scope=='checked_only':d['rows']=[r for r in d['rows'] if r['diagnostics']['phase']=='after_evaluated']
 if scope=='without_qadd':d['rows']=[r for r in d['rows'] if r['task_id']!='oc13_qadd']
 if scope=='without_near_duplicate':d['rows']=[r for r in d['rows'] if r['task_id']!='hazard3_onehot_encode']
 rows=GS.labelled(d);w=FR.dedupe_weights(rows);totals={}
 for r in rows:totals[r['task_id']]=totals.get(r['task_id'],0)+w[r['run_id'],r['state_index']]
 for r in rows:r['weight']=w[r['run_id'],r['state_index']]/totals[r['task_id']]
 assert all(abs(sum(r['weight'] for r in rows if r['task_id']==t)-1)<1e-10 for t in totals)
 return rows

def main():
 OUT.mkdir(exist_ok=False)
 # Verify every original file against the previous fit's saved inventory, not merely its summary.
 inv=read(SOURCE/'input_hash_inventory.json')
 for rel,h in inv.items():
  if sha(ROOT/rel)!=h:raise ValueError('Original input changed: '+rel)
 source_hashes={str(p.relative_to(ROOT)):sha(p) for p in (SOURCE/'dataset_snapshot.json',SOURCE/'grouping.json')}
 data=read(SOURCE/'dataset_snapshot.json');groups=read(SOURCE/'grouping.json')['project_to_test_group']
 save(OUT/'feature_contract.json',{'schema':'checker_information_comparison/v1','arms':ARMS,'parameters':GS.PARAMS,'target':'Icarus pass AND Yosys equivalent later within the recorded remaining repair budget','limitations':['Candidate inputs only: benchmark extraction parity has not been established.','Training labels still mean formal-gated continuation success within the recorded policy and budget; default VerilogEval uses testbench success.','All arms exclude language-rejection inputs. Only the formal arm uses formal measurements and requires them at deployment. Training histories can still be affected by formal and language checks.','Models provide scores; no calibration guarantee, stop threshold or live stopping policy.']})
 summary={};assignments=[];predictions=[]
 for scope in ('all_decisions','checked_only','without_qadd','without_near_duplicate'):
  rows=scoped(data,scope);group_names=sorted({groups[r['project_id']] for r in rows});scores={}
  for arm,names in ARMS.items():
   out_of_fold=[]
   for group in group_names:
    train=[r for r in rows if groups[r['project_id']]!=group];test=[r for r in rows if groups[r['project_id']]==group]
    assert {r['label'] for r in train}=={0,1}
    assert not {r['task_id'] for r in train}&{r['task_id'] for r in test}
    assert not {r['project_id'] for r in train}&{r['project_id'] for r in test}
    m=make_model();m.fit(matrix(train,names),[r['label'] for r in train],gbt__sample_weight=[r['weight'] for r in train])
    ps=probability(m,matrix(test,names));base=sum(r['weight']*r['label'] for r in train)/sum(r['weight'] for r in train)
    out_of_fold.extend({'scope':scope,'arm':arm,'group':group,'run_id':r['run_id'],'state_index':r['state_index'],'task_id':r['task_id'],'label':r['label'],'weight':r['weight'],'probability':float(p),'constant_probability':base} for r,p in zip(test,ps))
    if arm==next(iter(ARMS)):assignments.append({'scope':scope,'group':group,'train_tasks':sorted({r['task_id'] for r in train}),'test_tasks':sorted({r['task_id'] for r in test})})
   assert len(out_of_fold)==len(rows)
   den=sum(p['weight'] for p in out_of_fold)
   scores[arm]={'brier':sum(p['weight']*(p['probability']-p['label'])**2 for p in out_of_fold)/den,'constant_brier':sum(p['weight']*(p['constant_probability']-p['label'])**2 for p in out_of_fold)/den}
   predictions.extend(out_of_fold)
   if scope=='all_decisions':
    m=make_model();x=matrix(rows,names);m.fit(x,[r['label'] for r in rows],gbt__sample_weight=[r['weight'] for r in rows])
    artifact={'pipeline':m,'feature_names':list(names),'feature_contract':'checker_information_comparison/v1','training_dataset_sha256':sha(SOURCE/'dataset_snapshot.json'),'parameters':GS.PARAMS,'purpose':'development candidate; not benchmark validated'}
    joblib.dump(artifact,OUT/(arm+'.joblib'))
    loaded=joblib.load(OUT/(arm+'.joblib'))
    assert (probability(m,x)==probability(loaded['pipeline'],x)).all()
  summary[scope]={'rows':len(rows),'tasks':len({r['task_id'] for r in rows}),'groups':len(group_names),'scores':scores}
 save(OUT/'predictions.json',predictions);save(OUT/'folds.json',assignments)
 # Independent reconstruction from saved predictions; every eligible state appears exactly once per arm/scope.
 saved=read(OUT/'predictions.json')
 for scope,s in summary.items():
  for arm,score in s['scores'].items():
   ps=[p for p in saved if p['scope']==scope and p['arm']==arm]
   assert len({(p['run_id'],p['state_index']) for p in ps})==s['rows']
   assert all(0<=p['probability']<=1 for p in ps)
   rebuilt=sum(p['weight']*(p['probability']-p['label'])**2 for p in ps)/sum(p['weight'] for p in ps)
   assert abs(rebuilt-score['brier'])<1e-12
 for rel,h in inv.items():assert sha(ROOT/rel)==h,rel
 save(OUT/'summary.json',{'scopes':summary,'original_input_files_verified':len(inv),'original_files_unchanged':True,'source_hashes':source_hashes,'benchmark_evaluated':False,'threshold_selected':False,'parameters':GS.PARAMS})
 shutil.copyfile(__file__,OUT/'experiment.py');shutil.copyfile(SOURCE/'dataset_snapshot.json',OUT/'dataset_snapshot.json');shutil.copyfile(SOURCE/'grouping.json',OUT/'grouping.json')
 (OUT/'requirements-frozen.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True))
 (OUT/'README.md').write_text('Matched-input-group GBT development comparison: history, history+simulation, history+simulation+formal. Uses existing B1-B5 data, fixed parameters and source-family-held-out testing. No new examples, benchmark evaluation, threshold selection or token-saving claim. See feature_contract.json for target/transfer limitations, summary.json for diagnostic scores and predictions.json for independent recomputation. Models reloaded with identical predictions. All original input files checked before and after.\n')
 print(json.dumps({'output':str(OUT),'scopes':{k:{'rows':v['rows'],'tasks':v['tasks'],'groups':v['groups']} for k,v in summary.items()}},indent=2))
if __name__=='__main__':main()
