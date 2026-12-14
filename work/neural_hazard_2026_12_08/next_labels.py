"""Next-attempt labels for the 545 eventual-labelled decisions, built from the saved trajectories with the
dataset builder's own candidate parser (stopping_dataset._candidate) and success rule (icarus_and_formal).

label_next(i) = 1 if candidate i+1 is a success under the contract, 0 if it is a definite non-success.
Excluded (None, with reason):
  no_next_candidate         the run has no candidate i+1 (run ended: action exhaustion, interruption)
  next_gate_unresolved      candidate i+1 ended the run on an unresolved gate (success_gate_unresolved / checker_disagreement)
  next_could_still_succeed  candidate i+1 compiled, has no Icarus result and no formal counterexample
Pure Python (no sklearn). Writes next_labels.json into the result folder."""
from pathlib import Path
import sys, json, hashlib
from collections import Counter, defaultdict
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'verilog_eval_demo'))
import stopping_dataset as SD
from ace import trajectory as TRAJ
OUT = R / 'results/neural/hazard-mlp-2026-12-08-r1'
ROOTS = [R/'results/ace'/f'collection_b{i}'/(f'collection-b{i}-r2' if i == 6 else f'collection-b{i}-r1')/'seed_0' for i in range(1, 8)] + \
        [R/'results/ace/late_recovery_a/late-recovery-a-r1/seed_1', R/'results/ace/late_recovery_b/late-recovery-b-r1/seed_2']
read = lambda p: json.loads(Path(p).read_text())

def build():
    manifest = read(R / 'results/gbt/checker-information-b1-b7-2026-11-02-r2/manifest.json'); sdef = manifest['contract']['success_definition']
    assert sdef == SD.SUCCESS_GATED
    base = read(R / 'results/neural/mlp-history-2026-12-07-r1/predictions.json')
    data = {(r['run_id'], r['state_index']): r for r in read(R / 'results/gbt/late-recovery-refit-mac-2026-11-02-r1/dataset_with_text.json')['rows']}
    paths = {f'{root.name}/{p.parent.name}': p for root in ROOTS for p in sorted(root.glob('*/trajectory.jsonl'))}
    cache = {}; out = []
    for b in base:
        p = paths[b['run_id']]
        if p not in cache:
            recs = TRAJ.iterations(p); term = TRAJ.terminal(p)
            cands = [SD._candidate(p, r, None, sdef) for r in recs]
            cache[p] = (cands, (term or {}).get('termination_reason'))
        cands, reason = cache[p]; i = b['state_index']; row = data[b['run_id'], i]
        assert cands[i - 1].iteration == i and not cands[i - 1].success
        if i >= len(cands):
            lab, why = None, 'no_next_candidate'
        else:
            nxt = cands[i]
            if nxt.success:
                lab, why = 1, None
            elif i + 1 == len(cands) and reason in SD.GATE_HALTS:
                lab, why = None, 'next_gate_unresolved'
            elif SD._could_still_succeed(nxt, sdef):
                lab, why = None, 'next_could_still_succeed'
            else:
                lab, why = 0, None
        # consistency with the eventual label: a next success implies eventual success; eventual 0 implies next 0 or excluded
        if lab == 1: assert b['label'] == 1
        if b['label'] == 0: assert lab in (0, None)
        out.append({'run_id': b['run_id'], 'state_index': i, 'task_id': b['task_id'], 'group': b['group'], 'candidate_index': row['features']['candidate_index'],
                    'eventual_label': b['label'], 'next_label': lab, 'exclusion_reason': why, 'terminal_reason': reason, 'candidates_in_run': len(cands)})
    return out

def summarise(rows):
    elig = [r for r in rows if r['next_label'] is not None]
    by = defaultdict(lambda: Counter())
    for r in rows:
        a = r['candidate_index']; by[a]['decisions'] += 1
        if r['next_label'] is None: by[a]['excluded_' + r['exclusion_reason']] += 1
        else: by[a]['eligible'] += 1; by[a]['next_positive'] += r['next_label']
    return {'decisions': len(rows), 'eligible': len(elig), 'next_positive': sum(r['next_label'] for r in elig),
            'excluded': dict(Counter(r['exclusion_reason'] for r in rows if r['next_label'] is None)),
            'eligible_tasks': len({r['task_id'] for r in elig}), 'eligible_families': len({r['group'] for r in elig}),
            'tasks_with_next_positive': len({r['task_id'] for r in elig if r['next_label']}),
            'families_with_next_positive': sorted({r['group'] for r in elig if r['next_label']}),
            'eventual_positive_rows_eligible': sum(1 for r in elig if r['eventual_label'] == 1),
            'by_attempt': {str(a): dict(c) for a, c in sorted(by.items())}}

def main():
    rows = build(); s = summarise(rows); OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'next_labels.json').write_text(json.dumps({'summary': s, 'rows': rows}, indent=2) + '\n')
    print(json.dumps(s, indent=1))
if __name__ == '__main__': main()
