"""Pooled dataset for the Wave C refit: the original 545-row pool (B1-B7 seed 0 + late-recovery A/B) plus Wave C runs,
rebuilt from saved trajectories with the UNCHANGED builder (stopping_dataset.build) and manifest. Pure Python, no fitting.
Weights and censoring are the existing rules (late_recovery_refit/experiment.py variant_weights; builder labels)."""
import hashlib, json, pathlib, sys
from collections import Counter, defaultdict
R = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'verilog_eval_demo'))
import stopping_dataset as SD
read = lambda p: json.loads(pathlib.Path(p).read_text())
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
ROOTS = [R/'results/ace'/f'collection_b{i}'/(f'collection-b{i}-r2' if i == 6 else f'collection-b{i}-r1')/'seed_0' for i in range(1, 8)] + \
        [R/'results/ace/late_recovery_a/late-recovery-a-r1/seed_1', R/'results/ace/late_recovery_b/late-recovery-b-r1/seed_2']
MANIFEST = R / 'results/gbt/checker-information-b1-b7-2026-11-02-r2/manifest.json'
GROUPING = R / 'results/gbt/checker-information-b1-b7-2026-11-02-r2/grouping.json'
ORIG_POOL = R / 'work/late_recovery_b_review/pooled_dataset_unfitted.json'
ORIG_PRED = R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1/predictions.json'
H = ("candidate_index", "remaining_budget", "current_rung", "highest_rung_so_far", "distinct_actions_so_far",
     "no_improvement_streak", "compile_failures_so_far", "last_compiled", "duplicate_generations_so_far",
     "truncated_generations_so_far", "cumulative_tokens", "last_step_tokens", "last_edit_fraction", "min_novelty", "candidate_lines")
STAGES = {'c1': {'late_recovery_c1_s1': 1, 'late_recovery_c1_s3': 3}, 'c2': {'late_recovery_c2_s2': 2, 'late_recovery_c2_s4': 4}}
LATE_FROM = 9                       # a decision "after attempt 8" has state_index >= 9


def stage_seed_dirs(stage, root):
    return [pathlib.Path(root) / sub / f'seed_{s}' for sub, s in STAGES[stage].items()]


def key(r): return (r['run_id'], r['state_index'])


def strip_w(rows):
    """Rows without the builder's per-task base weight, which depends on the pooled row set by design
    (1/labelled states of the task across ALL seeds); all weights used here are recomputed by variant_weights."""
    return [{k: v for k, v in r.items() if k != 'weight'} for r in json.loads(json.dumps(rows))]


def strip_wd(rows):
    """strip_w and also blank diagnostics.duplicate_group. The builder numbers duplicate groups 'dup-NNN' in order of
    first appearance over the WHOLE row set of a build, so the ID strings depend on the build's scope. Membership is
    checked separately and strictly (dup_partition / check_dup_groups). Nothing in the refit reads this field."""
    out = strip_w(rows)
    for r in out: r['diagnostics'] = {**r['diagnostics'], 'duplicate_group': None}
    return out


def dup_partition(rows, keys=None):
    """Group membership induced by diagnostics.duplicate_group (ungrouped rows are singletons), as a sorted list."""
    g = defaultdict(set)
    for r in rows:
        k = key(r)
        if keys is None or k in keys:
            g[r['diagnostics']['duplicate_group'] or ('solo',) + k].add(k)
    return sorted(sorted(v) for v in g.values())


def check_dup_groups(pooled_rows, okeys, wave_only_rows, sub_rows):
    """Strict membership checks for the builder's duplicate groups (implementation correction of 9 Dec, see plan.json):
    original rows keep their exact IDs; no group mixes original and Wave C rows; Wave C membership in the pooled build
    equals the Wave C-only build; within each sub-batch, membership equals that sub-batch's own build, and any row that
    is ungrouped in its sub-batch but grouped when pooled is linked only to rows of the SAME task in OTHER Wave C
    sub-batches (identical states across seeds). Returns counts."""
    pk = {key(r): r for r in pooled_rows}
    wkeys = set(pk) - okeys
    members = defaultdict(set)
    for r in pooled_rows:
        if r['diagnostics']['duplicate_group']: members[r['diagnostics']['duplicate_group']].add(key(r))
    mixed = [g for g, m in members.items() if m & okeys and m & wkeys]
    assert not mixed, f'duplicate groups mix original and Wave C rows: {mixed}'
    assert dup_partition(pooled_rows, wkeys) == dup_partition(wave_only_rows), 'Wave C duplicate-group membership differs when pooled'
    cross = 0; renamed = sum(pk[k]['diagnostics']['duplicate_group'] != r['diagnostics']['duplicate_group'] for k, r in ((key(r), r) for r in wave_only_rows))
    for sub, rows in sub_rows.items():
        sk = {key(r) for r in rows}
        assert dup_partition(rows) == dup_partition(pooled_rows, sk), f'{sub}: duplicate-group membership differs within the sub-batch'
        for r in rows:
            if r['diagnostics']['duplicate_group'] is None and pk[key(r)]['diagnostics']['duplicate_group'] is not None:
                others = members[pk[key(r)]['diagnostics']['duplicate_group']] - {key(r)}
                assert others and all(o in wkeys and o not in sk and pk[o]['task_id'] == r['task_id'] for o in others), f'{sub}: {key(r)} grouped with unexpected rows {others}'
                cross += 1
    return {'wave_rows_with_renumbered_duplicate_ids': renamed, 'sub_batch_singletons_grouped_across_stages': cross,
            'groups_mixing_original_and_wave_rows': 0, 'wave_membership_identical_pooled_vs_wave_only': True}


def variant_weights(rows, names=H):
    """Existing rule: base 1/(labelled states of the task across ALL seeds in this row set); rows of one task with identical
    values in `names` share one row's weight; each task then totals 1."""
    n = Counter(r['task_id'] for r in rows)
    groups = defaultdict(list)
    for r in rows:
        groups[(r['project_id'], r['task_id'], json.dumps([r['features'][x] for x in names]))].append(r)
    w = {}
    for mem in groups.values():
        for r in mem: w[key(r)] = (1 / n[r['task_id']]) / len(mem)
    tot = Counter()
    for r in rows: tot[r['task_id']] += w[key(r)]
    return {key(r): w[key(r)] / tot[r['task_id']] for r in rows}


def build(stage_roots):
    """stage_roots: {'c1': path, 'c2': path?}. Returns (original_rows, wave_rows, pooled_data, checks)."""
    manifest = read(MANIFEST); groups = read(GROUPING)['project_to_test_group']
    orig = read(ORIG_POOL)
    wave_dirs = [d for st, root in stage_roots.items() for d in stage_seed_dirs(st, root)]
    pooled = SD.build(ROOTS + wave_dirs, manifest)
    wave_only = SD.build(wave_dirs, manifest)
    ochk = SD.build(ROOTS, manifest)
    checks = {'original_rebuilds_exactly': json.loads(json.dumps(ochk)) == orig}
    assert checks['original_rebuilds_exactly'], 'original pooled dataset does not rebuild'
    okeys = {key(r) for r in orig['rows']}
    o_rows = [r for r in pooled['rows'] if key(r) in okeys]
    w_rows = [r for r in pooled['rows'] if key(r) not in okeys]
    assert strip_w(o_rows) == strip_w(orig['rows']), 'original rows changed when pooled'      # original rows: IDs too
    assert strip_wd(w_rows) == strip_wd(wave_only['rows']), 'wave rows differ when pooled'
    om = {key(r): r for r in orig['rows']}
    checks['original_rows_identical_except_builder_weight'] = len(o_rows)
    checks['original_rows_whose_builder_weight_changes'] = sum(r['weight'] != om[key(r)]['weight'] for r in o_rows)
    # each sub-batch's saved adapter output must equal the rebuilt rows (duplicate-group IDs: membership checked below)
    sub_rows = {}
    for st, root in stage_roots.items():
        for sub, s in STAGES[st].items():
            saved = read(pathlib.Path(root) / sub / 'report/adapter_dataset.json')['rows']
            mine = [r for r in w_rows if r['run_id'].startswith(f'seed_{s}/') and any(r['task_id'] == x['task_id'] for x in saved)]
            assert [key(r) for r in mine] == [key(r) for r in saved], f'{sub}: rebuilt row keys or order differ from saved adapter output'
            assert strip_wd(mine) == strip_wd(saved), f'{sub}: rebuilt rows differ from saved adapter output'
            sub_rows[sub] = saved
            checks[f'{sub}_adapter_reproduced'] = len(saved)
    checks['duplicate_groups'] = check_dup_groups(pooled['rows'], okeys, wave_only['rows'], sub_rows)
    assert len({key(r) for r in pooled['rows']}) == len(pooled['rows']), 'duplicate (run, state) keys'
    for r in pooled['rows']: r['group'] = groups[r['project_id']]
    task_groups = defaultdict(set)
    for r in pooled['rows']: task_groups[r['task_id']].add(r['group'])
    assert all(len(g) == 1 for g in task_groups.values()), 'a task spans two folds'
    assert not ({r['task_id'] for r in w_rows} - {r['task_id'] for r in o_rows}), 'wave C adds a task not in the original pool'
    checks['every_seed_of_a_task_in_one_fold'] = True
    # saved original scoring weights must equal the existing rule on the original labelled rows
    saved_w = {(p['run_id'], p['state_index']): p['weight'] for p in read(ORIG_PRED) if p['scope'] == 'all_decisions' and p['variant'] == 'history'}
    ol = [r for r in o_rows if r['label'] is not None]
    rw = variant_weights(ol)
    assert set(saved_w) == set(rw) and max(abs(saved_w[k] - rw[k]) for k in rw) < 1e-12
    checks['original_weights_reproduced'] = len(rw)
    return o_rows, w_rows, pooled, checks


def late_evidence(rows):
    """Late positives (label 1 at state_index >= 9) at run, task and family level, with denominators."""
    lab = [r for r in rows if r['label'] is not None]
    late = [r for r in lab if r['state_index'] >= LATE_FROM]
    pos = [r for r in late if r['label'] == 1]
    by_run = Counter(r['run_id'] for r in pos)
    return {'labelled': len(lab), 'censored': sum(r['label'] is None for r in rows), 'positive': sum(r['label'] == 1 for r in lab),
            'negative': sum(r['label'] == 0 for r in lab), 'labelled_after_attempt_8': len(late), 'positive_after_attempt_8': len(pos),
            'late_positive_by_run': dict(sorted(by_run.items())),
            'late_positive_runs': len(by_run), 'late_positive_tasks': sorted({r['task_id'] for r in pos}),
            'late_positive_families': sorted({r['group'] for r in pos}),
            'runs_with_states_after_attempt_8': len({r['run_id'] for r in late}),
            'censored_runs': sorted({r['run_id'] for r in rows if r['label'] is None})}


def mechanics_split():
    """CODE CHECK ONLY: no Wave C data. Treat the already-known late-recovery stage-B runs (seed_2/...) as a stand-in
    'wave' so every fitting, scoring, replay and decision path can run before C2 is audited. Numbers are meaningless."""
    groups = read(GROUPING)['project_to_test_group']
    rows = json.loads(json.dumps(read(ORIG_POOL)['rows']))
    for r in rows: r['group'] = groups[r['project_id']]
    w = [r for r in rows if r['run_id'].startswith('seed_2/')]
    o = [r for r in rows if not r['run_id'].startswith('seed_2/')]
    return o, w, {'mechanics_only': True, 'stand_in_wave_rows': len(w)}
