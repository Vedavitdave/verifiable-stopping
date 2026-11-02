"""Fixed-grid, development-only threshold exploration; never chooses/deploys a threshold."""
from pathlib import Path
import json,sys
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'verilog_eval_demo/stopping_eval.py').is_file())
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import stopping_eval as S
from replay import sha
BASE=ROOT/'results/gbt/full-budget-dev-replay-2026-10-28-r1'
OUT=ROOT/'results/gbt/development-threshold-tradeoff-2026-10-28-r1'
THRESHOLDS=(0,.005,.01,.02,.03,.05,.075,.1,.15,.2,.3,.5,.75,1)

def main():
 OUT.mkdir(exist_ok=False);data=[];hashes={};runs=[]
 for folder in sorted(BASE.glob('reference_*')):
  meta=json.loads((folder/'summary.json').read_text());pred=json.loads((folder/'predictions.json').read_text());inventory=json.loads((folder/'input_inventory.json').read_text())
  for name,h in inventory.items():
   if sha(ROOT/name)!=h:raise ValueError('Development input changed: '+name)
  hashes.update(inventory)
  run=[S.load_problem(p) for p in sorted(Path(meta['run_dir']).glob('*/trajectory.jsonl'))]
  runs.append((folder.name,run,pred))
  for p in (folder/'summary.json',folder/'predictions.json'):hashes[str(p.relative_to(ROOT))]=sha(p)
 def evaluate(name,make_rule,arm=None,threshold=None):
  reference=[];outcomes=[];per_run=[];losses=[]
  for label,run,pred in runs:
   lookup={(p['task'],p['iteration']):p['probability_score'] for p in pred if p['arm']==arm} if arm else None
   ref=[S.replay_problem(p,S.reference_rule()) for p in run]
   out=[S.replay_problem(p,make_rule(p.problem_id,lookup)) for p in run]
   reference.extend(ref);outcomes.extend(out)
   comparison=S.compare(ref,out)
   per_run.append({'reference':label,'summary':S.summarize(out),'comparison':comparison})
   losses.extend({'reference':label,'task':t,'reference_solve_iteration':next(p.solve_iteration for p in run if p.problem_id==t),'stop_iteration':next(o.stop_iteration for o in out if o.problem_id==t)} for t in comparison['solves_lost'])
  rt=sum(o.tokens for o in reference);ot=sum(o.tokens for o in outcomes);solved=sum(o.solved for o in reference)
  return {'policy':name,'arm':arm,'threshold':threshold,'tokens':ot,'tokens_saved':rt-ot,'tokens_saved_percent':100*(rt-ot)/rt,'solved_problem_runs':sum(o.solved for o in outcomes),'lost_successful_problem_runs':len(losses),'retained_recorded_success_percent':100*(solved-len(losses))/solved,'unique_tasks_lost':sorted({x['task'] for x in losses}),'losses':losses,'per_reference':per_run}
 for arm in ('repair_history','repair_history_tests'):
  last=None
  for threshold in THRESHOLDS:
   d=evaluate(arm,lambda tid,lookup,t=threshold:S.Rule('gbt',lambda prefix,tid=tid,lookup=lookup,t=t:lookup[tid,prefix[-1].iteration]<t),arm,threshold)
   if last:
    assert d['tokens']<=last['tokens'] and d['solved_problem_runs']<=last['solved_problem_runs']
   last=d;data.append(d)
 simple=[]
 for n in (1,2,3,4,5,6,8,10):simple.append(evaluate(f'saturation({n})',lambda tid,lookup,n=n:S.saturation(n)))
 for n in (1,2,3,5,8,10,15,20):simple.append(evaluate(f'fixed({n})',lambda tid,lookup,n=n:S.fixed_budget(n)))
 simple.append(evaluate('stop_on_duplicate',lambda tid,lookup:S.stop_on_duplicate()))
 reference=evaluate('full_reference',lambda tid,lookup:S.reference_rule())
 assert reference['solved_problem_runs']==80 and reference['tokens']==3238237,'Mismatch with documented completed development references'
 for row in data:
  if row['threshold']==0:assert row['tokens']==reference['tokens'] and row['solved_problem_runs']==80
 # Flag dominance on THIS development set; this does not select an operating point.
 allrows=data+simple
 for row in allrows:
  row['dominated_on_development']=any(other['tokens']<=row['tokens'] and other['solved_problem_runs']>=row['solved_problem_runs'] and (other['tokens']<row['tokens'] or other['solved_problem_runs']>row['solved_problem_runs']) for other in allrows)
 result={'scope':'Development exploration only; 4 repetitions of same 30 tasks, not 120 independent tasks. No threshold selected.','threshold_rule':'stop after failed candidate when score < threshold; accept verifier pass first; reflection already paid','thresholds':THRESHOLDS,'reference':reference,'gbt':data,'simple_rules':simple,'limitations':['Scores trained against formal-gated combinational success; these development histories include sequential tasks and simulation-only success.','This sweep is development tuning and must never be presented as reserved benchmark performance.','No inference/feature extraction runtime cost included in saved model-token totals.','Retention is observed replay retention, not a guarantee of future safety.','No independent validation of a threshold chosen after reading this sweep.','Rule can only stop inside recorded histories; no continuation beyond their end is measured.'],'threshold_selected':False}
 (OUT/'tradeoff.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');(OUT/'input_hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
 for name,h in hashes.items():assert sha(ROOT/name)==h,name
 for arm in ('repair_history','repair_history_tests'):
  for lost in (0,1,2,4,7):
   permitted=[x for x in data if x['arm']==arm and x['lost_successful_problem_runs']<=lost]
   best=min(permitted,key=lambda x:x['tokens'])
   print(arm,'loss allowance',lost,'observed losses',best['lost_successful_problem_runs'],'threshold',best['threshold'],'token savings percent',round(best['tokens_saved_percent'],2),'dominated',best['dominated_on_development'])
 print('Saved',OUT)
if __name__=='__main__':main()
