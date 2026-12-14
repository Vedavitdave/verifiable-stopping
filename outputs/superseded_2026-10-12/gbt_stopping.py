"""GBT scaffold for normalized external-RTL continuation runs. No collection tools.

Input contract and invocation: docs/gbt_stopping_scaffold.md.
scikit-learn is imported only by evaluate(), never by dataset construction.
"""
import argparse
import json
import math
import pathlib

BASE = ('candidate_index', 'remaining_budget', 'no_improvement_streak',
        'compile_failures_so_far', 'cumulative_tokens', 'last_step_tokens',
        'code_change_fraction', 'distinct_candidates', 'current_rung')
SIM = ('sim_mismatch_fraction', 'sim_first_mismatch_index', 'sim_unknown')
FORMAL = ('formal_different', 'formal_unknown', 'formal_supported')
ARMS = {'history': BASE, 'history_sim': BASE + SIM,
        'history_sim_formal': BASE + SIM + FORMAL}
BENCHMARKS = {'verilogeval', 'cvdp', 'resbench'}


def build_dataset(runs):
    """Use future outcomes for labels only; preserve all states for replay.

    Caller supplies normalized records, not checker-audit pairs. Unknown checks
    anywhere in an unsolved continuation exclude that run from fitting.
    """
    rows, excluded, seen = [], [], set()
    definitions = set()
    for run in runs:
        rid = run['run_id']
        if rid in seen:
            raise ValueError('duplicate run_id: ' + rid)
        seen.add(rid)
        if run['source'].lower() in BENCHMARKS:
            raise ValueError('evaluation-only source cannot be fitted: ' + run['source'])
        for key in ('project_id', 'task_id', 'policy_id', 'checker_contract_id'):
            if not run.get(key):
                raise ValueError('missing ' + key)
        definitions.add((run['policy_id'], run['checker_contract_id'], run['cap']))
        steps = run['steps']
        cap = run['cap']
        if not isinstance(cap, int) or cap < 1 or not steps:
            raise ValueError('invalid cap or empty steps')
        if [s['index'] for s in steps] != list(range(1, len(steps) + 1)) or len(steps) > cap:
            raise ValueError('steps must be consecutive and within cap')
        if any(s['success'] for s in steps[:-1]):
            raise ValueError('run continued after success')
        solved = bool(steps[-1]['success'])
        if solved != (run['terminal_reason'] == 'success'):
            raise ValueError('terminal outcome disagrees with steps')
        complete = solved or (run['terminal_reason'] == 'cap' and len(steps) == cap)
        # Exhaustion requires explicit confirmation of the collector's fixed policy.
        complete |= run['terminal_reason'] == 'action_exhaustion' and run.get('exhaustion_confirmed', False)
        missing = any(s.get('evidence_missing', False) for s in steps)
        if not complete or (missing and not solved):
            excluded.append({'run_id': rid, 'reason': 'incomplete_or_missing_evidence'})
            continue
        tokens, compile_failures = 0, 0
        local = []
        for s in steps:
            if s['tokens'] < 0:
                raise ValueError('negative token count')
            tokens += s['tokens']
            compile_failures += s['compile_status'] == 'fail'
            if s['success'] or s['index'] >= cap:
                continue
            f = s['features']
            unknown = set(f) - set(BASE + SIM + FORMAL)
            if unknown:
                raise ValueError('unapproved features: ' + str(sorted(unknown)))
            values = dict(f, candidate_index=s['index'], remaining_budget=cap-s['index'],
                          compile_failures_so_far=compile_failures, cumulative_tokens=tokens,
                          last_step_tokens=s['tokens'])
            for key in ARMS['history_sim_formal']:
                v = values.get(key)
                if v is not None and (not isinstance(v, (int, float)) or not math.isfinite(v)):
                    raise ValueError('feature must be finite numeric or null: ' + key)
            local.append({'run_id': rid, 'project_id': run['project_id'],
                          'task_id': run['task_id'], 'label': int(solved),
                          'features': values})
        rows.extend(local)
    if len(definitions) > 1:
        raise ValueError('do not pool different policies, checker contracts or caps')
    # Every task has total fitting weight 1, regardless of seeds or state count.
    counts = {}
    for r in rows:
        key = (r['project_id'], r['task_id'])
        counts[key] = counts.get(key, 0) + 1
    for r in rows:
        r['weight'] = 1 / counts[(r['project_id'], r['task_id'])]
    return {'rows': rows, 'excluded_runs': excluded,
            'contract': list(next(iter(definitions))) if definitions else None}


def evaluate(dataset):
    """Leave one project out; compare identical rows in all three arms.

    This is exploratory scoring with fixed parameters, not threshold tuning or
    final evaluation. Imputation and the constant baseline use training folds only.
    """
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    rows = dataset['rows']
    projects = sorted({r['project_id'] for r in rows})
    if len(projects) < 3:
        raise ValueError('need at least three projects; this is a feasibility minimum only')
    reports, predictions = [], []
    for project in projects:
        train = [r for r in rows if r['project_id'] != project]
        test = [r for r in rows if r['project_id'] == project]
        if {r['label'] for r in train} != {0, 1}:
            raise ValueError('each training fold needs both outcomes: ' + project)
        rate = sum(r['weight'] * r['label'] for r in train) / sum(r['weight'] for r in train)
        def brier(ps):
            return sum(r['weight'] * (p-r['label'])**2 for r,p in zip(test, ps)) / sum(r['weight'] for r in test)
        for arm, names in ARMS.items():
            def matrix(rs):
                return [[float('nan') if r['features'].get(n) is None else r['features'][n]
                         for n in names] for r in rs]
            # Constant imputation + explicit missing flags; fit only on training.
            imp = SimpleImputer(strategy='constant', fill_value=0, add_indicator=True,
                                keep_empty_features=True)
            xtrain = imp.fit_transform(matrix(train))
            xtest = imp.transform(matrix(test))
            model = GradientBoostingClassifier(n_estimators=100, learning_rate=0.05,
                      max_depth=2, min_samples_leaf=10, random_state=0)
            model.fit(xtrain, [r['label'] for r in train], sample_weight=[r['weight'] for r in train])
            ps = model.predict_proba(xtest)[:, list(model.classes_).index(1)]
            reports.append({'held_out_project': project, 'arm': arm,
                            'brier': brier(ps), 'constant_brier': brier([rate]*len(test)),
                            'states': len(test), 'tasks': len({r['task_id'] for r in test})})
            for r,p in zip(test, ps):
                predictions.append({'run_id': r['run_id'], 'project_id': project, 'arm': arm,
                                    'candidate_index': r['features']['candidate_index'],
                                    'label': r['label'], 'probability': float(p)})
    return {'folds': reports, 'predictions': predictions,
            'parameters': {'trees': 100, 'depth': 2, 'learning_rate': 0.05, 'min_leaf': 10},
            'warning': 'Exploratory predictor scoring only; no stopping threshold selected.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=['dataset', 'evaluate'])
    p.add_argument('input', type=pathlib.Path)
    p.add_argument('output', type=pathlib.Path)
    a = p.parse_args()
    data = json.loads(a.input.read_text())
    result = build_dataset(data) if a.mode == 'dataset' else evaluate(data)
    # Never overwrite a previous result.
    with a.output.open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    main()
