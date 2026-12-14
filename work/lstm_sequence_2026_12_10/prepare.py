"""Step 1 of the LSTM sequence experiment (no fitting, pure Python).

Rebuilds the pooled Wave C dataset with the UNCHANGED builder path used by the Wave C refit
(work/wave_c_refit/pooled.py build(): original 545 + Wave C C1/C2 labelled decisions = 821), and writes
one compact input file with, for every row of every run, its 15 history inputs, label, task, project,
family group and the run it belongs to. Sequences are formed later from this file: a decision at state k
of a run sees states 1..k of THAT run only.

  python3 work/lstm_sequence_2026_12_10/prepare.py --out work/lstm_sequence_2026_12_10/inputs/pooled_inputs.json
"""
import argparse, json, pathlib, sys
from collections import defaultdict
HERE = pathlib.Path(__file__).resolve().parent
R = HERE.parents[1]
sys.path.insert(0, str(R / 'work/wave_c_refit'))
import pooled as P  # noqa: E402  (unchanged)

C1 = R / 'results/ace/late_recovery_c1/late-recovery-c1-r1'
C2 = R / 'results/ace/late_recovery_c2/late-recovery-c2-r1'
C2_AUDIT = R / 'work/late_recovery_c2_review/audit.json'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', type=pathlib.Path, required=True); a = ap.parse_args()
    audit = P.read(C2_AUDIT); assert audit.get('verified') is True and not audit.get('issues'), 'C2 audit not clean'
    o_rows, w_rows, _, checks = P.build({'c1': C1, 'c2': C2})
    okeys = {P.key(r) for r in o_rows}
    rows = o_rows + w_rows
    runs = defaultdict(list)
    for r in rows: runs[r['run_id']].append(r)
    for rid, rs in runs.items():
        si = [r['state_index'] for r in rs]
        assert si == list(range(1, len(si) + 1)), f'{rid}: states not contiguous from 1 in order'
        assert len({r['label'] for r in rs}) == 1, f'{rid}: label varies within a run'
        assert len({(r['task_id'], r['project_id'], r['group']) for r in rs}) == 1, f'{rid}: task/family varies within a run'
    out_rows = [{'run_id': r['run_id'], 'state_index': r['state_index'], 'task_id': r['task_id'], 'project_id': r['project_id'],
                 'group': r['group'], 'label': r['label'], 'part': 'original' if P.key(r) in okeys else 'wave_c',
                 'features': {n: r['features'][n] for n in P.H}} for r in rows]
    lab = [r for r in out_rows if r['label'] is not None]
    assert len(lab) == 821 and sum(r['part'] == 'original' for r in lab) == 545, (len(lab),)
    doc = {'what': 'pooled original+Wave C rows (labelled and censored) with the 15 history inputs; built by work/wave_c_refit/pooled.py build()',
           'history_inputs': list(P.H), 'builder_checks': checks,
           'late_evidence': {'original': P.late_evidence(o_rows), 'wave_c': P.late_evidence(w_rows), 'pooled': P.late_evidence(rows)},
           'counts': {'rows': len(out_rows), 'labelled': len(lab), 'censored': len(out_rows) - len(lab), 'runs': len(runs),
                      'labelled_runs': len({r['run_id'] for r in lab}), 'max_states_per_run': max(len(v) for v in runs.values())},
           'rows': out_rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(doc, indent=0, sort_keys=True, allow_nan=False) + '\n')
    print(json.dumps(doc['counts']), P.sha(a.out))


if __name__ == '__main__':
    main()
