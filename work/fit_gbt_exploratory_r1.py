"""One-shot exploratory fitting on frozen B1 rows, not validation evidence."""
import hashlib,json,math,pathlib,platform,subprocess,sys
from collections import Counter
import joblib
import sklearn
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import gbt_stopping as GS
source=ROOT/'results/ace/collection_b1/collection-b1-r1/report/adapter_dataset.json'
data=json.loads(source.read_text())
rows=GS.labelled(data)
assert {r['label'] for r in rows}=={0,1}
assert all(r['success_definition']=='icarus_and_formal' for r in rows)
assert not any(r['source'].lower() in {'verilogeval','cvdp','resbench'} for r in rows)
assert len(data.get('gate_contracts',[]))==1
out=ROOT/'results/gbt/exploratory-b1-r1'
out.mkdir(parents=True,exist_ok=False)
(out/'dataset_snapshot.json').write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
projects=sorted({r['project_id'] for r in rows})
folds=[]
for project in projects:
 train=[r for r in rows if r['project_id']!=project]
 folds.append({'held_out_project':project,'training_labels':dict(Counter(r['label'] for r in train)),
               'both_training_classes':{r['label'] for r in train}=={0,1}})
report={'purpose':'First actual fit; all labelled B1 rows are training data. No valid generalisation or stopping-performance claim.',
 'source':str(source.relative_to(ROOT)),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
 'python':platform.python_version(),'sklearn':sklearn.__version__,'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
 'labelled_rows':len(rows),'excluded_censored_rows':len(data['rows'])-len(rows),
 'tasks_with_rows':len({(r['project_id'],r['task_id']) for r in rows}),
 'projects_with_rows':projects,'label_counts':dict(Counter(r['label'] for r in rows)),
 'parameters':GS.PARAMS,'fold_feasibility':folds,
 'validation_status':'NOT_VALIDATED: sole negative project cannot be held out with both labels in training; no random row split used.',
 'caveats':['All negative examples come from qadd, whose prompt has a documented ambiguity; retained provisionally, not endorsed as final training data.',
            'Rows from the same task share an outcome and are not independent.',
            'GBT is not connected to stopping or collection.'], 'models':{}}
for arm,names in GS.ARMS.items():
 x=[[math.nan if r['features'].get(n) is None else float(r['features'][n]) for n in names] for r in rows]
 pipeline=Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,add_indicator=True,keep_empty_features=True)),
                    ('gbt',GradientBoostingClassifier(**GS.PARAMS))])
 pipeline.fit(x,[r['label'] for r in rows],gbt__sample_weight=[r['weight'] for r in rows])
 ps=pipeline.predict_proba(x)[:,list(pipeline.named_steps['gbt'].classes_).index(1)]
 filename=arm+'.joblib'
 joblib.dump({'pipeline':pipeline,'feature_names':list(names),'purpose':'exploratory training-only'},out/filename)
 restored=joblib.load(out/filename)['pipeline']
 assert all(abs(a-b)<1e-12 for a,b in zip(ps,restored.predict_proba(x)[:,list(restored.named_steps['gbt'].classes_).index(1)]))
 report['models'][arm]={'file':filename,'features':list(names),'trees_fitted':len(pipeline.named_steps['gbt'].estimators_),
                         'reload_predictions_match':True}
(out/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
(out/'variance_audit.json').write_text(json.dumps(GS.variance_audit(data),indent=2)+'\n')
freeze=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)
(out/'requirements-frozen.txt').write_text(freeze)
(out/'README.md').write_text('# First exploratory GBT fit\n\nThree boosted-tree models were fitted to the 29 labelled B1 decision states. These are training-only artifacts, not validated stopping models.\n\nAll negative states come from one qadd run with a documented ambiguous prompt. Holding that project out leaves no negative training examples. No generalisation score or stopping threshold is reported. Do not use these models to stop collection.\n\nUnresolved rows were excluded; each task retains total weight 1. Existing production code and run records were not modified. The joblib files contain the fitted preprocessing and model, with ordered feature names.\n\nNext: retrieve and review B2, rebuild a versioned dataset under the same contract, refit, and test on separate projects where both training outcomes are available.\n')
print(json.dumps({'output':str(out),'labelled_rows':len(rows),'models_fitted':list(report['models']),'validation':report['validation_status']},indent=2))
