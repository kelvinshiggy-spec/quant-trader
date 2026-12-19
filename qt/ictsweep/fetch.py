"""Fetch free Alpaca SIP 1-minute QQQ bars 2016-01 .. yesterday, 04:00-20:00 ET (extended hours kept: the pre-market
04:00-09:30 overlaps the end of the London session). Writes data/ictsweep/QQQ_ext.parquet and a 04:00-16:00 copy at
data/ict/min1/QQQ.parquet (the path the Noise baseline code reads)."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from qt.daytrade.fetch import get_bars

OUT = Path('data/ictsweep')


def _q(args):
    y, a, b = args
    for k in range(4):
        try:
            return get_bars(['QQQ'], '1Min', f'{y}-{a}T00:00:00Z', b)
        except Exception as e:  # noqa: BLE001
            print('retry', y, a, e, flush=True); time.sleep(10)
    raise RuntimeError(f'failed {y} {a}')


def main(end='2026-12-19'):
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for y in range(2016, 2027):
        for m in range(1, 13):
            a = f'{m:02d}-01'
            b = f'{y + (m == 12)}-{(m % 12) + 1:02d}-01T00:00:00Z'
            if f'{y}-{a}' >= end:
                continue
            jobs.append((y, a, min(b, end + 'T00:00:00Z')))
    import pyarrow  # noqa: F401  (import in the main thread first)
    with ThreadPoolExecutor(4) as ex:
        parts = list(ex.map(_q, jobs))
    df = pd.concat([p for p in parts if len(p)]).drop(columns='symbol')
    et = df['t'].dt.tz_convert('America/New_York')
    m = et.dt.hour * 60 + et.dt.minute
    df = df[(m >= 240) & (m < 1200)].drop_duplicates('t').sort_values('t').reset_index(drop=True)
    df.to_parquet(OUT / 'QQQ_ext.parquet')
    m = df['t'].dt.tz_convert('America/New_York')
    mm = m.dt.hour * 60 + m.dt.minute
    df[mm < 960].reset_index(drop=True).to_parquet('data/ict/min1/QQQ.parquet')
    print('rows', len(df), df['t'].min(), df['t'].max(), flush=True)


if __name__ == '__main__':
    main()
