"""Verify immutable batches and fit existing fixed GBTs with source-family held-out testing.
No live model calls, checker experiments, installs, or edits to source trajectories.
Run with .venv-gbt/bin/python; choose a new --run-id for every execution.
"""
import argparse,copy,hashlib,json,math,pathlib,platform,shutil,subprocess,sys
from collections import Counter
ROOT=next(p for p in pathlib.Path(__file__).resolve().parents if (p/'verilog_eval_demo/stopping_dataset.py').is_file())
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import joblib,sklearn
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.ensemble import GradientBoostingClassifier
import stopping_dataset as SD
import gbt_stopping as GS
import pilot_batch as PB
import fit_readiness as FR
from ace import trajectory as TR
from ace._reuse import candidate_hash,candidate_hash_norm

GROUP_MANIFEST=pathlib.Path(__file__).with_name('source_groups.json')
if not GROUP_MANIFEST.exists():GROUP_MANIFEST=ROOT/'work/source_groups_b5_2026_10_28.json'
if not GROUP_MANIFEST.exists():GROUP_MANIFEST=ROOT/'work/gbt_source_groups_2026-10-25.json'

BATCHES=('collection_b1','collection_b2','collection_b3','collection_b4','collection_b5')
EXPECTED={'collection_b5':'d3e55764d1d8cf5fb178873146e3c4a8fc2f66b2','collection_b3':'9ff0242d368aff35cfeff862a1304bebc7257604','collection_b1':'e5f0da665377edb497e82d96119032f559c8bf9f','collection_b2':'c91a9286f2b1d6eb9c8bbe481415b9450183327f','collection_b4':'06228d3b9592dc0bab439cf8272e34e9876e9f9f'}

def load(p):return json.loads(pathlib.Path(p).read_text())
def save(p,v):pathlib.Path(p).write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def inventory(roots):return {str(p.relative_to(ROOT)):sha(p) for rt in roots for p in sorted(rt.rglob('*')) if p.is_file()}
def assert_equal(a,b,why):
    if a!=b:raise ValueError(why)

def verify_batch(batch,rt):
    PB.use(batch);lock=PB.load_lock();report=load(rt/'report/report.json');old=load(rt/'report/adapter_dataset.json')
    assert_equal(report['pipeline_ok'],True,batch+': original pipeline failed')
    assert_equal(report['expected_commit'],EXPECTED[batch],batch+': unexpected reviewed commit')
    assert_equal(report['git_head'],EXPECTED[batch],batch+': run commit mismatch')
    assert_equal(report['model_digest'],'dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364',batch+': model mismatch')
    assert_equal(report['policy'],PB.CFG.policy,batch+': policy drift')
    pre=load(rt/'preflight.json');assert_equal(pre['passed'],True,batch+': failed preflight')
    cfg=load(rt/'seed_0/config.json')
    for k,v in PB._expected_config(0,cfg['problems_dir']).items():assert_equal(cfg[k],v,batch+': '+k)
    assert_equal(cfg['success_gate']['contract'],'formal_gate/v4',batch+': wrong gate')
    assert_equal(cfg['termination'],{'policy':'fixed','n':20},batch+': termination')
    assert_equal(cfg['hard_cap'],20,batch+': cap')
    outcomes={};checked=0;rounding=[]
    for tid in PB.CFG.tasks:
        folder=rt/'seed_0'/tid;traj=folder/'trajectory.jsonl';recs=TR.iterations(traj)
        assert_equal([r['iteration'] for r in recs],list(range(1,len(recs)+1)),tid+': iteration gap')
        assert_equal(PB.identity_problems(traj,tid,lock),[],tid+': task identity')
        for rec in recs:
            p=folder/'candidates'/f"iter_{rec['iteration']:03d}.v"
            code=p.read_text()
            assert_equal(candidate_hash(code),rec['candidate_hash'],tid+': candidate hash')
            assert_equal(candidate_hash_norm(code),rec['candidate_hash_norm'],tid+': normalized hash')
            assert_equal(rec['formal_gate']['contract'],'formal_gate/v4',tid+': gate drift')
            checked+=1
        o=PB.run_outcome(traj);outcomes['seed_0/'+tid]=o
        saved=report['runs']['seed_0/'+tid]
        assert_equal(set(o),set(saved),tid+': report keys differ')
        for field in o:
            if o[field]!=saved[field]:
                if field.endswith('_s') and isinstance(o[field],(int,float)) and abs(o[field]-saved[field])<=0.001000001:
                    rounding.append({'task':tid,'field':field,'rebuilt':o[field],'saved':saved[field],'reason':'at most one millisecond at the recorded rounding precision; Python 3.11 vs 3.14 summation'})
                else:raise ValueError(tid+': raw/report mismatch in '+field)

    audit,data=PB.validate_adapter([rt/'seed_0'],lock,outcomes)
    assert_equal(audit['ok'],True,batch+': adapter validation')
    assert_equal(audit,report['adapter'],batch+': adapter summary mismatch')
    assert_equal(data['rows'],old['rows'],batch+': rebuilt rows differ from saved labels/features/weights')
    assert_equal(len({(r['run_id'],r['state_index']) for r in data['rows']}),len(data['rows']),batch+': duplicate key')
    return PB.adapter_manifest(lock),data,{'batch':batch,'candidate_hashes_checked':checked,'runs':len(outcomes),'report_totals':report['totals'],'rows':len(data['rows']),'labelled':data['labelled_states'],'censored':data['censored_states'],'labels':dict(Counter(str(r['label']) for r in data['rows'])),'all_rows_rebuilt_identically':True,'timing_rounding_differences':rounding,'scope':'Local downloaded files checked; no remote checksum inventory was supplied for B4.'}

def split_groups(manifest):
    mapping={};task_groups={}
    for tid,t in manifest['tasks'].items():
        p=load(ROOT/'verilog_eval_demo/task_specs'/f'{tid}.json')['provenance']
        declared=p.get('relationship_group')
        group='family:'+declared if declared and declared!=p['project'] else t['project_id']
        prior=mapping.setdefault(t['project_id'],group)
        assert_equal(prior,group,'conflicting grouping for '+t['project_id'])
        task_groups[tid]=group
    rules=load(GROUP_MANIFEST)
    for evidence in rules['evidence']:
        assert_equal(sha(ROOT/evidence['source']),evidence['sha256'],'source-family evidence changed')
    for project,group in rules['project_to_family'].items():
        if project in mapping:mapping[project]=group
    task_groups={tid:mapping[t['project_id']] for tid,t in manifest['tasks'].items()}
    assert_equal(task_groups['caliptra_axi_addr'],task_groups['zipcpu_iscachable'],'Gisselquist family split')
    assert_equal(task_groups['jt12_pg_detune'],task_groups['jt51_lin2exp'],'jotego family split')
    return mapping,task_groups

def scoped(data,name):
    d=copy.deepcopy(data)
    if name=='checked_candidates':d['rows']=[r for r in d['rows'] if r['diagnostics']['phase']=='after_evaluated']
    if name=='without_near_duplicate':d['rows']=[r for r in d['rows'] if r['task_id']!='hazard3_onehot_encode']
    if name=='all_without_qadd':d['rows']=[r for r in d['rows'] if r['task_id']!='oc13_qadd']
    rows=GS.labelled(d);weights=FR.dedupe_weights(rows);totals=Counter()
    for r in rows:totals[r['task_id']]+=weights[(r['run_id'],r['state_index'])]
    for r in d['rows']:r['weight']=weights[(r['run_id'],r['state_index'])]/totals[r['task_id']] if r['label'] is not None else 0.0
    assert all(abs(sum(r['weight'] for r in rows if r['task_id']==t)-1)<1e-10 for t in totals)
    return d

def summarize(data,result,groups):
    rows=GS.labelled(data);lookup={(r['run_id'],r['state_index']):r for r in rows}
    comparisons=[]
    for arm in GS.ARMS:
        section=result['formal_subset'] if arm=='history_sim_formal' else result['main']
        preds=[p for p in section['predictions'] if p['arm']==arm]
        folds=[f for f in section['folds'] if f['arm']==arm]
        den=sum(lookup[p['run_id'],p['state_index']]['weight'] for p in preds)
        score=sum(lookup[p['run_id'],p['state_index']]['weight']*(p['probability']-p['label'])**2 for p in preds)/den
        baseline=sum(f['constant_brier']*f['tasks'] for f in folds)/sum(f['tasks'] for f in folds)
        comparisons.append({'arm':arm,'brier':float(score),'constant_brier':float(baseline),'groups_better_than_constant':sum(bool(f['brier']<f['constant_brier']) for f in folds),'held_out_groups':len(folds)})
    return {'rows':len(rows),'tasks':len({r['task_id'] for r in rows}),'projects':len({r['project_id'] for r in rows}),'groups':len({groups[r['project_id']] for r in rows}),'labels':dict(Counter(str(r['label']) for r in rows)),'phases':dict(Counter(r['diagnostics']['phase'] for r in rows)),'positive_runs':len({r['run_id'] for r in rows if r['label']==1}),'negative_runs':len({r['run_id'] for r in rows if r['label']==0}),'comparison':comparisons}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run-id',required=True);a=ap.parse_args()
    if '/' in a.run_id or a.run_id in ('.','..'):raise ValueError('use a simple run ID')
    out=ROOT/'results/gbt'/a.run_id;out.mkdir(parents=True,exist_ok=False)
    roots=[ROOT/'results/ace'/b/(b.replace('_','-')+'-r1') for b in BATCHES]
    before=inventory(roots);source_files=[ROOT/'verilog_eval_demo'/n for n in ('stopping_dataset.py','gbt_stopping.py','pilot_batch.py','fit_readiness.py')]
    manifest=None;audits=[]
    for b,rt in zip(BATCHES,roots):
        m,d,audit=verify_batch(b,rt);audits.append(audit)
        if manifest is None:manifest=copy.deepcopy(m)
        else:
            assert_equal(m['contract'],manifest['contract'],'incompatible collection contracts')
            assert not set(m['tasks'])&set(manifest['tasks'])
            manifest['tasks'].update(m['tasks'])
    data=SD.build([rt/'seed_0' for rt in roots],manifest)
    assert_equal(data['gate_contracts'],['formal_gate/v4'],'mixed gate contracts')
    mapping,task_groups=split_groups(manifest)
    groupdata=copy.deepcopy(data)
    for r in groupdata['rows']:r['project_id']=mapping[r['project_id']]
    save(out/'dataset_snapshot.json',data);save(out/'manifest.json',manifest);save(out/'verification.json',audits)
    save(out/'grouping.json',{'project_to_test_group':mapping,'task_to_test_group':task_groups,'rule':'Related-source families held out together: jotego, Gisselquist and PULP; raw project IDs preserved in dataset_snapshot.'})
    save(out/'readiness.json',{'original_project_criteria':FR.readiness(data),'family_group_criteria':FR.readiness(groupdata),'note':'Criteria are not relaxed; exploratory fitting is not a claim that the evidence gate is satisfied.'})
    save(out/'variance_audit.json',GS.variance_audit(data))
    summary={};fold_assignments=[]
    for scope in ('all_decisions','checked_candidates','all_without_qadd','without_near_duplicate'):
        d=scoped(data,scope);evaluation_data=copy.deepcopy(d)
        for r in evaluation_data['rows']:r['source_project_id']=r['project_id'];r['project_id']=mapping[r['project_id']]
        rows=GS.labelled(evaluation_data)
        for g in sorted({r['project_id'] for r in rows}):
            train=[r for r in rows if r['project_id']!=g];test=[r for r in rows if r['project_id']==g]
            assert {r['label'] for r in train}=={0,1}
            assert not {r['task_id'] for r in train}&{r['task_id'] for r in test}
            assert not {r['source_project_id'] for r in train}&{r['source_project_id'] for r in test}
            fold_assignments.append({'scope':scope,'held_out_group':g,'train_tasks':sorted({r['task_id'] for r in train}),'test_tasks':sorted({r['task_id'] for r in test}),'train_labels':dict(Counter(str(r['label']) for r in train))})
        result=GS.evaluate(evaluation_data)
        result['split_unit']='related-source family; Hazard3 and Nyuzi grouped for known functional near-duplicate'
        result['project_to_test_group']=mapping
        save(out/(scope+'_evaluation.json'),result)
        summary[scope]=summarize(d,result,mapping)
        # Frozen full-data fits are saved for inspection; never deployed as stopping controllers.
        if scope=='all_decisions':
            full=GS.labelled(d)
            for arm,names in GS.ARMS.items():
                pipe=Pipeline([('imputer',SimpleImputer(strategy='constant',fill_value=0,add_indicator=True,keep_empty_features=True)),('gbt',GradientBoostingClassifier(**GS.PARAMS))])
                x=[[math.nan if r['features'][n] is None else float(r['features'][n]) for n in names] for r in full]
                pipe.fit(x,[r['label'] for r in full],gbt__sample_weight=[r['weight'] for r in full])
                path=out/(arm+'.joblib');joblib.dump({'pipeline':pipe,'feature_names':list(names),'parameters':GS.PARAMS,'dataset_sha256':sha(out/'dataset_snapshot.json'),'purpose':'exploratory only; not a deployed stopping controller'},path)
                assert (pipe.predict_proba(x)==joblib.load(path)['pipeline'].predict_proba(x)).all()
    save(out/'fold_assignments.json',fold_assignments)
    assert_equal(inventory(roots),before,'original input files changed during analysis')
    save(out/'input_hash_inventory.json',before)
    save(out/'code_provenance.json',{str(p.relative_to(ROOT)):sha(p) for p in source_files})
    shutil.copyfile(__file__,out/'experiment.py')
    shutil.copyfile(GROUP_MANIFEST,out/'source_groups.json')
    (out/'requirements-frozen.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True))
    save(out/'summary.json',{'batches':list(BATCHES),'missing_batch':None,'scopes':summary,'raw_rows':len(data['rows']),'censored':data['censored_states'],'parameters':GS.PARAMS,'python':platform.python_version(),'sklearn':sklearn.__version__,'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'original_files_unchanged':True,'original_files_checked':len(before),'duplicate_state_groups':len(data['duplicate_state_groups']),'limitations':['Exploratory project/family-held-out prediction; no stopping threshold or live stopping test.','Rows from one repair run are correlated; weighting gives each task total weight one.','Labels mean success within this recorded repair policy and 20-candidate budget, not eventual solvability.','qadd has known description ambiguity; all_without_qadd is a declared sensitivity analysis.','checked_candidates predicts only decisions after evaluated candidates, not compile/language rejects.','formal features require the same information at deployment; not guaranteed on external benchmarks.','Local downloads checked internally; no independently supplied remote inventories for B3/B4/B5.', 'B5 has 15 truncated calls: cap labels describe this output limit and repair policy, not intrinsic solvability.', 'Hazard3 and Nyuzi are held out together because of a known OR-encoder near-duplicate; an additional scope excludes the Hazard3 task.', 'External-source diagnostic fits only. No VerilogEval evaluation or stopping claim.']})
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
