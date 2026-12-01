"""Fast multi-symbol Alpaca data fetcher (free plan, SIP history, split-adjusted) with a rate limiter.

Layout under data/dt/:
  assets.json                         tradable US equities
  daily/<chunk>.parquet               daily bars for all symbols (long format)
  open5/<YYYY-MM-DD>.parquet          first 5-minute bar (09:30-09:35 ET) for every prefiltered symbol
  min1/<YYYY-MM-DD>.parquet           1-minute regular-session bars for that day's scanner picks
  index1/<SYM>.parquet                1-minute bars for index ETFs (SPY, QQQ, IWM) over the whole window
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import pandas as pd
import requests

BASE = "https://data.alpaca.markets/v2/stocks/bars"
ROOT = Path(os.environ.get("QT_DT_ROOT", "data/dt"))


class Limiter:
    def __init__(self, per_min: int = 190):
        self.gap = 60.0 / per_min
        self.lock = threading.Lock()
        self.next = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next)
            self.next = t + self.gap
        d = t - time.monotonic()
        if d > 0:
            time.sleep(d)


LIM = Limiter(int(os.environ.get('QT_RPM', '190')))
_S = threading.local()


def _session():
    if not hasattr(_S, "s"):
        s = requests.Session()
        s.headers.update({"APCA-API-KEY-ID": os.environ["ALPACA_PAPER_API_KEY"],
                          "APCA-API-SECRET-KEY": os.environ["ALPACA_PAPER_API_SECRET"]})
        _S.s = s
    return _S.s


def get_bars(symbols, timeframe, start, end, adjustment="split", feed="sip") -> pd.DataFrame:
    """Return long frame: symbol, t (UTC), o h l c v n vw."""
    rows = []
    if feed == "sip":   # free plan: SIP bars must end at least 15 minutes ago, never in the future
        lim = pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=16)
        if pd.Timestamp(end) > lim:
            end = lim.strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {"symbols": ",".join(symbols), "timeframe": timeframe, "start": start, "end": end,
              "adjustment": adjustment, "feed": feed, "limit": 10000, "sort": "asc"}
    tok = None
    while True:
        if tok:
            params["page_token"] = tok
        for attempt in range(8):
            LIM.wait()
            try:
                r = _session().get(BASE, params=params, timeout=60)
            except requests.RequestException:
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code >= 500:
                time.sleep(3 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        else:
            raise RuntimeError(f"fetch failed {timeframe} {start}")
        js = r.json()
        for sym, bars in (js.get("bars") or {}).items():
            for b in bars:
                b["symbol"] = sym
                rows.append(b)
        tok = js.get("next_page_token")
        if not tok:
            break
    if not rows:
        return pd.DataFrame(columns=["symbol", "t", "o", "h", "l", "c", "v", "n", "vw"])
    df = pd.DataFrame(rows)
    df["t"] = pd.to_datetime(df["t"], utc=True)
    return df[["symbol", "t", "o", "h", "l", "c", "v", "n", "vw"]]


def assets() -> list[dict]:
    p = ROOT / "assets.json"
    if p.exists():
        return json.loads(p.read_text())
    r = _session().get("https://paper-api.alpaca.markets/v2/assets",
                       params={"status": "active", "asset_class": "us_equity"}, timeout=60)
    r.raise_for_status()
    a = [x for x in r.json() if x.get("tradable") and x.get("exchange") in ("NYSE", "NASDAQ", "AMEX", "ARCA", "BATS")]
    ROOT.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(a))
    return a
