"""Fixed-setting refit of four GBT variants on the pooled 545-state dataset (plan.json frozen first).
No feature/extractor/hyperparameter change; no VerilogEval data; source files never written."""
from pathlib import Path
import sys,json,hashlib,copy,importlib.util,time
from collections import Counter,defaultdict
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'verilog_eval_demo'))
import stopping_dataset as S,gbt_stopping as G
import numpy as np,joblib
import os
OUT=Path(os.environ.get('VS_REFIT_OUT',R/'results/gbt/late-recovery-refit-2026-11-02-r1'))
POOL=R/'work/late_recovery_b_review/pooled_dataset_unfitted.json'
OLD=R/'results/gbt/text-inputs-b1-b7-2026-11-02-r1'
BASE=R/'results/gbt/checker-information-b1-b7-2026-11-02-r2'
spec=importlib.util.spec_from_file_location('tic',R/'work/text_input_comparison/run.py');T=importlib.util.module_from_spec(spec);spec.loader.exec_module(T)
assert hashlib.sha256((R/'work/text_input_comparison/run.py').read_bytes()).hexdigest()=='a82c6f28f53bed609a9b893d8fdd41fd4c53b025d9e433e962a4608d4c6c7dd5'
assert hashlib.sha256((R/'work/text_input_comparison/frozen_text_inputs.py').read_bytes()).hexdigest()=='1c9f111a837fb2019b1b71c1031c4bd6719caa57ee8ef5761519d9089e550322'
VARIANTS=('history','history_text','history_sim_formal','history_sim_formal_text')
ARMS={v:tuple(T.ARMS[v]) for v in VARIANTS};TEXT=T.TEXT;run_records=T.ns['run_records'];model=T.model;matrix=T.matrix
SCOPES=('all_decisions','checked_only','without_qadd','without_near_duplicate')
read=lambda p:json.loads(Path(p).read_text())
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n,x):(OUT/n).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
ROOTS=[R/'results/ace'/f'collection_b{i}'/(f'collection-b{i}-r2' if i==6 else f'collection-b{i}-r1')/'seed_0' for i in range(1,8)]+[R/'results/ace/late_recovery_a/late-recovery-a-r1/seed_1',R/'results/ace/late_recovery_b/late-recovery-b-r1/seed_2']

def source_inventory():
    inv={}
    for p in ('work/late_recovery_a_review/input_inventory.json','work/late_recovery_b_review/input_inventory.json'):inv.update(read(R/p))
    inv.update({k:v for k,v in read(BASE/'input_hash_inventory.json').items()})
    return {k:v for k,v in inv.items() if (R/k).is_file()}

def in_scope(r,scope):
    return r['label'] is not None and (scope!='checked_only' or r['diagnostics']['phase']=='after_evaluated') and (scope!='without_qadd' or r['task_id']!='oc13_qadd') and (scope!='without_near_duplicate' or r['task_id']!='hazard3_onehot_encode')

def variant_weights(rows,names):
    """Duplicate groups from THIS variant's columns, within a task; shared weight; task total 1."""
    groups=defaultdict(list)
    for r in rows:groups[(r['project_id'],r['task_id'],json.dumps([r['features'][n] for n in names]))].append(r)
    w={};dups=[]
    for key,members in groups.items():
        for r in members:w[r['run_id'],r['state_index']]=r['base_weight']/len(members)
        if len(members)>1:dups.append({'task_id':key[1],'rows':[[r['run_id'],r['state_index']] for r in members],'labels':[r['label'] for r in members],'conflicting_labels':len({r['label'] for r in members})>1,'weight_each_before_task_normalisation':members[0]['base_weight']/len(members)})
    total=Counter()
    for r in rows:total[r['task_id']]+=w[r['run_id'],r['state_index']]
    return {(r['run_id'],r['state_index']):w[r['run_id'],r['state_index']]/total[r['task_id']] for r in rows},dups

def brier(preds):
    den=sum(p['weight'] for p in preds);return sum(p['weight']*(p['probability']-p['label'])**2 for p in preds)/den

def main():
    plan=read(OUT/'plan.json');assert plan['data']['sha256']==sha(POOL)
    assert not (OUT/'summary.json').exists()  # plan.json must already exist; outputs written once
    inv=source_inventory();before={k:sha(R/k) for k in inv};assert before==inv,'source mismatch vs inventories'
    # 1. independent verification of the pooled data
    pooled=read(POOL);rebuilt=json.loads(json.dumps(S.build(ROOTS,read(BASE/'manifest.json'))))
    assert rebuilt==pooled,'pooled dataset does not rebuild from original histories'
    assert pooled['labelled_states']==545 and pooled['censored_states']==15
    lab=[r for r in pooled['rows'] if r['label'] is not None];assert Counter(r['label'] for r in lab)=={0:475,1:70}
    assert len({r['run_id'] for r in lab})==43 and len({r['task_id'] for r in lab})==35
    old=read(OLD/'dataset_snapshot.json');oldrows={(r['run_id'],r['state_index']):r for r in old['rows']}
    for r in pooled['rows']:
        k=r['run_id'],r['state_index']
        if k in oldrows:
            o=oldrows[k];assert r['label']==o['label'] and all(r['features'][n]==o['features'][n] for n in r['features']),k
    assert sum((r['run_id'],r['state_index']) in oldrows for r in pooled['rows'])==449
    # 2. frozen text inputs per run, prefix + outcome-flip checks
    data=copy.deepcopy(pooled);paths={};checks=0
    for root in ROOTS:
        for p in sorted(root.glob('*/trajectory.jsonl')):paths[f'{root.name}/{p.parent.name}']=p
    lookup={}
    for run_id in sorted({r['run_id'] for r in data['rows']}):
        recs=[json.loads(l) for l in paths[run_id].read_text().splitlines() if l.strip()];its=[r for r in recs if r.get('record_type')=='iteration']
        full=run_records(its)
        for i,(rec,state) in enumerate(zip(its,full)):
            assert run_records(its[:i+1])[-1]==state
            flipped=copy.deepcopy(its[:i+1])
            for x in flipped:x['pass']=not bool(x.get('pass'));x['termination_reason']='DO_NOT_USE';x['label']=999
            assert {k:v for k,v in run_records(flipped)[-1].items() if k!='passed'}=={k:v for k,v in state.items() if k!='passed'}
            changed=copy.deepcopy(its)  # later records rewritten: current state unchanged
            for x in changed[i+1:]:x['compile_output']="x.v:1: error: 'future' is not a valid l-value";x['reflection']={'failure_category':'future','root_cause':'future','recommended_change':'future'}
            assert run_records(changed)[i]==state
            e=T.eight(state);lookup[run_id,rec['iteration']]={n:e[n] for n in TEXT};checks+=1
    for r in data['rows']:
        r['features'].update(lookup[r['run_id'],r['state_index']])
        k=r['run_id'],r['state_index']
        if k in oldrows:assert {n:r['features'][n] for n in TEXT}=={n:oldrows[k]['features'][n] for n in TEXT},k
    save('dataset_with_text.json',data)
    groups=read(BASE/'grouping.json')['project_to_test_group']
    # 3-5. held-out fitting per scope and variant
    preds=[];costs=[];scores={};dupreport={};folds=[]
    for scope in SCOPES:
        rows=[copy.deepcopy(r) for r in data['rows'] if in_scope(r,scope)]
        for r in rows:r['base_weight']=r['weight']   # pooled 1/(labelled states of task across all seeds); never overwritten
        scores[scope]={'rows':len(rows),'tasks':len({r['task_id'] for r in rows}),'variants':{}}
        for v,names in ARMS.items():
            w,dups=variant_weights(rows,names);dupreport[f'{scope}/{v}']=dups
            for r in rows:r['weight']=w[r['run_id'],r['state_index']]
            vp=[]
            for g in sorted({groups[r['project_id']] for r in rows}):
                train=[r for r in rows if groups[r['project_id']]!=g];test=[r for r in rows if groups[r['project_id']]==g]
                assert not {r['task_id'] for r in train}&{r['task_id'] for r in test} and {r['label'] for r in train}=={0,1}
                m=model();t0=time.perf_counter();c0=time.process_time();m.fit(matrix(train,names),[r['label'] for r in train],gbt__sample_weight=[r['weight'] for r in train])
                costs.append({'scope':scope,'variant':v,'group':g,'kind':'held_out','train_rows':len(train),'wall_s':time.perf_counter()-t0,'cpu_s':time.process_time()-c0})
                pp=m.predict_proba(matrix(test,names))[:,list(m.classes_).index(1)]
                vp+=[{'scope':scope,'variant':v,'group':g,'run_id':r['run_id'],'state_index':r['state_index'],'task_id':r['task_id'],'label':r['label'],'weight':r['weight'],'probability':float(p),'new_run':not r['run_id'].startswith('seed_0/')} for r,p in zip(test,pp)]
                if v=='history':folds.append({'scope':scope,'group':g,'train_tasks':sorted({r['task_id'] for r in train}),'test_tasks':sorted({r['task_id'] for r in test})})
            assert len(vp)==len(rows);preds+=vp
            scores[scope]['variants'][v]={'brier_all_545_population':brier(vp),'brier_new_runs_only':brier([p for p in vp if p['new_run']]),'per_group':{g:brier([p for p in vp if p['group']==g]) for g in sorted({p['group'] for p in vp})},'duplicate_groups':len(dups),'conflicting_duplicate_groups':sum(d['conflicting_labels'] for d in dups)}
            if scope=='all_decisions':
                m=model();t0=time.perf_counter();m.fit(matrix(rows,names),[r['label'] for r in rows],gbt__sample_weight=[r['weight'] for r in rows]);costs.append({'scope':scope,'variant':v,'kind':'final_full_data_fit','train_rows':len(rows),'wall_s':time.perf_counter()-t0})
                obj={'pipeline':m,'feature_names':list(names),'feature_contract':'text_input_comparison/v1','parameters':G.PARAMS,'purpose':'development-only; not benchmark validated','training_data':'pooled B1-B7 seed 0 + late-recovery seeds 1-2 (545 labelled states, 43 histories, 35 tasks)','training_dataset_sha256':sha(OUT/'dataset_with_text.json')}
                joblib.dump(obj,OUT/(v+'.joblib'));back=joblib.load(OUT/(v+'.joblib'))
                assert np.array_equal(back['pipeline'].predict_proba(matrix(rows,names)),m.predict_proba(matrix(rows,names))) and back['feature_names']==list(names)
    # Expanded comparison: old training procedure (old 434-row data, old weights) refit per held-out group to score ALL pooled rows.
    oldp=read(OLD/'predictions.json');olddata=read(OLD/'dataset_snapshot.json');expanded={};repro={};oldrefit={}
    import fit_readiness as F
    for scope in SCOPES:
        orows=[copy.deepcopy(r) for r in olddata['rows'] if in_scope(r,scope)];ow=F.dedupe_weights(orows);tot=Counter()
        for r in orows:tot[r['task_id']]+=ow[r['run_id'],r['state_index']]
        for r in orows:r['weight']=ow[r['run_id'],r['state_index']]/tot[r['task_id']]
        prow=[r for r in data['rows'] if in_scope(r,scope)];expanded[scope]={}
        for v,names in ARMS.items():
            out=[]
            for g in sorted({groups[r['project_id']] for r in prow}):
                train=[r for r in orows if groups[r['project_id']]!=g];test=[r for r in prow if groups[r['project_id']]==g]
                m=model();m.fit(matrix(train,names),[r['label'] for r in train],gbt__sample_weight=[r['weight'] for r in train])
                pp=m.predict_proba(matrix(test,names))[:,list(m.classes_).index(1)]
                for r,p in zip(test,pp):
                    out.append({'run_id':r['run_id'],'state_index':r['state_index'],'p':float(p)});oldrefit[scope,v,r['run_id'],r['state_index']]=float(p)
            old_saved={(p['run_id'],p['state_index']):p['probability'] for p in oldp if p['scope']==scope and p['arm']==v}
            repro[f'{scope}/{v}']=max(abs(o['p']-old_saved[o['run_id'],o['state_index']]) for o in out if (o['run_id'],o['state_index']) in old_saved)
            byk={(o['run_id'],o['state_index']):o['p'] for o in out}
            np_=[p for p in preds if p['scope']==scope and p['variant']==v]
            ob=brier([{**p,'probability':byk[p['run_id'],p['state_index']]} for p in np_]);nb=brier(np_)
            obn=brier([{**p,'probability':byk[p['run_id'],p['state_index']]} for p in np_ if p['new_run']]);nbn=brier([p for p in np_ if p['new_run']])
            expanded[scope][v]={'population':'all pooled rows with NEW weights','old_training_brier':ob,'new_training_brier':nb,'new_runs_only_old_training':obn,'new_runs_only_new_training':nbn}
    assert all(repro[f'all_decisions/{v}']<1e-12 for v in VARIANTS),repro
    # Same-population comparison: original rows, original weights, old saved vs new held-out predictions
    same={}
    newidx={(p['scope'],p['variant'],p['run_id'],p['state_index']):p for p in preds}
    for scope in SCOPES:
        same[scope]={}
        for v in VARIANTS:
            op=[p for p in oldp if p['scope']==scope and p['arm']==v]
            paired=[{'label':p['label'],'weight':p['weight'],'old_mac':p['probability'],'old':oldrefit[scope,v,p['run_id'],p['state_index']],'new':newidx[scope,v,p['run_id'],p['state_index']]['probability'],'group':p['group']} for p in op]
            assert len(paired)==len(op)
            bo=brier([{'label':x['label'],'weight':x['weight'],'probability':x['old']} for x in paired]);bn=brier([{'label':x['label'],'weight':x['weight'],'probability':x['new']} for x in paired])
            per={}
            for g in sorted({x['group'] for x in paired}):
                xs=[x for x in paired if x['group']==g]
                per[g]={'old':brier([{'label':x['label'],'weight':x['weight'],'probability':x['old']} for x in xs]),'new':brier([{'label':x['label'],'weight':x['weight'],'probability':x['new']} for x in xs])}
            bm=brier([{'label':x['label'],'weight':x['weight'],'probability':x['old_mac']} for x in paired])
            same[scope][v]={'rows':len(paired),'old_brier_saved_mac_predictions':bm,'old_brier':bo,'new_brier':bn,'groups_better':sum(d['new']<d['old']-1e-12 for d in per.values()),'groups_worse':sum(d['new']>d['old']+1e-12 for d in per.values()),'groups_tied':sum(abs(d['new']-d['old'])<=1e-12 for d in per.values()),'per_group':per}

    after={k:sha(R/k) for k in inv};assert after==before
    save('predictions.json',preds);save('folds.json',folds);save('fit_costs.json',costs);save('duplicate_groups_by_variant.json',dupreport)
    save('summary.json',{'scores_pooled_heldout':scores,'same_population_comparison_original_434':same,'expanded_population_comparison':expanded,
        'checks':{'pooled_rebuilt_exactly_from_histories':True,'old_449_rows_unchanged':True,'text_prefix_checks':checks,'old_text_values_reproduced':True,'old_fold_models_vs_saved_mac_predictions_max_abs_diff':repro,'models_reload_identically':True,'source_files_unchanged':len(before),'heldout_tasks_disjoint':True},
        'benchmark_evaluated':False,'deployed':False})
    print(json.dumps({s:{v:round(x['brier_all_545_population'],4) for v,x in scores[s]['variants'].items()} for s in scores},indent=1))
    print(json.dumps({s:{v:(round(x['old_brier'],4),round(x['new_brier'],4),x['groups_better'],x['groups_worse']) for v,x in same[s].items()} for s in same},indent=1))
if __name__=='__main__':main()
