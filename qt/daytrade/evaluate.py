"""Run every variant on every scanner universe over the full history, then apply the PROTOCOL.md pass rules.
python -m qt.daytrade.evaluate run      -> data/dt/eval/trades_<universe>.parquet (parallel by month)
python -m qt.daytrade.evaluate score    -> data/dt/eval/scores.json
"""
from __future__ import annotations
import datetime as dt
import json
import sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from .fetch import ROOT
from .orb import orb_trades
from .setups import run_setups
from . import etf_mom

DEV_END = dt.date(2026, 6, 24)
TEST_START = dt.date(2026, 6, 25)
OUT = ROOT / 'eval'
UNIVERSES = {'all': 'picks.parquet', '200m': 'picks_200m.parquet', '1b': 'picks_1b.parquet'}
ORB_STOPS = (0.10, 0.25, 0.50)


def _month(args):
    uni, ym = args
    P = pd.read_parquet(ROOT / UNIVERSES[uni])
    pf = pd.read_parquet(ROOT / 'prefilter.parquet')[['symbol', 'date', 'prev_h', 'prev_l']]
    P = P.drop(columns=[c for c in ('prev_h', 'prev_l') if c in P.columns]).merge(pf, on=['symbol', 'date'], how='left')
    P = P[pd.to_datetime(P['date']).dt.strftime('%Y-%m') == ym].sort_values(['date', 'relvol'], ascending=[True, False])
    if P.empty:
        return pd.DataFrame()
    out = [run_setups(P)]
    for st in ORB_STOPS:
        t = orb_trades(P, n_min=5, stop_atr=st)
        if len(t):
            out.append(t.assign(setup=f'orb5|stop={st}'))
    T = pd.concat([t for t in out if len(t)], ignore_index=True)
    T['universe'] = uni
    return T


def run(workers=4):
    OUT.mkdir(parents=True, exist_ok=True)
    for uni, f in UNIVERSES.items():
        P = pd.read_parquet(ROOT / f)
        months = sorted(pd.to_datetime(P['date']).dt.strftime('%Y-%m').unique())
        with ProcessPoolExecutor(workers) as ex:
            parts = list(ex.map(_month, [(uni, m) for m in months]))
        T = pd.concat([p for p in parts if len(p)], ignore_index=True)
        T.to_parquet(OUT / f'trades_{uni}.parquet')
        print(uni, len(T), flush=True)
    etf_mom.fetch()
    E = pd.concat([etf_mom.run(s) for s in etf_mom.ETFS], ignore_index=True)
    E['universe'] = 'etf'
    E.to_parquet(OUT / 'trades_etf.parquet')
    print('etf', len(E))


def boot_p(daily: np.ndarray, n=4000, seed=7) -> float:
    """one-sided p for mean daily return > 0 (bootstrap of the demeaned series)."""
    if len(daily) < 10:
        return 1.0
    rng = np.random.default_rng(seed)
    m = daily.mean()
    z = daily - m
    bs = rng.choice(z, size=(n, len(z)), replace=True).mean(1)
    return float((bs >= m).mean())


def holm(ps: dict) -> dict:
    items = sorted(ps.items(), key=lambda kv: kv[1])
    k, out, run_max = len(items), {}, 0.0
    for i, (name, p) in enumerate(items):
        run_max = max(run_max, min(1.0, (k - i) * p))
        out[name] = run_max
    return out


def describe(g):
    w, l = g['ret'][g['ret'] > 0], g['ret'][g['ret'] < 0]
    return dict(trades=int(len(g)), mean_bps=float(g['ret'].mean() * 1e4), win=float((g['ret'] > 0).mean()),
                pf=float(w.sum() / -l.sum()) if len(l) else None,
                mean_bps_2x=float(g['ret_2x'].mean() * 1e4) if 'ret_2x' in g else None,
                mean_bps_real=float(g['ret_real'].mean() * 1e4) if 'ret_real' in g else None)
