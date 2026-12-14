"""Replay GBT (eventual), eventual MLP, and the next-attempt MLP under R1 (p_next < cutoff) and R2 (1-(1-p_next)^remaining < cutoff)
on the four saved VerilogEval development runs; frozen grid; no fitting; no cutoff selected."""
from pathlib import Path
import sys, json, time, statistics, platform
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
import text_adapter as A, replay_text as RT
SE, FB, B = RT.SE, RT.FB, A.B
OUT = R / 'results/neural/hazard-mlp-2026-12-08-r1'; BASE = R / 'results/neural/mlp-history-2026-12-07-r1'; GBT_DIR = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'
read = lambda p: json.loads(Path(p).read_text())
def save(n, x): (OUT / n).write_text(json.dumps(x, indent=2, allow_nan=False) + '\n')
def r2(p, remaining): return 1.0 - (1.0 - p) ** remaining
SCORES = ('gbt_history', 'mlp_eventual', 'next_R1', 'next_R2')

def main():
    assert (OUT / 'scores.json').exists() and not (OUT / 'replay.json').exists()
    plan = read(OUT / 'plan.json')
    allowed = {r['problem_id'] for r in read(R / 'verilog_eval_demo/subset30.json')['problems']}
    run_dirs = [R / 'results/ace/longrun' / r for r in FB.RUNS]; [FB.validate(p, allowed) for p in run_dirs]
    grid = tuple(read(RT.GRID_SOURCE)['thresholds']); assert list(grid) == plan['stopping_rules']['grid']
    preds = {'gbt_history': A.TextPredictor('history', GBT_DIR), 'mlp_eventual': A.TextPredictor('history', BASE), 'mlp_next': A.TextPredictor('history', OUT)}
    before = RT.inventory(run_dirs); rows = []; runs = []; mem = []; checks = 0
    for i, d in enumerate(run_dirs, 1):
        cap = read(d / 'config.json')['hard_cap']; problems = []; lookup = {k: {} for k in SCORES}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs, codes, rs = RT.score_problem(path, cap, preds); checks += RT.future_change_check(recs, codes, rs, cap, preds)
            for r in rs:
                p = r['probability']; rem = r['features']['remaining_budget']; assert rem == cap - r['iteration']
                sc = {'gbt_history': p['gbt_history'], 'mlp_eventual': p['mlp_eventual'], 'next_R1': p['mlp_next'], 'next_R2': r2(p['mlp_next'], rem)}
                for k in SCORES: lookup[k][path.parent.name, r['iteration']] = sc[k]
                rows.append({'reference': 'reference_%d' % i, 'task': r['task'], 'iteration': r['iteration'], 'features': r['features'], 'probability': p, 'scores': sc})
            problems.append(SE.load_problem(path)); mem.append((recs, codes, cap))
        runs.append(('reference_%d' % i, problems, lookup))
    ms = {(p['reference'], p['task'], p['iteration']): p['probability'] for p in read(BASE / 'replay_predictions.json')}
    gd = max(abs(r['probability']['gbt_history'] - ms[r['reference'], r['task'], r['iteration']]['gbt_history']) for r in rows)
    md = max(abs(r['probability']['mlp_eventual'] - ms[r['reference'], r['task'], r['iteration']]['mlp_history']) for r in rows); assert gd < 1e-12 and md < 1e-12
    ref = RT.evaluate(runs, lambda tid, lk: SE.reference_rule()); assert ref['tokens'] == RT.REF_TOKENS and ref['successful_problem_runs'] == RT.REF_SOLVED
    rules = {'saturation(5)': RT.evaluate(runs, lambda tid, lk: SE.saturation(5)), 'saturation(8)': RT.evaluate(runs, lambda tid, lk: SE.saturation(8)),
             'stop_on_duplicate': RT.evaluate(runs, lambda tid, lk: SE.stop_on_duplicate()), 'fixed_budget(5)': RT.evaluate(runs, lambda tid, lk: SE.fixed_budget(5))}
    models = {}
    for k in SCORES:
        models[k] = []; last = None
        for t in grid:
            d = {'model': k, 'cutoff': t, **RT.evaluate(runs, lambda tid, lk, k=k, t=t: SE.Rule(f'{k}_{t}', lambda prefix, tid=tid, lk=lk[k], t=t: lk[tid, prefix[-1].iteration] < t))}
            if t == 0: assert d['tokens'] == RT.REF_TOKENS
            if last: assert d['tokens'] <= last['tokens'] and d['successful_problem_runs'] <= last['successful_problem_runs']
            models[k].append(d); last = d
    prev = read(BASE / 'replay.json')['models']
    for k, pk in (('gbt_history', 'gbt_history'), ('mlp_eventual', 'mlp_history')):
        assert [(x['tokens'], x['successful_problem_runs'], x['losses']) for x in models[k]] == [(x['tokens'], x['successful_problem_runs'], x['losses']) for x in prev[pk]]
    matched = {}
    for k in SCORES:
        matched[k] = {}
        for need in range(80, 35, -1):
            b = max([x for x in models[k] if x['successful_problem_runs'] >= need], key=lambda x: (x['tokens_saved_percent'], -x['cutoff']))
            matched[k][str(need)] = {'tokens_saved_percent': b['tokens_saved_percent'], 'cutoff': b['cutoff'], 'kept': b['successful_problem_runs'], 'lost_tasks': {t: v['repeats_lost'] for t, v in b['harmed_tasks'].items()}}
    for k, v in rules.items():
        matched[k] = {str(n): ({'tokens_saved_percent': v['tokens_saved_percent'], 'kept': v['successful_problem_runs'], 'lost_tasks': {t: x['repeats_lost'] for t, x in v['harmed_tasks'].items()}} if v['successful_problem_runs'] >= n else None) for n in range(80, 35, -1)}
    p079 = {}
    for k in SCORES:
        p079[k] = {}
        for lab, problems, lk in runs:
            pr = next(p for p in problems if p.problem_id == 'Prob079_fsm3onehot')
            sc = [(c.iteration, lk[k]['Prob079_fsm3onehot', c.iteration]) for c in pr.candidates if not c.passed]
            p079[k][lab] = {'solved_at': pr.solve_iteration, 'scores': [[i, round(s, 5)] for i, s in sc], 'min_score': min(s for _, s in sc), 'max_score_after_attempt_8': max(s for i, s in sc if i > 8),
                            'stop_attempt_by_cutoff': {str(t): next((i for i, s in sc if s < t), None) for t in grid}}
    parts = {'history_inputs': [], **{f'predict_{k}': [] for k in preds}, 'r2_conversion': []}; full = {k: [] for k in SCORES}
    for _ in range(3):
        for recs, codes, cap in mem:
            for i, r in enumerate(recs):
                if r.get('pass'): continue
                t0 = time.perf_counter(); h = B.features(recs[:i + 1], cap, codes[:i + 1]); hi = 1e3 * (time.perf_counter() - t0)
                f = {n: h[n] for n in A.HISTORY}; f.update({n: None for n in A.TEXT}); pt = {}
                for k, m in preds.items():
                    s0 = time.perf_counter(); v = m.predict(f); pt[k] = 1e3 * (time.perf_counter() - s0); parts[f'predict_{k}'].append(pt[k])
                s0 = time.perf_counter(); r2(v, f['remaining_budget']); c2 = 1e3 * (time.perf_counter() - s0); parts['r2_conversion'].append(c2); parts['history_inputs'].append(hi)
                full['gbt_history'].append(hi + pt['gbt_history']); full['mlp_eventual'].append(hi + pt['mlp_eventual']); full['next_R1'].append(hi + pt['mlp_next']); full['next_R2'].append(hi + pt['mlp_next'] + c2)
    q = lambda v: (lambda s: {'n': len(s), 'median_ms': statistics.median(s), 'p95_ms': s[int(0.95 * (len(s) - 1))], 'max_ms': s[-1]})(sorted(v))
    after = RT.inventory(run_dirs); assert after == before
    save('replay_predictions.json', rows); save('replay.json', {'reference': ref, 'rules': rules, 'models': models, 'cutoff_selected': False})
    save('matched_retention.json', matched); save('prob079.json', p079)
    save('decision_cost.json', {'parts': {k: q(v) for k, v in parts.items()}, 'full_per_decision': {k: q(v) for k, v in full.items()}, 'environment': {'platform': platform.platform(), 'python': platform.python_version()},
         'note': 'Warm process; history inputs + prediction (+ R2 conversion), summed per decision; text keys passed as None (unused by these history-only models). Excludes start-up, disk reads and all LLM calls.'})
    save('replay_validation.json', {'failed_states_scored': len(rows), 'future_change_checks': checks, 'gbt_reproduces_saved_max_abs_diff': gd, 'mlp_eventual_reproduces_saved_max_abs_diff': md, 'controls_grid_identical_to_saved': True,
         'remaining_budget_equals_cap_minus_attempt': True, 'monotone_in_cutoff': True, 'source_histories_unchanged': len(before), 'cutoff_selected': False})
    print('ok', len(rows), checks, gd, md)
    for k in SCORES: print(k, [(x['cutoff'], round(x['tokens_saved_percent'], 2), x['successful_problem_runs']) for x in models[k]])
    for k in SCORES: print('matched', k, {n: round(matched[k][n]['tokens_saved_percent'], 2) for n in ('80', '79', '78', '77', '76', '75', '74')})
if __name__ == '__main__': main()
