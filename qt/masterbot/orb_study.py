"""Track B: Opening Range Breakout retest (spec sections 4 and 21). Grid fixed in PROTOCOL.md, selection on DEV
(2016-2022) only, 2023-26 reported as previously examined data.  python -m qt.masterbot.orb_study"""
from __future__ import annotations

import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R
from .engine import FILTER_BITS as FB

OUT = Path('data/mb')
MS = [5, 10, 15, 20, 30, 45, 60]
ENTRIES = {0: 'break', 1: 'close', 2: 'retest', 3: 'fade'}
FILTERS = {'none': 0, 'gap': FB['gap'], 'first': FB['first'], 'narrow': FB['narrow'], 'rvol': FB['rvol'],
           'pdhl': FB['pdhl'], 'onhl': FB['onhl'], 'vwap': FB['vwap'], 'trend': FB['trend'],
           'gap+vwap': FB['gap'] | FB['vwap']}
STOPS = {'range_opp': (0, 1.0), 'range_mid': (1, 1.0), 'atr_0.25': (2, 0.25), 'atr_0.5': (2, 0.5)}
TGTS = [1.0, 1.5, 2.0, 3.0, 0.0]
FUT_SYMS = ['QQQ', 'SPY', 'IWM', 'DIA', 'GLD', 'SLV']
STOCKS = ['TSLA', 'NVDA', 'AMD', 'AAPL', 'AMZN', 'MSFT', 'META', 'GOOGL', 'AVGO', 'NFLX']
# primary hypotheses from the Dec 6 ICT/ORB lab diagnostic (gap-direction ORB, first break only, entries to 15:30)
PRIMARY = [('SPY', 30, 'range_mid', 0.0), ('SPY', 30, 'atr_0.25', 2.0), ('SPY', 30, 'atr_0.25', 0.0),
           ('QQQ', 15, 'atr_0.25', 2.0), ('QQQ', 15, 'atr_0.25', 3.0), ('QQQ', 15, 'atr_0.25', 0.0),
           ('QQQ', 60, 'range_mid', 3.0), ('QQQ', 60, 'atr_0.25', 2.0), ('QQQ', 60, 'atr_0.25', 3.0)]


def one(sym, view, m, e, fname, sname, rr, feat, D, cost_mult=1.0, first_only=0, last_entry=150, rand=0, seed=0):
    sm, sk = STOPS[sname]
    return R.run_orb(D, sym, view=view, cost_mult=cost_mult, feat=feat, m=m, entry=e, filter=FILTERS[fname],
                     stop_mode=sm, stop_k=sk, rr=rr, last_entry=last_entry, first_only=first_only, rand=rand, seed=seed)


def stats_row(X):
    if len(X) == 0:
        return dict(n=0)
    d, c, f = R.split(X)
    def s(Y):
        r = Y['R_net'].to_numpy(float); r = r[np.isfinite(r)]
        if len(r) < 3:
            return dict(n=len(r), mean=np.nan, t=np.nan, wr=np.nan, pf=np.nan)
        u = Y['usd_now'] if 'usd_now' in Y else Y['usd']
        pf = float(u[u > 0].sum() / -u[u < 0].sum()) if (u < 0).any() else np.inf
        return dict(n=len(r), mean=float(r.mean()), t=R.tstat(r), wr=float((u > 0).mean()), pf=pf)
    a, b = s(d), s(c)
    return dict(dev_n=a['n'], dev_meanR=a['mean'], dev_t=a['t'], dev_wr=a['wr'], dev_pf=a['pf'],
                conf_n=b['n'], conf_meanR=b['mean'], conf_t=b['t'], conf_wr=b['wr'], conf_pf=b['pf'])


def sym_grid(sym):
    cache = OUT / 'orb_cells' / f'{sym}.parquet'
    if cache.exists():
        return pd.read_parquet(cache).to_dict('records')
    view = 'futures' if sym in FUT_SYMS else 'stock'
    D = MD.rth(sym)
    rows = []
    for m in MS:
        feat = MD.orb_features(D, m)
        for e, fname, sname, rr in itertools.product(ENTRIES, FILTERS, STOPS, TGTS):
            if e == 3 and sname not in ('range_opp', 'atr_0.25'):
                continue                         # fade uses the break extreme (range_opp) or ATR stops only
            X = one(sym, view, m, e, fname, sname, rr, feat, D)
            r = dict(sym=sym, view=view, m=m, entry=ENTRIES[e], filter=fname, stop=sname, rr=rr)
            r.update(stats_row(X))
            rows.append(r)
    cache.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(cache)
    return rows


def main():
    syms = [s for s in FUT_SYMS + STOCKS if (MD.ROOT / f'{s}.parquet').exists()]
    if len(sys.argv) > 1 and sys.argv[1] == 'cells':
        with ProcessPoolExecutor(4) as ex:
            list(ex.map(sym_grid, syms))
        return
    with ProcessPoolExecutor(4) as ex:
        rows = [r for rr in ex.map(sym_grid, syms) for r in rr]
    T = pd.DataFrame(rows)
    T['dev_p'] = [R.pval(t, n) if n and np.isfinite(t) else 1.0 for t, n in zip(T['dev_t'], T['dev_n'])]
    T['dev_p1'] = np.where(T['dev_meanR'] > 0, T['dev_p'] / 2, 1.0)       # one-sided (edge > 0)
    T['bh_q'] = R.bh(T['dev_p1'].to_numpy())
    # neighbours: one step in range length or target with everything else fixed
    key = lambda r: (r['sym'], r['entry'], r['filter'], r['stop'])
    idx = {(r.sym, r.entry, r.filter, r.stop, r.m, r.rr): r.dev_meanR for r in T.itertuples()}
    nb = []
    for r in T.itertuples():
        vals = []
        mi = MS.index(r.m)
        for j in (mi - 1, mi + 1):
            if 0 <= j < len(MS):
                vals.append(idx.get((r.sym, r.entry, r.filter, r.stop, MS[j], r.rr)))
        ti = TGTS.index(r.rr)
        for j in (ti - 1, ti + 1):
            if 0 <= j < len(TGTS):
                vals.append(idx.get((r.sym, r.entry, r.filter, r.stop, r.m, TGTS[j])))
        vals = [v for v in vals if v is not None and np.isfinite(v)]
        nb.append(float(np.median(vals)) if vals else np.nan)
    T['neighbour_median_dev_R'] = nb
    T['dev_pass_stage1'] = (T['dev_n'] >= 300) & (T['bh_q'] < 0.05) & (T['dev_meanR'] > 0) & (T['neighbour_median_dev_R'] > 0)
    T.to_parquet(OUT / 'orb_grid.parquet')
    # 2x-cost check + random-direction benchmark for stage-1 passers (DEV only decides)
    P = T[T['dev_pass_stage1']].sort_values('dev_t', ascending=False)
    det = []
    for r in P.head(60).itertuples():
        D = MD.rth(r.sym); feat = MD.orb_features(D, r.m)
        e = [k for k, v in ENTRIES.items() if v == r.entry][0]
        X2 = one(r.sym, r.view, r.m, e, r.filter, r.stop, r.rr, feat, D, cost_mult=2.0)
        d2 = X2[X2['date'].values < R.DEV_END]['R_net'].mean()
        X1 = one(r.sym, r.view, r.m, e, r.filter, r.stop, r.rr, feat, D)
        dv = X1[X1['date'].values < R.DEV_END]['R_net'].mean()
        rnd = [one(r.sym, r.view, r.m, e, r.filter, r.stop, r.rr, feat, D, rand=1, seed=s) for s in range(50)]
        rd = np.array([z[z['date'].values < R.DEV_END]['R_net'].mean() for z in rnd])
        det.append(dict(sym=r.sym, m=r.m, entry=r.entry, filter=r.filter, stop=r.stop, rr=r.rr, dev_n=r.dev_n,
                        dev_meanR=r.dev_meanR, dev_t=r.dev_t, bh_q=r.bh_q, dev_meanR_2x=float(d2),
                        rand_dev_meanR_mean=float(rd.mean()), rand_p=float((rd >= dv).mean()),
                        conf_n=r.conf_n, conf_meanR=r.conf_meanR, conf_t=r.conf_t, conf_pf=r.conf_pf,
                        dev_pass=bool(d2 > 0 and (rd >= dv).mean() < 0.05)))
    Dt = pd.DataFrame(det)
    Dt.to_csv(OUT / 'orb_dev_passers.csv', index=False)
    # primary hypotheses
    prim = []
    for sym, m, sname, rr in PRIMARY:
        D = MD.rth(sym); feat = MD.orb_features(D, m)
        X = one(sym, 'futures', m, 0, 'gap', sname, rr, feat, D, first_only=1, last_entry=360)
        r = dict(sym=sym, m=m, stop=sname, rr=rr); r.update(stats_row(X)); r.update(R.summary(X))
        X2 = one(sym, 'futures', m, 0, 'gap', sname, rr, feat, D, first_only=1, last_entry=360, cost_mult=2)
        r['net_usd_2x'] = R.summary(X2)['net_usd']
        prim.append(r)
    pd.DataFrame(prim).to_csv(OUT / 'orb_primary.csv', index=False)
    summ = dict(grid_cells=int(len(T)), instruments=syms, stage1_pass=int(T['dev_pass_stage1'].sum()),
                dev_pass=int(Dt['dev_pass'].sum()) if len(Dt) else 0,
                by_sym_stage1=T.groupby('sym')['dev_pass_stage1'].sum().astype(int).to_dict(),
                median_dev_R_by_entry=T.groupby('entry')['dev_meanR'].median().round(4).to_dict(),
                median_dev_R_by_filter=T.groupby('filter')['dev_meanR'].median().round(4).to_dict(),
                median_dev_R_by_m=T.groupby('m')['dev_meanR'].median().round(4).to_dict(),
                median_dev_R_by_rr=T.groupby('rr')['dev_meanR'].median().round(4).to_dict(),
                median_dev_R_by_stop=T.groupby('stop')['dev_meanR'].median().round(4).to_dict(),
                share_dev_positive=round(float((T['dev_meanR'] > 0).mean()), 3),
                share_conf_positive=round(float((T['conf_meanR'] > 0).mean()), 3))
    json.dump(summ, open(OUT / 'orb_summary.json', 'w'), indent=1, default=str)
    print(json.dumps(summ, indent=1, default=str))
    print(pd.DataFrame(prim)[['sym', 'm', 'stop', 'rr', 'dev_n', 'dev_meanR', 'dev_t', 'conf_n', 'conf_meanR', 'conf_t', 'net_usd', 'net_usd_2x', 'win_rate', 'pf']].to_string())
    if len(Dt):
        print(Dt.head(30).to_string())


if __name__ == '__main__':
    main()
