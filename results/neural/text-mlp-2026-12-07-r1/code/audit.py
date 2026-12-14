"""Availability and leakage audit of the two text fields, training (545+15 states) and VerilogEval
development replay (971 failed decisions). Pure Python; writes text_audit.json. Run BEFORE fitting."""
from pathlib import Path
import json, sys, re
from collections import Counter
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import textprep as TP
OUT = R / 'results/neural/text-mlp-2026-12-07-r1'
ROOTS = [R/'results/ace'/f'collection_b{i}'/(f'collection-b{i}-r2' if i == 6 else f'collection-b{i}-r1')/'seed_0' for i in range(1, 8)] + \
        [R/'results/ace/late_recovery_a/late-recovery-a-r1/seed_1', R/'results/ace/late_recovery_b/late-recovery-b-r1/seed_2']
VE_RUNS = ('longrun_20261004T181353_seed0_reset2/rep_1/run', 'longrun_20261004T195108_seed0_reset2/rep_1/run',
           'longrun_20261004T195108_seed0_reset2/rep_2/run', 'longrun_20261004T195108_seed0_reset2/rep_3/run')
read = lambda p: json.loads(Path(p).read_text())
its = lambda p: [x for x in (json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()) if x.get('record_type') == 'iteration']

def side(states):
    c = Counter(); fs = Counter(); leak = Counter(); lens = {'compiler': [], 'repair': []}
    for prefix, extra in states:
        rec = prefix[-1]
        co, rp, info = TP.texts(prefix, extra)
        c['decisions'] += 1; c['compile_output_missing'] += info['compile_output_missing']; c['reflection_missing'] += info['reflection_missing']
        c['compiler_text_nonempty'] += bool(co); c['repair_text_nonempty'] += bool(rp)
        c['reflection_parse_ok_false'] += rec.get('reflection_parse_ok') is False
        c['reflection_contained_code_flag'] += bool(rec.get('reflection_contained_code'))
        for f in rec.get('reflection_fields_supplied') or ['<not recorded>']: fs[f] += 1
        ids = TP.ids_for(rec) | {e.lower() for e in extra}
        for t in (co, rp):
            leak['path_separator_after_cleaning'] += ('/' in t or '\\' in t)
            leak['own_id_after_cleaning'] += any(i and i in t for i in ids)
            leak['digit_after_cleaning'] += bool(re.search(r'\d', t))
        lens['compiler'].append(len(co.split())); lens['repair'].append(len(rp.split()))
    med = lambda v: sorted(v)[len(v)//2] if v else None
    return {'counts': dict(c), 'reflection_fields_supplied': dict(fs), 'leak_checks': dict(leak),
            'median_tokens': {k: med(v) for k, v in lens.items()}}

def main():
    data = read(R/'results/gbt/late-recovery-refit-mac-2026-11-02-r1/dataset_with_text.json')
    paths = {}
    for root in ROOTS:
        for p in sorted(root.glob('*/trajectory.jsonl')):
            k = f'{root.name}/{p.parent.name}'; assert k not in paths; paths[k] = p
    cache = {}; tr = []; tr_lab = []
    for r in data['rows']:
        p = paths[r['run_id']]; cache.setdefault(p, its(p)); seq = cache[p]
        i = r['state_index']; assert seq[i-1]['iteration'] == i
        item = (seq[:i], (r['task_id'],)); tr.append(item)
        if r['label'] is not None: tr_lab.append(item)
    ve = []
    for d in VE_RUNS:
        for p in sorted((R/'results/ace/longrun'/d).glob('*/trajectory.jsonl')):
            seq = its(p)
            for i, rec in enumerate(seq, 1):
                if not rec.get('pass'): ve.append((seq[:i], (p.parent.name,)))
    missing_rows = [{'run_id': r['run_id'], 'state_index': r['state_index'], 'label': r['label']}
                    for r, (pre, _) in zip(data['rows'], tr) if not isinstance(pre[-1].get('reflection'), dict)]
    res = {'training_all_560': side(tr), 'training_labelled_545': side(tr_lab), 'verilogeval_971': side(ve),
           'training_rows_without_parsed_reflection': missing_rows,
           'source_of_reflection': 'verilog_eval_demo/ace/reflector.py: prompt = build_reflect_prompt(spec, interface, latest_candidate, bounded_verifier_output); no reference code',
           'both_fields_available_both_sides': True}
    for k in ('training_labelled_545', 'verilogeval_971'):
        c = res[k]['counts']
        if c.get('compile_output_missing', 0) == c['decisions'] or c.get('reflection_missing', 0) == c['decisions']:
            res['both_fields_available_both_sides'] = False
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/'text_audit.json').write_text(json.dumps(res, indent=2) + '\n'); print(json.dumps(res, indent=1))
if __name__ == '__main__': main()
