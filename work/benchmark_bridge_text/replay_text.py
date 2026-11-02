"""Development-only replay: history GBT vs history+text GBT on the four completed full-budget
VerilogEval development runs (4 repeats of the same 30 subset30 tasks).

Frozen before replay: models, extractor, cutoff grid (the 2026-10-28 grid), rule baselines and
accounting. Whole grid reported; no cutoff selected. Never fits, tunes or calls a model/checker.
"""
from pathlib import Path
import argparse, copy, json, statistics, sys, time
import text_adapter as A
B, ROOT = A.B, A.ROOT
sys.path.insert(0, str(ROOT / 'work/benchmark_bridge'))
sys.path.insert(0, str(ROOT / 'verilog_eval_demo'))
import full_budget as FB          # existing validation of completed full-budget references
import threshold_tradeoff as TT   # existing cutoff grid
import stopping_eval as SE

OUT_DEFAULT = ROOT / 'results/gbt/text-dev-replay-2026-11-02-r1'
GRID_SOURCE = ROOT / 'results/gbt/development-threshold-tradeoff-2026-10-28-r1/tradeoff.json'
ARMS = ('history', 'history_text')
REF_TOKENS, REF_SOLVED = 3238237, 80


def save(out, name, value):
    (out / name).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def inventory(paths):
    return {str(p.relative_to(ROOT)): A.sha(p) for d in paths for p in sorted(d.rglob('*')) if p.is_file()}


def score_problem(path, cap, predictors):
    """Prefix-only inputs and scores for every failed candidate of one problem."""
    recs = B.TR.iterations(path); codes = []; rows = []
    for i, r in enumerate(recs):
        codes.append(B.code_for(path, r))
        if r.get('pass'):
            continue   # verifier pass is accepted first and is never scored
        f = A.features(recs[:i + 1], cap, codes)
        rows.append({'task': path.parent.name, 'iteration': r['iteration'], 'features': f,
                     'probability': {a: m.predict(f) for a, m in predictors.items()}})
    return recs, codes, rows


def future_change_check(recs, codes, rows, cap, predictors):
    """Rewrite every LATER attempt (pass flag, compiler text, reflection, tokens, code) and
    confirm each earlier state's inputs and scores are unchanged. Returns checks done."""
    n = 0
    for row in rows:
        i = row['iteration']
        changed = copy.deepcopy(recs)
        for r in changed[i:]:
            r['pass'] = not r.get('pass'); r['compile_ok'] = not r.get('compile_ok')
            r['compile_output'] = "x.v:1: error: 'future_secret' is not a valid l-value"
            r['reflection'] = {'failure_category': 'future', 'root_cause': 'future secret', 'recommended_change': 'future secret', 'observed_problem': 'future', 'confidence': 0.1}
            r['reflection_call'] = {'input_tokens': 10**6, 'output_tokens': 10**6}
        ccodes = codes[:i] + ['module future_secret; endmodule'] * (len(codes) - i)
        f = A.features(changed[:i], cap, ccodes[:i])
        assert f == row['features'], (row['task'], i)
        for a, m in predictors.items():
            assert m.predict(f) == row['probability'][a]
        # The extractor itself, run over the WHOLE changed trajectory, must give the same
        # current-state text inputs: later records cannot leak into state i.
        whole = A._run_records(changed)
        assert A.TIC.eight(whole[i - 1]) == {n: row['features'][n] for n in A.TEXT}, (row['task'], i)
        n += 1
    return n


def evaluate(runs, make_rule):
    reference = []; outcomes = []; losses = []
    for label, problems, lookup in runs:
        ref = [SE.replay_problem(p, SE.reference_rule()) for p in problems]
        out = [SE.replay_problem(p, make_rule(p.problem_id, lookup)) for p in problems]
        reference += ref; outcomes += out
        cmp = SE.compare(ref, out)
        losses += [{'reference': label, 'task': t,
                    'reference_solve_iteration': next(p.solve_iteration for p in problems if p.problem_id == t),
                    'stop_iteration': next(o.stop_iteration for o in out if o.problem_id == t)} for t in cmp['solves_lost']]
    rt = sum(o.tokens for o in reference); ot = sum(o.tokens for o in outcomes)
    solved = sum(o.solved for o in reference)
    by_task = {}
    for x in losses:
        by_task.setdefault(x['task'], []).append(x['reference'])
    return {'tokens': ot, 'tokens_saved': rt - ot, 'tokens_saved_percent': 100 * (rt - ot) / rt,
            'candidates': sum(o.stop_iteration for o in outcomes),
            'successful_problem_runs': sum(o.solved for o in outcomes),
            'lost_successful_problem_runs': len(losses),
            'retained_percent': 100 * (solved - len(losses)) / solved,
            'distinct_tasks_harmed': len(by_task),
            'harmed_tasks': {t: {'repeats_lost': len(v), 'references': v} for t, v in sorted(by_task.items())},
            'losses': losses}


def timing(problems_mem, predictors, passes=3):
    """Local CPU cost per failed decision, records/codes already in memory (warm)."""
    samples = {'text_extraction': [], 'history_inputs': [], **{'predict_' + a: [] for a in predictors}}
    for _ in range(passes):
        for recs, codes, cap in problems_mem:
            for i, r in enumerate(recs):
                if r.get('pass'):
                    continue
                t0 = time.perf_counter(); h = B.features(recs[:i + 1], cap, codes[:i + 1]); t1 = time.perf_counter()
                tx = A.text_inputs(recs[:i + 1]); t2 = time.perf_counter()
                f = {n: h[n] for n in A.HISTORY}; f.update(tx)
                samples['history_inputs'].append(1e3 * (t1 - t0)); samples['text_extraction'].append(1e3 * (t2 - t1))
                for a, m in predictors.items():
                    t3 = time.perf_counter(); m.predict(f); samples['predict_' + a].append(1e3 * (time.perf_counter() - t3))
    def q(v):
        v = sorted(v); return {'n': len(v), 'median_ms': statistics.median(v), 'p95_ms': v[int(0.95 * (len(v) - 1))], 'max_ms': v[-1]}
    return {k: q(v) for k, v in samples.items()}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', type=Path, default=OUT_DEFAULT); args = ap.parse_args()
    out = args.out.resolve()
    allowed = {r['problem_id'] for r in json.loads((ROOT / 'verilog_eval_demo/subset30.json').read_text())['problems']}
    run_dirs = [ROOT / 'results/ace/longrun' / r for r in FB.RUNS]
    audits = [FB.validate(p, allowed) for p in run_dirs]          # all preflight before output
    grid = tuple(json.loads(GRID_SOURCE.read_text())['thresholds'])
    assert grid == TT.THRESHOLDS, 'Recorded grid differs from threshold_tradeoff.THRESHOLDS'
    predictors = {a: A.TextPredictor(a) for a in ARMS}
    before = inventory(run_dirs)
    out.mkdir(parents=True, exist_ok=False)
    # Frozen plan written BEFORE any scoring or replay.
    save(out, 'plan.json', {
        'purpose': 'Development replay only; 4 repeats of the same 30 subset30 tasks, not 120 independent tasks.',
        'models': {a: {'path': str(m.path.relative_to(ROOT)), 'sha256': m.sha256, 'feature_names': list(m.names), 'contract': A.CONTRACT} for a, m in predictors.items()},
        'frozen_code': A.FROZEN, 'cutoff_grid': list(grid), 'cutoff_grid_source': str(GRID_SOURCE.relative_to(ROOT)),
        'rule': 'After each failed candidate (its reflection already generated and charged), stop if score < cutoff. A verifier pass is accepted before any score is consulted.',
        'baselines': {'full_budget': 'recorded reference (fixed-20 harness: pass, hard cap 20 or top action exhausted)',
                      'rule_based': 'saturation(5) = baseline-v1 harness stopping rule (no measurable improvement for 5 consecutive candidates)',
                      'context_rules': ['stop_on_duplicate', 'fixed_budget(5)']},
        'target_mismatch': 'Models predict later success defined as simulation AND formal equivalence on external combinational tasks; replay success is the default VerilogEval testbench (simulation only), and the development set includes sequential tasks.',
        'selection': 'No cutoff, model or feature selected from these results.',
        'references': audits})
    # ---------------------------------------------------------------- scoring
    preds = []; runs = []; mem = []; checks = {'future_change': 0, 'whole_vs_prefix': 0}
    missing = {'all': {}}
    for d in run_dirs:
        label = 'reference_%d' % (run_dirs.index(d) + 1)
        cap = json.loads((d / 'config.json').read_text())['hard_cap']
        problems = []; lookup = {a: {} for a in ARMS}
        for path in sorted(d.glob('*/trajectory.jsonl')):
            recs, codes, rows = score_problem(path, cap, predictors)
            checks['future_change'] += future_change_check(recs, codes, rows, cap, predictors)
            whole = A._run_records(recs)
            for row in rows:
                assert A.TIC.eight(whole[row['iteration'] - 1]) == {n: row['features'][n] for n in A.TEXT}
                checks['whole_vs_prefix'] += 1
                for n, v in row['features'].items():
                    if v is None:
                        missing['all'][n] = missing['all'].get(n, 0) + 1
                for a in ARMS:
                    lookup[a][path.parent.name, row['iteration']] = row['probability'][a]
                preds.append({'reference': label, **row})
            problems.append(SE.load_problem(path)); mem.append((recs, codes, cap))
        runs.append((label, problems, lookup))
    states = len(preds)
    # ---------------------------------------------------------------- replay
    def gbt_rule(arm, t):
        return lambda tid, lookup: SE.Rule('gbt_%s_%g' % (arm, t), lambda prefix, tid=tid, lk=lookup[arm], t=t: lk[tid, prefix[-1].iteration] < t)
    reference = evaluate(runs, lambda tid, lk: SE.reference_rule())
    assert reference['successful_problem_runs'] == REF_SOLVED and reference['tokens'] == REF_TOKENS
    rules = {'saturation(5)': evaluate(runs, lambda tid, lk: SE.saturation(5)),
             'stop_on_duplicate': evaluate(runs, lambda tid, lk: SE.stop_on_duplicate()),
             'fixed_budget(5)': evaluate(runs, lambda tid, lk: SE.fixed_budget(5))}
    gbt = {a: [] for a in ARMS}
    for a in ARMS:
        last = None
        for t in grid:
            d = {'arm': a, 'cutoff': t, **evaluate(runs, gbt_rule(a, t))}
            if t == 0:
                assert d['tokens'] == REF_TOKENS and d['successful_problem_runs'] == REF_SOLVED
            if last:
                assert d['tokens'] <= last['tokens'] and d['successful_problem_runs'] <= last['successful_problem_runs']
            gbt[a].append(d); last = d
    # Problems harmed by one model but not the other at the same cutoff.
    contrast = []
    for h, x in zip(gbt['history'], gbt['history_text']):
        lh = {(l['reference'], l['task']) for l in h['losses']}; lx = {(l['reference'], l['task']) for l in x['losses']}
        contrast.append({'cutoff': h['cutoff'], 'lost_only_history': sorted(map(list, lh - lx)), 'lost_only_history_text': sorted(map(list, lx - lh)), 'lost_by_both': sorted(map(list, lh & lx))})
    # ---------------------------------------------------------------- cost
    t0 = time.perf_counter(); [A.TextPredictor(a) for a in ARMS]; load_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    for d in run_dirs:
        for p in d.glob('*/trajectory.jsonl'): B.TR.iterations(p)
    read_s = time.perf_counter() - t0
    cost = timing(mem, predictors)
    llm = {'reflection_calls': [], 'reflection_tokens': [], 'generation_tokens': []}
    for recs, _, _ in mem:
        for r in recs:
            if r.get('pass'): continue
            rc = r.get('reflection_call') or {}
            if rc.get('wall_latency_s') is not None: llm['reflection_calls'].append(rc['wall_latency_s'])
            llm['reflection_tokens'].append((rc.get('input_tokens') or 0) + (rc.get('output_tokens') or 0))
            llm['generation_tokens'].append(sum((c.get('input_tokens') or 0) + (c.get('output_tokens') or 0) for c in r.get('generation_calls') or []))
    after = inventory(run_dirs)
    assert before == after, 'Development histories changed'
    save(out, 'predictions.json', preds)
    save(out, 'replay.json', {'reference': reference, 'rule_based': rules, 'gbt': gbt, 'per_cutoff_contrast': contrast})
    save(out, 'cost.json', {
        'local_cpu_per_failed_decision': cost,
        'scope': 'Container CPU (Linux aarch64, Python 3.13, same package versions as the Mac GBT environment), warm process; records and candidate code already in memory; recomputes from the whole prefix each decision (not incremental). history_inputs includes code-similarity (difflib) work; text_extraction is the frozen extractor plus the eight-input mapping; predict_* builds one row and runs predict_proba. Excludes process start-up, imports, disk reads, hashing, and all LLM calls. 3 passes over all failed states.',
        'model_load_s_both': load_s, 'trajectory_json_read_s_all_runs': read_s,
        'historical_llm_context': {'failed_states': len(llm['reflection_tokens']),
                                   'median_reflection_wall_latency_s': statistics.median(llm['reflection_calls']) if llm['reflection_calls'] else None,
                                   'median_reflection_tokens': statistics.median(llm['reflection_tokens']),
                                   'median_generation_tokens_per_candidate': statistics.median(llm['generation_tokens']),
                                   'note': 'Historical NSCC values recorded in the trajectories; different machine and time from the local CPU timings. No conversion of CPU time into tokens.'}})
    save(out, 'validation.json', {'failed_states_scored': states, 'models': len(ARMS), 'future_change_checks': checks['future_change'], 'whole_vs_prefix_text_checks': checks['whole_vs_prefix'],
                                  'missing_inputs_by_state': missing['all'], 'threshold_zero_reproduces_reference': True, 'monotone_in_cutoff': True,
                                  'reference_tokens': REF_TOKENS, 'reference_successful_problem_runs': REF_SOLVED, 'source_histories_unchanged': True,
                                  'files_hashed': len(before), 'cutoff_selected': False, 'retrained_or_tuned': False})
    save(out, 'input_inventory.json', before)
    print(json.dumps({'states': states, 'checks': checks, 'out': str(out)}, indent=2))


if __name__ == '__main__':
    main()
