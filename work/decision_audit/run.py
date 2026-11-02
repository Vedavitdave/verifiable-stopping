"""Read-only early-stop case review and local inference/feature-preparation timing.
Use existing .venv-gbt. No model generation, checker calls, or threshold tuning.
"""
from pathlib import Path
import difflib,hashlib,json,platform,statistics,sys,time
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'verilog_eval_demo/stopping_eval.py').is_file())
sys.path.insert(0,str(ROOT/'work/benchmark_bridge'))
import replay as B
BASE=ROOT/'results/gbt/full-budget-dev-replay-2026-10-28-r1'
MODELS=ROOT/'results/gbt/transfer-inputs-b1-b5-2026-10-28-r1'
OUT=ROOT/'results/gbt/early-stop-and-cost-2026-10-28-r1'
ARMS=('repair_history','repair_history_tests')

def load(p):return json.loads(p.read_text())
def save(name,v):(OUT/name).write_text(json.dumps(v,indent=2,allow_nan=False)+'\n')
def ms(start):return (time.perf_counter_ns()-start)/1e6
def stats(xs):
 s=sorted(xs)
 def quant(q):
  pos=(len(s)-1)*q;lo=int(pos);hi=min(lo+1,len(s)-1);return s[lo]+(s[hi]-s[lo])*(pos-lo)
 return {'count':len(s),'median_ms':statistics.median(s),'p95_ms':quant(.95),'max_ms':max(s),'total_ms':sum(s)}

def main():
 OUT.mkdir(exist_ok=False);inventory={};references={};allpred={};history_read=[]
 for folder in sorted(BASE.glob('reference_*')):
  meta=load(folder/'summary.json');root=Path(meta['run_dir']);references[folder.name]=root
  allpred[folder.name]={(r['task'],r['iteration'],r['arm']):r for r in load(folder/'predictions.json')}
  inventory.update(load(folder/'input_inventory.json'))
 for rel,h in inventory.items():assert B.sha(ROOT/rel)==h,rel
 # Save the actual failure cases and the change immediately before the eventual successful candidate.
 trade=load(ROOT/'results/gbt/development-threshold-tradeoff-2026-10-28-r1/tradeoff.json');cases=[]
 for row in trade['gbt']:
  if row['arm']!='repair_history' or row['threshold'] not in (.05,.1):continue
  for loss in row['losses']:
   ref,task=loss['reference'],loss['task'];path=references[ref]/task/'trajectory.jsonl';recs=B.TR.iterations(path)
   stop=recs[loss['stop_iteration']-1];success=recs[loss['reference_solve_iteration']-1];prev=recs[loss['reference_solve_iteration']-2]
   pred=allpred[ref][task,loss['stop_iteration'],'repair_history']
   stem=f"{ref}_{task}_cutoff_{row['threshold']}";before=B.code_for(path,prev);after=B.code_for(path,success)
   diff=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile=f"candidate_{prev['iteration']}",tofile=f"candidate_{success['iteration']}"))
   (OUT/(stem+'.diff')).write_text(diff)
   cases.append({**loss,'threshold':row['threshold'],'score_at_stop':pred['probability_score'],'features_at_stop':pred['features'],'compiled_at_stop':stop.get('compile_ok'),'metric_at_stop':stop.get('metric'),'reflection_at_stop':stop.get('reflection'),'reflection_before_success':prev.get('reflection'),'candidate_before_success_compiled':prev.get('compile_ok'),'candidate_before_success_metric':prev.get('metric'),'extra_candidates_until_success':success['iteration']-stop['iteration'],'extra_recorded_model_tokens_until_success':sum(B.tokens(r) for r in recs[stop['iteration']:success['iteration']]),'candidate_before_success_hash':prev.get('candidate_hash'),'successful_candidate_hash':success.get('candidate_hash'),'diff_file':stem+'.diff','source':str(path.relative_to(ROOT))})
 save('early_stop_cases.json',cases)
 # Measure loading separately from per-decision costs. Already-imported libraries / warm file cache.
 loads={arm:[] for arm in ARMS};models={}
 for arm in ARMS:
  for repeat in range(5):
   start=time.perf_counter_ns();models[arm]=B.Predictor(MODELS/(arm+'.joblib'));loads[arm].append(ms(start))
 prepared={};prep_samples=[];prediction={arm:[] for arm in ARMS};combined={arm:[] for arm in ARMS};raw=[]
 recorded_model_ms=[]
 for repeat in range(3):
  for ref,root in references.items():
   cfg=load(root/'config.json')
   for path in sorted(root.glob('*/trajectory.jsonl')):
    start=time.perf_counter_ns();recs=B.TR.iterations(path);history_read.append(ms(start));codes=[]
    for i,r in enumerate(recs):
     start=time.perf_counter_ns();code=B.code_for(path,r);codes.append(code);read_ms=ms(start)
     if r.get('pass'):continue
     start=time.perf_counter_ns();f=B.features(recs[:i+1],cfg['hard_cap'],codes);feature_ms=ms(start);prep=read_ms+feature_ms;prep_samples.append(prep)
     sample={'repeat':repeat,'reference':ref,'task':path.parent.name,'iteration':r['iteration'],'current_source_read_and_hash_ms':read_ms,'feature_extraction_ms':feature_ms,'prediction_ms':{}}
     for arm in ARMS:
      start=time.perf_counter_ns();p=models[arm].predict(f);predict_ms=ms(start)
      assert abs(p-allpred[ref][path.parent.name,r['iteration'],arm]['probability_score'])<1e-12
      prediction[arm].append(predict_ms);combined[arm].append(prep+predict_ms);sample['prediction_ms'][arm]=predict_ms
     raw.append(sample)
     if repeat==0:
      calls=list(r.get('generation_calls') or [])+[r.get('reflection_call') or {}]
      if all(c.get('wall_latency_s') is not None for c in calls):recorded_model_ms.append(sum(c['wall_latency_s'] for c in calls)*1000)
 # Each repeat covers every failed decision from the four full-budget references.
 assert len(prep_samples)==3*971
 for rel,h in inventory.items():assert B.sha(ROOT/rel)==h,rel
 summary={'location':'local Mac CPU; not NSCC compute node','platform':platform.platform(),'python':platform.python_version(),'repetitions':3,'failed_decisions_per_repeat':971,'preparation':stats(prep_samples),'prediction':{a:stats(v) for a,v in prediction.items()},'preparation_plus_prediction':{a:stats(v) for a,v in combined.items()},'model_load_already_imported_dependencies':{a:stats(v) for a,v in loads.items()},'trajectory_json_read_separate':stats(history_read),'recorded_nscc_generator_and_reflector_wall_latency':stats(recorded_model_ms) if recorded_model_ms else None,'original_files_unchanged':True,'all_probabilities_reproduced':True,'limitations':['Warm-process, warm-filesystem local CPU measurements. Library imports/process startup are excluded.','Per-decision preparation includes current candidate file read/hash and recomputing features from cached prefix codes. Reading trajectory JSON is measured separately; live harness need not read it.','Both arms measured on the same feature preparation. Each per-arm total counts preparation once, not the two models together.','Recorded NSCC generation/reflection latency comes from another machine and historical runs; comparison is context, not a controlled speedup experiment.','No GPU-time, energy, queue, verifier-time or economic cost claim. No token-to-time conversion.','Thresholds, predictor parameters, labels and histories unchanged.']}
 save('timing_summary.json',summary);save('timing_samples.json',raw);save('original_input_hashes.json',inventory)
 print(json.dumps({'cases':len(cases),'distinct_tasks':sorted({c['task'] for c in cases}),'preparation':summary['preparation'],'preparation_plus_prediction':summary['preparation_plus_prediction'],'recorded_model_call_context':summary['recorded_nscc_generator_and_reflector_wall_latency']},indent=2))
if __name__=='__main__':main()
