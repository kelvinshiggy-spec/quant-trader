"""Load any 1-minute source into one Panel layout used by every strategy (protocol section 1-3).

Panel arrays (one row per bar, sorted): et (ET minute of day 0..1439), sess (session number), o h l c v,
delta (signed aggressor volume: TRUE for Binance, BVC proxy elsewhere, 0 when no volume), vwap (session VWAP from
the NY/RTH start, or session start for 24h), atr (14-bar mean true range).
Session table (one row per session): s0, s1 (bar range), and levels known BEFORE the session's NY open:
pdh/pdl (prior session high/low; RTH for equities), onh/onl (pre-market / overnight up to 09:29),
ash/asl (Asia 20:00-23:59, 24h only), loh/lol (London 02:00-04:59, 24h only), datr (14-session mean range of prior
sessions), pclose (prior session last price), year, ordinal date.
"""
from __future__ import annotations

import gzip
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path('data/ict')
NAN = np.nan

# cost model (protocol section 4): per-side cost = abs + bps*price; stop slippage in price units; tick
EQUITY_COST = {'SPY': 0.0091, 'QQQ': 0.018, 'GLD': 0.026}
HIST_SPREAD = {'EURUSD': 0.00006, 'GBPUSD': 0.00009, 'USDJPY': 0.008, 'XAUUSD': 0.25, 'NSXUSD': 1.5,
               'SPXUSD': 0.5, 'WTIUSD': 0.03}
HIST_TICK = {'EURUSD': 0.00001, 'GBPUSD': 0.00001, 'USDJPY': 0.001, 'XAUUSD': 0.01, 'NSXUSD': 0.1,
             'SPXUSD': 0.1, 'WTIUSD': 0.01}
FUT_PROXY = {'SPY', 'QQQ', 'IWM', 'DIA', 'GLD', 'SLV', 'USO', 'UNG', 'TLT', 'FXE', 'FXY',
             'NSXUSD', 'SPXUSD', 'XAUUSD', 'WTIUSD'}
STOCKS = {'AAPL', 'MSFT', 'NVDA', 'AMZN', 'META', 'GOOGL', 'TSLA', 'AMD', 'AVGO', 'NFLX', 'JPM', 'BAC',
          'XOM', 'UNH', 'LLY', 'COST', 'WMT', 'ORCL', 'CRM', 'INTC', 'BA', 'MU'}


@dataclass
class Panel:
    sym: str
    kind: str            # equity | crypto_alpaca | crypto_binance | hist
    tick: float
    cost_abs: float
    cost_bps: float
    slip: float
    has_vol: bool
    true_delta: bool
    a: dict = field(default_factory=dict)     # bar arrays
    s: dict = field(default_factory=dict)     # session arrays

    def cost(self, px):
        return self.cost_abs + self.cost_bps * 1e-4 * px


def _bvc(c, v, sess):
    """Bulk volume classification delta (Easley, Lopez de Prado, O'Hara 2012) on 1-min bars."""
    dp = np.diff(c, prepend=c[0])
    newsess = np.r_[True, sess[1:] != sess[:-1]]
    dp[newsess] = 0.0
    sd = pd.Series(dp).rolling(390, min_periods=30).std().bfill().to_numpy().copy()
    sd[sd <= 0] = np.nan
    z = np.nan_to_num(dp / sd)
    from scipy.special import ndtr
    return v * (2 * ndtr(z) - 1)


def build(sym, kind, df: pd.DataFrame, taker_buy=None) -> Panel:
    df = df.sort_values('t').drop_duplicates('t').reset_index(drop=True)
    t = df['t'].dt.tz_convert('America/New_York')
    et = (t.dt.hour * 60 + t.dt.minute).to_numpy().astype(np.int64)
    if kind == 'equity':
        sess_date = t.dt.date
        keep = (et >= 240) & (et < 960)
    else:  # 24h: session = 18:00 ET previous evening .. 16:00 ET
        sess_date = (t + pd.Timedelta(hours=6)).dt.date
        keep = (et < 960) | (et >= 1080)
    keep = np.asarray(keep)
    if kind == 'equity':  # drop weekends/holidays artefacts: need RTH bars
        pass
    df = df[keep].reset_index(drop=True)
    et = et[keep]
    sd = pd.Series(np.asarray(sess_date)[keep])
    codes, uniq = pd.factorize(sd, sort=True)
    sess = codes.astype(np.int64)
    o, h, l, c = (df[k].to_numpy(np.float64).copy() for k in 'ohlc')
    v = df['v'].to_numpy(np.float64).copy() if 'v' in df else np.zeros(len(df))
    has_vol = bool(np.nansum(v) > 0)
    if taker_buy is not None:
        tb = np.asarray(taker_buy)[keep].astype(np.float64)
        delta = 2 * tb - v
        true_delta = True
    elif has_vol:
        delta = _bvc(c, v, sess)
        true_delta = False
    else:
        delta = np.zeros(len(df)); true_delta = False
    # ATR(14) of 1-min true range (no session reset needed for scale)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h, pc) - np.minimum(l, pc)
    tr = np.minimum(tr, 5 * pd.Series(h - l).rolling(390, min_periods=1).median().to_numpy() + 1e-12)
    atr = pd.Series(tr).rolling(14, min_periods=1).mean().to_numpy()
    # session VWAP from the NY start (09:30 equities) / session start (24h)
    ny = (et >= 570) & (et < 960) if kind == 'equity' else np.ones(len(df), bool)
    tp = (h + l + c) / 3
    pv = np.where(ny, tp * np.maximum(v, 0), 0.0)
    vv = np.where(ny, np.maximum(v, 0), 0.0)
    g = pd.Series(sess)
    cpv = pd.Series(pv).groupby(g).cumsum().to_numpy(); cvv = pd.Series(vv).groupby(g).cumsum().to_numpy()
    if has_vol:
        vwap = np.where(cvv > 0, cpv / np.where(cvv > 0, cvv, 1), np.nan)
    else:  # no volume: time-weighted average price from the NY/session start
        cnt = pd.Series(ny.astype(float)).groupby(g).cumsum().to_numpy()
        ctp = pd.Series(np.where(ny, tp, 0.0)).groupby(g).cumsum().to_numpy()
        vwap = np.where(cnt > 0, ctp / np.where(cnt > 0, cnt, 1), np.nan)
    a = dict(et=et, sess=sess, o=o, h=h, l=l, c=c, v=v, delta=delta, vwap=vwap, atr=atr)

    n = len(uniq)
    s0 = np.searchsorted(sess, np.arange(n), 'left'); s1 = np.searchsorted(sess, np.arange(n), 'right')
    S = {k: np.full(n, NAN) for k in ('pdh', 'pdl', 'onh', 'onl', 'ash', 'asl', 'loh', 'lol', 'datr', 'pclose',
                                     'rh', 'rl', 'rlast', 'nyopen', 'refopen')}
    rng = np.full(n, NAN)
    for i in range(n):
        a0, a1 = s0[i], s1[i]
        e = et[a0:a1]
        rth = (e >= 570) & (e < 960)
        if kind == 'equity':
            full = rth
        else:
            full = np.ones(a1 - a0, bool)
        if full.any():
            S['rh'][i] = h[a0:a1][full].max(); S['rl'][i] = l[a0:a1][full].min()
            S['rlast'][i] = c[a0:a1][full][-1]
        if rth.any():
            S['nyopen'][i] = o[a0:a1][rth][0]
        if kind == 'equity':
            S['refopen'][i] = S['nyopen'][i]
        else:
            mn = e < 1080
            if mn.any():
                S['refopen'][i] = o[a0:a1][mn][0]
        pre = (e < 570) if kind == 'equity' else ((e >= 1080) | (e < 570))
        if pre.any():
            S['onh'][i] = h[a0:a1][pre].max(); S['onl'][i] = l[a0:a1][pre].min()
        if kind != 'equity':
            asia = e >= 1200
            lon = (e >= 120) & (e < 300)
            if asia.any():
                S['ash'][i] = h[a0:a1][asia].max(); S['asl'][i] = l[a0:a1][asia].min()
            if lon.any():
                S['loh'][i] = h[a0:a1][lon].max(); S['lol'][i] = l[a0:a1][lon].min()
        rng[i] = S['rh'][i] - S['rl'][i]
    S['pdh'][1:] = S['rh'][:-1]; S['pdl'][1:] = S['rl'][:-1]; S['pclose'][1:] = S['rlast'][:-1]
    S['datr'] = pd.Series(rng).shift(1).rolling(14, min_periods=5).mean().to_numpy()
    dates = pd.to_datetime(pd.Series(uniq))
    S['year'] = dates.dt.year.to_numpy().astype(np.int64)
    S['date'] = dates.dt.strftime('%Y-%m-%d').to_numpy()
    S['s0'] = s0.astype(np.int64); S['s1'] = s1.astype(np.int64)
    # sessions need a usable NY window; mark thin sessions
    nbars_ny = np.array([((et[s0[i]:s1[i]] >= 570) & (et[s0[i]:s1[i]] < 960)).sum() for i in range(n)])
    S['ok'] = (nbars_ny >= (200 if kind == 'equity' else 300)) & np.isfinite(S['datr']) & np.isfinite(S['pdh'])

    px = float(np.nanmedian(c))
    if kind == 'equity':
        tick = 0.01
        if sym in STOCKS:
            cabs, cbps, slip = 0.0, 2.0, 0.01
        else:
            cabs, cbps = EQUITY_COST.get(sym, 0.03), 0.0
            slip = 0.01 if sym in EQUITY_COST else 0.02
    elif kind == 'crypto_alpaca':
        tick = 10 ** math.floor(math.log10(px * 1e-5)); cabs, cbps, slip = 0.0, 27.0, 0.0
    elif kind == 'crypto_binance':
        tick = 10 ** math.floor(math.log10(px * 1e-5)); cabs, cbps, slip = 0.0, 10.0, 0.0
    else:
        tick = HIST_TICK[sym]; cabs, cbps = HIST_SPREAD[sym], 0.0; slip = HIST_SPREAD[sym]
    return Panel(sym, kind, tick, cabs, cbps, slip, has_vol, true_delta, a, S)


def load(sym: str) -> Panel:
    p = ROOT / 'min1' / f'{sym}.parquet'
    if p.exists():
        df = pd.read_parquet(p)
        kind = 'crypto_alpaca' if sym.endswith('USD') and sym in ('BTCUSD', 'ETHUSD', 'SOLUSD') else 'equity'
        return build(sym, kind, df)
    p = ROOT / 'ext' / f'binance_{sym}_1m.csv.gz'
    if p.exists():
        df = pd.read_csv(p)
        ot = df['open_time'].astype('int64')
        ot = np.where(ot > 10 ** 14, ot // 1000, ot)        # 2025+ files are in microseconds
        df = pd.DataFrame({'t': pd.to_datetime(ot, unit='ms', utc=True), 'o': df['open'], 'h': df['high'],
                           'l': df['low'], 'c': df['close'], 'v': df['volume'], 'tb': df['taker_buy_base']})
        df = df.sort_values('t').drop_duplicates('t')
        return build(sym, 'crypto_binance', df.drop(columns='tb'), taker_buy=df['tb'].to_numpy())
    p = ROOT / 'ext' / f'histdata_{sym.lower()}_1m.csv.gz'
    if p.exists():
        return build(sym, 'hist', read_histdata(p))
    raise FileNotFoundError(sym)


def read_histdata(p) -> pd.DataFrame:
    """HistData generic ASCII 1-min: 'YYYYMMDD HHMMSS;open;high;low;close;volume', times in EST without DST
    (fixed UTC-5)."""
    with gzip.open(p, 'rt') as f:
        first = f.readline()
    sep = ';' if ';' in first else ','
    df = pd.read_csv(p, sep=sep, header=None, skiprows=1 if not first[:1].isdigit() else 0,
                     names=['dt', 'o', 'h', 'l', 'c', 'v'])
    dt = pd.to_datetime(df['dt'].astype(str).str.strip(), format='%Y%m%d %H%M%S', errors='coerce')
    df = df[dt.notna()].copy(); dt = dt[dt.notna()]
    df['t'] = (dt + pd.Timedelta(hours=5)).dt.tz_localize('UTC')
    df['v'] = 0.0
    return df[['t', 'o', 'h', 'l', 'c', 'v']]
