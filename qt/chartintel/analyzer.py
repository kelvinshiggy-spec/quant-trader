"""ChartAnalyzer: multi-timeframe analysis of real bars, cached per (symbol, last closed bar).

Typical live use (one call per symbol per bar, shared by every strategy that fires on that bar):
    an = ChartAnalyzer(base_tf="5m")
    snap = an.snapshot("QQQ", rth_5m_bars, daily_bars)            # structured, JSON-safe
    rec = an.evaluate("QQQ", rth_5m_bars, Candidate(...), daily)  # Recommendation, hallucination-checked
"""
from __future__ import annotations

import time
from collections import OrderedDict

import numpy as np
import pandas as pd

from . import evaluator as ev
from . import guard, mtf
from .features import BEAR_CANDLES, BULL_CANDLES, CANDLES, PATTERNS, REGIMES

MIN_BARS = 60


def _f(x, nd=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if np.isfinite(x) else None


class ChartAnalyzer:
    def __init__(self, base_tf: str = "5m", tfs=("5m", "15m", "1h"), pivot_k: int = 3, cache_size: int = 256):
        self.base_tf, self.tfs, self.k = base_tf, tuple(tfs), pivot_k
        self.base_min = mtf.TF_MINUTES[base_tf]
        self._cache: OrderedDict = OrderedDict()
        self.cache_size = cache_size
        self.hits = self.misses = 0
        self.last_ms = 0.0

    def _key(self, symbol, bars: pd.DataFrame, daily):
        last_d = None if daily is None or daily.empty else (str(daily.index[-1]), float(daily["close"].iloc[-1]))
        return (symbol, len(bars), str(bars.index[-1]), float(bars["close"].iloc[-1]), last_d, self.tfs, self.k)

    def frame(self, symbol: str, bars: pd.DataFrame, daily: pd.DataFrame | None = None) -> pd.DataFrame:
        """Aligned multi-timeframe frame for CLOSED regular-session bars (`bars` must carry `session`)."""
        if bars is None or len(bars) < MIN_BARS:
            return pd.DataFrame()
        key = self._key(symbol, bars, daily)
        if key in self._cache:
            self.hits += 1
            self._cache.move_to_end(key)
            return self._cache[key]
        self.misses += 1
        t = time.perf_counter()
        f, _ = mtf.build(bars, self.base_min, self.tfs, daily, self.k)
        self.last_ms = (time.perf_counter() - t) * 1000
        self._cache[key] = f
        if len(self._cache) > self.cache_size:
            self._cache.popitem(last=False)
        return f

    def snapshot(self, symbol: str, bars: pd.DataFrame, daily: pd.DataFrame | None = None) -> dict:
        f = self.frame(symbol, bars, daily)
        if f.empty:
            return {"symbol": symbol, "status": "insufficient data", "bars": 0 if bars is None else len(bars)}
        return describe(symbol, f, self.base_tf)

    def evaluate(self, symbol: str, bars: pd.DataFrame, cand: ev.Candidate, daily: pd.DataFrame | None = None,
                 threshold: float = 50.0, calibrator=None, opposite: bool = False):
        f = self.frame(symbol, bars, daily)
        if f.empty:
            return None
        rec = ev.evaluate(f.iloc[-1], cand, self.base_tf, threshold, calibrator, opposite)
        guard.enforce(rec, f, self.base_tf)
        return rec


def describe(symbol: str, f: pd.DataFrame, base_tf: str = "5m") -> dict:
    """Structured, JSON-safe description of the latest closed bar. Every value is read from the frame."""
    r = f.iloc[-1]
    tfs = [base_tf] + [t for t in ("1m", "5m", "15m", "1h", "1d") if t != base_tf and f"{t}_trend" in f]
    per_tf = {}
    for tf in tfs:
        if f"{tf}_trend" not in f:
            continue
        g = lambda c: r.get(f"{tf}_{c}")  # noqa: E731
        code = g("regime")
        events = []
        for name, col in (("BOS", "bos"), ("CHoCH", "choch"), ("liquidity sweep", "sweep")):
            v = g(col)
            if v is not None and pd.notna(v) and v != 0:
                events.append(f"{'bullish' if v > 0 else 'bearish'} {name}")
        if g("in_bull_fvg") == 1:
            events.append("inside bullish FVG")
        if g("in_bear_fvg") == 1:
            events.append("inside bearish FVG")
        if g("in_demand") == 1:
            events.append("in demand zone")
        if g("in_supply") == 1:
            events.append("in supply zone")
        per_tf[tf] = {
            "trend": {1.0: "up", -1.0: "down", 0.0: "mixed"}.get(_f(g("trend"), 0), "n/a"),
            "structure": {1.0: "HH/HL", -1.0: "LH/LL", 0.0: "mixed"}.get(_f(g("struct"), 0), "n/a"),
            "last_break": {1.0: "bullish", -1.0: "bearish", 0.0: "none"}.get(_f(g("last_break"), 0), "n/a"),
            "regime": REGIMES.get(int(code), "neutral") if code is not None and pd.notna(code) else "warm-up",
            "rsi": _f(g("rsi"), 1), "adx": _f(g("adx"), 1), "rvol": _f(g("rvol"), 2), "vol_z": _f(g("vol_z"), 2),
            "support": _f(g("sup")), "resistance": _f(g("res")), "swing_low": _f(g("sl_last")),
            "swing_high": _f(g("sh_last")), "events": events,
        }
    candles = [c[2:] for c in CANDLES if r.get(c) == 1]
    patterns = [p[2:] for p in PATTERNS if r.get(p) == 1]
    anomalies = []
    if r.get("vol_spike") == 1:
        anomalies.append("volume spike")
    if r.get("vol_dry") == 1:
        anomalies.append("very low volume")
    bias = 0
    bias += sum(1 for c in BULL_CANDLES if r.get(c) == 1) - sum(1 for c in BEAR_CANDLES if r.get(c) == 1)
    return {
        "symbol": symbol, "status": "ok", "bar_start": str(f.index[-1]), "base_tf": base_tf,
        "close": _f(r.get("close")), "atr": _f(r.get("atr")), "vwap": _f(r.get("vwap")),
        "vwap_dev_atr": _f(r.get("vwap_dev"), 2),
        "regime": per_tf.get(base_tf, {}).get("regime", "warm-up"),
        "timeframes": per_tf, "candles": candles, "chart_patterns": patterns, "volume_anomalies": anomalies,
        "candle_bias": bias,
    }
