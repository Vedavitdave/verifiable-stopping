import json,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parents[2]
registry=json.loads((root/'verilog_eval_demo/task_specs/source_audit/r4_candidates.json').read_text())
results=[]
for c in registry['candidates']:
 tid=c['id'].lower().replace('-','_'); report=f'results/task_packages/{tid}_v5_b4_validation_r1.json'
 args=[sys.executable,'verilog_eval_demo/task_packager.py','validate',f'verilog_eval_demo/task_specs/{tid}.json','--out','external_sources/task_packages/v5_collection_b4_r1','--package-version','v5','--report',report]
 print('Checking',tid,flush=True);start=time.monotonic()
 p=subprocess.run(args,cwd=root,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=360)
 (root/'work/rolling_r4'/f'{tid}_validation.log').write_text(p.stdout)
 results.append({'task':tid,'exit':p.returncode,'report':report,'seconds':round(time.monotonic()-start,2)})
 print(tid,'exit',p.returncode,flush=True)
(root/'work/rolling_r4/validation_summary.json').write_text(json.dumps(results,indent=2)+'\n')
if any(r['exit'] for r in results):sys.exit(1)
