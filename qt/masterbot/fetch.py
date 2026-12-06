"""Free Alpaca 1-minute bars for the master-bot retest into data/ict/min1/<SYM>.parquet (same format as qt/ictlab).
Equities: SIP, split-adjusted, 04:00-16:00 ET, 2016-01 .. 2026-12-05. Crypto: Alpaca venue 2021+.
Universe fixed 2026-12-06 before any result (survivorship caveat: names chosen in 2026)."""
from __future__ import annotations
import sys
from concurrent.futures import ThreadPoolExecutor
from qt.ictlab import fetch as F

F.Y0, F.END = 2016, '2026-12-05'
ETF = ['QQQ', 'SPY', 'IWM', 'DIA', 'GLD', 'SLV', 'USO', 'TLT', 'XLK', 'SMH', 'FXE', 'FXY', 'UUP']
STOCKS = ['TSLA', 'NVDA', 'AMD', 'AAPL', 'AMZN', 'MSFT', 'META', 'GOOGL', 'AVGO', 'NFLX']
CRYPTO = ['BTC/USD', 'ETH/USD', 'SOL/USD']

if __name__ == '__main__':
    F.OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as ex:
        futs = [ex.submit(F.eq_job, s) for s in ETF + STOCKS] + [ex.submit(F.crypto_job, s) for s in CRYPTO]
        for f in futs:
            print(*f.result(), flush=True)
