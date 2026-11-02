"""Run existing GBT implementation on separately reviewed, compatible batches."""
import copy,hashlib,json,math,pathlib,platform,subprocess,sys
from collections import Counter
import joblib,sklearn
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import GradientBoostingClassifier
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import stopping_dataset as SD
import gbt_stopping as GS
import fit_readiness as FR
out=ROOT/'results/gbt/exploratory-b1-b2-r1'; out.mkdir(parents=True,exist_ok=False)
roots=[ROOT/'results/ace'/b/(b.replace('_','-')+'-r1') for b in ['collection_b1','collection_b2']]
def hashes():
 return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for rt in roots for p in sorted(rt.rglob('*')) if p.is_file()}
before=hashes()
manifest=None
for b,rt in zip(['collection_b1','collection_b2'],roots):
 old=json.loads((rt/'report/adapter_dataset.json').read_text())
 lock=json.loads((ROOT/'verilog_eval_demo/task_specs'/(b+'.lock.json')).read_text())
 m={'contract':old['contract'],'tasks':{tid:{'task_id':tid,'project_id':v['project_id'],'source':v['source'],'formal_available_at_evaluation':v['formal_available_at_evaluation']} for tid,v in lock['tasks'].items()}}
 rebuilt=SD.build([rt/'seed_0'],m)
 a={(r['run_id'],r['state_index']):(r['label'],r['features']) for r in old['rows']}
 z={(r['run_id'],r['state_index']):(r['label'],r['features']) for r in rebuilt['rows']}
 assert a==z, 'rebuilt features or labels differ: '+b
 if manifest is None: manifest=copy.deepcopy(m)
 else:
  assert manifest['contract']==m['contract']
  assert not set(manifest['tasks'])&set(m['tasks'])
  manifest['tasks'].update(m['tasks'])
dataset=SD.build([r/'seed_0' for r in roots],manifest)
assert dataset['gate_contracts']==['formal_gate/v4']
def save(name,obj): (out/name).write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')
save('dataset_snapshot.json',dataset); save('manifest.json',manifest)
save('readiness.json',FR.readiness(dataset)); save('variance_audit.json',GS.variance_audit(dataset))
scopes={'all_decisions':dataset,'checked_candidates':dict(dataset,rows=[r for r in dataset['rows'] if r.get('diagnostics',{}).get('phase')=='after_evaluated']),
        'all_without_qadd':dict(dataset,rows=[r for r in dataset['rows'] if r['task_id']!='oc13_qadd'])}
summary={}
for scope,d in scopes.items():
 rows=GS.labelled(d); counts=Counter((r['project_id'],r['task_id']) for r in rows)
 # Renormalize after filtering: each task represented in this scope has weight 1.
 for r in d['rows']:
  r= r # full dataset weights unchanged; checked-only rows are copied below
 dd=copy.deepcopy(d)
 for r in dd['rows']:
  r['weight']=1/counts[(r['project_id'],r['task_id'])] if r['label'] is not None else 0
 rows=GS.labelled(dd)
 result=GS.evaluate(dd)
 save(scope+'_evaluation.json',result)
 table=[]
 for arm in GS.MAIN_ARMS:
  folds=[f for f in result['main']['folds'] if f['arm']==arm]
  preds=[p for p in result['main']['predictions'] if p['arm']==arm]
  lookup={(r['run_id'],r['state_index']):r for r in rows}
  total=sum(lookup[(p['run_id'],p['state_index'])]['weight'] for p in preds)
  score=sum(lookup[(p['run_id'],p['state_index'])]['weight']*(p['probability']-p['label'])**2 for p in preds)/total
  baseline=sum(f['constant_brier']*f['tasks'] for f in folds)/sum(f['tasks'] for f in folds)
  table.append({'arm':arm,'held_out_task_weighted_brier':score,'constant_brier':baseline,
                'projects_better_than_constant':int(sum(f['brier']<f['constant_brier'] for f in folds)),'projects':len(folds)})
 summary[scope]={'rows':len(rows),'tasks':len(counts),'projects':len({r['project_id'] for r in rows}),
                  'labels':dict(Counter(r['label'] for r in rows)),'comparison':table}
 if scope=='all_decisions':
  for arm,names in GS.ARMS.items():
   pipe=Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,add_indicator=True,keep_empty_features=True)),('gbt',GradientBoostingClassifier(**GS.PARAMS))])
   x=[[math.nan if r['features'].get(n) is None else float(r['features'][n]) for n in names] for r in rows]
   pipe.fit(x,[r['label'] for r in rows],gbt__sample_weight=[r['weight'] for r in rows])
   dest=out/(arm+'.joblib'); joblib.dump({'pipeline':pipe,'feature_names':list(names),'purpose':'exploratory; not a deployed stopping controller'},dest)
   assert (pipe.predict_proba(x)==joblib.load(dest)['pipeline'].predict_proba(x)).all()
assert hashes()==before,'original batch changed'
save('input_hash_inventory.json',before)
save('summary.json',{'scopes':summary,'parameters':GS.PARAMS,'python':platform.python_version(),'sklearn':sklearn.__version__,
 'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
 'original_files_unchanged':True,'original_files_checked':len(before),
 'limitations':['Exploratory: only 9 tasks with labelled states from 15 attempted tasks.',
 'No stopping threshold, token-savings result, confidence interval, or final benchmark evaluation.',
 'qadd has known description ambiguity; without-qadd is a disclosed sensitivity check.',
 'Checked-only models do not cover compile/language rejection decisions.']})
(out/'requirements-frozen.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True))
print(json.dumps(summary,indent=2))
