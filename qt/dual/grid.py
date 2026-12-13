"""T1: ORB grid on QQQ (MNQ proxy) and SPY (MES proxy) with exit management, stored as per-year sufficient statistics
(so any period / walk-forward window can be scored without re-running).  python -m qt.dual.grid

Per cell and calendar year, for 1x and 2x costs: n, sum R, sum R^2, sum $ (today's contract value), gross win $,
gross loss $. R = net R per trade (qt/masterbot/research.frame definition)."""
from __future__ import annotations

import itertools
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from qt.masterbot import data as MD
from qt.masterbot import engine as E
from qt.masterbot import research as R
from qt.masterbot.orb_study import ENTRIES, FILTERS, STOPS, TGTS, MS

OUT = Path('data/dual')
SYMS = ['QQQ', 'SPY']
EXITS = {'none': {}, 'be1': dict(be_k=1.0), 'trail1': dict(trail_k=1.0), 'tex14': dict(tex=270),
         'partial1': dict(partial=1.0)}
YEARS = list(range(2016, 2027))


def cells():
    for m, e, fname, sname, rr, x in itertools.product(MS, ENTRIES, FILTERS, STOPS, TGTS, EXITS):
        if e == 3 and sname not in ('range_opp', 'atr_0.25'):
            continue
        yield m, e, fname, sname, rr, x


def kernel_R(D, sym, feat, m, e, fname, sname, rr, x, cost_mult=1.0, last_entry=150):
    """Fast path: engine kernel -> (session index, side, eb, R_net, usd_now) arrays."""
    hs, tk, comm = R.cost(sym, 'futures')
    sm, sk = STOPS[sname]
    kw = dict(m=m, entry=e, filter=FILTERS[fname], stop_mode=sm, stop_k=sk, rr=rr, last_entry=last_entry)
    kw.update(EXITS[x])
    P = E.orb_params(**kw)
    n = len(D['days'])
    T = E.orb_kernel(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['prev_ref'], D['ok'], np.full(n, 2, np.int64),
                     np.nan_to_num(D['atr']), feat, P, hs * cost_mult, tk * cost_mult, 0)
    f = R.FUT[sym]; usd = f['ratio'] * f['usd_pt']; last = float(D['c'][-1, -1]); c = comm * cost_mult
    s = T[:, E.F_SESS].astype(int)
    sc = last / T[:, E.F_EP]
    u = T[:, E.F_PNL] * usd * sc - c
    ru = T[:, E.F_RISK] * usd * sc + c
    r = np.where(ru > c, u / ru, np.nan)
    return s, T[:, E.F_SIDE], T[:, E.F_EB], r, u


def sym_grid(job):
    sym, mm = job
    p = OUT / 'cells' / f'{sym}_{mm}.parquet'
    if p.exists():
        return pd.read_parquet(p)
    D = MD.rth(sym)
    yr = pd.to_datetime(pd.Series(D['days'])).dt.year.to_numpy()
    rows = []
    feats = {mm: MD.orb_features(D, mm)}
    for m, e, fname, sname, rr, x in cells():
        if m != mm:
            continue
        row = dict(sym=sym, m=m, entry=ENTRIES[e], filter=fname, stop=sname, rr=rr, exit=x)
        for cm, tag in ((1.0, ''), (2.0, '2x_')):
            s, side, eb, r, u = kernel_R(D, sym, feats[m], m, e, fname, sname, rr, x, cost_mult=cm)
            ok = np.isfinite(r)
            y = yr[s]
            for Y in YEARS:
                k = ok & (y == Y)
                rk = r[k]; uk = u[k]
                row[f'{tag}n_{Y}'] = int(k.sum())
                row[f'{tag}sr_{Y}'] = float(rk.sum())
                if not tag:
                    row[f'sr2_{Y}'] = float((rk ** 2).sum())
                    row[f'su_{Y}'] = float(uk.sum())
                    row[f'gw_{Y}'] = float(uk[uk > 0].sum())
                    row[f'gl_{Y}'] = float(-uk[uk < 0].sum())
        rows.append(row)
    T = pd.DataFrame(rows)
    p.parent.mkdir(parents=True, exist_ok=True)
    T.to_parquet(p)
    return T


def period(T: pd.DataFrame, years, tag='') -> pd.DataFrame:
    """n, mean R, t, PF, $ over a set of calendar years from the sufficient statistics."""
    n = sum(T[f'{tag}n_{y}'] for y in years).astype(float)
    sr = sum(T[f'{tag}sr_{y}'] for y in years)
    out = pd.DataFrame(index=T.index)
    out['n'] = n
    out['meanR'] = sr / n.replace(0, np.nan)
    if not tag:
        sr2 = sum(T[f'sr2_{y}'] for y in years)
        var = (sr2 - n * out['meanR'] ** 2) / (n - 1).replace(0, np.nan)
        out['t'] = out['meanR'] / np.sqrt(var / n.replace(0, np.nan))
        gw = sum(T[f'gw_{y}'] for y in years); gl = sum(T[f'gl_{y}'] for y in years)
        out['pf'] = gw / gl.replace(0, np.nan)
        out['usd'] = sum(T[f'su_{y}'] for y in years)
    return out


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(s, m) for s in SYMS for m in MS]
    with ProcessPoolExecutor(4) as ex:
        Ts = list(ex.map(sym_grid, jobs))
    T = pd.concat(Ts, ignore_index=True)
    T.to_parquet(OUT / 'grid.parquet')
    print(len(T), flush=True)


def load() -> pd.DataFrame:
    return pd.read_parquet(OUT / 'grid.parquet')
