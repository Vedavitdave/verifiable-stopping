"""Independent audit of wave-C stage C1 (late-recovery-c1-r1). Read-only on results; writes this folder only.
Uses the launch code at 2cfc364 (URECA/vs-launch-late-recovery-c1) for parsers; no model call, no fitting."""
import hashlib, json, pathlib, sys
R = pathlib.Path(__file__).resolve().parents[2]
L = R.parent / 'vs-launch-late-recovery-c1'
sys.path.insert(0, str(L / 'verilog_eval_demo'))
import pilot_batch as PB, late_recovery_c as LRC, stopping_dataset as SD
from ace import trajectory as TR
from ace.seeds import derive_seed
from run_escalation_loop import candidate_hash, candidate_hash_norm
OUT = pathlib.Path(__file__).resolve().parent
STAGE = R / 'results/ace/late_recovery_c1/late-recovery-c1-r1'
LOGS = R / 'results/ace/late_recovery_c1/_logs/late-recovery-c1-r1'
COMMIT = '2cfc364663880d835d832057442e280c18c16531'
DIGEST = 'dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364'
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
read = lambda p: json.loads(pathlib.Path(p).read_text())
def inv(): return {str(p.relative_to(R)): sha(p) for d in (STAGE, LOGS) for p in sorted(d.rglob('*')) if p.is_file()}

def main():
    before = inv(); issues = []; seed_checks = 0; cand_checks = 0; trunc = []; runs = {}
    sched = LRC.load_schedule(L / 'verilog_eval_demo/task_specs/late_recovery_c_schedule.json')
    for sub, task, seed in LRC.stage_pairs(sched, 'c1'):
        PB.use(sub); lock = PB.load_lock(L / f'verilog_eval_demo/task_specs/{sub}.lock.json')
        pre = read(STAGE / sub / 'preflight.json'); c = pre['checks']
        assert pre['passed'] and pre['expected_commit'] == COMMIT == c['git']['head'] and not c['git']['tracked_changes']
        assert pre['expected_model_digest'] == DIGEST == c['ollama']['model_digest'] and c['ollama']['ollama'] == '0.33.1'
        assert c['lock']['sha256'] == sha(L / f'verilog_eval_demo/task_specs/{sub}.lock.json')
        assert c['tools']['python'].startswith('3.11.') and 'Icarus Verilog version 13.0' in c['tools']['iverilog'] and c['tools']['yosys'].startswith('Yosys 0.69')
        assert all(v['all_checks_passed'] for v in c['package_validation'].values()) and pre['policy'] == PB.BATCHES['collection_b7'].policy
        cfg = read(STAGE / sub / f'seed_{seed}' / 'config.json')
        assert cfg['seed'] == seed and cfg['temperature'] == 0.0 and cfg['model'] == PB.MODEL and cfg['problems'] == list(PB.CFG.tasks)
        assert cfg['hard_cap'] == 20 and cfg['termination'] == {'policy': 'fixed', 'n': 20} and cfg['success_gate']['contract'] == 'formal_gate/v4'
        traj = STAGE / sub / f'seed_{seed}' / task / 'trajectory.jsonl'
        rs = TR.iterations(traj); term = TR.terminal(traj)
        assert [r['iteration'] for r in rs] == list(range(1, len(rs) + 1))
        for r in rs:
            assert r['base_seed'] == r['seed'] == seed and r['seed_scheme_version'] == 2 and r['formal_gate']['contract'] == 'formal_gate/v4'
            code = (traj.parent.parent / r['candidate_path']).read_text()
            assert candidate_hash(code) == r['candidate_hash'] and candidate_hash_norm(code) == r['candidate_hash_norm']; cand_checks += 1
            provs = [p for a in r['generation_attempts'] for p in a['seed_provenance']] + ([r['reflection_seed_provenance']] if r.get('reflection_seed_provenance') else [])
            assert provs
            for p in provs:
                assert p['base_seed'] == seed and p['seed_scheme_version'] == 2 and p['problem_id'] == task
                args = dict(base_seed=seed, problem_id=task, stream=p['stream'], invocation_index=p['action_invocation_index'], retry_index=p['retry_index'], role=p['role'])
                assert p['derived_seed'] == derive_seed(**args), (task, r['iteration'], p)
                for s0 in sched['tasks'][task]['prior_seeds']:
                    if p['derived_seed'] == derive_seed(**{**args, 'base_seed': s0}): issues.append(f'{task} it{r["iteration"]}: derived seed equals prior seed {s0}')
                seed_checks += 1
            for a in r['generation_attempts']:
                for call in a.get('calls') or []:
                    if call.get('done_reason') == 'length':
                        trunc.append({'task': task, 'seed': seed, 'attempt': r['iteration'], 'action': a['action'], 'call_type': call.get('call_type'),
                                      'output_tokens': call.get('output_tokens'), 'compile_ok': r['compile_ok'], 'gate_decision': r['formal_gate']['decision']})
            rc = r.get('reflection_call') or {}
            if rc.get('done_reason') == 'length':
                trunc.append({'task': task, 'seed': seed, 'attempt': r['iteration'], 'action': 'reflect', 'call_type': 'reflect', 'output_tokens': rc.get('output_tokens')})
        # terminal record and the success rule
        ident = term['task_identity']; t = lock['tasks'][task]
        assert ident['dataset'] == f"external:{t['source']}/{t['project_id']}/{task}" and ident['manifest_sha256'] == t['manifest_sha256']
        fvs = LRC.first_verified_success(rs); reason = term['termination_reason']
        if term['solved']:
            assert reason == 'verifier_pass' and fvs == len(rs) and rs[-1]['formal_gate']['decision'] == 'accept' and rs[-1]['formal_gate']['formal']['result'] == 'EQUIVALENT'
            assert not any(r['formal_gate']['decision'] == 'accept' for r in rs[:-1])
        elif reason.startswith('hard_safety_cap'):
            assert len(rs) == 20 and fvs is None
        else:
            assert reason == 'success_gate_unresolved' and fvs is None and rs[-1]['formal_gate']['decision'] == 'halt_unresolved'
        assert term['formal_gate']['contract'] == 'formal_gate/v4' and term['formal_gate']['checker'] == 'formal_equivalence/v3'
        runs[f'{sub}/seed_{seed}/{task}'] = {'task': task, 'seed': seed, 'termination_reason': reason, 'attempts': len(rs), 'first_verified_success': fvs,
            'success_action': rs[-1]['coordinator_action'] if term['solved'] else None, 'success_temperature': rs[-1].get('generation_temperature') if term['solved'] else None,
            'success_rung': rs[-1].get('current_rung') if term['solved'] else None,
            'compile_failures': sum(not r['compile_ok'] for r in rs), 'formal_rejects': sum(r['formal_gate']['decision'] == 'formal_reject' for r in rs),
            'language_rejects': sum(r['formal_gate']['decision'] == 'language_reject' for r in rs)}
    # adapter rebuild per sub-batch, equal to the saved report and dataset
    adapter = {}
    for sub in ('late_recovery_c1_s1', 'late_recovery_c1_s3'):
        PB.use(sub); lock = PB.load_lock(L / f'verilog_eval_demo/task_specs/{sub}.lock.json'); rep = read(STAGE / sub / 'report/report.json')
        seed = PB.CFG.seeds[0]; outs = {f'seed_{seed}/{t}': PB.run_outcome(STAGE / sub / f'seed_{seed}' / t / 'trajectory.jsonl') for t in PB.CFG.tasks}
        assert outs == rep['runs'], sub
        audit, data = PB.validate_adapter([STAGE / sub / f'seed_{seed}'], lock, outs)
        assert audit == rep['adapter'] and audit['ok'], sub
        assert data['rows'] == read(STAGE / sub / 'report/adapter_dataset.json')['rows'], sub
        adapter[sub] = data
    rows = [r for d in adapter.values() for r in d['rows']]
    serv = [r for r in rows if r['task_id'] == 'serv_rf_if']
    assert serv and all(r['label'] is None and r['censor_reason'] == 'success_gate_unresolved' for r in serv)
    lab = [r for r in rows if r['label'] is not None]
    late_pos = [r for r in lab if r['label'] == 1 and r['state_index'] >= 9]
    # combined C1 report and C2 gate recomputed
    rep2 = LRC.stage_report(STAGE, sched=sched, inventory_before=None)
    saved = read(STAGE / 'c1_report/report.json')
    for k in ('runs', 'totals', 'reached_attempt_9', 'late_successes', 'early_successes', 'late_success_count_denominator_runs_reaching_9'):
        assert rep2[k] == saved[k], k
    gate = LRC.divergence_gate(STAGE, sched=sched, prior_root=R / 'results/ace', operational_ok=True)
    gsaved = read(STAGE / 'c2_gate.json')
    assert {k: gate[k] for k in ('comparable_tasks', 'diverging_tasks', 'verdict', 'tasks')} == {k: gsaved[k] for k in ('comparable_tasks', 'diverging_tasks', 'verdict', 'tasks')}
    sim_only = [r for r in runs.values() if r['termination_reason'] == 'success_gate_unresolved']
    after = inv(); assert after == before
    summary = {'verified': not issues, 'issues': issues, 'commit': COMMIT, 'model_digest': DIGEST, 'runs': len(runs),
               'candidate_files_hash_checked': cand_checks, 'derived_seed_checks': seed_checks,
               'truncated_calls': trunc, 'truncated_call_count': len(trunc),
               'adapter': {'states': len(rows), 'labelled': len(lab), 'positive': sum(r['label'] == 1 for r in lab), 'negative': sum(r['label'] == 0 for r in lab),
                           'censored': len(rows) - len(lab), 'censored_runs': sorted({r['run_id'] for r in rows if r['label'] is None}),
                           'positive_states_at_attempt_9_or_later': len(late_pos), 'labelled_states_after_attempt_8': sum(r['state_index'] >= 9 for r in lab)},
               'runs_detail': runs, 'c1_report_reproduced': True, 'c2_gate_reproduced_with_full_local_results': {k: gate[k] for k in ('comparable_tasks', 'diverging_tasks', 'verdict')},
               'raw_files_unchanged_during_review': len(before), 'models_retrained': False}
    (OUT / 'audit.json').write_text(json.dumps(summary, indent=2) + '\n')
    (OUT / 'adapter_rebuilt.json').write_text(json.dumps({s: d for s, d in adapter.items()}, indent=1) + '\n')
    (OUT / 'input_inventory.json').write_text(json.dumps(before, indent=1) + '\n')
    print(json.dumps({k: summary[k] for k in ('verified', 'issues', 'candidate_files_hash_checked', 'derived_seed_checks', 'truncated_call_count', 'adapter', 'c2_gate_reproduced_with_full_local_results')}, indent=1))
    for t in trunc: print(t)
    for k, v in runs.items(): print(k, v)

if __name__ == '__main__': main()
