"""Generic, timeframe-agnostic implementations of the owner's 18-strategy list (2026-12-01).

Rules were written BEFORE any of them was backtested. Long-only (cash account, no shorting). Each works on any
bar frame with open/high/low/close/atr (stock intraday, stock daily, crypto). Indicators are computed inside
`signals()` from the frame's own bars, all causal (rolling windows end at the signal bar; zones and levels use
only earlier bars). Orders fill at the NEXT bar's open in the backtester.

Param "intraday" (set by the harness): True for US-stock intraday bars -> session entry cutoffs and flat before
the close. Grids are deliberately tiny (stop width x reward target) to limit overfitting; selection happens by
walk-forward on development data only.

Mapping of the 18 to code (existing strategies keep their original letters):
 1 EMA crossover            -> T01_ema_cross (new)
 2 EMA pullback             -> T02_ema_pullback (new); related existing H_pullback
 3 MACD momentum            -> T03_macd (new)
 4 Break of structure+retest-> T04_bos_retest (new)
 5 Relative strength mom.   -> F_relative_strength (intraday), K_sector_rotation, S_52w_high (daily) existing
 6 VWAP mean reversion      -> C2_vwap_reversion existing
 7 Bollinger mean reversion -> D_mean_reversion existing (intraday) + T07_bollinger_mr (new, any timeframe)
 8 RSI reversal             -> M_swing_rsi2, I_intraday_reversal existing + T08_rsi_reversal (new)
 9 Statistical mean rev.    -> T09_zscore_mr (new; single-asset z-score; pairs need shorting)
10 Support/resistance bounce-> T10_sr_bounce (new)
11 Opening range breakout   -> B_orb existing
12 VWAP breakout            -> C1_vwap_reclaim existing
13 Volume breakout          -> G_volume_breakout existing + T13_volume_breakout (new, any timeframe)
14 Liquidity sweep+reversal -> T14_liquidity_sweep (new)
15 Supply and demand zones  -> T15_demand_zone (new; long side = demand zones)
16 Fair value gap           -> T16_fvg (new; bullish gaps)
17 Double top/bottom        -> T17_double_bottom (new; double top needs shorting -> untested)
18 Order flow imbalance     -> NOT TESTED: needs order-book / tick-level bid-ask volume (not in our data)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .. import indicators as ind
from .base import ExitPlan, Strategy, frame

MIN_ADV_INTRADAY = 5e7
MIN_ADV_DAILY = 2e7
CUTOFF_BARS = 2


def _ok(f: pd.DataFrame, intraday: bool) -> pd.Series:
    ok = pd.Series(True, index=f.index)
    if intraday and "bars_left" in f:
        ok &= (f["bars_left"] >= CUTOFF_BARS) & (f["minutes"] >= 1)
        if "adv" in f:
            ok &= f["adv"] >= MIN_ADV_INTRADAY
    elif "dollar_vol20" in f:
        ok &= f["dollar_vol20"] > MIN_ADV_DAILY
    return ok


def _first_touch(created: pd.Series, lo: pd.Series, hi: pd.Series, f: pd.DataFrame, valid: int):
    """Zone created on bar t (known at t's close) with bounds [lo, hi]; entry on the FIRST later bar whose low
    trades into the zone and closes above its bottom. Returns (entry mask, zone low)."""
    zid = created.astype(int).cumsum()
    zlo = lo.where(created).ffill()
    zhi = hi.where(created).ffill()
    age = f.groupby(zid).cumcount()  # 0 on the creation bar
    touch = (age >= 1) & (age <= valid) & (zid > 0) & (f["low"] <= zhi) & (f["close"] > zlo) & (f["close"] > f["open"])
    prior = touch.astype(int).groupby(zid).cumsum() - touch.astype(int)
    return touch & (prior == 0), zlo, zhi


@dataclass
class _Generic(Strategy):
    timeframe: str = "any"
    overnight: bool = True
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 2.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 2.5], "target_r": [1.5, 3.0]})
    max_bars: int = 40

    def exit_plan(self):
        intr = bool(self.p("intraday"))
        return ExitPlan(target_r=float(self.p("target_r")), max_bars=self.max_bars, flatten_eod=intr)

    def _stop(self, f):
        return f["close"] - float(self.p("stop_atr")) * f["atr"]


@dataclass
class EMACross(_Generic):
    name: str = "T01_ema_cross"
    letter: str = "1"
    description: str = "EMA9 crosses above EMA21 while price is above EMA200; exit on cross back."

    def signals(self, f):
        c = f["close"]
        e9, e21, e200 = ind.ema(c, 9), ind.ema(c, 21), ind.ema(c, 200)
        cond = (e9 > e21) & (e9.shift(1) <= e21.shift(1)) & (c > e200) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=e9 < e21, strength=(c / e200 - 1))


@dataclass
class EMAPullback(_Generic):
    name: str = "T02_ema_pullback"
    letter: str = "2"
    description: str = "Uptrend (EMA20>EMA50>EMA200); bar dips to EMA20 and closes back above it, green."

    def signals(self, f):
        c = f["close"]
        e20, e50, e200 = ind.ema(c, 20), ind.ema(c, 50), ind.ema(c, 200)
        cond = ((e20 > e50) & (e50 > e200) & (f["low"] <= e20) & (c > e20) & (c > f["open"])
                & _ok(f, self.p("intraday")))
        return frame(f, cond, self._stop(f), exit_sig=c < e50, strength=(e20 / e50 - 1))


@dataclass
class MACDMomentum(_Generic):
    name: str = "T03_macd"
    letter: str = "3"
    description: str = "MACD(12,26,9) crosses above its signal while MACD > 0 and price > EMA200; exit on cross down."

    def signals(self, f):
        c = f["close"]
        m, s = ind.macd(c)
        e200 = ind.ema(c, 200)
        cond = (m > s) & (m.shift(1) <= s.shift(1)) & (m > 0) & (c > e200) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=m < s, strength=(m - s) / f["atr"])


@dataclass
class BOSRetest(_Generic):
    name: str = "T04_bos_retest"
    letter: str = "4"
    description: str = ("Close breaks the prior 20-bar high (break of structure); within 10 bars price retests "
                        "the broken level and closes above it, green. Stop below the level.")

    def signals(self, f):
        lvl = f["high"].shift(1).rolling(20, min_periods=20).max()
        brk = (f["close"] > lvl) & (f["close"].shift(1) <= lvl.shift(1))
        entry, zlo, _ = _first_touch(brk, lvl, lvl + 0.25 * f["atr"], f, 10)
        stop = zlo - 0.5 * float(self.p("stop_atr")) * f["atr"]
        cond = entry & _ok(f, self.p("intraday"))
        return frame(f, cond, stop, strength=f["close"] / zlo - 1)


@dataclass
class BollingerMR(_Generic):
    name: str = "T07_bollinger_mr"
    letter: str = "7"
    description: str = "Close below the lower Bollinger band (20, 2) above EMA200; exit at the middle band."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 2.5, 3.5]})
    max_bars: int = 20

    def signals(self, f):
        c = f["close"]
        lo, mid, _ = ind.bollinger(c, 20, 2.0)
        cond = (c < lo) & (c > ind.ema(c, 200)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=c > mid, strength=(lo - c) / f["atr"])


@dataclass
class RSIReversal(_Generic):
    name: str = "T08_rsi_reversal"
    letter: str = "8"
    description: str = "RSI(14) crosses back above 30 with price above EMA200; exit when RSI > 60."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 2.5, 3.5]})
    max_bars: int = 30

    def signals(self, f):
        c = f["close"]
        r = ind.rsi(c, 14)
        cond = (r > 30) & (r.shift(1) <= 30) & (c > ind.ema(c, 200)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=r > 60, strength=30 - r.shift(1))


@dataclass
class ZScoreMR(_Generic):
    name: str = "T09_zscore_mr"
    letter: str = "9"
    description: str = "Close is 2+ standard deviations below its 20-bar mean, above EMA200; exit at z > 0."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 0.0, "intraday": False, "z": 2.0})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 3.0], "z": [2.0, 2.5]})
    max_bars: int = 20

    def signals(self, f):
        c = f["close"]
        z = ind.zscore(c, 20)
        cond = (z < -float(self.p("z"))) & (c > ind.ema(c, 200)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=z > 0, strength=-z)


@dataclass
class SRBounce(_Generic):
    name: str = "T10_sr_bounce"
    letter: str = "10"
    description: str = ("Price tests the prior 50-bar low (support) within 0.25 ATR, holds it and closes in the "
                        "upper half of the bar; stop below support.")

    def signals(self, f):
        sup = f["low"].shift(1).rolling(50, min_periods=50).min()
        rng = (f["high"] - f["low"]).replace(0, np.nan)
        cpos = (f["close"] - f["low"]) / rng
        cond = ((f["low"] <= sup + 0.25 * f["atr"]) & (f["close"] > sup) & (cpos > 0.5) & (f["close"] > f["open"])
                & _ok(f, self.p("intraday")))
        stop = sup - 0.5 * float(self.p("stop_atr")) * f["atr"]
        return frame(f, cond, stop, strength=cpos)


@dataclass
class VolumeBreakoutGeneric(_Generic):
    name: str = "T13_volume_breakout"
    letter: str = "13"
    description: str = "Close above the prior 20-bar high on volume > 2x its 20-bar average."

    def signals(self, f):
        hh = f["high"].shift(1).rolling(20, min_periods=20).max()
        vr = f["volume"] / f["volume"].shift(1).rolling(20, min_periods=10).mean()
        cond = (f["close"] > hh) & (vr > 2.0) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), strength=vr)


@dataclass
class LiquiditySweep(_Generic):
    name: str = "T14_liquidity_sweep"
    letter: str = "14"
    description: str = ("Bar trades below the prior 20-bar low (sweeps resting stops) but closes back above it in "
                        "the top 40% of its range; stop just under the sweep low.")

    def signals(self, f):
        lo20 = f["low"].shift(1).rolling(20, min_periods=20).min()
        rng = (f["high"] - f["low"]).replace(0, np.nan)
        cpos = (f["close"] - f["low"]) / rng
        cond = (f["low"] < lo20) & (f["close"] > lo20) & (cpos > 0.6) & _ok(f, self.p("intraday"))
        stop = np.minimum(f["low"] - 0.25 * f["atr"], f["close"] - 0.5 * float(self.p("stop_atr")) * f["atr"])
        return frame(f, cond, stop, strength=cpos)


@dataclass
class DemandZone(_Generic):
    name: str = "T15_demand_zone"
    letter: str = "15"
    description: str = ("Demand zone = the bar before an impulsive up bar (body > 1.5 ATR). First return into the "
                        "zone within 30 bars that closes above it, green, is bought; stop below the zone.")

    def signals(self, f):
        body = f["close"] - f["open"]
        imp = body > 1.5 * f["atr"]
        entry, zlo, _ = _first_touch(imp, f["low"].shift(1), f["high"].shift(1), f, 30)
        stop = zlo - 0.25 * float(self.p("stop_atr")) * f["atr"]
        cond = entry & _ok(f, self.p("intraday"))
        return frame(f, cond, stop, strength=f["close"] / zlo - 1)


@dataclass
class FairValueGap(_Generic):
    name: str = "T16_fvg"
    letter: str = "16"
    description: str = ("Bullish fair value gap: bar t's low is above bar t-2's high after an impulsive middle bar. "
                        "First retrace into the gap within 30 bars that closes above its bottom is bought.")

    def signals(self, f):
        gap = (f["low"] > f["high"].shift(2)) & ((f["close"].shift(1) - f["open"].shift(1)) > 1.0 * f["atr"])
        entry, zlo, _ = _first_touch(gap, f["high"].shift(2), f["low"], f, 30)
        stop = zlo - 0.5 * float(self.p("stop_atr")) * f["atr"]
        cond = entry & _ok(f, self.p("intraday"))
        return frame(f, cond, stop, strength=f["close"] / zlo - 1)


@dataclass
class DoubleBottom(_Generic):
    name: str = "T17_double_bottom"
    letter: str = "17"
    description: str = ("Second test of the lowest low of bars t-40..t-5 (within 0.3 ATR) after a rally of 2+ ATR "
                        "between them; bar closes green in its upper half. Target = the neckline (highest high in "
                        "between) unless the reward target is hit first.")

    def signals(self, f):
        l1 = f["low"].shift(5).rolling(35, min_periods=35).min()
        neck = f["high"].shift(1).rolling(40, min_periods=40).max()
        rng = (f["high"] - f["low"]).replace(0, np.nan)
        cpos = (f["close"] - f["low"]) / rng
        cond = ((f["low"] - l1).abs() <= 0.3 * f["atr"]) & ((neck - l1) > 2.0 * f["atr"]) & (cpos > 0.5) \
            & (f["close"] > f["open"]) & _ok(f, self.p("intraday"))
        stop = np.minimum(f["low"], l1) - 0.25 * float(self.p("stop_atr")) * f["atr"]
        return frame(f, cond, stop, target=neck, strength=(neck - f["close"]) / f["atr"])


NEW_STRATEGIES = [EMACross, EMAPullback, MACDMomentum, BOSRetest, BollingerMR, RSIReversal, ZScoreMR, SRBounce,
                  VolumeBreakoutGeneric, LiquiditySweep, DemandZone, FairValueGap, DoubleBottom]
NEW_BY_NAME = {c().name: c for c in NEW_STRATEGIES}

# owner's list number -> strategies implementing it
LIST18 = {
    1: ("EMA Crossover", ["T01_ema_cross"]),
    2: ("EMA Pullback", ["T02_ema_pullback", "H_pullback"]),
    3: ("MACD Momentum", ["T03_macd"]),
    4: ("Break of Structure + Retest", ["T04_bos_retest"]),
    5: ("Relative Strength Momentum", ["F_relative_strength", "K_sector_rotation", "S_52w_high", "O_tsmom"]),
    6: ("VWAP Mean Reversion", ["C2_vwap_reversion"]),
    7: ("Bollinger Bands Mean Reversion", ["D_mean_reversion", "T07_bollinger_mr"]),
    8: ("RSI Reversal", ["M_swing_rsi2", "I_intraday_reversal", "T08_rsi_reversal"]),
    9: ("Statistical Mean Reversion", ["T09_zscore_mr", "R_ibs_reversion"]),
    10: ("Support and Resistance Bounce", ["T10_sr_bounce"]),
    11: ("Opening Range Breakout", ["B_orb"]),
    12: ("VWAP Breakout", ["C1_vwap_reclaim"]),
    13: ("Volume Breakout", ["G_volume_breakout", "T13_volume_breakout"]),
    14: ("Liquidity Sweep and Reversal", ["T14_liquidity_sweep"]),
    15: ("Supply and Demand Zones", ["T15_demand_zone"]),
    16: ("Fair Value Gap", ["T16_fvg"]),
    17: ("Double Top and Double Bottom", ["T17_double_bottom"]),
    18: ("Order Flow Imbalance", []),
}


# ======================= strategies 19-40 (owner request 2026-12-01, written before any test) =======================

def _supertrend_dir(f: pd.DataFrame, n: int = 10, mult: float = 3.0) -> pd.Series:
    h, l, c = f["high"].to_numpy(float), f["low"].to_numpy(float), f["close"].to_numpy(float)
    atr = ind.atr(f, n).to_numpy(float)
    hl2 = (h + l) / 2
    up, dn = hl2 - mult * atr, hl2 + mult * atr
    d = np.ones(len(c))
    fu, fd = up.copy(), dn.copy()
    for i in range(1, len(c)):
        if np.isnan(atr[i]):
            continue
        fu[i] = max(up[i], fu[i - 1]) if (not np.isnan(fu[i - 1]) and c[i - 1] > fu[i - 1]) else up[i]
        fd[i] = min(dn[i], fd[i - 1]) if (not np.isnan(fd[i - 1]) and c[i - 1] < fd[i - 1]) else dn[i]
        d[i] = 1 if c[i] > fd[i - 1] else (-1 if c[i] < fu[i - 1] else d[i - 1])
    return pd.Series(d, index=f.index)


@dataclass
class Supertrend(_Generic):
    name: str = "T19_supertrend"
    letter: str = "19"
    description: str = "Supertrend(10, 3) flips up while price > EMA200; exit when it flips down."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.5, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [2.0, 3.0], "target_r": [0.0, 3.0]})
    max_bars: int = 100

    def signals(self, f):
        d = _supertrend_dir(f)
        cond = (d > 0) & (d.shift(1) < 0) & (f["close"] > ind.ema(f["close"], 200)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=d < 0, strength=f["close"] / ind.ema(f["close"], 200) - 1)


@dataclass
class ADXTrend(_Generic):
    name: str = "T20_adx_trend"
    letter: str = "20"
    description: str = "ADX(14) crosses above 25 with EMA20 > EMA50 and price above EMA20; exit below EMA50."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.5, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [2.0, 3.0], "target_r": [0.0, 3.0]})
    max_bars: int = 100

    def signals(self, f):
        c = f["close"]
        a = ind.adx(f, 14)
        e20, e50 = ind.ema(c, 20), ind.ema(c, 50)
        cond = (a > 25) & (a.shift(1) <= 25) & (e20 > e50) & (c > e20) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=c < e50, strength=a)


@dataclass
class Ichimoku(_Generic):
    name: str = "T21_ichimoku"
    letter: str = "21"
    description: str = "Tenkan crosses above Kijun with price above the (26-bar-old) cloud; exit below Kijun."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.5, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [2.0, 3.0], "target_r": [0.0, 3.0]})
    max_bars: int = 100

    def signals(self, f):
        h, l, c = f["high"], f["low"], f["close"]
        ten = (h.rolling(9).max() + l.rolling(9).min()) / 2
        kij = (h.rolling(26).max() + l.rolling(26).min()) / 2
        sa = ((ten + kij) / 2).shift(26)
        sb = ((h.rolling(52).max() + l.rolling(52).min()) / 2).shift(26)
        top = np.maximum(sa, sb)
        cond = (ten > kij) & (ten.shift(1) <= kij.shift(1)) & (c > top) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=c < kij, strength=c / top - 1)


@dataclass
class Donchian(_Generic):
    name: str = "T22_donchian"
    letter: str = "22"
    description: str = "Close above the prior 20-bar high; exit on a close below the prior 10-bar low (turtle style)."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.5, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [2.0, 3.0], "target_r": [0.0, 3.0]})
    max_bars: int = 100

    def signals(self, f):
        hh = f["high"].shift(1).rolling(20, min_periods=20).max()
        ll = f["low"].shift(1).rolling(10, min_periods=10).min()
        cond = (f["close"] > hh) & (f["close"].shift(1) <= hh.shift(1)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=f["close"] < ll, strength=(f["close"] - hh) / f["atr"])


@dataclass
class Keltner(_Generic):
    name: str = "T23_keltner"
    letter: str = "23"
    description: str = "Close above the upper Keltner band (EMA20 + 2 ATR); exit on a close below EMA20."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 2.5], "target_r": [0.0, 2.0]})
    max_bars: int = 60

    def signals(self, f):
        c = f["close"]
        e20 = ind.ema(c, 20)
        up = e20 + 2.0 * f["atr"]
        cond = (c > up) & (c.shift(1) <= up.shift(1)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=c < e20, strength=(c - up) / f["atr"])


@dataclass
class MTFAlign(_Generic):
    name: str = "T24_mtf_trend"
    letter: str = "24"
    description: str = ("Higher-timeframe uptrend (prior daily close > daily SMA50 > SMA200 for intraday bars; "
                        "EMA50 > EMA200 and EMA200 rising otherwise) plus an EMA9/21 cross up on this timeframe.")

    def signals(self, f):
        c = f["close"]
        e9, e21 = ind.ema(c, 9), ind.ema(c, 21)
        if "d_sma50" in f and f["d_sma50"].notna().any():
            htf = (f["d_close"] > f["d_sma50"]) & (f["d_sma50"] > f["d_sma200"])
        else:
            e50, e200 = ind.ema(c, 50), ind.ema(c, 200)
            htf = (e50 > e200) & (e200 > e200.shift(20))
        cond = (e9 > e21) & (e9.shift(1) <= e21.shift(1)) & htf & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=e9 < e21, strength=(e9 / e21 - 1))


@dataclass
class SMC(_Generic):
    name: str = "T25_smc"
    letter: str = "25"
    description: str = ("Smart-money sequence: a sweep of the prior 20-bar low within the last 10 bars, then a close "
                        "above the prior 10-bar high (structure shift). Stop under the sweep low.")

    def signals(self, f):
        lo20 = f["low"].shift(1).rolling(20, min_periods=20).min()
        sweep = (f["low"] < lo20) & (f["close"] > lo20)
        recent = sweep.astype(float).rolling(10, min_periods=1).max().shift(1) > 0
        sweep_low = f["low"].where(sweep).ffill()
        hh10 = f["high"].shift(1).rolling(10, min_periods=10).max()
        cond = recent & (f["close"] > hh10) & (f["close"].shift(1) <= hh10.shift(1)) & _ok(f, self.p("intraday"))
        stop = np.minimum(sweep_low - 0.25 * f["atr"], f["close"] - 0.5 * float(self.p("stop_atr")) * f["atr"])
        return frame(f, cond, stop, strength=(f["close"] - sweep_low) / f["atr"])


@dataclass
class CHoCH(_Generic):
    name: str = "T26_choch"
    letter: str = "26"
    description: str = "Change of character: in a short-term downtrend (EMA20 < EMA50) price closes above the prior 10-bar high."

    def signals(self, f):
        c = f["close"]
        hh10 = f["high"].shift(1).rolling(10, min_periods=10).max()
        dn = ind.ema(c, 20).shift(1) < ind.ema(c, 50).shift(1)
        cond = dn & (c > hh10) & (c.shift(1) <= hh10.shift(1)) & _ok(f, self.p("intraday"))
        ll = f["low"].shift(1).rolling(10, min_periods=10).min()
        stop = np.minimum(ll, c - 0.5 * float(self.p("stop_atr")) * f["atr"])
        return frame(f, cond, stop, strength=(c - hh10) / f["atr"])


@dataclass
class OrderBlock(_Generic):
    name: str = "T27_order_block"
    letter: str = "27"
    description: str = ("Bullish order block = the last RED bar before an impulsive up bar (body > 1.5 ATR). First "
                        "return into it within 30 bars that closes above its low, green, is bought.")

    def signals(self, f):
        body = f["close"] - f["open"]
        imp = (body > 1.5 * f["atr"]) & (f["close"].shift(1) < f["open"].shift(1))
        entry, zlo, _ = _first_touch(imp, f["low"].shift(1), f["high"].shift(1), f, 30)
        stop = zlo - 0.25 * float(self.p("stop_atr")) * f["atr"]
        return frame(f, entry & _ok(f, self.p("intraday")), stop, strength=f["close"] / zlo - 1)


@dataclass
class FailedBreakdown(_Generic):
    name: str = "T28_failed_breakout"
    letter: str = "28"
    description: str = ("Failed breakdown (long side of failed-breakout reversal): a close below the prior 20-bar low "
                        "is reclaimed by a close back above that level within 3 bars. Failed upside breakouts need shorting.")

    def signals(self, f):
        lo20 = f["low"].shift(1).rolling(20, min_periods=20).min()
        brk = f["close"] < lo20
        lvl = lo20.where(brk).ffill()
        recent = brk.astype(float).rolling(3, min_periods=1).max().shift(1) > 0
        cond = recent & ~brk & (f["close"] > lvl) & (f["close"].shift(1) <= lvl) & _ok(f, self.p("intraday"))
        low3 = f["low"].rolling(4, min_periods=1).min()
        stop = np.minimum(low3 - 0.25 * f["atr"], f["close"] - 0.5 * float(self.p("stop_atr")) * f["atr"])
        return frame(f, cond, stop, strength=(f["close"] - lvl) / f["atr"])


@dataclass
class GapFill(_Generic):
    name: str = "T29_gap_fill"
    letter: str = "29"
    description: str = ("US stocks intraday only: gap down of 0.5-4% at the open; first 60 minutes, a green bar closes "
                        "back above the open -> buy, target = prior close (gap filled), flat by the close.")
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 0.0, "intraday": True})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 2.5]})

    def signals(self, f):
        if "gap" not in f:
            return frame(f, pd.Series(False, index=f.index), f["close"] * 0)
        g = f["gap"]
        cond = ((g < -0.005) & (g > -0.04) & (f["minutes"] <= 60) & (f["close"] > f["day_open"])
                & (f["close"] > f["open"]) & (f["close"] < f["prev_close"]) & _ok(f, True))
        first = cond.astype(int).groupby(f["session"]).cumsum() == 1
        stop = np.minimum(f["day_low"], f["close"] - float(self.p("stop_atr")) * f["atr"])
        return frame(f, cond & first, stop, target=f["prev_close"], strength=-g)


@dataclass
class FibPullback(_Generic):
    name: str = "T30_fib_pullback"
    letter: str = "30"
    description: str = ("Uptrend (EMA50 > EMA200) with a fresh 30-bar high in the last 10 bars; price retraces into "
                        "the 50-61.8% zone of the 30-bar swing and closes green; stop under 78.6%, target the high.")

    def signals(self, f):
        c = f["close"]
        hh = f["high"].shift(1).rolling(30, min_periods=30).max()
        ll = f["low"].shift(1).rolling(30, min_periods=30).min()
        fresh = (f["high"].shift(1).rolling(10, min_periods=10).max() >= hh)
        rng = hh - ll
        z50, z618, z786 = hh - 0.5 * rng, hh - 0.618 * rng, hh - 0.786 * rng
        cond = ((ind.ema(c, 50) > ind.ema(c, 200)) & fresh & (rng > 3 * f["atr"]) & (f["low"] <= z50)
                & (c >= z618) & (c > f["open"]) & _ok(f, self.p("intraday")))
        return frame(f, cond, z786 - 0.1 * f["atr"], target=hh, strength=rng / f["atr"])


@dataclass
class PairsLongOnly(_Generic):
    name: str = "T32_pairs_long_leg"
    letter: str = "32"
    description: str = ("Pairs / statistical arbitrage, LONG LEG ONLY (cash account cannot short): buy the laggard of "
                        "a related pair when the 60-day log-price-ratio z-score < -2; exit when z > 0. Daily only. "
                        "Needs the harness to add `pair_z`.")
    defaults: dict = field(default_factory=lambda: {"stop_atr": 3.0, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [2.0, 4.0]})
    max_bars: int = 30

    def signals(self, f):
        if "pair_z" not in f:
            return frame(f, pd.Series(False, index=f.index), f["close"] * 0)
        z = f["pair_z"]
        cond = (z < -2.0) & (z.shift(1) >= -2.0) & _ok(f, False)
        return frame(f, cond, self._stop(f), exit_sig=z > 0, strength=-z)


def _kalman_level(x: np.ndarray, q: float = 1e-4, r: float = 1e-2) -> np.ndarray:
    """Local-level Kalman filter on log price (causal; the estimate at t uses x[0..t])."""
    est = np.full(len(x), np.nan)
    m, p = np.nan, 1.0
    for i, v in enumerate(x):
        if np.isnan(v):
            est[i] = m
            continue
        if np.isnan(m):
            m = v
        p = p + q
        k = p / (p + r)
        m = m + k * (v - m)
        p = (1 - k) * p
        est[i] = m
    return est


@dataclass
class KalmanMR(_Generic):
    name: str = "T34_kalman_mr"
    letter: str = "34"
    description: str = "Price 2+ residual standard deviations below its Kalman-filtered level, above EMA200; exit at the level."
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [1.5, 3.0]})
    max_bars: int = 20

    def signals(self, f):
        lx = np.log(f["close"].to_numpy(float))
        lvl = pd.Series(_kalman_level(lx), index=f.index)
        res = np.log(f["close"]) - lvl
        z = res / res.rolling(50, min_periods=30).std()
        cond = (z < -2) & (f["close"] > ind.ema(f["close"], 200)) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=z > 0, strength=-z)


@dataclass
class VolRegime(_Generic):
    name: str = "T36_vol_regime"
    letter: str = "36"
    description: str = ("Volatility-regime trend: hold uptrends (close > EMA50 > EMA200) only while 20-bar realised "
                        "volatility is in the calm half of its 250-bar range; exit when vol jumps to the top 20% or "
                        "price closes below EMA50.")
    defaults: dict = field(default_factory=lambda: {"stop_atr": 3.0, "target_r": 0.0, "intraday": False})
    grid: dict = field(default_factory=lambda: {"stop_atr": [2.0, 4.0]})
    max_bars: int = 120

    def signals(self, f):
        c = f["close"]
        rv = np.log(c).diff().rolling(20, min_periods=20).std()
        rk = ind.pct_rank(rv, 250)
        e50, e200 = ind.ema(c, 50), ind.ema(c, 200)
        on = (c > e50) & (e50 > e200) & (rk < 0.5)
        cond = on & ~on.shift(1, fill_value=False) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=(rk > 0.8) | (c < e50), strength=1 - rk)


@dataclass
class VolumeProfileReversal(_Generic):
    name: str = "T37_volume_profile"
    letter: str = "37"
    description: str = ("APPROXIMATION from bars (no volume-at-price data): value area = 50-bar volume-weighted mean "
                        "+/- 1 volume-weighted std. A bar that trades below the value-area low and closes back inside "
                        "is bought; target the volume-weighted mean (point-of-control proxy).")

    def signals(self, f):
        v = f["volume"].astype(float)
        tp = (f["high"] + f["low"] + f["close"]) / 3
        vs = v.rolling(50, min_periods=30).sum()
        mu = (tp * v).rolling(50, min_periods=30).sum() / vs
        var = ((tp - mu) ** 2 * v).rolling(50, min_periods=30).sum() / vs
        val = (mu - np.sqrt(var)).shift(1)
        poc = mu.shift(1)
        cond = (f["low"] < val) & (f["close"] > val) & (f["close"] > f["open"]) & _ok(f, self.p("intraday"))
        stop = np.minimum(f["low"] - 0.25 * f["atr"], f["close"] - 0.5 * float(self.p("stop_atr")) * f["atr"])
        return frame(f, cond, stop, target=poc.where(poc > f["close"]), strength=(poc - f["close"]) / f["atr"])


@dataclass
class VolCompression(_Generic):
    name: str = "T39_vol_squeeze"
    letter: str = "39"
    description: str = "Bollinger width in the bottom 20% of its last 120 bars, then a close above the upper band."

    def signals(self, f):
        c = f["close"]
        lo, mid, up = ind.bollinger(c, 20, 2.0)
        w = (up - lo) / mid
        sq = ind.pct_rank(w, 120).shift(1) < 0.2
        cond = sq & (c > up) & _ok(f, self.p("intraday"))
        return frame(f, cond, self._stop(f), exit_sig=c < mid, strength=(c - up) / f["atr"])


@dataclass
class GapMomentum(_Generic):
    name: str = "T40_gap_momentum"
    letter: str = "40"
    description: str = ("US stocks intraday only: gap up of 1-8% that holds: in the first 30 minutes a green bar "
                        "closes above the opening range high and above the prior day's high. Stop under the day low.")
    defaults: dict = field(default_factory=lambda: {"stop_atr": 2.0, "target_r": 2.0, "intraday": True})
    grid: dict = field(default_factory=lambda: {"target_r": [1.5, 3.0]})

    def signals(self, f):
        if "gap" not in f:
            return frame(f, pd.Series(False, index=f.index), f["close"] * 0)
        g = f["gap"]
        prev_hi = f["session"].map(f.groupby("session")["high"].max().shift(1))
        cond = ((g > 0.01) & (g < 0.08) & (f["minutes"] <= 30) & (f["minutes"] >= 1)
                & (f["close"] > f["day_open"]) & (f["close"] > prev_hi) & (f["close"] > f["open"]) & _ok(f, True))
        first = cond.astype(int).groupby(f["session"]).cumsum() == 1
        stop = np.maximum(f["day_low"] - 0.1 * f["atr"], f["close"] - 3 * f["atr"])
        return frame(f, cond & first, stop, strength=g)


NEW_STRATEGIES += [Supertrend, ADXTrend, Ichimoku, Donchian, Keltner, MTFAlign, SMC, CHoCH, OrderBlock,
                   FailedBreakdown, GapFill, FibPullback, PairsLongOnly, KalmanMR, VolRegime, VolumeProfileReversal,
                   VolCompression, GapMomentum]
NEW_BY_NAME = {c().name: c for c in NEW_STRATEGIES}
INTRADAY_STOCK_ONLY = {"T29_gap_fill", "T40_gap_momentum"}
DAILY_ONLY = {"T32_pairs_long_leg"}

LIST18.update({
    19: ("Supertrend", ["T19_supertrend"]),
    20: ("ADX Trend Following", ["T20_adx_trend", "E_trend_following"]),
    21: ("Ichimoku Cloud", ["T21_ichimoku"]),
    22: ("Donchian Channel Breakout", ["T22_donchian"]),
    23: ("Keltner Channel Breakout", ["T23_keltner"]),
    24: ("Multi-Timeframe Trend Alignment", ["T24_mtf_trend"]),
    25: ("Smart Money Concepts", ["T25_smc"]),
    26: ("Change of Character", ["T26_choch"]),
    27: ("Order Block Reversal", ["T27_order_block"]),
    28: ("Failed Breakout Reversal", ["T28_failed_breakout"]),
    29: ("Gap Fill", ["T29_gap_fill"]),
    30: ("Fibonacci Retracement Pullback", ["T30_fib_pullback"]),
    31: ("Statistical Arbitrage", ["T32_pairs_long_leg"]),
    32: ("Pairs Trading", ["T32_pairs_long_leg"]),
    33: ("Z-Score Mean Reversion", ["T09_zscore_mr"]),
    34: ("Kalman Filter Mean Reversion", ["T34_kalman_mr"]),
    35: ("Cross-Asset Relative Strength", ["O_tsmom", "P_dual_momentum"]),
    36: ("Volatility Regime Trading", ["T36_vol_regime"]),
    37: ("Volume Profile Reversal", ["T37_volume_profile"]),
    38: ("Time-of-Day Momentum", ["N_intraday_momentum"]),
    39: ("Volatility Compression and Expansion", ["T39_vol_squeeze", "J_vol_expansion"]),
    40: ("Overnight Gap Momentum", ["T40_gap_momentum"]),
})
STRATEGY_LIST = LIST18
