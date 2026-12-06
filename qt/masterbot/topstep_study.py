"""Topstep 50K / 100K / 150K grid for a trade list (Track A / B / C), sizing grid, bootstrap CI, random-direction
benchmark, DLL variant, dollars-of-the-day sensitivity.  Used by qt.masterbot.tracks."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import topstep_sim as TS

FIXED = [1, 2, 3, 4, 5]
USD = [25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000]
MLL = [0.10, 0.15, 0.20, 0.25, 0.35, 0.50]
SIZES = ['50K', '100K', '150K']


def grid(X: pd.DataFrame, days, start='2017-01-01') -> pd.DataFrame:
    A = TS.prepare(X, days)
    rows = []
    for size in SIZES:
        for sz in [('fixed', n) for n in FIXED] + [('usd', u) for u in USD] + [('mll', f) for f in MLL]:
            r = TS.simulate(A, size, sz, start_from=start)
            r['sizing'] = f'{sz[0]}:{sz[1]}'
            r['skipped_trade_share'] = skipped(X, sz)
            rows.append(r)
    return pd.DataFrame(rows)


def skipped(X, sz):
    if sz[0] == 'usd':
        return round(float((X['risk_usd_now'] > sz[1]).mean()), 3)
    return 0.0


def rank(G: pd.DataFrame) -> pd.DataFrame:
    """Sustainable ranking: EV per attempt after fees, then funded survival at 120 days, then pass rate."""
    G = G.copy()
    G['score'] = G['ev_per_attempt'].fillna(-1e9) + 2000 * G['funded_survival_120d'].fillna(0)
    return G.sort_values('score', ascending=False)


def robustness(X: pd.DataFrame, days, size: str, sz, n_boot=100, n_rand=100, seed=7, start='2017-01-01') -> dict:
    rng = np.random.default_rng(seed)
    bp, bs, be = [], [], []
    for _ in range(n_boot):
        B = TS.block_boot(X, days, rng)
        r = TS.simulate(TS.prepare(B, days), size, sz, start_from=start, step=5)
        bp.append(r.get('pass_rate', np.nan)); bs.append(r.get('funded_survival_120d') or np.nan); be.append(r.get('ev_per_attempt', np.nan))
    rp = []
    for _ in range(n_rand):
        F = TS.flip(X, rng)
        rp.append(TS.simulate(TS.prepare(F, days), size, sz, start_from=start, step=5).get('pass_rate', np.nan))
    base = TS.simulate(TS.prepare(X, days), size, sz, start_from=start)
    q = lambda a: [round(float(np.nanquantile(a, 0.05)), 3), round(float(np.nanquantile(a, 0.95)), 3)]
    dl = TS.simulate(TS.prepare(X, days, pnl='usd', risk='risk_usd', mae='mae_usd'), size, sz, start_from=start)
    dll = TS.simulate(TS.prepare(X, days), size, sz, start_from=start, dll=TS.plan(size)['eval']['mdd'] / 2)
    return dict(size=size, sizing=f'{sz[0]}:{sz[1]}', pass_rate=base['pass_rate'], pass_ci90=q(bp),
                survival_120d=base.get('funded_survival_120d'), survival_ci90=q(np.array(bs, float)),
                ev=base['ev_per_attempt'], ev_ci90=q(np.array(be, float)),
                random_pass_mean=round(float(np.nanmean(rp)), 3), random_pass_p95=round(float(np.nanquantile(rp, 0.95)), 3),
                random_p=float(np.mean(np.array(rp) >= base['pass_rate'])),
                dollars_of_the_day_pass=dl.get('pass_rate'), dollars_of_the_day_ev=dl.get('ev_per_attempt'),
                with_dll_half_mll_pass=dll.get('pass_rate'), with_dll_ev=dll.get('ev_per_attempt'),
                with_dll_survival_120d=dll.get('funded_survival_120d'))
