"""Fetch 1-minute RTH SIP bars 2016-01-04 .. today for SPY/QQQ (all-adjusted) into data/fl/."""
from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import get_bars

OUT = Path('data/fl')


def job(arg):
    sym, y, h = arg
    a, b = (('01-01', '07-01'), ('07-01', '12-31'))[h]
    try:
        return sym, get_bars([sym], '1Min', f'{y}-{a}T13:00:00Z', f'{y}-{b}T23:59:00Z', adjustment='all')
    except Exception as e:
        print(sym, y, h, e, flush=True)
        return sym, None


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    syms = sys.argv[1:] or ['SPY', 'QQQ']
    jobs = [(s, y, h) for s in syms for y in range(2016, 2027) for h in (0, 1)]
    parts = {s: [] for s in syms}
    with ThreadPoolExecutor(6) as ex:
        for s, df in ex.map(job, jobs):
            if df is not None and len(df):
                parts[s].append(df)
    for s in syms:
        df = pd.concat(parts[s])
        et = df['t'].dt.tz_convert('America/New_York')
        m = et.dt.hour * 60 + et.dt.minute
        df = df[(m >= 570) & (m < 960)].drop_duplicates('t').sort_values('t')
        df.to_parquet(OUT / f'{s}.parquet')
        print(s, len(df), df['t'].min(), df['t'].max(), flush=True)
