"""Last-half-hour intraday momentum on index/sector ETFs (Gao, Han, Li & Zhou 2018, JFE; published rule, no tuning):
sign of the return from the prior close to 10:00 ET -> position from the 15:30 open to the 15:59 close.
Costs: half tiered spread (liquid ETF tier) + 2 bps per side."""
from __future__ import annotations
import numpy as np
import pandas as pd
from .fetch import ROOT, get_bars
from .orb import side_cost_bps

ETFS = ['SPY', 'QQQ', 'IWM', 'DIA', 'XLK', 'XLF', 'XLE', 'XLV', 'XLY', 'XLI', 'XLP', 'XLU', 'XLB', 'SMH']


def fetch(start='2023-12-20T00:00:00Z', end='2026-11-30T23:59:00Z'):
    p = ROOT / 'etf1'
    p.mkdir(exist_ok=True)
    for s in ETFS:
        f = p / f'{s}.parquet'
        if not f.exists():
            get_bars([s], '1Min', start, end).to_parquet(f)


def run(sym, stress=1.0, adv_d=5e9):
    b = pd.read_parquet(ROOT / 'etf1' / f'{sym}.parquet')
    b['et'] = b['t'].dt.tz_convert('America/New_York')
    b['date'] = b['et'].dt.date
    b['m'] = b['et'].dt.hour * 60 + b['et'].dt.minute - 570
    b = b[(b['m'] >= 0) & (b['m'] < 390)]
    cb = side_cost_bps(adv_d, stress) / 1e4
    rows, prev_close = [], None
    for d, g in b.groupby('date'):
        g = g.set_index('m')
        if prev_close is not None and 29 in g.index and 360 in g.index and 389 in g.index:
            r1 = g.loc[29, 'c'] / prev_close - 1
            side = 1 if r1 > 0 else -1 if r1 < 0 else 0
            if side:
                e = g.loc[360, 'o'] * (1 + side * cb); x = g.loc[389, 'c'] * (1 - side * cb)
                ret = side * (x - e) / e
                rows.append(dict(setup=f'last30|{sym}', date=d, symbol=sym, side=side, ret=ret, r1=r1,
                                 entry_t=g.loc[360, 't'], exit_t=g.loc[389, 't'], hour=15, adv_d=adv_d, risk=0.01,
                                 price=g.loc[360, 'o']))
        if 389 in g.index:
            prev_close = g.loc[389, 'c']
    return pd.DataFrame(rows)
