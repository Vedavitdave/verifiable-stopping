"""Regenerate every table, case file and figure of the 2026-12-14 failure diagnostics from saved artifacts.

  python3 work/failure_diagnostics_2026_12_14/run_all.py        (from the repo root; needs numpy, scipy, sklearn,
                                                                  joblib, pandas, tabulate, matplotlib)
Reads only: saved predictions/models of results/neural/{lstm-sequence-2026-12-10-r1,wave-c-refit-r1}, the frozen pooled
inputs, saved training trajectories and the four VerilogEval development references. Trains no new variant (seed-0 fold
refits with the frozen settings are reconstructions, checked against the saved predictions). Writes only to out/.
"""
import json, sys, time, pathlib
HERE = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import common as C, part1_failures as P1, part2_lstm as P2, part3_next_action as P3


def verify_codex(D, RP):
    import replay_text as RT
    SE = RT.SE; out = {}
    s = D.groupby('band').apply(lambda d: pd.Series({k: np.average((d[k] - d.label) ** 2, weights=d.weight_pooled) for k in C.MODELS4.values()}), include_groups=False)
    out['1_brier_by_band'] = s.round(4).to_dict()
    p = RP[(RP.task == 'Prob079_fsm3onehot') & (RP.reference == 'reference_3')].set_index('iteration').lstm_sequence_s0
    out['2_prob079_ref3_lstm_seq'] = {'attempts_11_18_min': float(p.loc[11:18].min()), 'attempts_11_18_max': float(p.loc[11:18].max()),
                                      'solve_iteration': int(RP[(RP.task == 'Prob079_fsm3onehot') & (RP.reference == 'reference_3')].solve_iteration.iloc[0])}
    c = D[D.run_id == 'seed_0/c910_decd_special']
    out['3_c910_decd_special_s0'] = {'label': int(c.label.iloc[0]), 'lstm_seq_max': float(c.lstm_sequence_s0.max()), 'lstm_seq_attempt19': float(c[c.state_index == 19].lstm_sequence_s0.iloc[0])}
    c = D[(D.run_id == 'seed_1/c906_plic_arb4') & (D.state_index == 10)]
    out['4_c906_plic_arb4_s1_attempt10'] = {'label': int(c.label.iloc[0]), 'gbt': float(c.gbt.iloc[0])}
    # 5: exact score boundary keeping all 80 solves
    problems = {}
    for i, d in enumerate([C.R / 'results/ace/longrun' / r for r in RT.FB.RUNS], 1):
        problems[f'reference_{i}'] = [SE.load_problem(pp) for pp in sorted(d.glob('*/trajectory.jsonl'))]
    lk = {k: dict(zip(zip(RP.reference, RP.task, RP.iteration), RP[k])) for k in C.ALL_MODELS}
    def ev(k, t):
        runs = [(lab, pr, (lab,)) for lab, pr in problems.items()]
        return RT.evaluate(runs, lambda tid, l, k=k, t=t: SE.Rule(f'{k}_{t}', lambda prefix, tid=tid, l=l, t=t: lk[k][(l[0], tid, prefix[-1].iteration)] < t))
    b = {}
    for k in C.ALL_MODELS:
        mins = [(min(lk[k][(lab, pr.problem_id, c.iteration)] for c in pr.candidates if not c.passed and c.iteration < pr.solve_iteration), pr.problem_id, lab)
                for lab, prs in problems.items() for pr in prs if pr.solve_iteration is not None and any(not c.passed and c.iteration < pr.solve_iteration for c in pr.candidates)]
        t, task, lab = min(mins); e = ev(k, t); e2 = ev(k, float(np.nextafter(t, 1)))
        b[k] = {'boundary_score': t, 'binding': f'{task} {lab}', 'tokens_saved_pct': e['tokens_saved_percent'], 'kept': e['successful_problem_runs'], 'kept_just_above': e2['successful_problem_runs']}
    out['5_exact_boundary_80_of_80'] = b
    return out


def main():
    t0 = time.time()
    D = C.decisions(); RP = C.replay_frame()
    C.save_json('verify_codex_observations.json', verify_codex(D, RP)); print('codex checks', round(time.time() - t0, 1))
    res, D, RPx, TI = P1.run(D, RP); P1.write_cases(D, TI); print('part 1', round(time.time() - t0, 1))
    S = P2.setup()
    C.save_json('part2_pipeline_correctness.json', P2.correctness(S))
    G, Pm, sat = P2.internals(S); Pm.to_csv(C.OUT / 'part2_final_model_parameters.csv', index=False); sat.to_csv(C.OUT / 'part2_saturation_by_run.csv', index=False)
    G.groupby(['model', 'attempt']).agg(runs=('run_id', 'size'), saturated_share=('saturated', 'mean'), mean_abs_c=('abs_c_mean', 'mean'), max_gate_slope=('sigma_prime_gates_max', 'max'),
                                         mean_dtanh_c=('dtanh_c_mean', 'mean'), sd_logit_across_runs=('logit', 'std')).reset_index().to_csv(C.OUT / 'part2_internals_by_attempt.csv', index=False)
    sens = P2.sensitivity(S); sens.to_csv(C.OUT / 'part2_input_sensitivity.csv', index=False)
    pd.DataFrame([P2.gradient_at_solution(S, k) for k in ('lstm_sequence_s0', 'lstm_current_s0')]).to_csv(C.OUT / 'part2_gradient_at_solution.csv', index=False)
    P2.cumulative_drive(S).to_csv(C.OUT / 'part2_cell_input_drive_by_feature_group.csv')
    BA, FR, SC, TF, LN = P2.heldout_behaviour(D)
    BA.to_csv(C.OUT / 'part2_heldout_by_attempt.csv', index=False); FR.to_csv(C.OUT / 'part2_frozen_predictions.csv', index=False)
    SC.to_csv(C.OUT / 'part2_attempt_shortcut_and_late_discrimination.csv', index=False); TF.to_csv(C.OUT / 'part2_heldout_by_task_family.csv', index=False)
    LN.to_csv(C.OUT / 'part2_error_by_run_length.csv', index=False)
    IS = P2.in_sample(S, D); IS.to_csv(C.OUT / 'part2_in_sample_vs_heldout.csv', index=False)
    REP, RINFO = P2.refit_reproducibility(S, D); REP.to_csv(C.OUT / 'part2_refit_reproducibility.csv', index=False); RINFO.to_csv(C.OUT / 'part2_fold_refit_gates.csv', index=False)
    print('part 2', round(time.time() - t0, 1))
    df3, s3 = P3.run(D); print('part 3', round(time.time() - t0, 1))
    try:
        import matplotlib.pyplot as plt, figures as FG
        for name, f in (('lstm_lock_in.png', lambda p: FG.fig_trajectories(D, p)), ('lstm_internals.png', lambda p: FG.fig_internals(G, sens, IS, p)),
                        ('late_discrimination.png', lambda p: FG.fig_late(D, BA, p))):
            fig = f(C.OUT / 'figures' / name); plt.close(fig)
    except ImportError:
        print('matplotlib missing: figures skipped')
    C.save_json('manifest.json', {'inputs_sha256': {str(p.relative_to(C.R)): C.sha(p) for p in [C.LSTM_DIR / 'predictions.json', C.LSTM_DIR / 'replay_predictions.json', C.INPUTS,
                                  C.WC_DIR / 'gbt_pooled/history.joblib'] + sorted((C.LSTM_DIR / 'models').glob('*.joblib'))}, 'seconds': round(time.time() - t0, 1)})
    print('RUN_ALL_OK', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()
