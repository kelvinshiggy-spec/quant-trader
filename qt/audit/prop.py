"""Prop-firm challenge replay for audit trades, reusing qt/daytrade/prop_sim.run_account and its RULES
(Topstep / Lucid, secondary-source rules; verify on the firm's site). Every challenge starts on a real trading day
of the window and replays the real sequence of days; baseline = same trades with random direction (coin flip)."""
from __future__ import annotations
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.prop_sim import run_account, RULES, CHALLENGE_DAYS

ETF_MULT = {'SPY': 50.0, 'QQQ': 82.0, 'GLD': 109.0}   # $ per 1.00 ETF move for one micro (MES/MNQ/MGC)
MICRO_COMM_RT = 1.24


def micro_pnl(T):
    """$ risk and $ net P&L per micro contract for each trade."""
    T = T.copy()
    if 'pv' in T and T['pv'].notna().all():
        mult = T['pv']
        extra = 0.0                                  # commission already inside cost_pts
    else:
        mult = T['sym'].map(ETF_MULT)
        extra = MICRO_COMM_RT
    T['risk_usd'] = T['risk_pts'] * mult
    T['pnl_usd'] = (T['pts'] - T['cost_pts']) * mult - extra
    return T.dropna(subset=['risk_usd'])


def replay(T, days, firm='Topstep', size=50, frac=0.10, coin=False, seed=3):
    rule = RULES[firm][size]
    risk_usd = round(rule[1] * frac)
    g = {d: (x['risk_usd'].to_numpy(), x['pnl_usd'].to_numpy()) for d, x in T.sort_values(['date', 'entry_m']).groupby('date')}
    e = (np.zeros(0), np.zeros(0))
    L = [g.get(d, e) for d in days]
    rng = np.random.default_rng(seed)
    out = []
    for s in range(0, len(L) - CHALLENGE_DAYS // 2):
        seq = L[s:]
        flip = [rng.choice([-1, 1], len(r)) for r, _ in seq[:CHALLENGE_DAYS + 5]] + [np.ones(len(r)) for r, _ in seq[CHALLENGE_DAYS + 5:]] if coin else None
        st, nd, dd = run_account(seq, risk_usd, rule, flip=flip)
        out.append(st)
    s = pd.Series(out)
    return dict(firm=firm, size=size, risk_usd=risk_usd, coin=coin, n=len(s), pass_rate=round(float((s == 'pass').mean()), 3),
                fail_rate=round(float((s == 'fail').mean()), 3))


def prop_table(T, days, variants):
    rows = []
    for v in variants:
        g = micro_pnl(T[T['variant'] == v])
        for size in (50, 100, 150):
            for coin in (False, True):
                r = replay(g, days, size=size, coin=coin)
                r['variant'] = v
                rows.append(r)
    return pd.DataFrame(rows)
