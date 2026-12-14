"""Pre-registered comparison: small feedforward network vs saved Mac-refit history GBT.
Same 545 rows, same 15 history features, same 16 source-family folds, same weights.
Settings are read from plan.json (written before any neural fit). No VerilogEval data; no source writes."""
from pathlib import Path
import sys, json, hashlib, time, platform, warnings, importlib.util
from collections import Counter, defaultdict
R = Path(__file__).resolve().parents[2]
OUT = R / 'results/neural/mlp-history-2026-12-07-r1'
REF = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'
GROUPING = R / 'results/gbt/checker-information-b1-b7-2026-11-02-r2/grouping.json'
sys.path.insert(0, str(R / 'verilog_eval_demo'))
import numpy as np, joblib, sklearn, scipy
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neural_network import MLPClassifier
from sklearn.exceptions import ConvergenceWarning

read = lambda p: json.loads(Path(p).read_text())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n, x): (OUT / n).write_text(json.dumps(x, indent=2, allow_nan=False) + '\n')

assert sha(R / 'work/text_input_comparison/run.py') == 'a82c6f28f53bed609a9b893d8fdd41fd4c53b025d9e433e962a4608d4c6c7dd5'
spec = importlib.util.spec_from_file_location('tic', R / 'work/text_input_comparison/run.py'); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)

PLAN = read(OUT / 'plan.json'); S = PLAN['model']['settings']; NAMES = tuple(PLAN['data']['features'])
assert NAMES == tuple(T.ARMS['history'])

def mlp(seed):
    return Pipeline([('imputer', SimpleImputer(strategy='constant', fill_value=0, add_indicator=True, keep_empty_features=True)),
                     ('scaler', StandardScaler()),
                     ('mlp', MLPClassifier(hidden_layer_sizes=tuple(S['hidden_layer_sizes']), activation=S['activation'], solver=S['solver'],
                                           alpha=S['alpha'], max_iter=S['max_iter'], max_fun=S['max_fun'], tol=S['tol'], random_state=seed))])

def fit_mlp(X, y, w, seed):
    m = mlp(seed)
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter('always')
        t0 = time.perf_counter(); c0 = time.process_time()
        m.fit(X, y, mlp__sample_weight=w)
        wall, cpu = time.perf_counter() - t0, time.process_time() - c0
    conv = [str(x.message) for x in ws if issubclass(x.category, ConvergenceWarning)]
    other = [f'{x.category.__name__}: {x.message}' for x in ws if not issubclass(x.category, ConvergenceWarning)]
    net = m.named_steps['mlp']
    return m, {'wall_s': wall, 'cpu_s': cpu, 'n_iter': int(net.n_iter_), 'final_loss': float(net.loss_), 'converged': not conv and net.n_iter_ < S['max_iter'], 'convergence_warnings': conv, 'other_warnings': other}

def pos(m, X): return m.predict_proba(X)[:, list(m.classes_).index(1)]
def brier(ps, ys, ws): ps, ys, ws = map(np.asarray, (ps, ys, ws)); return float(np.sum(ws * (ps - ys) ** 2) / np.sum(ws))

def main():
    assert not (OUT / 'scores.json').exists(), 'outputs are written once'
    for rel, h in PLAN['input_sha256'].items(): assert sha(R / rel) == h, rel
    plan_sha = sha(OUT / 'plan.json')
    data = read(REF / 'dataset_with_text.json'); groups = read(GROUPING)['project_to_test_group']
    rows = [r for r in data['rows'] if r['label'] is not None]
    censored = [r for r in data['rows'] if r['label'] is None]
    assert len(rows) == 545 and len(censored) == 15 and Counter(r['label'] for r in rows) == {0: 475, 1: 70}
    assert len({r['task_id'] for r in rows}) == 35 and len({r['run_id'] for r in rows}) == 43
    gp = {(p['run_id'], p['state_index']): p for p in read(REF / 'predictions.json') if p['scope'] == 'all_decisions' and p['variant'] == 'history'}
    assert len(gp) == 545 and set(gp) == {(r['run_id'], r['state_index']) for r in rows}
    # independent weight recomputation (same formula as finalize_mac.py)
    dg = defaultdict(list)
    for r in rows: dg[r['task_id'], tuple(r['features'][n] for n in NAMES)].append(r)
    uniq = Counter(k[0] for k in dg); wrec = {}
    for (task, _), mem in dg.items():
        for r in mem: wrec[r['run_id'], r['state_index']] = 1 / (uniq[task] * len(mem))
    for r in rows:
        k = r['run_id'], r['state_index']; p = gp[k]
        assert p['label'] == r['label'] and p['task_id'] == r['task_id'] and p['group'] == groups[r['project_id']] and abs(p['weight'] - wrec[k]) < 1e-12
        r['weight'] = p['weight']; r['group'] = p['group']
    task_w = Counter();  [task_w.update({r['task_id']: r['weight']}) for r in rows]
    assert all(abs(v - 1) < 1e-9 for v in task_w.values())
    # fold integrity
    G = sorted({r['group'] for r in rows}); assert len(G) == 16
    task_group = defaultdict(set); proj_group = defaultdict(set)
    for r in rows: task_group[r['task_id']].add(r['group']); proj_group[r['project_id']].add(r['group'])
    assert all(len(v) == 1 for v in task_group.values()) and all(len(v) == 1 for v in proj_group.values())
    saved_folds = {f['group']: f for f in read(REF / 'folds.json') if f['scope'] == 'all_decisions'}
    X = np.array(T.matrix(rows, NAMES), dtype=float); y = np.array([r['label'] for r in rows]); w = np.array([r['weight'] for r in rows])
    gr = np.array([r['group'] for r in rows])
    gbt_saved = np.array([gp[r['run_id'], r['state_index']]['probability'] for r in rows])
    mlp_p = np.full(len(rows), np.nan); gbt_refit = np.full(len(rows), np.nan); base_p = np.full(len(rows), np.nan)
    sens = {s: np.full(len(rows), np.nan) for s in PLAN['sensitivity_seeds']}
    costs = []; conv = []; foldcheck = []
    for g in G:
        tr, te = gr != g, gr == g
        trt = {rows[i]['task_id'] for i in np.where(tr)[0]}; tet = {rows[i]['task_id'] for i in np.where(te)[0]}
        trp = {rows[i]['project_id'] for i in np.where(tr)[0]}; tep = {rows[i]['project_id'] for i in np.where(te)[0]}
        assert not trt & tet and not trp & tep and set(y[tr]) == {0, 1}
        assert sorted(trt) == saved_folds[g]['train_tasks'] and sorted(tet) == saved_folds[g]['test_tasks']
        # GBT refit (must reproduce saved held-out predictions) for same-process timing
        gm = T.model(); t0 = time.perf_counter(); c0 = time.process_time(); gm.fit(X[tr], y[tr], gbt__sample_weight=w[tr])
        costs.append({'model': 'gbt', 'group': g, 'train_rows': int(tr.sum()), 'wall_s': time.perf_counter() - t0, 'cpu_s': time.process_time() - c0})
        gbt_refit[te] = pos(gm, X[te])
        m, info = fit_mlp(X[tr], y[tr], w[tr], PLAN['primary_seed'])
        costs.append({'model': 'mlp', 'group': g, 'train_rows': int(tr.sum()), 'wall_s': info['wall_s'], 'cpu_s': info['cpu_s']})
        conv.append({'seed': PLAN['primary_seed'], 'group': g, **{k: v for k, v in info.items() if k not in ('wall_s', 'cpu_s')}})
        # preprocessing fitted on training rows only
        Xi = m.named_steps['imputer'].transform(X[tr]); sc = m.named_steps['scaler']
        assert np.allclose(sc.mean_, Xi.mean(axis=0)) and sc.n_samples_seen_ == tr.sum()
        foldcheck.append({'group': g, 'train_rows': int(tr.sum()), 'test_rows': int(te.sum()), 'test_tasks': sorted(tet), 'test_projects': sorted(tep), 'train_test_task_overlap': 0, 'train_test_project_overlap': 0, 'scaler_fitted_on_train_only': True})
        mlp_p[te] = pos(m, X[te])
        base_p[te] = float(np.sum(w[tr] * y[tr]) / np.sum(w[tr]))
        for s in sens:
            ms, si = fit_mlp(X[tr], y[tr], w[tr], s); sens[s][te] = pos(ms, X[te])
            conv.append({'seed': s, 'group': g, **{k: v for k, v in si.items() if k not in ('wall_s', 'cpu_s')}})
    assert not np.isnan(mlp_p).any()
    gbt_repro = float(np.max(np.abs(gbt_refit - gbt_saved))); assert gbt_repro < 1e-12, gbt_repro
    # scores
    per = {g: {'rows': int((gr == g).sum()), 'tasks': len({rows[i]['task_id'] for i in np.where(gr == g)[0]}), 'positives': int(y[gr == g].sum()),
               'gbt': brier(gbt_saved[gr == g], y[gr == g], w[gr == g]), 'mlp': brier(mlp_p[gr == g], y[gr == g], w[gr == g])} for g in G}
    for d in per.values(): d['mlp_minus_gbt'] = d['mlp'] - d['gbt']
    rng = np.random.default_rng(0); se_m = w * (mlp_p - y) ** 2; se_g = w * (gbt_saved - y) ** 2
    num = np.array([se_m[gr == g].sum() - se_g[gr == g].sum() for g in G]); den = np.array([w[gr == g].sum() for g in G])
    boots = []
    for _ in range(2000):
        idx = rng.integers(0, len(G), len(G)); boots.append(num[idx].sum() / den[idx].sum())
    boots = np.array(boots)
    scores = {'plan_sha256': plan_sha, 'rows': 545, 'groups': 16,
              'brier': {'gbt_saved': brier(gbt_saved, y, w), 'mlp_seed0': brier(mlp_p, y, w), 'constant_training_base_rate': brier(base_p, y, w),
                        **{f'mlp_seed{s}_sensitivity': brier(p, y, w) for s, p in sens.items()}},
              'mlp_minus_gbt': brier(mlp_p, y, w) - brier(gbt_saved, y, w),
              'group_bootstrap_mlp_minus_gbt': {'resamples': 2000, 'mean': float(boots.mean()), 'p2.5': float(np.percentile(boots, 2.5)), 'p97.5': float(np.percentile(boots, 97.5)), 'fraction_mlp_better': float((boots < 0).mean())},
              'groups_mlp_better': sum(d['mlp'] < d['gbt'] - 1e-12 for d in per.values()), 'groups_mlp_worse': sum(d['mlp'] > d['gbt'] + 1e-12 for d in per.values()),
              'per_group': per,
              'gbt_refit_reproduces_saved_max_abs_diff': gbt_repro,
              'late_states_after_attempt_8': {'rows': int(sum(r['features']['candidate_index'] > 8 for r in rows)), 'positives': int(sum(r['label'] for r in rows if r['features']['candidate_index'] > 8)),
                                              'mean_prob_gbt': float(np.mean([gbt_saved[i] for i, r in enumerate(rows) if r['features']['candidate_index'] > 8])),
                                              'mean_prob_mlp': float(np.mean([mlp_p[i] for i, r in enumerate(rows) if r['features']['candidate_index'] > 8]))}}
    # final model on all 545 rows
    fm, finfo = fit_mlp(X, y, w, PLAN['primary_seed'])
    gfm = T.model(); t0 = time.perf_counter(); gfm.fit(X, y, gbt__sample_weight=w); gfit = time.perf_counter() - t0
    saved_gbt = joblib.load(REF / 'history.joblib')['pipeline']
    assert np.max(np.abs(pos(gfm, X) - pos(saved_gbt, X))) < 1e-12
    costs += [{'model': 'mlp', 'group': 'FINAL_all_545', 'train_rows': 545, 'wall_s': finfo['wall_s'], 'cpu_s': finfo['cpu_s']},
              {'model': 'gbt', 'group': 'FINAL_all_545', 'train_rows': 545, 'wall_s': gfit}]
    conv.append({'seed': PLAN['primary_seed'], 'group': 'FINAL_all_545', **{k: v for k, v in finfo.items() if k not in ('wall_s', 'cpu_s')}})
    artifact = {'pipeline': fm, 'feature_names': list(NAMES), 'feature_contract': 'text_input_comparison/v1', 'model_kind': 'MLPClassifier (feedforward, 1 hidden layer)',
                'settings': S, 'seed': PLAN['primary_seed'], 'plan_sha256': plan_sha, 'purpose': 'development-only; not benchmark validated',
                'training_data': 'pooled B1-B7 seed 0 + late-recovery seeds 1-2 (545 labelled states, 43 histories, 35 tasks); no VerilogEval',
                'training_dataset_sha256': sha(REF / 'dataset_with_text.json')}
    joblib.dump(artifact, OUT / 'history.joblib')
    back = joblib.load(OUT / 'history.joblib')
    assert np.array_equal(pos(back['pipeline'], X), pos(fm, X))
    final_in_sample = pos(fm, X)
    preds = [{'run_id': r['run_id'], 'state_index': r['state_index'], 'task_id': r['task_id'], 'project_id': r['project_id'], 'group': r['group'], 'candidate_index': r['features']['candidate_index'],
              'label': int(r['label']), 'weight': r['weight'], 'gbt_heldout': float(gbt_saved[i]), 'mlp_heldout_seed0': float(mlp_p[i]),
              **{f'mlp_heldout_seed{s}': float(p[i]) for s, p in sens.items()}, 'mlp_final_in_sample': float(final_in_sample[i])} for i, r in enumerate(rows)]
    fit = {'per_fold': costs,
           'summary': {m_: {'fold_wall_s_median': float(np.median([c['wall_s'] for c in costs if c['model'] == m_ and c['group'] != 'FINAL_all_545'])),
                            'fold_wall_s_total': float(np.sum([c['wall_s'] for c in costs if c['model'] == m_ and c['group'] != 'FINAL_all_545'])),
                            'final_fit_wall_s': next(c['wall_s'] for c in costs if c['model'] == m_ and c['group'] == 'FINAL_all_545')} for m_ in ('gbt', 'mlp')},
           'environment': {'machine': platform.machine(), 'system': platform.system(), 'platform': platform.platform(), 'python': platform.python_version(), 'sklearn': sklearn.__version__, 'numpy': np.__version__, 'scipy': scipy.__version__, 'joblib': joblib.__version__},
           'note': 'perf_counter wall time on this machine; MLP sensitivity seeds not included in timing; GBT timed by in-process refit that reproduces the saved predictions.'}
    convsum = {'fits': len(conv), 'non_converged': [c for c in conv if not c['converged']], 'max_n_iter': max(c['n_iter'] for c in conv), 'all_converged': all(c['converged'] for c in conv), 'details': conv}
    save('predictions.json', preds); save('fit_costs.json', fit); save('convergence.json', convsum); save('fold_checks.json', {'censored_excluded': 15, 'folds': foldcheck, 'weights_recomputed_match': True, 'each_task_weight_total_1': True, 'tasks_in_one_group': True, 'projects_in_one_group': True, 'folds_match_saved_folds_json': True})
    save('scores.json', scores)
    print(json.dumps({k: scores[k] for k in ('brier', 'mlp_minus_gbt', 'group_bootstrap_mlp_minus_gbt', 'groups_mlp_better', 'groups_mlp_worse')}, indent=1))
    print('converged_all', convsum['all_converged'], 'max_iter_used', convsum['max_n_iter'], 'fit', json.dumps(fit['summary']))

if __name__ == '__main__': main()
