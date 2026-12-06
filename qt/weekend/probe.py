"""Probe which IBKR historical bars the paper account can fetch without paid subscriptions.
Read-only: reqContractDetails / reqHeadTimeStamp / reqHistoricalData only. clientId 41."""
import asyncio, json, sys, time
from ib_async import IB, Stock, Future, ContFuture, Forex, Crypto, Index, Contract, util

CID = 41
TESTS = [
    ("QQQ", lambda: Stock("QQQ", "SMART", "USD")),
    ("SPY", lambda: Stock("SPY", "SMART", "USD")),
    ("EURUSD", lambda: Forex("EURUSD")),
    ("USDJPY", lambda: Forex("USDJPY")),
    ("XAUUSD", lambda: Contract(secType="CMDTY", symbol="XAUUSD", exchange="SMART", currency="USD")),
    ("BTC", lambda: Crypto("BTC", "PAXOS", "USD")),
    ("SPX", lambda: Index("SPX", "CBOE", "USD")),
    ("NDX", lambda: Index("NDX", "NASDAQ", "USD")),
    ("ES", lambda: ContFuture("ES", "CME", currency="USD")),
    ("MES", lambda: ContFuture("MES", "CME", currency="USD")),
    ("MGC", lambda: ContFuture("MGC", "COMEX", currency="USD")),
    ("MCL", lambda: ContFuture("MCL", "NYMEX", currency="USD")),
    ("M6E", lambda: ContFuture("M6E", "CME", currency="USD")),
    ("ZN", lambda: ContFuture("ZN", "CBOT", currency="USD")),
]

def hist(ib, c, dur, size, what):
    try:
        return ib.run(asyncio.wait_for(ib.reqHistoricalDataAsync(c, "", dur, size, what, False, 2), 30)) or []
    except asyncio.TimeoutError:
        return []

def main():
    ib = IB()
    errs = []
    ib.errorEvent += lambda reqId, code, msg, c=None: errs.append((code, msg[:160]))
    ib.connect("127.0.0.1", 4002, clientId=CID, timeout=15, readonly=True)
    out = {}
    for name, mk in TESTS:
        errs.clear(); r = {"name": name}
        try:
            c = ib.qualifyContracts(mk())
            if not c or c[0] is None:
                r["status"] = "unqualified"; r["errors"] = list(errs); out[name] = r; print(r); continue
            c = c[0]
            what = "MIDPOINT" if c.secType in ("CASH", "CMDTY") else ("AGGTRADES" if c.secType == "CRYPTO" else "TRADES")
            r["what"] = what
            try:
                head = ib.run(asyncio.wait_for(ib.reqHeadTimeStampAsync(c, what, False, 2), 12)); r["head"] = str(head)
            except Exception as e:
                r["head_err"] = str(e)[:120]
            bars = hist(ib, c, "2 D", "1 min", what)
            r["bars_1m_2d"] = len(bars)
            if bars: r["first"], r["last"] = str(bars[0].date), str(bars[-1].date)
            time.sleep(2)
            bars = hist(ib, c, "1 Y", "1 day", what)
            r["bars_1d_1y"] = len(bars)
        except Exception as e:
            r["exc"] = str(e)[:200]
        r["errors"] = list(errs)
        out[name] = r; print(json.dumps(r), flush=True)
        json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "probe.json", "w"), indent=1)
        time.sleep(3)
    ib.disconnect()
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "probe.json", "w"), indent=1)

if __name__ == "__main__":
    main()
