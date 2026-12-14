import importlib.util, pathlib, hashlib, json, urllib.request
root=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('draft', root/'work/rolling_r4/gen_r4_original.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
records={}
for tid,(_,commit,path,top,project,url,lic,evidence,relationship) in g.SRC.items():
    dst=root/'external_sources/source_audit'/project/commit[:12]/path
    link=url.replace('https://github.com/','https://raw.githubusercontent.com/')+'/'+commit+'/'+path
    raw=urllib.request.urlopen(link,timeout=30).read()
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists() and dst.read_bytes()!=raw: raise RuntimeError('different existing source: '+str(dst))
    dst.write_bytes(raw)
    records[tid]={'url':link,'path':str(dst.relative_to(root)),'sha256':hashlib.sha256(raw).hexdigest()}
    print(tid, len(raw),flush=True)
(root/'work/rolling_r4/recovered_sources.json').write_text(json.dumps(records,indent=2)+'\n')
