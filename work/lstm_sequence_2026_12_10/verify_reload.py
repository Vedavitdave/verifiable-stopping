"""Reload check for the LSTM sequence experiment (no new results):
  1. reload every saved LSTM model and reproduce every saved replay probability;
  2. recompute scores.json and decision.json from the saved predictions and replay;
  3. refit the seed-0 sequence and control models on one fold and reproduce their saved held-out predictions.
  .venv-gbt/bin/python work/lstm_sequence_2026_12_10/verify_reload.py --out results/neural/lstm-sequence-2026-12-10-r1
"""
import argparse, json, pathlib, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import experiment as E  # noqa: E402
import numpy as np, joblib  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', type=pathlib.Path, required=True); a = ap.parse_args(); out = a.out
    E.MECH['on'] = (out / 'MECHANICS_ONLY_NOT_RESULTS.txt').exists()
    E.MECH['maxiter'] = json.loads((out / 'fit_log.json').read_text())['maxiter_used'] if E.MECH['on'] else None
    import text_adapter as A, replay_text as RT
    models = {p.stem: E.SeqPredictor(joblib.load(p)) for p in sorted((out / 'models').glob('*.joblib'))}
    assert len(models) == 2 * len(E.ST['seeds'])
    saved = {(r['reference'], r['task'], r['iteration']): r['probability'] for r in json.loads((out / 'replay_predictions.json').read_text())}
    worst = 0.0; n = 0
    for i, d in enumerate([E.R / 'results/ace/longrun' / r for r in RT.FB.RUNS], 1):
        cap = E.read(d / 'config.json')['hard_cap']
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs = A.B.TR.iterations(path); codes = [A.B.code_for(path, r) for r in recs]
            feats = [{k: v for k, v in A.features(recs[:j + 1], cap, codes[:j + 1]).items() if k in E.H} for j in range(len(recs))]
            for j, r in enumerate(recs):
                if r.get('pass'): continue
                s = saved[f'reference_{i}', path.parent.name, r['iteration']]
                for k, m in models.items(): worst = max(worst, abs(m.last(feats[:j + 1]) - s[k]))
                n += 1
    assert n == len(saved) and worst == 0.0, (n, len(saved), worst)
    d, rows, runs, X, y, grp, w_pool, w_split = E.load()
    pr = json.loads((out / 'predictions.json').read_text())
    keys = [k for k in pr[0] if k == 'gbt' or k.startswith(('mlp', 'lstm_'))]
    preds = {k: np.array([r[k] for r in pr]) for k in keys}
    sc = E.scores(preds, rows, y, grp, w_pool, w_split)
    assert json.loads(json.dumps(sc)) == json.loads((out / 'scores.json').read_text()), 'scores differ'
    rep = json.loads((out / 'replay.json').read_text())
    assert json.loads(json.dumps(E.decide(sc, rep))) == json.loads((out / 'decision.json').read_text()), 'decision differs'
    g = sorted(set(grp))[0]; tr = np.where(grp != g)[0]; te = np.where(grp == g)[0]
    for arm in E.ARMS:
        m, _ = E.fit_arm(arm, tr, X, y, w_pool, runs, rows, 0)
        assert np.array_equal(E.predict(m, te, X, runs, rows), preds[f'{arm}_s0'][te]), f'{arm} refit differs'
    print(json.dumps({'replay_probabilities_reproduced': n, 'models': len(models), 'scores_and_decision_reproduced': True, 'refit_fold': g}))
    print('VERIFY_OK')


if __name__ == '__main__':
    main()
