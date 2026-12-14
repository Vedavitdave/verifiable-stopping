"""Part 1: systematic prediction-failure analysis (held-out external decisions; VerilogEval replay separately).

Run-level de-duplication: a trajectory contributes many correlated prefixes, so every table gives decisions AND unique
runs, tasks and families; case ranking uses each run's single worst decision.
"""
import difflib, json, pathlib
import numpy as np, pandas as pd
import common as C

PESS = (0.10, 0.05)     # eventual success, score below this
OPT = (0.5, 0.8)        # eventual failure, score above this


def error_tables(D, models, unit_cols, fam_col):
    out = []
    for name, k in models.items():
        for kind, taus in (('false_pessimistic', PESS), ('false_optimistic', OPT)):
            for tau in taus:
                m = (D.label == 1) & (D[k] < tau) if kind == 'false_pessimistic' else (D.label == 0) & (D[k] > tau)
                sub = D[m]
                row = {'model': name, 'error': kind, 'threshold': tau, 'decisions': int(m.sum()),
                       'eligible_decisions': int((D.label == (1 if kind == 'false_pessimistic' else 0)).sum()),
                       'runs': sub[unit_cols].drop_duplicates().shape[0], 'tasks': sub['task_id'].nunique()}
                if fam_col: row['families'] = sub[fam_col].nunique()
                for lo, hi, b in C.BANDS: row[b] = int(((sub.state_index >= lo) & (sub.state_index <= hi)).sum())
                out.append(row)
    return pd.DataFrame(out)


def worst_runs(D, k, kind, unit_cols, n=8):
    lab = 1 if kind == 'false_pessimistic' else 0
    s = D[D.label == lab].copy(); s['err'] = (s[k] - lab).abs()
    w = s.sort_values('err', ascending=False).groupby(unit_cols, as_index=False).first()
    return w.sort_values('err', ascending=False).head(n)


# ----------------------------------------------------------------- GBT contributions (exact path-dependent TreeSHAP)
def tree_shap_exact(tree, x):
    """Exact path-dependent Shapley values of one sklearn regression tree for one row x (already imputed).
    E[f | x_S] follows x on features in S and averages children by training cover elsewhere (the TreeSHAP
    'path-dependent' definition). Exact by enumeration: depth-2 trees use at most 3 features."""
    t = tree.tree_
    feats = sorted({int(f) for f in t.feature if f >= 0})
    def cond(S, node=0):
        if t.children_left[node] == -1: return float(t.value[node].ravel()[0])
        f = t.feature[node]; l, r = t.children_left[node], t.children_right[node]
        if f in S: return cond(S, l if x[f] <= t.threshold[node] else r)
        wl, wr = t.weighted_n_node_samples[l], t.weighted_n_node_samples[r]
        return (wl * cond(S, l) + wr * cond(S, r)) / (wl + wr)
    from itertools import combinations
    from math import factorial
    M = len(feats); phi = {}
    for f in feats:
        others = [g for g in feats if g != f]; v = 0.0
        for k in range(len(others) + 1):
            for S in combinations(others, k):
                wgt = factorial(k) * factorial(M - k - 1) / factorial(M)
                v += wgt * (cond(set(S) | {f}) - cond(set(S)))
        phi[f] = v
    return phi, cond(set())


def gbt_contributions(pipe, X_rows, names):
    """Per-input contributions to the GBT log-odds (sum + base = decision_function, checked)."""
    imp, gbt = pipe.named_steps['imputer'], pipe.named_steps['gbt']
    Z = imp.transform(X_rows); fn = list(names) + [f'missing:{names[i]}' for i in imp.indicator_.features_]
    lr = gbt.learning_rate; base0 = float(gbt._raw_predict_init(Z[:1]).ravel()[0])
    out = []
    for z in Z:
        phi = np.zeros(len(fn)); base = base0
        for est in gbt.estimators_[:, 0]:
            p, b = tree_shap_exact(est, z)
            for f, v in p.items(): phi[f] += lr * v
            base += lr * b
        df = float(gbt.decision_function(z[None])[0])
        assert abs(base + phi.sum() - df) < 1e-9, (base + phi.sum(), df)
        out.append({'base': base, 'logit': df, 'phi': dict(zip(fn, phi)), 'z': dict(zip(fn, z))})
    return out


def refit_gbt_fold(group):
    """Re-fit the history GBT for one held-out family on the pooled rows (deterministic; verified equal to the saved
    held-out gbt_pooled predictions before use)."""
    import importlib.util, pooled as P
    spec = importlib.util.spec_from_file_location('tic', C.R / 'work/text_input_comparison/run.py'); T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
    inp = C.read(C.INPUTS); rows = [r for r in inp['rows'] if r['label'] is not None]
    tw = P.variant_weights(rows); X = np.array(T.matrix(rows, P.H), float); y = np.array([r['label'] for r in rows]); g = np.array([r['group'] for r in rows])
    w = np.array([tw[P.key(r)] for r in rows]); tr = g != group
    m = T.model(); m.fit(X[tr], y[tr], gbt__sample_weight=w[tr])
    te = np.where(g == group)[0]
    return m, X, rows, te


# ----------------------------------------------------------------- trajectory reconstruction
def code_of(path, rec):
    p = pathlib.Path(rec.get('candidate_path') or '')
    cand = path.parent / 'candidates' / p.name
    return cand.read_text() if cand.exists() else None


def reconstruct(run_id, D, TI, extra_cols=()):
    path = TI[run_id][0]; recs = C.iterations(path)
    sub = D[D.run_id == run_id].set_index('state_index')
    prev = None; lines = []
    for r in recs:
        code = code_of(path, r); it = r['iteration']
        diff = None
        if code is not None and prev is not None:
            sm = difflib.SequenceMatcher(None, prev.splitlines(), code.splitlines()); diff = round(1 - sm.ratio(), 3)
        prev = code if code is not None else prev
        fg = r.get('formal_gate') or {}
        refl = r.get('reflection') or {}
        ca = r.get('context_after') or {}
        row = {'attempt': it, 'action': r.get('coordinator_action'), 'rung': r.get('current_rung'),
               'next_rung_planned': ca.get('current_rung'), 'pending_entry': ca.get('pending_rung_entry'),
               'dup_gens': r.get('duplicate_generations_this_iteration'),
               'compile_ok': r.get('compile_ok'), 'sim_pass': r.get('sim_pass', r.get('pass')),
               'mismatch_frac': round((fg.get('icarus_metric') or {}).get('mismatch_frac'), 3) if (fg.get('icarus_metric') or {}).get('mismatch_frac') is not None else None,
               'formal': (fg.get('formal') or {}).get('result'), 'gate': fg.get('decision'),
               'success': bool(r.get('pass')), 'edit_frac': diff,
               'no_impr_streak': ca.get('no_improvement_streak'),
               'reflection_category': refl.get('failure_category'),
               'gen_tokens': sum((c.get('input_tokens') or 0) + (c.get('output_tokens') or 0) for c in (r.get('generation_calls') or []))}
        if it in sub.index:
            for name, k in C.MODELS4.items(): row[name] = round(float(sub.loc[it, k]), 4)
            for c in extra_cols: row[c] = sub.loc[it, c]
        lines.append(row)
    return pd.DataFrame(lines), recs


def compile_snip(r, n=160):
    s = (r.get('compile_output') or '').strip().replace('\n', ' ')
    return s[:n]


def run(D=None, RP=None):
    D = C.decisions() if D is None else D; RP = C.replay_frame() if RP is None else RP; TI = C.traj_index()
    res = {}
    # 1. held-out error tables
    ht = error_tables(D, C.MODELS4, ['run_id'], 'group'); ht.to_csv(C.OUT / 'part1_heldout_error_counts.csv', index=False)
    seeds = error_tables(D, {k: k for k in C.ALL_MODELS}, ['run_id'], 'group'); seeds.to_csv(C.OUT / 'part1_heldout_error_counts_all_seeds.csv', index=False)
    # 2. replay error tables (unit = reference x task; a VerilogEval task repeats over 4 references)
    RPx = RP.rename(columns={'task': 'task_id'}); RPx['run_id'] = RPx.reference + '/' + RPx.task_id; RPx['state_index'] = RPx.iteration
    rt = error_tables(RPx, C.MODELS4, ['run_id'], None); rt.to_csv(C.OUT / 'part1_replay_error_counts.csv', index=False)
    # 3. worst runs per model and type (held-out and replay)
    worst = []
    for src, frame in (('heldout', D), ('replay', RPx)):
        for name, k in C.MODELS4.items():
            for kind in ('false_pessimistic', 'false_optimistic'):
                w = worst_runs(frame, k, kind, ['run_id'])
                for _, r in w.iterrows():
                    worst.append({'source': src, 'model': name, 'error': kind, 'run_id': r.run_id, 'task': r.task_id,
                                  'family': r.get('group', 'verilogeval'), 'worst_attempt': int(r.state_index), 'score': round(float(r[k]), 4),
                                  'run_length': int(frame[frame.run_id == r.run_id].state_index.max())})
    pd.DataFrame(worst).to_csv(C.OUT / 'part1_worst_runs.csv', index=False)
    res['tables'] = {'heldout': ht, 'replay': rt}
    return res, D, RPx, TI


# ----------------------------------------------------------------- representative cases (selected from part1_worst_runs.csv)
CASES = {
    'A_late_false_pessimistic_c906_plic_arb4_s1': ('heldout', 'seed_1/c906_plic_arb4', [8, 9, 10, 11, 13],
        'late false pessimism: every model below 0.15 from attempt 8; GBT 0.021 at 10; verified success at 14 (Codex observation 4)'),
    'B_late_false_pessimistic_cvw_clmul_s1': ('heldout', 'seed_1/cvw_clmul', [9, 12, 15, 18],
        'late false pessimism in all four models; success at the last possible attempt (19)'),
    'C_middle_false_pessimistic_jku_alu16_flags_s0': ('heldout', 'seed_0/jku_alu16_flags', [3, 4, 5],
        'middle false pessimism: GBT 0.059 at attempt 4; success at 6'),
    'D_late_false_optimistic_c910_decd_special_s0': ('heldout', 'seed_0/c910_decd_special', [2, 4, 9, 15, 19],
        'late false optimism: LSTM-sequence 0.976 and MLP ~0.93 while the run never compiles cleanly; eventual failure (Codex observation 3)'),
    'E_early_false_optimistic_cvw_comparator16_s0': ('heldout', 'seed_0/cvw_comparator16', [1, 4, 10, 19],
        'early false optimism: GBT 0.94 at attempt 1 on a 9-line design; all 4 seeds of this task fail'),
}


def gbt_case_contrib(rid, steps, D):
    import pooled as P
    g = D[D.run_id == rid].group.iloc[0]
    m, X, rows, te = refit_gbt_fold(g)
    saved = D.set_index(['run_id', 'state_index']).gbt
    gp = m.predict_proba(X[te])[:, 1]
    gap = float(max(abs(gp[j] - saved[(rows[i]['run_id'], rows[i]['state_index'])]) for j, i in enumerate(te)))
    assert gap < 1e-12, gap                       # exact reproduction of the saved held-out GBT
    key = {(r['run_id'], r['state_index']): i for i, r in enumerate(rows)}
    cs = gbt_contributions(m, X[[key[(rid, s)] for s in steps]], list(P.H))
    return [{'attempt': s, 'p': 1 / (1 + np.exp(-c['logit'])), 'base_logit': c['base'], 'logit': c['logit'],
             'top': sorted(((n, c['z'][n], v) for n, v in c['phi'].items()), key=lambda t: -abs(t[2]))[:5]} for s, c in zip(steps, cs)], gap


def replay_case(reference_index=3, task='Prob079_fsm3onehot'):
    import replay_text as RT, text_adapter as TA, joblib, pooled as P
    d = C.R / 'results/ace/longrun' / RT.FB.RUNS[reference_index - 1]; path = d / task / 'trajectory.jsonl'
    recs = TA.B.TR.iterations(path); cap = C.read(d / 'config.json')['hard_cap']; codes = [TA.B.code_for(path, r) for r in recs]
    feats = [TA.features(recs[:j + 1], cap, codes[:j + 1]) for j in range(len(recs))]
    pipe = joblib.load(C.WC_DIR / 'gbt_pooled/history.joblib')['pipeline']
    X = np.array([[np.nan if f[n] is None else float(f[n]) for n in P.H] for f in feats])
    cs = gbt_contributions(pipe, X, list(P.H))
    RP = C.replay_frame(); sub = RP[(RP.reference == f'reference_{reference_index}') & (RP.task == task)].set_index('iteration')
    lines = []; prev = None
    for j, (r, c) in enumerate(zip(recs, cs)):
        it = r['iteration']; code = codes[j]
        ed = None if prev is None else round(1 - difflib.SequenceMatcher(None, prev.splitlines(), code.splitlines()).ratio(), 3); prev = code
        ca = r.get('context_after') or {}
        row = {'attempt': it, 'action': r.get('coordinator_action'), 'rung': r.get('current_rung'), 'next_rung_planned': ca.get('current_rung'),
               'pending_entry': ca.get('pending_rung_entry'), 'dup_gens': r.get('duplicate_generations_this_iteration'),
               'compile_ok': r.get('compile_ok'), 'testbench_pass': r.get('pass'), 'edit_frac': ed,
               'reflection_category': (r.get('reflection') or {}).get('failure_category'),
               'GBT_top3': '; '.join(f"{n}:{v:+.2f}" for n, v in sorted(c['phi'].items(), key=lambda kv: -abs(kv[1]))[:3])}
        for name, k in C.MODELS4.items():
            row[name] = round(float(sub[k][it]), 4) if it in sub.index else None
        if it in sub.index: assert abs(1 / (1 + np.exp(-c['logit'])) - sub['gbt'][it]) < 1e-12
        lines.append(row)
    return pd.DataFrame(lines), recs


def write_cases(D, TI):
    index = []
    for cid, (src, rid, steps, why) in CASES.items():
        tab, recs = reconstruct(rid, D, TI)
        contrib, gap = gbt_case_contrib(rid, steps, D)
        r0 = D[D.run_id == rid].iloc[0]
        md = [f'# Case {cid}', '', f'- run: `{rid}`; task `{r0.task_id}`; family `{r0.group}`; part `{r0.part}`',
              f'- eventual outcome: {"verified success" if r0.label == 1 else "failure"} (label {int(r0.label)}); trajectory records: {len(recs)}',
              f'- why selected: {why}', '',
              '## Trajectory (one row per evaluated candidate; model scores are held-out, made after that attempt)', '',
              tab.drop(columns=['success']).to_markdown(index=False), '',
              f'## GBT contributions (exact path-dependent TreeSHAP on the re-fitted fold model; reproduces the saved held-out score, max gap {gap:.1e})', '']
        for c in contrib:
            md.append(f"- attempt {c['attempt']}: p = {c['p']:.4f} (base log-odds {c['base_logit']:+.2f}, total {c['logit']:+.2f}); " +
                      '; '.join(f'{n} = {z:.4g} -> {v:+.2f}' for n, z, v in c['top']))
        md += ['', '## Compiler output at failed-compile attempts (first 160 chars)', '']
        md += [f"- attempt {r['iteration']}: {compile_snip(r)}" for r in recs if r.get('compile_ok') is False][:6]
        md += ['', '## Last reflection before the final attempt', '', '```', json.dumps({k: (recs[-2].get('reflection') or {}).get(k) for k in ('failure_category', 'root_cause', 'recommended_change')}, indent=1)[:1200], '```']
        (C.OUT / 'cases' / f'{cid}.md').write_text('\n'.join(md) + '\n')
        index.append({'case': cid, 'source': src, 'run': rid, 'task': r0.task_id, 'family': r0.group, 'label': int(r0.label), 'selected_because': why})
    tab, recs = replay_case(3)
    md = ['# Case F_replay_false_pessimistic_Prob079_reference_3', '', '- VerilogEval development replay (evaluation only); fixed-20 reference 3; solved by the testbench at attempt 19',
          '- why selected: the solve that binds every model\'s 80/80 cutoff; LSTM-sequence flat at 0.0328 from attempt 11 (Codex observation 2)', '',
          '## Trajectory (final pooled models; GBT contributions from the saved final pooled GBT, exact)', '', tab.to_markdown(index=False)]
    (C.OUT / 'cases' / 'F_replay_false_pessimistic_Prob079_reference_3.md').write_text('\n'.join(md) + '\n')
    index.append({'case': 'F_replay_false_pessimistic_Prob079_reference_3', 'source': 'replay', 'run': 'reference_3/Prob079_fsm3onehot', 'task': 'Prob079_fsm3onehot', 'family': 'verilogeval', 'label': 1,
                  'selected_because': 'binds every 80/80 cutoff'})
    pd.DataFrame(index).to_csv(C.OUT / 'part1_case_index.csv', index=False)
    return index
