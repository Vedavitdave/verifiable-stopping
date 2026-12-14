"""Part 2: LSTM diagnostics on the SAVED models and predictions (no new variant is trained).

Final models (results/neural/lstm-sequence-2026-12-10-r1/models) are exact. Fold-model internals use seed-0 refits with
the frozen settings; on a machine other than the Mac that produced the saved run they are approximate reconstructions
(sequence arm: L-BFGS path depends on floating-point rounding), so held-out conclusions rest on the SAVED held-out
predictions and internals are read from the exact final models unless stated.
"""
import json, time
import numpy as np, pandas as pd, joblib
import common as C
import experiment as E, lstm as L, pooled as P

CUMULATIVE = ['candidate_index', 'remaining_budget', 'highest_rung_so_far', 'distinct_actions_so_far', 'compile_failures_so_far',
              'duplicate_generations_so_far', 'truncated_generations_so_far', 'cumulative_tokens', 'min_novelty']
STATE = ['current_rung', 'no_improvement_streak']
PER_STEP = ['last_compiled', 'last_step_tokens', 'last_edit_fraction', 'candidate_lines']
FN = list(P.H) + ['missing:last_edit_fraction', 'missing:min_novelty']


def setup():
    E.MECH['on'] = False
    d, rows, runs, X, y, grp, w_pool, w_split = E.load()
    fin = {k: joblib.load(C.LSTM_DIR / 'models' / f'{k}.joblib') for k in C.ALL_MODELS if k.startswith('lstm')}
    return dict(rows=rows, runs=runs, X=X, y=y, grp=grp, w=w_pool, fin=fin)


def trace(m, Zseq):
    S = L.Shapes(m['d'], 4); p = S.unpack(m['theta']); H = 4
    h = np.zeros(H); c = np.zeros(H); out = []
    for x in Zseq:
        z = x @ p['Wx'] + h @ p['Wh'] + p['b']
        i, f, g, o = L.sig(z[:H]), L.sig(z[H:2 * H]), np.tanh(z[2 * H:3 * H]), L.sig(z[3 * H:])
        c = f * c + i * g; h = o * np.tanh(c); lg = float(h @ p['v'] + p['c'][0])
        out.append(dict(zi=z[:H].copy(), zf=z[H:2 * H].copy(), zo=z[3 * H:].copy(), i=i, f=f, g=g, o=o, c=c.copy(), h=h.copy(), logit=lg, p=float(L.sig(lg))))
    return out


# ------------------------------------------------------------------ correctness checks
def correctness(S):
    rows, runs, X, y, w = S['rows'], S['runs'], S['X'], S['y'], S['w']
    m = S['fin']['lstm_sequence_s0']; Z = m['pre'].transform(X); out = {}
    # preprocessing fitted on the training rows only (final model: all 821 rows)
    imp, sc = m['pre'].named_steps['imputer'], m['pre'].named_steps['scaler']
    Xi = np.where(np.isnan(X), 0, X); Xa = np.hstack([Xi, np.isnan(X[:, [12, 13]]).astype(float)])
    out['scaler_mean_equals_training_rows_mean'] = float(np.max(np.abs(sc.mean_ - Xa.mean(0))))
    out['scaler_scale_equals_training_rows_sd'] = float(np.max(np.abs(sc.scale_ - Xa.std(0))))
    out['missing_indicator_columns'] = [FN[15], FN[16]] if list(imp.indicator_.features_) == [12, 13] else list(imp.indicator_.features_)
    # state reset: a run scored alone == scored in the full padded batch == scored after another run's states would differ
    full = E.predict(m, np.arange(len(y)), X, runs, rows); worst = 0.0
    for rid, ix in runs.items():
        alone = L.forward(L.Shapes(m['d'], 4), m['theta'], Z[ix][None])[0]
        worst = max(worst, float(np.max(np.abs(alone - full[ix]))))
    out['run_alone_vs_batched_max_diff'] = worst
    rid_a, rid_b = 'seed_0/c910_decd_special', 'seed_1/c906_plic_arb4'
    cat = np.vstack([Z[runs[rid_a]], Z[runs[rid_b]]]); pc = L.forward(L.Shapes(m['d'], 4), m['theta'], cat[None])[0][len(runs[rid_a]):]
    out['if_memory_were_NOT_reset_change_in_c906_s1_predictions'] = float(np.max(np.abs(pc - full[runs[rid_b]])))
    # masking: padded steps add nothing to loss or gradient
    Xt, I, Y, Wt = E.tensors('lstm_sequence', np.arange(len(y)), Z, runs, rows, y, w)
    l1, g1 = L.loss_grad(m['theta'], L.Shapes(m['d'], 4), Xt, Y, Wt, 1.0)
    Xp = np.concatenate([Xt, np.random.default_rng(0).normal(0, 50, (Xt.shape[0], 5, Xt.shape[2]))], 1)
    l2, g2 = L.loss_grad(m['theta'], L.Shapes(m['d'], 4), Xp, np.pad(Y, ((0, 0), (0, 5))), np.pad(Wt, ((0, 0), (0, 5))), 1.0)
    out['extra_padding_changes_loss'] = abs(l1 - l2); out['extra_padding_changes_gradient'] = float(np.max(np.abs(g1 - g2)))
    # weighting: every task's weights sum to 1; tensor weights equal decision weights
    tw = pd.Series(w).groupby([r['task_id'] for r in rows]).sum()
    out['task_weight_sum_range'] = [float(tw.min()), float(tw.max())]
    out['tensor_weights_equal_decision_weights'] = bool(np.allclose(Wt[I >= 0], w[I[I >= 0]]))
    out['labels_constant_within_run'] = bool(all(len(set(y[ix])) == 1 for ix in runs.values()))
    out['steps_in_state_order'] = bool(all([rows[i]['state_index'] for i in ix] == list(range(1, len(ix) + 1)) for ix in runs.values()))
    # final extraction: output at step t equals the prefix-only output
    worst = 0.0
    for rid, ix in runs.items():
        for k in range(1, len(ix) + 1):
            pre = L.forward(L.Shapes(m['d'], 4), m['theta'], Z[ix[:k]][None])[0][-1]; worst = max(worst, abs(pre - full[ix[k - 1]]))
    out['step_output_equals_prefix_only_output'] = float(worst)
    return out


# ------------------------------------------------------------------ internals of the exact final models
def internals(S):
    rows, runs, X, y = S['rows'], S['runs'], S['X'], S['y']
    gate_rows, param_rows = [], []
    for k, m in S['fin'].items():
        Z = m['pre'].transform(X); p = L.Shapes(m['d'], 4).unpack(m['theta'])
        W = p['Wx'].reshape(m['d'], 4, 4); Wh = p['Wh'].reshape(4, 4, 4); b = p['b'].reshape(4, 4)
        param_rows.append({'model': k, **{f'max_abs_input_weight_{g}': float(np.abs(W[:, j]).max()) for j, g in enumerate('ifgo')},
                           **{f'max_abs_recurrent_weight_{g}': float(np.abs(Wh[:, j]).max()) for j, g in enumerate('ifgo')},
                           **{f'min_bias_{g}': float(b[j].min()) for j, g in enumerate('ifgo')}, 'readout_v': p['v'].round(3).tolist(), 'readout_c': float(p['c'][0])})
        if not k.startswith('lstm_sequence'): continue
        for rid, ix in runs.items():
            tr = trace(m, Z[ix]); lab = int(y[ix[0]])
            for t, s in enumerate(tr, 1):
                gate_rows.append({'model': k, 'run_id': rid, 'label': lab, 'attempt': t, 'i_min': float(s['i'].min()), 'f_min': float(s['f'].min()), 'o_min': float(s['o'].min()),
                                  'abs_c_mean': float(np.abs(s['c']).mean()), 'abs_h_min': float(np.abs(s['h']).min()), 'logit': s['logit'], 'p': s['p'],
                                  'saturated': bool(np.all(np.abs(s['h']) > 0.99) and s['f'].min() > 0.99),
                                  'sigma_prime_gates_max': float(max(np.max(L.sig(z) * (1 - L.sig(z))) for z in (s['zi'], s['zf'], s['zo']))),
                                  'dtanh_c_mean': float(np.mean(1 - np.tanh(s['c']) ** 2))})
    G = pd.DataFrame(gate_rows); Pm = pd.DataFrame(param_rows)
    sat = G.groupby(['model', 'run_id']).apply(lambda d: d.loc[d.saturated, 'attempt'].min() if d.saturated.any() else np.nan, include_groups=False).rename('first_saturated_attempt').reset_index()
    sat = sat.merge(G.groupby(['model', 'run_id']).agg(run_length=('attempt', 'max'), label=('label', 'first')).reset_index())
    return G, Pm, sat


def sensitivity(S, model='lstm_sequence_s0', targets=(5, 10, 15, 19), eps=1e-4):
    """d p_t / d x_j (standardised inputs), summed |.| over the 17 inputs, by lag t-j, on full-length runs (finite differences)."""
    m = S['fin'][model]; Z = m['pre'].transform(S['X']); Sh = L.Shapes(m['d'], 4); out = []
    for rid, ix in S['runs'].items():
        if len(ix) < 19: continue
        seq = Z[ix]
        for t in targets:
            base = L.forward(Sh, m['theta'], seq[None, :t])[0][-1]
            for j in range(t):
                tot = 0.0
                for f in range(seq.shape[1]):
                    s2 = seq[:t].copy(); s2[j, f] += eps; tot += abs(L.forward(Sh, m['theta'], s2[None])[0][-1] - base) / eps
                out.append({'model': model, 'run_id': rid, 'target_attempt': t, 'input_attempt': j + 1, 'lag': t - (j + 1), 'abs_dp_dx_sum': tot})
    return pd.DataFrame(out)


def gradient_at_solution(S, k='lstm_sequence_s0'):
    m = S['fin'][k]; Z = m['pre'].transform(S['X'])
    Xt, I, Y, Wt = E.tensors('lstm_sequence' if 'sequence' in k else 'lstm_current', np.arange(len(S['y'])), Z, S['runs'], S['rows'], S['y'], S['w'])
    Sh = L.Shapes(m['d'], 4); _, g = L.loss_grad(m['theta'], Sh, Xt, Y, Wt, 1.0); G = Sh.unpack(g)
    gx = G['Wx'].reshape(m['d'], 4, 4); gh = G['Wh'].reshape(4, 4, 4); gb = G['b'].reshape(4, 4)
    return {'model': k, **{f'grad_norm_input_weights_{n}': float(np.linalg.norm(gx[:, j])) for j, n in enumerate('ifgo')},
            **{f'grad_norm_recurrent_weights_{n}': float(np.linalg.norm(gh[:, j])) for j, n in enumerate('ifgo')},
            **{f'grad_norm_bias_{n}': float(np.linalg.norm(gb[j])) for j, n in enumerate('ifgo')},
            'grad_norm_readout': float(np.linalg.norm(G['v'])), 'grad_norm_total': float(np.linalg.norm(g))}


def cumulative_drive(S, k='lstm_sequence_s0'):
    """Share of the cell-candidate (g) gate input drive |x_j W_g[j]| from cumulative vs state vs per-step inputs, by attempt band."""
    m = S['fin'][k]; Z = m['pre'].transform(S['X']); Wg = L.Shapes(m['d'], 4).unpack(m['theta'])['Wx'].reshape(m['d'], 4, 4)[:, 2]
    groups = {'cumulative': [FN.index(f) for f in CUMULATIVE], 'state': [FN.index(f) for f in STATE], 'per_step': [FN.index(f) for f in PER_STEP], 'missing_flags': [15, 16]}
    rows = []
    for rid, ix in S['runs'].items():
        for t, i in enumerate(ix, 1):
            a = np.abs(Z[i][:, None] * Wg).sum(1); tot = a.sum()
            rows.append({'attempt': t, 'band': C.band(t), **{g: a[v].sum() / tot for g, v in groups.items()}})
    return pd.DataFrame(rows).groupby('band')[list(groups)].mean()


# ------------------------------------------------------------------ held-out behaviour (saved predictions)
def heldout_behaviour(D):
    keys = list(C.MODELS4.values())
    by_attempt = []
    for t in range(1, 20):
        s = D[D.state_index == t]
        for name, k in C.MODELS4.items():
            by_attempt.append({'attempt': t, 'model': name, 'decisions': len(s), 'runs': s.run_id.nunique(), 'positives': int(s.label.sum()),
                               'mean_p_success_runs': float(s[s.label == 1][k].mean()) if (s.label == 1).any() else np.nan,
                               'mean_p_failure_runs': float(s[s.label == 0][k].mean()) if (s.label == 0).any() else np.nan,
                               'sd_p_across_runs': float(s[k].std()), 'brier': float(np.average((s[k] - s.label) ** 2, weights=s.weight_pooled))})
    BA = pd.DataFrame(by_attempt)
    Dd = D.sort_values(['run_id', 'state_index']).copy(); fr = []
    for name, k in C.MODELS4.items():
        Dd['dp'] = Dd.groupby('run_id')[k].diff().abs()
        for lo, hi, b in C.BANDS[1:]:
            s = Dd[(Dd.state_index >= max(lo, 2)) & (Dd.state_index <= hi)]
            fr.append({'model': name, 'band': b, 'frozen_share_abs_change_lt_1e-3': float((s.dp < 1e-3).mean()), 'median_abs_change': float(s.dp.median())})
    # attempt-number shortcut: share of between-decision variance of the held-out score explained by attempt number alone
    sc = []
    for name, k in list(C.MODELS4.items()) + [(f'LSTM-sequence s{s}', f'lstm_sequence_s{s}') for s in range(1, 5)]:
        lg = np.log(np.clip(D[k], 1e-6, 1 - 1e-6) / np.clip(1 - D[k], 1e-6, 1))
        r2_att = 1 - ((lg - lg.groupby(D.state_index).transform('mean')) ** 2).sum() / ((lg - lg.mean()) ** 2).sum()
        late = D.state_index >= 9; lgl = lg[late]
        r2_late = 1 - ((lgl - lgl.groupby(D.state_index[late]).transform('mean')) ** 2).sum() / ((lgl - lgl.mean()) ** 2).sum()
        sc.append({'model': name, 'logit_variance_explained_by_attempt_all': float(r2_att), 'within_attempts_9_19': float(r2_late),
                   'run_level_late_mean_p_success_runs': float(D[late & (D.label == 1)].groupby('run_id')[k].mean().mean()),
                   'run_level_late_mean_p_failure_runs': float(D[late & (D.label == 0)].groupby('run_id')[k].mean().mean())})
    # by task and family (held-out)
    tf = D.groupby(['group', 'task_id']).agg(runs=('run_id', 'nunique'), decisions=('label', 'size'), success_runs=('label', lambda s: int(D.loc[s.index].groupby('run_id').label.first().sum())),
                                             **{f'brier_{n}': (k, 'size') for n, k in C.MODELS4.items()}).reset_index()
    for n, k in C.MODELS4.items():
        tf[f'brier_{n}'] = [float(np.average((D.loc[(D.group == g) & (D.task_id == t), k] - D.loc[(D.group == g) & (D.task_id == t), 'label']) ** 2,
                                             weights=D.loc[(D.group == g) & (D.task_id == t), 'weight_pooled'])) for g, t in zip(tf.group, tf.task_id)]
    # error vs sequence length (run length) and in-run position
    D2 = D.copy(); D2['len_bin'] = pd.cut(D2.run_len, [0, 5, 8, 18, 19], labels=['1-5', '6-8', '9-18', '19 (full)'])
    ln = []
    for name, k in C.MODELS4.items():
        for lb, s in D2.groupby('len_bin', observed=True):
            ln.append({'model': name, 'run_length': str(lb), 'runs': s.run_id.nunique(), 'decisions': len(s), 'brier': float(np.average((s[k] - s.label) ** 2, weights=s.weight_pooled))})
    return BA, pd.DataFrame(fr), pd.DataFrame(sc), tf, pd.DataFrame(ln)


def in_sample(S, D):
    """Final models scored on their own training rows (in-sample) vs saved held-out, by attempt band: overfitting check."""
    out = []
    for name, k in [('LSTM-sequence', 'lstm_sequence_s0'), ('LSTM-current', 'lstm_current_s0')]:
        p = E.predict(S['fin'][k], np.arange(len(S['y'])), S['X'], S['runs'], S['rows'])
        for lo, hi, b in C.BANDS:
            msk = np.array([lo <= r['state_index'] <= hi for r in S['rows']])
            key = [(r['run_id'], r['state_index']) for r in S['rows']]
            ho = D.set_index(['run_id', 'state_index']).loc[[kk for kk, mm in zip(key, msk) if mm], k].values
            out.append({'model': name, 'band': b, 'in_sample_brier': float(np.average((p[msk] - S['y'][msk]) ** 2, weights=S['w'][msk])),
                        'held_out_brier': float(np.average((ho - S['y'][msk]) ** 2, weights=S['w'][msk]))})
    return pd.DataFrame(out)


def refit_reproducibility(S, D, seed=0):
    """Re-fit the seed-0 fold models with the frozen settings and compare with the saved held-out predictions (by attempt band)."""
    rows, runs, X, y, grp, w = S['rows'], S['runs'], S['X'], S['y'], S['grp'], S['w']
    pr = {a: np.full(len(y), np.nan) for a in E.ARMS}; info = []
    for g in sorted(set(grp)):
        tr = np.where(grp != g)[0]; te = np.where(grp == g)[0]
        for arm in E.ARMS:
            m, inf = E.fit_arm(arm, tr, X, y, w, runs, rows, seed); pr[arm][te] = E.predict(m, te, X, runs, rows)
            Pm = L.Shapes(m['d'], 4).unpack(m['theta']); Wx = Pm['Wx'].reshape(m['d'], 4, 4); Wh = Pm['Wh'].reshape(4, 4, 4); b = Pm['b'].reshape(4, 4)
            info.append({'fold': g, 'arm': arm, 'n_iter': inf['n_iter'], 'max_abs_gate_weight_ifo': float(max(np.abs(Wx[:, [0, 1, 3]]).max(), np.abs(Wh[:, [0, 1, 3]]).max())),
                         'min_gate_bias_ifo': float(b[[0, 1, 3]].min())})
    key = [(r['run_id'], r['state_index']) for r in rows]; Ds = D.set_index(['run_id', 'state_index'])
    rep = []
    for arm in E.ARMS:
        saved = Ds.loc[key, f'{arm}_s{seed}'].values; gap = np.abs(pr[arm] - saved)
        for lo, hi, b in C.BANDS:
            msk = np.array([lo <= r['state_index'] <= hi for r in rows])
            rep.append({'arm': arm, 'band': b, 'max_abs_gap': float(gap[msk].max()), 'median_abs_gap': float(np.median(gap[msk])),
                        'brier_saved': float(np.average((saved[msk] - y[msk]) ** 2, weights=w[msk])), 'brier_refit': float(np.average((pr[arm][msk] - y[msk]) ** 2, weights=w[msk]))})
    return pd.DataFrame(rep), pd.DataFrame(info)
