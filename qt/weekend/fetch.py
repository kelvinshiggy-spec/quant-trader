"""Free historical bar downloads for the weekend study, cached per (source, symbol, year) so a rerun resumes.

  python -m qt.weekend.fetch alpaca  QQQ SPY ...      # Alpaca SIP 1-minute, 2016-01-01 .. 2026-12-04 (free plan)
  python -m qt.weekend.fetch crypto  BTC/USD ...      # Alpaca crypto 1-minute, 2021-01-01 .. 2026-12-04
  python -m qt.weekend.fetch yahoo   MNQ=F NQ=F ...   # Yahoo chart API: 1m (last ~30 d), 5m (60 d), 1h (730 d), 1d

Output: data-local/weekend/bars/<source>/<SYM>/<tf>_<year>.parquet with columns t (UTC), o, h, l, c, v.
Alpaca credentials come from .env.local (never printed). Pacing: Alpaca <= 150 requests/min (the live bot shares
the 200/min limit), Yahoo 1 request/1.5 s.
"""
from __future__ import annotations
import os, sys, time
from pathlib import Path
import pandas as pd
import requests

ROOT = Path(os.environ.get("QT_WEEKEND_DATA", "data-local/weekend/bars"))
END = "2026-12-05T00:00:00Z"
UA = {"User-Agent": "Mozilla/5.0 (research script)"}


def _env():
    p = Path(".env.local")
    if p.exists():
        for ln in p.read_text().splitlines():
            if "=" in ln and not ln.startswith("#"):
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


class Pace:
    def __init__(self, per_min):
        self.gap, self.next = 60.0 / per_min, 0.0

    def wait(self):
        d = self.next - time.monotonic()
        if d > 0:
            time.sleep(d)
        self.next = time.monotonic() + self.gap


def _get(sess, url, params, pace):
    for attempt in range(10):
        pace.wait()
        try:
            r = sess.get(url, params=params, timeout=60)
        except requests.RequestException:
            time.sleep(3 * (attempt + 1)); continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(5 * (attempt + 1)); continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"failed {url} {params.get('start')}")


def _alpaca_year(sess, url, sym, year, start0, pace, key="bars"):
    out = ROOT / ("alpaca" if "stocks" in url else "crypto") / sym.replace("/", "") / f"1m_{year}.parquet"
    if out.exists():
        return out
    start = max(pd.Timestamp(f"{year}-01-01", tz="UTC"), pd.Timestamp(start0, tz="UTC"))
    end = min(pd.Timestamp(f"{year + 1}-01-01", tz="UTC"), pd.Timestamp(END))
    if start >= end:
        return None
    p = {"symbols": sym, "timeframe": "1Min", "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
         "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 10000, "sort": "asc"}
    if "stocks" in url:
        p.update(feed="sip", adjustment="split")
    rows, tok = [], None
    while True:
        if tok:
            p["page_token"] = tok
        js = _get(sess, url, p, pace)
        rows += (js.get(key) or {}).get(sym, [])
        tok = js.get("next_page_token")
        if not tok:
            break
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"]) if rows else pd.DataFrame(columns=["t", "o", "h", "l", "c", "v"])
    df = df[["t", "o", "h", "l", "c", "v"]]
    df["t"] = pd.to_datetime(df["t"], utc=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    return out


def alpaca(syms, crypto=False):
    _env()
    s = requests.Session()
    s.headers.update({"APCA-API-KEY-ID": os.environ["ALPACA_PAPER_API_KEY"],
                      "APCA-API-SECRET-KEY": os.environ["ALPACA_PAPER_API_SECRET"]})
    url = ("https://data.alpaca.markets/v1beta3/crypto/us/bars" if crypto
           else "https://data.alpaca.markets/v2/stocks/bars")
    pace = Pace(150)
    y0 = 2021 if crypto else 2016
    for sym in syms:
        for y in range(y0, 2027):
            p = _alpaca_year(s, url, sym, y, f"{y0}-01-01", pace)
            print(sym, y, p, flush=True)


YF = {"1m": ("7d", 4), "5m": ("60d", 1), "1h": ("730d", 1), "1d": ("max", 1)}


def yahoo(syms):
    s = requests.Session(); s.headers.update(UA)
    pace = Pace(40)
    now = int(pd.Timestamp(END).timestamp())
    for sym in syms:
        d = ROOT / "yahoo" / sym.replace("=", "_").replace("^", "I_")
        d.mkdir(parents=True, exist_ok=True)
        for tf, (rng, chunks) in YF.items():
            out = d / f"{tf}_all.parquet"
            if out.exists():
                continue
            frames = []
            if tf == "1m":    # 1-minute: 7-day windows, ~30 days back
                for k in range(chunks + 1):
                    p2 = now - k * 7 * 86400
                    p1 = p2 - 7 * 86400
                    frames.append(_yf(s, sym, tf, pace, period1=p1, period2=p2))
            else:
                frames.append(_yf(s, sym, tf, pace, range=rng))
            df = pd.concat([f for f in frames if f is not None and len(f)], ignore_index=True) if any(
                f is not None and len(f) for f in frames) else pd.DataFrame(columns=["t", "o", "h", "l", "c", "v"])
            df = df.drop_duplicates("t").sort_values("t").reset_index(drop=True)
            df.to_parquet(out)
            print(sym, tf, len(df), (df["t"].min(), df["t"].max()) if len(df) else "", flush=True)


def _yf(s, sym, tf, pace, **kw):
    p = {"interval": tf, "includePrePost": "true", "events": ""}
    p.update({k: str(v) for k, v in kw.items()})
    try:
        js = _get(s, f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}", p, pace)
    except Exception as e:  # noqa: BLE001
        print("yahoo fail", sym, tf, str(e)[:100], flush=True)
        return None
    r = (js.get("chart") or {}).get("result") or []
    if not r or not r[0].get("timestamp"):
        return None
    q = r[0]["indicators"]["quote"][0]
    df = pd.DataFrame({"t": pd.to_datetime(r[0]["timestamp"], unit="s", utc=True), "o": q["open"], "h": q["high"],
                       "l": q["low"], "c": q["close"], "v": q["volume"]})
    return df.dropna(subset=["o", "h", "l", "c"])


if __name__ == "__main__":
    kind, syms = sys.argv[1], sys.argv[2:]
    {"alpaca": lambda: alpaca(syms), "crypto": lambda: alpaca(syms, crypto=True), "yahoo": lambda: yahoo(syms)}[kind]()
