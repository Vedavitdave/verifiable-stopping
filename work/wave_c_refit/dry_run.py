"""Dry run (C1 only, before C2 outcomes are read): rebuild the pooled dataset from saved trajectories and check it.
No fitting, no scoring, no C2 data. Writes dry_run_c1.json."""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pooled as P
C1 = P.R / 'results/ace/late_recovery_c1/late-recovery-c1-r1'
o, w, data, checks = P.build({'c1': C1})
ev_w, ev_o = P.late_evidence(w), P.late_evidence(o)
assert (ev_w['labelled'], ev_w['censored'], ev_w['positive_after_attempt_8']) == (162, 13, 24), ev_w
assert ev_w['censored_runs'] == ['seed_1/serv_rf_if'] and ev_o['positive_after_attempt_8'] == 0
wl = [r for r in w if r['label'] is not None]
sw = P.variant_weights(wl)                                   # Wave C scoring weights (identical for both arms)
pl = [r for r in o + w if r['label'] is not None]
tw = P.variant_weights(pl)                                   # pooled training weights
fam = {}
for r in wl:
    f = fam.setdefault(r['group'], {'rows': 0, 'positive': 0, 'late_positive': 0, 'tasks': set()})
    f['rows'] += 1; f['positive'] += r['label']; f['late_positive'] += int(r['label'] == 1 and r['state_index'] >= 9); f['tasks'].add(r['task_id'])
rep = {'stage_roots': {'c1': str(C1.relative_to(P.R))}, 'c2_read': False, 'checks': checks,
       'original': ev_o, 'wave_c1': ev_w,
       'pooled': {'labelled': len(pl), 'positive': sum(r['label'] for r in pl), 'tasks': len({r['task_id'] for r in pl}), 'families': len({r['group'] for r in pl}),
                  'runs': len({r['run_id'] for r in pl}), 'training_weight_per_task': round(sum(tw.values()) / len({r['task_id'] for r in pl}), 12)},
       'wave_c1_scoring_set_by_family': {g: {**v, 'tasks': sorted(v['tasks'])} for g, v in sorted(fam.items())},
       'wave_c1_scoring_weight_total': round(sum(sw.values()), 9),
       'independence_note': 'Wave C adds runs of 10 EXISTING tasks; it adds no task or family. Late positives come from the runs, tasks and families listed; every state of one run shares one outcome.'}
(pathlib.Path(__file__).resolve().parent / 'dry_run_c1.json').write_text(json.dumps(rep, indent=2) + '\n')
print(json.dumps({k: rep[k] for k in ('checks', 'wave_c1', 'pooled', 'wave_c1_scoring_set_by_family')}, indent=1))
