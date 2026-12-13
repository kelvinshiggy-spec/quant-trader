"""TopstepX (ProjectX Gateway API) execution adapter with the futures-adapter interface of
qt/core/execution.SimFuturesAdapter, so the broker-independent runner (qt/core/runner.py) can drive it unchanged.

STATUS: DRAFT. Written from the official docs (gateway.docs.projectx.com, read 2026-12-06); it has never talked to a
real TopstepX account because none exists yet (an API subscription and an active Trading Combine cost money; Kelvin's
call). Field names marked UNVERIFIED below must be checked against the first real responses.

Topstep rules this adapter enforces (help.topstep.com, read 2026-12-06):
  * orders must come from the trader's own computer: VPS, VPN and remote servers are prohibited -> refuses to start
    when QT_DEPLOYMENT=cloud (qt/core/execution.ensure_allowed_here)
  * Live Funded accounts may not use the API -> only accounts the owner allowed by kind are traded; by default only
    the free Practice account (TOPSTEP_ACCOUNT_KIND=practice). 'combine' must be switched on deliberately.
  * flat by 3:10 PM CT: the runner already exits at 3:59 PM ET; Topstep also auto-liquidates at 3:10 PM CT.

Endpoints used (all POST, JSON, bearer token from Auth/loginKey, valid 24 h):
  Auth/loginKey {userName, apiKey}                     Account/search {onlyActiveAccounts}
  Contract/search {searchText, live}                   Order/place {accountId, contractId, type, side, size, ...}
  Order/search {accountId, startTimestamp}             Order/cancel {accountId, orderId}
  Position/searchOpen {accountId}                      Position/closeContract {accountId, contractId}
Enums (docs): order type 1 Limit, 2 Market, 4 Stop; side 0 Bid (buy), 1 Ask (sell).

ProjectX has no OCA group outside its 'Auto OCO Brackets' account mode, so protect() places a stop and a limit and
this adapter cancels the twin as soon as one fills (software one-cancels-other, checked on every order() poll). If
both ever fill, the position check in order() flattens the account at market and reports it."""
from __future__ import annotations

import datetime as dt
import logging
import time

log = logging.getLogger("projectx")

BASE_URL = "https://api.topstepx.com"
TYPE = {"LMT": 1, "MKT": 2, "STP": 4}
SIDE = {"buy": 0, "sell": 1}
# UNVERIFIED: order status enum; ProjectX clients use 0 None, 1 Open, 2 Filled, 3 Cancelled, 4 Expired, 5 Rejected, 6 Pending
STATUS = {0: "pending_new", 1: "accepted", 2: "filled", 3: "canceled", 4: "expired", 5: "rejected", 6: "pending_new"}
ACCOUNT_KINDS = ("practice", "combine")
TOKEN_TTL = dt.timedelta(hours=23)          # docs: 24 h; refresh an hour early


class AccountRefused(RuntimeError):
    pass


class ProjectXError(RuntimeError):
    pass


# Auth/loginKey error codes (gateway.docs.projectx.com, "Authenticate (with API key)", read 2026-12-06)
LOGIN_HELP = {
    "3": "InvalidCredentials: the username + API key pair does not match an active key. Use your TopstepX sign-in "
         "username (not your email, not an account name/ID), paste the key exactly, and make sure the key was not "
         "deleted/regenerated.",
    "7": "AgreementsNotSigned: log into the ProjectX/TopstepX platform and accept the pending agreements, then retry.",
    "9": "ApiSubscriptionNotFound: no active API subscription on this login (dashboard.projectx.com > Subscriptions).",
    "10": "ApiKeyAuthenticationDisabled: the firm has disabled API-key login; contact Topstep.",
}


def _code(e) -> str:
    import re
    m = re.search(r"error (\d+)", str(e))
    return m.group(1) if m else ""


def account_kind(a: dict) -> str:
    """'practice', 'combine', 'funded' or 'unknown' from an Account/search row. UNVERIFIED naming: the help centre says
    the Practice account is labelled PRACTICE in the account list; Combine and XFA names are not documented."""
    name = str(a.get("name", "")).upper()
    if "PRAC" in name:
        return "practice"
    if "TC" in name.split("-")[0] or "COMBINE" in name:
        return "combine"
    if "XFA" in name or "EXPRESS" in name or "FUNDED" in name:
        return "funded"
    return "unknown"


def round_tick(px: float, tick: float = 0.25) -> float:
    return round(round(px / tick) * tick, 10)


class ProjectXAdapter:
    platform = "projectx"

    def __init__(self, user: str = "", api_key: str = "", account: str = "", kinds=("practice",), symbol: str = "MNQ",
                 base_url: str = BASE_URL, http=None, clock=None, env=None):
        bad = [k for k in kinds if k not in ACCOUNT_KINDS]
        if bad:
            raise AccountRefused(f"account kinds {bad} not allowed: this build trades only {ACCOUNT_KINDS} "
                                 "(Live Funded accounts may not use the API)")
        if http is None:   # pragma: no cover - real connection
            import httpx
            http = httpx.Client(base_url=base_url, timeout=15)
        self.http, self.user, self.api_key, self.want, self.kinds = http, user, api_key, str(account), tuple(kinds)
        self.symbol, self.env = symbol, env
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
        self.token, self.token_at, self.account, self.account_id = None, None, None, None
        self.contract, self._day, self.tick, self.multiplier = None, None, 0.25, 2.0
        self.ids: dict[str, int] = {}          # our client id -> ProjectX order id
        self.meta: dict[str, dict] = {}        # our client id -> {side, qty, type, twin}
        self._open = False

    # ---------------------------------------------------------------- http
    def _post(self, path: str, body: dict, auth: bool = True) -> dict:
        if auth and (self.token is None or self.clock() - self.token_at > TOKEN_TTL):
            self._login()
        h = {"accept": "text/plain", "Content-Type": "application/json"}
        if auth:
            h["Authorization"] = f"Bearer {self.token}"
        r = self.http.post(f"/api/{path}", json=body, headers=h)
        if getattr(r, "status_code", 200) == 401 and auth:
            self.token = None
            return self._post(path, body, auth)
        if getattr(r, "status_code", 200) >= 400:
            raise ProjectXError(f"{path}: HTTP {r.status_code}")
        j = r.json()
        if not j.get("success", False):
            raise ProjectXError(f"{path}: error {j.get('errorCode')} {j.get('errorMessage')}")
        return j

    def _login(self):
        if not self.user or not self.api_key:
            raise AccountRefused("TOPSTEPX_USER and TOPSTEPX_API_KEY are not set")
        try:
            j = self._post("Auth/loginKey", {"userName": self.user.strip(), "apiKey": self.api_key.strip()}, auth=False)
        except ProjectXError as e:
            raise ProjectXError(f"{e}. {LOGIN_HELP.get(_code(e), '')}".strip()) from None
        self.token, self.token_at = j["token"], self.clock()

    # ---------------------------------------------------------------- connection + safety
    def connect(self):
        from ..core.execution import ensure_allowed_here
        ensure_allowed_here("projectx", self.env, firm="Topstep")
        accts = self._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []
        if self.want:
            accts = [a for a in accts if self.want in (str(a.get("id")), str(a.get("name")))]
            if not accts:
                raise AccountRefused(f"account {self.want} is not active on this TopstepX login")
        ok = [a for a in accts if account_kind(a) in self.kinds and a.get("canTrade", True)
              and a.get("simulated", True) is not False]
        if not ok:
            seen = ", ".join(f"{a.get('name')} ({account_kind(a)})" for a in accts) or "none"
            raise AccountRefused(f"no tradable {'/'.join(self.kinds)} account (found: {seen})")
        if len(ok) > 1 and not self.want:
            raise AccountRefused("several matching accounts; set TOPSTEPX_ACCOUNT to the one to trade")
        self.account, self.account_id = str(ok[0].get("name")), int(ok[0]["id"])
        self._open = True
        return self.account

    def connected(self) -> bool:
        return self._open and self.token is not None

    def close(self):
        self._open = False

    def sleep(self, sec: float):
        time.sleep(sec)

    # ---------------------------------------------------------------- contract
    def front(self, today: dt.date | None = None):
        today = today or self.clock().date()
        if self.contract is not None and self._day == today:
            return self.contract
        cs = self._post("Contract/search", {"searchText": self.symbol, "live": False}).get("contracts") or []
        # UNVERIFIED fields: id like CON.F.US.MNQ.Z26, activeContract, tickSize, tickValue
        mine = [c for c in cs if f".{self.symbol}." in str(c.get("id", "")) or c.get("name", "").startswith(self.symbol)]
        act = [c for c in mine if c.get("activeContract")] or mine
        if not act:
            raise ProjectXError(f"no {self.symbol} contract found")
        c = act[0]
        self.contract, self._day = c["id"], today
        self.tick = float(c.get("tickSize") or 0.25)
        tv = float(c.get("tickValue") or 0.5)
        self.multiplier = tv / self.tick
        return self.contract

    def label(self) -> str:
        return str(self.contract or self.symbol)

    # ---------------------------------------------------------------- orders
    def _place(self, cid: str, side: str, qty: int, type_: str, px: float | None = None, twin: str | None = None,
               contract: str | None = None):
        if cid in self.ids:                                    # never send the same client id twice
            return self.order(cid)
        found = self._find(cid)
        if found is not None:
            self.ids[cid] = int(found["id"]); self.meta.setdefault(cid, {"side": side, "qty": qty, "type": type_, "twin": twin})
            return self.order(cid)
        body = {"accountId": self.account_id, "contractId": contract or self.front(), "type": TYPE[type_], "side": SIDE[side.lower()],
                "size": int(qty), "limitPrice": None, "stopPrice": None, "trailPrice": None, "customTag": cid}
        if type_ == "LMT":
            body["limitPrice"] = round_tick(px, self.tick)
        elif type_ == "STP":
            body["stopPrice"] = round_tick(px, self.tick)
        j = self._post("Order/place", body)
        self.ids[cid] = int(j["orderId"])
        self.meta[cid] = {"side": side.lower(), "qty": int(qty), "type": type_, "twin": twin}
        return self.order(cid)

    def _orders(self) -> list:
        start = (self.clock() - dt.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return self._post("Order/search", {"accountId": self.account_id, "startTimestamp": start}).get("orders") or []

    def _find(self, cid: str):
        for o in self._orders():                               # UNVERIFIED: customTag echoed in Order/search rows
            if o.get("customTag") == cid:
                return o
        return None

    def market(self, cid: str, side: str, qty: int, contract: str | None = None) -> dict:
        """contract: close a position held in another month (after a roll) in that same month."""
        return self._place(cid, side, qty, "MKT", contract=contract)

    def protect(self, cid: str, pos_side: int, qty: int, stop_px: float, tgt_px: float, flat_at=None) -> dict:
        act = "sell" if pos_side > 0 else "buy"
        out = {"stop": self._place(cid + "-s", act, qty, "STP", stop_px, twin=cid + "-t"),
               "target": self._place(cid + "-t", act, qty, "LMT", tgt_px, twin=cid + "-s")}
        if flat_at is not None:          # no good-after-time orders on ProjectX; the runner's 3:59 PM ET exit + Topstep's
            out["close"] = {"error": "timed exit not supported on ProjectX; runner exit + Topstep 3:10 PM CT auto-flat"}
        return out

    def order(self, cid: str) -> dict | None:
        oid = self.ids.get(cid)
        if oid is None:
            # 2026-12-13: after a restart the in-memory id map is empty, so stop/target fills of an open position were
            # never found (Dec 9 exit not recorded -> expected position stuck at 1 -> entries blocked -> suspended).
            # Look the order up by its custom tag instead.
            found = self._find(cid)
            if found is None:
                return None
            oid = self.ids[cid] = int(found["id"])
            sd = {1: "sell", 0: "buy"}.get(int(found.get("side", -1)))
            ty = {v: k for k, v in TYPE.items()}.get(int(found.get("type", -1)))
            twin = (cid[:-2] + ("-t" if cid.endswith("-s") else "-s")) if cid.endswith(("-s", "-t")) else None
            self.meta.setdefault(cid, {"side": sd, "qty": int(found.get("size") or 0), "type": ty, "twin": twin})
        row = next((o for o in self._orders() if int(o.get("id", -1)) == oid), None)
        if row is None:
            return None
        m = self.meta.get(cid, {})
        st = STATUS.get(int(row.get("status", 0)), "accepted")
        qty = float(row.get("size") or m.get("qty") or 0)
        out = {"cid": cid, "id": oid, "status": st, "raw_status": row.get("status"), "qty": qty,
               "filled_qty": float(row.get("fillVolume", qty if st == "filled" else 0) or 0),
               "avg_price": float(row["filledPrice"]) if row.get("filledPrice") else None,
               "side": m.get("side"), "type": m.get("type"), "commission": None, "contract": row.get("contractId")}
        if st == "filled" and m.get("twin"):
            self._oco(m["twin"])
        return out

    def _oco(self, twin: str):
        """Software one-cancels-other: a filled stop or target cancels its twin; if the twin already filled too, the
        account is flattened at market and the double fill is logged."""
        oid = self.ids.get(twin)
        if oid is None:                                    # after a restart: find the twin by its custom tag
            found = self._find(twin)
            if found is None:
                return
            oid = self.ids[twin] = int(found["id"])
        row = next((o for o in self._orders() if int(o.get("id", -1)) == oid), None)
        if row is None:
            return
        st = STATUS.get(int(row.get("status", 0)))
        if st in ("accepted", "pending_new"):
            self._post("Order/cancel", {"accountId": self.account_id, "orderId": oid})
        elif st == "filled" and self.position() != 0:
            log.critical("both protective legs filled; flattening %s", self.contract)
            self._post("Position/closeContract", {"accountId": self.account_id, "contractId": self.front()})

    def cancel(self, cid: str) -> None:
        o = self.order(cid)
        if o and o["status"] in ("accepted", "pending_new"):
            self._post("Order/cancel", {"accountId": self.account_id, "orderId": o["id"]})

    def positions(self) -> dict:
        """{contract id: signed size} for every open position in this symbol (any contract month)."""
        out: dict = {}
        for p in self._post("Position/searchOpen", {"accountId": self.account_id}).get("positions") or []:
            c = str(p.get("contractId", ""))
            if f".{self.symbol}." in c:
                # UNVERIFIED: position type 1 = long, 2 = short (ProjectX clients)
                n = int(p.get("size", 0)) * (1 if int(p.get("type", 1)) == 1 else -1)
                if n:
                    out[c] = out.get(c, 0) + n
        return out

    def position(self, contract: str | None = None) -> int:
        P = self.positions()
        return int(P.get(contract, 0)) if contract else int(sum(P.values()))

    def flatten(self) -> None:
        self._post("Position/closeContract", {"accountId": self.account_id, "contractId": self.front()})

    def account_summary(self) -> dict:
        for a in self._post("Account/search", {"onlyActiveAccounts": True}).get("accounts") or []:
            if int(a.get("id", -1)) == self.account_id:
                return {"NetLiquidation": float(a.get("balance", 0.0))}
        return {}

    def quote(self) -> dict:
        return {}            # the runner's signal comes from QQQ bars; ProjectX market data hub not wired (not needed)
