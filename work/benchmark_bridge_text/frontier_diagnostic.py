"""Secondary diagnostic, run AFTER replay_text.py: best observed saving with at most k lost
successful problem-runs over every distinct saved score (not the frozen grid). Describes how
each model ranks states on this development set. It selects no cutoff and is not a policy."""
from pathlib import Path
import json, sys
import text_adapter as A
sys.path.insert(0, str(A.ROOT / 'work/benchmark_bridge')); sys.path.insert(0, str(A.ROOT / 'verilog_eval_demo'))
import full_budget as FB, stopping_eval as SE
OUT = A.ROOT / 'results/gbt/text-dev-replay-2026-11-02-r1'

def main():
    preds = json.loads((OUT / 'predictions.json').read_text())
    runs = [('reference_%d' % i, [SE.load_problem(p) for p in sorted((A.ROOT / 'results/ace/longrun' / r).glob('*/trajectory.jsonl'))]) for i, r in enumerate(FB.RUNS, 1)]
    ref_tokens = sum(p.total_tokens for _, ps in runs for p in ps)
    result = {}
    for arm in ('history', 'history_text'):
        lk = {(p['reference'], p['task'], p['iteration']): p['probability'][arm] for p in preds}
        best = {}
        for t in [0.0] + sorted(set(lk.values())) + [1.01]:
            tok = lost = 0
            for lab, ps in runs:
                for pr in ps:
                    o = SE.replay_problem(pr, SE.Rule('d', lambda prefix, lab=lab, tid=pr.problem_id, t=t: lk[lab, tid, prefix[-1].iteration] < t))
                    tok += o.tokens; lost += pr.solved and not o.solved
            best[lost] = max(best.get(lost, -1.0), 100 * (ref_tokens - tok) / ref_tokens)
        m = -1.0; frontier = {}
        for k in range(0, 81):
            m = max(m, best.get(k, -1.0)); frontier[k] = m
        result[arm] = frontier
    (OUT / 'frontier_diagnostic.json').write_text(json.dumps({
        'note': 'Diagnostic only: best observed token saving (percent of full-budget tokens) with at most k lost successful problem-runs, over EVERY distinct score value rather than the frozen grid. Optimistic by construction (chosen after seeing outcomes); dominated by one task (Prob079) at small k. Not a cutoff choice.',
        'reference_tokens': ref_tokens, 'frontier_percent_saved_by_max_losses': result}, indent=2) + '\n')

if __name__ == '__main__':
    main()
