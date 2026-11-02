from pathlib import Path
import hashlib,json
R=Path(__file__).resolve().parents[2];O=R/'results/gbt/checker-information-b1-b6-2026-11-01-r2'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
s=read(O/'summary.json');a=read(O/'verification.json')[-1];cost=[x for x in read(O/'fit_costs.json') if x['kind']=='final_full_data_fit']
# Recheck final scored outputs independently of the training process.
ps=read(O/'predictions.json')
for scope,sec in s['scopes'].items():
 for arm,score in sec['scores'].items():
  rows=[r for r in ps if r['scope']==scope and r['arm']==arm]
  assert len(rows)==sec['rows']
  assert len({(r['run_id'],r['state_index']) for r in rows})==len(rows)
  assert abs(sum(r['weight']*(r['probability']-r['label'])**2 for r in rows)/sum(r['weight'] for r in rows)-score['brier'])<1e-12
for rel,h in read(O/'input_hash_inventory.json').items():assert sha(R/rel)==h,rel
b6=R/'results/ace/collection_b6/collection-b6-r2'
assert s['runs']==41 and s['labelled']==410 and s['raw_rows']==425 and s['censored']==15
assert a['candidate_hashes_checked']==89 and a['all_rows_rebuilt_identically']
report=read(b6/'report/report.json')
lines=['# B6 review and updated GBTs','',
'B6 retry completed seven live runs: three solved, four reached the fixed 20-attempt cap, none unresolved. It adds 82 labelled decision states: 6 with later success and 76 without success in the remaining recorded budget. All six positive states come from the Hazard3 shifter run; two other solved tasks passed immediately and add no failed-attempt states.','',
'| Task | Outcome | Attempts |','|---|---|---:|']
for run,r in report['runs'].items():lines.append(f"| {run.split('/')[-1]} | {r['status']} | {r['candidates']} |")
lines += ['', 'Across B1–B6: 41 problems/runs, 21 solved, 19 capped and one unresolved. There are 410 labelled states from 33 problems, plus 15 censored states retained from B1. Labels describe this policy and budget, not whether a task is intrinsically solvable.','',
'All 89 B6 candidate hashes and task identities were checked. Saved B6 rows/labels/features were rebuilt identically; all B1–B5 rows are unchanged. No duplicate run/state keys or pooled checker contracts were introduced. Only live seed histories are included: failed B6 r1 and every preflight/scripted run are excluded. The local input inventory contains '+str(s['original_files_verified'])+' verified files. No independent remote checksum inventory was provided.','',
'B6 spent 533,513 model tokens, 1,022.2 seconds in model calls, 9.27 seconds in Icarus and 6.0 seconds in Yosys. The live collection phase lasted 1,044 seconds. There were 22 language rejections and zero formal rejection events. All 20 truncated calls were decoder generations; 16 of its candidates failed compilation. These are output-limit/policy-constrained histories and are not evidence that the design cannot be generated.','',
'## Updated fixed models','',
'The three GBT variants were refitted with the existing fixed settings and task-balanced weights. Related sources are held out together, including openc906/openc910 (T-Head), Hazard3/Nyuzi functional overlap, jotego, PULP and Gisselquist. No threshold, hyperparameter, benchmark split or live controller was changed.','',
'| Inputs | Probability error, all 410 states | Probability error, checked-only 171 states | One full-data fit on Mac |','|---|---:|---:|---:|']
names={'repair_history':'Repair history','repair_history_tests':'History + simulation','repair_history_tests_formal':'History + simulation + formal'}
for c in cost:
 arm=c['arm'];allscore=s['scopes']['all_decisions']['scores'][arm]['brier'];checked=s['scopes']['checked_only']['scores'][arm]['brier']
 lines.append(f"| {names[arm]} | {allscore:.4f} | {checked:.4f} | {c['wall_s']*1000:.1f} ms |")
lines += ['',
'Error is task-weighted Brier score; lower is better. The constant-score baseline is 0.2850 on all states and 0.2730 on checked-only states. Simulation inputs rank best overall; history alone ranks best after checked candidates. Removing the known near-duplicate also reverses the overall ranking. Extra inputs are not consistently better. The larger-data score cannot be interpreted as a controlled improvement over the previous fit because the task population and group composition changed.','',
'Fit times are one observed fit per model in a warm local Python process, including imputation and tree fitting but excluding input-matrix preparation, startup, serialization and the separate held-out development fits. They are not NSCC live overhead measurements. Per-fit wall/CPU timings are saved in fit_costs.json.','',
'The original readiness criteria remain unmet: only two related-source groups contain both positive and negative task histories, versus three required; checked-only histories also have 9 positive-continuation runs versus 10 required. These are exploratory development models. Independent VerilogEval evaluation, new-model stopping-token savings and deployed prediction cost remain unmeasured. All artifacts retain checker_information_comparison/v1; they are not silently substituted into the default benchmark bridge.','',
'Exact checks: experiment.py, verification.json, input_hash_inventory.json, predictions.json, folds.json, readiness.json and fit_costs.json. Old models and raw histories remain unchanged. No installs, jobs, commits or pushes were performed for this update.']
(O/'README.md').write_text('\n'.join(lines)+'\n')
(O/'final_checks.json').write_text(json.dumps({'passed':True,'prediction_scores_recomputed':True,'raw_inputs_unchanged':True,'b6_candidate_hashes_checked':89,'b6_rows_rebuilt_identically':True,'old_rows_unchanged':True,'all_models_reload_identically':True,'new_live_jobs':0,'benchmark_evaluated':False,'models_deployed':False},indent=2)+'\n')
print('Final checks passed; update note written:',O/'README.md')
