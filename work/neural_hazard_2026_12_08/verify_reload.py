"""Reload the next-attempt MLP; reproduce final in-sample, held-out refits, replay probabilities and the reported next-label Brier."""
from pathlib import Path
import sys, json
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
import numpy as np, joblib
import experiment as E, text_adapter as A
read = lambda p: json.loads(Path(p).read_text())
def main():
    P = read(E.OUT / 'predictions.json'); S = read(E.OUT / 'scores.json'); RP = read(E.OUT / 'replay_predictions.json')
    data = {(r['run_id'], r['state_index']): r for r in read(E.REF / 'dataset_with_text.json')['rows']}
    X = np.array(E.T.matrix([data[p['run_id'], p['state_index']] for p in P], E.H), float)
    y = np.array([p['next_label'] for p in P]); w = np.array([p['weight'] for p in P]); gr = np.array([p['group'] for p in P])
    m = joblib.load(E.OUT / 'history.joblib')['pipeline']
    d1 = float(np.max(np.abs(E.pos(m, X) - [p['mlp_next_final_in_sample'] for p in P])))
    h = np.full(len(y), np.nan)
    for g in sorted(set(gr)): h[gr == g] = E.pos(E.mlp(0).fit(X[gr != g], y[gr != g], mlp__sample_weight=w[gr != g]), X[gr == g])
    d2 = float(np.max(np.abs(h - [p['mlp_next'] for p in P])))
    pr = A.TextPredictor('history', E.OUT); d3 = max(abs(pr.predict(r['features']) - r['probability']['mlp_next']) for r in RP)
    b = E.brier(h, y, w)
    res = {'final_in_sample_max_abs_diff': d1, 'heldout_refit_max_abs_diff': d2, 'replay_prob_max_abs_diff': d3, 'brier_next_recomputed': b, 'brier_next_reported': S['brier_next']['mlp_next'],
           'pass': d1 == 0 and d2 < 1e-12 and d3 == 0 and abs(b - S['brier_next']['mlp_next']) < 1e-12}
    (E.OUT / 'reload_check.json').write_text(json.dumps(res, indent=2) + '\n'); print(json.dumps(res, indent=1)); assert res['pass']
if __name__ == '__main__': main()
