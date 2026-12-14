"""Persist real-tool package results without overwriting existing packages/reports."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
TASKS=('j80_scancode_translator','hazard3_onehot_encode','pulp_divsqrt_iteration','c906_ifu_pre_decd','c906_fcnvt_xtoh_sh','jt51_pm','jt12_eg_step')
reports=HERE/'validation';reports.mkdir(exist_ok=True)
res=[]
for t in TASKS:
    out=reports/f'{t}_v5_r5_validation_r1.json'
    if out.exists():raise RuntimeError('report already exists: '+str(out))
    print('Validating',t,flush=True);start=time.monotonic()
    p=subprocess.run([sys.executable,str(ROOT/'verilog_eval_demo/task_packager.py'),'validate',str(HERE/'specs'/f'{t}.json'),'--out',str(HERE/'packages_v5'),'--package-version','v5','--report',str(out)],cwd=ROOT,text=True,capture_output=True,timeout=420)
    (reports/f'{t}_r1.log').write_text(p.stdout+p.stderr)
    summary=json.loads(out.read_text())['summary'] if out.exists() else {'missing_report':True}
    res.append({'task':t,'exit':p.returncode,'seconds':round(time.monotonic()-start,2),'summary':summary})
    print(t, 'exit',p.returncode,summary,flush=True)
(reports/'mac_summary_r1.json').write_text(json.dumps(res,indent=2)+'\n')
if any(r['exit'] for r in res):sys.exit(1)
