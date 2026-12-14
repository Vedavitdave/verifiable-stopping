"""Independent audit of wave-C stage C2 (late-recovery-c2-r1) and the combined C1+C2 wave count. Adapted from
work/late_recovery_c1_review/verify.py. Read-only on results; writes this folder only. Uses the reviewed C2 launch code
(URECA/vs-launch-late-recovery-c2 at c6678f8) for parsers. No model call, no fitting."""
import hashlib, json, pathlib, subprocess, sys
R = pathlib.Path(__file__).resolve().parents[2]
L = R.parent / 'vs-launch-late-recovery-c2'
sys.path.insert(0, str(L / 'verilog_eval_demo'))
import pilot_batch as PB, late_recovery_c as LRC
from ace import trajectory as TR
from ace.seeds import derive_seed
from run_escalation_loop import candidate_hash, candidate_hash_norm
OUT = pathlib.Path(__file__).resolve().parent
STAGE = R / 'results/ace/late_recovery_c2/late-recovery-c2-r1'
LOGS = R / 'results/ace/late_recovery_c2/_logs/late-recovery-c2-r1'
C1 = R / 'results/ace/late_recovery_c1/late-recovery-c1-r1'
COMMIT = 'c6678f8ae8465851364a312c7220dc5ca8101b8b'
DIGEST = 'dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
read = lambda p: json.loads(pathlib.Path(p).read_text())
def inv(dirs): return {str(p.relative_to(R)): sha(p) for d in dirs for p in sorted(d.rglob('*')) if p.is_file()}


def first_success(recs):                     # independent of late_recovery_c: Icarus pass AND gate accept, same candidate
    return next((r['iteration'] for r in recs if r.get('pass') and r['formal_gate'].get('decision') == 'accept'), None)


def main():
    issues = []; seed_checks = cand_checks = 0; trunc = []; runs = {}
    watched = [STAGE, LOGS, C1, R / 'results/ace/late_recovery_c1/_logs']
    before = inv(watched)
    # pins: the reviewed commit carries exactly the prepared launch files
    for line in (L / 'LAUNCH_SHA256SUMS').read_text().splitlines():
        h, f = line.split(maxsplit=1)
        if f.startswith('external_sources/'):
            continue
        got = hashlib.sha256(subprocess.run(['git', '-C', str(L), 'show', f'{COMMIT}:{f}'], capture_output=True, check=True).stdout).hexdigest()
        if got != h: issues.append(f'committed {f} differs from the reviewed launch file')
    sched = LRC.load_schedule(L / 'verilog_eval_demo/task_specs/late_recovery_c_schedule.json')
    # seed schedule: each C2 (task, seed) once; never a prior or C1 seed; recorded seeds elsewhere exclude C2's
    sc = LRC.check_schedule(sched, found=LRC.recorded_seeds(R / 'results/ace', tasks=set(sched['tasks']), include_wave_c=False) |
                            {t: sorted(set(s)) for t, s in {}.items()}, stage='c2')
    found = {}
    for p in (R / 'results/ace').rglob('trajectory.jsonl'):
        rel = str(p.relative_to(R))
        if '/preflight/' in rel or rel.startswith('results/ace/late_recovery_c2/') or p.parent.name not in sched['tasks']: continue
        for line in p.read_text().splitlines():
            r = json.loads(line) if line.strip() else {}
            if r.get('record_type') == 'iteration': found.setdefault(p.parent.name, set()).add(r['base_seed']); break
    for t, v in sched['tasks'].items():
        if v['c2_seed'] in found.get(t, set()): issues.append(f'{t}: C2 seed {v["c2_seed"]} recorded before C2')
        if found.get(t, set()) != set(v['prior_seeds']) | {v['c1_seed']}: issues.append(f'{t}: recorded seeds {sorted(found.get(t, []))} != prior+C1')
    pairs = LRC.stage_pairs(sched, 'c2')
    if len({(t, s) for _, t, s in pairs}) != 10: issues.append('C2 pairs not 10 unique')
    for sub, task, seed in pairs:
        PB.use(sub); lock = PB.load_lock(L / f'verilog_eval_demo/task_specs/{sub}.lock.json')
        c1sub = sub.replace('c2_s2', 'c1_s1').replace('c2_s4', 'c1_s3')
        assert lock['tasks'] == read(L / f'verilog_eval_demo/task_specs/{c1sub}.lock.json')['tasks'], 'C2 lock differs from C1'
        pre = read(STAGE / sub / 'preflight.json'); c = pre['checks']
        assert pre['passed'] and pre['expected_commit'] == COMMIT == c['git']['head'] and not c['git']['tracked_changes']
        assert pre['expected_model_digest'] == DIGEST == c['ollama']['model_digest'] and c['ollama']['ollama'] == '0.33.1'
        assert c['lock']['sha256'] == sha(L / f'verilog_eval_demo/task_specs/{sub}.lock.json') and c['lock']['bundle_sha256'] == lock['bundle']['sha256']
        assert c['tools']['python'].startswith('3.11.') and 'Icarus Verilog version 13.0' in c['tools']['iverilog'] and c['tools']['yosys'].startswith('Yosys 0.69')
        assert all(v['all_checks_passed'] for v in c['package_validation'].values()) and pre['policy'] == PB.BATCHES['collection_b7'].policy
        cfg = read(STAGE / sub / f'seed_{seed}' / 'config.json')
        assert cfg['seed'] == seed and cfg['temperature'] == 0.0 and cfg['model'] == PB.MODEL and cfg['problems'] == list(PB.CFG.tasks)
        assert cfg['hard_cap'] == 20 and cfg['termination'] == {'policy': 'fixed', 'n': 20} and cfg['success_gate']['contract'] == 'formal_gate/v4'
        traj = STAGE / sub / f'seed_{seed}' / task / 'trajectory.jsonl'
        rs = TR.iterations(traj); term = TR.terminal(traj)
        assert [r['iteration'] for r in rs] == list(range(1, len(rs) + 1))
        prior = sched['tasks'][task]['prior_seeds'] + [sched['tasks'][task]['c1_seed']]
        attempts_all = [(r['iteration'], a) for r in rs for a in r['generation_attempts']]
        attempts_all += [('failed_generation', a) for a in (term.get('failed_generation') or {}).get('generation_attempts', [])]
        for r in rs:
            assert r['base_seed'] == r['seed'] == seed and r['seed_scheme_version'] == 2 and r['formal_gate']['contract'] == 'formal_gate/v4'
            code = (traj.parent.parent / r['candidate_path']).read_text()
            assert candidate_hash(code) == r['candidate_hash'] and candidate_hash_norm(code) == r['candidate_hash_norm']; cand_checks += 1
            if r.get('reflection_seed_provenance'): attempts_all.append((r['iteration'], {'seed_provenance': [r['reflection_seed_provenance']], 'calls': []}))
            rc = r.get('reflection_call') or {}
            if rc.get('done_reason') == 'length': trunc.append({'task': task, 'seed': seed, 'attempt': r['iteration'], 'call_type': 'reflect'})
        for it, a in attempts_all:
            assert a['seed_provenance']
            for p in a['seed_provenance']:
                assert p['base_seed'] == seed and p['seed_scheme_version'] == 2 and p['problem_id'] == task
                args = dict(base_seed=seed, problem_id=task, stream=p['stream'], invocation_index=p['action_invocation_index'], retry_index=p['retry_index'], role=p['role'])
                assert p['derived_seed'] == derive_seed(**args), (task, it, p)
                for s0 in prior:
                    if p['derived_seed'] == derive_seed(**{**args, 'base_seed': s0}): issues.append(f'{task} {it}: derived seed equals that of seed {s0}')
                seed_checks += 1
            for call in a.get('calls') or []:
                if call.get('done_reason') == 'length':
                    trunc.append({'task': task, 'seed': seed, 'attempt': it, 'action': a.get('action'), 'call_type': call.get('call_type'), 'output_tokens': call.get('output_tokens')})
        ident = term['task_identity']; t = lock['tasks'][task]
        assert ident['dataset'] == f"external:{t['source']}/{t['project_id']}/{task}" and ident['manifest_sha256'] == t['manifest_sha256']
        fvs = first_success(rs); reason = term['termination_reason']
        if term['solved']:
            assert reason == 'verifier_pass' and fvs == len(rs) and rs[-1]['formal_gate']['formal']['result'] == 'EQUIVALENT'
        elif reason.startswith('hard_safety_cap'):
            assert len(rs) == 20 and fvs is None
        elif term.get('action_exhausted'):
            assert reason == 'top_action_exhausted_repeat' and fvs is None and len(rs) < 20 and term['failed_generation']['reason'] == reason
        else:
            assert reason == 'success_gate_unresolved' and fvs is None and rs[-1]['formal_gate']['decision'] == 'halt_unresolved'
        assert term['formal_gate']['contract'] == 'formal_gate/v4' and term['formal_gate']['checker'] == 'formal_equivalence/v3'
        runs[f'c2/{task}'] = {'task': task, 'family': sched['tasks'][task]['family'], 'seed': seed, 'termination_reason': reason, 'attempts': len(rs),
                              'first_verified_success': fvs, 'success_action': rs[-1]['coordinator_action'] if term['solved'] else None,
                              'success_temperature': rs[-1].get('generation_temperature') if term['solved'] else None}
    # adapter rebuild per sub-batch
    adapter = {}
    for sub in ('late_recovery_c2_s2', 'late_recovery_c2_s4'):
        PB.use(sub); lock = PB.load_lock(L / f'verilog_eval_demo/task_specs/{sub}.lock.json'); rep = read(STAGE / sub / 'report/report.json'); s = PB.CFG.seeds[0]
        outs = {f'seed_{s}/{t}': PB.run_outcome(STAGE / sub / f'seed_{s}' / t / 'trajectory.jsonl') for t in PB.CFG.tasks}
        assert outs == rep['runs'], sub
        audit, data = PB.validate_adapter([STAGE / sub / f'seed_{s}'], lock, outs)
        assert audit == rep['adapter'] and audit['ok'], sub
        assert data['rows'] == read(STAGE / sub / 'report/adapter_dataset.json')['rows'], sub
        adapter[sub] = data
    rows = [r for d in adapter.values() for r in d['rows']]; lab = [r for r in rows if r['label'] is not None]
    exhausted = [r for r in rows if r['task_id'] == 'ot_hamming_dec22']
    # stage report and wave report reproduce
    rep2 = LRC.stage_report(STAGE, stage='c2', sched=sched); saved = read(STAGE / 'c2_report/report.json')
    for k in ('runs', 'totals', 'reached_attempt_9', 'late_successes', 'early_successes', 'late_success_count_denominator_runs_reaching_9'):
        assert rep2[k] == saved[k], k
    wave = LRC.wave_report(C1, STAGE, sched=sched); wsaved = read(STAGE / 'wave_report/wave_report.json')
    for k in ('runs', 'runs_reaching_attempt_9', 'late_success_runs', 'late_success_tasks', 'late_success_families', 'decision', 'by_task', 'censored_runs'):
        if wave[k] != wsaved[k]: issues.append(f'wave_report field {k} does not reproduce')
    # independent recount over C1 + C2 trajectories (own success rule, no late_recovery_c logic)
    allruns = []
    for stage_root in (C1, STAGE):
        for p in sorted(stage_root.glob('*/seed_*/*/trajectory.jsonl')):
            rs = TR.iterations(p); f = first_success(rs)
            allruns.append({'task': p.parent.name, 'seed': rs[0]['base_seed'], 'family': sched['tasks'][p.parent.name]['family'],
                            'reached_9': len(rs) >= 9, 'late': f is not None and 9 <= f <= 20, 'first': f})
    reached = [r for r in allruns if r['reached_9']]; late = [r for r in allruns if r['late']]
    recount = {'runs': len(allruns), 'runs_reaching_attempt_9': len(reached), 'late_successes': len(late),
               'late_tasks': sorted({r['task'] for r in late}), 'late_families': sorted({r['family'] for r in late}),
               'late_runs': sorted(f"{r['task']}/seed_{r['seed']}@{r['first']}" for r in late)}
    expected = (20, 16, 5, 4, 4)
    if (recount['runs'], recount['runs_reaching_attempt_9'], recount['late_successes'], len(recount['late_tasks']), len(recount['late_families'])) != expected:
        issues.append(f'combined count {recount} != expected 5 late in 16 reaching 9, 4 tasks, 4 families')
    # prior results: NSCC inventory, C1 files vs the C1 audit, and nothing changed during this audit
    c2rep = read(STAGE / 'c2_report/report.json')['prior_results']
    if not c2rep['unchanged']: issues.append('NSCC prior-results inventory changed')
    c1inv = read(R / 'work/late_recovery_c1_review/input_inventory.json')
    c1changed = sorted(k for k, h in c1inv.items() if not (R / k).is_file() or sha(R / k) != h)
    c1_new = [k for k in before if k.startswith('results/ace/late_recovery_c1/') and k not in c1inv]
    if c1changed: issues.append(f'C1 files changed since the C1 audit: {c1changed[:5]}')
    after = inv(watched)
    if after != before: issues.append('files changed during this audit')
    late_pos = [r for r in lab if r['label'] == 1 and r['state_index'] >= 9]
    summary = {'verified': not issues, 'issues': issues, 'commit': COMMIT, 'model_digest': DIGEST, 'runs': len(runs),
               'schedule_check': {'stage_checked': sc['stage_checked'], 'c2_pairs': len(pairs)},
               'candidate_files_hash_checked': cand_checks, 'derived_seed_checks': seed_checks,
               'truncated_calls': trunc, 'truncated_call_count': len(trunc),
               'adapter': {'states': len(rows), 'labelled': len(lab), 'positive': sum(r['label'] == 1 for r in lab), 'negative': sum(r['label'] == 0 for r in lab),
                           'censored': len(rows) - len(lab), 'censored_runs': sorted({r['run_id'] for r in rows if r['label'] is None}),
                           'positive_states_at_attempt_9_or_later': len(late_pos),
                           'late_positive_by_run': {k: sum(1 for r in late_pos if r['run_id'] == k) for k in sorted({r['run_id'] for r in late_pos})},
                           'action_exhausted_run_labels': sorted({str(r['label']) for r in exhausted})},
               'runs_detail': runs, 'c2_report_reproduced': True, 'wave_report_fields_checked': True,
               'combined_independent_recount': recount,
               'prior_results': {'nscc_inventory_unchanged': c2rep['unchanged'], 'nscc_files_before': c2rep['files_before'],
                                 'c1_files_vs_c1_audit_changed': c1changed, 'c1_files_added_after_c1_audit': c1_new,
                                 'files_unchanged_during_this_audit': len(before)},
               'models_retrained': False}
    (OUT / 'audit.json').write_text(json.dumps(summary, indent=2) + '\n')
    (OUT / 'adapter_rebuilt.json').write_text(json.dumps(adapter, indent=1) + '\n')
    (OUT / 'input_inventory.json').write_text(json.dumps(before, indent=1) + '\n')
    print(json.dumps({k: summary[k] for k in ('verified', 'issues', 'candidate_files_hash_checked', 'derived_seed_checks', 'truncated_call_count', 'adapter', 'combined_independent_recount', 'prior_results')}, indent=1))
    for t in trunc: print(t)
    for k, v in runs.items(): print(k, v)


if __name__ == '__main__': main()
