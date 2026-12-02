"""Execution adapters. A strategy never imports these; the runner maps instrument -> adapter.
Before any platform goes live, verify separately: automation/API permission under the firm's rules, the instrument
is tradable there, and measured costs (see PLATFORMS[...]['checks'])."""
from __future__ import annotations
from dataclasses import dataclass

from ..broker.base import OrderSpec

PLATFORMS = {
    "alpaca": {"instruments": ["QQQ", "SPY"], "status": "paper verified (orders, fills, MOC, shorting QQQ)",
               "checks": {"automation": "allowed (own API)", "instrument": "QQQ ok", "costs": "measured"}},
    "projectx": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED",
                 "checks": {"automation": "unverified: confirm the firm allows fully automated API trading",
                            "instrument": "unverified", "costs": "unverified"}},
    "tradovate": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED",
                  "checks": {"automation": "unverified", "instrument": "unverified", "costs": "unverified"}},
    "rithmic": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED",
                "checks": {"automation": "unverified", "instrument": "unverified", "costs": "unverified"}},
}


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


def adapter_for(platform: str, broker=None) -> Adapter:
    if platform == "alpaca":
        return AlpacaAdapter(broker)
    return NotImplementedAdapter(platform)
