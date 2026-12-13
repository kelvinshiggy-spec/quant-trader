"""Execution adapters. A strategy never imports these; the runner maps instrument -> adapter.
Before any platform goes live, verify separately: automation/API permission under the firm's rules, the instrument
is tradable there, and measured costs (see PLATFORMS[...]['checks'])."""
from __future__ import annotations
from dataclasses import dataclass

from ..broker.base import OrderSpec

PLATFORMS = {
    "alpaca": {"instruments": ["QQQ", "SPY"], "status": "paper verified (orders, fills, MOC, shorting QQQ)", "local_only": False,
               "checks": {"automation": "allowed (own API)", "instrument": "QQQ ok (proxy for MNQ); no futures",
                          "costs": "measured"}},
    # Topstep facts from the official help centre, read 2026-12-02 (/mnt/project-files/quant-trader/prop-firms-2026-12-02.md):
    "projectx": {"instruments": ["MNQ", "NQ"], "local_only": True,
                 "status": "DRAFT adapter built 2026-12-06 (qt/projectx) from the official docs; never run against a "
                           "TopstepX account; Practice account only by default",
                 "checks": {"automation": "Topstep API FAQ (2026-09-17): custom bots allowed via TopstepX/ProjectX API; "
                                          "no HFT. Still get written confirmation for THIS bot before paying",
                            "where": "orders must originate from the trader's own computer: VPS, VPN and remote "
                                     "servers prohibited -> this adapter refuses to run on the cloud server",
                            "accounts": "Combine + Express Funded only; Live Funded accounts cannot use the API",
                            "cost": "API $29/month ($14.50 with code) on top of the Combine fee: NOT approved ($0 budget)",
                            "practice": "free Practice account (simulated 150K) only while a Combine subscription is "
                                        "active (help.topstep.com 8284134, read 2026-12-06)",
                            "instrument": "MNQ allowed (up to 150 micros on 150K)", "costs": "unmeasured"}},
    "tradovate": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED", "local_only": False,
                  "checks": {"automation": "firm-dependent (FundedNext, MFFU allow bots via platform integrations)",
                             "api": "Tradovate API add-on $25/month + $1,000 equity (third-party report); prop "
                                    "accounts generally can't use it", "costs": "unmeasured"}},
    # Lucid and FundedNext have no documented direct API: route = NinjaTrader 8 desktop (CQG/Tradovate login) running a
    # small NinjaScript strategy that takes orders from this Python core over localhost (bridge not built yet).
    "ninjatrader": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED", "local_only": False,
                    "checks": {"automation": "Lucid (official 'Other trading activities'): automated systems permitted; "
                                             "FundedNext (official art. 14298560, 2026-04-09): EAs and bots allowed",
                               "connection": "NinjaTrader 8 is Windows-only; prop logins need no licence key on NT 8.1+ "
                                             "(third-party CrossTrade) - confirm with the firm. On a Mac: Windows VM "
                                             "(VirtualBox/Parallels) or Boot Camp (Intel); NinjaTrader does not officially "
                                             "support Macs but says many clients run it that way",
                               "where": "decided per firm by FIRM_EXECUTION", "costs": "unmeasured"}},
    "ibkr": {"instruments": ["MNQ"], "status": "PAPER adapter built 2026-12-04 (qt/ibkr); not yet run against a real "
                                         "IB Gateway; paper accounts only (DU...), live ports refused",
             "local_only": False,
             "checks": {"automation": "own account, TWS API / IB Gateway", "costs": "$0.25/micro fixed + fees (official, 2026-12-02)",
                        "data": "paper: US futures 10 min delayed without a subscription (official papertrader-delayed-data, "
                                "2026-12-04); CME Real-Time L1 non-pro USD 1.55/month, needs a funded account with USD 500+",
                        "fills": "paper orders are simulated by IBKR (not sent to the exchange; top of book)",
                        "where": "personal account: cloud or local"}},
    "rithmic": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED", "local_only": False,
                "checks": {"automation": "firm-dependent (Bulenox needs prior written approval)",
                           "api": "R|API+ about $100/month", "costs": "unmeasured"}},
}


# Where orders may originate, per firm (read 2026-12-02). Unknown = local only until the firm confirms in writing.
FIRM_EXECUTION = {
    "Topstep": {"cloud": False, "verified": True,
                "source": "help.topstep.com 11187768 (2026-09-17): VPS, VPNs and remote servers prohibited; no API on Live Funded"},
    "Lucid": {"cloud": None, "verified": False,
              "source": "support.lucidtrading.com (re-read 2026-12-05): automation and trade copiers permitted; HFT, "
                        "microscalping and hedging banned; VPS/cloud not stated anywhere -> local only; no API documented. "
                        "Platforms: CQG (NinjaTrader, Tradovate, TradingView) or Rithmic (Quantower, R|Trader Pro, ...). "
                        "See qt/core/config/firms/lucid.json"},
    "FundedNext": {"cloud": True, "verified": True,
                   "source": "helpfutures.fundednext.com 14264100 (2026-04-07): 'A trader may use a VPS ... or VPN'"},
    None: {"cloud": True, "verified": True, "source": "personal brokerage account (own API terms)"},
}


class LocalOnlyError(RuntimeError):
    pass


def cloud_allowed(platform: str, firm: str | None = None) -> bool:
    """False unless both the platform and the firm explicitly allow orders from a server (fail closed)."""
    if PLATFORMS.get(platform, {}).get("local_only"):
        return False
    pol = FIRM_EXECUTION.get(firm)
    return bool(pol and pol["cloud"] is True)


def ensure_allowed_here(platform: str, env=None, firm: str | None = None) -> None:
    """Firms like Topstep forbid orders from servers/VPS. The cloud install sets QT_DEPLOYMENT=cloud."""
    import os
    env = os.environ if env is None else env
    if str(env.get("QT_DEPLOYMENT", "")).lower() == "cloud" and not cloud_allowed(platform, firm):
        who = firm or platform
        raise LocalOnlyError(f"{who}: orders must come from your own computer (cloud not permitted or not confirmed)")


class Adapter:
    platform = "base"

    def market(self, cid: str, symbol: str, side: str, qty: float, at_close: bool = False) -> dict: ...
    def order(self, cid: str) -> dict | None: ...
    def position(self, symbol: str) -> float: ...


@dataclass
class AlpacaAdapter(Adapter):
    broker: object
    platform: str = "alpaca"

    def market(self, cid, symbol, side, qty, at_close=False):
        return self.broker.submit_order(OrderSpec(cid, symbol, side, "market", qty=qty,
                                                  time_in_force="cls" if at_close else "day"))

    def order(self, cid):
        return self.broker.get_order_by_client_id(cid)

    def position(self, symbol):
        return sum(float(p["qty"]) for p in self.broker.list_positions() if p["symbol"] == symbol)


class NotImplementedAdapter(Adapter):
    def __init__(self, platform):
        self.platform = platform

    def market(self, *a, **k):
        raise NotImplementedError(f"{self.platform} adapter not built; checks pending: {PLATFORMS[self.platform]['checks']}")


class SimFuturesAdapter:
    """Deterministic stand-in with the futures adapter interface (qt/ibkr/adapter.py): market orders fill at the
    current price, a stop + target (+ timed close) is one OCA group, tick() moves the price. Positions are kept per
    contract month (front_label is the month new orders go to), like IBKR. Used by tests and dry runs."""
    platform = "sim"

    def __init__(self, price: float = 20000.0, tick: float = 0.25, multiplier: float = 2.0, fill_market: bool = True,
                 front_label: str = "MNQ-SIM"):
        self.price, self.tick, self.multiplier, self.fill_market = price, tick, multiplier, fill_market
        self.front_label = front_label
        self.orders: dict = {}
        self.held: dict = {}
        self.account = "SIM"
        self.refuse_protect = False

    # legacy single-number view used by older tests: the front month's position
    @property
    def pos(self):
        return self.held.get(self.front_label, 0)

    @pos.setter
    def pos(self, n):
        self.held[self.front_label] = int(n)

    def connect(self):
        return self.account

    def connected(self):
        return True

    def close(self):
        pass

    def sleep(self, sec):
        pass

    def front(self, today=None):
        return self.front_label

    def label(self):
        return self.front_label

    def _fill(self, o, px):
        o.update(status="filled", filled_qty=o["qty"], avg_price=px)
        m = o["month"]
        self.held[m] = self.held.get(m, 0) + int(o["qty"]) * (1 if o["side"] == "buy" else -1)
        for x in self.orders.values():       # one-cancels-other
            if o.get("oca") and x is not o and x.get("oca") == o["oca"] and x["status"] == "accepted":
                x["status"] = "canceled"

    def _new(self, cid, side, qty, type_, px=None, oca=None, month=None):
        if cid in self.orders:
            return dict(self.orders[cid])
        o = {"cid": cid, "side": side.lower(), "qty": float(qty), "type": type_, "px": px, "oca": oca,
             "status": "accepted", "filled_qty": 0.0, "avg_price": None, "commission": 0.62 * qty,
             "month": month or self.front_label}
        self.orders[cid] = o
        return o

    def market(self, cid, side, qty, contract=None):
        if contract and contract != self.front_label and not self.held.get(contract):
            raise RuntimeError(f"no {contract} position at IBKR to close")
        o = self._new(cid, side, qty, "MKT", month=contract)
        if self.fill_market and o["status"] == "accepted":
            self._fill(o, self.price)
        return dict(o)

    def fill_pending(self):
        for o in self.orders.values():
            if o["type"] == "MKT" and o["status"] == "accepted":
                self._fill(o, self.price)

    def protect(self, cid, pos_side, qty, stop_px, tgt_px, flat_at=None):
        if self.refuse_protect:
            raise RuntimeError("order rejected")
        act = "sell" if pos_side > 0 else "buy"
        out = {"stop": dict(self._new(cid + "-s", act, qty, "STP", round(stop_px / self.tick) * self.tick, cid)),
               "target": dict(self._new(cid + "-t", act, qty, "LMT", round(tgt_px / self.tick) * self.tick, cid))}
        if flat_at is not None:
            out["close"] = dict(self._new(cid + "-c", act, qty, "GAT", flat_at, cid))
        return out

    def clock_to(self, now):
        """Timed (good-after-time) market legs become active and fill at the current price."""
        for o in list(self.orders.values()):
            if o["type"] == "GAT" and o["status"] == "accepted" and now >= o["px"]:
                self._fill(o, self.price)

    def tick_to(self, price):
        self.price = price
        for o in list(self.orders.values()):
            if o["status"] != "accepted" or o["type"] in ("MKT", "GAT"):
                continue
            sell = o["side"] == "sell"
            if o["type"] == "STP" and ((sell and price <= o["px"]) or (not sell and price >= o["px"])):
                self._fill(o, price)
            elif o["type"] == "LMT" and ((sell and price >= o["px"]) or (not sell and price <= o["px"])):
                self._fill(o, o["px"])

    def order(self, cid):
        o = self.orders.get(cid)
        return dict(o) if o else None

    def cancel(self, cid):
        o = self.orders.get(cid)
        if o and o["status"] == "accepted":
            o["status"] = "canceled"

    def positions(self):
        return {k: v for k, v in self.held.items() if v}

    def position(self, contract=None):
        return self.held.get(contract or self.front_label, 0)

    def account_summary(self):
        return {}

    def quote(self):
        return {"bid": self.price - self.tick, "ask": self.price + self.tick, "last": self.price, "delayed": False}


def adapter_for(platform: str, broker=None, env=None, firm: str | None = None, **kw):
    ensure_allowed_here(platform, env, firm)
    if platform == "alpaca":
        return AlpacaAdapter(broker)
    if platform == "ibkr":
        from ..ibkr.adapter import IBKRAdapter
        return IBKRAdapter(**kw)
    if platform == "projectx":
        from ..projectx.adapter import ProjectXAdapter
        return ProjectXAdapter(env=env, **kw)
    if platform == "sim":
        return SimFuturesAdapter(**kw)
    return NotImplementedAdapter(platform)
