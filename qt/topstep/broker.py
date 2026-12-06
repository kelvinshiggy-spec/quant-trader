"""TopstepX (ProjectX Gateway) broker for the Topstep bot: the draft qt/projectx adapter plus Topstep-authorized market
data (History/retrieveBars on the traded MNQ contract), account snapshots for the compliance engine, cancel-all and
flatten for the kill switch.

Enums verified 2026-12-06 on gateway.docs.projectx.com/docs/realtime: OrderStatus 0 None, 1 Open, 2 Filled,
3 Cancelled, 4 Expired, 5 Rejected, 6 Pending; OrderType 1 Limit, 2 Market, 3 StopLimit, 4 Stop, 5 TrailingStop;
OrderSide 0 Bid (buy), 1 Ask (sell); PositionType 1 Long, 2 Short. Bars: POST History/retrieveBars {contractId, live,
startTime, endTime, unit (2 = minute), unitNumber, limit <= 20,000, includePartialBar}, newest first, fields t o h l c v.

Account kind: the owner declares every account id and its kind in topstep_bot.json account_allowlist; the broker name is
cross-checked and any contradiction (a name that looks Live/funded on a 'practice' entry, etc.) blocks trading."""
from __future__ import annotations

import datetime as dt
import logging

import pandas as pd

from ..projectx.adapter import ProjectXAdapter, ProjectXError, AccountRefused, account_kind  # noqa: F401
from .compliance import Account, Market

log = logging.getLogger("topstep.broker")


def name_kind(name: str) -> str:
    """Best guess from the TopstepX account name. UNVERIFIED patterns; used only to catch contradictions."""
    n = str(name).upper()
    if "LIVE" in n or n.startswith("LFA"):
        return "live"
    if "PRAC" in n:
        return "practice"
    if "EXPRESS" in n or "XFA" in n or "FUNDED" in n:
        return "xfa"
    if "TC" in n.split("-")[0] or "COMBINE" in n or n.startswith("S1") or n.startswith("50K"):
        return "combine"
    return "unknown"


class TopstepBroker(ProjectXAdapter):
    """One TopstepX login; trades ONE account (self.account_id) chosen by the owner."""

    def __init__(self, *a, declared_kind: str = "practice", **k):
        super().__init__(*a, kinds=("practice", "combine"), **k)   # adapter-level refusal of anything else
        self.declared_kind = declared_kind
        self.api_ok_at: dt.datetime | None = None
        self._last: tuple[float, dt.datetime] | None = None
        self.accounts_raw: list = []

    def _post(self, path, body, auth=True):
        j = super()._post(path, body, auth)
        self.api_ok_at = self.clock()
        return j

    def connect(self):
        from ..core.execution import ensure_allowed_here
        ensure_allowed_here("projectx", self.env, firm="Topstep")
        self.accounts_raw = self._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []
        rows = [a for a in self.accounts_raw if self.want in (str(a.get("id")), str(a.get("name")))]
        if not self.want or len(rows) != 1:
            raise AccountRefused(f"set TOPSTEPX_ACCOUNT to exactly one of: "
                                 f"{[(a.get('id'), a.get('name')) for a in self.accounts_raw]}")
        a = rows[0]
        nk = name_kind(a.get("name", ""))
        if nk == "live" or (nk != "unknown" and nk != self.declared_kind):
            raise AccountRefused(f"account {a.get('name')} looks like '{nk}' but is declared '{self.declared_kind}'")
        if self.declared_kind not in ("practice", "combine", "xfa"):
            raise AccountRefused(f"kind {self.declared_kind} may not be traded through the API")
        self.account, self.account_id = str(a.get("name")), int(a["id"])
        self._open = True
        return self.account

    # ------------------------------------------------------------- market data (Topstep-authorized)
    def bars(self, start: dt.datetime, end: dt.datetime, minutes: int = 1, partial: bool = False) -> pd.DataFrame:
        """MNQ 1-minute bars from TopstepX (UTC). Pages backwards through the 20,000-bar limit."""
        out, hi = [], end
        for _ in range(10):
            j = self._post("History/retrieveBars", {
                "contractId": self.front(), "live": False, "startTime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "endTime": hi.strftime("%Y-%m-%dT%H:%M:%SZ"), "unit": 2, "unitNumber": int(minutes), "limit": 20000,
                "includePartialBar": bool(partial)})
            b = j.get("bars") or []
            out += b
            if len(b) < 20000:
                break
            hi = pd.Timestamp(min(x["t"] for x in b)).to_pydatetime() - dt.timedelta(seconds=1)
        if not out:
            return pd.DataFrame(columns=["t", "o", "h", "l", "c", "v"])
        B = pd.DataFrame(out)[["t", "o", "h", "l", "c", "v"]]
        B["t"] = pd.to_datetime(B["t"], utc=True)
        return B.drop_duplicates("t").sort_values("t").reset_index(drop=True)

    def last_price(self) -> tuple[float | None, dt.datetime | None]:
        now = self.clock()
        b = self.bars(now - dt.timedelta(minutes=5), now, partial=True)
        if b.empty:
            return None, None
        r = b.iloc[-1]
        # a partial bar's timestamp is its open; the price is as of "now" if the bar is the current minute
        t = r["t"].to_pydatetime()
        at = now if now - t <= dt.timedelta(minutes=1, seconds=5) else t + dt.timedelta(minutes=1)
        self._last = (float(r["c"]), at)
        return self._last

    def quote(self) -> dict:
        if self._last is None or (self.clock() - self._last[1]).total_seconds() > 20:
            self.last_price()
        return {"last": self._last[0]} if self._last else {}

    # ------------------------------------------------------------- snapshots for the compliance engine
    def snapshot(self) -> tuple[Account, Market]:
        now = self.clock()
        bal, can = None, False
        for a in self._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []:
            if int(a.get("id", -1)) == self.account_id:
                bal, can = float(a.get("balance", 0.0)), bool(a.get("canTrade", False))
        pos, avg = 0, None
        for p in self._post("Position/searchOpen", {"accountId": self.account_id}).get("positions") or []:
            if f".{self.symbol}." in str(p.get("contractId", "")):
                pos += int(p.get("size", 0)) * (1 if int(p.get("type", 1)) == 1 else -1)
                avg = float(p.get("averagePrice") or 0) or avg
        last, at = self.last_price()
        A = Account(id=str(self.account_id), kind=self.declared_kind, name=self.account or "", can_trade=can,
                    balance=bal, balance_at=now if bal is not None else None, position=pos, avg_px=avg)
        M = Market(last=last, last_at=at, connected=self.connected(), last_api_ok_at=self.api_ok_at)
        return A, M

    # ------------------------------------------------------------- kill switch helpers
    def open_orders(self) -> list:
        return self._post("Order/searchOpen", {"accountId": self.account_id}).get("orders") or []

    def cancel_all(self) -> int:
        n = 0
        for o in self.open_orders():
            try:
                self._post("Order/cancel", {"accountId": self.account_id, "orderId": int(o["id"])})
                n += 1
            except ProjectXError as e:
                log.error("cancel %s failed: %s", o.get("id"), e)
        return n

    def flatten_all(self) -> dict:
        n = self.cancel_all()
        closed = []
        for p in self._post("Position/searchOpen", {"accountId": self.account_id}).get("positions") or []:
            self._post("Position/closeContract", {"accountId": self.account_id, "contractId": p["contractId"]})
            closed.append(p["contractId"])
        return {"canceled": n, "closed": closed}
