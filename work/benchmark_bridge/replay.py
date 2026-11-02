"""Offline, development-only GBT inference bridge. No generator/checker calls.
Only allowlisted subset30 trajectories are read. Never changes live termination.
"""
from pathlib import Path
import argparse, difflib, hashlib, json, math, sys
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'verilog_eval_demo/stopping_dataset.py').is_file())
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import joblib
from ace import trajectory as TR
from ace._reuse import candidate_hash, normalize_code
import stopping_eval as SE

HISTORY=('candidate_index','remaining_budget','current_rung','highest_rung_so_far','distinct_actions_so_far','no_improvement_streak','compile_failures_so_far','last_compiled','duplicate_generations_so_far','truncated_generations_so_far','cumulative_tokens','last_step_tokens','last_edit_fraction','min_novelty','candidate_lines')
SIM=('sim_mismatch_fraction','best_mismatch_fraction_so_far','mismatch_fraction_change')

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def tokens(r):
 calls=list(r.get('generation_calls') or [])+[r.get('reflection_call') or {}]
 return sum((c.get('input_tokens') or 0)+(c.get('output_tokens') or 0) for c in calls)
def frac(r):
 m=r.get('metric') or {}
 return m.get('mismatch_frac') if m.get('frac_comparable',True) else None

def code_for(path,r):
 name=r.get('candidate_path')
 if not name:return None
 for base in (path.parent.parent,path.parent):
  p=base/name
  if p.is_file():
   text=p.read_text()
   if r.get('candidate_hash') and candidate_hash(text)!=r['candidate_hash']:raise ValueError('Candidate hash mismatch: '+str(p))
   return text
 return None

def features(prefix,cap,codes):
 """Inputs are a prefix and its codes, never a terminal outcome or future row."""
 if not prefix or len(prefix)!=len(codes):raise ValueError('Need one code slot per nonempty prefix')
 if [r['iteration'] for r in prefix]!=list(range(1,len(prefix)+1)):raise ValueError('Non-contiguous prefix')
 if cap<len(prefix):raise ValueError('Candidate exceeds hard cap')
 if any(r.get('formal_gate') is not None for r in prefix):raise ValueError('Default-benchmark bridge refuses gated histories')
 cur=prefix[-1];prev=prefix[:-1];calls=[c for r in prefix for c in (r.get('generation_calls') or [])]
 # Old records omit done_reason. Do not silently convert unavailable telemetry to zero truncations.
 trunc=sum(c.get('done_reason')=='length' for c in calls) if calls and all('done_reason' in c for c in calls) else None
 fs=[frac(r) for r in prefix if frac(r) is not None];prior=[frac(r) for r in prev if frac(r) is not None]
 distance=lambda a,b:1-difflib.SequenceMatcher(None,normalize_code(a),normalize_code(b)).ratio()
 code_ok=all(c is not None for c in codes)
 out={'candidate_index':cur['iteration'],'remaining_budget':cap-cur['iteration'],'current_rung':cur.get('current_rung'),'highest_rung_so_far':max((r['current_rung'] for r in prefix if r.get('current_rung') is not None),default=None),'distinct_actions_so_far':len({r['coordinator_action'] for r in prefix if r.get('coordinator_action')}),'no_improvement_streak':int((cur.get('context_after') or {}).get('no_improvement_streak') or 0),'compile_failures_so_far':sum(not r.get('compile_ok') for r in prefix),'last_compiled':int(bool(cur.get('compile_ok'))),'duplicate_generations_so_far':sum(int(r.get('duplicate_generations_this_iteration') or 0) for r in prefix),'truncated_generations_so_far':trunc,'cumulative_tokens':sum(tokens(r) for r in prefix),'last_step_tokens':tokens(cur),'last_edit_fraction':distance(codes[-2],codes[-1]) if prev and code_ok else None,'min_novelty':min(distance(c,codes[-1]) for c in codes[:-1]) if prev and code_ok else None,'candidate_lines':len(codes[-1].splitlines()) if codes[-1] is not None else None,'sim_mismatch_fraction':frac(cur),'best_mismatch_fraction_so_far':min(fs) if fs else None,'mismatch_fraction_change':frac(cur)-prior[-1] if frac(cur) is not None and prior else None}
 assert set(out)==set(HISTORY+SIM)
 return out

class Predictor:
 def __init__(self,path):
  # Only load a locally generated, trusted artifact; joblib is not safe for untrusted files.
  self.path=Path(path);self.artifact=joblib.load(path);self.names=tuple(self.artifact['feature_names'])
  if self.artifact.get('feature_contract')!='reduced_numeric_inputs/v1':raise ValueError('Wrong model contract')
  if self.names not in (HISTORY,HISTORY+SIM):raise ValueError('Unsupported feature names or order')
  classes=list(self.artifact['pipeline'].classes_)
  if set(classes)!={0,1}:raise ValueError('Need both binary classes')
  self.positive=classes.index(1)
 def predict(self,values):
  if set(values)!=set(HISTORY+SIM):raise ValueError('Incomplete/unexpected feature contract')
  row=[]
  for n in self.names:
   v=values[n]
   if v is not None and (isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v)):raise ValueError('Invalid numeric input '+n)
   row.append(math.nan if v is None else v)
  p=float(self.artifact['pipeline'].predict_proba([row])[0,self.positive])
  if not 0<=p<=1:raise ValueError('Invalid predicted score')
  return p

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--run-dir',type=Path,required=True);ap.add_argument('--model-dir',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
 args.run_dir=args.run_dir.resolve();args.model_dir=args.model_dir.resolve();args.out=args.out.resolve()
 subset=json.loads((ROOT/'verilog_eval_demo/subset30.json').read_text());allowed={r['problem_id'] for r in subset['problems']}
 cfg=json.loads((args.run_dir/'config.json').read_text())
 if cfg.get('success_gate') or cfg.get('problems_dir'):raise ValueError('Expected default benchmark run')
 if not set(cfg['problems'])<=allowed:raise ValueError('Run includes reserved/non-development problems')
 paths=sorted(args.run_dir.glob('*/trajectory.jsonl'))
 if not paths or any(p.parent.name not in allowed for p in paths):raise ValueError('Non-development trajectory or empty run')
 args.out.mkdir(parents=True,exist_ok=False)
 models={a:Predictor(args.model_dir/(a+'.joblib')) for a in ('repair_history','repair_history_tests')}
 before={str(p.relative_to(ROOT)):sha(p) for p in args.run_dir.rglob('*') if p.is_file()}
 output=[];outcomes=[];skipped=[];baseline=[];missing={}
 for path in paths:
  recs=TR.iterations(path);term=TR.terminal(path)
  if not recs or term is None:
   skipped.append({'task':path.parent.name,'reason':'no evaluated candidate or terminal record'});continue
  if any(r.get('problem_id')!=path.parent.name for r in recs):raise ValueError('Problem identity mismatch')
  codes=[];scores={a:{} for a in models};run=SE.load_problem(path)
  baseline.append(SE.replay_problem(run,SE.reference_rule()))
  for i,r in enumerate(recs):
   codes.append(code_for(path,r))
   if r.get('pass'):continue # verifier success takes precedence; never ask GBT whether to reject a pass
   f=features(recs[:i+1],cfg['hard_cap'],codes)
   for name in f:
    if f[name] is None:missing[name]=missing.get(name,0)+1
   for arm,m in models.items():
    p=m.predict(f);scores[arm][r['iteration']]=p
    output.append({'task':path.parent.name,'iteration':r['iteration'],'arm':arm,'features':f,'probability_score':p})
  for arm in models:
   # Fixed smoke-test thresholds only. Neither tuned, selected, nor proposed as a research policy.
   for threshold in (0.0,0.1,1.0):
    rule=SE.Rule(f'{arm}_smoke_{threshold}',lambda prefix,s=scores[arm],t=threshold:s[prefix[-1].iteration]<t)
    o=SE.replay_problem(run,rule)
    outcomes.append({'arm':arm,'smoke_threshold':threshold,**vars(o)})
    if threshold==0:assert o.solved==baseline[-1].solved and o.tokens==baseline[-1].tokens and o.stop_iteration==baseline[-1].stop_iteration
 after={str(p.relative_to(ROOT)):sha(p) for p in args.run_dir.rglob('*') if p.is_file()}
 assert before==after,'Original development histories changed'
 def save(name,value):(args.out/name).write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')
 save('predictions.json',output);save('smoke_replay.json',outcomes);save('input_inventory.json',before)
 save('summary.json',{'purpose':'Development integration smoke test only; no benchmark efficacy claim or selected threshold','run_dir':str(args.run_dir),'models':{a:{'path':str(m.path),'sha256':sha(m.path)} for a,m in models.items()},'problems_replayed':len(baseline),'skipped':skipped,'failed_states_scored':len(output)//len(models),'features_missing_by_state':missing,'original_files_unchanged':True,'reference_passthrough_threshold_zero_checked':True,'scope':'subset30 allowlist; no reserved benchmark tasks read','limitations':[('Schema-v2 history predates capped collection; integration evidence only.' if cfg.get('trajectory_schema_version',2)<3 else 'Full-budget development history; still not a reserved benchmark result.'),'Sequential tasks may occur in development set; training is combinational only. This is interface coverage, not validated sequential transfer.','Missing truncation telemetry is represented as missing, not zero.','Prediction target remains formal-gated training success; benchmark success is simulation-defined.','Replay only stops earlier within recorded histories. No recovery beyond reference endings is observed.',('Historical saturation stops are retained; this is not a full-budget panel.' if (cfg.get('termination') or {}).get('policy')=='saturation' else 'Reference ends at its recorded pass, cap or action exhaustion; outcomes beyond that are unknown.'),'Smoke thresholds 0, 0.1 and 1 were fixed to exercise plumbing; no operational threshold chosen.']})
 print(json.dumps({'output':str(args.out),'problems':len(baseline),'failed_states_scored':len(output)//len(models),'skipped':len(skipped),'original_files_unchanged':True},indent=2))
if __name__=='__main__':main()
