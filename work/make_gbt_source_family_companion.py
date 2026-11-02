import contextlib,hashlib,io,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
OUT=ROOT/'results/gbt/exploratory-b1-b2-b3-b4-family-r1'
cells=[]
def md(s):cells.append({'cell_type':'markdown','metadata':{},'source':s,'id':hashlib.sha256(s.encode()).hexdigest()[:10]})
def code(s):cells.append({'cell_type':'code','metadata':{},'source':s,'id':hashlib.sha256(s.encode()).hexdigest()[:10],'execution_count':None,'outputs':[]})
md('''# Exploratory GBT update with conservative source-family groups
## tl;dr
B1+B2+B3+B4 provide 241 labelled states from 21 tasks, with 15 unresolved states excluded.
The history-plus-simulation model scores 0.188 versus 0.281 for a training-only constant predictor
(task-weighted Brier error, lower is better). This is exploratory, not a validated stopping controller.
B3 has been verified and included.

## Context & Methods
Fixed existing GBT settings; every task has total weight one. Thirteen held-out source groups;
jt12 and jt51 stay together as jotego; Caliptra and ZipCPU share the Gisselquist group.
CV32e40p is assigned to the PULP family for future pooling. Imputation and all fitting use training groups only.
### Key assumptions
Labels mean later success under this repair policy before the 20-candidate cap. They do not mean
a task is inherently solvable or impossible. Histories within a task are correlated. Ten
runs contribute positive continuation labels. Qadd has known prose ambiguity; exclusion is a
separate declared sensitivity analysis. The checked-only analysis covers a narrower decision set.
''')
code('''import json, math, hashlib
from pathlib import Path
from collections import Counter
ROOT = next(p for p in [Path.cwd(), *Path.cwd().parents] if (p/'verilog_eval_demo/stopping_dataset.py').is_file())
OUT = ROOT/'results/gbt/exploratory-b1-b2-b3-b4-family-r1'
load = lambda name: json.loads((OUT/name).read_text())
summary = load('summary.json')
data = load('dataset_snapshot.json')
groups = load('grouping.json')['project_to_test_group']
print('Batches:', ', '.join(summary['batches']))
print('Original files unchanged during fit:', summary['original_files_unchanged'])
print('Files checked:', summary['original_files_checked'])''')
md('## Data\n### Reconcile saved reports and actual trajectories\nThe input manifest is a local post-download inventory, not a checksum signed on NSCC.')
code('''verification = load('verification.json')
for item in verification:
    print(item['batch'], '| candidates checked:', item['candidate_hashes_checked'], '| labelled:', item['labelled'], '| censored:', item['censored'])
    for diff in item['timing_rounding_differences']:
        print('  Timing rounding only:', diff['task'], diff['field'], diff['saved'], '->', diff['rebuilt'])
assert all(item['all_rows_rebuilt_identically'] for item in verification)
roots = {b: ROOT/'results/ace'/b/(b.replace('_','-')+'-r1') for b in summary['batches']}
steps = {}
for batch, folder in roots.items():
    for traj in (folder/'seed_0').glob('*/trajectory.jsonl'):
        records = [json.loads(line) for line in traj.read_text().splitlines() if line.strip()]
        steps[traj.parent.name] = [r for r in records if r.get('record_type') != 'terminal']
checked = 0
for row in data['rows']:
    if row['label'] is None:
        assert row['censor_reason']
        continue
    later_pass = any(r.get('pass') is True and r['iteration'] > row['state_index'] for r in steps[row['task_id']])
    assert row['label'] == int(later_pass), (row['run_id'],row['state_index'])
    assert row['features']['candidate_index'] == row['state_index']
    assert row['features']['remaining_budget'] == 20 - row['state_index']
    checked += 1
print('Labels independently reconciled to a later accepted candidate:', checked)''')
code('''labelled = [r for r in data['rows'] if r['label'] is not None]
assert len({(r['run_id'],r['state_index']) for r in labelled}) == len(labelled)
print('Label counts:', dict(Counter(r['label'] for r in labelled)))
print('Phases:', dict(Counter(r['diagnostics']['phase'] for r in labelled)))
print('Tasks:', len({r['task_id'] for r in labelled}))
print('Held-out groups:', len({groups[r['project_id']] for r in labelled}))
assert groups['jt12'] == groups['jt51'] == 'family:jotego'
assert groups['caliptra-rtl'] == groups['zipcpu'] == 'family:gisselquist'
assert groups['cv32e40p'] == 'family:pulp-platform'
assert not data['duplicate_state_groups']
print('Duplicate state groups: 0; no rows silently dropped.')''')
md('## Results\n### Recalculate task-weighted errors without the trainer’s aggregation\nBrier error is the weighted mean of (predicted probability − outcome)². Lower is better.\nThe constant probability for each held-out group is computed from its training groups only.')
code('''audit_scores = {}
for scope in ('all_decisions','checked_candidates','all_without_qadd'):
    rows = list(labelled)
    if scope == 'checked_candidates': rows = [r for r in rows if r['diagnostics']['phase']=='after_evaluated']
    if scope == 'all_without_qadd': rows = [r for r in rows if r['task_id']!='oc13_qadd']
    counts = Counter(r['task_id'] for r in rows)
    weights = {(r['run_id'],r['state_index']): 1/counts[r['task_id']] for r in rows}
    lookup = {(r['run_id'],r['state_index']):r for r in rows}
    constants = []
    for group in sorted({groups[r['project_id']] for r in rows}):
        train = [r for r in rows if groups[r['project_id']] != group]
        test = [r for r in rows if groups[r['project_id']] == group]
        rate = sum(weights[r['run_id'],r['state_index']]*r['label'] for r in train)/sum(weights[r['run_id'],r['state_index']] for r in train)
        constants += [(r,rate) for r in test]
    baseline = sum(weights[r['run_id'],r['state_index']]*(p-r['label'])**2 for r,p in constants)/len(counts)
    result = load(scope+'_evaluation.json')
    audit_scores[scope] = {}
    print(scope, '| states:', len(rows), '| baseline:', round(baseline,4))
    for item in summary['scopes'][scope]['comparison']:
        arm = item['arm']
        section = 'formal_subset' if arm=='history_sim_formal' else 'main'
        predictions = [p for p in result[section]['predictions'] if p['arm']==arm]
        assert len(predictions) == len(rows)
        score = sum(weights[p['run_id'],p['state_index']]*(p['probability']-lookup[p['run_id'],p['state_index']]['label'])**2 for p in predictions)/len(counts)
        assert abs(score-item['brier']) < 1e-12
        assert abs(baseline-item['constant_brier']) < 1e-12
        audit_scores[scope][arm] = score
        print(' ', arm.ljust(22), format(score,'.4f'))''')
md('### Model files and readiness\nThese three full-data fits are for inspection only. Held-out scores above come from separate\nmodels that never saw the held-out group. No threshold was selected and no live stopping run occurred.')
code('''import joblib
models = {}
for arm in ('history','history_sim','history_sim_formal'):
    model = joblib.load(OUT/(arm+'.joblib'))
    assert model['dataset_sha256'] == hashlib.sha256((OUT/'dataset_snapshot.json').read_bytes()).hexdigest()
    assert model['parameters'] == summary['parameters']
    models[arm] = model
    print(arm, '| features:', len(model['feature_names']), '| estimators:', model['pipeline'].named_steps['gbt'].n_estimators)
readiness = load('readiness.json')['family_group_criteria']['scopes']
for scope, value in readiness.items():
    print(scope, '| evidence gate:', value['ready'], '| unmet:', [name for name,passed in value['checks'].items() if not passed])
assert all(not value['ready'] for value in readiness.values())''')
md('''## Takeaways
Adding simulation measurements improved all-decision prediction on this small held-out comparison.
Adding formal measurements did not improve that all-decision score further; on checked candidates
alone, simulation and formal additions perform worse than history alone in this fit. Do not choose a final model from these few groups or interpret the score
as token savings. More successful repair histories across different families are still needed.

### Reproduce
Use the existing `.venv-gbt` environment. Run the saved `experiment.py --run-id <new-name>` to
rebuild, verify and refit without overwriting this run. This notebook recalculates the saved results.
All input raw records and older model runs are retained. No package was installed for this update.
''')
namespace={};execution=0
for cell in cells:
    if cell['cell_type']=='code':
        execution+=1;buf=io.StringIO()
        with contextlib.redirect_stdout(buf):exec(compile(cell['source'],'companion_cell_'+str(execution),'exec'),namespace)
        cell['execution_count']=execution;cell['outputs']=[{'output_type':'stream','name':'stdout','text':buf.getvalue()}]
        print(buf.getvalue(),end='')
nb={'nbformat':4,'nbformat_minor':5,'metadata':{'kernelspec':{'name':'python3','display_name':'Project .venv-gbt Python','language':'python'},'language_info':{'name':'python','version':'3.14.6'},'execution_note':'Code cells executed sequentially using existing project Python. JSON schema fields checked; Jupyter frontend rendering not inspected because nbformat/nbclient/IPython are absent.'},'cells':cells}
assert all(c['cell_type'] in ('code','markdown') and isinstance(c['source'],str) and c['id'] for c in cells)
(OUT/'companion.ipynb').write_text(json.dumps(nb,indent=1)+'\n')
(OUT/'independent_score_check.json').write_text(json.dumps(namespace['audit_scores'],indent=2)+'\n')
