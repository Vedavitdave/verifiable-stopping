"""Inspect fixed smoke-test policies against full development references; no selection/tuning."""
from pathlib import Path
import json,sys
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'verilog_eval_demo/stopping_eval.py').is_file())
sys.path.insert(0,str(ROOT/'verilog_eval_demo'))
import stopping_eval as S
root=ROOT/'results/gbt/full-budget-dev-replay-2026-10-28-r1'
rows=[]
for p in sorted(root.glob('reference_*')):
 meta=json.loads((p/'summary.json').read_text());smoke=json.loads((p/'smoke_replay.json').read_text())
 probs=[S.load_problem(t) for t in sorted(Path(meta['run_dir']).glob('*/trajectory.jsonl'))]
 reference=[S.replay_problem(t,S.reference_rule()) for t in probs]
 for name,rule in [('baseline_saturation_5',S.saturation(5)),('fixed_5',S.fixed_budget(5)),('stop_on_duplicate',S.stop_on_duplicate())]:
  out=[S.replay_problem(t,rule) for t in probs]
  rows.append({'reference':p.name,'policy':name,'summary':S.summarize(out),'against_full_reference':S.compare(reference,out)})
 for arm in ('repair_history','repair_history_tests'):
  out=[S.Outcome(**{k:v for k,v in o.items() if k not in ('arm','smoke_threshold')}) for o in smoke if o['arm']==arm and o['smoke_threshold']==0.1]
  assert len(out)==30
  rows.append({'reference':p.name,'policy':arm+'_smoke_0.1','summary':S.summarize(out),'against_full_reference':S.compare(reference,out)})
 assert meta['original_files_unchanged']
output={'scope':'Development diagnostics only: four repeated runs of the same 30 tasks, not 120 independent tasks. Fixed 0.1 threshold is a smoke test, not selected/tuned. No reserved benchmark data used.','comparisons':rows}
(root/'development_comparison.json').write_text(json.dumps(output,indent=2)+'\n')
