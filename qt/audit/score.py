"""Scoring for the audit/validation (protocol: qt/audit/PROTOCOL.md). Input: trade rows with variant, date, side,
pts (gross points, + = profit), risk_pts (entry-to-stop distance), cost_pts (round-trip cost in points).
Net R = (pts - cost_pts) / risk_pts. Account curve: fixed fractional risk 0.5% of equity per trade, max 10/day."""
from __future__ import annotations
import math
import numpy as np
import pandas as pd


def pf(x):
    l = -x[x < 0].sum()
    return float(x[x > 0].sum() / l) if l > 0 else float('inf')


def t_p(x):
    """one-sided p of mean > 0 (normal approx of t, n large)."""
    n = len(x)
    if n < 3 or x.std() == 0:
        return 1.0
    t = x.mean() / (x.std(ddof=1) / math.sqrt(n))
    return 0.5 * math.erfc(t / math.sqrt(2))


def holm(ps: dict):
    items = sorted(ps.items(), key=lambda kv: kv[1])
    m, out, run = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def account(g, days, risk=0.005, maxday=10):
    g = g.sort_values(['date', 'entry_m']).groupby('date').head(maxday)
    r = (risk * g['netR']).groupby(g['date']).sum().reindex(days, fill_value=0.0)
    eq = (1 + r).cumprod()
    return r, eq


def stats(g, days, cost_mult=1.0):
    g = g.copy()
    g['netR'] = (g['pts'] - cost_mult * g['cost_pts']) / g['risk_pts']
    g['grossR'] = g['pts'] / g['risk_pts']
    r, eq = account(g, days)
    yrs = max(len(days) / 252, 1e-9)
    by_year = g.groupby(pd.to_datetime(g['date']).dt.year)['netR'].mean()
    return dict(trades=int(len(g)), trades_per_day=round(len(g) / max(len(days), 1), 2),
                win=round(float((g['netR'] > 0).mean()), 3),
                gross_R=round(float(g['grossR'].mean()), 4), cost_R=round(float((g['cost_pts'] / g['risk_pts']).mean() * cost_mult), 4),
                net_R=round(float(g['netR'].mean()), 4), pf=round(pf(g['netR']), 3),
                p=t_p(g['netR'].to_numpy()), years_pos=round(float((by_year > 0).mean()), 3),
                by_year={int(k): round(float(v), 3) for k, v in by_year.items()},
                acct_total=round(float(eq.iloc[-1] - 1), 4), acct_cagr=round(float(eq.iloc[-1] ** (1 / yrs) - 1), 4),
                acct_maxdd=round(float((eq / eq.cummax() - 1).min()), 4))


def score(T, days):
    res, ps = {}, {}
    for v, g in T.groupby('variant'):
        s = stats(g, days)
        s2 = stats(g, days, 2.0)
        s['net_R_2x'] = s2['net_R']
        res[v] = s
        ps[v] = s['p']
    adj = holm(ps)
    for v, s in res.items():
        s['holm_p'] = round(adj[v], 4)
        s['pass'] = bool(s['trades'] >= 200 and s['net_R'] > 0 and s['net_R_2x'] > 0 and s['pf'] >= 1.10
                         and s['years_pos'] >= 0.6 and s['holm_p'] <= 0.05)
    return res


def table(res, cols=('trades', 'trades_per_day', 'win', 'gross_R', 'cost_R', 'net_R', 'net_R_2x', 'pf', 'years_pos',
                     'acct_cagr', 'acct_maxdd', 'holm_p', 'pass')):
    return pd.DataFrame({v: {c: r[c] for c in cols} for v, r in res.items()}).T
