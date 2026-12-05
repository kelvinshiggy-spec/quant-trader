"""Resumable, paced IBKR historical download (read-only, clientId 41, never the live bot's 17).

  python -m qt.weekend.ibkr_fetch            # default list below, 1-minute bars, newest first, 1 week per request

Saves data-local/weekend/bars/ibkr/<SYM>/1m_<YYYYMMDD>.parquet per week (skip if present => resumable).
Pacing: IBKR allows at most 60 historical requests per 10 minutes and no identical request within 15 s; this
script waits 11 s between requests (~55 per 10 min) and stops a symbol after 3 empty/failed weeks in a row (end of
available history or no data permission). On Sat 2026-12-05 every request timed out (HMDS not answering, even for
free IDEALPRO FX), so this is meant to be rerun when the data farm answers (e.g. Sunday evening or Monday).
"""
from __future__ import annotations
import asyncio, sys, time
from pathlib import Path
import pandas as pd
from ib_async import IB, ContFuture, Future, Forex, Contract, Stock

ROOT = Path("data-local/weekend/bars/ibkr")
WEEKS = 104
LIST = [("EURUSD", lambda: Forex("EURUSD"), "MIDPOINT"), ("GBPUSD", lambda: Forex("GBPUSD"), "MIDPOINT"),
        ("USDJPY", lambda: Forex("USDJPY"), "MIDPOINT"), ("AUDUSD", lambda: Forex("AUDUSD"), "MIDPOINT"),
        ("XAUUSD", lambda: Contract(secType="CMDTY", symbol="XAUUSD", exchange="SMART", currency="USD"), "MIDPOINT"),
        ("MNQ", lambda: ContFuture("MNQ", "CME", currency="USD"), "TRADES"),
        ("QQQ", lambda: Stock("QQQ", "SMART", "USD"), "TRADES")]


def main(names=None):
    ib = IB()
    ib.connect("127.0.0.1", 4002, clientId=41, timeout=15, readonly=True)
    for name, mk, what in LIST:
        if names and name not in names:
            continue
        c = ib.qualifyContracts(mk())[0]
        expiries = []
        if c.secType == "CONTFUT":   # continuous futures take no end date: walk the real (expired) quarterly contracts
            det = ib.reqContractDetails(Future(c.symbol, exchange=c.exchange, currency="USD", includeExpired=True))
            expiries = sorted((d.contract for d in det), key=lambda k: k.lastTradeDateOrContractMonth)
        d = ROOT / name; d.mkdir(parents=True, exist_ok=True)
        end = pd.Timestamp("2026-12-05", tz="UTC"); misses = 0
        for _ in range(WEEKS):
            out = d / f"1m_{end:%Y%m%d}.parquet"
            if not out.exists():
                if expiries:     # front contract = first expiry more than 8 days after this week's end (roll)
                    fr = [k for k in expiries if pd.Timestamp(k.lastTradeDateOrContractMonth[:8], tz="UTC") > end + pd.Timedelta(days=8)]
                    if not fr:
                        break
                    c = fr[0]
                try:
                    bars = ib.run(asyncio.wait_for(ib.reqHistoricalDataAsync(
                        c, end.strftime("%Y%m%d-%H:%M:%S"), "1 W", "1 min", what, False, 2, timeout=0), 240)) or []
                except asyncio.TimeoutError:
                    bars = []
                time.sleep(11)
                if not bars:
                    misses += 1
                    print(name, end.date(), "empty", flush=True)
                    if misses >= 3:
                        break
                    end -= pd.Timedelta(days=7); continue
                misses = 0
                df = pd.DataFrame([(b.date, b.open, b.high, b.low, b.close, b.volume) for b in bars],
                                  columns=["t", "o", "h", "l", "c", "v"])
                df["t"] = pd.to_datetime(df["t"], utc=True)
                df["contract"] = c.localSymbol
                df.to_parquet(out)
                print(name, end.date(), len(df), flush=True)
            end -= pd.Timedelta(days=7)
    ib.disconnect()


if __name__ == "__main__":
    main(sys.argv[1:] or None)
