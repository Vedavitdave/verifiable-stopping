"""Validate and replay only the four documented completed full-budget development runs.
No NSCC submission, model generation, threshold tuning, or reserved benchmark access.
"""
from pathlib import Path
import argparse,json,subprocess,sys
import replay as B
ROOT=B.ROOT
RUNS=('longrun_20261004T181353_seed0_reset2/rep_1/run','longrun_20261004T195108_seed0_reset2/rep_1/run','longrun_20261004T195108_seed0_reset2/rep_2/run','longrun_20261004T195108_seed0_reset2/rep_3/run')

def validate(path,allowed):
 cfg=json.loads((path/'config.json').read_text())
 if cfg.get('termination')!={'policy':'fixed','n':20} or cfg.get('hard_cap')!=20:raise ValueError('Not a full-budget fixed-20 run')
 if set(cfg.get('problems',[]))!=allowed:raise ValueError('Not exactly the allowed 30 development problems')
 if cfg.get('success_gate') or cfg.get('problems_dir'):raise ValueError('Expected default VerilogEval checkers')
 files=sorted(path.glob('*/trajectory.jsonl'))
 if {p.parent.name for p in files}!=allowed:raise ValueError('Missing or extra development trajectories')
 for p in files:
  rows=B.TR.iterations(p);term=B.TR.terminal(p)
  if not rows or term is None:raise ValueError('Incomplete trajectory: '+str(p))
  if [r['iteration'] for r in rows]!=list(range(1,len(rows)+1)):raise ValueError('Iteration gap')
  if len(rows)>20:raise ValueError('Beyond hard cap')
  reason=term.get('termination_reason','')
  if not (reason=='verifier_pass' or reason.startswith('hard_safety_cap(') or reason=='top_action_exhausted_repeat'):raise ValueError('Early/interrupted reference: '+str(p)+' '+reason)
  if reason.startswith('hard_safety_cap(') and len(rows)!=20:raise ValueError('Incomplete cap')
  if reason=='verifier_pass' and not rows[-1].get('pass'):raise ValueError('Inconsistent success')
  if any(r.get('pass') for r in rows[:-1]):raise ValueError('Continued after success')
  if any(r.get('formal_gate') is not None for r in rows):raise ValueError('Mixed gate contract')
  if any('done_reason' not in c for r in rows for c in (r.get('generation_calls') or [])):raise ValueError('Missing capped-generation telemetry')
  if any(B.code_for(p,r) is None for r in rows):raise ValueError('Candidate source missing: '+str(p))
 return {'path':str(path),'problems':len(files),'candidates':sum(len(B.TR.iterations(p)) for p in files),'config_sha256':B.sha(path/'config.json')}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
 allowed={r['problem_id'] for r in json.loads((ROOT/'verilog_eval_demo/subset30.json').read_text())['problems']}
 base=ROOT/'results/ace/longrun';paths=[base/r for r in RUNS]
 missing=[str(p) for p in paths if not p.is_dir()]
 if missing:raise SystemExit('Download existing completed development runs first. Missing:\n'+'\n'.join(missing))
 audits=[validate(p,allowed) for p in paths] # All preflight checks before writing output or scoring.
 args.out=args.out.resolve();args.out.mkdir(parents=True,exist_ok=False)
 for i,p in enumerate(paths,1):
  subprocess.run([sys.executable,str(Path(__file__).with_name('replay.py')),'--run-dir',str(p),'--model-dir',str(ROOT/'results/gbt/transfer-inputs-b1-b5-2026-10-28-r1'),'--out',str(args.out/f'reference_{i}')],check=True)
 (args.out/'preflight.json').write_text(json.dumps({'completed_references':audits,'purpose':'development replay, fixed smoke thresholds only','reserved_benchmark_untouched':True,'threshold_selected':False},indent=2)+'\n')
 print('Completed four development replays; no operating threshold selected.')
if __name__=='__main__':main()
