"""Read-only trace of development histories with saved GBT scores. No model calls."""
import json,pathlib,re,sys
VS=pathlib.Path.home()/'mnt/URECA/verifiable-stopping'
RUNS=('longrun_20261004T181353_seed0_reset2/rep_1/run','longrun_20261004T195108_seed0_reset2/rep_1/run','longrun_20261004T195108_seed0_reset2/rep_2/run','longrun_20261004T195108_seed0_reset2/rep_3/run')
P=json.load(open(VS/'results/gbt/text-dev-replay-mac-2026-11-02-r1/predictions.json'))
S={(p['reference'],p['task'],p['iteration']):p for p in P}
def toks(cs):return sum((c.get('input_tokens') or 0)+(c.get('output_tokens') or 0) for c in cs)
def hint(r):
    t=r.get('verifier_output_bounded') or r.get('sim_output') or ''
    h=[l.strip() for l in t.splitlines() if 'Hint' in l or 'Mismatches' in l]
    return ' / '.join(h)[:220]
def trace(task):
    out=[]
    for i,run in enumerate(RUNS,1):
        ref='reference_%d'%i;seen={}
        recs=[json.loads(l) for l in open(VS/'results/ace/longrun'/run/task/'trajectory.jsonl')]
        term=[r for r in recs if r.get('record_type')!='iteration']
        for r in [r for r in recs if r.get('record_type')=='iteration']:
            h=r.get('candidate_hash_norm');rep=seen.get(h);seen.setdefault(h,r['iteration'])
            m=r.get('metric') or {};rf=r.get('reflection') or {};p=S.get((ref,task,r['iteration']))
            out.append({'reference':ref,'iteration':r['iteration'],'action':r.get('coordinator_action'),'rung':r.get('current_rung'),
              'reason':r.get('coordinator_reason'),'temperature':r.get('generation_temperature'),'compile_ok':r.get('compile_ok'),'pass':r.get('pass'),
              'tier':m.get('tier_name'),'mismatch_frac':m.get('mismatch_frac'),'mismatches':r.get('mismatches'),
              'no_improvement_streak':(r.get('context_after') or {}).get('no_improvement_streak'),'dup_gens':r.get('duplicate_generations_this_iteration'),
              'same_code_as_iter':rep,'compile_err':(r.get('compile_output') or '').split('\n')[0][-160:] if not r.get('compile_ok') else '',
              'hint':hint(r),'refl_category':rf.get('failure_category'),'refl_change':(rf.get('recommended_change') or '')[:200],
              'gen_tokens':toks(r.get('generation_calls') or []),'refl_tokens':toks([r.get('reflection_call') or {}]),
              'p_history':p and round(p['probability']['history'],4),'p_history_text':p and round(p['probability']['history_text'],4),
              'text':p and {k:p['features'][k] for k in ('ce_local','ce_constant_index','ce_syntax','ce_seen_before','refl_max_similarity_to_earlier','refl_same_category_streak','refl_cites_error_identifier')},
              'candidate_path':r.get('candidate_path')})
        out[-1]['terminal']=term[-1].get('termination_reason') if term else None
    return out
if __name__=='__main__':
    res={t:trace(t) for t in sys.argv[1:]}
    json.dump(res,open('trace.json','w'),indent=1)
    for t,rows in res.items():
        for r in rows:
            print(f"{t[:7]} {r['reference'][-1]} it{r['iteration']:>2} {str(r['action'])[:22]:22} R{r['rung']} T{r['temperature']} c={int(bool(r['compile_ok']))} pass={int(bool(r['pass']))} mm={r['mismatch_frac'] if r['mismatch_frac'] is None else round(r['mismatch_frac'],3)} streak={r['no_improvement_streak']} rep={r['same_code_as_iter']} dup={r['dup_gens']} tok={r['gen_tokens']}+{r['refl_tokens']} H={r['p_history']} HT={r['p_history_text']} | {r['reason'] and r['reason'][:60]}")
