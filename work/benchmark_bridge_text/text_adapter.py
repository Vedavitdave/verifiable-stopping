"""Explicit adapter: text_input_comparison/v1 models -> offline VerilogEval development replay.

Separate from work/benchmark_bridge (left unchanged). It reuses, without editing:
  * work/benchmark_bridge/replay.py      history inputs for default (ungated) histories
  * work/text_input_comparison/run.py    the frozen extractor (in-memory form), TEXT names,
                                          ARMS feature orders and the `eight` mapping
so replay inputs are produced by the same code that built the training rows.
No model, simulator or checker calls; no fitting; no tuning.
"""
from pathlib import Path
import hashlib, importlib.util, math, sys

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'verilog_eval_demo/stopping_dataset.py').is_file())
sys.path.insert(0, str(ROOT / 'work/benchmark_bridge'))
import replay as B  # noqa: E402  (existing bridge, unchanged)

MODEL_DIR = ROOT / 'results/gbt/text-inputs-b1-b7-2026-11-02-r1'
CONTRACT = 'text_input_comparison/v1'
# Frozen bytes; any change refuses to run rather than silently using different definitions.
FROZEN = {
    'work/text_input_comparison/run.py': 'a82c6f28f53bed609a9b893d8fdd41fd4c53b025d9e433e962a4608d4c6c7dd5',
    'work/text_input_comparison/frozen_text_inputs.py': '1c9f111a837fb2019b1b71c1031c4bd6719caa57ee8ef5761519d9089e550322',
}

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

for rel, h in FROZEN.items():
    if sha(ROOT / rel) != h:
        raise RuntimeError('Frozen text-input code changed: ' + rel)

_spec = importlib.util.spec_from_file_location('text_input_comparison_run', ROOT / 'work/text_input_comparison/run.py')
TIC = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(TIC)
HISTORY = tuple(TIC.H)
TEXT = tuple(TIC.TEXT)
ARMS = {a: tuple(TIC.ARMS[a]) for a in ('history', 'history_text')}
CONTRACT_NAMES = HISTORY + TEXT
if HISTORY != B.HISTORY:
    raise RuntimeError('Training history inputs differ from bridge history inputs')
_run_records = TIC.ns['run_records']   # frozen extractor operating on in-memory records


def text_inputs(prefix):
    """The eight text inputs for the LAST record of `prefix`, using only `prefix`.
    `prefix` is the list of iteration records up to and including the current attempt.
    The current reflection is part of the current record: it exists only after its
    reflection call has been made (and paid for)."""
    if not prefix:
        raise ValueError('Empty prefix')
    if [r['iteration'] for r in prefix] != list(range(1, len(prefix) + 1)):
        raise ValueError('Non-contiguous prefix')
    if any(r.get('record_type') != 'iteration' for r in prefix):
        # The frozen extractor silently skips non-iteration records; refuse instead.
        raise ValueError('Prefix must contain iteration records only')
    state = _run_records(prefix)[-1]
    eight = TIC.eight(state)
    return {n: eight[n] for n in TEXT}


def features(prefix, cap, codes):
    """History inputs (existing bridge definitions) + text inputs; prefix only."""
    hist = B.features(prefix, cap, codes)           # refuses gated histories, checks prefix
    text = text_inputs(prefix)
    if set(text) != set(TEXT):
        raise AssertionError('Text input names changed')
    return {**{n: hist[n] for n in HISTORY}, **{n: text[n] for n in TEXT}}


class TextPredictor:
    """Loads one locally generated, trusted text_input_comparison/v1 artifact."""
    def __init__(self, arm, model_dir=MODEL_DIR):
        if arm not in ARMS:
            raise ValueError('Unsupported arm ' + arm)
        self.arm, self.path = arm, Path(model_dir) / (arm + '.joblib')
        import joblib
        self.artifact = joblib.load(self.path)
        if self.artifact.get('feature_contract') != CONTRACT:
            raise ValueError('Wrong model contract')
        self.names = tuple(self.artifact['feature_names'])
        if self.names != ARMS[arm]:
            raise ValueError('Feature names or order differ from training plan')
        classes = list(self.artifact['pipeline'].classes_)
        if set(classes) != {0, 1}:
            raise ValueError('Need both binary classes')
        self.positive = classes.index(1)
        self.sha256 = sha(self.path)

    def row(self, values):
        if set(values) != set(CONTRACT_NAMES):
            raise ValueError('Incomplete/unexpected feature contract')
        row = []
        for n in self.names:
            v = values[n]
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
                raise ValueError('Invalid numeric input ' + n)
            row.append(math.nan if v is None else float(v))   # same as training matrix()
        return row

    def predict(self, values):
        p = float(self.artifact['pipeline'].predict_proba([self.row(values)])[0, self.positive])
        if not 0 <= p <= 1:
            raise ValueError('Invalid predicted score')
        return p
