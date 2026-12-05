"""Incremental, rate-limited downloader for the astro study (free sources only, parquet cache).

    python -m qt.astro.fetch daily   ROOT      # all discovered Alpaca equities/ETFs, 1Day, 2016-01-01..END
    python -m qt.astro.fetch crypto  ROOT      # all Alpaca crypto USD pairs, 1Day + 1Hour
    python -m qt.astro.fetch intraday ROOT SYMBOLS_FILE   # 5Min SIP bars for the point-in-time liquid subset
    python -m qt.astro.fetch reference ROOT    # FRED/EIA mirrors on GitHub (FX, WTI, Brent, Henry Hub)
A batch already on disk is never downloaded again (incremental); delete its file to refresh it.
"""
from __future__ import annotations

import io
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

from .discover import FX_URL, GITHUB_SERIES, _headers

START = "2016-01-01"
END = "2026-12-04"
STOCK_URL = "https://data.alpaca.markets/v2/stocks/bars"
CRYPTO_URL = "https://data.alpaca.markets/v1beta3/crypto/us/bars"


class Limiter:
    def __init__(self, per_min: int = 180):
        self.gap = 60.0 / per_min
        self.lock = threading.Lock()
        self.next = 0.0

    def wait(self):
        with self.lock:
            now = time.time()
            t = max(now, self.next)
            self.next = t + self.gap
        time.sleep(max(0.0, t - now))


LIM = Limiter(int(os.environ.get("ASTRO_RPM", "180")))
_S = threading.local()


def _sess():
    if not hasattr(_S, "s"):
        _S.s = requests.Session()
        _S.s.headers.update(_headers())
    return _S.s


def get_bars(url: str, params: dict) -> pd.DataFrame:
    rows, tok = [], None
    while True:
        p = dict(params)
        if tok:
            p["page_token"] = tok
        for attempt in range(10):
            LIM.wait()
            try:
                r = _sess().get(url, params=p, timeout=90)
            except Exception:  # noqa: BLE001
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        else:
            raise RuntimeError(f"fetch failed {params.get('symbols')}")
        js = r.json()
        for sym, bars in (js.get("bars") or {}).items():
            for b in bars:
                rows.append((sym, b["t"], b["o"], b["h"], b["l"], b["c"], b["v"], b.get("vw"), b.get("n")))
        tok = js.get("next_page_token")
        if not tok:
            break
    df = pd.DataFrame(rows, columns=["symbol", "t", "open", "high", "low", "close", "volume", "vwap", "trade_count"])
    df["t"] = pd.to_datetime(df["t"], utc=True)
    return df


def _batches(items, n):
    return [items[i:i + n] for i in range(0, len(items), n)]


def fetch_daily(root: Path):
    cands = json.loads((root / "meta" / "universe_candidates.json").read_text())
    syms = sorted(c["symbol"] for c in cands if c["source"] == "alpaca" and c["asset_class"] == "us_equity")
    out = root / "daily_raw"
    out.mkdir(parents=True, exist_ok=True)

    def job(i_b):
        i, b = i_b
        p = out / f"batch_{i:04d}.parquet"
        if p.exists():
            return 0
        df = get_bars(STOCK_URL, dict(symbols=",".join(b), timeframe="1Day", start=START, end=END,
                                      adjustment="all", feed="sip", limit=10000))
        df.to_parquet(p)
        return len(df)

    t0 = time.time()
    with ThreadPoolExecutor(3) as ex:
        for k, n in enumerate(ex.map(job, list(enumerate(_batches(syms, 100))))):
            if k % 10 == 0:
                print(f"daily batch {k} rows {n} {time.time() - t0:.0f}s", flush=True)


def fetch_crypto(root: Path):
    cands = json.loads((root / "meta" / "universe_candidates.json").read_text())
    syms = sorted(c["symbol"] for c in cands if c["asset_class"] == "crypto")
    out = root / "crypto"
    out.mkdir(parents=True, exist_ok=True)
    for tf, start in (("1Day", "2015-01-01"), ("1Hour", "2015-01-01")):
        p = out / f"crypto_{tf}.parquet"
        if p.exists():
            continue
        df = get_bars(CRYPTO_URL, dict(symbols=",".join(syms), timeframe=tf, start=start, end=END, limit=10000))
        df.to_parquet(p)
        print(tf, len(df), flush=True)


def fetch_intraday(root: Path, symbols_file: Path, tf: str = "5Min", start: str = "2019-01-01", limit_n: int = 0):
    syms = [s.strip() for s in symbols_file.read_text().split() if s.strip()]
    if limit_n:
        syms = syms[:limit_n]
    out = root / ("min5" if tf == "5Min" else "hour1")
    out.mkdir(parents=True, exist_ok=True)

    def job(s):
        p = out / f"{s}.parquet"
        if p.exists():
            return s, -1
        df = get_bars(STOCK_URL, dict(symbols=s, timeframe=tf, start=start, end=END,
                                      adjustment="all", feed="sip", limit=10000))
        df.drop(columns=["symbol"]).set_index("t").to_parquet(p)
        return s, len(df)

    t0 = time.time()
    with ThreadPoolExecutor(3) as ex:
        for k, (s, n) in enumerate(ex.map(job, syms)):
            print(f"5min {k} {s} {n} {time.time() - t0:.0f}s", flush=True)


def fetch_reference(root: Path):
    out = root / "reference"
    out.mkdir(parents=True, exist_ok=True)
    for key, (url, _cat, _proxy) in GITHUB_SERIES.items():
        txt = requests.get(url, timeout=120).text
        df = pd.read_csv(io.StringIO(txt))
        df.columns = ["date", "close"]
        df.to_parquet(out / f"{key}.parquet")
    txt = requests.get(FX_URL, timeout=300).text
    pd.read_csv(io.StringIO(txt)).to_parquet(out / "FX_all.parquet")


if __name__ == "__main__":
    what, root = sys.argv[1], Path(sys.argv[2])
    {"daily": lambda: fetch_daily(root), "crypto": lambda: fetch_crypto(root),
     "reference": lambda: fetch_reference(root),
     "intraday": lambda: fetch_intraday(root, Path(sys.argv[3]), "5Min", "2019-01-01"),
     "hourly": lambda: fetch_intraday(root, Path(sys.argv[3]), "1Hour", "2018-01-01")}[what]()
