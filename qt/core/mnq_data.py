"""Free actual-MNQ data collection and the QQQ-proxy vs MNQ signal check (no paid data).

Source: Yahoo Finance's public chart endpoint for the continuous front-month contract MNQ=F. Free, no key, but
unofficial: it only serves 1-minute bars for roughly the last 30 days (max 7 days per request), has no SLA, and
Yahoo's terms limit it to personal use. So we collect it every day after the close and keep it, building a real
MNQ 1-minute archive going forward (data/mnq/MNQ_1m.parquet). This is the only free intraday MNQ source found;
multi-year MNQ history is not available for free (see docs/FORWARD_TEST.md, "MNQ data").

compare() replays the frozen champion's decisions (VWAP-confirmed noise-area checks, half-hourly) on the actual MNQ
minutes and on QQQ for the same sessions, each with its own 14-session noise band, and reports how often the
position after each check agrees, plus the per-day P&L of the bare signal legs in MNQ dollars on both.
"""
from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import noise_area as na

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}"


def fetch_yahoo(sym: str = "MNQ=F", days: int = 29, session=None) -> pd.DataFrame:
    """1-minute bars for the last `days` days (Yahoo limit ~30), in 7-day chunks. Returns t (UTC), o, h, l, c, v."""
    import requests
    s = session or requests.Session()
    s.headers.setdefault("User-Agent", "Mozilla/5.0 (research data collector)")
    end = int(time.time()); out = []
    start = end - days * 86400
    a = start
    while a < end:
        b = min(a + 7 * 86400, end)
        for k in range(4):     # Yahoo rate-limits (429) cloud addresses; back off and retry
            r = s.get(URL.format(sym=sym), params={"interval": "1m", "period1": a, "period2": b, "includePrePost": "true"},
                      timeout=30)
            if r.status_code != 429:
                break
            time.sleep(20 * (k + 1))
        r.raise_for_status()
        res = (r.json().get("chart", {}).get("result") or [None])[0]
        if res and res.get("timestamp"):
            q = res["indicators"]["quote"][0]
            out.append(pd.DataFrame({"t": pd.to_datetime(res["timestamp"], unit="s", utc=True), "o": q["open"],
                                     "h": q["high"], "l": q["low"], "c": q["close"], "v": q["volume"]}))
        a = b
        time.sleep(5)
    if not out:
        return pd.DataFrame(columns=["t", "o", "h", "l", "c", "v"])
    df = pd.concat(out).dropna(subset=["c"]).drop_duplicates("t").sort_values("t")
    df["v"] = df["v"].fillna(0)
    return df.reset_index(drop=True)


def append_archive(df: pd.DataFrame, data_dir: str | Path) -> tuple[Path, int]:
    p = Path(data_dir) / "mnq" / "MNQ_1m.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        df = pd.concat([pd.read_parquet(p), df]).drop_duplicates("t", keep="last").sort_values("t")
    df.to_parquet(p, index=False)
    return p, len(df)


def _paths(df):
    days, M, full = na.minute_matrix(df)
    return days, M, full


def _positions(c, o, v, tp, sigma, prev_close):
    ub, lb = na.bands(o[0], prev_close, sigma)
    vw = np.cumsum(tp * v) / np.maximum(np.cumsum(v), 1)
    pos, out, legs, ent = 0, [], [], 0.0
    for t in na.CHECKS:
        old = pos
        ex, pos = na.decide(pos, c[t], ub[t], lb[t], vw[t], vwap_confirm=True)
        if ex:
            legs.append(old * (o[t + 1] - ent))
        if pos != 0 and (ex or old == 0):
            ent = o[t + 1]
        out.append(pos)
    if pos:
        legs.append(pos * (c[389] - ent))
    return out, legs


def compare(qqq: pd.DataFrame, mnq: pd.DataFrame) -> dict:
    """Per-session agreement of the champion's check decisions on QQQ vs actual MNQ (each with its own bands)."""
    dq, Mq, fq = _paths(qqq); dm, Mm, fm = _paths(mnq)
    iq = {d: i for i, d in enumerate(dq)}; im = {d: i for i, d in enumerate(dm)}
    rows = []
    for d in sorted(set(dq) & set(dm)):
        i, j = iq[d], im[d]
        if i < na.LOOKBACK or j < na.LOOKBACK or not fq[i] or not fm[j]:
            continue
        sq = na.sigma_curve(Mq["c"][i - na.LOOKBACK:i], Mq["o"][i - na.LOOKBACK:i, 0])
        sm = na.sigma_curve(Mm["c"][j - na.LOOKBACK:j], Mm["o"][j - na.LOOKBACK:j, 0])
        pq, lq = _positions(Mq["c"][i], Mq["o"][i], Mq["v"][i], Mq["tp"][i], sq, Mq["c"][i - 1, 389])
        pm, lm = _positions(Mm["c"][j], Mm["o"][j], Mm["v"][j], Mm["tp"][j], sm, Mm["c"][j - 1, 389])
        rows.append({"date": str(d), "agree": float(np.mean(np.array(pq) == np.array(pm))),
                     "qqq_mnq_usd": round(sum(lq) * 82 - 1.24 * len(lq), 2), "mnq_usd": round(sum(lm) * 2 - 1.24 * len(lm), 2),
                     "qqq_legs": len(lq), "mnq_legs": len(lm)})
    if not rows:
        return {"sessions": 0, "note": f"needs {na.LOOKBACK + 1}+ full sessions of both"}
    R = pd.DataFrame(rows)
    return {"sessions": len(R), "first": R["date"].iloc[0], "last": R["date"].iloc[-1],
            "check_agreement": round(float(R["agree"].mean()), 3),
            "days_fully_agreeing": round(float((R["agree"] == 1).mean()), 3),
            "qqq_proxy_usd": round(float(R["qqq_mnq_usd"].sum()), 2), "actual_mnq_usd": round(float(R["mnq_usd"].sum()), 2),
            "pnl_corr": round(float(R[["qqq_mnq_usd", "mnq_usd"]].corr().iloc[0, 1]), 3) if len(R) > 2 else None,
            "days": rows[-30:],
            "basis": "bare signal legs (no stop/target), MNQ $2/pt and QQQ x $82, $1.24 per leg; Yahoo MNQ=F front month"}
