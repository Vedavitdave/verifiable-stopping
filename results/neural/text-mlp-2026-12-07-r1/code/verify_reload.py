"""Reload both final text models; reproduce in-sample and replay probabilities; refit held-out folds from plan settings; recompute Brier."""
from pathlib import Path
import sys, json
R = Path(__file__).resolve().parents[2]; HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
import numpy as np, joblib
import experiment as E, replay_dev as RD, text_adapter as A
read = lambda p: json.loads(Path(p).read_text())
def main():
    P = read(E.OUT / 'predictions.json'); S = read(E.OUT / 'scores.json'); RP = read(E.OUT / 'replay_predictions.json')
    data = {(r['run_id'], r['state_index']): r for r in read(E.REF / 'dataset_with_text.json')['rows']}
    rows = [data[p['run_id'], p['state_index']] for p in P]
    Xh = np.array(E.T.matrix(rows, E.H), float); Xt = np.array(E.T.matrix(rows, E.HT), float)
    y = np.array([p['label'] for p in P]); w = np.array([p['weight'] for p in P]); gr = np.array([p['group'] for p in P]); tasks = np.array([p['task_id'] for p in P])
    comp, rep, _ = E.training_texts(rows); assert comp == [p['compiler_text'] for p in P] and rep == [p['repair_text'] for p in P]
    m8 = joblib.load(E.OUT / 'history_text.joblib')['pipeline']; mt = joblib.load(E.OUT / 'tfidf_mlp.joblib')['model']
    d_in = max(float(np.max(np.abs(E.pos(m8, Xt) - [p['final_in_sample_text8'] for p in P]))), float(np.max(np.abs(E.pos(mt, Xh, comp, rep) - [p['final_in_sample_tfidf'] for p in P]))))
    h8 = np.full(len(y), np.nan); ht = np.full(len(y), np.nan)
    for g in sorted(set(gr)):
        tr, te = gr != g, gr == g; idx = np.where(te)[0]; tix = np.where(tr)[0]
        h8[te] = E.pos(E.mlp_pipe(0).fit(Xt[tr], y[tr], mlp__sample_weight=w[tr]), Xt[te])
        ht[te] = E.pos(E.TM.TfidfMLP(E.S, 0).fit(Xh[tr], [comp[i] for i in tix], [rep[i] for i in tix], y[tr], w[tr], tasks[tr], gr[tr]), Xh[te], [comp[i] for i in idx], [rep[i] for i in idx])
    d_held = max(float(np.max(np.abs(h8 - [p['mlp_history_text8'] for p in P]))), float(np.max(np.abs(ht - [p['mlp_history_tfidf'] for p in P]))))
    p8 = A.TextPredictor('history_text', E.OUT); pt = RD.TfidfPredictor()
    d_rep = max(max(abs(p8.predict(r['features']) - r['probability']['mlp_history_text8']), abs(pt.predict(r['features'], r['compiler_text'], r['repair_text']) - r['probability']['mlp_history_tfidf'])) for r in RP)
    b = {'mlp_history_text8': E.brier(h8, y, w), 'mlp_history_tfidf': E.brier(ht, y, w)}
    res = {'final_in_sample_max_abs_diff': d_in, 'heldout_refit_max_abs_diff': d_held, 'replay_prob_max_abs_diff': d_rep, 'brier_recomputed': b, 'brier_reported': {k: S['brier'][k] for k in b},
           'pass': d_in == 0 and d_held < 1e-12 and d_rep == 0 and all(abs(b[k] - S['brier'][k]) < 1e-12 for k in b)}
    (E.OUT / 'reload_check.json').write_text(json.dumps(res, indent=2) + '\n'); print(json.dumps(res, indent=1)); assert res['pass']
if __name__ == '__main__': main()
