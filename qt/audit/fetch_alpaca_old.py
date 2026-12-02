"""Fetch 1-minute RTH SIP bars 2017-01-03 .. 2023-12-29 for the frozen CRT/ORB universe (qt/daytrade/crt_fetch.py)
into data/crt/min1_1723/. Names listed after 2017 simply have fewer days."""
from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import get_bars
from qt.daytrade.crt_fetch import UNIVERSE

OUT = Path('data/crt/min1_1723')


def job(sym):
    p = OUT / f'{sym}.parquet'
    if p.exists():
        return sym, -1
    parts = []
    for y in range(2017, 2024):
        for a, b in (('01-01', '07-01'), ('07-01', '12-31')):
            try:
                parts.append(get_bars([sym], '1Min', f'{y}-{a}T13:00:00Z', f'{y}-{b}T23:59:00Z'))
            except Exception as e:
                print(sym, y, a, e, flush=True)
    parts = [x for x in parts if len(x)]
    if not parts:
        return sym, 0
    df = pd.concat(parts)
    et = df['t'].dt.tz_convert('America/New_York')
    m = et.dt.hour * 60 + et.dt.minute
    df = df[(m >= 570) & (m < 960)].drop_duplicates('t')
    df.to_parquet(p)
    return sym, len(df)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    order = ['SPY', 'QQQ', 'GLD'] + [s for s in UNIVERSE if s not in ('SPY', 'QQQ', 'GLD')]
    with ThreadPoolExecutor(6) as ex:
        for s, n in ex.map(job, order):
            print(s, n, flush=True)
