"""Shared loaders for the stopping-controller failure diagnostics (2026-12-14).

Diagnostic only: reads saved predictions, saved models and saved trajectories. Writes only under
work/failure_diagnostics_2026_12_14/out/. Nothing here generates candidates, calls a model, simulator or
checker, or changes a frozen result.
"""
import json, pathlib, sys, hashlib
import numpy as np, pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
R = HERE.parents[1]
OUT = HERE / 'out'; (OUT / 'figures').mkdir(parents=True, exist_ok=True); (OUT / 'cases').mkdir(exist_ok=True)
# order matters: work/wave_c_refit also has an experiment.py; the LSTM experiment's must win
for p in reversed(('work/lstm_sequence_2026_12_10', 'work/wave_c_refit', 'work/benchmark_bridge_text', 'verilog_eval_demo')):
    sys.path.insert(0, str(R / p))
import experiment as _E
assert pathlib.Path(_E.__file__).parent.name == 'lstm_sequence_2026_12_10', _E.__file__

LSTM_DIR = R / 'results/neural/lstm-sequence-2026-12-10-r1'
WC_DIR = R / 'results/neural/wave-c-refit-r1'
INPUTS = R / 'work/lstm_sequence_2026_12_10/inputs/pooled_inputs.json'
MODELS4 = {'GBT': 'gbt', 'MLP': 'mlp', 'LSTM-sequence': 'lstm_sequence_s0', 'LSTM-current': 'lstm_current_s0'}
ALL_MODELS = ['gbt', 'mlp'] + [f'lstm_sequence_s{s}' for s in range(5)] + [f'lstm_current_s{s}' for s in range(5)]
BANDS = [(1, 1, 'attempt 1'), (2, 3, 'attempts 2-3'), (4, 8, 'attempts 4-8'), (9, 19, 'attempts 9-19')]
read = lambda p: json.loads(pathlib.Path(p).read_text())
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

TRAIN_ROOTS = None


def band(s):
    for lo, hi, name in BANDS:
        if lo <= s <= hi: return name


def decisions():
    """The 821 held-out decisions with labels, weights, groups, task ids, inputs and every saved held-out prediction."""
    pred = pd.DataFrame(read(LSTM_DIR / 'predictions.json'))
    inp = read(INPUTS)
    rows = pd.DataFrame([{**{k: v for k, v in r.items() if k != 'features'}, **r['features']} for r in inp['rows'] if r['label'] is not None])
    df = pred.merge(rows.drop(columns=['label', 'group', 'part']), on=['run_id', 'state_index'], how='left', validate='one_to_one')
    assert len(df) == 821 and df.task_id.notna().all()
    df['band'] = df.state_index.map(band)
    df['run_len'] = df.groupby('run_id').state_index.transform('max')
    return df


def train_roots():
    import pooled as P
    return P.ROOTS + P.stage_seed_dirs('c1', R / 'results/ace/late_recovery_c1/late-recovery-c1-r1') + \
        P.stage_seed_dirs('c2', R / 'results/ace/late_recovery_c2/late-recovery-c2-r1')


def traj_index():
    """run_id ('seed_k/task') -> trajectory.jsonl of the training run (only pooled runs are asked for)."""
    idx = {}
    for root in train_roots():
        root = pathlib.Path(root)
        for t in sorted(root.glob('*/trajectory.jsonl')):
            rid = f'{root.name}/{t.parent.name}'
            idx.setdefault(rid, []).append(t)
    return idx


def iterations(path):
    return [r for r in (json.loads(l) for l in pathlib.Path(path).read_text().splitlines() if l.strip()) if r.get('record_type') == 'iteration']


def replay_frame():
    """Every scored VerilogEval development state with all saved replay probabilities and its eventual outcome."""
    import replay_text as RT
    SE, FB = RT.SE, RT.FB
    rp = read(LSTM_DIR / 'replay_predictions.json')
    solved = {}
    for i, d in enumerate([R / 'results/ace/longrun' / r for r in FB.RUNS], 1):
        for p in sorted(d.glob('*/trajectory.jsonl')):
            pr = SE.load_problem(p); solved[(f'reference_{i}', pr.problem_id)] = pr.solve_iteration
    df = pd.DataFrame([{'reference': r['reference'], 'task': r['task'], 'iteration': r['iteration'], **r['probability']} for r in rp])
    df['solve_iteration'] = [solved[(a, b)] for a, b in zip(df.reference, df.task)]
    df['label'] = [int(s is not None and s > it) for s, it in zip(df.solve_iteration, df.iteration)]
    return df


def save_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)) + '\n')
