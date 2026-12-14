"""Instrument specs and returns-space session matrices for the complementary / multi-market study.

$ per micro = return x today's contract notional. Notional is derived from the proxy's last price where the proxy
tracks the contract linearly (QQQ->MNQ, SPY->MES, DIA->MYM, IWM->M2K, GLD->MGC, SLV->SIL, BTC->MBT). USO and FXE do
not map linearly to CL / EURUSD, so their notional uses a stated assumption (see NOTE)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from qt.masterbot import data as MD

# micro: proxy, $ per point per micro, points per 1.00 of proxy (None = assumption below), tick in points,
# Topstep round-turn commission per micro (qt/masterbot/research.FUT comm_ts; MCL/M6E/MBT same source)
SPEC = {
    'MNQ': dict(proxy='QQQ', usd_pt=2.0, ratio=41.0, tick=0.25, comm=1.22, quality='good (matched real MNQ 47/49, 31/31)'),
    'MYM': dict(proxy='DIA', usd_pt=0.5, ratio=100.0, tick=1.0, comm=1.22, quality='good'),
    'MGC': dict(proxy='GLD', usd_pt=10.0, ratio=10.9, tick=0.1, comm=1.92, quality='medium (RTH only)'),
    'MES': dict(proxy='SPY', usd_pt=5.0, ratio=10.0, tick=0.25, comm=1.22, quality='good'),
    'M2K': dict(proxy='IWM', usd_pt=5.0, ratio=10.0, tick=0.1, comm=1.22, quality='good'),
    'MCL': dict(proxy='USO', usd_pt=100.0, ratio=None, tick=0.01, comm=1.72, quality='medium-poor (RTH only, USO structure)'),
    'M6E': dict(proxy='FXE', usd_pt=12500.0, ratio=None, tick=0.0001, comm=1.22, quality='poor (thin ETF, RTH only)'),
    'SIL': dict(proxy='SLV', usd_pt=1000.0, ratio=1.09, tick=0.005, comm=1.92, quality='medium (RTH only)'),
    'MBT': dict(proxy='BTCUSD', usd_pt=0.1, ratio=1.0, tick=5.0, comm=2.82, quality='medium (spot, 2021+, US-session window)'),
}
# NOTE: assumptions where the proxy is not linear in the contract (stated in the report)
CL_PRICE = 60.0          # WTI $/bbl assumed for today's MCL notional (100 bbl)
FXE_PER_EUR = 93.5       # FXE price / EURUSD (2025 average relation)
PRIMARY = ['MNQ', 'MGC', 'MYM']
SECOND = ['MES', 'MCL', 'M2K', 'M6E', 'MBT', 'SIL']
EQUITY_INDEX = {'MNQ', 'MYM', 'MES', 'M2K'}
_C: dict = {}


def _raw(micro):
    sp = SPEC[micro]
    if sp['proxy'] == 'BTCUSD':
        df = pd.read_parquet(MD.ROOT / 'BTCUSD.parquet', columns=['t', 'o', 'h', 'l', 'c', 'v'])
        return MD.session(df, 'America/New_York', '09:30', 390, bar=1, name='BTCUSD')
    return MD.rth(sp['proxy'])


def load(micro) -> dict:
    """Session matrices divided by each session's open (returns space) + spec numbers at today's value."""
    if micro in _C:
        return _C[micro]
    _C[micro] = normalize(_raw(micro), micro)
    return _C[micro]


def normalize(D, micro) -> dict:
    sp = SPEC[micro]
    op = D['o'][:, 0].copy()
    N = dict(D)
    for k in ('o', 'h', 'l', 'c', 'tp'):
        N[k] = D[k] / op[:, None]
    N['prev_ref'] = D['prev_ref'] / op
    N['atr'] = D['atr'] / op
    N['pdh'] = D['pdh'] / op; N['pdl'] = D['pdl'] / op
    last = float(D['c'][-1, -1])
    if sp['ratio'] is not None:
        fut_px = last * sp['ratio']
    elif micro == 'MCL':
        fut_px = CL_PRICE
    else:
        fut_px = last / FXE_PER_EUR
    N['notional'] = fut_px * sp['usd_pt']
    N['tick_ret'] = sp['tick'] / fut_px
    N['comm'] = sp['comm']
    N['micro'] = micro
    N['proxy_last'] = last
    N['fut_px'] = fut_px
    # daily range and NR flags (known before the session: prior sessions only)
    hi = D['h'].max(1); lo = D['l'].min(1)
    rng = pd.Series(hi - lo)
    N['nr7'] = (rng.shift(1) <= rng.shift(1).rolling(7).min()).to_numpy() & rng.shift(7).notna().to_numpy()
    N['nr4'] = (rng.shift(1) <= rng.shift(1).rolling(4).min()).to_numpy() & rng.shift(4).notna().to_numpy()
    dates = pd.to_datetime(pd.Series(D['days']))
    N['year'] = dates.dt.year.to_numpy()
    return N


def calendar_flags(N) -> dict:
    """Turn of month (last + first 3 sessions), pre-holiday (next weekday is not a session), FOMC day."""
    days = pd.to_datetime(pd.Series(N['days']))
    n = len(days)
    ym = days.dt.year * 12 + days.dt.month
    first_idx = (ym != ym.shift(1)).to_numpy()
    tom = np.zeros(n, bool)
    starts = np.flatnonzero(first_idx)
    for s in starts:
        tom[s:s + 3] = True
        if s > 0:
            tom[s - 1] = True
    sess = set(days.dt.date)
    pre = np.zeros(n, bool)
    for i, d in enumerate(days):
        nxt = d + pd.Timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += pd.Timedelta(days=1)
        if i < n - 1 and nxt.date() not in sess:
            pre[i] = True
    ef = MD.econ_flags(N['days'])
    return dict(tom=tom, preholiday=pre, fomc=ef['fomc'])


def available() -> list:
    out = []
    for m, sp in SPEC.items():
        if (MD.ROOT / f"{sp['proxy']}.parquet").exists():
            out.append(m)
    return out


def premarket(micro, entries=(240, 360, 480)) -> dict:
    """Pre-open path per RTH session (ET minutes after midnight): first print at/after each entry minute (within 30 min),
    lowest low from that entry to 09:29, and the 09:30 open. Raw proxy prices (returns are taken later)."""
    sp = SPEC[micro]
    if sp['proxy'] == 'BTCUSD':
        raise ValueError('pre-open drift is for exchange-traded proxies')
    N = load(micro)
    df = pd.read_parquet(MD.ROOT / f"{sp['proxy']}.parquet", columns=['t', 'o', 'h', 'l', 'c'])
    et = df['t'].dt.tz_convert('America/New_York')
    mm = (et.dt.hour * 60 + et.dt.minute).to_numpy()
    df = df.assign(date=et.dt.date, m=mm)
    df = df[(df['m'] >= 240) & (df['m'] < 570)]
    days = pd.Index(N['days'])
    out = {}
    g = df.groupby('date')
    for e in entries:
        x = df[(df['m'] >= e) & (df['m'] < e + 30)].groupby('date').first()
        ent = x['o'].reindex(days).to_numpy(float)
        low = df[df['m'] >= e].groupby('date')['l'].min().reindex(days).to_numpy(float)
        out[e] = dict(entry=ent, low=low)
    out['open930'] = N['o'][:, 0] * 0 + load_raw_open(micro)
    return out


def load_raw_open(micro):
    D = _raw(micro)
    return D['o'][:, 0]
