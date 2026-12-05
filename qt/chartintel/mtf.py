"""Multi-timeframe bars and leak-free alignment.

Intraday bars are resampled inside each regular session, anchored at the session open (9:30 ET), so a 1-hour bar
is 9:30-10:30, ..., 15:30-16:00. A bar's END time is min(start + length, session close).

Alignment rule (the only place timeframes meet): a base bar that ends at E may see a higher-timeframe bar only if
that bar ENDED at or before E. Daily features are those of the PREVIOUS completed session.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..markettime import session as cal_session
from . import features as feat

TF_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1d": 390}
# columns copied from each timeframe into the aligned frame (prefix "<tf>_")
ALIGN_COLS = ["close", "atr", "trend", "struct", "last_break", "last_break_age", "bos", "choch", "sweep", "rsi",
              "roc", "macd_h", "adx", "er", "regime", "vol_z", "rvol", "sup", "res", "sup_dist", "res_dist",
              "in_demand", "in_supply", "in_bull_fvg", "in_bear_fvg", "sl_last", "sh_last", "ema20", "ema50"]


def _session_bounds(sessions) -> dict:
    out = {}
    for s in pd.unique(sessions):
        b = cal_session(s)
        if b:
            out[s] = (pd.Timestamp(b[0]), pd.Timestamp(b[1]))
    return out


def resample_intraday(base: pd.DataFrame, base_min: int, tf_min: int) -> pd.DataFrame:
    """base: RTH bars with `session`. Returns bars of tf_min minutes with columns open..volume, session, end."""
    if tf_min == base_min:
        out = base[["open", "high", "low", "close", "volume", "session"]].copy()
        out["end"] = out.index + pd.Timedelta(minutes=base_min)
        return out
    bounds = _session_bounds(base["session"])
    opens = pd.to_datetime(base["session"].map({k: v[0] for k, v in bounds.items()}), utc=True)
    mins = ((base.index - opens).dt.total_seconds() // 60).astype(int)
    bucket = (mins // tf_min).to_numpy()
    key = [base["session"].to_numpy(), bucket]
    g = base.groupby(key, sort=True)
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                        "close": g["close"].last(), "volume": g["volume"].sum()})
    sess = out.index.get_level_values(0)
    bk = out.index.get_level_values(1).to_numpy()
    o_ts = pd.to_datetime(pd.Series(sess).map({k: v[0] for k, v in bounds.items()}).to_numpy(), utc=True)
    c_ts = pd.to_datetime(pd.Series(sess).map({k: v[1] for k, v in bounds.items()}).to_numpy(), utc=True)
    st = o_ts + pd.to_timedelta(bk * tf_min, unit="m")
    en = np.minimum((st + pd.Timedelta(minutes=tf_min)).to_numpy(), c_ts.to_numpy())
    out.index = pd.DatetimeIndex(st, name="timestamp")
    out["session"] = np.asarray(sess)
    out["end"] = pd.DatetimeIndex(en).tz_localize("UTC") if pd.DatetimeIndex(en).tz is None else pd.DatetimeIndex(en)
    # a bucket is only complete when the base data reaches its end; the alignment step enforces that via `end`
    return out


def daily_from_base(base: pd.DataFrame) -> pd.DataFrame:
    g = base.groupby("session")
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "volume": g["volume"].sum()})
    d.index = pd.Index(d.index, name="session")
    return d


def _naive_utc(x) -> np.ndarray:
    idx = pd.DatetimeIndex(x)
    idx = idx.tz_convert("UTC").tz_localize(None) if idx.tz is not None else idx
    return idx.as_unit("ns").to_numpy()


def align(base: pd.DataFrame, base_min: int, tf_frames: dict[str, pd.DataFrame], daily: pd.DataFrame | None,
          cols=ALIGN_COLS) -> pd.DataFrame:
    """Attach each timeframe's features to the base bars using only bars that had closed."""
    base_end = pd.Series(base.index + pd.Timedelta(minutes=base_min), index=base.index)
    left = pd.DataFrame({"_end": _naive_utc(base_end), "_i": np.arange(len(base))})
    left = left.sort_values("_end")
    add: dict[str, np.ndarray] = {}
    for tf, f in tf_frames.items():
        keep = [c for c in cols if c in f]
        r = f[keep + ["end"]].rename(columns={c: f"{tf}_{c}" for c in keep}).rename(columns={"end": "_end"})
        r["_end"] = _naive_utc(r["_end"])
        r = r.sort_values("_end")
        m = pd.merge_asof(left, r, on="_end", direction="backward", allow_exact_matches=True).sort_values("_i")
        for c in keep:
            add[f"{tf}_{c}"] = m[f"{tf}_{c}"].to_numpy()
    if daily is not None and len(daily):
        keep = [c for c in cols if c in daily]
        prev = daily[keep].shift(1)       # previous COMPLETED session only
        for c in keep:
            add[f"1d_{c}"] = base["session"].map(prev[c]).to_numpy(dtype=float)
    out = pd.concat([base, pd.DataFrame(add, index=base.index)], axis=1)
    return out


def build(base_rth: pd.DataFrame, base_min: int, tfs=("5m", "15m", "1h"), daily_bars: pd.DataFrame | None = None,
          pivot_k: int = 3) -> tuple[pd.DataFrame, dict]:
    """Base feature frame + every requested intraday timeframe (resampled from the base) + previous-day daily.

    daily_bars: optional longer daily history (index = ET date) so daily features are warm from day one; if
    omitted, daily bars are built from the base sessions."""
    base_f = feat.compute(base_rth, intraday=True, pivot_k=pivot_k)
    frames = {}
    for tf in tfs:
        m = TF_MINUTES[tf]
        if m < base_min:
            continue
        if m == base_min:
            ff = base_f.copy()
            ff["end"] = ff.index + pd.Timedelta(minutes=base_min)
        else:
            rs = resample_intraday(base_rth, base_min, m)
            ff = feat.compute(rs.drop(columns=["end"]), intraday=True, pivot_k=pivot_k)
            ff["end"] = rs["end"].values
        frames[tf] = ff
    d = daily_bars if daily_bars is not None and len(daily_bars) else daily_from_base(base_rth)
    d = d.copy()
    d.index = pd.Index([x.date() if hasattr(x, "date") else x for x in d.index])
    d = d[~d.index.duplicated(keep="last")]
    dfe = feat.compute(d, intraday=False, pivot_k=pivot_k)
    aligned = align(base_f, base_min, frames, dfe)
    frames["1d"] = dfe
    return aligned, frames


def build_daily(daily_bars: pd.DataFrame, pivot_k: int = 3) -> pd.DataFrame:
    """Daily-base frame (daily strategies): features of the bar itself (signals act at the next open)."""
    f = feat.compute(daily_bars, intraday=False, pivot_k=pivot_k)
    add = {f"1d_{c}": f[c].to_numpy() for c in ALIGN_COLS if c in f}
    return pd.concat([f, pd.DataFrame(add, index=f.index)], axis=1)


def build_hourly_crypto(h: pd.DataFrame, pivot_k: int = 3) -> pd.DataFrame:
    """Crypto hourly base: 1h features on the bar itself + previous UTC day's daily features."""
    f = feat.compute(h, intraday=False, pivot_k=pivot_k)
    add = {f"1h_{c}": f[c].to_numpy() for c in ALIGN_COLS if c in f}
    day = pd.Series(f.index.date, index=f.index)
    g = h.groupby(h.index.date)
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "volume": g["volume"].sum()})
    dfe = feat.compute(d, intraday=False, pivot_k=pivot_k)
    prev = dfe.shift(1)
    for c in ALIGN_COLS:
        if c in prev:
            add[f"1d_{c}"] = day.map(prev[c]).to_numpy(dtype=float)
    return pd.concat([f, pd.DataFrame(add, index=f.index)], axis=1)
