"""Replay the final MLP beside the saved Mac-refit history GBT on the four fixed-20 VerilogEval
development runs, with the unchanged text adapter and replay helpers and the frozen 14-point grid.
No fitting, no cutoff selection, no model/checker calls; histories are hashed before and after."""
from pathlib import Path
import sys, json, time, statistics, platform, hashlib
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
import text_adapter as A, replay_text as RT
SE, FB = RT.SE, RT.FB
OUT = R / 'results/neural/mlp-history-2026-12-07-r1'
GBT_DIR = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'
SAVED = R / 'results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1'
read = lambda p: json.loads(Path(p).read_text())
def save(n, x): (OUT / n).write_text(json.dumps(x, indent=2, allow_nan=False) + '\n')

def main():
    assert (OUT / 'scores.json').exists() and not (OUT / 'replay.json').exists()
    plan = read(OUT / 'plan.json')
    allowed = {r['problem_id'] for r in read(R / 'verilog_eval_demo/subset30.json')['problems']}
    run_dirs = [R / 'results/ace/longrun' / r for r in FB.RUNS]; [FB.validate(p, allowed) for p in run_dirs]
    grid = tuple(read(RT.GRID_SOURCE)['thresholds']); assert grid == RT.TT.THRESHOLDS and list(grid) == plan['replay']['grid']
    preds = {'gbt_history': A.TextPredictor('history', GBT_DIR), 'mlp_history': A.TextPredictor('history', OUT)}
    assert preds['gbt_history'].sha256 == plan['input_sha256']['results/gbt/late-recovery-refit-mac-2026-11-02-r1/history.joblib']
    before = RT.inventory(run_dirs)
    rows = []; runs = []; mem = []; checks = 0
    for i, d in enumerate(run_dirs, 1):
        cap = read(d / 'config.json')['hard_cap']; problems = []; lookup = {k: {} for k in preds}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs, codes, rs = RT.score_problem(path, cap, preds); checks += RT.future_change_check(recs, codes, rs, cap, preds)
            for r in rs:
                for k in preds: lookup[k][path.parent.name, r['iteration']] = r['probability'][k]
                rows.append({'reference': 'reference_%d' % i, **r})
            problems.append(SE.load_problem(path)); mem.append((recs, codes, cap))
        runs.append(('reference_%d' % i, problems, lookup))
    # GBT must reproduce the saved Mac replay probabilities
    mac = {(p['reference'], p['task'], p['iteration']): p['probability']['new_history'] for p in read(SAVED / 'predictions.json')}
    gdiff = max(abs(r['probability']['gbt_history'] - mac[r['reference'], r['task'], r['iteration']]) for r in rows); assert gdiff < 1e-12, gdiff
    ref = RT.evaluate(runs, lambda tid, lk: SE.reference_rule()); assert ref['tokens'] == RT.REF_TOKENS and ref['successful_problem_runs'] == RT.REF_SOLVED
    rules = {'saturation(5)': RT.evaluate(runs, lambda tid, lk: SE.saturation(5)), 'saturation(8)': RT.evaluate(runs, lambda tid, lk: SE.saturation(8)),
             'stop_on_duplicate': RT.evaluate(runs, lambda tid, lk: SE.stop_on_duplicate()), 'fixed_budget(5)': RT.evaluate(runs, lambda tid, lk: SE.fixed_budget(5))}
    saved = read(SAVED / 'replay.json')
    assert rules['saturation(5)'] == saved['saturation(5)']
    models = {}
    for k in preds:
        models[k] = []; last = None
        for t in grid:
            d = {'model': k, 'cutoff': t, **RT.evaluate(runs, lambda tid, lk, k=k, t=t: SE.Rule(f'{k}_{t}', lambda prefix, tid=tid, lk=lk[k], t=t: lk[tid, prefix[-1].iteration] < t))}
            if t == 0: assert d['tokens'] == RT.REF_TOKENS
            if last: assert d['tokens'] <= last['tokens'] and d['successful_problem_runs'] <= last['successful_problem_runs']
            models[k].append(d); last = d
    assert models['gbt_history'] == [{**x, 'model': 'gbt_history'} for x in saved['gbt']['new_history']] or \
        all(a['tokens'] == b['tokens'] and a['successful_problem_runs'] == b['successful_problem_runs'] and a['losses'] == b['losses'] for a, b in zip(models['gbt_history'], saved['gbt']['new_history']))
    p079 = {}
    for k in preds:
        p079[k] = {}
        for lab, problems, lk in runs:
            pr = next(p for p in problems if p.problem_id == 'Prob079_fsm3onehot')
            sc = [(c.iteration, lk[k]['Prob079_fsm3onehot', c.iteration]) for c in pr.candidates if not c.passed]
            p079[k][lab] = {'solved_at': pr.solve_iteration, 'scores': [[i, round(s, 4)] for i, s in sc], 'first_stop_by_cutoff': {str(t): next((i for i, s in sc if s < t), None) for t in grid}}
    # warm prediction cost, same process, same feature dicts
    feats = [r['features'] for r in rows]; tm = {k: [] for k in preds}
    for _ in range(3):
        for f in feats:
            for k, m in preds.items():
                t0 = time.perf_counter(); m.predict(f); tm[k].append(1e3 * (time.perf_counter() - t0))
    def q(v): v = sorted(v); return {'n': len(v), 'median_ms': statistics.median(v), 'p95_ms': v[int(0.95 * (len(v) - 1))], 'max_ms': v[-1]}
    t0 = time.perf_counter(); A.TextPredictor('history', OUT); load_mlp = time.perf_counter() - t0
    t0 = time.perf_counter(); A.TextPredictor('history', GBT_DIR); load_gbt = time.perf_counter() - t0
    after = RT.inventory(run_dirs); assert after == before
    save('replay_predictions.json', [{'reference': r['reference'], 'task': r['task'], 'iteration': r['iteration'], 'features': r['features'], 'probability': r['probability']} for r in rows])
    save('replay.json', {'reference': ref, 'rules': rules, 'models': models, 'cutoff_selected': False})
    save('prob079.json', p079)
    save('prediction_cost.json', {'per_failed_decision_ms_predict_only': {k: q(v) for k, v in tm.items()}, 'model_load_s': {'mlp_history': load_mlp, 'gbt_history': load_gbt},
         'environment': {'machine': platform.machine(), 'system': platform.system(), 'platform': platform.platform(), 'python': platform.python_version()},
         'note': 'Warm process; TextPredictor.predict (row build + predict_proba) on the same 971 feature dicts, interleaved, 3 passes. Feature preparation (shared by both models) and all LLM calls excluded.'})
    save('replay_validation.json', {'failed_states_scored': len(rows), 'future_change_checks': checks, 'gbt_matches_saved_mac_replay_max_abs_diff': gdiff, 'gbt_grid_matches_saved_replay': True,
         'saturation5_matches_saved': True, 'threshold_zero_reproduces_reference': True, 'monotone_in_cutoff': True, 'source_histories_unchanged': len(before), 'cutoff_selected': False,
         'mlp_model_sha256': preds['mlp_history'].sha256, 'gbt_model_sha256': preds['gbt_history'].sha256})
    print('ok', len(rows), checks, gdiff)
    for k in preds: print(k, [(x['cutoff'], round(x['tokens_saved_percent'], 2), x['successful_problem_runs']) for x in models[k]])
    for k, v in rules.items(): print(k, round(v['tokens_saved_percent'], 2), v['successful_problem_runs'])

if __name__ == '__main__': main()
