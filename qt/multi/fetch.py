"""Fetch history for the multi-market study from Alpaca (the only market-data source this project has).

Stocks/ETFs: SIP, split+dividend adjusted for daily, split adjusted for minute. Crypto: Alpaca US crypto venue.
Output: data/multi/{min1,daily}/<SYMBOL>.parquet with columns t,o,h,l,c,v (t = UTC).
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from qt.daytrade.fetch import LIM, _session

ROOT = Path(os.environ.get("QT_MULTI_ROOT", "data/multi"))
METALS_1M = ["GLD", "IAU", "SLV", "GDX", "USO"]
CRYPTO = ["BTC/USD", "ETH/USD", "SOL/USD"]
DAILY_ETF = ["GLD", "IAU", "SLV", "GDX", "GDXJ", "USO", "UNG", "DBA", "DBC", "CPER", "PPLT", "PALL",
             "UUP", "FXE", "FXY", "FXB", "FXA", "FXC", "SPY", "QQQ", "IWM", "TLT"]


def _get(url, params):
    out, tok = [], None
    while True:
        p = dict(params)
        if tok:
            p["page_token"] = tok
        for attempt in range(8):
            LIM.wait()
            try:
                r = _session().get(url, params=p, timeout=60)
            except Exception:
                time.sleep(2 * (attempt + 1)); continue
            if r.status_code in (429,) or r.status_code >= 500:
                time.sleep(4 * (attempt + 1)); continue
            r.raise_for_status(); break
        else:
            raise RuntimeError("fetch failed")
        js = r.json()
        for sym, bars in (js.get("bars") or {}).items():
            for b in bars:
                out.append((sym, b["t"], b["o"], b["h"], b["l"], b["c"], b["v"]))
        tok = js.get("next_page_token")
        if not tok:
            break
    df = pd.DataFrame(out, columns=["symbol", "t", "o", "h", "l", "c", "v"])
    df["t"] = pd.to_datetime(df["t"], utc=True)
    return df


def stock(sym, tf, start, end, adj, feed="sip"):
    return _get("https://data.alpaca.markets/v2/stocks/bars",
                dict(symbols=sym, timeframe=tf, start=start, end=end, adjustment=adj, feed=feed, limit=10000))


def crypto(sym, tf, start, end):
    return _get("https://data.alpaca.markets/v1beta3/crypto/us/bars",
                dict(symbols=sym, timeframe=tf, start=start, end=end, limit=10000))


def save(df, sub, sym):
    d = ROOT / sub
    d.mkdir(parents=True, exist_ok=True)
    df.drop(columns="symbol").to_parquet(d / f"{sym.replace('/', '')}.parquet")
    print(sub, sym, len(df), flush=True)


def main():
    end = "2026-12-01T00:00:00Z"
    jobs = []
    for s in DAILY_ETF:
        jobs.append(lambda s=s: save(stock(s, "1Day", "2016-01-01", end, "all"), "daily", s))
    for s in CRYPTO:
        jobs.append(lambda s=s: save(crypto(s, "1Day", "2021-01-01", end), "daily", s))
    for s in METALS_1M:
        jobs.append(lambda s=s: save(stock(s, "1Min", "2024-01-01", end, "split"), "min1", s))
    for s in CRYPTO:
        jobs.append(lambda s=s: save(crypto(s, "1Min", "2024-01-01", end), "min1", s))
    with ThreadPoolExecutor(6) as ex:
        for f in [ex.submit(j) for j in jobs]:
            try:
                f.result()
            except Exception as e:  # keep going, report
                print("ERR", e, file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
