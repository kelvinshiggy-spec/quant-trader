"""Static report charts (PNG) for docs/masterbot: equity and drawdown per track, session heatmaps, R:R curve.
Palette: dataviz reference instance (categorical slots 1-3; diverging blue<->red with gray midpoint).
python -m qt.masterbot.charts"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import numpy as np
import pandas as pd

OUT = Path('docs/masterbot/charts')
MB = Path('data/mb')
SER = ['#257de0', '#f47230', '#00b894']
TXT, TXT2, GRID = '#191919', '#666666', '#e6e6e6'
DIV = LinearSegmentedColormap.from_list('div', ['#dc3c3d', '#f18a59', '#efefef', '#84b9f3', '#1757ac'])
plt.rcParams.update({'font.size': 9, 'axes.edgecolor': GRID, 'axes.labelcolor': TXT2, 'xtick.color': TXT2,
                     'ytick.color': TXT2, 'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': 0.6,
                     'axes.spines.top': False, 'axes.spines.right': False, 'figure.dpi': 150})


def _daily(name):
    X = pd.read_csv(MB / f'trades_{name}.csv', parse_dates=['date'])
    return X.groupby('date')['usd_now'].sum()


def equity():
    names = [('A_noise', 'Track A: Noise champion'), ('B_orb', 'Track B: ORB 60-min gap breakout'), ('C_combined', 'Track C: combined')]
    D = pd.concat({k: _daily(k) for k, _ in names}, axis=1, sort=True).fillna(0.0).sort_index()
    fig, ax = plt.subplots(2, 1, figsize=(9, 6), sharex=True, gridspec_kw={'height_ratios': [2, 1]})
    for (k, lab), c in zip(names, SER):
        eq = D[k].cumsum(); dd = eq - eq.cummax()
        ax[0].plot(eq.index, eq.values, color=c, lw=1.6, label=lab)
        ax[1].plot(dd.index, dd.values, color=c, lw=1.2, label=lab)
        ax[0].annotate(f'${eq.iloc[-1]:,.0f}', (eq.index[-1], eq.iloc[-1]), color=TXT, fontsize=8, xytext=(4, 0), textcoords='offset points')
    for a in ax:
        a.axvline(pd.Timestamp('2023-01-01'), color=TXT2, lw=0.8, ls='--')
    ax[0].text(pd.Timestamp('2023-01-15'), ax[0].get_ylim()[1] * 0.92, '2023-26: previously examined', color=TXT2, fontsize=8)
    ax[0].set_title('Cumulative P&L, 1 MNQ, after costs, today\'s contract value (backtest 2016-Dec 4 2026)', color=TXT, loc='left')
    ax[1].set_title('Drawdown from peak', color=TXT, loc='left')
    ax[0].legend(frameon=False, loc='upper left'); ax[0].set_ylabel('$'); ax[1].set_ylabel('$')
    fig.tight_layout(); fig.savefig(OUT / 'equity_drawdown_tracks.png'); plt.close(fig)


def heat(T: pd.DataFrame, value: str, title: str, fname: str, rows='inst', cols='session'):
    P = T.pivot_table(index=rows, columns=cols, values=value, aggfunc='first')
    v = np.nanmax(np.abs(P.values)) or 1
    fig, ax = plt.subplots(figsize=(max(8, 0.55 * P.shape[1] + 2), max(3, 0.42 * P.shape[0] + 1.5)))
    im = ax.imshow(P.values, cmap=DIV, norm=TwoSlopeNorm(0, -v, v), aspect='auto')
    ax.set_xticks(range(P.shape[1]), P.columns, rotation=60, ha='right'); ax.set_yticks(range(P.shape[0]), P.index)
    ax.grid(False)
    for i in range(P.shape[0]):
        for j in range(P.shape[1]):
            x = P.values[i, j]
            if np.isfinite(x):
                ax.text(j, i, f'{x:+.2f}', ha='center', va='center', fontsize=6.5, color=TXT)
    fig.colorbar(im, ax=ax, shrink=0.8, label='mean net R per trade')
    ax.set_title(title, color=TXT, loc='left'); fig.tight_layout(); fig.savefig(OUT / fname); plt.close(fig)


def sessions():
    C = pd.read_csv(MB / 'sessions_cloud.csv')
    N = C[C['strategy'] == 'noise']
    heat(N, 'dev_meanR', 'Noise rules anchored per session, 2016-22 (cloud data: QQQ/SPY 1-min, Alpaca crypto)', 'heat_noise_sessions_cloud_dev.png')
    heat(N, 'conf_meanR', 'Noise rules anchored per session, 2023-26 (previously examined)', 'heat_noise_sessions_cloud_conf.png')
    O = C[C['strategy'] == 'orb'].sort_values('dev_t', ascending=False).groupby(['inst', 'session']).head(1)
    heat(O, 'dev_meanR', 'Best ORB cell per instrument x session by 2016-22 t (selection inflates these)', 'heat_orb_best_sessions_cloud_dev.png')
    heat(O, 'conf_meanR', 'Same ORB cells on 2023-26 (previously examined)', 'heat_orb_best_sessions_cloud_conf.png')
    M = pd.read_csv(MB / 'sessions_mac_orb_best.csv')
    M = M[M['inst'] == 'NSXUSD']
    L = pd.concat([M.assign(period='2016-22 (selected)', v=M['dev_meanR']), M.assign(period='2023-26 (same cell)', v=M['conf_meanR'])])
    heat(L, 'v', 'Nasdaq-100 CFD (HistData 5-min): best ORB cell per session', 'heat_orb_nsx_mac.png', rows='period')


def hourly():
    a = json.load(open(MB / 'track_a.json'))['champion_qqq']
    for key, fname, title in (('entry_hour_et', 'champion_by_entry_hour.png', 'Champion mean net R by entry hour (ET), 2016-2026'),
                              ('weekday', 'champion_by_weekday.png', 'Champion mean net R by weekday, 2016-2026')):
        d = a[key]
        ks = list(d) if key == 'entry_hour_et' else [k for k in ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday') if k in d]
        vals = [d[k]['mean_R'] for k in ks]
        fig, ax = plt.subplots(figsize=(7, 3))
        ax.bar(ks, vals, color=SER[0], width=0.6)
        for i, v in enumerate(vals):
            ax.text(i, v, f'{v:+.3f}\nn={d[ks[i]]["n"]}', ha='center', va='bottom' if v >= 0 else 'top', fontsize=7, color=TXT)
        ax.axhline(0, color=TXT2, lw=0.8); ax.set_ylabel('mean net R'); ax.set_title(title, color=TXT, loc='left')
        fig.tight_layout(); fig.savefig(OUT / fname); plt.close(fig)


def rr_curve():
    C = pd.read_csv(MB / 'noise_challengers.csv')
    R = C[C['fam'] == 'rr'].sort_values('val')
    fig, ax = plt.subplots(figsize=(7, 3))
    for col, c, lab in (('dev_net', SER[0], '2016-22'), ('conf_net', SER[1], '2023-26 (previously examined)')):
        ax.plot(R['val'], R[col], marker='o', ms=4, color=c, lw=1.6, label=lab)
    ax.axvline(1.5, color=TXT2, lw=0.8, ls='--'); ax.text(1.55, ax.get_ylim()[0] * 1.02 + 1000, 'champion 1:1.5', color=TXT2, fontsize=8)
    ax.set_xlabel('reward : risk (target / stop distance)'); ax.set_ylabel('net $ per period, 1 MNQ')
    ax.legend(frameon=False); ax.set_title('Noise champion: fixed reward-to-risk variants (stop unchanged)', color=TXT, loc='left')
    fig.tight_layout(); fig.savefig(OUT / 'noise_rr_curve.png'); plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    equity(); sessions(); hourly(); rr_curve()
    print(sorted(p.name for p in OUT.glob('*.png')))


if __name__ == '__main__':
    main()
