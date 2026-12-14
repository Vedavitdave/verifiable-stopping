"""Replay gbt_history, mlp_history, mlp_history_text8, mlp_history_tfidf on the four saved VerilogEval development runs.
Unchanged adapter for history+text8 inputs; textprep for TF-IDF text. Frozen grid; no cutoff selected; no fitting."""
from pathlib import Path
import sys, json, time, statistics, platform, copy
R = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
import numpy as np, joblib
import text_adapter as A, replay_text as RT, textprep as TP, tfidf_model as TM
SE, FB, B = RT.SE, RT.FB, A.B
OUT = R / 'results/neural/text-mlp-2026-12-07-r1'; BASE = R / 'results/neural/mlp-history-2026-12-07-r1'; GBT_DIR = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'
read = lambda p: json.loads(Path(p).read_text())
def save(n, x): (OUT / n).write_text(json.dumps(x, indent=2, allow_nan=False) + '\n')
MODELS = ('gbt_history', 'mlp_history', 'mlp_history_text8', 'mlp_history_tfidf')

class TfidfPredictor:
    def __init__(self):
        self.art = joblib.load(OUT / 'tfidf_mlp.joblib'); self.m = self.art['model']; self.names = self.art['history_feature_names']; self.pos = list(self.m.classes_).index(1)
    def predict(self, f, comp, rep):
        row = [[np.nan if f[n] is None else float(f[n]) for n in self.names]]
        return float(self.m.predict_proba(np.array(row, dtype=float), [comp], [rep])[0, self.pos])

def main():
    assert (OUT / 'scores.json').exists() and not (OUT / 'replay.json').exists()
    plan = read(OUT / 'plan.json')
    allowed = {r['problem_id'] for r in read(R / 'verilog_eval_demo/subset30.json')['problems']}
    run_dirs = [R / 'results/ace/longrun' / r for r in FB.RUNS]; [FB.validate(p, allowed) for p in run_dirs]
    grid = tuple(read(RT.GRID_SOURCE)['thresholds']); assert list(grid) == plan['replay']['grid']
    ad = {'gbt_history': A.TextPredictor('history', GBT_DIR), 'mlp_history': A.TextPredictor('history', BASE), 'mlp_history_text8': A.TextPredictor('history_text', OUT)}
    tf = TfidfPredictor()
    before = RT.inventory(run_dirs); rows = []; runs = []; mem = []; checks = {'future_change': 0, 'current_record_nontext_change': 0}
    for i, d in enumerate(run_dirs, 1):
        cap = read(d / 'config.json')['hard_cap']; problems = []; lookup = {k: {} for k in MODELS}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs, codes, rs = RT.score_problem(path, cap, ad); checks['future_change'] += RT.future_change_check(recs, codes, rs, cap, ad)
            for r in rs:
                it = r['iteration']; comp, rep, info = TP.texts(recs[:it], (path.parent.name,)); p = tf.predict(r['features'], comp, rep)
                # later attempts rewritten, and non-text fields of the CURRENT record rewritten: TF-IDF text and score must not change
                ch = copy.deepcopy(recs)
                for x in ch[it:]: x['compile_output'] = 'future_secret error'; x['reflection'] = {'failure_category': 'future_secret', 'observed_problem': 'future_secret', 'root_cause': 'future_secret', 'recommended_change': 'future_secret'}; x['pass'] = True
                cur = ch[it - 1]; cur['sim_output'] = 'reference_secret mismatch'; cur['termination_reason'] = 'outcome_secret'; cur['mismatches'] = {'x': 999}; cur['candidate_path'] = 'secret/path.v'
                c2, r2, _ = TP.texts(ch[:it], (path.parent.name,)); assert (c2, r2) == (comp, rep) and tf.predict(r['features'], c2, r2) == p
                checks['future_change'] += 1; checks['current_record_nontext_change'] += 1
                r['probability']['mlp_history_tfidf'] = p
                for k in MODELS: lookup[k][path.parent.name, it] = r['probability'][k]
                rows.append({'reference': 'reference_%d' % i, 'task': r['task'], 'iteration': it, 'features': r['features'], 'compiler_text': comp, 'repair_text': rep, 'probability': r['probability']})
            problems.append(SE.load_problem(path)); mem.append((path.parent.name, recs, codes, cap))
        runs.append(('reference_%d' % i, problems, lookup))
    # controls must reproduce their saved replay probabilities
    g_saved = {(p['reference'], p['task'], p['iteration']): p['probability']['new_history'] for p in read(R / 'results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1/predictions.json')}
    m_saved = {(p['reference'], p['task'], p['iteration']): p['probability']['mlp_history'] for p in read(BASE / 'replay_predictions.json')}
    gd = max(abs(r['probability']['gbt_history'] - g_saved[r['reference'], r['task'], r['iteration']]) for r in rows)
    md = max(abs(r['probability']['mlp_history'] - m_saved[r['reference'], r['task'], r['iteration']]) for r in rows)
    assert gd < 1e-12 and md < 1e-12, (gd, md)
    ref = RT.evaluate(runs, lambda tid, lk: SE.reference_rule()); assert ref['tokens'] == RT.REF_TOKENS and ref['successful_problem_runs'] == RT.REF_SOLVED
    rules = {'saturation(5)': RT.evaluate(runs, lambda tid, lk: SE.saturation(5)), 'saturation(8)': RT.evaluate(runs, lambda tid, lk: SE.saturation(8)),
             'stop_on_duplicate': RT.evaluate(runs, lambda tid, lk: SE.stop_on_duplicate()), 'fixed_budget(5)': RT.evaluate(runs, lambda tid, lk: SE.fixed_budget(5))}
    models = {}
    for k in MODELS:
        models[k] = []; last = None
        for t in grid:
            d = {'model': k, 'cutoff': t, **RT.evaluate(runs, lambda tid, lk, k=k, t=t: SE.Rule(f'{k}_{t}', lambda prefix, tid=tid, lk=lk[k], t=t: lk[tid, prefix[-1].iteration] < t))}
            if t == 0: assert d['tokens'] == RT.REF_TOKENS
            if last: assert d['tokens'] <= last['tokens'] and d['successful_problem_runs'] <= last['successful_problem_runs']
            models[k].append(d); last = d
    prev = read(BASE / 'replay.json')['models']
    for k in ('gbt_history', 'mlp_history'):
        assert [(x['tokens'], x['successful_problem_runs'], x['losses']) for x in models[k]] == [(x['tokens'], x['successful_problem_runs'], x['losses']) for x in prev[k]]
    matched = {}
    for k in MODELS:
        matched[k] = {}
        for need in range(80, 35, -1):
            ok = [x for x in models[k] if x['successful_problem_runs'] >= need]
            b = max(ok, key=lambda x: (x['tokens_saved_percent'], -x['cutoff']))
            matched[k][str(need)] = {'tokens_saved_percent': b['tokens_saved_percent'], 'cutoff': b['cutoff'], 'kept': b['successful_problem_runs'], 'lost_tasks': {t: v['repeats_lost'] for t, v in b['harmed_tasks'].items()}}
    for k, v in rules.items():
        matched[k] = {str(need): ({'tokens_saved_percent': v['tokens_saved_percent'], 'kept': v['successful_problem_runs']} if v['successful_problem_runs'] >= need else None) for need in range(80, 35, -1)}
    p079 = {}
    for k in MODELS:
        p079[k] = {}
        for lab, problems, lk in runs:
            pr = next(p for p in problems if p.problem_id == 'Prob079_fsm3onehot')
            sc = [(c.iteration, lk[k]['Prob079_fsm3onehot', c.iteration]) for c in pr.candidates if not c.passed]
            p079[k][lab] = {'solved_at': pr.solve_iteration, 'scores': [[i, round(s, 4)] for i, s in sc], 'min_score': min(s for _, s in sc), 'first_stop_by_cutoff': {str(t): next((i for i, s in sc if s < t), None) for t in grid}}
    # full per-decision cost, warm, 3 passes, same decisions
    parts = {n: [] for n in ('history_inputs', 'text8_extraction', 'tfidf_text_clean', *[f'predict_{k}' for k in MODELS])}; full = {k: [] for k in MODELS}
    for _ in range(3):
        for tid, recs, codes, cap in mem:
            for i, r in enumerate(recs):
                if r.get('pass'): continue
                pre = recs[:i + 1]
                t0 = time.perf_counter(); h = B.features(pre, cap, codes[:i + 1]); t1 = time.perf_counter(); tx = A.text_inputs(pre); t2 = time.perf_counter()
                comp, rep, _ = TP.texts(pre, (tid,)); t3 = time.perf_counter()
                f = {n: h[n] for n in A.HISTORY}; f.update(tx); pt = {}
                for k in MODELS:
                    s0 = time.perf_counter(); (tf.predict(f, comp, rep) if k == 'mlp_history_tfidf' else ad[k].predict(f)); pt[k] = 1e3 * (time.perf_counter() - s0); parts[f'predict_{k}'].append(pt[k])
                hi, te, tc = 1e3 * (t1 - t0), 1e3 * (t2 - t1), 1e3 * (t3 - t2)
                parts['history_inputs'].append(hi); parts['text8_extraction'].append(te); parts['tfidf_text_clean'].append(tc)
                full['gbt_history'].append(hi + pt['gbt_history']); full['mlp_history'].append(hi + pt['mlp_history'])
                full['mlp_history_text8'].append(hi + te + pt['mlp_history_text8']); full['mlp_history_tfidf'].append(hi + tc + pt['mlp_history_tfidf'])
    q = lambda v: (lambda s: {'n': len(s), 'median_ms': statistics.median(s), 'p95_ms': s[int(0.95 * (len(s) - 1))], 'max_ms': s[-1]})(sorted(v))
    cov = {'compiler_text_nonempty': sum(bool(r['compiler_text']) for r in rows), 'repair_text_nonempty': sum(bool(r['repair_text']) for r in rows),
           'compiler_any_in_vocab': tf.m.compiler.coverage([r['compiler_text'] for r in rows]), 'repair_any_in_vocab': tf.m.repair.coverage([r['repair_text'] for r in rows])}
    after = RT.inventory(run_dirs); assert after == before
    save('replay_predictions.json', rows); save('replay.json', {'reference': ref, 'rules': rules, 'models': models, 'cutoff_selected': False})
    save('matched_retention.json', matched); save('prob079.json', p079)
    save('decision_cost.json', {'parts': {k: q(v) for k, v in parts.items()}, 'full_per_decision': {k: q(v) for k, v in full.items()},
         'environment': {'platform': platform.platform(), 'python': platform.python_version()},
         'note': 'Warm process, records already in memory; full = history inputs (+ text8 extraction or TF-IDF cleaning) + prediction (TF-IDF prediction includes vectorise+SVD+scale+MLP), summed per decision. Excludes process start-up, disk reads and all LLM calls (the reflection itself is already paid in every arm).'})
    save('replay_validation.json', {'failed_states_scored': len(rows), 'checks': checks, 'gbt_reproduces_saved_max_abs_diff': gd, 'mlp_history_reproduces_saved_max_abs_diff': md,
         'controls_grid_identical_to_saved': True, 'monotone_in_cutoff': True, 'source_histories_unchanged': len(before), 'verilogeval_text_coverage_final_vocab': cov, 'cutoff_selected': False})
    print('ok', len(rows), checks, gd, md, cov)
    for k in MODELS: print(k, [(x['cutoff'], round(x['tokens_saved_percent'], 2), x['successful_problem_runs']) for x in models[k]])
    for k in MODELS: print('matched', k, {n: round(matched[k][n]['tokens_saved_percent'], 2) for n in ('80', '79', '78', '77', '76', '75', '74')})
if __name__ == '__main__': main()
