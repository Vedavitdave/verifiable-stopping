"""Old vs refit history / history_text GBTs on the same four fixed-20 VerilogEval development runs.
Uses the unchanged reviewed adapter (work/benchmark_bridge_text/text_adapter.py) and the helpers of
replay_text.py; frozen 14-point grid; no cutoff selected; no model or checker calls."""
from pathlib import Path
import sys,json,time,statistics,platform
R=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(R/'work/benchmark_bridge_text'))
import text_adapter as A, replay_text as RT
SE,FB,B=RT.SE,RT.FB,A.B
import os
NEW=Path(os.environ.get('VS_REFIT_OUT',R/'results/gbt/late-recovery-refit-2026-11-02-r1'))
OUT=Path(os.environ.get('VS_REPLAY_OUT',R/'results/gbt/late-recovery-dev-replay-2026-11-02-r1'))
MODELS={'old_history':('history',A.MODEL_DIR),'old_history_text':('history_text',A.MODEL_DIR),'new_history':('history',NEW),'new_history_text':('history_text',NEW)}
def save(n,x):(OUT/n).write_text(json.dumps(x,indent=2,allow_nan=False)+'\n')
def main():
    allowed={r['problem_id'] for r in json.loads((R/'verilog_eval_demo/subset30.json').read_text())['problems']}
    run_dirs=[R/'results/ace/longrun'/r for r in FB.RUNS];audits=[FB.validate(p,allowed) for p in run_dirs]
    grid=tuple(json.loads(RT.GRID_SOURCE.read_text())['thresholds']);assert grid==RT.TT.THRESHOLDS
    preds={k:A.TextPredictor(arm,d) for k,(arm,d) in MODELS.items()}
    before=RT.inventory(run_dirs);OUT.mkdir(parents=True,exist_ok=False)
    save('plan.json',{'models':{k:{'path':str(m.path),'sha256':m.sha256,'features':list(m.names)} for k,m in preds.items()},'grid':list(grid),'rule':'stop after a failed attempt (its reflection already generated and charged) if score < cutoff; verifier pass accepted first','baseline_rule':'saturation(5)','no_cutoff_selected':True,'target_mismatch':'training success = simulation AND formal on external combinational tasks; replay success = VerilogEval testbench; sequential tasks present','references':audits})
    rows=[];runs=[];checks=0;mem=[]
    for i,d in enumerate(run_dirs,1):
        cap=json.loads((d/'config.json').read_text())['hard_cap'];problems=[];lookup={k:{} for k in preds}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs,codes,rs=RT.score_problem(path,cap,preds);checks+=RT.future_change_check(recs,codes,rs,cap,preds)
            for r in rs:
                for k in preds:lookup[k][path.parent.name,r['iteration']]=r['probability'][k]
                rows.append({'reference':'reference_%d'%i,**r})
            problems.append(SE.load_problem(path));mem.append((recs,codes,cap))
        runs.append(('reference_%d'%i,problems,lookup))
    # old models must reproduce the Mac-verified replay scores
    mac={(p['reference'],p['task'],p['iteration']):p['probability'] for p in json.loads((R/'results/gbt/text-dev-replay-mac-2026-11-02-r1/predictions.json').read_text())}
    old_diff=max(abs(r['probability']['old_'+a]-mac[r['reference'],r['task'],r['iteration']][a]) for r in rows for a in ('history','history_text'))
    assert old_diff<1e-12,old_diff
    ref=RT.evaluate(runs,lambda tid,lk:SE.reference_rule());assert ref['tokens']==RT.REF_TOKENS and ref['successful_problem_runs']==RT.REF_SOLVED
    sat=RT.evaluate(runs,lambda tid,lk:SE.saturation(5))
    gbt={}
    for k in preds:
        gbt[k]=[];last=None
        for t in grid:
            d={'model':k,'cutoff':t,**RT.evaluate(runs,lambda tid,lk,k=k,t=t:SE.Rule(f'{k}_{t}',lambda prefix,tid=tid,lk=lk[k],t=t:lk[tid,prefix[-1].iteration]<t))}
            if t==0:assert d['tokens']==RT.REF_TOKENS
            if last:assert d['tokens']<=last['tokens'] and d['successful_problem_runs']<=last['successful_problem_runs']
            gbt[k].append(d);last=d
    # Prob079: where each model first falls below each cutoff, per repeat (diagnosis; success attempts known from the reference)
    p079={}
    for k in preds:
        p079[k]={}
        for ref_label,problems,lk in runs:
            pr=next(p for p in problems if p.problem_id=='Prob079_fsm3onehot')
            scores=[(c.iteration,lk[k]['Prob079_fsm3onehot',c.iteration]) for c in pr.candidates if not c.passed]
            p079[k][ref_label]={'solved_at':pr.solve_iteration,'scores':[[i,round(s,4)] for i,s in scores],'first_stop_by_cutoff':{str(t):next((i for i,s in scores if s<t),None) for t in grid}}
    t0=time.perf_counter();[A.TextPredictor(a,d) for a,d in MODELS.values()];load=time.perf_counter()-t0
    cost=RT.timing(mem,{k:preds[k] for k in ('new_history','new_history_text')})
    after=RT.inventory(run_dirs);assert after==before
    save('predictions.json',rows);save('replay.json',{'reference':ref,'saturation(5)':sat,'gbt':gbt});save('prob079.json',p079)
    save('cost.json',{'per_failed_decision_ms':cost,'model_load_s_all_four':load,'environment':{'machine':platform.machine(),'system':platform.system(),'python':platform.python_version(),'note':'Anthropic cloud container (Linux aarch64), package versions pinned to the Mac GBT environment; warm process; records and candidate code in memory; recomputes from the whole prefix; excludes start-up, imports, disk reads, hashing and every LLM call. 3 passes over all 971 failed decisions.'}})
    save('validation.json',{'failed_states_scored':len(rows),'future_change_checks':checks,'old_models_match_mac_replay_max_abs_diff':old_diff,'threshold_zero_reproduces_reference':True,'tokens_never_increase_with_cutoff':True,'source_histories_unchanged':len(before),'cutoff_selected':False})
    save('input_inventory.json',before);print('ok',len(rows),checks,old_diff)
if __name__=='__main__':main()
