import json,pathlib,urllib.request,urllib.error
root=pathlib.Path(__file__).resolve().parents[2]
r=json.loads((root/'verilog_eval_demo/task_specs/source_audit/r4_candidates.json').read_text())
for project,x in r['repos'].items():
 for filename in ['LICENSE','COPYING','LICENSE.md']:
  url=x['url'].replace('https://github.com/','https://raw.githubusercontent.com/')+'/'+x['commit']+'/'+filename
  try:raw=urllib.request.urlopen(url,timeout=20).read()
  except urllib.error.HTTPError as e:
   if e.code==404:continue
   raise
  p=root/'external_sources/source_audit'/project/x['commit'][:12]/filename
  if p.exists() and p.read_bytes()!=raw:raise RuntimeError('different existing license')
  p.write_bytes(raw);print(project,filename,len(raw),flush=True);break
 else:print(project,'no repository license found; per-file evidence only',flush=True)
