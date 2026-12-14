"""Held-out comparison of four arms on identical rows/folds/weights; final text models. Settings from plan.json."""
from pathlib import Path
import sys, json, hashlib, time, platform, warnings, importlib.util
from collections import Counter
R = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
OUT = R / 'results/neural/text-mlp-2026-12-07-r1'
BASE = R / 'results/neural/mlp-history-2026-12-07-r1'
REF = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(R / 'verilog_eval_demo'))
import numpy as np, joblib, sklearn, scipy
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neural_network import MLPClassifier
from sklearn.exceptions import ConvergenceWarning
import textprep as TP, tfidf_model as TM
read = lambda p: json.loads(Path(p).read_text())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(n, x): (OUT / n).write_text(json.dumps(x, indent=2, allow_nan=False) + '\n')
assert sha(R / 'work/text_input_comparison/run.py') == 'a82c6f28f53bed609a9b893d8fdd41fd4c53b025d9e433e962a4608d4c6c7dd5'
spec = importlib.util.spec_from_file_location('tic', R / 'work/text_input_comparison/run.py'); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
PLAN = read(OUT / 'plan.json'); S = PLAN['mlp']['settings']
H = tuple(T.ARMS['history']); HT = tuple(T.ARMS['history_text']); assert len(H) == 15 and len(HT) == 23
ROOTS = [R/'results/ace'/f'collection_b{i}'/(f'collection-b{i}-r2' if i == 6 else f'collection-b{i}-r1')/'seed_0' for i in range(1, 8)] + \
        [R/'results/ace/late_recovery_a/late-recovery-a-r1/seed_1', R/'results/ace/late_recovery_b/late-recovery-b-r1/seed_2']

def mlp_pipe(seed):
    return Pipeline([('imputer', SimpleImputer(strategy='constant', fill_value=0, add_indicator=True, keep_empty_features=True)), ('scaler', StandardScaler()),
                     ('mlp', MLPClassifier(hidden_layer_sizes=tuple(S['hidden_layer_sizes']), activation=S['activation'], solver=S['solver'], alpha=S['alpha'],
                                           max_iter=S['max_iter'], max_fun=S['max_fun'], tol=S['tol'], random_state=seed))])

def timed(fn):
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter('always'); t0 = time.perf_counter(); c0 = time.process_time(); m = fn(); wall, cpu = time.perf_counter() - t0, time.process_time() - c0
    net = m.named_steps['mlp'] if hasattr(m, 'named_steps') else m.mlp
    conv = [str(x.message) for x in ws if issubclass(x.category, ConvergenceWarning)]
    return m, {'wall_s': wall, 'cpu_s': cpu, 'n_iter': int(net.n_iter_), 'final_loss': float(net.loss_), 'converged': not conv and net.n_iter_ < S['max_iter'],
               'convergence_warnings': conv, 'other_warnings': [f'{x.category.__name__}: {x.message}' for x in ws if not issubclass(x.category, ConvergenceWarning)]}

def pos(m, *a): return m.predict_proba(*a)[:, list(m.classes_).index(1)]
def brier(p, y, w): p, y, w = map(np.asarray, (p, y, w)); return float(np.sum(w * (p - y) ** 2) / np.sum(w))

def training_texts(rows):
    paths = {f'{root.name}/{p.parent.name}': p for root in ROOTS for p in sorted(root.glob('*/trajectory.jsonl'))}
    cache = {}; comp = []; rep = []; info = []
    for r in rows:
        p = paths[r['run_id']]
        if p not in cache: cache[p] = [x for x in (json.loads(l) for l in p.read_text().splitlines() if l.strip()) if x.get('record_type') == 'iteration']
        seq = cache[p]; i = r['state_index']; c, t, inf = TP.texts(seq[:i], (r['task_id'],)); comp.append(c); rep.append(t); info.append(inf)
    return comp, rep, info

def main():
    assert not (OUT / 'scores.json').exists()
    for rel, h in PLAN['input_sha256'].items(): assert sha(R / rel) == h, rel
    audit = read(OUT / 'text_audit.json'); assert audit['both_fields_available_both_sides']
    plan_sha = sha(OUT / 'plan.json')
    base = read(BASE / 'predictions.json'); bk = {(p['run_id'], p['state_index']): p for p in base}
    data = read(REF / 'dataset_with_text.json'); proj_fam = read(R / 'results/gbt/checker-information-b1-b7-2026-11-02-r2/grouping.json')['project_to_test_group']
    rows = [r for r in data['rows'] if r['label'] is not None]; assert len(rows) == 545 and set(bk) == {(r['run_id'], r['state_index']) for r in rows}
    rows = [next(r for r in rows if (r['run_id'], r['state_index']) == (p['run_id'], p['state_index'])) for p in base]   # base order
    y = np.array([p['label'] for p in base]); w = np.array([p['weight'] for p in base]); gr = np.array([p['group'] for p in base])
    assert all(r['label'] == p['label'] and proj_fam[r['project_id']] == p['group'] for r, p in zip(rows, base))
    tasks = np.array([r['task_id'] for r in rows]); fams = gr
    Xh = np.array(T.matrix(rows, H), dtype=float); Xt = np.array(T.matrix(rows, HT), dtype=float)
    t0 = time.perf_counter(); comp, rep, tinfo = training_texts(rows); text_prep_s = time.perf_counter() - t0
    gbt = np.array([p['gbt_heldout'] for p in base]); mlp_saved = np.array([p['mlp_heldout_seed0'] for p in base])
    G = sorted(set(gr)); assert len(G) == 16
    arms = ('mlp_history', 'mlp_history_text8', 'mlp_history_tfidf'); P = {a: np.full(len(y), np.nan) for a in arms}
    sens = {(a, s): np.full(len(y), np.nan) for a in arms[1:] for s in PLAN['mlp']['sensitivity_seeds']}
    costs = []; conv = []; vocab = []
    def fit_arm(a, tr, seed):
        if a == 'mlp_history': return timed(lambda: mlp_pipe(seed).fit(Xh[tr], y[tr], mlp__sample_weight=w[tr]))
        if a == 'mlp_history_text8': return timed(lambda: mlp_pipe(seed).fit(Xt[tr], y[tr], mlp__sample_weight=w[tr]))
        return timed(lambda: TM.TfidfMLP(S, seed).fit(Xh[tr], [comp[i] for i in np.where(tr)[0]], [rep[i] for i in np.where(tr)[0]], y[tr], w[tr], tasks[tr], fams[tr]))
    def predict(a, m, te):
        idx = np.where(te)[0]
        if a == 'mlp_history': return pos(m, Xh[te])
        if a == 'mlp_history_text8': return pos(m, Xt[te])
        return pos(m, Xh[te], [comp[i] for i in idx], [rep[i] for i in idx])
    for g in G:
        tr, te = gr != g, gr == g
        assert not set(tasks[tr]) & set(tasks[te]) and set(y[tr]) == {0, 1}
        for a in arms:
            m, info = fit_arm(a, tr, PLAN['mlp']['primary_seed']); P[a][te] = predict(a, m, te)
            costs.append({'arm': a, 'group': g, 'wall_s': info['wall_s'], 'cpu_s': info['cpu_s']})
            conv.append({'arm': a, 'seed': 0, 'group': g, **{k: v for k, v in info.items() if k not in ('wall_s', 'cpu_s')}})
            if a == 'mlp_history_tfidf':
                assert m.scaler_rows_ == tr.sum() and m.imputer.n_features_in_ == 15
                assert not set(m.compiler.vocab) & {t.lower() for t in set(tasks)} and not set(m.repair.vocab) & {t.lower() for t in set(tasks)}
                idx = np.where(te)[0]
                vocab.append({'group': g, 'compiler_vocab': len(m.compiler.vocab), 'repair_vocab': len(m.repair.vocab), 'compiler_k': m.compiler.k, 'repair_k': m.repair.k,
                              'heldout_compiler_coverage': m.compiler.coverage([comp[i] for i in idx]), 'heldout_repair_coverage': m.repair.coverage([rep[i] for i in idx])})
        for a in arms[1:]:
            for s in PLAN['mlp']['sensitivity_seeds']:
                m, info = fit_arm(a, tr, s); sens[a, s][te] = predict(a, m, te)
                conv.append({'arm': a, 'seed': s, 'group': g, **{k: v for k, v in info.items() if k not in ('wall_s', 'cpu_s')}})
    repro = float(np.max(np.abs(P['mlp_history'] - mlp_saved))); assert repro < 1e-12, repro
    allp = {'gbt_history': gbt, **P}
    per = {g: {'rows': int((gr == g).sum()), 'positives': int(y[gr == g].sum()), **{a: brier(p[gr == g], y[gr == g], w[gr == g]) for a, p in allp.items()}} for g in G}
    rng = np.random.default_rng(0); idxs = [rng.integers(0, 16, 16) for _ in range(2000)]
    def boot(a, b):
        num = np.array([(w * ((allp[a] - y) ** 2 - (allp[b] - y) ** 2))[gr == g].sum() for g in G]); den = np.array([w[gr == g].sum() for g in G])
        v = np.array([num[i].sum() / den[i].sum() for i in idxs])
        return {'point': float(num.sum() / den.sum()), 'mean': float(v.mean()), 'p2.5': float(np.percentile(v, 2.5)), 'p97.5': float(np.percentile(v, 97.5)), 'fraction_first_better': float((v < 0).mean()),
                'families_first_better': int(sum(per[g][a] < per[g][b] - 1e-12 for g in G)), 'families_first_worse': int(sum(per[g][a] > per[g][b] + 1e-12 for g in G))}
    late = np.array([r['features']['candidate_index'] > 8 for r in rows])
    scores = {'plan_sha256': plan_sha, 'rows': 545, 'brier': {a: brier(p, y, w) for a, p in allp.items()},
              'brier_sensitivity_seeds': {f'{a}_seed{s}': brier(p, y, w) for (a, s), p in sens.items()},
              'paired_family_bootstrap': {f'{a}_minus_{b}': boot(a, b) for a in ('mlp_history_text8', 'mlp_history_tfidf') for b in ('mlp_history', 'gbt_history')} | {'mlp_history_tfidf_minus_mlp_history_text8': boot('mlp_history_tfidf', 'mlp_history_text8')},
              'per_family': per, 'mlp_history_refit_reproduces_7dec_max_abs_diff': repro,
              'late_states_after_attempt_8': {'rows': int(late.sum()), 'positives': int(y[late].sum()), **{f'mean_prob_{a}': float(p[late].mean()) for a, p in allp.items()}},
              'training_text_missing': {'compile_output_missing': sum(i['compile_output_missing'] for i in tinfo), 'reflection_missing': sum(i['reflection_missing'] for i in tinfo)}}
    # final models on all 545 rows
    allrows = np.ones(len(y), bool)
    f8, i8 = fit_arm('mlp_history_text8', allrows, 0); ft, it = fit_arm('mlp_history_tfidf', allrows, 0)
    conv += [{'arm': 'mlp_history_text8', 'seed': 0, 'group': 'FINAL', **{k: v for k, v in i8.items() if k not in ('wall_s', 'cpu_s')}},
             {'arm': 'mlp_history_tfidf', 'seed': 0, 'group': 'FINAL', **{k: v for k, v in it.items() if k not in ('wall_s', 'cpu_s')}}]
    costs += [{'arm': 'mlp_history_text8', 'group': 'FINAL', 'wall_s': i8['wall_s']}, {'arm': 'mlp_history_tfidf', 'group': 'FINAL', 'wall_s': it['wall_s']}]
    meta = {'settings': S, 'seed': 0, 'plan_sha256': plan_sha, 'purpose': 'development-only; not benchmark validated', 'training_data': '545 labelled external states (no VerilogEval)'}
    joblib.dump({'pipeline': f8, 'feature_names': list(HT), 'feature_contract': 'text_input_comparison/v1', **meta}, OUT / 'history_text.joblib')
    joblib.dump({'model': ft, 'history_feature_names': list(H), 'text_contract': 'textprep.py sha ' + sha(HERE / 'textprep.py'), **meta}, OUT / 'tfidf_mlp.joblib')
    b8 = joblib.load(OUT / 'history_text.joblib')['pipeline']; bt = joblib.load(OUT / 'tfidf_mlp.joblib')['model']
    fin8 = pos(f8, Xt); fint = pos(ft, Xh, comp, rep)
    assert np.array_equal(pos(b8, Xt), fin8) and np.array_equal(pos(bt, Xh, comp, rep), fint)
    final_vocab = {'compiler': ft.compiler.vocab, 'repair': ft.repair.vocab, 'compiler_k': ft.compiler.k, 'repair_k': ft.repair.k,
                   'svd_top_terms': {f: ([[m.vocab[j] for j in np.argsort(-np.abs(m.svd.components_[c]))[:8]] for c in range(m.k)] if m.k else []) for f, m in (('compiler', ft.compiler), ('repair', ft.repair))}}
    preds = [{'run_id': p['run_id'], 'state_index': p['state_index'], 'task_id': p['task_id'], 'group': p['group'], 'candidate_index': p['candidate_index'], 'label': p['label'], 'weight': p['weight'],
              'gbt_history': float(gbt[i]), **{a: float(P[a][i]) for a in arms}, **{f'{a}_seed{s}': float(v[i]) for (a, s), v in sens.items()},
              'final_in_sample_text8': float(fin8[i]), 'final_in_sample_tfidf': float(fint[i]), 'compiler_text': comp[i], 'repair_text': rep[i]} for i, p in enumerate(base)]
    summ = {a: {'fold_wall_s_median': float(np.median([c['wall_s'] for c in costs if c['arm'] == a and c['group'] != 'FINAL'])),
                'fold_wall_s_total': float(np.sum([c['wall_s'] for c in costs if c['arm'] == a and c['group'] != 'FINAL']))} for a in arms}
    save('predictions.json', preds); save('vocabulary.json', {'per_fold': vocab, 'final': final_vocab})
    save('fit_costs.json', {'per_fold': costs, 'summary': summ, 'training_text_preparation_s_all_545': text_prep_s,
                            'gbt_history_reference': 'see results/neural/mlp-history-2026-12-07-r1/fit_costs.json (same machine): median fold 0.044 s',
                            'environment': {'platform': platform.platform(), 'python': platform.python_version(), 'sklearn': sklearn.__version__, 'numpy': np.__version__, 'scipy': scipy.__version__}})
    save('convergence.json', {'fits': len(conv), 'all_converged': all(c['converged'] for c in conv), 'non_converged': [c for c in conv if not c['converged']], 'max_n_iter': max(c['n_iter'] for c in conv), 'details': conv})
    save('scores.json', scores)
    print(json.dumps({'brier': scores['brier'], 'boot': {k: (round(v['point'], 4), round(v['p2.5'], 4), round(v['p97.5'], 4), v['families_first_better'], v['families_first_worse']) for k, v in scores['paired_family_bootstrap'].items()}}, indent=1))
    print('converged', all(c['converged'] for c in conv), 'vocab', [(v['compiler_vocab'], v['repair_vocab']) for v in vocab][:4], 'fit', json.dumps(summ))

if __name__ == '__main__': main()
