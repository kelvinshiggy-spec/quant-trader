"""Day-trading paper executor (qt/daytrade/live.py): scanner rules, order flow, kill switches."""
import datetime as dt

import pandas as pd
import pytest

from qt.daytrade.live import Cfg, DayTrader, bg5_signals, daily_prefilter, ibs_value, ET
from qt.db import DB

DAY = dt.date(2026, 12, 2)


def at(h, m, s=0, day=DAY):
    return dt.datetime.combine(day, dt.time(h, m, s), ET).astimezone(dt.timezone.utc)


class FakeBroker:
    def __init__(self):
        self.orders, self.snaps, self.n = {}, {}, 0

    def get_calendar(self, a, b):
        if a.weekday() >= 5:
            return []
        return [{"date": a, "open": dt.datetime.combine(a, dt.time(9, 30)), "close": dt.datetime.combine(a, dt.time(16, 0))}]

    def submit_order(self, spec):
        self.n += 1
        o = {"id": str(self.n), "client_order_id": spec.client_order_id, "symbol": spec.symbol, "side": spec.side,
             "type": spec.type, "qty": spec.qty, "stop_price": spec.stop_price, "tif": spec.time_in_force,
             "status": "new", "filled_qty": 0.0, "filled_avg_price": None}
        self.orders[spec.client_order_id] = o
        return dict(o)

    def fill(self, cid, px):
        self.orders[cid].update(status="filled", filled_qty=self.orders[cid]["qty"], filled_avg_price=px)

    def get_order_by_client_id(self, cid):
        o = self.orders.get(cid)
        return dict(o) if o else None

    def cancel_order(self, oid):
        for o in self.orders.values():
            if o["id"] == oid and o["status"] != "filled":
                o["status"] = "canceled"

    def latest_quotes(self, syms):
        return {s: {"bid": 100.0, "ask": 100.1} for s in syms}

    def get_asset(self, s):
        return {"symbol": s, "shortable": True, "easy_to_borrow": True}

    def snapshots(self, syms):
        return {s: self.snaps[s] for s in syms if s in self.snaps}

    def list_positions(self):
        return []


def daily_frame(sym, n=20, c=100.0, v=20_000_000, rng=2.0):
    days = pd.bdate_range(end=DAY - dt.timedelta(days=1), periods=n)
    return pd.DataFrame({"symbol": sym, "t": [pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=5) for d in days],
                         "o": c, "h": c + rng / 2, "l": c - rng / 2, "c": c, "v": v})


def make_trader(tmp_path, orders=True, gap_sym="GAPR", first_candle=(110.0, 112.0, 109.5, 111.5)):
    def bars(symbols, tf, start, end, feed="sip", adjustment="split"):
        if tf == "1Day":
            return pd.concat([daily_frame(s) for s in symbols])
        if tf == "5Min":
            return pd.DataFrame({"symbol": list(symbols), "v": 10_000.0})
        o, h, l, c = first_candle
        rows = []
        for s in symbols:
            op = o if s == gap_sym else 100.0
            for k in range(5):
                rows.append({"symbol": s, "t": pd.Timestamp(at(9, 30 + k)), "o": op if k == 0 else (c if s == gap_sym else 100.0),
                             "h": h if s == gap_sym else 100.2, "l": l if s == gap_sym else 99.8,
                             "c": c if s == gap_sym else 100.0, "v": 50_000.0 if s == gap_sym else 10_000.0})
        return pd.DataFrame(rows)
    assets = lambda: [{"symbol": s, "name": n} for s, n in (("GAPR", "Gapper Inc"), ("FLAT", "Flat Corp"),
                                                             ("TQQQ", "ProShares UltraPro QQQ 3x"))]
    clock = {"now": at(9, 0)}
    b = FakeBroker()
    t = DayTrader(Cfg(orders=orders, mnq_collect=False), b, DB(tmp_path / "t.db"), bars=bars, assets=assets, clock=lambda: clock["now"])
    return t, b, clock


def test_prefilter_excludes_leveraged_and_small():
    D = pd.concat([daily_frame("BIG"), daily_frame("TQQQ"), daily_frame("SMALL", v=100_000)])
    D["date"] = D["t"].dt.date
    W = daily_prefilter(D, {"TQQQ": "ProShares UltraPro QQQ 3x"})
    assert list(W["symbol"]) == ["BIG"]


def test_bg5_signals_direction_and_gap_filter():
    W = pd.DataFrame({"symbol": ["UP", "DN", "SMALLGAP"], "prev_c": [100.0, 100.0, 100.0], "prev_atr14": [3.0] * 3,
                      "avg5": [1000.0] * 3, "o5": [110.0, 90.0, 103.0], "h5": [112.0, 91.0, 104.0],
                      "l5": [109.0, 88.0, 102.0], "c5": [111.0, 89.0, 103.5], "v5": [5000.0] * 3})
    P = bg5_signals(W).set_index("symbol")
    assert set(P.index) == {"UP", "DN"}
    assert P.loc["UP", "side"] == 1 and P.loc["UP", "entry"] == 112.0
    assert P.loc["DN", "side"] == -1 and P.loc["DN", "entry"] == 88.0


def test_ibs_value():
    assert ibs_value({"day_high": 110, "day_low": 100, "price": 101}) == pytest.approx(0.1)
    assert ibs_value({"day_high": 100, "day_low": 100, "price": 100}) is None


def test_bg5_full_day_flow(tmp_path):
    t, b, clock = make_trader(tmp_path)
    t.step()                                   # 09:00 prep
    assert t.load()["watch"]["rows"]
    clock["now"] = at(9, 35, 30); t.step()     # entry
    st = t.load()
    assert list(st["pos"]) == ["GAPR"]
    o = b.orders[f"bg5-{DAY}-GAPR"]
    assert o["side"] == "buy" and o["type"] == "stop" and o["stop_price"] == 112.0
    # qty: $250 / (0.5 x ATR 2.0) = 250 shares
    assert o["qty"] == 250
    assert t.db.kv_get("daytrade_symbols") == ["GAPR"]
    b.fill(f"bg5-{DAY}-GAPR", 112.05)
    clock["now"] = at(9, 40); t.step()         # protective stop placed
    s = b.orders[f"bg5s-{DAY}-GAPR"]
    assert s["side"] == "sell" and s["stop_price"] == pytest.approx(111.05)
    clock["now"] = at(15, 49); t.step()        # too early for the closing exit
    assert f"bg5x-{DAY}-GAPR-c" not in b.orders
    clock["now"] = at(15, 57); t.step()        # close: cancel stop, plain market exit (paper MOC orders expired)
    assert b.orders[f"bg5s-{DAY}-GAPR"]["status"] == "canceled"
    x = b.orders[f"bg5x-{DAY}-GAPR-c"]
    assert x["tif"] == "day" and x["type"] == "market" and x["qty"] == 250
    b.fill(f"bg5x-{DAY}-GAPR-c", 113.05)
    clock["now"] = at(16, 1); t.step()
    st = t.load()
    assert st["pos"] == {} and st["trades"][-1]["pnl"] == pytest.approx(250.0)
    assert t.db.kv_get("daytrade_symbols") == []


def test_bg5_unfilled_entry_cancelled_at_1130(tmp_path):
    t, b, clock = make_trader(tmp_path)
    t.step(); clock["now"] = at(9, 35, 30); t.step()
    clock["now"] = at(11, 30, 5); t.step()
    assert b.orders[f"bg5-{DAY}-GAPR"]["status"] == "canceled"
    assert t.load()["pos"] == {}


def test_paused_flag_blocks_entries_and_emergency_flattens(tmp_path):
    t, b, clock = make_trader(tmp_path)
    t.db.kv_set("flags", {"paused": True})
    t.step(); clock["now"] = at(9, 35, 30); t.step()
    assert b.orders == {}
    t2, b2, clock2 = make_trader(tmp_path / "x")
    t2.step(); clock2["now"] = at(9, 35, 30); t2.step()
    b2.fill(f"bg5-{DAY}-GAPR", 112.0)
    clock2["now"] = at(9, 40); t2.step()
    t2.db.kv_set("flags", {"emergency": True})
    clock2["now"] = at(10, 0); t2.step()
    x = b2.orders[f"bg5x-{DAY}-GAPR"]
    assert x["tif"] == "day" and x["type"] == "market"
    assert t2.load()["halted"] is True


def test_skips_symbols_the_engine_holds(tmp_path):
    t, b, clock = make_trader(tmp_path)
    t.db.kv_set("ledger", {"positions": {"GAPR": {"qty": 1}}})
    t.step(); clock["now"] = at(9, 35, 30); t.step()
    assert b.orders == {}


def test_orders_off_is_dry_run(tmp_path):
    t, b, clock = make_trader(tmp_path, orders=False)
    t.step(); clock["now"] = at(9, 35, 30); t.step()
    assert b.orders == {}


def test_ibs_entry_and_next_day_exit(tmp_path):
    t, b, clock = make_trader(tmp_path)
    t.cfg.bg5 = False
    b.snaps = {"SPY": {"day_high": 110, "day_low": 100, "price": 101}, "QQQ": {"day_high": 110, "day_low": 100, "price": 109}}
    clock["now"] = at(15, 56); t.step()
    o = b.orders[f"ibs-{DAY}-SPY"]
    assert o["tif"] == "day" and o["type"] == "market" and o["side"] == "buy" and o["qty"] == 123
    assert f"ibs-{DAY}-QQQ" not in b.orders
    b.fill(f"ibs-{DAY}-SPY", 101.0)
    clock["now"] = at(16, 5); t.step()
    nxt = DAY + dt.timedelta(days=1)
    b.snaps = {"SPY": {"day_high": 103, "day_low": 100, "price": 102.5}}
    clock["now"] = at(15, 56, day=nxt); t.step()
    x = b.orders[f"ibsx-{nxt}-SPY"]
    assert x["side"] == "sell" and x["tif"] == "day"
    b.fill(f"ibsx-{nxt}-SPY", 102.5)
    clock["now"] = at(16, 5, day=nxt); t.step()
    assert t.load()["trades"][-1]["pnl"] == pytest.approx(123 * 1.5)


def test_daily_loss_cap_flattens(tmp_path):
    t, b, clock = make_trader(tmp_path)
    t.step(); clock["now"] = at(9, 35, 30); t.step()
    b.fill(f"bg5-{DAY}-GAPR", 112.0)
    clock["now"] = at(9, 40); t.step()
    b.list_positions = lambda: [{"symbol": "GAPR", "current_price": 107.0}]   # -$1,250 open
    clock["now"] = at(9, 41); t.step()
    assert f"bg5x-{DAY}-GAPR" in b.orders and t.load()["halted"] is True


def test_expired_close_order_is_booked_and_rest_closed_next_open(tmp_path):
    t, b, clock = make_trader(tmp_path)
    st = t.load()
    st["pos"]["CRM"] = {"sleeve": "bg5", "side": 1, "qty": 61, "entry": 171.0, "entry_px": 171.33, "status": "open",
                        "entry_cid": "e", "day": str(DAY), "atr": 4.0, "exit_cid": f"bg5x-{DAY}-CRM", "exit_why": "close"}
    b.orders[f"bg5x-{DAY}-CRM"] = {"id": "9", "client_order_id": f"bg5x-{DAY}-CRM", "symbol": "CRM", "side": "sell",
                                    "type": "market", "qty": 61, "status": "expired", "filled_qty": 20.0, "filled_avg_price": 182.63}
    st.update(day=str(DAY), halted=False, done=["bg5_prep", "bg5_entry", "bg5_cutoff", "bg5_close", "ibs"])
    t.cfg.noise = False
    t.save(st)
    clock["now"] = at(16, 30); t.step()
    st = t.load()
    assert st["pos"]["CRM"]["qty"] == 41 and "exit_cid" not in st["pos"]["CRM"]
    assert st["trades"][-1]["qty"] == 20 and st["trades"][-1]["pnl"] == pytest.approx(20 * (182.63 - 171.33))
    nxt = DAY + dt.timedelta(days=1)
    clock["now"] = at(9, 31, day=nxt); t.step()
    o = b.orders[f"bg5x-{nxt}-CRM-old"]
    assert o["qty"] == 41 and o["type"] == "market" and o["tif"] == "day"
    assert not t.load().get("noise_incidents")          # BG5 problems don't count against the NOISE test


def test_part_filled_entry_is_closed_not_orphaned_at_cutoff(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    t, b, clock = make_trader(tmp_path)
    t.step(); clock["now"] = at(9, 35, 30); t.step()
    b.orders[f"bg5-{DAY}-GAPR"].update(status="partially_filled", filled_qty=100.0, filled_avg_price=112.05)
    clock["now"] = at(9, 40); t.step()
    p = t.load()["pos"]["GAPR"]
    assert p["status"] == "pending" and p["part_qty"] == 100     # not booked as a 100-share position
    clock["now"] = at(11, 30, 5); t.step()                       # entry window over: cancel the rest, close the 100
    x = b.orders[f"bg5x-{DAY}-GAPR"]
    assert x["qty"] == 100 and x["type"] == "market" and x["tif"] == "day"
    assert t.load()["pos"]["GAPR"]["status"] == "open"
