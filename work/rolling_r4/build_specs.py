import importlib.util,sys,json,pathlib,hashlib
root=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
from verilog_eval_demo import task_packager as TP
sp=importlib.util.spec_from_file_location('draft',root/'work/rolling_r4/gen_r4_original.py');g=importlib.util.module_from_spec(sp);sp.loader.exec_module(g)
rec=json.loads((root/'work/rolling_r4/recovered_sources.json').read_text())
checks=json.loads((root/'work/rolling_r4/model_checks.json').read_text())
audit={'schema':'source_audit/v1','audit_id':'source-audit-r4','declared':'2026-10-23: eight draft candidates recovered from Claude outputs/gen_r4.py before local tool checks. Original 52-repository search plan/results unavailable; no claim to have reproduced that search.','repos':{},'candidates':[]}
pins={}
params={'c906_booth_code33':{'SRC_WIDTH':33},'c906_plic_arb4':{'ID_NUM':7,'PRIO_BIT':6},'serv_rf_if':{'WITH_CSR':1,'W':1,'B':0}}
for tid,(_,commit,path,top,project,url,lic,evidence,relationship) in g.SRC.items():
    aid=tid.upper().replace('_','-');pv=rec[tid]
    audit['repos'][project]={'source':'GitHub','url':url,'commit':commit,'license':lic,'license_evidence':evidence}
    audit['candidates'].append({'id':aid,'project':'github:'+project,'repo':project,'path':path,'top':top,'defaults':params.get(tid,{}),'input_bits':sum(w for _,d,w in g.IFACE[tid] if d=='input'),'function':tid.replace('_',' '),'family':'routing' if tid=='serv_rf_if' else 'arithmetic','manual_flags':[]})
    pins[aid]=pv['sha256']
    spec={'schema':'task_spec/v1','task_id':tid,'provenance':{'source':'GitHub','project':project,'project_url':url,'commit':commit,'audit_id':aid,'upstream_file':path,'local_file':pv['path'],'source_sha256':pv['sha256'],'license':lic,'license_evidence':evidence,'screening_record':'verilog_eval_demo/task_specs/source_audit/r4_offline.json','relationship_group':'jotego' if project in ('jt12','jt51') else project,'relationship_note':relationship},'reference':{'top':top,'parameters':params.get(tid,{}),'core_module_name':'pkg_'+tid+'_core','wrapper_note':'Unmodified upstream source, renamed top, zero-based wrapper; shipped parameter defaults fixed explicitly.'},'interface':[{'name':n,'direction':d,'width':w} for n,d,w in g.IFACE[tid]],'description':g.D[tid].replace('the case where','the situation where'),'test':{'max_random_vectors':512,'rule':'vector_rule/v1 directed patterns then 512 seeded random inputs','seed_rule':'int(sha256(task_id).hexdigest()[:8], 16)'},'gate':{'solver_timeout_s':60,'wall_timeout_s':120,'expected_parameters':{}},'formal_available_at_evaluation':True,'validation_candidates':[],'description_audit':{'ai_reviews':[],'human_review':{'status':'pending','reviewer':None,'date':None},'scope':'binary inputs only','scope_check':g.SCOPE[tid],'draft_model_check':checks[tid]},'validation_note':'Draft candidates and Python-model predictions recovered before real-tool qualification. Injected bugs are validation controls only; live collection starts from descriptions.'}
    vectors,_,_=TP.test_vectors(spec,'v5');ws=[w for _,d,w in g.IFACE[tid] if d=='input']
    def vals(v):
        x=int(v,2);out=[];sh=sum(ws)
        for w in ws: sh-=w;out.append((x>>sh)&((1<<w)-1))
        return out
    for cid,expect,kind,desc,code,model in g.CAND[tid]:
        c={'id':cid,'expect':expect,'kind':kind,'description':desc,'code':code}
        if expect=='wrong':
            n=sum(tuple(model(*vals(v)))!=tuple(g.REF[tid](*vals(v))) for v in vectors)
            c['predicted_exposure']={'v5_vectors_distinguishing':n,'basis':'draft Python models, not tool evidence'}
            assert n>0,(tid,cid)
        spec['validation_candidates'].append(c)
    dst=root/'verilog_eval_demo/task_specs'/f'{tid}.json'
    if dst.exists():raise RuntimeError('Refusing existing spec '+str(dst))
    dst.write_text(json.dumps(spec,indent=1)+'\n')
base=root/'verilog_eval_demo/task_specs/source_audit'
for name,obj in [('r4_candidates',audit),('r4_pinned',pins)]:
    dst=base/(name+'.json')
    if dst.exists():raise RuntimeError('Refusing existing registry '+str(dst))
    dst.write_text(json.dumps(obj,indent=1,sort_keys=name.endswith('pinned'))+'\n')
print('Eight specs and r4 registry written; no packages built yet')
