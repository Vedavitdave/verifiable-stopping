"""Independent check: reload the saved MLP and reproduce (1) final in-sample predictions, (2) held-out
fold predictions by refitting from plan.json settings, (3) replay probabilities, (4) all reported Brier scores."""
from pathlib import Path
import sys, json, hashlib, importlib.util
R = Path(__file__).resolve().parents[2]
OUT = R / 'results/neural/mlp-history-2026-12-07-r1'
sys.path.insert(0, str(R / 'work/neural_mlp_history_2026_12_07')); sys.path.insert(0, str(R / 'work/benchmark_bridge_text'))
import numpy as np, joblib
import experiment as E
import text_adapter as A
read = lambda p: json.loads(Path(p).read_text())
def main():
    art = joblib.load(OUT / 'history.joblib'); pl = art['pipeline']; P = read(OUT / 'predictions.json'); S = read(OUT / 'scores.json')
    assert art['plan_sha256'] == hashlib.sha256((OUT / 'plan.json').read_bytes()).hexdigest()
    data = read(E.REF / 'dataset_with_text.json'); rows = {(r['run_id'], r['state_index']): r for r in data['rows'] if r['label'] is not None}
    X = np.array(E.T.matrix([rows[p['run_id'], p['state_index']] for p in P], E.NAMES), dtype=float)
    y = np.array([p['label'] for p in P]); w = np.array([p['weight'] for p in P]); gr = np.array([p['group'] for p in P])
    d1 = float(np.max(np.abs(E.pos(pl, X) - np.array([p['mlp_final_in_sample'] for p in P]))))
    held = np.full(len(P), np.nan)
    for g in sorted(set(gr)):
        m, _ = E.fit_mlp(X[gr != g], y[gr != g], w[gr != g], 0); held[gr == g] = E.pos(m, X[gr == g])
    d2 = float(np.max(np.abs(held - np.array([p['mlp_heldout_seed0'] for p in P]))))
    b = E.brier(held, y, w); bg = E.brier([p['gbt_heldout'] for p in P], y, w)
    pred = A.TextPredictor('history', OUT); RP = read(OUT / 'replay_predictions.json')
    d3 = max(abs(pred.predict(r['features']) - r['probability']['mlp_history']) for r in RP)
    res = {'final_in_sample_max_abs_diff': d1, 'heldout_refit_max_abs_diff': d2, 'replay_prob_max_abs_diff': d3,
           'brier_mlp_recomputed': b, 'brier_mlp_reported': S['brier']['mlp_seed0'], 'brier_gbt_recomputed': bg, 'brier_gbt_reported': S['brier']['gbt_saved'],
           'pass': d1 == 0 and d2 < 1e-12 and d3 == 0 and abs(b - S['brier']['mlp_seed0']) < 1e-12 and abs(bg - S['brier']['gbt_saved']) < 1e-12}
    (OUT / 'reload_check.json').write_text(json.dumps(res, indent=2) + '\n'); print(json.dumps(res, indent=1))
if __name__ == '__main__': main()
