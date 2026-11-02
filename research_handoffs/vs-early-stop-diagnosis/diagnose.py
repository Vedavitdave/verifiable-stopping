"""Diagnostic evidence (read-only; no fitting). Later outcomes are used ONLY to describe data, never as inputs.
Run from verifiable-stopping root with the GBT environment: python diagnose.py <out.json>"""
import json,collections,math,pathlib,sys,statistics as st
import joblib
sys.path.insert(0,'verilog_eval_demo');import stopping_eval as SE
sys.path.insert(0,'work/benchmark_bridge');import full_budget as FB
TI='results/gbt/text-inputs-b1-b7-2026-11-02-r1/'
PRED='results/gbt/text-dev-replay-2026-11-02-r1/predictions.json'
D=json.load(open(TI+'dataset_snapshot.json'));rows=[r for r in D['rows'] if r['label'] is not None]
P=json.load(open(PRED));S={(p['reference'],p['task'],p['iteration']):p for p in P}
E={}
def buckets(feat,edges):
    out={}
    for r in rows:
        v=r['features'][feat];b=next((f'<={e}' for e in edges if v<=e),f'>{edges[-1]}')
        a=out.setdefault(b,{'states':0,'later_success':0,'tasks':set(),'tasks_with_later_success':set()})
        a['states']+=1;a['later_success']+=r['label'];a['tasks'].add(r['task_id'])
        if r['label']:a['tasks_with_later_success'].add(r['task_id'])
    return {b:{k:(len(v) if isinstance(v,set) else v) for k,v in a.items()} for b,a in out.items()}
E['training_by_attempt']=buckets('candidate_index',[2,5,8,12,16,20])
E['training_by_no_improvement_streak']=buckets('no_improvement_streak',[0,2,4,7,10,15])
E['training_by_cumulative_tokens_10k']=buckets('cumulative_tokens',[10000,20000,30000,40000,60000])
E['training_success_definition_flips']={'label0_but_simulation_pass_later':sum(r['label']==0 and bool(r['diagnostic_icarus_pass_later']) for r in rows),'labelled_states':len(rows),'censored_states':sum(r['label'] is None for r in D['rows'])}
E['tokens_per_attempt_median']={'training':st.median(r['features']['last_step_tokens'] for r in rows),'development':st.median(p['features']['last_step_tokens'] for p in P)}
M={a:joblib.load(TI+a+'.joblib') for a in ('history','history_text')}
def prob(a,f):
    m=M[a];return float(m['pipeline'].predict_proba([[math.nan if f[n] is None else f[n] for n in m['feature_names']]])[0,1])
E['importances_top6']={a:sorted(((round(float(v),3),n) for v,n in zip(m['pipeline'].named_steps['gbt'].feature_importances_[:len(m['feature_names'])],m['feature_names'])),reverse=True)[:6] for a,m in M.items()}
cf={}
for ref,task,it,early in (('reference_2','Prob079_fsm3onehot',10,3),('reference_2','Prob131_mt2015_q4',6,3)):
    base=S[ref,task,it]['features'];e=S[ref,task,early]['features'];c={}
    for a in M:
        c[a]={'actual':prob(a,base)}
        for keys in (('candidate_index','remaining_budget'),('no_improvement_streak',),('cumulative_tokens',),('candidate_index','remaining_budget','no_improvement_streak','cumulative_tokens')):
            f=dict(base);f.update({k:e[k] for k in keys});c[a]['with attempt-%d values for %s'%(early,'+'.join(keys))]=prob(a,f)
    cf[f'{task} {ref} attempt {it}']=c
E['counterfactual_probes_not_inputs']=cf
# development: solve attempts, determinism of repeats, near-miss runs
seq={};solve=collections.Counter();late=[];near=collections.defaultdict(list)
for i,r in enumerate(FB.RUNS,1):
    for p in sorted(pathlib.Path('results/ace/longrun',r).glob('*/trajectory.jsonl')):
        seq[i,p.parent.name]=[json.loads(l).get('candidate_hash_norm') for l in open(p) if '"record_type": "iteration"' in l]
        pr=SE.load_problem(p);best=None;flag=False
        if pr.solved:
            solve[pr.solve_iteration]+=1
            if pr.solve_iteration>8:late.append([i,pr.problem_id,pr.solve_iteration])
        for c in pr.candidates:
            if c.passed:break
            if c.mismatch_frac is not None:best=c.mismatch_frac if best is None else min(best,c.mismatch_frac)
            if c.iteration>8 and best is not None and best<=0.15:flag=True
        if flag:near[pr.problem_id].append({'repeat':i,'solved_at':pr.solve_iteration,'tokens_after_attempt_8':sum(c.tokens for c in pr.candidates if c.iteration>8)+pr.terminal_attempt_tokens})
tasks=sorted({t for _,t in seq})
E['development_solve_attempts']=dict(sorted(solve.items()));E['development_late_successes_after_8']=late
E['development_repeat_determinism']={'tasks':len(tasks),'distinct_candidate_sequences_among_4_repeats':dict(collections.Counter(len({tuple(seq[i,t]) for i in (1,2,3,4)}) for t in tasks)),
  'repeat3_4_candidates_identical_to_a_repeat2_candidate':[sum(h in set(seq[2,t]) for t in tasks for i in (3,4) for h in seq[i,t]),sum(len(seq[i,t]) for t in tasks for i in (3,4))],
  'seeds':[json.load(open(pathlib.Path('results/ace/longrun',r)/'config.json')).get('seed') for r in FB.RUNS]}
E['development_runs_failing_after_8_with_earlier_near_miss_le_0.15']=near
tr=collections.defaultdict(lambda:[0,0])
for r in rows:
    f=r['features']
    if f['candidate_index']>8 and f.get('best_mismatch_fraction_so_far') is not None and f['best_mismatch_fraction_so_far']<=0.15:tr[r['task_id']][0]+=1;tr[r['task_id']][1]+=r['label']
E['training_states_after_8_with_near_miss_le_0.15']={t:{'states':a,'later_successes':b} for t,a,b in ((t,*v) for t,v in tr.items())}
json.dump(E,open(sys.argv[1],'w'),indent=1,default=str)
