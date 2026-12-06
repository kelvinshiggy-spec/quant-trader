"""IBKR historical-data diagnosis (read-only, clientId 43). Logs every error/warning code the Gateway sends.

  python -m qt.weekend.diag [timeout_seconds]
Steps: server time, managed accounts (paper check), market data type 3 snapshot for QQQ / MNQ (permissions),
head timestamps, then the smallest possible bar requests (30 minutes of 1-minute bars, RTH, explicit end time),
each with a long timeout, one at a time with 15 s gaps (well inside IBKR pacing)."""
from __future__ import annotations
import asyncio, json, sys, time
import datetime as dt
from ib_async import IB, Stock, ContFuture, Future, Forex, util

T = float(sys.argv[1]) if len(sys.argv) > 1 else 150
LOG = []


def log(*a):
    s = " ".join(str(x) for x in a)
    LOG.append(f"{dt.datetime.now():%H:%M:%S} {s}")
    print(LOG[-1], flush=True)


def main():
    ib = IB()
    ib.errorEvent += lambda reqId, code, msg, c=None: log("ERR", reqId, code, msg[:200])
    ib.connect("127.0.0.1", 4002, clientId=43, timeout=20, readonly=True)
    log("server time", ib.reqCurrentTime(), "accounts", [a[:2] + "***" for a in ib.managedAccounts()])
    qqq = ib.qualifyContracts(Stock("QQQ", "SMART", "USD", primaryExchange="NASDAQ"))[0]
    mnq = ib.qualifyContracts(ContFuture("MNQ", "CME", currency="USD"))[0]
    det = ib.reqContractDetails(Future("MNQ", exchange="CME", currency="USD"))
    fronts = sorted((d.contract for d in det), key=lambda c: c.lastTradeDateOrContractMonth)[:2]
    log("QQQ", qqq.conId, "MNQ cont", mnq.conId, mnq.localSymbol, "fronts", [(c.localSymbol, c.conId) for c in fronts])
    eur = ib.qualifyContracts(Forex("EURUSD"))[0]
    # 1) delayed snapshot = market data permission check
    ib.reqMarketDataType(3)
    for c in (qqq, fronts[0], eur):
        t = ib.reqMktData(c, "", True, False)
        ib.sleep(12)
        log("snapshot", c.localSymbol or c.symbol, "type", t.marketDataType, "last", t.last, "close", t.close,
            "bid", t.bid, "ask", t.ask)
    # 2) head timestamps + smallest bar requests
    end_fri = "20261204-21:00:00"   # UTC form (10314 was returned for the US/Eastern form on futures)
    tests = [(qqq, "TRADES", end_fri, "1800 S", "1 min", 1), (fronts[0], "TRADES", end_fri, "1800 S", "1 min", 1),
             (eur, "MIDPOINT", end_fri, "1800 S", "1 min", 0), (qqq, "TRADES", "", "1 D", "1 hour", 1),
             (fronts[0], "TRADES", "", "1 D", "1 hour", 0), (qqq, "ADJUSTED_LAST", "", "5 D", "1 day", 1)]
    res = []
    for c, what, end, dur, size, rth in tests:
        t0 = time.time()
        try:
            b = ib.run(asyncio.wait_for(ib.reqHistoricalDataAsync(c, end, dur, size, what, bool(rth), 1, timeout=0), T))
            n = len(b or [])
            log("bars", c.localSymbol or c.symbol, what, end or "now", dur, size, "->", n,
                f"{time.time() - t0:.1f}s", b[0] if n else "", b[-1] if n else "")
        except asyncio.TimeoutError:
            n = -1
            log("bars", c.localSymbol or c.symbol, what, end or "now", dur, size, "-> TIMEOUT", f"{T:.0f}s")
        res.append(dict(sym=c.localSymbol or c.symbol, what=what, end=end, dur=dur, size=size, n=n,
                        secs=round(time.time() - t0, 1)))
        ib.sleep(15)
    for c, what in ((qqq, "TRADES"), (fronts[0], "TRADES")):
        try:
            h = ib.run(asyncio.wait_for(ib.reqHeadTimeStampAsync(c, what, True, 1), T))
            log("head", c.localSymbol or c.symbol, h)
        except asyncio.TimeoutError:
            log("head", c.localSymbol or c.symbol, "TIMEOUT")
    ib.disconnect()
    json.dump(dict(results=res, log=LOG), open(f"data-local/weekend/diag_{dt.datetime.now():%Y%m%d_%H%M}.json", "w"),
              indent=1, default=str)


if __name__ == "__main__":
    main()
