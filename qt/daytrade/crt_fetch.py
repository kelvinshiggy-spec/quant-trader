"""Fetch 1-minute RTH SIP bars (split-adjusted) for a fixed liquid universe, one parquet per symbol.
Universe fixed 2026-12-01 before any CRT/ORB-retest result was seen: index/sector ETFs + the most liquid US stocks
(all ADV$ > $1B, the only liquidity bucket that showed a gross edge in the Dec 1 day-trading study).
Survivorship caveat: names chosen in 2026."""
from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import get_bars

UNIVERSE = ['SPY', 'QQQ', 'IWM', 'DIA', 'XLF', 'XLE', 'XLK', 'SMH', 'GLD', 'TLT',
            'NVDA', 'TSLA', 'AAPL', 'MSFT', 'AMZN', 'META', 'GOOGL', 'AMD', 'AVGO', 'NFLX',
            'PLTR', 'COIN', 'MSTR', 'MU', 'INTC', 'BA', 'JPM', 'BAC', 'XOM', 'UNH',
            'LLY', 'COST', 'WMT', 'ORCL', 'CRM', 'ADBE', 'UBER', 'SHOP', 'HOOD', 'SMCI']
OUT = Path('data/crt/min1')
START, END = '2024-01-02', '2026-12-01'


def job(sym):
    p = OUT / f'{sym}.parquet'
    if p.exists():
        return sym, 0
    parts = []
    for y0, y1 in (('2024-01-02', '2024-07-01'), ('2024-07-01', '2025-01-01'), ('2025-01-01', '2025-07-01'),
                   ('2025-07-01', '2026-01-01'), ('2026-01-01', '2026-07-01'), ('2026-07-01', END)):
        parts.append(get_bars([sym], '1Min', y0 + 'T13:00:00Z', y1 + 'T00:00:00Z'))
    df = pd.concat(parts)
    et = df['t'].dt.tz_convert('America/New_York')
    m = et.dt.hour * 60 + et.dt.minute
    df = df[(m >= 570) & (m < 960)].drop_duplicates('t')
    df.to_parquet(p)
    return sym, len(df)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(8) as ex:
        for s, n in ex.map(job, UNIVERSE):
            print(s, n, flush=True)
