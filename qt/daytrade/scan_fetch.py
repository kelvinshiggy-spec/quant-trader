"""Build the causal 'stocks in play' scanner dataset for the recent window and fetch 1-minute bars for picks.

Scanner (all inputs known at 09:35 ET):
  prefilter from data up to the PRIOR close: price > $5, 14-day avg volume >= 1M shares, ATR14 >= $0.50,
  not a leveraged/inverse fund (name filter).
  relvol = first 5-minute volume / mean first-5-minute volume over the prior 14 sessions.
  gap = today's open / prior close - 1.
  picks: top 20 by relvol (relvol >= 1)  UNION  top 10 by |gap|/ATR%  (|gap| >= 2%, relvol >= 1).
"""
from __future__ import annotations
import sys, json, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import assets, get_bars, ROOT

LEV = re.compile(r"\b(2x|3x|-1x|-2x|-3x|ultra|ultrapro|leveraged|inverse|bull|bear|daily target|short)\b", re.I)


def load_daily():
    df = pd.concat([pd.read_parquet(p) for p in sorted((ROOT / 'daily').glob('*.parquet'))])
    et = df['t'].dt.tz_convert('America/New_York')
    df['date'] = et.dt.date
    return df


def prefilter(df):
    names = {a['symbol']: a.get('name', '') for a in assets()}
    df = df.sort_values(['symbol', 'date'])
    g = df.groupby('symbol')
    pc = g['c'].shift(1)
    tr = np.maximum(df['h'] - df['l'], np.maximum((df['h'] - pc).abs(), (df['l'] - pc).abs()))
    df['atr14'] = tr.groupby(df['symbol']).transform(lambda s: s.rolling(14, min_periods=14).mean())
    df['avgv14'] = g['v'].transform(lambda s: s.rolling(14, min_periods=14).mean())
    # values known before today's open = previous row
    for k in ('atr14', 'avgv14', 'c', 'h', 'l'):
        df['prev_' + k] = df.groupby('symbol')[k].shift(1)
    df['lev'] = df['symbol'].map(lambda s: bool(LEV.search(names.get(s, ''))))
    ok = (df['prev_c'] > 5) & (df['prev_avgv14'] >= 1e6) & (df['prev_atr14'] >= 0.5) & ~df['lev']
    # same-day h/l/c/v are NOT returned (they are unknown at 09:35); only today's open is
    return df[ok][['symbol', 'date', 'o', 'prev_c', 'prev_h', 'prev_l', 'prev_atr14', 'prev_avgv14']]


if __name__ == '__main__':
    ndays = int(sys.argv[1]) if len(sys.argv) > 1 else 140
    d = load_daily()
    days = sorted(d['date'].unique())[-(ndays + 15):]
    pf = prefilter(d)
    pf = pf[pf['date'].isin(set(days))]
    pf.to_parquet(ROOT / 'prefilter.parquet')
    out = ROOT / 'open5'; out.mkdir(exist_ok=True)
    # symbols needed for each day: prefiltered on that day or any of the next 14 days (relvol history)
    def job(day):
        p = out / f'{day}.parquet'
        if p.exists():
            return day
        i = days.index(day)
        syms = sorted(set(pf[pf['date'].isin(days[i:i + 15])]['symbol']))
        start = pd.Timestamp(f'{day} 09:30', tz='America/New_York').tz_convert('UTC')
        parts = [get_bars(syms[k:k + 400], '5Min', start.isoformat().replace('+00:00', 'Z'),
                          (start + pd.Timedelta(minutes=4)).isoformat().replace('+00:00', 'Z'))
                 for k in range(0, len(syms), 400)]
        pd.concat(parts).to_parquet(p)
        return day
    with ThreadPoolExecutor(8) as ex:
        for x in ex.map(job, days):
            print(x, flush=True)
