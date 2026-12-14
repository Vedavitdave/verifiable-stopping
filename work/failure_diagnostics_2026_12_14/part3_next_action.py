"""Part 3: when is the next action decided, and what can a stopping controller know about it from the prefix alone?

Harness facts (verilog_eval_demo/run_ace_loop.py, ace/coordinator.py; read, not run):
  iteration k:  decide()            -> action for k from the rung state left by k-1 (pure read)
                generate            -> a DUPLICATE candidate is routed by route_duplicate(): escalate a rung, or at the top
                                       rung one diversity retry with the rung's entry action at a bumped temperature
                evaluate (Icarus [+ formal gate])
                observe_evaluation  -> should_escalate(): repeat or no-improvement streak >= 2 raises current_rung and sets
                                       pending_rung_entry (the escalation for k+1 is fixed HERE)
                reflect             -> reflection text for k
                write record k      -> includes context_after (current_rung, pending_rung_entry, ...)
  stop decision after k happens between record k and decide() for k+1.
So the PLANNED next rung and action (entry action if pending, else repair_in_place) are fixed by record k's context_after,
from the prefix only. What is NOT knowable: duplicate routing during k+1's generation (depends on k+1's sampled code), the
diversity-retry temperature bump, and the generated code. Temperature otherwise is a per-action constant (actions.py).
"""
import json
import numpy as np, pandas as pd
import common as C

ENTRY = {0: 'repair_in_place', 1: 'reset_resample', 2: 'reason_then_generate'}


def planned(rec):
    ca = rec.get('context_after') or {}
    rung = ca.get('current_rung'); pend = bool(ca.get('pending_rung_entry'))
    return rung, pend, (ENTRY.get(rung, 'repair_in_place') if pend else 'repair_in_place')


def scan(trajs, source):
    out = []
    for rid, path in trajs:
        recs = C.iterations(path)
        for k, r in enumerate(recs):
            if r.get('pass') or k + 1 >= len(recs):          # no stop decision after a pass; last record has no next attempt
                continue
            nxt = recs[k + 1]; rung, pend, act = planned(r)
            atts = nxt.get('generation_attempts') or []
            out.append({'source': source, 'run_id': rid, 'attempt': r['iteration'],
                        'current_rung': r.get('current_rung'), 'planned_next_rung': rung, 'planned_pending_entry': pend, 'planned_next_action': act,
                        'actual_next_rung': nxt.get('current_rung'), 'actual_next_action': nxt.get('coordinator_action'),
                        'next_first_generation_action': atts[0]['action'] if atts else None,
                        'next_first_generation_rung': atts[0]['rung'] if atts else None,
                        'next_had_duplicate': bool(nxt.get('duplicate_generations_this_iteration')),
                        'next_temperature': nxt.get('generation_temperature'),
                        'next_first_attempt_temperature': atts[0]['temperature'] if atts else None})
    return pd.DataFrame(out)


def summarise(df):
    res = {}
    for src, d in df.groupby('source'):
        n = len(d)
        res[src] = {
            'stop_decisions': n, 'runs': d.run_id.nunique(),
            'planned_rung_differs_from_current_rung': int((d.planned_next_rung != d.current_rung).sum()),
            'planned_entry_action_pending': int(d.planned_pending_entry.sum()),
            'planned_rung_equals_first_generation_rung': int((d.planned_next_rung == d.next_first_generation_rung).sum()),
            'planned_action_equals_first_generation_action': int((d.planned_next_action == d.next_first_generation_action).sum()),
            'planned_action_equals_final_action_of_next': int((d.planned_next_action == d.actual_next_action).sum()),
            'next_attempt_had_duplicate_routing': int(d.next_had_duplicate.sum()),
            'final_action_differs_and_duplicate': int(((d.planned_next_action != d.actual_next_action) & d.next_had_duplicate).sum()),
            'final_action_differs_without_duplicate': int(((d.planned_next_action != d.actual_next_action) & ~d.next_had_duplicate).sum()),
            'first_attempt_temperature_by_planned_action': d.groupby('planned_next_action').next_first_attempt_temperature.agg(lambda s: sorted(set(s.dropna().round(3)))).to_dict(),
            'by_band': {b: {'decisions': int(len(s)), 'planned_rung_differs': int((s.planned_next_rung != s.current_rung).sum()),
                            'planned_entry_pending': int(s.planned_pending_entry.sum())}
                        for b, s in d.assign(band=d.attempt.map(C.band)).groupby('band')}}
    return res


def run(D):
    import replay_text as RT
    TI = C.traj_index()
    train = scan([(rid, TI[rid][0]) for rid in sorted(set(D.run_id))], 'training_pooled_runs')
    refs = []
    for i, d in enumerate([C.R / 'results/ace/longrun' / r for r in RT.FB.RUNS], 1):
        refs += [(f'reference_{i}/{p.parent.name}', p) for p in sorted(d.glob('*/trajectory.jsonl'))]
    ve = scan(refs, 'verilogeval_development')
    df = pd.concat([train, ve], ignore_index=True)
    # leakage audit: the planned fields come from record k only; check the training feature current_rung equals record k's rung
    df.to_csv(C.OUT / 'part3_planned_vs_actual.csv', index=False)
    s = summarise(df); C.save_json('part3_next_action_summary.json', s)
    return df, s
