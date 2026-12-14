"""IBKR paper adapter (qt/ibkr/adapter.py) and the broker-independent MNQ runner (qt/core/runner.py)."""
import datetime as dt
from decimal import Decimal
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd
import pytest

from ib_async import Contract, OrderStatus, Trade

from qt.core import noise_area as na
from qt.core.execution import PLATFORMS, SimFuturesAdapter, adapter_for
from qt.core.risk import load_accounts
from qt.core.runner import NoiseRunner, RunnerCfg
from qt.db import DB
from qt.ibkr.adapter import IBKRAdapter, LiveAccountRefused, is_paper_account, pick_front, round_tick

ET = __import__("zoneinfo").ZoneInfo("America/New_York")
DAY = dt.date(2026, 12, 2)


def at(h, m, s=0, day=DAY):
    return dt.datetime.combine(day, dt.time(h, m, s), ET).astimezone(dt.timezone.utc)


# ------------------------------------------------------------------ fake IB (only what the adapter calls)
class FakeIB:
    def __init__(self, accounts=("DU1234567",)):
        self.accounts, self.conn, self.placed, self.cancelled, self._trades, self.pos = list(accounts), False, [], [], [], []
        self.n = 0

    def isConnected(self):
        return self.conn

    def connect(self, host, port, clientId, timeout):
        self.conn = True

    def disconnect(self):
        self.conn = False

    def managedAccounts(self):
        return self.accounts

    def reqMarketDataType(self, t):
        self.mdt = t

    def reqContractDetails(self, c):
        mk = lambda exp, loc: NS(contract=Contract(secType="FUT", symbol="MNQ", lastTradeDateOrContractMonth=exp,  # noqa: E731
                                                   localSymbol=loc, multiplier="2", exchange="CME"),
                                 realExpirationDate=exp, minTick=0.25)
        return [mk("20270319", "MNQH7"), mk("20261218", "MNQZ6"), mk("20270618", "MNQM7")]

    def placeOrder(self, contract, order):
        self.n += 1
        order.orderId = self.n
        t = Trade(contract=contract, order=order, orderStatus=OrderStatus(orderId=self.n, status="Submitted"))
        self.placed.append(t); self._trades.append(t)
        return t

    def trades(self):
        return list(self._trades)

    def cancelOrder(self, order):
        self.cancelled.append(order.orderRef)

    def positions(self, account=""):
        return self.pos

    def sleep(self, s):
        pass


def connected(**kw):
    ib = FakeIB(**kw)
    ad = IBKRAdapter(ib=ib, port=4002, clock=lambda: at(10, 0))
    ad.connect()
    return ib, ad


def test_paper_only_refusals():
    assert is_paper_account("DU1234567") and not is_paper_account("U1234567") and not is_paper_account("")
    with pytest.raises(LiveAccountRefused):
        connected(accounts=("U7654321",))
    with pytest.raises(LiveAccountRefused):                       # a login that also holds a live account
        connected(accounts=("DU1234567", "U7654321"))
    for port in (4001, 7496):
        with pytest.raises(LiveAccountRefused):
            IBKRAdapter(ib=FakeIB(), port=port).connect()
    ib = FakeIB(accounts=("DU1", "DU2"))
    with pytest.raises(LiveAccountRefused):
        IBKRAdapter(ib=ib, account="DU9").connect()
    ib, ad = connected()
    assert ad.account == "DU1234567" and ib.mdt == 3                 # delayed (free) data by default


def test_front_month_roll():
    det = FakeIB().reqContractDetails(None)
    assert pick_front(det, dt.date(2026, 12, 4)).contract.localSymbol == "MNQZ6"     # 14 days to expiry
    assert pick_front(det, dt.date(2026, 12, 10)).contract.localSymbol == "MNQH7"    # inside the 8-day roll window
    assert round_tick(20001.13) == 20001.25 and round_tick(20001.12) == 20001.0


def test_orders_idempotent_and_oca():
    ib, ad = connected()
    a = ad.market("ibkr-20261202-29", "buy", 1)
    b = ad.market("ibkr-20261202-29", "buy", 1)                   # retry / restart: same client id
    assert len(ib.placed) == 1 and a["id"] == b["id"] and a["status"] == "accepted"
    assert ib.placed[0].order.account == "DU1234567" and ib.placed[0].contract.localSymbol == "MNQZ6"
    r = ad.protect("ibkr-20261202-29", 1, 1, 19950.1, 20075.4)
    s, t = ib.placed[1].order, ib.placed[2].order
    assert (s.orderType, s.action, s.auxPrice) == ("STP", "SELL", 19950.0)
    assert (t.orderType, t.action, t.lmtPrice) == ("LMT", "SELL", 20075.5)
    assert s.ocaGroup == t.ocaGroup == "ibkr-20261202-29" and s.ocaType == 1
    assert r["stop"]["cid"] == "ibkr-20261202-29-s"
    ib.placed[0].orderStatus.status, ib.placed[0].orderStatus.filled, ib.placed[0].orderStatus.avgFillPrice = "Filled", 1, 20000.25
    o = ad.order("ibkr-20261202-29")
    assert o["status"] == "filled" and o["avg_price"] == 20000.25
    ad.cancel("ibkr-20261202-29-s")
    ad.cancel("ibkr-20261202-29")                                 # filled: not cancelled
    assert ib.cancelled == ["ibkr-20261202-29-s"]
    ib.pos = [NS(contract=Contract(secType="FUT", symbol="MNQ", localSymbol="MNQZ6"), position=Decimal("-2")),
              NS(contract=Contract(secType="FUT", symbol="MNQ", localSymbol="MNQH7"), position=Decimal("1")),
              NS(contract=Contract(secType="STK", symbol="QQQ"), position=50.0)]
    assert ad.position() == -2 and ad.position("MNQH7") == 1          # per month, never netted
    assert ad.positions() == {"MNQZ6": -2, "MNQH7": 1}


def test_execution_layer_wiring():
    assert "adapter built" in PLATFORMS["ibkr"]["status"]
    assert isinstance(adapter_for("ibkr", env={"QT_DEPLOYMENT": "cloud"}, ib=FakeIB()), IBKRAdapter)
    assert isinstance(adapter_for("sim"), SimFuturesAdapter)
    assert na.CHAMPION == dict(stop_k=2.0, tgt_k=3.0, vwap_confirm=True)          # frozen strategy untouched
    r = load_accounts()["ibkr_paper_150k_mirror"]
    assert (r.platform, r.instrument, r.max_drawdown, r.risk_frac) == ("ibkr", "MNQ", 4500, 0.15)


# ------------------------------------------------------------------ runner on the simulated futures adapter
def synthetic_qqq(seed=3):
    """40 quiet prior sessions, then a steady up-trend today (QQQ above UB and VWAP from the first check)."""
    rng = np.random.default_rng(seed)
    rows, px = [], 600.0
    days = [d.date() for d in pd.bdate_range(end=DAY - dt.timedelta(days=1), periods=40)] + [DAY]
    for d in days:
        o = dt.datetime.combine(d, dt.time(9, 30), ET)
        path = px + (np.linspace(0, 9, 390) if d == DAY else np.cumsum(rng.normal(0, 0.12, 390)))
        for m in range(390):
            c = float(path[m]); op = float(path[m - 1]) if m else px
            rows.append((o + dt.timedelta(minutes=m), op, max(op, c) + 0.02, min(op, c) - 0.02, c, 10_000.0))
        px = float(path[-1])
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"])
    df["t"] = pd.to_datetime(df["t"], utc=True)
    return df


class Harness:
    def __init__(self, tmp_path, orders=True):
        self.now = at(9, 31)
        self.df = synthetic_qqq()
        self.sim = SimFuturesAdapter(price=20000.0)
        self.db = DB(tmp_path / "t.db")
        self.notes = []
        self.r = NoiseRunner(RunnerCfg(orders=orders), self.sim, self.db, self.bars, clock=lambda: self.now,
                             notify=lambda k, t: self.notes.append((k, t)),
                             sessions=lambda d: (at(9, 30, day=d), at(16, 0, day=d)) if d.weekday() < 5 else None,
                             data_dir=str(tmp_path))

    def bars(self, start, end):
        return self.df[(self.df["t"] >= pd.Timestamp(start)) & (self.df["t"] < pd.Timestamp(end))]

    def go(self, h, m, s=30):
        self.now = at(h, m, s)
        return self.r.step()

    def st(self):
        return self.db.kv_get("ibkr_noise_state")


def test_runner_full_day(tmp_path):
    H = Harness(tmp_path)
    assert H.go(9, 31) == "session"
    D = H.st()["day"]
    assert D["qty"] >= 1 and D["qty"] <= 2 and D["contract"] == "MNQ-SIM"
    H.go(10, 0)                                                   # first check (t=29): long entry + OCA stop/target
    p = H.st()["pos"]
    assert p["side"] == 1 and p["status"] == "open" and p["protected"]
    assert H.sim.position() == D["qty"]
    stop = H.sim.order(p["cid"] + "-s"); tgt = H.sim.order(p["cid"] + "-t")
    assert stop["status"] == "accepted" and stop["px"] < 20000 < tgt["px"]
    H.go(10, 0, 45)                                               # same check again: no second order
    assert sum(1 for o in H.sim.orders.values() if o["type"] == "MKT") == 1
    H.sim.tick_to(tgt["px"] + 1)                                  # target fills at IBKR; OCA cancels the stop
    H.go(10, 10)
    assert H.st()["pos"] is None and H.sim.position() == 0
    assert H.sim.order(p["cid"] + "-s")["status"] == "canceled"
    tr = H.db.kv_get("ibkr_noise_trades")
    assert tr[-1]["why"] == "target" and tr[-1]["pnl_usd"] > 0
    H.go(10, 30)                                                  # still above UB: re-enter long
    assert H.st()["pos"]["side"] == 1
    H.go(15, 59, 10)                                              # flat before the close
    assert H.st()["pos"] is None and H.sim.position() == 0
    assert H.db.kv_get("ibkr_noise_trades")[-1]["why"] == "end of session"
    H.go(16, 0, 30)
    assert any(k == "daily_summary" for k, _ in H.notes)
    assert (tmp_path / "ibkr" / "trades.csv").exists()


def test_stop_not_accepted_closes_and_suspends(tmp_path):
    H = Harness(tmp_path)
    H.go(9, 31)
    H.sim.refuse_protect = True
    H.go(10, 0)
    assert H.st()["pos"] is None and H.sim.position() == 0
    assert H.db.kv_get("ibkr_ctl")["suspended"]
    H.sim.refuse_protect = False
    H.go(10, 30)                                                  # suspended: no new entry
    assert H.st()["pos"] is None and H.st()["day"]["checks"][-1]["skip"].startswith("suspended")


def test_lost_stop_closes(tmp_path):
    H = Harness(tmp_path)
    H.go(9, 31); H.go(10, 0)
    cid = H.st()["pos"]["cid"]
    H.sim.cancel(cid + "-s")                                      # stop cancelled outside the bot
    H.go(10, 5)
    assert H.st()["pos"] is None and H.sim.position() == 0 and H.db.kv_get("ibkr_ctl")["suspended"]


def test_dry_run_places_nothing(tmp_path):
    H = Harness(tmp_path, orders=False)
    H.go(9, 31); H.go(10, 0)
    assert H.sim.orders == {} and H.st()["pos"]["side"] == 1
    H.go(15, 59, 10)
    t = H.db.kv_get("ibkr_noise_trades")[-1]
    assert t["dry_run"] and t["why"] == "end of session"


def test_late_start_skips_missed_checks(tmp_path):
    H = Harness(tmp_path)
    H.go(11, 20)
    D = H.st()["day"]
    assert [c["t"] for c in D["checks"]] == [29, 59, 89] and all(c["skip"].startswith("missed") for c in D["checks"])
    assert H.sim.orders == {}


def test_unknown_position_blocks_entry_and_is_closed_at_close(tmp_path):
    H = Harness(tmp_path)
    H.go(9, 31)
    H.sim.pos = 3                                                 # someone else's MNQ on the bot's account
    H.go(10, 0)
    assert H.st()["pos"] is None and H.db.kv_get("ibkr_ctl")["suspended"]
    H.go(15, 59, 10)
    assert H.sim.position() == 0


def test_daily_loss_stop(tmp_path):
    H = Harness(tmp_path)
    H.go(9, 31)
    st = H.st(); st["trades"].append({"day": str(DAY), "pnl_usd": -1500.0}); H.db.kv_set("ibkr_noise_state", st)
    H.go(10, 0)
    assert H.st()["pos"] is None and H.st()["day"]["checks"][-1]["skip"] == "daily loss stop"


def test_shortened_session_skipped(tmp_path):
    H = Harness(tmp_path)
    H.r.sessions = lambda d: (at(9, 30, day=d), at(13, 0, day=d))
    H.go(10, 0)
    assert H.st()["day"]["skip"] == "shortened session" and H.sim.orders == {}


def test_broker_timed_exit_when_bot_is_down(tmp_path):
    """Bot stops after the entry; IBKR's own 3:59 PM leg closes the position and cancels the stop + target."""
    H = Harness(tmp_path)
    H.go(9, 31); H.go(10, 0)
    p = H.st()["pos"]
    assert p["timed_exit"] and H.sim.order(p["cid"] + "-c")["status"] == "accepted"
    H.sim.clock_to(at(15, 59))                                   # nobody calls step(): the broker acts alone
    assert H.sim.position() == 0
    assert H.sim.order(p["cid"] + "-s")["status"] == "canceled" and H.sim.order(p["cid"] + "-t")["status"] == "canceled"
    H.go(16, 5)                                                   # bot comes back after the close and books it
    assert H.st()["pos"] is None
    assert H.db.kv_get("ibkr_noise_trades")[-1]["why"].startswith("end of session (broker")


def test_ibkr_timed_leg_order_fields():
    ib, ad = connected()
    ad.protect("x", -1, 2, 20100, 19900, flat_at=at(15, 59))
    s, t, c = (x.order for x in ib.placed)
    assert (s.action, t.action, c.action, c.orderType) == ("BUY", "BUY", "BUY", "MKT")
    assert c.goodAfterTime == "20261202 15:59:00 US/Eastern" and c.ocaGroup == "x" and c.orderRef == "x-c"


# ------------------------------------------------------------------ 2026-12-09/10 incident: real ib_async types end to end
class FillingIB(FakeIB):
    """FakeIB that behaves like ib_async 3.x: Decimal quantities/prices/commissions, per-month positions,
    market orders fill at once, OCA siblings cancel, and orders can target any held contract month."""

    def __init__(self, price=20000.0, **kw):
        super().__init__(**kw)
        self.price, self.held = price, {}

    def placeOrder(self, contract, order):
        from ib_async import CommissionReport, Execution, Fill
        t = super().placeOrder(contract, order)
        if order.orderType == "MKT" and not getattr(order, "goodAfterTime", ""):
            q = Decimal(str(order.totalQuantity))
            t.orderStatus.status, t.orderStatus.filled = "Filled", q
            t.orderStatus.avgFillPrice = Decimal(str(self.price))
            m = contract.localSymbol
            closing = self.held.get(m, 0) * (1 if order.action == "BUY" else -1) < 0
            realized = Decimal("-10.62") if closing else 1.7976931348623157e308      # IBKR sends UNSET on opening fills
            t.fills.append(Fill(contract=contract, execution=Execution(orderRef=order.orderRef),
                                commissionReport=CommissionReport(commissionAndFees=Decimal("0.62"),
                                                                  realizedPNL=realized), time=None))
            self.held[m] = self.held.get(m, 0) + (int(q) if order.action == "BUY" else -int(q))
            for o in self._trades:
                if order.ocaGroup and o is not t and o.order.ocaGroup == order.ocaGroup and o.orderStatus.status == "Submitted":
                    o.orderStatus.status = "Cancelled"
        return t

    def cancelOrder(self, order):
        super().cancelOrder(order)
        for t in self._trades:
            if t.order is order:
                t.orderStatus.status = "Cancelled"

    def positions(self, account=""):
        return [NS(contract=Contract(secType="FUT", symbol="MNQ", localSymbol=m, exchange=""), position=Decimal(n))
                for m, n in self.held.items() if n]


def ibkr_harness(tmp_path, day=DAY):
    H = Harness(tmp_path)
    ib = FillingIB(price=20000.0)
    ad = IBKRAdapter(ib=ib, port=4002, clock=lambda: H.now)
    ad.connect()
    H.sim, H.ib = ad, ib
    H.r.ad = ad
    return H


def test_decimal_fill_gets_protected(tmp_path):
    """Exactly the Dec 9 path: a filled entry with Decimal price/commission must end with stop+target+timed exit."""
    H = ibkr_harness(tmp_path)
    H.go(9, 31); H.go(10, 0)
    p = H.st()["pos"]
    assert p["status"] == "open" and p["protected"] and p["entry_px"] == 20000.0
    assert isinstance(p["fees"], float)
    types = {t.order.orderRef: t.order.orderType for t in H.ib.placed}
    assert types[p["cid"] + "-s"] == "STP" and types[p["cid"] + "-t"] == "LMT" and types[p["cid"] + "-c"] == "MKT"
    H.go(15, 59, 10)                                              # bot closes at 15:59 and books a real trade
    assert H.st()["pos"] is None and H.ib.held.get("MNQZ6") == 0
    tr = H.db.kv_get("ibkr_noise_trades")[-1]
    assert tr["why"] == "end of session" and not tr["price_unknown"] and isinstance(tr["pnl_usd"], float)


def test_leftover_closes_the_month_it_was_opened_in(tmp_path):
    """Dec 10: yesterday's MNQZ6 long must be sold in MNQZ6 even after the roll to MNQH7."""
    H = ibkr_harness(tmp_path)
    H.ib.held = {"MNQZ6": 1}
    st = H.r.load()
    st["pos"] = {"cid": "ibkr-20261201-29", "side": 1, "qty": 1, "day": "2026-12-01", "t": 29, "sigma_t": 0.001,
                 "contract": "MNQZ6", "status": "pending", "fees": 0.0, "entry_time": "x"}   # never got an entry price
    H.db.kv_set("ibkr_noise_state", st)
    H.r.ad.front = lambda today=None: (setattr(H.r.ad, "contract", Contract(localSymbol="MNQH7", symbol="MNQ",
                                                                             secType="FUT")) or H.r.ad.contract)
    H.go(9, 31)
    assert H.ib.held == {"MNQZ6": 0}                              # sold Z6, never touched H7
    last = H.ib.placed[-1]
    assert last.contract.localSymbol == "MNQZ6" and last.order.action == "SELL" and last.contract.exchange == "CME"
    tr = H.db.kv_get("ibkr_noise_trades")[-1]
    assert tr["price_unknown"]                                    # booked honestly, no crash (was KeyError entry_px)


def test_spread_is_seen_blocks_entries_and_is_flattened_per_month(tmp_path):
    """+1 MNQZ6 / -1 MNQH7 must not look flat: suspend, then close each leg in its own month at the close."""
    H = ibkr_harness(tmp_path)
    H.ib.held = {"MNQZ6": 1, "MNQH7": -1}
    H.go(9, 31)
    assert H.db.kv_get("ibkr_ctl")["suspended"]
    H.go(10, 0)
    assert H.st()["pos"] is None
    H.go(15, 59, 10)
    assert {k: v for k, v in H.ib.held.items() if v} == {}
    H.go(16, 0, 30)
    msg = [t for k, t in H.notes if k == "daily_summary"][-1]
    assert "PAUSED" in msg
    # the close of positions the bot did not open is reported with IBKR's numbers, not as a silent $0 day
    assert "closed positions the bot did not open" in msg and "MNQZ6 @ 20000.00" in msg and "MNQH7 @ 20000.00" in msg
    assert "IBKR realized $-21.24" in msg


def test_summary_reports_positions_left_open(tmp_path):
    H = ibkr_harness(tmp_path)
    H.go(9, 31)
    H.r.flatten_unknown = lambda st, today: None                  # pretend the flatten failed
    H.ib.held = {"MNQZ6": 2}
    H.go(15, 59, 10); H.go(16, 0, 30)
    msg = [t for k, t in H.notes if k == "daily_summary"][-1]
    assert "STILL OPEN AT IBKR AFTER THE CLOSE" in msg and "MNQZ6" in msg


def test_an_error_in_a_check_does_not_stop_the_close(tmp_path):
    H = Harness(tmp_path)
    H.go(9, 31); H.go(10, 0)
    assert H.st()["pos"]["side"] == 1
    H.r.check = lambda *a: (_ for _ in ()).throw(TypeError("boom"))
    H.go(10, 30)                                                  # error is counted, not fatal
    assert H.st()["day"]["errors"] == 1
    H.go(15, 59, 10)
    assert H.st()["pos"] is None and H.sim.position() == 0


def test_unprotected_open_position_gets_a_stop_next_cycle(tmp_path):
    H = Harness(tmp_path)
    H.go(9, 31)
    real = H.r._protect
    H.r._protect = lambda st, p: (_ for _ in ()).throw(TypeError("crash after fill"))
    H.go(10, 0)
    p = H.st()["pos"]
    assert p["status"] == "open" and not p.get("protected")
    H.r._protect = real
    H.go(10, 1)
    p = H.st()["pos"]
    assert p["protected"] and H.sim.order(p["cid"] + "-s")["status"] == "accepted"
