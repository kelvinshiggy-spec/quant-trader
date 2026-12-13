"""ProjectX (TopstepX) adapter against an in-memory fake of the documented endpoints. No network."""
import datetime as dt

import pytest

from qt.core.execution import LocalOnlyError, adapter_for
from qt.projectx.adapter import AccountRefused, ProjectXAdapter, account_kind


class Resp:
    def __init__(self, j, code=200):
        self._j, self.status_code = j, code

    def json(self):
        return self._j


class FakeGateway:
    def __init__(self, accounts=None):
        self.accounts = accounts or [{"id": 7, "name": "PRACTICEJUL123", "canTrade": True, "simulated": True, "balance": 150000}]
        self.orders, self.calls, self.pos, self.next = [], [], 0, 100

    def post(self, url, json=None, headers=None):
        path = url.split("/api/")[1]
        self.calls.append((path, json))
        if path != "Auth/loginKey":
            assert headers["Authorization"] == "Bearer tok"
        if path == "Auth/loginKey":
            return Resp({"token": "tok", "success": True, "errorCode": 0})
        if path == "Account/search":
            return Resp({"accounts": self.accounts, "success": True})
        if path == "Contract/search":
            return Resp({"contracts": [{"id": "CON.F.US.MNQ.Z26", "name": "MNQZ6", "tickSize": 0.25, "tickValue": 0.5,
                                        "activeContract": True}], "success": True})
        if path == "Order/place":
            self.next += 1
            o = dict(json, id=self.next, status=1, filledPrice=None)
            if json["type"] == 2:
                o.update(status=2, filledPrice=20000.0)
                self.pos += json["size"] * (1 if json["side"] == 0 else -1)
            self.orders.append(o)
            return Resp({"orderId": self.next, "success": True})
        if path == "Order/search":
            return Resp({"orders": self.orders, "success": True})
        if path == "Order/cancel":
            for o in self.orders:
                if o["id"] == json["orderId"]:
                    o["status"] = 3
            return Resp({"success": True})
        if path == "Position/searchOpen":
            p = [] if self.pos == 0 else [{"contractId": "CON.F.US.MNQ.Z26", "size": abs(self.pos), "type": 1 if self.pos > 0 else 2}]
            return Resp({"positions": p, "success": True})
        if path == "Position/closeContract":
            self.pos = 0
            return Resp({"success": True})
        raise AssertionError(path)

    def fill(self, oid, px):
        for o in self.orders:
            if o["id"] == oid:
                o.update(status=2, filledPrice=px)
                self.pos += o["size"] * (1 if o["side"] == 0 else -1)


def mk(gw=None, **kw):
    gw = gw or FakeGateway()
    return ProjectXAdapter(user="u", api_key="k", http=gw, env={}, **kw), gw


def test_practice_only_by_default():
    ad, gw = mk(FakeGateway([{"id": 9, "name": "150KTC-V2-1234", "canTrade": True}]))
    with pytest.raises(AccountRefused):
        ad.connect()
    ad, _ = mk(gw, kinds=("combine",))
    assert ad.connect() == "150KTC-V2-1234"


def test_funded_kind_cannot_be_enabled():
    with pytest.raises(AccountRefused):
        mk(kinds=("funded",))


def test_refuses_cloud():
    with pytest.raises(LocalOnlyError):
        adapter_for("projectx", env={"QT_DEPLOYMENT": "cloud"}, user="u", api_key="k", http=FakeGateway())


def test_account_kind_names():
    assert account_kind({"name": "PRACTICEJUL123"}) == "practice"
    assert account_kind({"name": "XFA-150K-1"}) == "funded"


def test_entry_protect_and_software_oco():
    ad, gw = mk()
    assert ad.connect() == "PRACTICEJUL123"
    assert ad.front(dt.date(2026, 12, 7)) == "CON.F.US.MNQ.Z26" and ad.multiplier == 2.0
    o = ad.market("e1", "buy", 1)
    assert o["status"] == "filled" and ad.position() == 1
    assert ad.market("e1", "buy", 1)["id"] == o["id"]            # same client id never sent twice
    assert sum(1 for c in gw.calls if c[0] == "Order/place") == 1
    r = ad.protect("e1", 1, 1, 19950.1, 20100.0)
    assert r["stop"]["status"] == "accepted" and r["target"]["status"] == "accepted"
    placed = [c[1] for c in gw.calls if c[0] == "Order/place"]
    assert placed[1]["stopPrice"] == 19950.0 and placed[1]["side"] == 1 and placed[2]["limitPrice"] == 20100.0
    gw.fill(ad.ids["e1-t"], 20100.0)                             # target fills -> stop cancelled
    assert ad.order("e1-t")["status"] == "filled"
    assert ad.order("e1-s")["status"] == "canceled" and ad.position() == 0


def test_double_fill_flattens():
    ad, gw = mk(); ad.connect()
    ad.market("e2", "sell", 1); ad.protect("e2", -1, 1, 20050, 19900)
    gw.fill(ad.ids["e2-s"], 20050); gw.fill(ad.ids["e2-t"], 19900)   # both legs fill -> long 1 left
    assert ad.position() == 1
    ad.order("e2-s")
    assert any(c[0] == "Position/closeContract" for c in gw.calls) and ad.position() == 0


def test_restart_finds_existing_order_by_tag():
    ad, gw = mk(); ad.connect(); ad.market("e3", "buy", 1)
    ad2, _ = mk(gw); ad2.connect()
    n = sum(1 for c in gw.calls if c[0] == "Order/place")
    gw.orders[-1]["customTag"] = "e3"
    assert ad2.market("e3", "buy", 1)["status"] == "filled"
    assert sum(1 for c in gw.calls if c[0] == "Order/place") == n


def test_restart_finds_bracket_fill_by_tag_and_cancels_twin():
    """2026-12-10 regression: after a restart the stop/target ids were unknown, so a target fill was never recorded."""
    ad, gw = mk(); ad.connect(); ad.front(dt.date(2026, 12, 9))
    ad.market("e4", "buy", 1); ad.protect("e4", 1, 1, 19950.0, 20100.0)
    gw.fill(ad.ids["e4-t"], 20100.0)
    ad2, _ = mk(gw); ad2.connect(); ad2.front(dt.date(2026, 12, 9))        # fresh process: empty id map
    o = ad2.order("e4-t")
    assert o is not None and o["status"] == "filled" and o["avg_price"] == 20100.0
    assert ad2.order("e4-s")["status"] == "canceled" and ad2.position() == 0


def test_positions_by_month_and_exit_in_a_given_month():
    ad, gw = mk(); ad.connect(); ad.front(dt.date(2026, 12, 9))
    ad.market("e5", "buy", 1)
    assert ad.positions() == {"CON.F.US.MNQ.Z26": 1} and ad.position("CON.F.US.MNQ.Z26") == 1 and ad.position("X") == 0
    ad.market("x5", "sell", 1, contract="CON.F.US.MNQ.Z26")
    assert [c[1]["contractId"] for c in gw.calls if c[0] == "Order/place"][-1] == "CON.F.US.MNQ.Z26"
