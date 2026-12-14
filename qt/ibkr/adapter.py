"""Interactive Brokers execution adapter (TWS API through IB Gateway or TWS, library ib_async).

PAPER ONLY in this build: connect() refuses any account that is not an IBKR paper account (ids start with "DU") and
refuses the default LIVE ports (4001 Gateway, 7496 TWS). There is no switch to turn this off.

What it does for the core runner (qt/core/runner.py), and nothing else:
  * picks the front MNQ contract and rolls N days before expiry (no continuous contract can be traded)
  * market orders, and a protective stop + profit target as one OCA group (one cancels the other at IBKR, so a
    filled target removes the stop server-side and vice versa)
  * order status by our own client id (Order.orderRef), so a restart never doubles an order
  * net position, account summary, quotes (delayed unless the account has a CME data subscription), optional
    1-minute history for the MNQ signal mode (needs a CME real-time subscription; not used by default)

Facts used (read 2026-12-04, see docs/IBKR_SETUP.md): paper accounts get US futures data 10 minutes delayed without a
subscription; CME Real-Time L1 for non-professionals is USD 1.55/month and needs a funded account with USD 500+.
Paper orders are simulated by IBKR ("not sent to an exchange"; top-of-book fills, may be kinder than live)."""
from __future__ import annotations

import datetime as dt
import logging
import math
from zoneinfo import ZoneInfo

log = logging.getLogger("ibkr")
ET = ZoneInfo("America/New_York")

LIVE_PORTS = {4001, 7496}          # IB Gateway live, TWS live (defaults)
PAPER_PORTS = {4002, 7497}         # IB Gateway paper, TWS paper (defaults)
STATUS = {"Filled": "filled", "Cancelled": "canceled", "ApiCancelled": "canceled", "Inactive": "rejected",
          "Submitted": "accepted", "PreSubmitted": "accepted", "PendingSubmit": "pending_new",
          "ApiPending": "pending_new", "PendingCancel": "pending_cancel", "ValidationError": "rejected"}
LIVE_STATUS = {"accepted", "pending_new", "new"}


class LiveAccountRefused(RuntimeError):
    pass


def is_paper_account(acct: str) -> bool:
    return bool(acct) and acct.upper().startswith("DU")


def num(x, default=None):
    """ib_async 3.x reports prices, quantities and commissions as decimal.Decimal (and UNSET as huge floats or
    None). Everything that leaves this adapter is a plain float, so callers can do arithmetic safely
    (2026-12-09: a Decimal commission crashed the runner right after an entry, before the stop was placed)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(v) or abs(v) >= 1e30:
        return default
    return v


def round_tick(px: float, tick: float = 0.25) -> float:
    return round(round(px / tick) * tick, 10)


def pick_front(details: list, today: dt.date, roll_days: int = 8):
    """details: ContractDetails-like objects. Returns the nearest contract that expires more than roll_days calendar
    days after today (index futures volume moves to the next quarter about a week before expiry)."""
    best = None
    for d in details:
        exp = (getattr(d, "realExpirationDate", "") or d.contract.lastTradeDateOrContractMonth or "")[:8]
        try:
            e = dt.datetime.strptime(exp, "%Y%m%d").date()
        except ValueError:
            continue
        if (e - today).days > roll_days and (best is None or e < best[0]):
            best = (e, d)
    if best is None:
        raise RuntimeError("no MNQ contract found beyond the roll window")
    return best[1]


class IBKRAdapter:
    platform = "ibkr"

    def __init__(self, ib=None, host="127.0.0.1", port=4002, client_id=17, account="", symbol="MNQ",
                 exchange="CME", roll_days=8, market_data_type=3, clock=None):
        if ib is None:   # pragma: no cover - real connection
            from ib_async import IB
            ib = IB()
        self.ib, self.host, self.port, self.client_id = ib, host, int(port), int(client_id)
        self.account, self.symbol, self.exchange = account, symbol, exchange
        self.roll_days, self.mdt = roll_days, market_data_type
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
        self.contract, self.tick, self._day, self.multiplier = None, 0.25, None, 2.0

    # ---------------------------------------------------------------- connection + safety
    def connect(self):
        if self.port in LIVE_PORTS:
            raise LiveAccountRefused(f"port {self.port} is a LIVE trading port; use the paper port (4002 Gateway / 7497 TWS)")
        if not self.ib.isConnected():
            self.ib.connect(self.host, self.port, clientId=self.client_id, timeout=15)
        accts = [a for a in (self.ib.managedAccounts() or []) if a]
        if not accts:
            self.ib.disconnect()
            raise LiveAccountRefused("IBKR returned no account; refusing to trade")
        if self.account and self.account not in accts:
            self.ib.disconnect()
            raise LiveAccountRefused(f"account {self.account} is not on this login ({', '.join(accts)})")
        acct = self.account or accts[0]
        if not is_paper_account(acct) or (not self.account and not all(is_paper_account(a) for a in accts)):
            self.ib.disconnect()
            raise LiveAccountRefused(f"{acct} is not an IBKR paper account (paper ids start with DU); live trading is "
                                     f"disabled in this build")
        self.account = acct
        self.ib.reqMarketDataType(self.mdt)
        return acct

    def connected(self) -> bool:
        return bool(self.ib.isConnected())

    def close(self):
        if self.ib.isConnected():
            self.ib.disconnect()

    def sleep(self, sec: float):
        self.ib.sleep(sec)          # lets ib_async process order/fill events while we wait

    # ---------------------------------------------------------------- contract
    def front(self, today: dt.date | None = None):
        today = today or self.clock().date()
        if self.contract is not None and self._day == today:
            return self.contract
        from ib_async import Future
        det = self.ib.reqContractDetails(Future(self.symbol, exchange=self.exchange, currency="USD"))
        d = pick_front(det, today, self.roll_days)
        self.contract, self._day = d.contract, today
        self.tick = float(getattr(d, "minTick", 0.25) or 0.25)
        self.multiplier = float(getattr(d.contract, "multiplier", 2) or 2)
        return self.contract

    def label(self) -> str:
        c = self.contract
        return getattr(c, "localSymbol", "") or f"{self.symbol} {getattr(c, 'lastTradeDateOrContractMonth', '')}"

    # ---------------------------------------------------------------- orders
    def _trade(self, cid: str):
        for t in self.ib.trades():
            if t.order.orderRef == cid and (not t.order.account or t.order.account == self.account):
                return t
        return None

    def _norm(self, t) -> dict:
        s = t.orderStatus
        comm, realized = 0.0, None
        for f in (t.fills or []):
            cr = getattr(f, "commissionReport", None)
            if cr is not None:
                comm += num(getattr(cr, "commissionAndFees", None), None) or 0.0
                r = num(getattr(cr, "realizedPNL", None))      # IBKR's realized P&L on closing fills (after fees)
                if r is not None:
                    realized = (realized or 0.0) + r
        avg = num(s.avgFillPrice)
        return {"cid": t.order.orderRef, "id": t.order.orderId, "status": STATUS.get(s.status, s.status.lower()),
                "raw_status": s.status, "filled_qty": num(s.filled, 0.0), "qty": num(t.order.totalQuantity, 0.0),
                "avg_price": avg if avg else None, "side": t.order.action.lower(),
                "type": t.order.orderType, "commission": round(comm, 2),
                "realized": round(realized, 2) if realized is not None else None, "contract": getattr(t.contract, "localSymbol", "")}

    def _place(self, order, cid, contract=None):
        existing = self._trade(cid)
        if existing is not None:      # same client id already sent (restart / retry): never send it twice
            return self._norm(existing)
        order.orderRef, order.account, order.tif = cid, self.account, "DAY"
        t = self.ib.placeOrder(contract if contract is not None else self.front(), order)
        self.ib.sleep(0.2)
        return self._norm(t)

    def market(self, cid: str, side: str, qty: int, contract: str | None = None) -> dict:
        """Market order on the front contract, or on the contract month named by its local symbol (e.g. MNQZ6),
        which must be one the account holds: closing a position always uses the month actually held."""
        from ib_async import MarketOrder
        c = None
        if contract and contract != self.label():
            c = self._held_contracts().get(contract)
            if c is None:
                raise RuntimeError(f"no {contract} position at IBKR to close")
        return self._place(MarketOrder(side.upper(), int(qty)), cid, c)

    def protect(self, cid: str, pos_side: int, qty: int, stop_px: float, tgt_px: float,
                flat_at: dt.datetime | None = None) -> dict:
        """Stop + target (+ a market order that only becomes active at flat_at) closing a position of sign pos_side,
        linked as one OCA group: whichever fills first cancels the others at IBKR. The timed leg keeps the
        flat-by-the-close rule even if this computer or the bot is off at 3:59 PM ET."""
        from ib_async import LimitOrder, MarketOrder, StopOrder
        act = "SELL" if pos_side > 0 else "BUY"
        legs = {"stop": (StopOrder(act, int(qty), round_tick(stop_px, self.tick)), "-s"),
                "target": (LimitOrder(act, int(qty), round_tick(tgt_px, self.tick)), "-t")}
        if flat_at is not None:
            m = MarketOrder(act, int(qty))
            m.goodAfterTime = flat_at.astimezone(ET).strftime("%Y%m%d %H:%M:%S") + " US/Eastern"
            legs["close"] = (m, "-c")
        out = {}
        for name, (o, suf) in legs.items():
            o.ocaGroup, o.ocaType = cid, 1
            try:
                out[name] = self._place(o, cid + suf)
            except Exception as e:  # noqa: BLE001 - the timed leg is a backup; stop/target failures surface via order()
                if name != "close":
                    raise
                out[name] = {"error": str(e)}
        return out

    def order(self, cid: str) -> dict | None:
        t = self._trade(cid)
        return self._norm(t) if t is not None else None

    def cancel(self, cid: str) -> None:
        t = self._trade(cid)
        if t is not None and t.orderStatus.status not in ("Filled", "Cancelled", "ApiCancelled", "Inactive"):
            self.ib.cancelOrder(t.order)

    def _mnq(self):
        return [p for p in self.ib.positions(self.account)
                if p.contract.symbol == self.symbol and p.contract.secType == "FUT" and num(p.position, 0.0)]

    def _held_contracts(self) -> dict:
        out = {}
        for p in self._mnq():
            c = p.contract
            if not getattr(c, "exchange", ""):
                c.exchange = self.exchange          # positions come back without an exchange; orders need one
            out[c.localSymbol or c.lastTradeDateOrContractMonth] = c
        return out

    def positions(self) -> dict:
        """{contract month (local symbol, e.g. MNQZ6): signed quantity}. Never netted across months
        (2026-12-10: +1 MNQZ6 and -1 MNQH7 summed to 0 and looked flat)."""
        out = {}
        for p in self._mnq():
            k = p.contract.localSymbol or p.contract.lastTradeDateOrContractMonth
            out[k] = out.get(k, 0) + int(round(num(p.position, 0.0)))
        return {k: v for k, v in out.items() if v}

    def position(self, contract: str | None = None) -> int:
        """Signed quantity in one contract month (default: the current front)."""
        return self.positions().get(contract or self.label(), 0)

    def account_summary(self) -> dict:
        want = {"NetLiquidation", "AvailableFunds", "RealizedPnL", "UnrealizedPnL"}
        return {v.tag: num(v.value) for v in self.ib.accountSummary(self.account) if v.tag in want and v.currency == "USD"}

    def quote(self) -> dict:
        tk = self.ib.reqTickers(self.front())
        if not tk:
            return {}
        t = tk[0]
        f = lambda x: (num(x) if (num(x) or 0) > 0 else None)  # noqa: E731
        return {"bid": f(t.bid), "ask": f(t.ask), "last": f(t.last), "delayed": getattr(t, "marketDataType", 1) != 1}

    def minute_bars(self, days: int = 30):
        """Regular-hours 1-minute MNQ bars (continuous contract) as the core's long frame (t UTC, o, h, l, c, v).
        Needs a CME real-time data subscription; raises if IBKR refuses."""
        import pandas as pd
        from ib_async import ContFuture
        c = self.ib.qualifyContracts(ContFuture(self.symbol, exchange=self.exchange, currency="USD"))
        if not c:
            raise RuntimeError("could not resolve the MNQ continuous contract")
        bars = self.ib.reqHistoricalData(c[0], "", f"{int(days)} D", "1 min", "TRADES", useRTH=True, formatDate=2)
        if not bars:
            raise RuntimeError("IBKR returned no MNQ history (a CME real-time data subscription is needed)")
        return pd.DataFrame({"t": pd.to_datetime([b.date for b in bars], utc=True), "o": [b.open for b in bars],
                             "h": [b.high for b in bars], "l": [b.low for b in bars], "c": [b.close for b in bars],
                             "v": [float(b.volume) for b in bars]})
