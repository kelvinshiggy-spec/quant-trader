"""Grid runner for the ICT sweep study.

    python -m qt.ictsweep.run build       # signals + outcomes for 1/3/5-minute entries (cached under data/ictsweep)
    python -m qt.ictsweep.run grid        # IS + OOS stats for all 1,890 configs (holdout NOT computed)
    python -m qt.ictsweep.run select      # writes selection.json (frozen list) per PROTOCOL.md
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as SS

from . import engine as E
from . import sim as S

OUT = Path('data/ictsweep')
IS = ('2016-03-01', '2020-12-31')
OOS = ('2021-01-01', '2022-12-31')
HOLD = ('2023-01-01', '2026-12-18')
TFS = (1, 3, 5)
MODELS = {  # name: (base type index, needs HTF)
    'M1 sweep+FVG': (0, False), 'M2 sweep+IFVG': (1, False), 'M3 sweep+CISD': (2, False),
    'M4 sweep+MSS': (3, False), 'M5 sweep+HTF FVG+IFVG': (1, True), 'M6 sweep+HTF FVG+CISD': (2, True),
    'M7 full confluence': (4, True),
}
SESS = {'NY AM': (570, 720), 'NY PM': (810, 945), 'NY all': (570, 945)}
REPORT_SESS = {'NY AM': (570, 720), 'lunch': (720, 810), 'NY PM': (810, 945)}
_CACHE: dict = {}


def load_B():
    if 'B' not in _CACHE:
        _CACHE['B'] = S.prepare(E.load_qqq())
    return _CACHE['B']


def build(p=E.DEFAULT, tag=''):
    B = load_B()
    L = S.build_levels(B, p)
    for tf in TFS:
        X = S.signals(B, tf, L, p)
        R = S.outcomes(B, X, p)
        X['date'] = pd.to_datetime(pd.Series(B['days'])[X['day'].to_numpy()].to_numpy())
        X.to_parquet(OUT / f'sig{tag}_tf{tf}.parquet')
        np.savez_compressed(OUT / f'out{tag}_tf{tf}.npz', **R)
        print('tf', tf, 'signals', len(X), flush=True)


def load(tf, tag=''):
    k = (tf, tag)
    if k not in _CACHE:
        X = pd.read_parquet(OUT / f'sig{tag}_tf{tf}.parquet')
        R = dict(np.load(OUT / f'out{tag}_tf{tf}.npz'))
        _CACHE[k] = (X, R)
    return _CACHE[k]


def sessions_in(a, b):
    B = load_B()
    d = pd.to_datetime(pd.Series(B['days']))
    return int(((d >= a) & (d <= b)).sum())


def trades(tf, model, sess, xi, tag='', htf_bits=7, sess_win=None):
    """Kept trades (one position at a time) for a config, all dates. Returns DataFrame."""
    X, R = load(tf, tag)
    bt, need = MODELS[model]
    a, b = sess_win or SESS[sess]
    sel = (X['base'].to_numpy() == bt) & (X['emin'].to_numpy() >= a) & (X['emin'].to_numpy() < b)
    if need:
        sel &= (X['htf'].to_numpy() & htf_bits) > 0
    sel &= np.isfinite(R['usd'][:, xi])
    keep = S.one_position(X['eidx'].to_numpy(), R['xidx'][:, xi], sel)
    T = X.loc[keep, ['date', 'dir', 'eidx', 'emin', 'smin', 'ltyp', 'htf', 'lvl', 'ext', 'day']].copy()
    for k in ('usd', 'mae', 'risk', 'R', 'xidx', 'why'):
        T[k] = R[k][keep, xi]
    return T


def stats(T, a, b, nsess=None):
    T = T[(T['date'] >= a) & (T['date'] <= b)]
    n = len(T)
    nsess = nsess or sessions_in(a, b)
    if n < 2:
        return dict(n=n, per_day=n / max(nsess, 1), mean=np.nan, win=np.nan, pf=np.nan, t=np.nan, p=np.nan,
                    total=float(T['usd'].sum()) if n else 0.0, maxdd=np.nan, sharpe=np.nan, meanR=np.nan)
    u = T['usd'].to_numpy()
    dly = T.groupby('date')['usd'].sum().to_numpy()
    sd = dly.std(ddof=1)
    t = dly.mean() / sd * math.sqrt(len(dly)) if sd > 0 else 0.0
    p = float(SS.t.sf(t, len(dly) - 1))
    eq = np.cumsum(u); dd = float((np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq).max())
    pos, neg = u[u > 0].sum(), -u[u < 0].sum()
    full = np.zeros(nsess); full[:len(dly)] = dly
    sh = full.mean() / full.std(ddof=1) * math.sqrt(252) if full.std() > 0 else 0.0
    return dict(n=n, per_day=n / nsess, mean=float(u.mean()), win=float((u > 0).mean()),
                pf=float(pos / neg) if neg > 0 else np.inf, t=float(t), p=p, total=float(u.sum()), maxdd=dd,
                sharpe=float(sh), meanR=float(T['R'].mean()))


def configs():
    for tf in TFS:
        for m in MODELS:
            for s in SESS:
                for xi in range(len(S.EXITS)):
                    yield tf, m, s, xi


def grid(tag='', periods=(('is', IS), ('oos', OOS))):
    rows = []
    ns = {lab: sessions_in(*per) for lab, per in periods}
    for tf, m, s, xi in configs():
        T = trades(tf, m, s, xi, tag)
        r = dict(tf=tf, model=m, sess=s, xi=xi, exit=S.exit_name(xi))
        for lab, per in periods:
            for k, v in stats(T, *per, nsess=ns[lab]).items():
                r[f'{lab}_{k}'] = v
        rows.append(r)
    G = pd.DataFrame(rows)
    G.to_csv(OUT / f'grid{tag}.csv', index=False)
    return G


def bh(p, q=0.10):
    p = np.asarray(p, float); n = len(p)
    o = np.argsort(p); ranked = p[o]
    thr = q * (np.arange(1, n + 1)) / n
    ok = ranked <= thr
    k = np.flatnonzero(ok).max() + 1 if ok.any() else 0
    out = np.zeros(n, bool); out[o[:k]] = True
    return out


def select():
    G = pd.read_csv(OUT / 'grid.csv')
    p = G['is_p'].fillna(1.0).to_numpy()
    G['bh'] = bh(p, 0.10)
    G['is_rule'] = (G['is_n'] >= 150) & (G['is_mean'] > 0) & (G['is_pf'] >= 1.10) & (G['is_t'] >= 2.0) & G['bh']
    G['oos_rule'] = (G['oos_mean'] > 0) & (G['oos_pf'] >= 1.05)
    Q = G[G['is_rule'] & G['oos_rule']].sort_values('is_t', ascending=False)
    qualified = len(Q) > 0
    if qualified:
        F = Q.head(5)
    else:
        F = G[G['is_n'] >= 150].sort_values('is_t', ascending=False).head(5)
    sel = dict(written='before any holdout number', qualified=bool(qualified),
               n_configs=int(len(G)), n_is_rule=int(G['is_rule'].sum()), n_bh=int(G['bh'].sum()),
               n_is_and_oos=int(len(Q)),
               frozen=[dict(tf=int(r.tf), model=r.model, sess=r.sess, xi=int(r.xi), exit=r.exit,
                            is_t=float(r.is_t), is_mean=float(r.is_mean), is_n=int(r.is_n),
                            oos_mean=float(r.oos_mean), oos_n=int(r.oos_n)) for r in F.itertuples()])
    (OUT / 'selection.json').write_text(json.dumps(sel, indent=1))
    G.to_csv(OUT / 'grid.csv', index=False)
    return sel


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'build':
        OUT.mkdir(parents=True, exist_ok=True); build()
    elif cmd == 'grid':
        G = grid(); print(len(G))
    elif cmd == 'select':
        print(json.dumps(select(), indent=1))
