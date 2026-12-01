"""Multi-market edge study: gold/silver/commodity/currency ETFs and crypto, intraday and daily.

PRE-REGISTERED PROTOCOL (written before any result was seen, 2026-12-01 21:35 UTC)
---------------------------------------------------------------------------------
Data: Alpaca only (SIP for ETFs, Alpaca US venue for crypto). Spot XAU/USD, forex and futures are NOT
available from any source this project can reach; GLD/IAU (gold), SLV (silver), USO (oil), GDX (miners) and
currency ETFs (UUP, FXE, FXY, FXB, FXA, FXC) are the tradable proxies on Alpaca.
Windows: intraday DEV 2024-01-01..2025-09-30, TEST 2025-10-01..2026-11-30 (untouched until selection is done).
          daily  DEV 2016-01-01 (crypto 2021-01-01)..2022-12-31, TEST 2023-01-01..2026-11-30.
Fills: signal on bar close, entry at NEXT bar open; stop/target checked on later bars; if stop and target are
both inside one bar the STOP is assumed; gaps fill at the open (worse price). Intraday ETF trades flat by 15:55 ET.
Costs per side (each entry and each exit): GLD/IAU 2 bps, SLV/GDX/USO 3 bps, currency/other ETFs 5 bps
(half-spread + slippage, $0 commission), short borrow ignored intraday, daily shorts pay 0.5%/yr.
Crypto: Alpaca taker fee 25 bps + 5 bps half spread = 30 bps per side (long only: Alpaca cannot short crypto).
Selection (DEV only): for each strategy x instrument x timeframe, the parameter set with the highest DEV mean
net return per trade among those with >= 40 DEV trades (daily: >= 20).
PASS (TEST): >= 30 trades (daily: >= 15), PF >= 1.15, mean net > 0, one-sided t-test p <= 0.05 / N where N =
number of candidates carried to TEST (Bonferroni), AND still mean net > 0 with costs x1.5.
Anything that fails is reported as a failure. No parameter is changed after TEST is seen.
"""
from __future__ import annotations

import itertools
import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

if os.environ.get("QT_NO_NUMBA"):  # live scanner: no simulator needed, keep memory small on the 1 GB server
    def _jit(f):
        return f
else:
    import numba as nb
    _jit = nb.njit(cache=True)

ROOT = Path(os.environ.get("QT_MULTI_ROOT", "data/multi"))
INTRA_SPLIT = pd.Timestamp("2025-10-01", tz="UTC")
DAILY_SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
COST = {"GLD": 2, "IAU": 2, "SLV": 3, "GDX": 3, "GDXJ": 4, "USO": 3, "BTCUSD": 30, "ETHUSD": 30, "SOLUSD": 30}
CRYPTO = {"BTCUSD", "ETHUSD", "SOLUSD"}


def cost_bps(sym):
    return COST.get(sym, 5)


# ---------------------------------------------------------------- simulator
@_jit
def simulate(o, h, l, c, sig, stop, target, maxhold, flat, cost, keep):
    """sig[i] in {+1,-1,0} decided at close of bar i; enter at o[i+1]. stop/target are prices set at signal time
    (target<=0 => none). flat[i]==1 forces exit at c[i]. Returns (entry_idx, exit_idx, net_ret, dir) arrays."""
    n = len(o)
    ei = np.empty(n, np.int64); xi = np.empty(n, np.int64); rr = np.empty(n); dd = np.empty(n, np.int64)
    k = 0
    i = 0
    while i < n - 1:
        d = sig[i]
        if d == 0 or flat[i] == 1:
            i += 1
            continue
        e = o[i + 1]
        s = stop[i]; tg = target[i]
        if d == 1 and not (s < e):
            i += 1; continue
        if d == -1 and not (s > e):
            i += 1; continue
        j = i + 1
        px = 0.0
        while True:
            if d == 1:
                if l[j] <= s:
                    px = min(s, o[j]) if j > i + 1 else s
                    break
                if tg > 0 and h[j] >= tg:
                    px = max(tg, o[j]) if j > i + 1 else tg
                    break
            else:
                if h[j] >= s:
                    px = max(s, o[j]) if j > i + 1 else s
                    break
                if tg > 0 and l[j] <= tg:
                    px = min(tg, o[j]) if j > i + 1 else tg
                    break
            if flat[j] == 1 or j - i >= maxhold or j == n - 1 or (keep[j] != 2 and keep[j] != d):
                px = c[j]
                break
            j += 1
        r = d * (px - e) / e - 2.0 * cost
        ei[k] = i + 1; xi[k] = j; rr[k] = r; dd[k] = d
        k += 1
        i = j  # one position at a time; may re-enter from exit bar's signal
    return ei[:k], xi[:k], rr[:k], dd[:k]


# ---------------------------------------------------------------- indicators
def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def sma(x, n):
    return pd.Series(x).rolling(n).mean().to_numpy()


def atr(h, l, c, n=14):
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    return pd.Series(tr).rolling(n).mean().to_numpy()


def rsi(c, n):
    d = np.diff(c, prepend=c[0])
    up = pd.Series(np.clip(d, 0, None)).ewm(alpha=1 / n, adjust=False).mean()
    dn = pd.Series(np.clip(-d, 0, None)).ewm(alpha=1 / n, adjust=False).mean()
    return (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()


def rmax(x, n):
    return pd.Series(x).rolling(n).max().shift(1).to_numpy()


def rmin(x, n):
    return pd.Series(x).rolling(n).min().shift(1).to_numpy()


# ---------------------------------------------------------------- data
def resample_frame(raw, sym, tf_min):
    """raw: 1-minute bars indexed by UTC time (o,h,l,c,v). Same construction in research and in the live scanner."""
    df = raw[["o", "h", "l", "c", "v"]]
    if sym in CRYPTO:
        df = df.resample(f"{tf_min}min", label="left", closed="left").agg(
            {"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()
        df["day"] = df.index.normalize()
        df["flat"] = 0
        df["sess_start"] = (df.index.hour == 0) & (df.index.minute == 0)
        df["hour_utc"] = df.index.hour
        return df
    et = df.index.tz_convert("America/New_York")
    m = (et.hour * 60 + et.minute)
    df = df[(m >= 570) & (m < 960)]
    df = df.resample(f"{tf_min}min", label="left", closed="left", origin="start_day",
                     offset="30min").agg({"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()
    et = df.index.tz_convert("America/New_York")
    m = et.hour * 60 + et.minute
    df["day"] = et.normalize()
    df["flat"] = (m + tf_min >= 955).astype(np.int64)
    df["sess_start"] = m == 570
    df["hour_utc"] = df.index.hour
    return df


def load_intraday(sym, tf_min):
    raw = pd.read_parquet(ROOT / "min1" / f"{sym}.parquet").set_index("t").sort_index()
    return resample_frame(raw, sym, tf_min)


def load_daily(sym):
    df = pd.read_parquet(ROOT / "daily" / f"{sym}.parquet").set_index("t").sort_index()
    df["day"] = df.index.normalize()
    df["flat"] = 0
    return df


def vwap_session(df):
    tp = (df.h + df.l + df.c) / 3
    g = df.day
    return ((tp * df.v).groupby(g).cumsum() / df.v.groupby(g).cumsum().replace(0, np.nan)).to_numpy()


# ---------------------------------------------------------------- strategies (each returns sig, stop, target)
def _sl_tp(d, entry_ref, stop_dist, rmult):
    stop = np.where(d == 1, entry_ref - stop_dist, entry_ref + stop_dist)
    tgt = np.where(rmult > 0, np.where(d == 1, entry_ref + rmult * stop_dist, entry_ref - rmult * stop_dist), 0.0)
    return stop, tgt


def s_orb(df, p, longonly):
    """Opening-range breakout: first `orb` minutes of session (ETF RTH / crypto UTC day)."""
    tf = p["tf"]; nb_ = max(1, p["orb"] // tf)
    idx = df.groupby("day").cumcount().to_numpy()
    hi = df.h.groupby(df.day).transform(lambda x: x.iloc[:nb_].max()).to_numpy()
    lo = df.l.groupby(df.day).transform(lambda x: x.iloc[:nb_].min()).to_numpy()
    c = df.c.to_numpy()
    after = idx >= nb_
    up = after & (c > hi) & (np.r_[True, c[:-1] <= hi[:-1]] | (idx == nb_))
    dn = after & (c < lo) & (np.r_[True, c[:-1] >= lo[:-1]] | (idx == nb_))
    # only first breakout per day
    first = pd.Series(up | dn).groupby(df.day.to_numpy()).cumsum().to_numpy() == 1
    d = np.where(up & first, 1, np.where(dn & first & (not longonly), -1, 0))
    rng = hi - lo
    stop_dist = np.maximum(rng * p["stopfrac"], 1e-9)
    st, tg = _sl_tp(d, c, stop_dist, p["r"])
    return d, st, tg


def s_vwap_pullback(df, p, longonly):
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy()
    vw = vwap_session(df); e = ema(c, p["trend"]); a = atr(h, l, c)
    slope = e - np.r_[e[:1].repeat(5), e[:-5]]
    long_ = (slope > 0) & (c > vw) & (l <= vw + 0.1 * a) & (c > np.r_[c[0], c[:-1]])
    short = (slope < 0) & (c < vw) & (h >= vw - 0.1 * a) & (c < np.r_[c[0], c[:-1]])
    d = np.where(long_, 1, np.where(short & (not longonly), -1, 0))
    st, tg = _sl_tp(d, c, p["atrk"] * a, p["r"])
    return d, st, tg


def s_ema_pullback(df, p, longonly):
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy()
    f, s = ema(c, p["fast"]), ema(c, p["slow"]); a = atr(h, l, c)
    long_ = (f > s) & (l <= f) & (c > f) & (c > s)
    short = (f < s) & (h >= f) & (c < f) & (c < s)
    d = np.where(long_, 1, np.where(short & (not longonly), -1, 0))
    st, tg = _sl_tp(d, c, p["atrk"] * a, p["r"])
    return d, st, tg


def s_bb_rsi(df, p, longonly):
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy()
    m = sma(c, 20); sd = pd.Series(c).rolling(20).std().to_numpy(); r = rsi(c, p["rsi"]); a = atr(h, l, c)
    long_ = (c < m - p["k"] * sd) & (r < p["lo"])
    short = (c > m + p["k"] * sd) & (r > 100 - p["lo"])
    d = np.where(long_, 1, np.where(short & (not longonly), -1, 0))
    stop_dist = p["atrk"] * a
    st = np.where(d == 1, c - stop_dist, c + stop_dist)
    tg = np.where(d != 0, m, 0.0)  # revert to the middle band
    tg = np.where((d == 1) & (tg <= c), 0.0, np.where((d == -1) & (tg >= c), 0.0, tg))
    return d, st, tg


def s_sweep(df, p, longonly):
    """Liquidity sweep: wick through the prior N-bar extreme, close back inside -> fade."""
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); a = atr(h, l, c)
    lo, hi = rmin(l, p["n"]), rmax(h, p["n"])
    long_ = (l < lo) & (c > lo)
    short = (h > hi) & (c < hi)
    d = np.where(long_, 1, np.where(short & (not longonly), -1, 0))
    st = np.where(d == 1, l - 0.1 * a, h + 0.1 * a)
    dist = np.abs(c - st)
    tg = np.where(d == 1, c + p["r"] * dist, c - p["r"] * dist)
    return d, st, tg


def s_fvg(df, p, longonly):
    """Fair value gap in trend direction: bullish gap low[i] > high[i-2]; enter when price retraces into it."""
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); e = ema(c, p["trend"]); a = atr(h, l, c)
    n = len(c)
    gap_top = np.full(n, np.nan); gap_bot = np.full(n, np.nan); gdir = np.zeros(n)
    bull = l > np.r_[np.nan, np.nan, h[:-2]]
    bear = h < np.r_[np.nan, np.nan, l[:-2]]
    big = (np.abs(l - np.r_[np.nan, np.nan, h[:-2]]) > p["minatr"] * a)
    d = np.zeros(n, np.int64); st = np.zeros(n); tg = np.zeros(n)
    live_top = live_bot = np.nan; live_dir = 0; age = 0
    for i in range(2, n):
        if live_dir != 0:
            age += 1
            if age > 20:
                live_dir = 0
            elif live_dir == 1 and l[i] <= live_top and c[i] > live_bot:
                d[i] = 1; st[i] = live_bot - 0.2 * a[i]; tg[i] = c[i] + p["r"] * (c[i] - st[i]); live_dir = 0
            elif live_dir == -1 and h[i] >= live_bot and c[i] < live_top and not longonly:
                d[i] = -1; st[i] = live_top + 0.2 * a[i]; tg[i] = c[i] - p["r"] * (st[i] - c[i]); live_dir = 0
        if bull[i] and big[i] and c[i] > e[i]:
            live_dir, live_top, live_bot, age = 1, l[i], h[i - 2], 0
        elif bear[i] and abs(h[i] - l[i - 2]) > p["minatr"] * a[i] and c[i] < e[i]:
            live_dir, live_top, live_bot, age = -1, l[i - 2], h[i], 0
    return d, st, tg


def s_bos_retest(df, p, longonly):
    """Break of structure (close above prior N-bar high), then retest of that level within 10 bars."""
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); a = atr(h, l, c)
    hi, lo = rmax(h, p["n"]), rmin(l, p["n"])
    n = len(c); d = np.zeros(n, np.int64); st = np.zeros(n); tg = np.zeros(n)
    lvl = np.nan; ldir = 0; age = 0
    for i in range(1, n):
        if ldir != 0:
            age += 1
            if age > 10:
                ldir = 0
            elif ldir == 1 and l[i] <= lvl + 0.1 * a[i] and c[i] > lvl:
                d[i] = 1; st[i] = lvl - p["atrk"] * a[i]; tg[i] = c[i] + p["r"] * (c[i] - st[i]); ldir = 0
            elif ldir == -1 and h[i] >= lvl - 0.1 * a[i] and c[i] < lvl and not longonly:
                d[i] = -1; st[i] = lvl + p["atrk"] * a[i]; tg[i] = c[i] - p["r"] * (st[i] - c[i]); ldir = 0
        if c[i] > hi[i] and c[i - 1] <= hi[i - 1]:
            ldir, lvl, age = 1, hi[i], 0
        elif c[i] < lo[i] and c[i - 1] >= lo[i - 1]:
            ldir, lvl, age = -1, lo[i], 0
    return d, st, tg


def s_vol_breakout(df, p, longonly):
    c, h, l, v = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(), df.v.to_numpy(); a = atr(h, l, c)
    hi, lo = rmax(h, p["n"]), rmin(l, p["n"]); va = sma(v, 20)
    vol = v > p["vk"] * np.r_[np.nan, va[:-1]]
    d = np.where((c > hi) & vol, 1, np.where((c < lo) & vol & (not longonly), -1, 0))
    st, tg = _sl_tp(d, c, p["atrk"] * a, p["r"])
    return d, st, tg


def s_session_break(df, p, longonly):
    """Crypto: Asian range (00:00-07:59 UTC) breakout once London opens (08:00-16:00 UTC)."""
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy()
    asia = df.hour_utc < 8
    hi = df.h.where(asia).groupby(df.day).transform("max").to_numpy()
    lo = df.l.where(asia).groupby(df.day).transform("min").to_numpy()
    win = (df.hour_utc >= 8) & (df.hour_utc < 16)
    up = win.to_numpy() & (c > hi)
    first = pd.Series(up).groupby(df.day.to_numpy()).cumsum().to_numpy() == 1
    d = np.where(up & first, 1, 0)
    st, tg = _sl_tp(d, c, np.maximum((hi - lo) * p["stopfrac"], 1e-9), p["r"])
    return d, st, tg


# daily
def s_trend_sma(df, p, longonly):
    """Time-series trend: long while close > SMA(n); exit on close below (checked via 1-bar holds re-entered)."""
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); a = atr(h, l, c, 20)
    m = sma(c, p["n"])
    d = np.where(c > m, 1, np.where((c < m) & (not longonly) & p["short"], -1, 0))
    st, _ = _sl_tp(d, c, p["atrk"] * a, 0)
    keep = np.where(c > m, 1, np.where(c < m, -1, 0))
    return d, st, np.zeros(len(c)), keep


def s_donchian(df, p, longonly):
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); a = atr(h, l, c, 20)
    hi, lo = rmax(h, p["n"]), rmin(l, p["n"])
    d = np.where(c > hi, 1, np.where((c < lo) & (not longonly), -1, 0))
    st, _ = _sl_tp(d, c, p["atrk"] * a, 0)
    h2, l2 = rmax(h, p["n"] // 2), rmin(l, p["n"] // 2)
    keep = np.where(c < l2, -1, np.where(c > h2, 1, 2))  # exit long below n/2 low, short above n/2 high
    keep = np.where(keep == -1, 0, keep)  # 0 != +1 -> exits longs; for shorts use the >h2 branch below
    keep = np.where(c > h2, 1, keep)
    return d, st, np.zeros(len(c)), keep


def s_rsi2(df, p, longonly):
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); a = atr(h, l, c, 20)
    r = rsi(c, 2); m = sma(c, 200)
    d = np.where((r < p["lo"]) & (c > m if p["filt"] else True), 1, 0)
    st, _ = _sl_tp(d, c, 3 * a, 0)
    tg = np.where(d == 1, c + p["tgt"] * a, 0.0)
    keep = np.where(c > sma(c, 5), 0, 2)  # Connors exit: close above 5-day average
    return d, st, tg, keep


def s_ibs(df, p, longonly):
    c, h, l = df.c.to_numpy(), df.h.to_numpy(), df.l.to_numpy(); a = atr(h, l, c, 20)
    ibs = (c - l) / np.where(h > l, h - l, np.nan)
    d = np.where(ibs < p["thr"], 1, 0)
    st, _ = _sl_tp(d, c, 3 * a, 0)
    return d, st, np.zeros(len(c))


INTRA = {
    "orb": (s_orb, dict(orb=[5, 15, 30], stopfrac=[0.5, 1.0], r=[1.0, 2.0, 0]), [1, 5, 15]),
    "vwap_pullback": (s_vwap_pullback, dict(trend=[20, 50], atrk=[1.0, 2.0], r=[1.0, 2.0]), [1, 3, 5, 15]),
    "ema_pullback": (s_ema_pullback, dict(fast=[9, 20], slow=[50], atrk=[1.0, 2.0], r=[1.5, 3.0]), [1, 3, 5, 15]),
    "bb_rsi": (s_bb_rsi, dict(rsi=[2, 14], k=[2.0, 2.5], lo=[10, 25], atrk=[1.5, 3.0]), [1, 3, 5, 15]),
    "liquidity_sweep": (s_sweep, dict(n=[20, 60], r=[1.0, 2.0]), [1, 3, 5, 15]),
    "fair_value_gap": (s_fvg, dict(trend=[50], minatr=[0.3, 0.6], r=[1.5, 3.0]), [1, 3, 5, 15]),
    "bos_retest": (s_bos_retest, dict(n=[20, 60], atrk=[0.5, 1.0], r=[1.5, 3.0]), [1, 3, 5, 15]),
    "volume_breakout": (s_vol_breakout, dict(n=[20, 60], vk=[2.0, 3.0], atrk=[1.0, 2.0], r=[2.0, 0]), [1, 3, 5, 15]),
}
SESSION = {"asia_range_break": (s_session_break, dict(stopfrac=[0.5, 1.0], r=[1.0, 2.0, 0]), [5, 15])}
DAILY = {
    "trend_sma": (s_trend_sma, dict(n=[50, 100, 200], atrk=[3.0, 6.0], short=[0, 1])),
    "donchian": (s_donchian, dict(n=[20, 55], atrk=[2.0, 4.0])),
    "rsi2": (s_rsi2, dict(lo=[5, 10], filt=[0, 1], tgt=[1.0, 2.0])),
    "ibs": (s_ibs, dict(thr=[0.1, 0.2])),
}
ALL_FUNCS = {}
INTRA_MAXHOLD = {1: 120, 3: 60, 5: 48, 15: 26}
ALL_FUNCS.update({k: v[0] for k, v in {**INTRA, **SESSION, **DAILY}.items()})
DAILY_MAXHOLD = {"trend_sma": 10000, "donchian": 10000, "rsi2": 10, "ibs": 1}


def stats(r, ndays):
    n = len(r)
    if n == 0:
        return dict(n=0, mean_bps=0.0, pf=0.0, win=0.0, t=0.0, p=1.0, total=0.0, maxdd=0.0, per_day=0.0)
    g, ls = r[r > 0].sum(), -r[r < 0].sum()
    sd = r.std(ddof=1) if n > 1 else 0
    t = r.mean() / (sd / math.sqrt(n)) if sd > 0 else 0.0
    p = 0.5 * math.erfc(t / math.sqrt(2))
    eq = np.cumprod(1 + r); dd = (eq / np.maximum.accumulate(eq) - 1).min()
    return dict(n=int(n), mean_bps=float(r.mean() * 1e4), pf=float(g / ls) if ls > 0 else 99.0,
                win=float((r > 0).mean()), t=float(t), p=float(p), total=float(eq[-1] - 1), maxdd=float(dd),
                per_day=float(n / max(ndays, 1)))


def run_one(df, fn, p, sym, maxhold, split, costmult=1.0):
    longonly = sym in CRYPTO
    res = fn(df, p, longonly)
    d, st, tg = res[:3]
    keep = np.asarray(res[3], np.int64) if len(res) > 3 else np.full(len(df), 2, np.int64)
    d = np.nan_to_num(np.asarray(d, np.float64)).astype(np.int64)
    st = np.nan_to_num(np.asarray(st, np.float64)); tg = np.nan_to_num(np.asarray(tg, np.float64))
    ei, xi, r, dr = simulate(df.o.to_numpy(np.float64), df.h.to_numpy(np.float64), df.l.to_numpy(np.float64),
                             df.c.to_numpy(np.float64), d, st, tg, maxhold, df.flat.to_numpy(np.int64),
                             cost_bps(sym) * costmult / 1e4, keep)
    if split is DAILY_SPLIT:  # daily: short financing 0.5%/yr
        r = r - np.where(dr == -1, 0.005 / 252 * (xi - ei + 1), 0.0)
    t = df.index[ei]
    isdev = np.asarray(t < split)
    return r, isdev, t


def grid(space):
    keys = list(space)
    for vals in itertools.product(*[space[k] for k in keys]):
        yield dict(zip(keys, vals))


def _intra_sym(sym):
    rows = []
    for tf in (1, 3, 5, 15):
        df = load_intraday(sym, tf)
        days = df.day.nunique(); ddev = df[df.index < INTRA_SPLIT].day.nunique(); dtest = days - ddev
        fams = dict(INTRA)
        if sym in CRYPTO:
            fams.update(SESSION)
        for name, (fn, space, tfs) in fams.items():
            if tf not in tfs:
                continue
            for p in grid(space):
                p = dict(p, tf=tf)
                try:
                    r, isdev, _ = run_one(df, fn, p, sym, INTRA_MAXHOLD[tf], INTRA_SPLIT)
                except Exception as e:  # pragma: no cover
                    print("ERR", sym, name, p, e, file=sys.stderr); continue
                rows.append(dict(kind="intraday", sym=sym, tf=f"{tf}m", strat=name, params=json.dumps(p),
                                 dev=stats(r[isdev], ddev), test=stats(r[~isdev], dtest)))
        print("done", sym, tf, flush=True)
    return rows


def _daily_sym(sym):
    rows = []
    df = load_daily(sym)
    ddev = int((df.index < DAILY_SPLIT).sum()); dtest = len(df) - ddev
    for name, (fn, space) in DAILY.items():
        for p in grid(space):
            r, isdev, _ = run_one(df, fn, p, sym, DAILY_MAXHOLD[name], DAILY_SPLIT)
            rows.append(dict(kind="daily", sym=sym, tf="1d", strat=name, params=json.dumps(p),
                             dev=stats(r[isdev], ddev), test=stats(r[~isdev], dtest)))
    return rows


def study():
    from multiprocessing import Pool
    intra = [p.stem for p in sorted((ROOT / "min1").glob("*.parquet"))]
    daily = [p.stem for p in sorted((ROOT / "daily").glob("*.parquet"))]
    # biggest first so the pool stays busy
    intra.sort(key=lambda s: -(ROOT / "min1" / f"{s}.parquet").stat().st_size)
    with Pool(int(os.environ.get("QT_WORKERS", "4"))) as pool:
        a = pool.map_async(_intra_sym, intra, chunksize=1)
        b = pool.map_async(_daily_sym, daily, chunksize=1)
        rows = [r for part in a.get() + b.get() for r in part]
    return rows


def select(rows):
    best = {}
    for r in rows:
        key = (r["kind"], r["sym"], r["tf"], r["strat"])
        need = 20 if r["kind"] == "daily" else 40
        if r["dev"]["n"] < need:
            continue
        if key not in best or r["dev"]["mean_bps"] > best[key]["dev"]["mean_bps"]:
            best[key] = r
    return list(best.values())


def judge(cands):
    N = len(cands)
    out = []
    for r in cands:
        sym, kind = r["sym"], r["kind"]
        p = json.loads(r["params"])
        if kind == "daily":
            df = load_daily(sym); fn = DAILY[r["strat"]][0]; mh = DAILY_MAXHOLD[r["strat"]]; split = DAILY_SPLIT
        else:
            tf = p["tf"]; df = load_intraday(sym, tf)
            fn = {**INTRA, **SESSION}[r["strat"]][0]; mh = INTRA_MAXHOLD[tf]; split = INTRA_SPLIT
        rs, isdev, _ = run_one(df, fn, p, sym, mh, split, costmult=1.5)
        stress = float(rs[~isdev].mean() * 1e4) if (~isdev).any() else 0.0
        t = r["test"]
        need = 15 if kind == "daily" else 30
        ok = (t["n"] >= need and t["pf"] >= 1.15 and t["mean_bps"] > 0 and t["p"] <= 0.05 / N and stress > 0
              and r["dev"]["mean_bps"] > 0)
        tst = df[df.index >= split]
        bh = float(tst.c.iloc[-1] / tst.o.iloc[0] - 1) if len(tst) else 0.0
        bhdd = float((tst.c / tst.c.cummax() - 1).min()) if len(tst) else 0.0
        out.append(dict(r, stress_bps=stress, passed=bool(ok), bonferroni_N=N, test_buyhold=bh, test_buyhold_dd=bhdd))
    return out


def main():
    rows = study()
    out = ROOT / "results"; out.mkdir(exist_ok=True)
    pd.DataFrame([dict(kind=r["kind"], sym=r["sym"], tf=r["tf"], strat=r["strat"], params=r["params"],
                       **{f"dev_{k}": v for k, v in r["dev"].items()},
                       **{f"test_{k}": v for k, v in r["test"].items()}) for r in rows]).to_parquet(out / "all.parquet")
    cands = select(rows)
    judged = judge(cands)
    json.dump(judged, open(out / "judged.json", "w"), indent=1, default=float)
    print("candidates", len(judged), "passed", sum(j["passed"] for j in judged))


if __name__ == "__main__":
    main()
