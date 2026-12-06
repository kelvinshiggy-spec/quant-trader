"""Track A: independent retest of the frozen Noise Area Champion (rules untouched). Writes data/mb/track_a.json and
data/mb/champion_trades_qqq_mnq.csv.  python -m qt.masterbot.track_a"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R
from . import regime as RG

OUT = Path('data/mb'); OUT.mkdir(parents=True, exist_ok=True)
FUT_SYMS = ['QQQ', 'SPY', 'IWM', 'DIA', 'GLD', 'SLV']
ETF_SYMS = ['QQQ', 'SPY', 'IWM', 'DIA', 'GLD', 'SLV', 'TLT', 'XLK', 'SMH', 'USO', 'FXE', 'FXY', 'UUP']
STOCKS = ['TSLA', 'NVDA', 'AMD', 'AAPL', 'AMZN', 'MSFT', 'META', 'GOOGL', 'AVGO', 'NFLX']


def windows(X, days):
    last = days[-1]
    idx = {d: i for i, d in enumerate(days)}
    out = {}
    for name, nd in (('last_5d', 5), ('last_10d', 10), ('last_30d', 30), ('last_90d', 90), ('last_6m', 126), ('last_12m', 252)):
        start = days[max(0, len(days) - nd)]
        Y = X[X['date'] >= np.datetime64(pd.Timestamp(start))]
        s = R.summary(Y)
        s['from'] = str(start); s['to'] = str(last)
        out[name] = s
    return out


def by(X, L, col):
    Y = X.merge(L, on='date', how='left')
    res = {}
    for k, g in Y.groupby(col):
        s = R.summary(g)
        d, c, f = R.split(g)
        s['dev_mean_R'] = R.summary(d).get('mean_R'); s['conf_mean_R'] = R.summary(c).get('mean_R')
        res[str(k)] = s
    return res


def main():
    res = {}
    D = MD.rth('QQQ')
    X = R.run_noise(D, 'QQQ')
    X.to_csv(OUT / 'champion_trades_qqq_mnq.csv', index=False)
    dev, conf, fwd = R.split(X)
    L = RG.day_labels(D)
    A = dict(data='Alpaca QQQ 1-minute SIP (ETF proxy for MNQ), futures costs, $ at today\'s contract value',
             first=str(D['days'][0]), last=str(D['days'][-1]),
             full=R.summary(X), dev_2016_2022=R.summary(dev), conf_2023_2026_seen=R.summary(conf), fwd_dec_2026=R.summary(fwd),
             ci90_mean_R_daily_block=R.boot_ci(X['R_net'].to_numpy(), block=5),
             dollars_of_the_day=R.summary(X, usd='usd'))
    A['by_year'] = {str(y): R.summary(g) for y, g in X.groupby(X['date'].dt.year)}
    A['windows'] = windows(X, D['days'])
    X['dir'] = np.where(X['side'] > 0, 'long', 'short')
    A['long_short'] = {k: R.summary(g) for k, g in X.groupby('dir')}
    X['hour'] = ((570 + X['entry_min']) // 60).astype(int)
    A['entry_hour_et'] = {f'{h:02d}:00': R.summary(g) for h, g in X.groupby('hour')}
    X['weekday'] = X['date'].dt.day_name()
    A['weekday'] = {k: R.summary(g) for k, g in X.groupby('weekday')}
    A['exit_reason'] = {({0: 'signal', 1: 'stop', 2: 'target', 3: 'close', 4: 'time', 5: 'trail'})[k]: R.summary(g) for k, g in X.groupby('why')}
    A['regimes'] = {c: by(X, L, c) for c in ('trend', 'structure', 'vol', 'gap', 'consolidation', 'breakout_day',
                                             'reversal_day', 'abnormal', 'event', 'fomc', 'cpi', 'nfp', 'open_mom')}
    # robustness
    rnd = []
    for sd in range(200):
        Z = R.run_noise(D, 'QQQ', rand=1, seed=sd)
        rnd.append((Z['R_net'].mean(), Z['usd_now'].sum()))
    rnd = np.array(rnd)
    A['random_direction'] = dict(runs=200, mean_R_mean=round(float(rnd[:, 0].mean()), 4),
                                 mean_R_p95=round(float(np.quantile(rnd[:, 0], 0.95)), 4),
                                 p_value=float((rnd[:, 0] >= X['R_net'].mean()).mean()),
                                 net_usd_mean=round(float(rnd[:, 1].mean()), 0))
    A['stress'] = {'cost_2x': R.summary(R.run_noise(D, 'QQQ', cost_mult=2)),
                   'cost_3x': R.summary(R.run_noise(D, 'QQQ', cost_mult=3)),
                   'delay_1bar': R.summary(R.run_noise(D, 'QQQ', delay=1)),
                   'delay_2bar': R.summary(R.run_noise(D, 'QQQ', delay=2)),
                   'qqq_shares_etf_costs': R.summary(R.run_noise(D, 'QQQ', view='etf'), usd='usd')}
    res['champion_qqq'] = A
    # other instruments, champion rules unchanged (never tuned on any of them)
    inst = {}
    for s in FUT_SYMS[1:]:
        Di = MD.rth(s); Y = R.run_noise(Di, s)
        d, c, f = R.split(Y)
        inst[f'{s} as {R.FUT[s]["fut"]} (futures costs)'] = dict(full=R.summary(Y), dev=R.summary(d), conf=R.summary(c),
                                                                  by_year={str(y): R.summary(g).get('mean_R') for y, g in Y.groupby(Y['date'].dt.year)})
    for s in ETF_SYMS + STOCKS:
        p = MD.ROOT / f'{s}.parquet'
        if not p.exists():
            continue
        Di = MD.rth(s)
        view = 'etf' if s in ETF_SYMS else 'stock'
        Y = R.run_noise(Di, s, view=view)
        d, c, f = R.split(Y)
        inst[f'{s} ({view} costs)'] = dict(full=R.summary(Y, usd='usd'), dev=R.summary(d, usd='usd'), conf=R.summary(c, usd='usd'),
                                          gross_bps=round(float(R.run_noise(Di, s, view=view, cost_mult=0)['ret_bps'].mean()), 2))
    res['champion_other_instruments'] = inst
    json.dump(res, open(OUT / 'track_a.json', 'w'), indent=1, default=str)
    print(json.dumps(res['champion_qqq']['full'], indent=1))


def add_instruments():
    """Add instruments downloaded after the first run (stocks) to track_a.json without recomputing the rest."""
    res = json.load(open(OUT / 'track_a.json'))
    inst = res['champion_other_instruments']
    for s in ETF_SYMS + STOCKS:
        view = 'etf' if s in ETF_SYMS else 'stock'
        key = f'{s} ({view} costs)'
        if key in inst or not (MD.ROOT / f'{s}.parquet').exists():
            continue
        Di = MD.rth(s)
        Y = R.run_noise(Di, s, view=view)
        d, c, f = R.split(Y)
        inst[key] = dict(full=R.summary(Y, usd='usd'), dev=R.summary(d, usd='usd'), conf=R.summary(c, usd='usd'),
                         gross_bps=round(float(R.run_noise(Di, s, view=view, cost_mult=0)['ret_bps'].mean()), 2))
        print(key, inst[key]['dev']['mean_R'], inst[key]['conf']['mean_R'], inst[key]['full']['bps'])
    json.dump(res, open(OUT / 'track_a.json', 'w'), indent=1, default=str)


if __name__ == '__main__':
    import sys
    add_instruments() if sys.argv[1:] == ['add'] else main()
