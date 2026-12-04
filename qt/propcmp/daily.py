"""Daily P&L series of the FROZEN Improved Noise Area champion, rebuilt from its saved trade log
(master-2026-12-02/champion_trade_log_2016_2026.csv). No signals are recomputed: this only aggregates
the frozen trades into per-day net $ P&L (1 MNQ), intraday worst/best path, on the full NYSE calendar
(days with no trade count as days that pass). Then it rescales history to today's volatility the same way
qt/master/validate.py does (P / trailing-20-trade-day sigma x sigma now)."""
from __future__ import annotations
import datetime as dt
import numpy as np, pandas as pd

USD, COMM = 82.0, 1.24          # QQQ points -> MNQ dollars, commission per round trip (qt/propsys/sim.py)
HS = 0.125 / 41.0               # half spread in QQQ points (qt/master/engine.py INST)
LOG = '/mnt/project-files/quant-trader/master-2026-12-02/champion_trade_log_2016_2026.csv'


def _easter(y):
    a = y % 19; b, c = divmod(y, 100); d, e = divmod(b, 4); f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30; i, k = divmod(c, 4); l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451; mo = (h + l - 7 * m + 114) // 31; da = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(y, mo, da)


def _nth(y, m, wd, n):
    d = dt.date(y, m, 1); d += dt.timedelta((wd - d.weekday()) % 7); return d + dt.timedelta(7 * (n - 1))


def _last(y, m, wd):
    d = dt.date(y, m + 1, 1) - dt.timedelta(1) if m < 12 else dt.date(y, 12, 31)
    return d - dt.timedelta((d.weekday() - wd) % 7)


def _obs(d):
    return d - dt.timedelta(1) if d.weekday() == 5 else (d + dt.timedelta(1) if d.weekday() == 6 else d)


def nyse_full_days(start, end):
    hol, half = set(), set()
    for y in range(start.year, end.year + 1):
        hol |= {_obs(dt.date(y, 1, 1)), _nth(y, 1, 0, 3), _nth(y, 2, 0, 3), _easter(y) - dt.timedelta(2),
                _last(y, 5, 0), _obs(dt.date(y, 7, 4)), _nth(y, 9, 0, 1), _nth(y, 11, 3, 4), _obs(dt.date(y, 12, 25))}
        if y >= 2022:
            hol.add(_obs(dt.date(y, 6, 19)))
        tg = _nth(y, 11, 3, 4); half |= {tg + dt.timedelta(1), dt.date(y, 12, 24), dt.date(y, 7, 3)}
    hol |= {dt.date(2018, 12, 5), dt.date(2025, 1, 9)}
    days = pd.bdate_range(start, end).date
    return [d for d in days if d not in hol and d not in half]


def build(sigma_now=None):
    T = pd.read_csv(LOG, parse_dates=['date'])
    T['date'] = T['date'].dt.date
    days = sorted(set(nyse_full_days(dt.date(2016, 1, 22), T['date'].max())) | set(T['date']))
    P = dict.fromkeys(days, 0.0); W = dict.fromkeys(days, 0.0); B = dict.fromkeys(days, 0.0); L = dict.fromkeys(days, 0)
    cost = 2 * HS * USD + COMM
    for d, g in T.sort_values(['date', 'entry_m']).groupby('date'):
        cum = 0.0; wmin = 0.0; wmax = 0.0
        for r in g.itertuples():
            wmin = min(wmin, cum + r.mae * USD - cost); wmax = max(wmax, cum + r.mfe * USD - cost)
            cum += r.usd
        P[d] = cum; W[d] = min(wmin, cum); B[d] = max(wmax, cum); L[d] = len(g)
    S = pd.DataFrame(dict(date=days, P=[P[d] for d in days], W=[W[d] for d in days], B=[B[d] for d in days],
                          legs=[L[d] for d in days]))
    tr = S['P'][S['legs'] > 0]
    U = tr.rolling(20, min_periods=10).std().shift(1).reindex(S.index).ffill()
    S['U'] = U
    S = S[np.isfinite(S['U']) & (S['U'] > 0)].reset_index(drop=True)
    sig = float(sigma_now or S['U'].iloc[-1])
    for k in ('P', 'W', 'B'):
        S[k + 'n'] = S[k] / S['U'] * sig        # today's-volatility dollars per 1 MNQ
    S.attrs['sigma_now'] = sig
    return S


if __name__ == '__main__':
    S = build(646.0)
    print(len(S), S['date'].min(), S['date'].max(), 'trade days', int((S['legs'] > 0).sum()), 'U last', round(S['U'].iloc[-1], 1))
    print('mean $/day (today vol)', round(S['Pn'].mean(), 1), 'sd', round(S['Pn'].std(), 1))
