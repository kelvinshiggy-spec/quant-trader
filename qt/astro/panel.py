"""Build point-in-time return panels (bars x instruments) with eligibility masks, costs and the exclusion log."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..costs import CostModel

DEV_END = pd.Timestamp("2022-12-31")
HOLD_START = pd.Timestamp("2023-01-01")
HOLD_END = pd.Timestamp("2026-12-04")
MIN_PRICE_STOCK, MIN_PRICE_ETF = 5.0, 2.0
MIN_MEDIAN_DV = 2e6
WARMUP = 252
MIN_DEV_BARS, MIN_HOLD_BARS = 500, 150
FX_USD_PER_UNIT = {"Australia", "Euro", "New Zealand", "United Kingdom"}   # FRED quotes these as USD per unit
FX_MAJOR = {"Euro", "Japan", "United Kingdom", "Switzerland", "Canada", "Australia", "New Zealand"}


def _bad_prints(r: pd.DataFrame, thr: pd.Series) -> pd.DataFrame:
    """|r| > thr that reverses by at least half on the next bar = bad print."""
    nxt = r.shift(-1)
    big = r.abs().gt(thr, axis=1)
    rev = (np.sign(nxt) == -np.sign(r)) & (nxt.abs() > 0.5 * r.abs() / (1 + r.abs()))
    return big & rev


def equity_daily(root: Path) -> dict:
    cands = {c["symbol"]: c for c in json.loads((root / "meta" / "universe_candidates.json").read_text())}
    parts = [pd.read_parquet(p) for p in sorted((root / "daily_raw").glob("batch_*.parquet"))]
    raw = pd.concat(parts, ignore_index=True)
    raw["date"] = raw["t"].dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    raw = raw.drop_duplicates(["symbol", "date"], keep="last")
    close = raw.pivot(index="date", columns="symbol", values="close").sort_index()
    vol = raw.pivot(index="date", columns="symbol", values="volume").reindex(close.index)
    excl = []
    present = set(close.columns)
    for s, c in cands.items():
        if c["source"] == "alpaca" and c["asset_class"] == "us_equity" and s not in present:
            excl.append({"symbol": s, "reason": "no SIP daily bars 2016-2026 at Alpaca", "category": c["category"]})
    is_etf = pd.Series({s: cands.get(s, {}).get("asset_type") == "etf" for s in close.columns})
    dv = close * vol
    med_dv = dv.rolling(60, min_periods=20).median()
    nbars = close.notna().cumsum()
    minp = pd.Series(np.where(is_etf, MIN_PRICE_ETF, MIN_PRICE_STOCK), index=close.columns)
    # next-bar return, only across consecutive listed sessions (a missing session breaks the chain)
    nxt = close.shift(-1)
    ret = nxt / close - 1.0
    thr = pd.Series(np.where(is_etf, 0.25, 0.40), index=close.columns)
    bad = _bad_prints(ret, thr)
    nonpos = (close <= 0).any()
    elig = (close.ge(minp, axis=1) & (med_dv >= MIN_MEDIAN_DV) & (nbars > WARMUP) & ret.notna() & ~bad)
    ret = ret.where(elig)
    info = {}
    keep = []
    bad_rate = bad.sum() / close.notna().sum().clip(lower=1)
    for s in close.columns:
        e = elig[s]
        n_dev = int(e[e.index <= DEV_END].sum())
        n_hold = int(e[(e.index >= HOLD_START) & (e.index <= HOLD_END)].sum())
        cat = cands.get(s, {}).get("category", "unknown")
        if nonpos[s]:
            excl.append({"symbol": s, "reason": "non-positive price in data", "category": cat}); continue
        if bad_rate[s] > 0.005:
            excl.append({"symbol": s, "reason": f"unreliable data: {bad_rate[s]:.2%} bad prints", "category": cat}); continue
        if n_dev + n_hold == 0:
            excl.append({"symbol": s, "reason": "never eligible (price < floor or median $ volume < $2M or < 252 bars)",
                         "category": cat}); continue
        if n_dev < MIN_DEV_BARS and n_hold < MIN_HOLD_BARS:
            excl.append({"symbol": s, "reason": f"insufficient eligible history (dev {n_dev} < {MIN_DEV_BARS} and "
                                                f"holdout {n_hold} < {MIN_HOLD_BARS} bars)", "category": cat}); continue
        keep.append(s)
        info[s] = {"category": cat, "asset_type": cands.get(s, {}).get("asset_type"),
                   "status": cands.get(s, {}).get("status"), "shortable": cands.get(s, {}).get("shortable", False),
                   "n_dev": n_dev, "n_hold": n_hold, "source": "alpaca_sip"}
    # duplicate / near-identical return streams (a renamed or reused ticker carrying the same security's bars, or a
    # second tracker of the same index): correlation > 0.999 over >= 250 overlapping development bars -> counted once,
    # keeping the instrument with more eligible bars
    Rd = ret[keep][ret.index <= DEV_END].to_numpy(np.float64, copy=True)
    Rd[~np.isfinite(Rd)] = np.nan
    mu, sd = np.nanmean(Rd, 0), np.nanstd(Rd, 0)
    Z = np.nan_to_num((Rd - mu) / np.where(sd > 0, sd, np.nan))
    V = (~np.isnan(Rd)).astype(np.float64)
    C = (Z.T @ Z) / np.maximum(V.T @ V, 1)
    N = V.T @ V
    np.fill_diagonal(C, 0)
    dup = set()
    cand = [(C[i, j], i, j) for i, j in zip(*np.nonzero(np.triu(C) > 0.9)) if N[i, j] >= 250]
    for _, i, j in sorted(cand, reverse=True):
        both = ~np.isnan(Rd[:, i]) & ~np.isnan(Rd[:, j])
        c = np.corrcoef(Rd[both, i], Rd[both, j])[0, 1]
        if c <= 0.999:
            continue
        a_, b_ = keep[i], keep[j]
        lo = min((a_, b_), key=lambda x: (info[x]["n_dev"] + info[x]["n_hold"], -len(x)))
        hi = b_ if lo == a_ else a_
        if lo not in dup and hi not in dup:
            dup.add(lo)
            excl.append({"symbol": lo, "reason": f"near-identical return stream to {hi} (corr {c:.4f} on {int(both.sum())} "
                                                 f"dev bars: renamed/reused ticker or same-index tracker)",
                         "category": info[lo]["category"]})
    keep = [s for s in keep if s not in dup]
    info = {s: info[s] for s in keep}
    cm = CostModel()
    adv = dv[keep].rolling(20, min_periods=5).mean()
    # round-trip cost in return units per instrument, from the median trailing ADV tier (1x)
    rt = {}
    for s in keep:
        a = float(adv[s].median())
        sp = cm.spread_bps("us_equity", a)
        rt[s] = (2 * cm._impact_bps("us_equity", sp) + cm.sec_fee_rate * 1e4) / 1e4
        info[s]["adv_median"] = a
        info[s]["rt_cost"] = rt[s]
    return {"ret": ret[keep].astype("float32"), "close": close[keep], "info": info, "excl": excl,
            "rt_cost": pd.Series(rt), "close_hour_utc": 21}


def reference_daily(root: Path) -> dict:
    out_ret, info, excl, rt = {}, {}, [], {}
    fx = pd.read_parquet(root / "reference" / "FX_all.parquet")
    fx.columns = ["date", "country", "rate"]
    fx["date"] = pd.to_datetime(fx["date"])
    for c, g in fx.groupby("country"):
        s = g.set_index("date")["rate"].astype(float).sort_index()
        s = s[s > 0]
        if c not in FX_USD_PER_UNIT:
            s = 1.0 / s
        key = "FX:" + c.replace(" ", "_")
        r = (s.shift(-1) / s - 1.0)
        zero = float((r == 0).mean())
        if zero > 0.5:
            excl.append({"symbol": key, "reason": f"pegged / stale series ({zero:.0%} unchanged days)", "category": "forex"})
            continue
        bad = (r.abs() > 0.15)
        if c == "Venezuela" or bad.mean() > 0.005:
            excl.append({"symbol": key, "reason": "unreliable (managed / hyperinflation regime breaks)", "category": "forex"})
            continue
        # managed-float stretches create long runs of zero moves; drop those bars
        r = r.where(r != 0)
        out_ret[key] = r
        rt[key] = (2.0 if c in FX_MAJOR else 8.0) / 1e4
        info[key] = {"category": "forex", "asset_type": "spot_reference", "status": "reference", "shortable": True,
                     "source": "FRED H.10 via github.com/datasets/exchange-rates", "rt_cost": rt[key]}
    for key in ("WTI_SPOT", "BRENT_SPOT", "HENRYHUB_SPOT"):
        d = pd.read_parquet(root / "reference" / f"{key}.parquet")
        s = d.set_index(pd.to_datetime(d["date"]))["close"].astype(float).sort_index()
        bad = s <= 0
        if bad.any():
            s = s[~bad]      # WTI printed negative on 2020-04-20; returns across it are dropped below
        r = s.shift(-1) / s - 1.0
        r = r.where(r.abs() < 0.5)
        out_ret[key] = r
        rt[key] = 6.0 / 1e4
        info[key] = {"category": "energy_spot", "asset_type": "spot_reference", "status": "reference", "shortable": True,
                     "source": "EIA via github.com/datasets", "rt_cost": rt[key], "note": "negative WTI print removed" if bad.any() else ""}
    ret = pd.DataFrame(out_ret).sort_index()
    for k in ret.columns:
        e = ret[k].notna()
        info[k]["n_dev"] = int(e[e.index <= DEV_END].sum())
        info[k]["n_hold"] = int(e[(e.index >= HOLD_START) & (e.index <= HOLD_END)].sum())
        if info[k]["n_hold"] < MIN_HOLD_BARS:
            excl.append({"symbol": k, "reason": f"holdout bars {info[k]['n_hold']} < {MIN_HOLD_BARS}", "category": info[k]["category"]})
    keep = [k for k in ret.columns if info[k]["n_hold"] >= MIN_HOLD_BARS]
    return {"ret": ret[keep].astype("float32"), "info": {k: info[k] for k in keep}, "excl": excl,
            "rt_cost": pd.Series({k: rt[k] for k in keep})}


def crypto_panel(root: Path, tf: str) -> dict:
    d = pd.read_parquet(root / "crypto" / f"crypto_{tf}.parquet")
    close = d.pivot(index="t", columns="symbol", values="close").sort_index()
    vol = d.pivot(index="t", columns="symbol", values="volume").reindex(close.index)
    if tf == "1Hour":
        full = pd.date_range(close.index[0], close.index[-1], freq="1h", tz="UTC")
    else:
        full = pd.date_range(close.index[0], close.index[-1], freq="1D", tz="UTC")
    close = close.reindex(full)
    vol = vol.reindex(full)
    ret = close.shift(-1) / close - 1.0
    per_day = 24 if tf == "1Hour" else 1
    dv = (close * vol).rolling(60 * per_day, min_periods=10 * per_day).median() * per_day
    elig = ret.notna() & (dv >= (MIN_MEDIAN_DV / 4))
    ret = ret.where(elig)
    info, excl, rt, keep = {}, [], {}, []
    ix = ret.index.tz_localize(None)
    min_dev = MIN_DEV_BARS * (per_day // 2 or 1)
    min_hold = MIN_HOLD_BARS * (per_day // 2 or 1)
    for s in ret.columns:
        e = ret[s].notna().to_numpy()
        n_dev = int(e[ix <= DEV_END + pd.Timedelta(days=1)].sum())
        n_hold = int(e[(ix >= HOLD_START) & (ix <= HOLD_END + pd.Timedelta(days=1))].sum())
        if n_dev < min_dev and n_hold < min_hold:
            excl.append({"symbol": s, "timeframe": tf, "category": "crypto",
                         "reason": f"insufficient liquid history (dev {n_dev} < {min_dev} and holdout {n_hold} < {min_hold} bars; "
                                   f"Alpaca crypto history starts {close[s].first_valid_index()})"})
            continue
        keep.append(s)
        spread = 4.0 if s in ("BTC/USD", "ETH/USD") else 12.0
        rt[s] = (2 * (spread / 2 + 5.0) + 2 * 25.0) / 1e4
        info[s] = {"category": "crypto" if s != "PAXG/USD" else "commodity", "asset_type": "crypto",
                   "status": "active", "shortable": False, "n_dev": n_dev, "n_hold": n_hold, "source": "alpaca_crypto",
                   "rt_cost": rt[s]}
    return {"ret": ret[keep].astype("float32"), "info": info, "excl": excl, "rt_cost": pd.Series(rt, dtype=float)}


def hourly_equity_from_min5(root: Path) -> None:
    """RTH 5-minute bars -> clock-hour closes (10:00 ... 16:00 ET; the 9:30-10:00 half hour is the first bucket);
    next-hour return inside the same session only (overnight gaps excluded)."""
    from ..chartintel.data import rth
    info_d = json.loads((root / "meta" / "daily_info.json").read_text())
    cols, info = {}, {}
    for p in sorted((root / "min5").glob("*.parquet")):
        sym = p.stem
        d = pd.read_parquet(p)
        d.index = pd.DatetimeIndex(d.index).tz_convert("UTC")
        r = rth(d[["open", "high", "low", "close", "volume"]], 5)
        if r.empty:
            continue
        end = (r.index + pd.Timedelta(minutes=5)).tz_convert("America/New_York")
        bucket = end.ceil("h")
        h = r["close"].groupby(bucket).last()
        sess = pd.Series(h.index.date, index=h.index)
        ret = (h.shift(-1) / h - 1.0).where(sess.shift(-1) == sess)
        ret.index = ret.index.tz_convert("UTC")
        cols[sym] = ret
        rt = info_d.get(sym, {}).get("rt_cost", 6e-4)
        info[sym] = {"category": info_d.get(sym, {}).get("category", "us_stock"), "asset_type": info_d.get(sym, {}).get("asset_type"),
                     "status": info_d.get(sym, {}).get("status"), "shortable": info_d.get(sym, {}).get("shortable", True),
                     "rt_cost": rt, "source": "alpaca_sip_5min_rth"}
    R = pd.DataFrame(cols).sort_index().astype("float32")
    R.to_parquet(root / "hourly_equity.parquet")
    (root / "hourly_equity_info.json").write_text(json.dumps(info))
