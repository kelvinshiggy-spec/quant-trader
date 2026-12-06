"""IBKR paper verification for the master bot (spec section 5). Runs on Kelvin's Mac next to IB Gateway.

  .venv/bin/python -m qt.masterbot.ibkr_verify [out.json]

Uses clientId 51 (the running bot is 17; the weekend diagnostics used 41-43), so the bot is not touched.
Refuses anything but a paper (DU...) account on port 4002. Steps, all logged:
 1 connection, server clock, account type, account summary, positions, open orders
 2 contract specs (multiplier, tick, hours, expiry) for the futures, ETFs, FX and crypto in the spec
 3 market-data permission per contract (delayed snapshot; error codes 10167/10089/354 recorded)
 4 initial/maintenance margin and commission per 1 contract via what-if orders (nothing is placed)
 5 one small historical-bar request (MNQ, EURUSD) with a 45 s timeout
 6 order placement + cancellation: BUY 1 MNQ LIMIT at 50% below the last price (cannot fill), DAY, then cancel;
   positions are compared before and after
 7 automatic reconnection: disconnect, reconnect, time it
No market or marketable order is ever sent."""
from __future__ import annotations
import asyncio, json, math, sys, time
import datetime as dt
from ib_async import IB, Stock, Future, Forex, Crypto, LimitOrder, MarketOrder

CID, PORT = 51, 4002
FUTS = [('MNQ', 'CME'), ('NQ', 'CME'), ('MES', 'CME'), ('ES', 'CME'), ('MYM', 'CBOT'), ('YM', 'CBOT'),
        ('M2K', 'CME'), ('RTY', 'CME'), ('MGC', 'COMEX'), ('GC', 'COMEX'), ('MCL', 'NYMEX'), ('CL', 'NYMEX'),
        ('M6E', 'CME'), ('6E', 'CME')]
OUT, ERRS = {'started': dt.datetime.utcnow().isoformat() + 'Z', 'steps': {}}, []


def front(ib, sym, exch):
    det = ib.reqContractDetails(Future(sym, exchange=exch, currency='USD'))
    today = dt.date.today().strftime('%Y%m%d')
    det = [d for d in det if d.contract.lastTradeDateOrContractMonth[:8] > today]
    det.sort(key=lambda d: d.contract.lastTradeDateOrContractMonth)
    return det[0] if det else None


def main(path):
    ib = IB()
    ib.errorEvent += lambda reqId, code, msg, c=None: ERRS.append(dict(req=reqId, code=code, msg=msg[:200],
                                                                       sym=getattr(c, 'localSymbol', '') if c else ''))
    t0 = time.time()
    ib.connect('127.0.0.1', PORT, clientId=CID, timeout=20)
    acct = ib.managedAccounts()
    S = OUT['steps']
    S['connect'] = dict(secs=round(time.time() - t0, 2), server_time=str(ib.reqCurrentTime()),
                        local_utc=dt.datetime.utcnow().isoformat(), accounts=[a[:3] + '***' for a in acct],
                        paper=all(a.startswith('DU') for a in acct))
    if not S['connect']['paper']:
        raise SystemExit('not a paper account: refusing')
    summ = {v.tag: v.value for v in ib.accountSummary() if v.tag in
            ('NetLiquidation', 'AvailableFunds', 'BuyingPower', 'InitMarginReq', 'MaintMarginReq', 'AccountType')}
    pos0 = [(p.contract.localSymbol, p.position, p.avgCost) for p in ib.positions()]
    oo = [(t.contract.localSymbol, t.order.action, t.order.orderType, t.orderStatus.status) for t in ib.reqAllOpenOrders()]
    S['account'] = dict(summary=summ, positions=pos0, open_orders_all_clients=oo)
    # 2-4 contracts, permissions, margin
    ib.reqMarketDataType(3)
    specs = {}
    for sym, exch in FUTS:
        e0 = len(ERRS)
        d = front(ib, sym, exch)
        if d is None:
            specs[sym] = dict(status='no contract'); continue
        c = d.contract
        r = dict(local=c.localSymbol, conId=c.conId, expiry=c.lastTradeDateOrContractMonth, mult=c.multiplier,
                 tick=d.minTick, tz=d.timeZoneId, trading_hours=d.tradingHours[:120], liquid_hours=d.liquidHours[:120],
                 long_name=d.longName)
        t = ib.reqMktData(c, '', True, False); ib.sleep(4)
        r['snapshot'] = dict(type=t.marketDataType, last=None if math.isnan(t.last or float('nan')) else t.last,
                             close=None if math.isnan(t.close or float('nan')) else t.close)
        try:
            w = ib.whatIfOrder(c, MarketOrder('BUY', 1))
            r['whatif'] = dict(init=w.initMarginChange, maint=w.maintMarginChange, commission=w.commission,
                               min_comm=w.minCommission, max_comm=w.maxCommission)
        except Exception as e:
            r['whatif_err'] = str(e)[:160]
        r['errors'] = [x for x in ERRS[e0:]]
        specs[sym] = r; print(sym, json.dumps(r)[:300], flush=True)
    for name, c in (('QQQ', Stock('QQQ', 'SMART', 'USD', primaryExchange='NASDAQ')), ('SPY', Stock('SPY', 'SMART', 'USD', primaryExchange='ARCA')),
                    ('EURUSD', Forex('EURUSD')), ('GBPUSD', Forex('GBPUSD')), ('USDJPY', Forex('USDJPY')),
                    ('BTC', Crypto('BTC', 'PAXOS', 'USD')), ('ETH', Crypto('ETH', 'PAXOS', 'USD'))):
        e0 = len(ERRS)
        try:
            q = ib.qualifyContracts(c)
            c = q[0] if q else c
            t = ib.reqMktData(c, '', True, False); ib.sleep(4)
            specs[name] = dict(conId=c.conId, sec=c.secType, snapshot_type=t.marketDataType,
                               last=None if math.isnan(t.last or float('nan')) else t.last, errors=ERRS[e0:])
        except Exception as e:
            specs[name] = dict(err=str(e)[:160], errors=ERRS[e0:])
    S['contracts'] = specs
    # 5 historical bars (expected to time out without a subscription)
    hist = {}
    mnq = front(ib, 'MNQ', 'CME').contract
    for name, c, what in (('MNQ', mnq, 'TRADES'), ('EURUSD', ib.qualifyContracts(Forex('EURUSD'))[0], 'MIDPOINT')):
        e0 = len(ERRS); t1 = time.time()
        try:
            b = ib.run(asyncio.wait_for(ib.reqHistoricalDataAsync(c, '', '1800 S', '1 min', what, False, 1, timeout=0), 45))
            hist[name] = dict(bars=len(b or []), secs=round(time.time() - t1, 1), errors=ERRS[e0:])
        except asyncio.TimeoutError:
            hist[name] = dict(bars=-1, timeout=True, secs=45, errors=ERRS[e0:])
        ib.sleep(5)
    S['historical'] = hist
    # 6 order placement + cancellation, cannot fill
    t = ib.reqMktData(mnq, '', True, False); ib.sleep(4)
    ref = t.last if t.last and not math.isnan(t.last) else (t.close if t.close and not math.isnan(t.close) else None)
    if ref:
        px = round(ref * 0.5 / 0.25) * 0.25
        o = LimitOrder('BUY', 1, px, tif='DAY', orderRef='masterbot-verify', outsideRth=False)
        tr = ib.placeOrder(mnq, o)
        seen = []
        for _ in range(20):
            ib.sleep(0.5); seen.append(tr.orderStatus.status)
            if tr.orderStatus.status in ('PreSubmitted', 'Submitted', 'Inactive', 'Cancelled', 'Filled'):
                break
        placed = tr.orderStatus.status
        ib.cancelOrder(o)
        for _ in range(20):
            ib.sleep(0.5)
            if tr.orderStatus.status in ('Cancelled', 'ApiCancelled', 'Inactive'):
                break
        pos1 = [(p.contract.localSymbol, p.position, p.avgCost) for p in ib.positions()]
        S['order_test'] = dict(contract=mnq.localSymbol, limit=px, ref=ref, status_after_place=placed,
                               status_after_cancel=tr.orderStatus.status, log=[str(x.status) + ' ' + str(x.message)[:80] for x in tr.log],
                               positions_unchanged=pos1 == pos0)
    else:
        S['order_test'] = dict(skipped='no reference price (no delayed quote)')
    # 7 reconnection
    ib.disconnect(); ib.sleep(2); t2 = time.time()
    ib.connect('127.0.0.1', PORT, clientId=CID, timeout=20)
    S['reconnect'] = dict(ok=ib.isConnected(), secs=round(time.time() - t2, 2))
    ib.disconnect()
    OUT['errors_all'] = ERRS
    OUT['finished'] = dt.datetime.utcnow().isoformat() + 'Z'
    json.dump(OUT, open(path, 'w'), indent=1, default=str)
    print('wrote', path)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data-local/masterbot_ibkr_verify.json')
