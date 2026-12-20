"""Grid over every pre-registered config on IS and OOS only, Benjamini-Hochberg, and the frozen selection
(written to qt/extalgo/selection.json before any holdout number is computed).

    python -m qt.extalgo.run grid      # IS + OOS stats -> data/extalgo/grid_is_oos.csv
    python -m qt.extalgo.run select    # -> qt/extalgo/selection.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.stats as SS

from . import bars as BR
from . import families as F

OUT = BR.OUT
IS = ('2016-03-01', '2020-12-31')
OOS = ('2021-01-01', '2022-12-31')
HOLD = ('2023-01-01', '2026-12-18')
SEL = Path(__file__).with_name('selection.json')


def n_sessions(a, b):
    d = BR.minutes()['days']
    return int(((d >= a) & (d <= b)).sum())


def stats(T, a, b) -> dict:
    T = T[(T['date'] >= a) & (T['date'] <= b)]
    n = len(T)
    ns = n_sessions(a, b)
    if n < 2:
        return dict(n=n, per_day=n / max(ns, 1), mean=np.nan, win=np.nan, pf=np.nan, t=np.nan, p=np.nan,
                    total=float(T['usd'].sum()) if n else 0.0, maxdd=np.nan, sharpe=np.nan)
    u = T['usd'].to_numpy()
    dly = T.groupby('date')['usd'].sum().to_numpy()
    s = dly.std(ddof=1)
    t = dly.mean() / s * math.sqrt(len(dly)) if s > 0 else 0.0
    eq = np.cumsum(T.groupby('date')['usd'].sum().to_numpy())
    dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    pos, neg = u[u > 0].sum(), -u[u < 0].sum()
    full = np.zeros(ns); full[:len(dly)] = dly
    sh = full.mean() / full.std(ddof=1) * math.sqrt(252) if full.std() > 0 else 0.0
    return dict(n=n, per_day=n / ns, mean=float(u.mean()), win=float((u > 0).mean()),
                pf=float(pos / neg) if neg > 0 else np.inf, t=float(t), p=float(SS.t.sf(t, len(dly) - 1)),
                total=float(u.sum()), maxdd=dd, sharpe=float(sh))


def bh(p, q=0.10):
    p = np.asarray(p, float); m = len(p)
    o = np.argsort(np.nan_to_num(p, nan=1.0))
    ok = np.zeros(m, bool)
    thr = q * np.arange(1, m + 1) / m
    below = np.flatnonzero(np.nan_to_num(p[o], nan=1.0) <= thr)
    if len(below):
        ok[o[:below.max() + 1]] = True
    return ok


def grid():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    C = F.configs()
    for i, c in enumerate(C):
        T = F.bar_trades(c)
        r = dict(id=c['id'], fam=c['fam'], label=F.label(c))
        for lab, per in (('is', IS), ('oos', OOS)):
            r.update({f'{lab}_{k}': v for k, v in stats(T, *per).items()})
        rows.append(r)
        if i % 100 == 0:
            print(i, r['label'], round(r['is_mean'], 1), round(r['is_t'], 2), flush=True)
    G = pd.DataFrame(rows)
    G['is_bh'] = bh(G['is_p'].to_numpy())
    G['is_rule'] = ((G['is_n'] >= 150) & (G['is_mean'] > 0) & (G['is_pf'] >= 1.10) & (G['is_t'] >= 2.0) & G['is_bh'])
    G['oos_rule'] = (G['oos_mean'] > 0) & (G['oos_pf'] >= 1.05)
    G.to_csv(OUT / 'grid_is_oos.csv', index=False)
    return G


def select():
    G = pd.read_csv(OUT / 'grid_is_oos.csv')
    C = {c['id']: c for c in F.configs()}
    Q = G[G['is_rule'] & G['oos_rule']].sort_values('is_t', ascending=False)
    frozen = Q.groupby('fam').head(1).head(10)
    qualified = len(frozen) > 0
    if not qualified:
        frozen = G[(G['is_n'] >= 150)].sort_values('is_t', ascending=False).groupby('fam').head(1).head(5)
    sel = dict(written='2026-12-19', qualified=bool(qualified),
               n_configs=int(len(G)), n_is_rule=int(G['is_rule'].sum()), n_is_bh=int(G['is_bh'].sum()),
               n_is_and_oos=int((G['is_rule'] & G['oos_rule']).sum()),
               by_family={f: dict(n=int((G.fam == f).sum()), is_rule=int(G[G.fam == f]['is_rule'].sum()),
                                  is_oos=int((G[G.fam == f]['is_rule'] & G[G.fam == f]['oos_rule']).sum()),
                                  best_is_t=float(G[G.fam == f]['is_t'].max()))
                          for f in F.FAMILY_NAMES},
               frozen=[dict(C[int(i)], label=l, is_t=float(t), is_mean=float(m), oos_mean=float(om))
                       for i, l, t, m, om in frozen[['id', 'label', 'is_t', 'is_mean', 'oos_mean']].itertuples(index=False)])
    SEL.write_text(json.dumps(sel, indent=1, default=float))
    return sel


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'grid'
    if cmd == 'grid':
        G = grid()
        print('IS rule', int(G['is_rule'].sum()), 'IS+OOS', int((G['is_rule'] & G['oos_rule']).sum()))
    else:
        print(json.dumps(select(), indent=1, default=float))
