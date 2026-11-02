"""Build attempts.csv from trace.json (read-only). Eventual outcome is shown for diagnosis only."""
import json,csv
T=json.load(open('trace.json'));ids={}
with open('attempts.csv','w',newline='') as fh:
    w=csv.writer(fh)
    w.writerow(['task','repeat','attempt','action','rung','temperature','coordinator_reason','compiled','passed','mismatches_of_200','checker_feedback','code_id_shared_across_repeats','same_code_as_attempt','duplicates_rejected_before_this','no_improvement_streak','explanation_category','explanation_recommended_change','generation_tokens','reflection_tokens','cumulative_tokens','p_history','p_history_text','eventual_outcome_DIAGNOSIS_ONLY'])
    for task,rows in T.items():
        reps={}
        for r in rows: reps.setdefault(r['reference'],[]).append(r)
        for ref,rs in reps.items():
            solved=next((x['iteration'] for x in rs if x['pass']),None);cum=0
            for r in rs:
                cum+=r['gen_tokens']+r['refl_tokens']
                h=r['candidate_path'];
                fb=r['compile_err'].split('error:')[-1].strip() if r['compile_err'] else r['hint'].replace('Hint: ','')
                w.writerow([task,ref[-1],r['iteration'],r['action'],r['rung'],r['temperature'],r['reason'],int(bool(r['compile_ok'])),int(bool(r['pass'])),r['mismatches'],fb[:160],r['code_id'],r['same_code_as_iter'] or '',r['dup_gens'],r['no_improvement_streak'],r['refl_category'] or '',r['refl_change'][:160],r['gen_tokens'],r['refl_tokens'],cum,r['p_history'] if r['p_history'] is not None else '',r['p_history_text'] if r['p_history_text'] is not None else '',f'solved at attempt {solved}' if solved else 'not solved'])
