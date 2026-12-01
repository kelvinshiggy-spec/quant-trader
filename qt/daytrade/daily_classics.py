"""Published daily ETF strategies with their published parameters (no tuning), owner request 2026-12-01 21:10 UTC
("rank by profitability and consistency, not account size"). Sources: Connors & Alvarez RSI(2) (2008); Pagonidis
IBS mean reversion (2013); turn-of-the-month (Ariel 1987, Lakonishok & Smidt 1988); overnight drift (Cliff,
Cooper & Gulen 2008). Costs: 2.5 bps per side (half-spread + slippage), stress at 2x. DEV 2016-2022, TEST 2023+.
Daily SIP bars, dividend-adjusted."""
from __future__ import annotations
import sys
import numpy as np, pandas as pd
from .fetch import get_bars, ROOT

SYMS = ['SPY', 'QQQ', 'IWM', 'DIA', 'XLK', 'XLF', 'XLE', 'XLV', 'XLY', 'XLP', 'XLU', 'XLI', 'XLB', 'GLD', 'TLT']
COST = 2.5e-4


def data():
    p = ROOT / 'etf_daily.parquet'
    if p.exists():
        return pd.read_parquet(p)
    D = get_bars(SYMS, '1Day', '2015-06-01T00:00:00Z', '2026-11-30T23:59:00Z', adjustment='all')
    D['date'] = pd.to_datetime(D['t']).dt.tz_convert('America/New_York').dt.date
    D.to_parquet(p)
    return D


def rsi(c, n=2):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def trades_for(g):
    g = g.sort_values('date').reset_index(drop=True)
    c, o, h, l = g['c'], g['o'], g['h'], g['l']
    out = []
    # RSI2: close > SMA200 and RSI2 < 10 -> buy close; exit at close when close > SMA5
    s200, s5, r2 = c.rolling(200).mean(), c.rolling(5).mean(), rsi(c)
    i = 200
    while i < len(g) - 1:
        if c[i] > s200[i] and r2[i] < 10:
            j = i + 1
            while j < len(g) - 1 and c[j] <= s5[j]:
                j += 1
            out.append(('RSI2', g['date'][i], c[j] / c[i] - 1, j - i)); i = j + 1; continue
        i += 1
    # IBS: IBS < 0.2 -> buy close, sell next close
    ibs = (c - l) / (h - l).replace(0, np.nan)
    for i in range(1, len(g) - 1):
        if ibs[i] < 0.2:
            out.append(('IBS<0.2', g['date'][i], c[i + 1] / c[i] - 1, 1))
    # IBS with trend filter
    for i in range(200, len(g) - 1):
        if ibs[i] < 0.2 and c[i] > s200[i]:
            out.append(('IBS<0.2+SMA200', g['date'][i], c[i + 1] / c[i] - 1, 1))
    # Turn of month: buy close of the last trading day before the final 1, hold through 3rd trading day
    dt = pd.to_datetime(g['date']); ym = dt.dt.to_period('M')
    first = ym != ym.shift(1)
    idx_first = np.where(first)[0]
    for k in idx_first:
        b, e = k - 2, k + 2
        if b >= 0 and e < len(g):
            out.append(('TurnOfMonth', g['date'][b], c[e] / c[b] - 1, e - b))
    # Overnight: buy close, sell next open
    for i in range(len(g) - 1):
        out.append(('Overnight', g['date'][i], o[i + 1] / c[i] - 1, 0))
    return out


def main():
    D = data()
    rows = []
    for s, g in D.groupby('symbol'):
        for name, d, r, hold in trades_for(g):
            rows.append((name, s, d, r, hold))
    T = pd.DataFrame(rows, columns=['strat', 'symbol', 'date', 'gross', 'hold'])
    T['date'] = pd.to_datetime(T['date'])
    T['net'] = T['gross'] - 2 * COST
    T['net2x'] = T['gross'] - 4 * COST
    T.to_parquet(ROOT / 'daily_classics_trades.parquet')
    res = []
    for (st, grp), x in T.assign(grp=np.where(T['symbol'].isin(['SPY', 'QQQ', 'IWM', 'DIA']), 'index4', 'sector+bond')).groupby(['strat', 'grp']):
        r = dict(strat=st, grp=grp)
        for per, m in (('dev', x['date'] < '2023-01-01'), ('test', x['date'] >= '2023-01-01'), ('last90', x['date'] >= '2026-07-20')):
            y = x[m]
            if len(y) == 0:
                continue
            w, lo = y['net'][y['net'] > 0].sum(), -y['net'][y['net'] < 0].sum()
            yr = y.groupby(y['date'].dt.year)['net'].sum()
            r.update({f'{per}_n': len(y), f'{per}_bps': round(y['net'].mean() * 1e4, 1), f'{per}_bps2x': round(y['net2x'].mean() * 1e4, 1),
                      f'{per}_pf': round(w / lo, 2) if lo > 0 else 99, f'{per}_win': round((y['net'] > 0).mean(), 2),
                      f'{per}_t': round(y['net'].mean() / y['net'].std() * np.sqrt(len(y)), 2)})
            if per != 'last90':
                r[f'{per}_yrs_pos'] = f"{int((yr > 0).sum())}/{len(yr)}"
        res.append(r)
    R = pd.DataFrame(res)
    pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
    print(R.to_string())
    R.to_parquet(ROOT / 'daily_classics.parquet')


if __name__ == '__main__':
    main()
