"""Regression check (9 Dec implementation correction): pooled rebuild with C1 AND C2, the duplicate-group membership
checks, and negative cases proving the narrowed comparison still fails on real changes. No fitting. Writes regression_c1_c2.json."""
import copy, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import pooled as P
ROOTS = {'c1': P.R / 'results/ace/late_recovery_c1/late-recovery-c1-r1', 'c2': P.R / 'results/ace/late_recovery_c2/late-recovery-c2-r1'}
o, w, pooled, checks = P.build(ROOTS)
ev = P.late_evidence(w)
assert (ev['labelled'], ev['censored'], ev['positive'], ev['negative']) == (162 + 114, 13, 48 + 33, 114 + 81), ev
assert ev['positive_after_attempt_8'] == 24 + 5 and ev['late_positive_tasks'] == ['c906_plic_arb4', 'cvw_clmul', 'ot_hamming_enc22'], ev
assert ev['late_positive_by_run'] == {'seed_1/c906_plic_arb4': 5, 'seed_1/cvw_clmul': 10, 'seed_3/ot_hamming_enc22': 9, 'seed_4/ot_hamming_enc22': 5}, ev
assert checks['duplicate_groups']['wave_rows_with_renumbered_duplicate_ids'] == 20 and checks['duplicate_groups']['sub_batch_singletons_grouped_across_stages'] == 20, checks
c1only = P.build({'c1': ROOTS['c1']})[3]                                    # the C1-only path still passes
# negative cases: each must FAIL
manifest = P.read(P.MANIFEST); okeys = {P.key(r) for r in o}
wd = [d for st, r in ROOTS.items() for d in P.stage_seed_dirs(st, r)]
wave_only = P.SD.build(wd, manifest)['rows']
subs = {sub: P.read(pathlib.Path(ROOTS[st]) / sub / 'report/adapter_dataset.json')['rows'] for st in ROOTS for sub in P.STAGES[st]}
neg = {}
def expect_fail(name, fn):
    try: fn(); neg[name] = 'NOT CAUGHT'
    except AssertionError as e: neg[name] = 'caught: ' + str(e)[:90]
pr = copy.deepcopy(pooled['rows']); orow = next(r for r in pr if P.key(r) in okeys and r['diagnostics']['duplicate_group'])
wrow = next(r for r in pr if P.key(r) not in okeys and r['task_id'] == orow['task_id'])
wrow['diagnostics']['duplicate_group'] = orow['diagnostics']['duplicate_group']
expect_fail('group mixing original and Wave C rows', lambda: P.check_dup_groups(pr, okeys, wave_only, subs))
pr = copy.deepcopy(pooled['rows']); a, b = [r for r in pr if P.key(r) not in okeys and r['diagnostics']['duplicate_group'] is None][:2]
a['diagnostics']['duplicate_group'] = b['diagnostics']['duplicate_group'] = 'dup-999'
expect_fail('changed Wave C group membership', lambda: P.check_dup_groups(pr, okeys, wave_only, subs))
s2 = copy.deepcopy(subs); s2['late_recovery_c1_s1'][0]['features']['candidate_lines'] = -1
expect_fail('changed feature in a saved adapter row', lambda: P.strip_wd(s2['late_recovery_c1_s1']) == P.strip_wd(subs['late_recovery_c1_s1']) or (_ for _ in ()).throw(AssertionError('feature change detected')))
s3 = copy.deepcopy(subs); s3['late_recovery_c1_s1'][0]['label'] = 1 - (s3['late_recovery_c1_s1'][0]['label'] or 0)
expect_fail('changed label in a saved adapter row', lambda: P.strip_wd(s3['late_recovery_c1_s1']) == P.strip_wd(subs['late_recovery_c1_s1']) or (_ for _ in ()).throw(AssertionError('label change detected')))
po = copy.deepcopy(o); g = next(r for r in po if r['diagnostics']['duplicate_group']); g['diagnostics']['duplicate_group'] = 'dup-xyz'
expect_fail('changed duplicate ID on an original row', lambda: (P.strip_w(po) == P.strip_w(P.read(P.ORIG_POOL)['rows'])) or (_ for _ in ()).throw(AssertionError('original ID change detected')))
assert all(v.startswith('caught') for v in neg.values()), neg
rep = {'stage_roots': {k: str(v.relative_to(P.R)) for k, v in ROOTS.items()}, 'checks': checks, 'c1_only_checks': c1only,
       'wave_c': ev, 'negative_cases': neg, 'fitting': False}
(pathlib.Path(__file__).resolve().parent / 'regression_c1_c2.json').write_text(json.dumps(rep, indent=2) + '\n')
print(json.dumps({'duplicate_groups': checks['duplicate_groups'], 'adapter': {k: v for k, v in checks.items() if 'adapter' in k},
                  'late': {k: ev[k] for k in ('positive_after_attempt_8', 'late_positive_by_run', 'late_positive_tasks', 'late_positive_families')}, 'negative_cases': neg}, indent=1))
