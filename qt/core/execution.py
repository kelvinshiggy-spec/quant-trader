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
    "projectx": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED", "local_only": True,
                 "checks": {"automation": "Topstep API FAQ (2026-09-17): custom bots allowed via TopstepX/ProjectX API; "
                                          "no HFT. Still get written confirmation for THIS bot before paying",
                            "where": "orders must originate from the trader's own computer: VPS, VPN and remote "
                                     "servers prohibited -> this adapter refuses to run on the cloud server",
                            "accounts": "Combine + Express Funded only; Live Funded accounts cannot use the API",
                            "cost": "API $29/month ($14.50 with code) on top of the Combine fee: NOT approved ($0 budget)",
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
                                             "(third-party CrossTrade) - confirm with the firm",
                               "where": "decided per firm by FIRM_EXECUTION", "costs": "unmeasured"}},
    "ibkr": {"instruments": ["MNQ", "NQ"], "status": "NOT IMPLEMENTED", "local_only": False,
             "checks": {"automation": "own account, TWS API / IB Gateway", "costs": "$0.25/micro fixed + fees (official, 2026-12-02)",
                        "data": "paper account gets 10-min delayed data without a live market-data subscription",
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
              "source": "support.lucidtrading.com: automation permitted; VPS/cloud not stated -> treat as local only"},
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


def adapter_for(platform: str, broker=None, env=None, firm: str | None = None) -> Adapter:
    ensure_allowed_here(platform, env, firm)
    if platform == "alpaca":
        return AlpacaAdapter(broker)
    return NotImplementedAdapter(platform)
