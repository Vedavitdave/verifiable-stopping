"""Wave C refit comparison (frozen in plan.json). For the history GBT and the 1x16 history MLP: train on the original
545 labelled decisions vs original + Wave C, same 16 source-family folds, existing duplicate weighting and censoring.
Score both arms on the SAME original held-out rows (original scoring weights) and, separately, the SAME Wave C held-out
rows (Wave C scoring weights). Replay final models on the four saved VerilogEval development runs (frozen grid; no
cutoff selected). No VerilogEval data in fitting. Run on the Mac with .venv-gbt AFTER the C2 audit:
  python3 work/wave_c_refit/experiment.py --c1 <C1 stage root> --c2 <C2 stage root> --c2-audit <audit.json> --out <new folder>
"""
import argparse, hashlib, importlib.util, json, pathlib, platform, statistics, sys, time, warnings
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pooled as P
R = P.R
import numpy as np, joblib, sklearn
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neural_network import MLPClassifier
from sklearn.exceptions import ConvergenceWarning
read, sha = P.read, P.sha
assert sha(R / 'work/text_input_comparison/run.py') == 'a82c6f28f53bed609a9b893d8fdd41fd4c53b025d9e433e962a4608d4c6c7dd5'
spec = importlib.util.spec_from_file_location('tic', R / 'work/text_input_comparison/run.py'); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
assert tuple(T.ARMS['history']) == P.H
PLAN = read(HERE / 'plan.json')
MECH = False
MLP_PLAN = read(R / 'results/neural/mlp-history-2026-12-07-r1/plan.json'); S = MLP_PLAN['model']['settings']
GBT_DIR = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1'; MLP_DIR = R / 'results/neural/mlp-history-2026-12-07-r1'


def mlp(seed):
    return Pipeline([('imputer', SimpleImputer(strategy='constant', fill_value=0, add_indicator=True, keep_empty_features=True)), ('scaler', StandardScaler()),
                     ('mlp', MLPClassifier(hidden_layer_sizes=tuple(S['hidden_layer_sizes']), activation=S['activation'], solver=S['solver'], alpha=S['alpha'],
                                           max_iter=S['max_iter'], max_fun=S['max_fun'], tol=S['tol'], random_state=seed))])


def fit(kind, X, y, w, seed=0):
    m = T.model() if kind == 'gbt' else mlp(seed)
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter('always'); t0 = time.perf_counter()
        m.fit(X, y, **({'gbt__sample_weight': w} if kind == 'gbt' else {'mlp__sample_weight': w}))
        wall = time.perf_counter() - t0
    conv = [str(x.message) for x in ws if issubclass(x.category, ConvergenceWarning)]
    return m, {'wall_s': wall, 'convergence_warnings': conv, 'n_iter': int(m.named_steps['mlp'].n_iter_) if kind == 'mlp' else None}


def pos(m, X): return m.predict_proba(X)[:, list(m.classes_).index(1)]
def brier(p, y, w): p, y, w = map(np.asarray, (p, y, w)); return float(np.sum(w * (p - y) ** 2) / np.sum(w))
def X_(rows): return np.array(T.matrix(rows, P.H), float)


def boot(pa, pb, y, w, gr, rng_seed=0, n=2000):
    G = sorted(set(gr)); num = np.array([(w * ((pa - y) ** 2 - (pb - y) ** 2))[gr == g].sum() for g in G]); den = np.array([w[gr == g].sum() for g in G])
    rng = np.random.default_rng(rng_seed); v = np.array([num[i].sum() / den[i].sum() for i in (rng.integers(0, len(G), len(G)) for _ in range(n))])
    return {'point': float(num.sum() / den.sum()), 'p2.5': float(np.percentile(v, 2.5)), 'p97.5': float(np.percentile(v, 97.5)),
            'fraction_pooled_better': float((v < 0).mean()), 'families': len(G)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--c1', type=pathlib.Path); ap.add_argument('--c2', type=pathlib.Path)
    ap.add_argument('--c2-audit', type=pathlib.Path); ap.add_argument('--out', type=pathlib.Path, required=True)
    ap.add_argument('--mechanics', action='store_true', help='code check on already-known data only; no Wave C, no C2')
    a = ap.parse_args()
    for rel, h in PLAN['frozen_sha256'].items(): assert sha(R / rel) == h, f'frozen file changed: {rel}'
    global MECH; MECH = a.mechanics
    if MECH:
        assert not (a.c1 or a.c2 or a.c2_audit), 'mechanics mode reads no Wave C data'
        o_rows, w_rows, checks = P.mechanics_split()
    else:
        assert a.c1 and a.c2 and a.c2_audit, '--c1, --c2 and --c2-audit are required'
        audit = read(a.c2_audit); assert audit.get('verified') is True and not audit.get('issues'), 'C2 audit not clean'
        o_rows, w_rows, _, checks = P.build({'c1': a.c1, 'c2': a.c2})
    out = a.out; out.mkdir(parents=True, exist_ok=False)
    if MECH: (out / 'MECHANICS_ONLY_NOT_RESULTS.txt').write_text('Code check on already-known data (stage-B runs as a stand-in wave). Not a Wave C result.\n')
    ol = [r for r in o_rows if r['label'] is not None]; wl = [r for r in w_rows if r['label'] is not None]; pl = ol + wl
    assert MECH or len(ol) == 545
    ow = P.variant_weights(ol); tw = P.variant_weights(pl); sw = P.variant_weights(wl)
    Xo, Xw = X_(ol), X_(wl); yo = np.array([r['label'] for r in ol]); yw = np.array([r['label'] for r in wl])
    go = np.array([r['group'] for r in ol]); gw = np.array([r['group'] for r in wl])
    wo_o = np.array([ow[P.key(r)] for r in ol]); wo_p = np.array([tw[P.key(r)] for r in ol]); ww_p = np.array([tw[P.key(r)] for r in wl])
    s_o = wo_o.copy(); s_w = np.array([sw[P.key(r)] for r in wl])            # scoring weights (identical for both arms)
    late_w = np.array([r['state_index'] >= P.LATE_FROM for r in wl])
    saved_gbt = {(p['run_id'], p['state_index']): p['probability'] for p in read(P.ORIG_PRED) if p['scope'] == 'all_decisions' and p['variant'] == 'history'}
    saved_mlp = {(p['run_id'], p['state_index']): p['mlp_heldout_seed0'] for p in read(MLP_DIR / 'predictions.json')}
    seeds = [0] + PLAN['mlp_sensitivity_seeds']
    P_o = {f'{k}_{arm}': np.full(len(ol), np.nan) for k in ('gbt', *[f'mlp_s{s}' for s in seeds]) for arm in ('orig', 'pooled')}
    P_w = {k: np.full(len(wl), np.nan) for k in P_o}
    fitlog = []
    for g in sorted(set(go)):
        tro, tep = go != g, go == g; trw = gw != g; tew = gw == g
        Xtr_p = np.vstack([Xo[tro], Xw[trw]]); ytr_p = np.concatenate([yo[tro], yw[trw]]); wtr_p = np.concatenate([wo_p[tro], ww_p[trw]])
        for kind, sd in [('gbt', 0)] + [('mlp', s) for s in seeds]:
            name = 'gbt' if kind == 'gbt' else f'mlp_s{sd}'
            mo, io = fit(kind, Xo[tro], yo[tro], wo_o[tro], sd); mp, ip = fit(kind, Xtr_p, ytr_p, wtr_p, sd)
            P_o[f'{name}_orig'][tep] = pos(mo, Xo[tep]); P_o[f'{name}_pooled'][tep] = pos(mp, Xo[tep])
            if tew.any():
                P_w[f'{name}_orig'][tew] = pos(mo, Xw[tew]); P_w[f'{name}_pooled'][tew] = pos(mp, Xw[tew])
            fitlog += [{'group': g, 'model': name, 'arm': 'orig', **io}, {'group': g, 'model': name, 'arm': 'pooled', **ip}]
    keys_o = [P.key(r) for r in ol]
    rep_gbt = max(abs(P_o['gbt_orig'][i] - saved_gbt[k]) for i, k in enumerate(keys_o))
    rep_mlp = max(abs(P_o['mlp_s0_orig'][i] - saved_mlp[k]) for i, k in enumerate(keys_o))
    # in mechanics mode the original arm trains on fewer rows, so these differences are expected and only reported
    if not MECH:
        assert rep_gbt < 1e-12 and rep_mlp < 1e-12, (rep_gbt, rep_mlp)
    scores = {}
    for name in ['gbt'] + [f'mlp_s{s}' for s in seeds]:
        a_, b_ = P_o[f'{name}_orig'], P_o[f'{name}_pooled']; c_, d_ = P_w[f'{name}_orig'], P_w[f'{name}_pooled']
        scores[name] = {
            'original_rows': {'rows': len(ol), 'brier_orig': brier(a_, yo, s_o), 'brier_pooled': brier(b_, yo, s_o), 'pooled_minus_orig': boot(b_, a_, yo, s_o, go),
                              'per_family': {g: {'orig': brier(a_[go == g], yo[go == g], s_o[go == g]), 'pooled': brier(b_[go == g], yo[go == g], s_o[go == g])} for g in sorted(set(go))}},
            'wave_c_rows': {'rows': len(wl), 'brier_orig': brier(c_, yw, s_w), 'brier_pooled': brier(d_, yw, s_w), 'pooled_minus_orig': boot(d_, c_, yw, s_w, gw),
                            'per_family': {g: {'rows': int((gw == g).sum()), 'orig': brier(c_[gw == g], yw[gw == g], s_w[gw == g]), 'pooled': brier(d_[gw == g], yw[gw == g], s_w[gw == g])} for g in sorted(set(gw))},
                            'late_positive_mean_p': {arm: float(np.average(v[late_w & (yw == 1)], weights=s_w[late_w & (yw == 1)])) if (late_w & (yw == 1)).any() else None for arm, v in (('orig', c_), ('pooled', d_))},
                            'late_negative_mean_p': {arm: float(np.average(v[late_w & (yw == 0)], weights=s_w[late_w & (yw == 0)])) if (late_w & (yw == 0)).any() else None for arm, v in (('orig', c_), ('pooled', d_))}}}
    # final models: originals are the saved artifacts; pooled are fitted on all pooled labelled rows
    Xp = np.vstack([Xo, Xw]); yp = np.concatenate([yo, yw]); wp = np.concatenate([wo_p, ww_p])
    finals = {}
    for kind, d in (('gbt', 'gbt_pooled'), ('mlp', 'mlp_pooled')):
        m, info = fit(kind, Xp, yp, wp, 0); (out / d).mkdir()
        joblib.dump({'pipeline': m, 'feature_names': list(P.H), 'feature_contract': 'text_input_comparison/v1', 'purpose': 'development-only; Wave C refit comparison',
                     'training_data': f'original 545 + Wave C {len(wl)} labelled decisions; no VerilogEval', 'plan_sha256': sha(HERE / 'plan.json')}, out / d / 'history.joblib')
        assert np.array_equal(pos(joblib.load(out / d / 'history.joblib')['pipeline'], Xp), pos(m, Xp)); finals[d] = info
    replay = run_replay(out)
    data_summary = {'checks': checks, 'original': P.late_evidence(o_rows), 'wave_c': P.late_evidence(w_rows), 'pooled_labelled': len(pl), 'wave_c_held_out_families': sorted(set(gw))}
    decision = decide(scores, replay)
    for n, v in (('data.json', data_summary), ('scores.json', scores), ('fit_log.json', {'folds': fitlog, 'finals': finals, 'environment': {'platform': platform.platform(), 'python': platform.python_version(), 'sklearn': sklearn.__version__}}),
                 ('replay.json', replay), ('decision.json', decision),
                 ('predictions.json', {'original_rows': [{'run_id': k[0], 'state_index': k[1], 'group': go[i], 'label': int(yo[i]), 'weight': float(s_o[i]), **{m: float(v[i]) for m, v in P_o.items()}} for i, k in enumerate(keys_o)],
                                       'wave_c_rows': [{'run_id': r['run_id'], 'state_index': r['state_index'], 'group': r['group'], 'label': r['label'], 'weight': float(s_w[i]), **{m: float(v[i]) for m, v in P_w.items()}} for i, r in enumerate(wl)]})):
        (out / n).write_text(json.dumps(v, indent=1, allow_nan=False) + '\n')
    print(json.dumps({'reproduced': {'gbt': rep_gbt, 'mlp': rep_mlp}, 'brier': {n: {s: (round(v[s]['brier_orig'], 4), round(v[s]['brier_pooled'], 4)) for s in ('original_rows', 'wave_c_rows')} for n, v in scores.items()},
                      'matched': {k: {n: replay['matched'][k][n]['tokens_saved_percent'] for n in ('80', '76')} for k in replay['matched'] if k in ('gbt_orig', 'gbt_pooled', 'mlp_orig', 'mlp_pooled')}, 'decision': decision['outcome']}, indent=1))


def run_replay(out):
    sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
    import text_adapter as A, replay_text as RT
    SE, FB = RT.SE, RT.FB
    preds = {'gbt_orig': A.TextPredictor('history', GBT_DIR), 'gbt_pooled': A.TextPredictor('history', out / 'gbt_pooled'),
             'mlp_orig': A.TextPredictor('history', MLP_DIR), 'mlp_pooled': A.TextPredictor('history', out / 'mlp_pooled')}
    allowed = {r['problem_id'] for r in read(R / 'verilog_eval_demo/subset30.json')['problems']}
    run_dirs = [R / 'results/ace/longrun' / r for r in FB.RUNS]; [FB.validate(p, allowed) for p in run_dirs]
    grid = tuple(read(RT.GRID_SOURCE)['thresholds']); assert list(grid) == PLAN['replay']['grid']
    before = RT.inventory(run_dirs); runs = []; rows = []; checks = 0
    for i, d in enumerate(run_dirs, 1):
        cap = read(d / 'config.json')['hard_cap']; problems = []; lk = {k: {} for k in preds}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs, codes, rs = RT.score_problem(path, cap, preds); checks += RT.future_change_check(recs, codes, rs, cap, preds)
            for r in rs:
                for k in preds: lk[k][path.parent.name, r['iteration']] = r['probability'][k]
                rows.append({'reference': f'reference_{i}', 'task': r['task'], 'iteration': r['iteration'], 'probability': r['probability']})
            problems.append(SE.load_problem(path))
        runs.append((f'reference_{i}', problems, lk))
    sm = {(p['reference'], p['task'], p['iteration']): p['probability'] for p in read(MLP_DIR / 'replay_predictions.json')}
    assert max(abs(r['probability']['gbt_orig'] - sm[r['reference'], r['task'], r['iteration']]['gbt_history']) for r in rows) < 1e-12
    assert max(abs(r['probability']['mlp_orig'] - sm[r['reference'], r['task'], r['iteration']]['mlp_history']) for r in rows) < 1e-12
    ref = RT.evaluate(runs, lambda tid, l: SE.reference_rule()); assert ref['tokens'] == RT.REF_TOKENS and ref['successful_problem_runs'] == RT.REF_SOLVED
    models = {}
    for k in preds:
        models[k] = [{'cutoff': t, **RT.evaluate(runs, lambda tid, l, k=k, t=t: SE.Rule(f'{k}_{t}', lambda prefix, tid=tid, l=l[k], t=t: l[tid, prefix[-1].iteration] < t))} for t in grid]
    rules = {'saturation(5)': RT.evaluate(runs, lambda tid, l: SE.saturation(5)), 'saturation(8)': RT.evaluate(runs, lambda tid, l: SE.saturation(8))}
    matched = {}
    for k, xs in models.items():
        matched[k] = {}
        for need in range(80, 35, -1):
            b = max([x for x in xs if x['successful_problem_runs'] >= need], key=lambda x: (x['tokens_saved_percent'], -x['cutoff']))
            matched[k][str(need)] = {'tokens_saved_percent': b['tokens_saved_percent'], 'cutoff': b['cutoff'], 'kept': b['successful_problem_runs'],
                                     'lost': {t: v['repeats_lost'] for t, v in b['harmed_tasks'].items()}}
    p079 = {}
    for k in preds:
        p079[k] = {}
        for lab, problems, lk in runs:
            pr = next(p for p in problems if p.problem_id == 'Prob079_fsm3onehot')
            sc = [(c.iteration, lk[k]['Prob079_fsm3onehot', c.iteration]) for c in pr.candidates if not c.passed]
            p079[k][lab] = {'solved_at': pr.solve_iteration, 'min_score': min(s for _, s in sc), 'stop_attempt_by_cutoff': {str(t): next((i for i, s in sc if s < t), None) for t in grid}}
    assert RT.inventory(run_dirs) == before
    return {'grid': list(grid), 'models': models, 'rules': rules, 'matched': matched, 'prob079': p079, 'future_change_checks': checks, 'cutoff_selected': False}


def decide(scores, replay):
    """Frozen rule (plan.json 'decision_rule'); reports, never selects a cutoff."""
    D = PLAN['decision_rule']; out = {'per_model': {}}
    for fam, s in (('gbt', 'gbt'), ('mlp', 'mlp_s0')):
        m = replay['matched']; o, p = m[f'{fam}_orig'], m[f'{fam}_pooled']
        gain80 = p['80']['tokens_saved_percent'] - o['80']['tokens_saved_percent']; gain76 = p['76']['tokens_saved_percent'] - o['76']['tokens_saved_percent']
        harm = scores[s]['original_rows']['pooled_minus_orig']['point']; wave = scores[s]['wave_c_rows']['pooled_minus_orig']['point']
        stop_gain = max(gain80, gain76) >= D['stopping_gain_pp']
        out['per_model'][fam] = {'gain_80_pp': gain80, 'gain_76_pp': gain76, 'original_rows_brier_change': harm, 'wave_c_rows_brier_change': wave,
                                 'stopping_gain': stop_gain, 'no_harm_on_original_rows': harm <= D['max_original_brier_increase'],
                                 'wave_c_prediction_improves': wave < 0,
                                 'stopping_loss': min(gain80, gain76) <= -D['stopping_gain_pp']}
    pm = out['per_model'].values()
    if any(v['stopping_gain'] and v['no_harm_on_original_rows'] and v['wave_c_prediction_improves'] for v in pm):
        out['outcome'] = 'supports_fresh_evaluation_and_larger_collection'
    elif any(v['wave_c_prediction_improves'] for v in pm):
        out['outcome'] = 'prediction_only_no_stopping_gain'
    else:
        out['outcome'] = 'no_improvement'
    out['harm_flags'] = {k: (not v['no_harm_on_original_rows']) or v['stopping_loss'] for k, v in out['per_model'].items()}
    out['meaning'] = D['outcomes'][out['outcome']]
    return out


if __name__ == '__main__':
    main()
