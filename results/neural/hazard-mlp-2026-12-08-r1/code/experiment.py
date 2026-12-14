"""Held-out next-attempt MLP vs next-attempt baselines on the 7 Dec rows/folds/weights; final model. Settings from plan.json."""
from pathlib import Path
import sys, json, hashlib, time, platform, warnings, importlib.util
from collections import Counter
R = Path(__file__).resolve().parents[2]
OUT = R / 'results/neural/hazard-mlp-2026-12-08-r1'; BASE = R / 'results/neural/mlp-history-2026-12-07-r1'; REF = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'
import numpy as np, joblib, sklearn, scipy
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neural_network import MLPClassifier
from sklearn.exceptions import ConvergenceWarning
read = lambda p: json.loads(Path(p).read_text()); sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n, x): (OUT / n).write_text(json.dumps(x, indent=2, allow_nan=False) + '\n')
assert sha(R / 'work/text_input_comparison/run.py') == 'a82c6f28f53bed609a9b893d8fdd41fd4c53b025d9e433e962a4608d4c6c7dd5'
spec = importlib.util.spec_from_file_location('tic', R / 'work/text_input_comparison/run.py'); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
PLAN = read(OUT / 'plan.json'); S = PLAN['mlp']['settings']; H = tuple(T.ARMS['history'])
BUCKETS = ((1, 1), (2, 2), (3, 3), (4, 5), (6, 8), (9, 10 ** 6))

def mlp(seed):
    return Pipeline([('imputer', SimpleImputer(strategy='constant', fill_value=0, add_indicator=True, keep_empty_features=True)), ('scaler', StandardScaler()),
                     ('mlp', MLPClassifier(hidden_layer_sizes=tuple(S['hidden_layer_sizes']), activation=S['activation'], solver=S['solver'], alpha=S['alpha'],
                                           max_iter=S['max_iter'], max_fun=S['max_fun'], tol=S['tol'], random_state=seed))])
def fit(X, y, w, seed):
    m = mlp(seed)
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter('always'); t0 = time.perf_counter(); c0 = time.process_time(); m.fit(X, y, mlp__sample_weight=w); wall, cpu = time.perf_counter() - t0, time.process_time() - c0
    net = m.named_steps['mlp']; conv = [str(x.message) for x in ws if issubclass(x.category, ConvergenceWarning)]
    return m, {'wall_s': wall, 'cpu_s': cpu, 'n_iter': int(net.n_iter_), 'final_loss': float(net.loss_), 'converged': not conv and net.n_iter_ < S['max_iter'], 'convergence_warnings': conv,
               'other_warnings': [f'{x.category.__name__}: {x.message}' for x in ws if not issubclass(x.category, ConvergenceWarning)]}
def pos(m, X): return m.predict_proba(X)[:, list(m.classes_).index(1)]
def brier(p, y, w): p, y, w = map(np.asarray, (p, y, w)); return float(np.sum(w * (p - y) ** 2) / np.sum(w))
def bucket(a): return next(i for i, (lo, hi) in enumerate(BUCKETS) if lo <= a <= hi)

def main():
    assert not (OUT / 'scores.json').exists()
    for rel, h in PLAN['input_sha256'].items(): assert sha(R / rel) == h, rel
    plan_sha = sha(OUT / 'plan.json')
    base = read(BASE / 'predictions.json'); NL = {(r['run_id'], r['state_index']): r for r in read(OUT / 'next_labels.json')['rows']}
    data = {(r['run_id'], r['state_index']): r for r in read(REF / 'dataset_with_text.json')['rows']}
    keep = [b for b in base if NL[b['run_id'], b['state_index']]['next_label'] is not None]; assert len(keep) == 545
    rows = [data[b['run_id'], b['state_index']] for b in keep]
    y = np.array([NL[b['run_id'], b['state_index']]['next_label'] for b in keep]); ye = np.array([b['label'] for b in keep])
    w0 = np.array([b['weight'] for b in keep]); tasks = np.array([b['task_id'] for b in keep]); gr = np.array([b['group'] for b in keep])
    tot = Counter()
    for t, v in zip(tasks, w0): tot[t] += v
    w = np.array([v / tot[t] for t, v in zip(tasks, w0)]); assert np.allclose(w, w0)
    att = np.array([r['features']['candidate_index'] for r in rows]); X = np.array(T.matrix(rows, H), float); bt = np.array([bucket(a) for a in att])
    G = sorted(set(gr)); assert len(G) == 16
    p_next = np.full(len(y), np.nan); p_const = p_next.copy(); p_buck = p_next.copy(); sens = {s: p_next.copy() for s in PLAN['mlp']['sensitivity_seeds']}
    costs = []; conv = []
    for g in G:
        tr, te = gr != g, gr == g
        assert not set(tasks[tr]) & set(tasks[te]) and set(y[tr]) == {0, 1}
        m, info = fit(X[tr], y[tr], w[tr], PLAN['mlp']['primary_seed']); p_next[te] = pos(m, X[te])
        sc = m.named_steps['scaler']; assert sc.n_samples_seen_ == tr.sum() and np.allclose(sc.mean_, m.named_steps['imputer'].transform(X[tr]).mean(0))
        costs.append({'group': g, 'wall_s': info['wall_s'], 'cpu_s': info['cpu_s']}); conv.append({'seed': 0, 'group': g, **{k: v for k, v in info.items() if k not in ('wall_s', 'cpu_s')}})
        c = float(np.sum(w[tr] * y[tr]) / np.sum(w[tr])); p_const[te] = c
        rate = {b: (float(np.sum((w * y)[tr & (bt == b)])) + 1.0 * c) / (float(np.sum(w[tr & (bt == b)])) + 1.0) for b in range(len(BUCKETS))}
        p_buck[te] = [rate[b] for b in bt[te]]
        for s in sens:
            ms, si = fit(X[tr], y[tr], w[tr], s); sens[s][te] = pos(ms, X[te]); conv.append({'seed': s, 'group': g, **{k: v for k, v in si.items() if k not in ('wall_s', 'cpu_s')}})
    allp = {'mlp_next': p_next, 'constant': p_const, 'by_attempt': p_buck}
    per = {g: {'rows': int((gr == g).sum()), 'next_positives': int(y[gr == g].sum()), **{k: brier(v[gr == g], y[gr == g], w[gr == g]) for k, v in allp.items()}} for g in G}
    rng = np.random.default_rng(0); idxs = [rng.integers(0, 16, 16) for _ in range(2000)]
    def boot(a, b):
        num = np.array([(w * ((allp[a] - y) ** 2 - (allp[b] - y) ** 2))[gr == g].sum() for g in G]); den = np.array([w[gr == g].sum() for g in G])
        v = np.array([num[i].sum() / den[i].sum() for i in idxs])
        return {'point': float(num.sum() / den.sum()), 'mean': float(v.mean()), 'p2.5': float(np.percentile(v, 2.5)), 'p97.5': float(np.percentile(v, 97.5)), 'fraction_first_better': float((v < 0).mean()),
                'families_first_better': int(sum(per[g][a] < per[g][b] - 1e-12 for g in G)), 'families_first_worse': int(sum(per[g][a] > per[g][b] + 1e-12 for g in G))}
    by_att = {}
    for a in sorted(set(att)):
        k = att == a; by_att[str(int(a))] = {'rows': int(k.sum()), 'next_positives': int(y[k].sum()), **{f'mean_{n}': float(np.average(v[k], weights=w[k])) for n, v in allp.items()}}
    late = att > 8; bs = read(BASE / 'scores.json')['brier']
    scores = {'plan_sha256': plan_sha, 'target': 'NEXT-attempt success (not comparable with eventual-success Brier)', 'rows': 545, 'next_positives': int(y.sum()),
              'brier_next': {k: brier(v, y, w) for k, v in allp.items()}, 'brier_next_sensitivity_seeds': {f'mlp_next_seed{s}': brier(v, y, w) for s, v in sens.items()},
              'paired_family_bootstrap': {'mlp_next_minus_constant': boot('mlp_next', 'constant'), 'mlp_next_minus_by_attempt': boot('mlp_next', 'by_attempt'), 'by_attempt_minus_constant': boot('by_attempt', 'constant')},
              'per_family': per, 'by_attempt': by_att,
              'late_after_attempt_8': {'rows': int(late.sum()), 'next_positives': int(y[late].sum()), 'mean_p_next_mlp': float(p_next[late].mean()), 'max_p_next_mlp': float(p_next[late].max())},
              'eventual_reference_not_comparable': {'source': 'results/neural/mlp-history-2026-12-07-r1/scores.json', 'eventual_brier_gbt': bs['gbt_saved'], 'eventual_brier_mlp': bs['mlp_seed0']}}
    fm, finfo = fit(X, y, w, 0); conv.append({'seed': 0, 'group': 'FINAL', **{k: v for k, v in finfo.items() if k not in ('wall_s', 'cpu_s')}}); costs.append({'group': 'FINAL', 'wall_s': finfo['wall_s']})
    joblib.dump({'pipeline': fm, 'feature_names': list(H), 'feature_contract': 'text_input_comparison/v1', 'target': 'next-attempt success (icarus_and_formal on candidate i+1)',
                 'settings': S, 'seed': 0, 'plan_sha256': plan_sha, 'purpose': 'development-only; not benchmark validated', 'training_data': '545 labelled external states; no VerilogEval'}, OUT / 'history.joblib')
    back = joblib.load(OUT / 'history.joblib')['pipeline']; fin = pos(fm, X); assert np.array_equal(pos(back, X), fin)
    preds = [{'run_id': b['run_id'], 'state_index': b['state_index'], 'task_id': b['task_id'], 'group': b['group'], 'candidate_index': int(att[i]), 'weight': float(w[i]),
              'next_label': int(y[i]), 'eventual_label': int(ye[i]), 'mlp_next': float(p_next[i]), 'constant': float(p_const[i]), 'by_attempt': float(p_buck[i]),
              **{f'mlp_next_seed{s}': float(v[i]) for s, v in sens.items()}, 'mlp_next_final_in_sample': float(fin[i]),
              'eventual_mlp_heldout_7dec': b['mlp_heldout_seed0'], 'eventual_gbt_heldout': b['gbt_heldout']} for i, b in enumerate(keep)]
    save('predictions.json', preds); save('scores.json', scores)
    save('fit_costs.json', {'per_fold': costs, 'fold_wall_s_median': float(np.median([c['wall_s'] for c in costs if c['group'] != 'FINAL'])), 'fold_wall_s_total': float(np.sum([c['wall_s'] for c in costs if c['group'] != 'FINAL'])),
                            'reference': 'same-machine 7 Dec: eventual MLP 0.052 s, GBT 0.044 s median per fold', 'environment': {'platform': platform.platform(), 'python': platform.python_version(), 'sklearn': sklearn.__version__, 'numpy': np.__version__}})
    save('convergence.json', {'fits': len(conv), 'all_converged': all(c['converged'] for c in conv), 'non_converged': [c for c in conv if not c['converged']], 'max_n_iter': max(c['n_iter'] for c in conv), 'details': conv})
    print(json.dumps({'brier_next': scores['brier_next'], 'seeds': scores['brier_next_sensitivity_seeds'], 'boot': {k: (round(v['point'], 4), round(v['p2.5'], 4), round(v['p97.5'], 4), v['families_first_better'], v['families_first_worse']) for k, v in scores['paired_family_bootstrap'].items()}, 'late': scores['late_after_attempt_8']}, indent=1))
    print('converged', all(c['converged'] for c in conv), max(c['n_iter'] for c in conv))
if __name__ == '__main__': main()
