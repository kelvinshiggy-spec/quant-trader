"""Bar sources for chart intelligence. All return OHLCV frames with a UTC index of bar START times.

  FrameSource   in-memory frames (tests, backtests, the live engine's already-fetched bars)
  AlpacaSource  qt.data.historical.HistoricalData (free SIP history / IEX live), parquet-cached
  IBKRSource    raw OHLCV straight from IBKR (TWS API via ib_async) through the PAPER-ONLY adapter connection

No source invents data: an empty or failed request returns an empty frame and the analyzer reports
"insufficient data" instead of guessing.
"""
from __future__ import annotations

import datetime as dt
import logging

import numpy as np
import pandas as pd

from ..markettime import ET
from ..markettime import session as cal_session

log = logging.getLogger("chartintel.data")
OHLCV = ["open", "high", "low", "close", "volume"]
IB_BAR = {"1m": "1 min", "5m": "5 mins", "15m": "15 mins", "1h": "1 hour", "1d": "1 day"}


def rth(df: pd.DataFrame, bar_minutes: int) -> pd.DataFrame:
    """Vectorised regular-session filter (same rule as qt.data.historical.to_rth: bar starts at/after the open and
    ends at/before the close, early closes respected) + `session` (ET date)."""
    if df.empty:
        return df.assign(session=pd.Series(dtype=object))
    et_dates = pd.Series(df.index.tz_convert(ET).date, index=df.index)
    bounds = {d: cal_session(d) for d in pd.unique(et_dates)}
    o = pd.to_datetime(et_dates.map({d: (b[0] if b else pd.NaT) for d, b in bounds.items()}), utc=True)
    c = pd.to_datetime(et_dates.map({d: (b[1] if b else pd.NaT) for d, b in bounds.items()}), utc=True)
    start = pd.Series(df.index, index=df.index)
    keep = (start >= o) & (start + pd.Timedelta(minutes=bar_minutes) <= c)
    out = df[keep.fillna(False).to_numpy()].copy()
    out["session"] = et_dates[keep.fillna(False).to_numpy()].to_numpy()
    return out


def resample_1m_to(df1: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """RTH 1-minute bars (with session) -> N-minute RTH bars anchored at the session open."""
    from .mtf import resample_intraday
    r = resample_intraday(df1, 1, minutes)
    return r.drop(columns=["end"])


class FrameSource:
    def __init__(self, frames: dict):
        self.frames = frames            # (symbol, tf) -> DataFrame

    def bars(self, symbol: str, tf: str, start=None, end=None) -> pd.DataFrame:
        f = self.frames.get((symbol, tf))
        if f is None:
            return pd.DataFrame(columns=OHLCV)
        if start is not None:
            f = f[f.index >= pd.Timestamp(start, tz="UTC")]
        if end is not None:
            f = f[f.index < pd.Timestamp(end, tz="UTC")]
        return f


class AlpacaSource:
    TF = {"1m": "1Min", "5m": "5Min", "15m": "15Min", "1h": "1Hour", "1d": "1Day"}

    def __init__(self, hist):
        self.hist = hist                # qt.data.historical.HistoricalData

    def bars(self, symbol: str, tf: str, start: dt.date, end: dt.date) -> pd.DataFrame:
        ac = "crypto" if "/" in symbol else "us_equity"
        return self.hist.bars([symbol], self.TF[tf], start, end, asset_class=ac).get(symbol, pd.DataFrame(columns=OHLCV))


class IBKRSource:
    """Raw OHLCV from IBKR. Uses an existing qt.ibkr.adapter.IBKRAdapter so the paper-only checks (DU account,
    no live ports) apply to data requests too. Historical data needs the matching IBKR market-data permissions;
    when IBKR refuses, an empty frame is returned and logged (never fabricated)."""

    def __init__(self, adapter, use_rth: bool = True):
        self.ad = adapter
        self.use_rth = use_rth

    def contract(self, symbol: str):
        from ib_async import ContFuture, Crypto, Stock
        if symbol.upper() in ("MNQ", "MES", "NQ", "ES", "MGC", "GC"):
            return ContFuture(symbol.upper(), exchange="CME" if symbol.upper() not in ("MGC", "GC") else "COMEX", currency="USD")
        if "/" in symbol:
            base, quote = symbol.split("/")
            return Crypto(base, "PAXOS", quote)
        return Stock(symbol.upper(), "SMART", "USD")

    def bars(self, symbol: str, tf: str, days: int = 10) -> pd.DataFrame:
        if not self.ad.connected():
            self.ad.connect()           # raises LiveAccountRefused on a live account / live port
        try:
            c = self.ad.ib.qualifyContracts(self.contract(symbol))
            if not c:
                raise RuntimeError(f"IBKR could not resolve {symbol}")
            dur = f"{int(days)} D" if tf != "1d" else f"{max(1, int(days // 250) + 1)} Y"
            raw = self.ad.ib.reqHistoricalData(c[0], "", dur, IB_BAR[tf], "TRADES", useRTH=self.use_rth, formatDate=2)
        except Exception as e:  # noqa: BLE001 - IBKR raises many types; never guess data on failure
            log.warning("IBKR history refused for %s %s: %s", symbol, tf, e)
            return pd.DataFrame(columns=OHLCV)
        return bars_from_ib(raw)


def bars_from_ib(raw) -> pd.DataFrame:
    if not raw:
        return pd.DataFrame(columns=OHLCV)
    idx = pd.to_datetime([b.date for b in raw], utc=True)
    df = pd.DataFrame({"open": [b.open for b in raw], "high": [b.high for b in raw], "low": [b.low for b in raw],
                       "close": [b.close for b in raw], "volume": [float(max(b.volume, 0)) for b in raw]}, index=idx)
    df = df[np.isfinite(df[["open", "high", "low", "close"]]).all(axis=1) & (df["low"] <= df["high"])]
    return df[~df.index.duplicated(keep="last")].sort_index()
