"""Deterministic chart features for ONE timeframe (pure numpy/pandas, no network, no LLM).

Every column at row i uses only bars 0..i (causal). Swing pivots need k bars on each side, so a pivot at bar j
becomes known at bar j+k and is only used from then on. Unit tests check causality by recomputing on truncated
frames (tests/test_chartintel.py::test_features_are_causal).

Input frame: open, high, low, close, volume; UTC index = bar START. Intraday frames also carry `session`
(ET trading date) so VWAP and relative volume reset each session.

Columns produced (all numeric so they can be stored, cached and aligned across timeframes):
  indicators   atr ema20 ema50 rsi roc macd_h adx er atr_rank rvol vol_z vwap vwap_dev
  trend        trend (+1 up / -1 down / 0 mixed) from EMA stack and price
  structure    sh_last sh_prev sl_last sl_prev struct (+1 HH+HL / -1 LH+LL / 0)
               bos (+1/-1 at the bar that breaks a swing in the current direction)
               choch (+1/-1 at the bar that breaks the opposite swing = change of character)
               last_break (+1/-1 most recent BOS/CHoCH direction) last_break_age (bars)
  liquidity    sweep (+1 took the last swing low and closed back above / -1 mirror)
  gaps         fvg_new (+1/-1 a fair value gap formed on this bar) in_bull_fvg in_bear_fvg
  zones        in_demand in_supply demand_lo demand_hi supply_lo supply_hi
  levels       sup res sup_dist res_dist (in ATR) sup_touches res_touches
  candles      c_bull_engulf c_bear_engulf c_hammer c_star c_doji c_inside c_morning c_evening
  patterns     p_double_bottom p_double_top p_triangle p_bull_flag p_bear_flag
  volume       vol_spike (vol_z >= 2.5) vol_dry (rvol < 0.35)
  regime       regime code (0 neutral, 1 trending, 2 ranging, 3 volatile, 4 low_liquidity)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import indicators as ind

REGIMES = {0: "neutral", 1: "trending", 2: "ranging", 3: "volatile", 4: "low_liquidity"}
CANDLES = ["c_bull_engulf", "c_bear_engulf", "c_hammer", "c_star", "c_doji", "c_inside", "c_morning", "c_evening"]
PATTERNS = ["p_double_bottom", "p_double_top", "p_triangle", "p_bull_flag", "p_bear_flag"]
BULL_CANDLES = ("c_bull_engulf", "c_hammer", "c_morning")
BEAR_CANDLES = ("c_bear_engulf", "c_star", "c_evening")


def efficiency_ratio(close: pd.Series, n: int = 10) -> pd.Series:
    change = (close - close.shift(n)).abs()
    path = close.diff().abs().rolling(n, min_periods=n).sum()
    return (change / path.replace(0, np.nan)).fillna(0.0)


def pivots(high: np.ndarray, low: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Boolean arrays: is_ph[j] / is_pl[j] = bar j is a swing high/low with k bars each side (needs FUTURE bars:
    callers must only use pivot j from bar j+k)."""
    n = len(high)
    is_ph = np.zeros(n, bool)
    is_pl = np.zeros(n, bool)
    if n < 2 * k + 1:
        return is_ph, is_pl
    hs = pd.Series(high).rolling(2 * k + 1, center=True).max().to_numpy()
    ls = pd.Series(low).rolling(2 * k + 1, center=True).min().to_numpy()
    is_ph = (high == hs)
    is_pl = (low == ls)
    is_ph[-k:] = False
    is_pl[-k:] = False
    return is_ph, is_pl


def _structure(o, h, l, c, atr, is_ph, is_pl, k, max_levels=40):
    """One causal pass: confirmed swings, BOS/CHoCH, sweeps, S/R levels, FVGs, supply/demand zones, patterns."""
    n = len(c)
    out = {name: np.full(n, np.nan) for name in (
        "sh_last", "sh_prev", "sl_last", "sl_prev", "sup", "res", "sup_touches", "res_touches",
        "demand_lo", "demand_hi", "supply_lo", "supply_hi")}
    for name in ("struct", "bos", "choch", "last_break", "last_break_age", "sweep", "fvg_new", "in_bull_fvg",
                 "in_bear_fvg", "in_demand", "in_supply", "p_double_bottom", "p_double_top", "p_triangle"):
        out[name] = np.zeros(n)
    sh = []   # (price, bar) confirmed swing highs, oldest first
    sl = []
    sh_broken = sl_broken = True
    direction = 0
    last_break_i = -1
    bull_fvg: list[list[float]] = []   # [lo, hi]
    bear_fvg: list[list[float]] = []
    demand: list[list[float]] = []     # [lo, hi]
    supply: list[list[float]] = []
    for i in range(n):
        a = atr[i] if np.isfinite(atr[i]) and atr[i] > 0 else np.nan
        j = i - k
        if j >= 0 and is_ph[j]:
            sh.append((h[j], j))
            sh_broken = False
        if j >= 0 and is_pl[j]:
            sl.append((l[j], j))
            sl_broken = False
        if sh:
            out["sh_last"][i] = sh[-1][0]
        if len(sh) > 1:
            out["sh_prev"][i] = sh[-2][0]
        if sl:
            out["sl_last"][i] = sl[-1][0]
        if len(sl) > 1:
            out["sl_prev"][i] = sl[-2][0]
        if len(sh) > 1 and len(sl) > 1:
            if sh[-1][0] > sh[-2][0] and sl[-1][0] > sl[-2][0]:
                out["struct"][i] = 1
            elif sh[-1][0] < sh[-2][0] and sl[-1][0] < sl[-2][0]:
                out["struct"][i] = -1
            if sh[-1][0] < sh[-2][0] and sl[-1][0] > sl[-2][0]:
                out["p_triangle"][i] = 1
        # break of structure / change of character (close beyond the last unbroken confirmed swing)
        if sh and not sh_broken and c[i] > sh[-1][0]:
            sh_broken = True
            if direction >= 0:
                out["bos"][i] = 1
            else:
                out["choch"][i] = 1
            # double bottom: two similar lows, neckline (the swing high between them) broken now
            if len(sl) > 1 and np.isfinite(a) and abs(sl[-1][0] - sl[-2][0]) <= 0.5 * a and sl[-2][1] < sh[-1][1] < sl[-1][1]:
                out["p_double_bottom"][i] = 1
            direction = 1
            last_break_i = i
        if sl and not sl_broken and c[i] < sl[-1][0]:
            sl_broken = True
            if direction <= 0:
                out["bos"][i] = -1
            else:
                out["choch"][i] = -1
            if len(sh) > 1 and np.isfinite(a) and abs(sh[-1][0] - sh[-2][0]) <= 0.5 * a and sh[-2][1] < sl[-1][1] < sh[-1][1]:
                out["p_double_top"][i] = 1
            direction = -1
            last_break_i = i
        out["last_break"][i] = direction
        out["last_break_age"][i] = (i - last_break_i) if last_break_i >= 0 else 1e6
        # liquidity sweep: wick through the last swing, close back inside
        if sl and l[i] < sl[-1][0] < c[i]:
            out["sweep"][i] = 1
        elif sh and h[i] > sh[-1][0] > c[i]:
            out["sweep"][i] = -1
        # fair value gaps: three-bar imbalance, all three bars closed at i
        if i >= 2:
            if l[i] > h[i - 2]:
                bull_fvg.append([h[i - 2], l[i]])
                out["fvg_new"][i] = 1
            elif h[i] < l[i - 2]:
                bear_fvg.append([h[i], l[i - 2]])
                out["fvg_new"][i] = -1
        # a gap formed on this bar is not "revisited" by the same bar
        for g in bull_fvg[:-1] if out["fvg_new"][i] == 1 else bull_fvg:
            if l[i] <= g[1] and c[i] >= g[0]:
                out["in_bull_fvg"][i] = 1
        for g in bear_fvg[:-1] if out["fvg_new"][i] == -1 else bear_fvg:
            if h[i] >= g[0] and c[i] <= g[1]:
                out["in_bear_fvg"][i] = 1
        bull_fvg = [g for g in bull_fvg if l[i] > g[0]][-10:]      # fully filled gaps are removed
        bear_fvg = [g for g in bear_fvg if h[i] < g[1]][-10:]
        # supply / demand: the base bar before an impulsive bar (range >= 1.8 ATR, body >= 60% of range)
        if i >= 1 and np.isfinite(a):
            rng = h[i] - l[i]
            body = c[i] - o[i]
            if rng >= 1.8 * a and abs(body) >= 0.6 * rng:
                if body > 0:
                    demand.append([l[i - 1], max(o[i - 1], c[i - 1])])
                else:
                    supply.append([min(o[i - 1], c[i - 1]), h[i - 1]])
        for z in demand:
            if l[i] <= z[1] and c[i] >= z[0]:
                out["in_demand"][i] = 1
        for z in supply:
            if h[i] >= z[0] and c[i] <= z[1]:
                out["in_supply"][i] = 1
        demand = [z for z in demand if c[i] >= z[0]][-10:]          # a close through the zone breaks it
        supply = [z for z in supply if c[i] <= z[1]][-10:]
        if demand:
            out["demand_lo"][i], out["demand_hi"][i] = demand[-1]
        if supply:
            out["supply_lo"][i], out["supply_hi"][i] = supply[-1]
        # support / resistance from the most recent confirmed swings
        if np.isfinite(a):
            levels = [p for p, _ in sh[-max_levels:]] + [p for p, _ in sl[-max_levels:]]
            if levels:
                lv = np.asarray(levels)
                below = lv[lv < c[i]]
                above = lv[lv > c[i]]
                if below.size:
                    s = below.max()
                    out["sup"][i] = s
                    out["sup_touches"][i] = int(np.sum(np.abs(lv - s) <= 0.25 * a))
                if above.size:
                    r = above.min()
                    out["res"][i] = r
                    out["res_touches"][i] = int(np.sum(np.abs(lv - r) <= 0.25 * a))
        if len(sh) > 3 * max_levels:
            sh = sh[-max_levels:]
        if len(sl) > 3 * max_levels:
            sl = sl[-max_levels:]
    return out


def candles(f: pd.DataFrame) -> pd.DataFrame:
    o, h, l, c = f["open"], f["high"], f["low"], f["close"]
    rng = (h - l).replace(0, np.nan)
    body = (c - o).abs()
    up = c > o
    dn = c < o
    po, pc = o.shift(1), c.shift(1)
    lower = np.minimum(o, c) - l
    upper = h - np.maximum(o, c)
    small = body <= 0.35 * rng
    out = pd.DataFrame(index=f.index)
    out["c_bull_engulf"] = (up & (pc < po) & (c >= po) & (o <= pc) & (body > (pc - po).abs())).astype(float)
    out["c_bear_engulf"] = (dn & (pc > po) & (c <= po) & (o >= pc) & (body > (pc - po).abs())).astype(float)
    out["c_hammer"] = (small & (lower >= 2 * body) & (upper <= 0.25 * rng)).astype(float)
    out["c_star"] = (small & (upper >= 2 * body) & (lower <= 0.25 * rng)).astype(float)
    out["c_doji"] = (body <= 0.1 * rng).astype(float)
    out["c_inside"] = ((h <= h.shift(1)) & (l >= l.shift(1))).astype(float)
    b2 = (c.shift(2) - o.shift(2))
    rng2 = (h.shift(2) - l.shift(2)).replace(0, np.nan)
    small1 = (pc - po).abs() <= 0.3 * (h.shift(1) - l.shift(1)).replace(0, np.nan)
    out["c_morning"] = ((b2 < -0.6 * rng2) & small1 & up & (c > o.shift(2) - 0.5 * b2.abs())).astype(float)
    out["c_evening"] = ((b2 > 0.6 * rng2) & small1 & dn & (c < o.shift(2) + 0.5 * b2.abs())).astype(float)
    return out.fillna(0.0)


def compute(df: pd.DataFrame, intraday: bool, pivot_k: int = 3) -> pd.DataFrame:
    """Full feature frame for one timeframe. Rows with too little history keep NaNs (warm-up)."""
    f = df[["open", "high", "low", "close", "volume"]].astype(float).copy()
    if "session" in df:
        f["session"] = df["session"].values
    c = f["close"]
    f["atr"] = ind.atr(f, 14)
    f["ema20"] = ind.ema(c, 20)
    f["ema50"] = ind.ema(c, 50)
    f["rsi"] = ind.rsi(c, 14)
    f["roc"] = ind.roc(c, 6)
    m, s = ind.macd(c)
    f["macd_h"] = m - s
    f["adx"] = ind.adx(f, 14)
    f["er"] = efficiency_ratio(c, 10)
    f["atr_rank"] = ind.pct_rank(f["atr"] / c, 100)
    lv = np.log1p(f["volume"].clip(lower=0))
    if intraday and "session" in f:
        f["rvol"] = ind.relative_volume_tod(f, 20)
        vw = ind.session_vwap(f)
        f["vwap"] = vw
        f["vwap_dev"] = (c - vw) / f["atr"]
    else:
        f["rvol"] = f["volume"] / f["volume"].rolling(20, min_periods=10).mean().shift(1)
        f["vwap"] = np.nan
        f["vwap_dev"] = np.nan
    mu = lv.rolling(20, min_periods=10).mean().shift(1)
    sd = lv.rolling(20, min_periods=10).std().shift(1)
    f["vol_z"] = (lv - mu) / sd.replace(0, np.nan)
    up = (f["ema20"] > f["ema50"]) & (c > f["ema20"])
    dn = (f["ema20"] < f["ema50"]) & (c < f["ema20"])
    f["trend"] = np.where(up, 1.0, np.where(dn, -1.0, 0.0))
    is_ph, is_pl = pivots(f["high"].to_numpy(), f["low"].to_numpy(), pivot_k)
    st = _structure(f["open"].to_numpy(), f["high"].to_numpy(), f["low"].to_numpy(), c.to_numpy(),
                    f["atr"].to_numpy(), is_ph, is_pl, pivot_k)
    for k_, v in st.items():
        f[k_] = v
    a = f["atr"].replace(0, np.nan)
    f["sup_dist"] = (c - f["sup"]) / a
    f["res_dist"] = (f["res"] - c) / a
    f = pd.concat([f, candles(f)], axis=1)
    move10 = c - c.shift(10)
    rng5 = f["high"].rolling(5).max() - f["low"].rolling(5).min()
    tight = rng5 < 1.2 * a
    f["p_bull_flag"] = ((move10.shift(5) > 3 * a) & tight).astype(float)
    f["p_bear_flag"] = ((move10.shift(5) < -3 * a) & tight).astype(float)
    f["vol_spike"] = (f["vol_z"] >= 2.5).astype(float)
    f["vol_dry"] = (f["rvol"] < 0.35).astype(float)
    reg = np.zeros(len(f))
    reg[(f["adx"] < 20).to_numpy()] = 2
    reg[((f["adx"] >= 25) & (f["er"] >= 0.3)).to_numpy()] = 1
    reg[(f["atr_rank"] >= 0.85).to_numpy()] = 3
    reg[(f["vol_dry"] > 0).to_numpy()] = 4
    reg[f["atr"].isna().to_numpy()] = 0
    f["regime"] = reg
    return f
