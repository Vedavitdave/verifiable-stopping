"""LSTM sequence experiment (implements plan.json, frozen before any LSTM fit on real labels).

Does the ORDER of earlier repair attempts help predict eventual verified success and improve stopping?
  * lstm_sequence: a small LSTM over states 1..k of the decision's own run (memory reset per run)
  * lstm_current : CONTROL, same architecture on the current 15-input vector only (length-1 sequence)
  * comparators  : the saved pooled history GBT and 1x16 MLP (results/neural/wave-c-refit-r1), same 821
                   labelled decisions, folds and weights
Held-out error from 16 source-family folds; final models replayed on the four VerilogEval development
references with the frozen grid (evaluation only; no cutoff selected). Needs numpy, scipy, sklearn, joblib
(.venv-gbt). No model generations, simulators or checkers are called.

  .venv-gbt/bin/python work/lstm_sequence_2026_12_10/experiment.py --out results/neural/lstm-sequence-2026-12-10-r1
  (--mechanics: code check with per-run RANDOM labels and short fits; numbers are meaningless)
"""
import argparse, copy, json, pathlib, platform, statistics, sys, time
HERE = pathlib.Path(__file__).resolve().parent
R = HERE.parents[1]
for p in (HERE, R / 'work/wave_c_refit', R / 'work/benchmark_bridge_text'):
    sys.path.insert(0, str(p))
import numpy as np, scipy, sklearn, joblib  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
import lstm as L  # noqa: E402
import pooled as P  # noqa: E402  (unchanged: H, key, variant_weights, LATE_FROM)

read, sha = P.read, P.sha
PLAN = read(HERE / 'plan.json'); ST = PLAN['settings']
INPUTS = HERE / 'inputs/pooled_inputs.json'
WC = R / 'results/neural/wave-c-refit-r1'
ARMS = ('lstm_sequence', 'lstm_current')
H = P.H
MECH = {'on': False, 'maxiter': None}


# ---------------------------------------------------------------- data
def load():
    d = read(INPUTS); assert tuple(d['history_inputs']) == H
    rows = [r for r in d['rows'] if r['label'] is not None]
    assert len(rows) == 821
    if MECH['on']:                                   # random per-run labels, both classes present
        rng = np.random.default_rng(12345); lab = {}
        for rid in sorted({r['run_id'] for r in rows}): lab[rid] = int(rng.random() < 0.3)
        assert len(set(lab.values())) == 2
        rows = [{**r, 'label': lab[r['run_id']]} for r in rows]
    runs = {}
    for i, r in enumerate(rows): runs.setdefault(r['run_id'], []).append(i)
    for rid, ix in runs.items():
        assert [rows[i]['state_index'] for i in ix] == list(range(1, len(ix) + 1)), rid
    X = np.array([[np.nan if r['features'][n] is None else float(r['features'][n]) for n in H] for r in rows])
    y = np.array([r['label'] for r in rows], float); grp = np.array([r['group'] for r in rows])
    tw = P.variant_weights(rows); orig = [r for r in rows if r['part'] == 'original']; wave = [r for r in rows if r['part'] == 'wave_c']
    ow = P.variant_weights(orig); sw = P.variant_weights(wave)
    w_pool = np.array([tw[P.key(r)] for r in rows])
    w_split = np.array([(ow if r['part'] == 'original' else sw)[P.key(r)] for r in rows])
    return d, rows, runs, X, y, grp, w_pool, w_split


def prep():
    return Pipeline([('imputer', SimpleImputer(strategy='constant', fill_value=0, add_indicator=True, keep_empty_features=True)), ('scaler', StandardScaler())])


def tensors(arm, idx, Z, runs, rows, y=None, w=None):
    """Batch for decisions idx (sequence arm: their whole runs, which are entirely inside idx)."""
    if arm == 'lstm_current':
        I = np.asarray(idx)[:, None]; X = Z[I]
    else:
        rids = sorted({rows[i]['run_id'] for i in idx}); s = set(int(i) for i in idx)
        assert all(set(runs[r]) <= s for r in rids), 'a run is split across train/test'
        T = max(len(runs[r]) for r in rids); I = -np.ones((len(rids), T), int); X = np.zeros((len(rids), T, Z.shape[1]))
        for b, r in enumerate(rids): ix = runs[r]; I[b, :len(ix)] = ix; X[b, :len(ix)] = Z[ix]
    if y is None: return X, I
    m = I >= 0; Y = np.where(m, y[np.maximum(I, 0)], 0.0); Wt = np.where(m, w[np.maximum(I, 0)], 0.0)
    return X, I, Y, Wt


def fit_arm(arm, idx, X, y, w, runs, rows, seed):
    pp = prep().fit(X[idx]); Z = pp.transform(X)
    Xt, I, Y, Wt = tensors(arm, idx, Z, runs, rows, y, w)
    t0 = time.perf_counter()
    S, th, info = L.fit(Xt, Y, Wt, ST['hidden'], seed, ST['alpha'], MECH['maxiter'] or ST['maxiter'], ST['maxfun'], ST['gtol'])
    info['wall_s'] = time.perf_counter() - t0; info['inputs'] = int(Z.shape[1]); info['parameters'] = S.size
    return {'arm': arm, 'seed': seed, 'pre': pp, 'd': int(Z.shape[1]), 'theta': th}, info


def shapes(m): return L.Shapes(m['d'], ST['hidden'])


def predict(m, idx, X, runs, rows):
    Z = m['pre'].transform(X); Xt, I = tensors(m['arm'], idx, Z, runs, rows)
    Pt = L.forward(shapes(m), m['theta'], Xt); out = {}
    for b in range(I.shape[0]):
        for t in range(I.shape[1]):
            if I[b, t] >= 0: out[int(I[b, t])] = float(Pt[b, t])
    return np.array([out[int(i)] for i in idx])


def score_steps(m, Zseq):
    """All-step scores for ONE sequence (k, d) of already-preprocessed vectors."""
    if m['arm'] == 'lstm_current':
        return L.forward(shapes(m), m['theta'], Zseq[:, None, :])[:, 0]
    return L.forward(shapes(m), m['theta'], Zseq[None])[0]


def causality_train(m, idx, X, runs, rows, p_heldout, rng):
    """Prediction at state k from the batched pass == prefix-only pass == pass with later states replaced by noise."""
    Z = m['pre'].transform(X); worst = 0.0; n = 0; pos = {int(i): j for j, i in enumerate(idx)}
    for rid in sorted({rows[i]['run_id'] for i in idx}):
        ix = runs[rid]; full = Z[ix]
        for k in range(1, len(ix) + 1):
            pre = score_steps(m, full[:k])[-1]
            noisy = full.copy(); noisy[k:] = rng.normal(0, 25, noisy[k:].shape)
            nz = score_steps(m, noisy)[k - 1]
            worst = max(worst, abs(pre - p_heldout[pos[ix[k - 1]]]), abs(nz - pre)); n += 1
    assert worst < 1e-12, worst
    return n, worst


# ---------------------------------------------------------------- scoring
def brier(p, y, w): return float(np.sum(w * (p - y) ** 2) / np.sum(w))


def boot(pa, pb, y, w, gr, n=None):
    n = n or ST['bootstrap']; G = sorted(set(gr))
    num = np.array([(w * ((pa - y) ** 2 - (pb - y) ** 2))[gr == g].sum() for g in G]); den = np.array([w[gr == g].sum() for g in G])
    rng = np.random.default_rng(0); v = np.array([num[i].sum() / den[i].sum() for i in (rng.integers(0, len(G), len(G)) for _ in range(n))])
    return {'point': float(num.sum() / den.sum()), 'p2.5': float(np.percentile(v, 2.5)), 'p97.5': float(np.percentile(v, 97.5)),
            'fraction_lstm_sequence_better': float((v < 0).mean()), 'families': len(G)}


def scores(preds, rows, y, grp, w_pool, w_split):
    late = np.array([r['state_index'] >= P.LATE_FROM for r in rows]); orig = np.array([r['part'] == 'original' for r in rows])
    out = {}
    for k, p in preds.items():
        out[k] = {'brier_pooled': brier(p, y, w_pool), 'brier_original_rows': brier(p[orig], y[orig], w_split[orig]),
                  'brier_wave_c_rows': brier(p[~orig], y[~orig], w_split[~orig]),
                  'per_family': {g: brier(p[grp == g], y[grp == g], w_pool[grp == g]) for g in sorted(set(grp))},
                  'late_positive_mean_p': float(np.average(p[late & (y == 1)], weights=w_pool[late & (y == 1)])),
                  'late_negative_mean_p': float(np.average(p[late & (y == 0)], weights=w_pool[late & (y == 0)])),
                  'late_rows': {'positive': int((late & (y == 1)).sum()), 'negative': int((late & (y == 0)).sum())}}
    s0 = preds['lstm_sequence_s0']
    paired = {f'lstm_sequence_s0_minus_{k}': boot(s0, preds[k], y, w_pool, grp) for k in ('gbt', 'mlp', 'lstm_current_s0')}
    seeds = {}
    for arm in ARMS + ('mlp',):
        v = [out[f'{arm}_s{s}' if arm != 'mlp' else ('mlp' if s == 0 else f'mlp_s{s}')]['brier_pooled'] for s in ST['seeds']]
        seeds[arm] = {'min': min(v), 'max': max(v), 'mean': statistics.mean(v), 'by_seed': v}
    return {'models': out, 'paired_bootstrap': paired, 'seed_variation_brier_pooled': seeds}


# ---------------------------------------------------------------- replay
class SeqPredictor:
    def __init__(self, m): self.m = m
    def vec(self, feats): return np.array([[np.nan if f[n] is None else float(f[n]) for n in H] for f in feats])
    def steps(self, feats): return score_steps(self.m, self.m['pre'].transform(self.vec(feats)))
    def last(self, feats): return float(self.steps(feats)[-1])


def rewrite_future(recs, codes, i):
    """Same rewrite as replay_text.future_change_check: every record from position i on is changed."""
    changed = copy.deepcopy(recs)
    for r in changed[i:]:
        r['pass'] = not r.get('pass'); r['compile_ok'] = not r.get('compile_ok')
        r['compile_output'] = "x.v:1: error: 'future_secret' is not a valid l-value"
        r['reflection'] = {'failure_category': 'future', 'root_cause': 'future secret', 'recommended_change': 'future secret', 'observed_problem': 'future', 'confidence': 0.1}
        r['reflection_call'] = {'input_tokens': 10**6, 'output_tokens': 10**6}
    return changed, codes[:i] + ['module future_secret; endmodule'] * (len(codes) - i)


def run_replay(finals):
    import text_adapter as A, replay_text as RT
    SE, FB = RT.SE, RT.FB
    comp = {'gbt': A.TextPredictor('history', WC / 'gbt_pooled'), 'mlp': A.TextPredictor('history', WC / 'mlp_pooled')}
    seqp = {k: SeqPredictor(m) for k, m in finals.items()}
    allowed = {r['problem_id'] for r in read(R / 'verilog_eval_demo/subset30.json')['problems']}
    run_dirs = [R / 'results/ace/longrun' / r for r in FB.RUNS]; [FB.validate(p, allowed) for p in run_dirs]
    grid = tuple(read(RT.GRID_SOURCE)['thresholds']); assert list(grid) == PLAN['replay']['grid']
    before = RT.inventory(run_dirs); runs = []; rows = []; comp_checks = 0; caus = {'states': 0, 'future_records_rewritten': 0, 'future_steps_unextractable_replaced_by_noise': 0, 'max_abs_diff': 0.0}
    rng = np.random.default_rng(7); timing_inputs = []
    for ri, d in enumerate(run_dirs, 1):
        cap = read(d / 'config.json')['hard_cap']; problems = []; lk = {k: {} for k in list(comp) + list(seqp)}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs, codes, rs = RT.score_problem(path, cap, comp); comp_checks += RT.future_change_check(recs, codes, rs, cap, comp)
            feats = [{n: v for n, v in A.features(recs[:j + 1], cap, codes[:j + 1]).items() if n in H} for j in range(len(recs))]
            allsteps = {k: sp.steps(feats) for k, sp in seqp.items()}
            for r in rs:
                i = r['iteration']; assert feats[i - 1] == {n: r['features'][n] for n in H}
                pr = {k: r['probability'][k] for k in comp}
                for k, sp in seqp.items():
                    pre = sp.last(feats[:i]); pr[k] = pre                      # removing future attempts
                    caus['max_abs_diff'] = max(caus['max_abs_diff'], abs(pre - allsteps[k][i - 1]))
                # changing future attempts: rewrite records i.. and re-extract; unextractable steps -> noise
                changed, ccodes = rewrite_future(recs, codes, i); fz = []
                for j in range(len(changed)):
                    if j < i:
                        f = {n: v for n, v in A.features(changed[:j + 1], cap, ccodes[:j + 1]).items() if n in H}
                        assert f == feats[j], (path, i, j)
                    else:
                        try: f = {n: v for n, v in A.features(changed[:j + 1], cap, ccodes[:j + 1]).items() if n in H}; caus['future_records_rewritten'] += 1
                        except Exception: f = None; caus['future_steps_unextractable_replaced_by_noise'] += 1
                    fz.append(f)
                for k, sp in seqp.items():
                    Zs = sp.m['pre'].transform(sp.vec([f if f is not None else feats[0] for f in fz]))
                    for j, f in enumerate(fz):
                        if f is None: Zs[j] = rng.normal(0, 25, Zs.shape[1])
                    caus['max_abs_diff'] = max(caus['max_abs_diff'], abs(float(score_steps(sp.m, Zs)[i - 1]) - pr[k]))
                caus['states'] += 1
                for k in pr: lk[k][path.parent.name, i] = pr[k]
                rows.append({'reference': f'reference_{ri}', 'task': r['task'], 'iteration': i, 'probability': pr})
                timing_inputs.append((r['features'], feats[:i]))
            problems.append(SE.load_problem(path))
        runs.append((f'reference_{ri}', problems, lk))
    assert caus['max_abs_diff'] < 1e-12, caus
    assert RT.inventory(run_dirs) == before, 'replay histories changed'
    ref = RT.evaluate(runs, lambda tid, l: SE.reference_rule()); assert ref['tokens'] == RT.REF_TOKENS and ref['successful_problem_runs'] == RT.REF_SOLVED
    keys = list(comp) + list(seqp)
    models = {k: [{'cutoff': t, **RT.evaluate(runs, lambda tid, l, k=k, t=t: SE.Rule(f'{k}_{t}', lambda prefix, tid=tid, l=l[k], t=t: l[tid, prefix[-1].iteration] < t))} for t in grid] for k in keys}
    matched = {k: {str(need): match(xs, need) for need in range(80, 35, -1)} for k, xs in models.items()}
    p079 = {}
    for k in keys:
        p079[k] = {}
        for lab, problems, lk in runs:
            pr = next(p for p in problems if p.problem_id == 'Prob079_fsm3onehot')
            sc = [(c.iteration, lk[k]['Prob079_fsm3onehot', c.iteration]) for c in pr.candidates if not c.passed]
            stop = {str(t): next((i for i, s in sc if s < t), None) for t in grid}
            p079[k][lab] = {'solved_at': pr.solve_iteration, 'min_score': min(s for _, s in sc), 'stop_attempt_by_cutoff': stop,
                            'stop_at_matched': {n: (stop[str(matched[k][n]['cutoff'])] if matched[k][n]['met'] else None) for n in ('80', '76')}}
    # comparators must equal the saved Wave C refit replay exactly
    saved = read(WC / 'replay.json'); p079_gap = {}
    for k, sk in (('gbt', 'gbt_pooled'), ('mlp', 'mlp_pooled')):
        assert json.loads(json.dumps(models[k])) == saved['models'][sk], f'{k} replay differs from saved'
        for n in ('80', '76'):
            s = saved['matched'][sk][n]; m = matched[k][n]
            assert (s['tokens_saved_percent'], s['cutoff'], s['kept'], s['lost']) == (m['tokens_saved_percent'], m['cutoff'], m['kept'], m['lost'])
        assert {lab: {x: v[x] for x in ('solved_at', 'stop_attempt_by_cutoff')} for lab, v in p079[k].items()} == \
               {lab: {x: v[x] for x in ('solved_at', 'stop_attempt_by_cutoff')} for lab, v in saved['prob079'][sk].items()}
        gap = max(abs(p079[k][lab]['min_score'] - saved['prob079'][sk][lab]['min_score']) for lab in p079[k])
        assert gap < 1e-12, (k, gap); p079_gap[k] = gap        # exact on the Mac; ~1e-17 on other BLAS builds
    timing = {}
    for k in keys:
        ts = []
        for _ in range(3):
            t0 = time.perf_counter()
            for f, seq in timing_inputs:
                comp[k].predict(f) if k in comp else seqp[k].last(seq)
            ts.append((time.perf_counter() - t0) / len(timing_inputs))
        timing[k] = {'median_s_per_decision': statistics.median(ts), 'decisions': len(timing_inputs)}
    return {'grid': list(grid), 'reference': {'tokens': ref['tokens'], 'successful_problem_runs': ref['successful_problem_runs']}, 'models': models, 'matched': matched,
            'prob079': p079, 'causality': caus, 'comparator_future_change_checks': comp_checks, 'comparators_equal_saved_refit_replay': True, 'comparator_prob079_min_score_max_gap': p079_gap,
            'warm_model_time': timing, 'cutoff_selected': False}, rows


def match(xs, need):
    ok = [x for x in xs if x['successful_problem_runs'] >= need]
    if not ok:
        return {'met': False, 'note': f'no tested cutoff keeps {need}/80', 'tokens_saved_percent': None, 'cutoff': None, 'kept': None, 'lost': {}}
    b = max(ok, key=lambda x: (x['tokens_saved_percent'], -x['cutoff']))
    res = {'met': True, 'tokens_saved_percent': b['tokens_saved_percent'], 'cutoff': b['cutoff'], 'kept': b['successful_problem_runs'],
           'lost': {t: v['repeats_lost'] for t, v in b['harmed_tasks'].items()}}
    if b['tokens_saved'] <= 0:
        res['note'] = f'no tested stopping cutoff saves tokens while keeping {need}/80 (best is never stopping)'
    return res


# ---------------------------------------------------------------- decision
def decide(sc, rep):
    m = rep['matched']; g = lambda k, n='80': m[k][n]['tokens_saved_percent'] if m[k][n]['met'] else 0.0
    gain = ST['stopping_gain_pp']; b = {k: v['brier_pooled'] for k, v in sc['models'].items()}
    c = {'beats_gbt_80': g('lstm_sequence_s0') - g('gbt') >= gain, 'beats_mlp_80': g('lstm_sequence_s0') - g('mlp') >= gain,
         'beats_control_80': g('lstm_sequence_s0') - g('lstm_current_s0') >= gain,
         'seeds_beating_control_80': sum(g(f'lstm_sequence_s{s}') > g(f'lstm_current_s{s}') for s in ST['seeds']),
         'brier_within_margin_of_best_comparator': b['lstm_sequence_s0'] <= min(b['gbt'], b['mlp']) + ST['brier_margin'],
         'brier_sequence_minus_control': b['lstm_sequence_s0'] - b['lstm_current_s0']}
    if c['beats_gbt_80'] and c['beats_mlp_80'] and c['beats_control_80'] and c['seeds_beating_control_80'] >= ST['min_seeds_beating_control'] and c['brier_within_margin_of_best_comparator']:
        o = 'order_helps_on_replay'
    elif c['brier_sequence_minus_control'] <= -ST['brier_margin']:
        o = 'order_helps_prediction_only'
    else:
        o = 'no_evidence_order_helps'
    arch = {'lstm_current_s0_minus_gbt_80_pp': g('lstm_current_s0') - g('gbt'), 'lstm_current_s0_minus_mlp_80_pp': g('lstm_current_s0') - g('mlp'),
            'lstm_current_s0_minus_gbt_brier': b['lstm_current_s0'] - b['gbt'], 'lstm_current_s0_minus_mlp_brier': b['lstm_current_s0'] - b['mlp']}
    return {'outcome': o, 'meaning': PLAN['decision_rule'][o], 'criteria': c, 'architecture_without_order': arch,
            'headline_80_of_80': {k: m[k]['80'] for k in ('gbt', 'mlp', 'lstm_sequence_s0', 'lstm_current_s0')},
            'note': 'development replay, inspected before; any gain needs a frozen policy tested on fresh tasks'}


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', type=pathlib.Path, required=True)
    ap.add_argument('--mechanics', action='store_true', help='random per-run labels, short fits: code check only')
    ap.add_argument('--maxiter', type=int, help='mechanics only: override maxiter')
    a = ap.parse_args()
    for rel, h in PLAN['frozen_sha256'].items(): assert sha(R / rel) == h, f'frozen file changed: {rel}'
    assert L.gradient_check() < 1e-6
    MECH['on'] = a.mechanics; MECH['maxiter'] = (a.maxiter or 40) if a.mechanics else None
    assert a.mechanics or a.maxiter is None, '--maxiter is for --mechanics only'
    out = a.out; out.mkdir(parents=True, exist_ok=False); (out / 'models').mkdir()
    if MECH['on']: (out / 'MECHANICS_ONLY_NOT_RESULTS.txt').write_text('Random per-run labels and short fits: a code check, not a result.\n')
    d, rows, runs, X, y, grp, w_pool, w_split = load()
    keys = [P.key(r) for r in rows]; n = len(rows)
    # comparators: saved held-out pooled predictions (and their scoring weights) for the same decisions
    sp = read(WC / 'predictions.json'); cm = {(r['run_id'], r['state_index']): r for r in sp['original_rows'] + sp['wave_c_rows']}
    assert set(cm) == set(keys)
    assert max(abs(cm[k]['weight'] - w_split[i]) for i, k in enumerate(keys)) < 1e-12, 'scoring weights differ from the Wave C refit'
    if not MECH['on']: assert all(cm[k]['label'] == y[i] for i, k in enumerate(keys))
    preds = {'gbt': np.array([cm[k]['gbt_pooled'] for k in keys]), 'mlp': np.array([cm[k]['mlp_s0_pooled'] for k in keys])}
    for s in ST['seeds'][1:]: preds[f'mlp_s{s}'] = np.array([cm[k][f'mlp_s{s}_pooled'] for k in keys])
    for arm in ARMS:
        for s in ST['seeds']: preds[f'{arm}_s{s}'] = np.full(n, np.nan)
    fitlog = []; caus = {'decisions_checked': 0, 'max_abs_diff': 0.0}; rng = np.random.default_rng(11)
    for g in sorted(set(grp)):
        tr = np.where(grp != g)[0]; te = np.where(grp == g)[0]
        for arm in ARMS:
            for s in ST['seeds']:
                m, info = fit_arm(arm, tr, X, y, w_pool, runs, rows, s)
                t0 = time.perf_counter(); p = predict(m, te, X, runs, rows); info['predict_s'] = time.perf_counter() - t0
                preds[f'{arm}_s{s}'][te] = p; fitlog.append({'group': g, 'arm': arm, 'seed': s, **info})
                if arm == 'lstm_sequence' and s == 0:
                    k_, w_ = causality_train(m, te, X, runs, rows, p, rng); caus['decisions_checked'] += k_; caus['max_abs_diff'] = max(caus['max_abs_diff'], w_)
        print(f'fold {g} done', flush=True)
    assert all(np.isfinite(v).all() for v in preds.values())
    sc = scores(preds, rows, y, grp, w_pool, w_split)
    finals = {}; finfo = {}
    allidx = np.arange(n)
    for arm in ARMS:
        for s in ST['seeds']:
            m, info = fit_arm(arm, allidx, X, y, w_pool, runs, rows, s); k = f'{arm}_s{s}'
            art = {**m, 'hidden': ST['hidden'], 'feature_names': list(H), 'purpose': 'development-only; LSTM sequence experiment',
                   'training_data': 'pooled original 545 + Wave C 276 labelled decisions; no VerilogEval', 'plan_sha256': sha(HERE / 'plan.json')}
            joblib.dump(art, out / 'models' / f'{k}.joblib'); back = joblib.load(out / 'models' / f'{k}.joblib')
            assert np.array_equal(predict(back, allidx, X, runs, rows), predict(m, allidx, X, runs, rows)); finals[k] = m; finfo[k] = info
    pf = predict(finals['lstm_sequence_s0'], allidx, X, runs, rows)
    k_, w_ = causality_train(finals['lstm_sequence_s0'], allidx, X, runs, rows, pf, rng); caus['final_decisions_checked'] = k_; caus['max_abs_diff'] = max(caus['max_abs_diff'], w_)
    replay, rep_rows = run_replay(finals)
    decision = decide(sc, replay)
    data = {'counts': d['counts'], 'builder_checks': d['builder_checks'], 'late_evidence': d['late_evidence'],
            'independent_late_recoveries': {'runs': d['late_evidence']['pooled']['late_positive_runs'], 'tasks': d['late_evidence']['pooled']['late_positive_tasks'],
                                            'families': d['late_evidence']['pooled']['late_positive_families'],
                                            'warning': 'late positive decisions come from very few runs and tasks; per-decision counts overstate the independent evidence'},
            'inputs_sha256': sha(INPUTS), 'mechanics_random_labels': MECH['on']}
    env = {'platform': platform.platform(), 'python': platform.python_version(), 'numpy': np.__version__, 'scipy': scipy.__version__, 'sklearn': sklearn.__version__,
           'gradient_check_max_rel_err': L.gradient_check()}
    files = {'data.json': data, 'scores.json': sc, 'decision.json': decision, 'replay.json': replay, 'replay_predictions.json': rep_rows,
             'fit_log.json': {'folds': fitlog, 'finals': finfo, 'training_causality': caus, 'environment': env, 'maxiter_used': MECH['maxiter'] or ST['maxiter']},
             'predictions.json': [{'run_id': r['run_id'], 'state_index': r['state_index'], 'group': r['group'], 'part': r['part'], 'label': int(y[i]),
                                   'weight_pooled': float(w_pool[i]), 'weight_split': float(w_split[i]), **{k: float(v[i]) for k, v in preds.items()}} for i, r in enumerate(rows)]}
    for nme, v in files.items(): (out / nme).write_text(json.dumps(v, indent=1, allow_nan=False) + '\n')
    mt = replay['matched']; hd = lambda k: {nn: (mt[k][nn]['tokens_saved_percent'], mt[k][nn]['cutoff'], mt[k][nn]['kept']) for nn in ('80', '76')}
    print(json.dumps({'mechanics': MECH['on'], 'brier_pooled': {k: round(v['brier_pooled'], 4) for k, v in sc['models'].items()},
                      'matched': {k: hd(k) for k in mt}, 'outcome': decision['outcome'],
                      'causality': {'train': caus, 'replay_max_abs_diff': replay['causality']['max_abs_diff']}}, indent=1))
    print('EXPERIMENT_OK')


if __name__ == '__main__':
    main()
