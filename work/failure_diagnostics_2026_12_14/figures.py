"""Figures for the 2026-12-14 failure diagnostics. Plain matplotlib; the caller may apply a style first."""
import numpy as np, pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import common as C

OUTCOME = {1: ('#1f5fa8', '-', 'eventual success'), 0: ('#b5651d', '--', 'eventual failure')}
MODEL_COL = {'GBT': '#555555', 'MLP': '#8a8a8a', 'LSTM-sequence': '#6a1b9a', 'LSTM-current': '#2e7d32'}
MODEL_MK = {'GBT': 's', 'MLP': 'D', 'LSTM-sequence': 'o', 'LSTM-current': '^'}
plt.rcParams.update({'font.size': 9, 'axes.titlesize': 9, 'axes.labelsize': 9, 'legend.fontsize': 8, 'xtick.labelsize': 7, 'ytick.labelsize': 7,
                     'axes.spines.top': False, 'axes.spines.right': False, 'legend.frameon': False, 'axes.titlelocation': 'left',
                     'savefig.dpi': 400, 'savefig.bbox': 'tight', 'xtick.direction': 'out', 'ytick.direction': 'out'})


def letters(fig, dx=-0.18, dy=1.02):
    for ax, l in zip(fig.axes, 'abcdef'):
        ax.text(dx, dy, l, transform=ax.transAxes, fontsize=10, fontweight='bold', va='bottom', ha='left')


def fig_trajectories(D, path):
    """Held-out score per run vs attempt for LSTM-sequence, LSTM-current and GBT."""
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.6), sharey=True)
    for ax, (name, k) in zip(axes, [('LSTM-sequence', 'lstm_sequence_s0'), ('LSTM-current (control)', 'lstm_current_s0'), ('GBT', 'gbt')]):
        for rid, s in D.sort_values('state_index').groupby('run_id'):
            lab = int(s.label.iloc[0]); col, ls, _ = OUTCOME[lab]
            ax.plot(s.state_index, s[k], color=col, ls=ls, lw=0.7, alpha=0.55 if lab == 0 else 0.9)
        ax.set_title(name, loc='left'); ax.set_xlabel('Attempt'); ax.set_xticks([1, 5, 10, 15, 19]); ax.set_ylim(-0.03, 1.03); ax.margins(x=0.03)
    axes[0].set_ylabel('Held-out P(eventual success)')
    hs = [plt.Line2D([], [], color=OUTCOME[l][0], ls=OUTCOME[l][1], lw=1.2) for l in (1, 0)]
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.legend(hs, [OUTCOME[1][2] + ' run', OUTCOME[0][2] + ' run'], loc='upper center', ncol=2, bbox_to_anchor=(0.5, 1.0))
    letters(fig, dy=1.1); fig.savefig(path); return fig


def fig_internals(G, sens, IS, path):
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.6))
    ax = axes[0]; g = G[G.model == 'lstm_sequence_s0']
    for rid, s in g.groupby('run_id'):
        lab = int(s.label.iloc[0]); col, ls, _ = OUTCOME[lab]
        ax.plot(s.attempt, s.abs_c_mean, color=col, ls=ls, lw=0.7, alpha=0.7)
    ax.axhline(2.65, color='#6B6B6B', lw=0.6, ls=':'); ax.text(19, 0.25, 'dotted: tanh\n99% saturated', fontsize=7, color='#6B6B6B', ha='right')
    ax.set_title('Cell state keeps growing', loc='left'); ax.set_xlabel('Attempt'); ax.set_ylabel('Mean |cell state|, final model'); ax.set_xticks([1, 5, 10, 15, 19])
    ax = axes[1]; m = sens.groupby(['target_attempt', 'input_attempt']).abs_dp_dx_sum.median().reset_index()
    for t, mk in zip((5, 10, 15, 19), ('o', 's', '^', 'D')):
        s = m[m.target_attempt == t]; ax.plot(s.input_attempt, s.abs_dp_dx_sum, marker=mk, ms=3, lw=0.9, color='#6a1b9a', alpha=0.4 + 0.15 * (t / 19))
    ax.text(6.0, 0.55, 'score at attempt 5', fontsize=7, color='#6a1b9a')
    ax.text(19, 0.2, 'scores at attempts 10, 15, 19', fontsize=7, color='#6a1b9a', ha='right')
    ax.set_title('Late scores ignore all inputs', loc='left'); ax.set_xlabel('Attempt whose inputs change'); ax.set_ylabel('Median |dP/dx| (17 inputs)'); ax.set_xticks([1, 5, 10, 15, 19]); ax.margins(0.04)
    ax = axes[2]; bands = [b for _, _, b in C.BANDS]; x = np.arange(len(bands))
    for j, (name, col) in enumerate([('LSTM-sequence', MODEL_COL['LSTM-sequence']), ('LSTM-current', MODEL_COL['LSTM-current'])]):
        s = IS[IS.model == name].set_index('band').loc[bands]
        ax.plot(x + (j - 0.5) * 0.18, s.in_sample_brier, marker='o', mfc='white', ls='none', color=col, ms=4)
        ax.plot(x + (j - 0.5) * 0.18, s.held_out_brier, marker=MODEL_MK[name], ls='none', color=col, ms=4, label=name)
    ax.set_xticks(x); ax.set_xticklabels(['1', '2-3', '4-8', '9-19']); ax.set_xlabel('Attempt band'); ax.set_ylabel('Brier error')
    ax.set_title('Memorised, not generalised', loc='left')
    ax.plot([], [], marker='o', ls='none', color='#6B6B6B', ms=4, label='held-out'); ax.plot([], [], marker='o', mfc='white', ls='none', color='#6B6B6B', ms=4, label='training rows')
    ax.legend(loc='upper left', ncol=2, columnspacing=0.6, handletextpad=0.2); ax.set_ylim(-0.01, 0.47); ax.set_xlim(-0.4, 3.4)
    fig.tight_layout(); letters(fig); fig.savefig(path); return fig


def fig_late(D, BA, path):
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.6))
    ax = axes[0]; bands = [b for _, _, b in C.BANDS]; x = np.arange(len(bands))
    for j, (name, k) in enumerate(C.MODELS4.items()):
        v = [np.average((D[D.band == b][k] - D[D.band == b].label) ** 2, weights=D[D.band == b].weight_pooled) for b in bands]
        ax.plot(x + (j - 1.5) * 0.12, v, marker=MODEL_MK[name], ls='none', ms=4, color=MODEL_COL[name], label=name)
    ax.set_xticks(x); ax.set_xticklabels(['1', '2-3', '4-8', '9-19']); ax.set_xlabel('Attempt band'); ax.set_ylabel('Held-out Brier error')
    ax.set_title('LSTM-sequence degrades late', loc='left'); ax.legend(loc='upper left', ncol=1); ax.set_ylim(0, 0.46)
    ax = axes[1]; late = D[D.state_index >= 9]
    for j, (name, k) in enumerate(C.MODELS4.items()):
        sp = late[late.label == 1].groupby('run_id')[k].mean(); fp = late[late.label == 0].groupby('run_id')[k].mean()
        ax.plot([sp.mean(), fp.mean()], [j, j], color='#BBBBBB', lw=1, zorder=1)
        ax.scatter(sp.mean(), j, color=OUTCOME[1][0], marker='o', s=22, zorder=2, label='success runs (4)' if j == 0 else None)
        ax.scatter(fp.mean(), j, color=OUTCOME[0][0], marker='s', s=22, zorder=2, label=f'failure runs ({fp.size})' if j == 0 else None)
    ax.set_yticks(range(4)); ax.set_yticklabels(list(C.MODELS4)); ax.set_xlabel('Mean held-out score, attempts 9-19 (per run)')
    ax.set_title('No model ranks late recoveries higher', loc='left'); ax.legend(loc='lower right'); ax.set_xlim(0, 0.36); ax.set_ylim(-0.6, 3.6)
    axes[0].text(0.98, 0.98, '\u2193 lower = better', transform=axes[0].transAxes, ha='right', va='top', fontsize=8, color='#6B6B6B')
    fig.tight_layout(); letters(fig, dx=-0.22); fig.savefig(path); return fig
