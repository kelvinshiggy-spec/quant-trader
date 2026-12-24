"""NOISE sleeve operations: stop confirmation, suspension, leftover positions, entry cap, reconciliation,
stale data, end-of-day records/reports and the pre-registered forward milestones."""
import datetime as dt

import pandas as pd
import pytest

from qt.core import forward as fw
from tests.test_core_noise import AutoFill, make, path_up
from tests.test_daytrade_live import at, DAY


class PosBroker(AutoFill):
    """AutoFill that also keeps broker positions, so reconciliation sees the truth."""
    def __init__(self):
        super().__init__(); self.pos = {}

    def fill(self, cid, px):
        super().fill(cid, px)
        o = self.orders[cid]
        self.pos[o["symbol"]] = self.pos.get(o["symbol"], 0) + (o["qty"] if o["side"] == "buy" else -o["qty"])

    def list_positions(self):
        return [{"symbol": s, "qty": q, "current_price": 101.0} for s, q in self.pos.items() if q]


def mk(tmp_path, broker=None, **cfg):
    t, b, clock = make(tmp_path, path_up())
    if broker is not None:
        t.broker = b = broker
    for k, v in cfg.items():
        setattr(t.cfg, k, v)
    t.data_dir = str(tmp_path)
    return t, b, clock


@pytest.fixture(autouse=True)
def nosleep(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)


def test_stop_rejected_closes_position_and_suspends(tmp_path):
    class Rej(PosBroker):
        def submit_order(self, spec):
            o = super().submit_order(spec)
            if spec.type == "stop":
                self.orders[spec.client_order_id]["status"] = "rejected"
            return o
    t, b, clock = mk(tmp_path, Rej())
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    assert any(k.startswith(f"noisex-{DAY}-QQQ-n") for k in b.orders)     # closed at market
    assert t.db.kv_get("noise_ctl")["suspended"] is True
    clock["now"] = at(10, 30, 6); t.step()
    assert f"noise-{DAY}-QQQ-59" not in b.orders                          # no new entries while suspended


def test_suspended_sleeve_places_no_entries(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker())
    t.db.kv_set("noise_ctl", {"suspended": True, "reason": "test"})
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    assert not any(k.startswith("noise-") for k in b.orders)


def test_leftover_position_from_yesterday_is_closed(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker())
    st = t.load()
    st["pos"]["QQQ"] = {"sleeve": "noise", "side": 1, "qty": 10, "entry": 100.0, "entry_px": 100.0, "status": "open",
                        "entry_cid": "x", "day": str(DAY - dt.timedelta(days=1)), "t": 29, "sigma_t": 0.01}
    t.save(st)
    clock["now"] = at(9, 45); t.step()
    o = b.orders[f"noisex-{DAY}-QQQ-old"]
    assert o["type"] == "market" and o["tif"] == "day" and o["side"] == "sell"


def test_entry_cap_blocks_runaway_orders(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker(), noise_max_entries=0)
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    assert not any(k.startswith("noise-") for k in b.orders)
    assert t.load()["noise_halt"] == "entry cap reached"


class FixBroker(PosBroker):
    """Reports side and average price like Alpaca (qty positive, side long/short)."""
    def list_positions(self):
        return [{"symbol": s, "qty": abs(q), "side": "long" if q > 0 else "short", "current_price": 101.0,
                 "avg_entry_price": 101.5} for s, q in self.pos.items() if q]


def test_untracked_shares_are_closed_then_repeat_suspends(tmp_path):
    # 2026-12-04: an 86-share entry was booked as 48; the other 38 stayed short at the broker over the weekend.
    b = FixBroker(); b.pos["QQQ"] = -38
    t, b, clock = mk(tmp_path, b)
    t.step()
    assert t.load()["noise_orphan"] == -38 and t.db.kv_get("daytrade_symbols") == ["QQQ"]   # engine won't flag it
    for k in range(3):
        clock["now"] = at(9, 31, 15 * k); t.step()
    o = b.orders[f"noisefix-{DAY}-QQQ-1"]
    assert o["side"] == "buy" and o["qty"] == 38 and o["type"] == "market"
    clock["now"] = at(9, 32); t.step()
    assert b.pos["QQQ"] == 0 and not (t.db.kv_get("noise_ctl") or {}).get("suspended")
    assert "noise_orphan" not in t.load() and t.db.kv_get("daytrade_symbols") == []
    fix = t.load()["trades"][-1]
    assert fix["sleeve"] == "noise-fix" and fix["qty"] == 38 and fix["pnl"] == pytest.approx(38 * 0.5)  # short 101.5, bought 101
    assert t.db.kv_get("noise_trades") in (None, [])        # an execution error is not a strategy trade
    b.pos["QQQ"] = 500                                      # untracked shares again, same day
    for k in range(3):
        clock["now"] = at(9, 33, 15 * k); t.step()
    assert b.orders[f"noisefix-{DAY}-QQQ-2"]["side"] == "sell"
    assert t.db.kv_get("noise_ctl")["suspended"] is True


def test_bot_holding_more_than_broker_suspends(tmp_path):
    b = FixBroker()
    t, b, clock = mk(tmp_path, b)
    t.step(); clock["now"] = at(10, 0, 6); t.step()          # NOISE goes long
    assert t.load()["pos"]["QQQ"]["status"] == "open"
    b.pos["QQQ"] = 0                                         # shares vanished at the broker
    for k in range(3):
        clock["now"] = at(10, 5, 15 * k); t.step()
    assert t.db.kv_get("noise_ctl")["suspended"] is True
    assert not any(k.startswith("noisefix-") for k in b.orders)


def test_partial_fill_waits_for_the_whole_order(tmp_path):
    class Part(PosBroker):
        def fill(self, cid, px):
            if cid.startswith("noise-") and not getattr(self, "go", False):
                o = self.orders[cid]
                o.update(status="partially_filled", filled_qty=48.0, filled_avg_price=px)
                return
            super().fill(cid, px)
    t, b, clock = mk(tmp_path, Part())
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    p = t.load()["pos"]["QQQ"]
    assert p["status"] == "pending" and p["part_qty"] == 48 and not any(k.startswith("noises-") for k in b.orders)
    cid = f"noise-{DAY}-QQQ-29"
    b.go = True; b.fill(cid, b.orders[cid]["filled_avg_price"])
    clock["now"] = at(10, 1, 30); t.step()
    p = t.load()["pos"]["QQQ"]
    assert p["status"] == "open" and p["qty"] == b.orders[cid]["qty"] and p["qty"] > 48
    assert b.orders[f"noises-{DAY}-QQQ-29"]["qty"] == p["qty"]   # the stop covers every share


def test_dropped_closing_exit_is_resent(tmp_path):
    class Drop(PosBroker):
        def fill(self, cid, px):
            if cid.endswith("-c"):
                self.orders[cid]["status"] = "expired"      # what Alpaca paper did to the closing orders
                return
            super().fill(cid, px)
    t, b, clock = mk(tmp_path, Drop())
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    qty = t.load()["pos"]["QQQ"]["qty"]
    clock["now"] = at(15, 57); t.step()
    assert b.orders[f"noisex-{DAY}-QQQ-c"]["status"] == "expired"
    clock["now"] = at(15, 57, 15); t.step()
    o = b.orders[f"noisex-{DAY}-QQQ-c2"]
    assert o["qty"] == qty and o["type"] == "market" and o["status"] == "filled"
    clock["now"] = at(15, 57, 30); t.step()
    assert t.load()["pos"] == {}


def test_one_time_resume_clears_only_that_suspension(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker(), noise_resume="2026-12-04T15:33:11")
    t.db.kv_set("noise_ctl", {"suspended": True, "reason": "x", "at": "2026-12-04T15:33:11", "by": "bot"})
    t.step()
    assert t.db.kv_get("noise_ctl")["suspended"] is False
    t.db.kv_set("noise_ctl", {"suspended": True, "reason": "y", "at": "2026-12-07T15:00:00", "by": "bot"})
    clock["now"] = at(10, 0, 6); t.step()
    assert t.db.kv_get("noise_ctl")["suspended"] is True


def test_stale_data_skips_the_check(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker())
    old = [r for r in path_up() if r["t"] < pd.Timestamp(at(9, 40))]
    t.bars = (lambda f: (lambda symbols, tf, start, end, feed="sip", adjustment="split":
                         pd.DataFrame(old) if feed == "iex" else f(symbols, tf, start, end, feed, adjustment)))(t.bars)
    b.latest_quotes = lambda syms: {}
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    assert t.load()["noise"]["checks"][-1]["skip"] == "stale data"
    assert not any(k.startswith("noise-") for k in b.orders)


def test_end_of_day_record_report_and_permanent_history(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker())
    t.step()
    for h, m in [(10, 0), (10, 30), (11, 0), (11, 30), (12, 0), (12, 30), (13, 0), (13, 30), (14, 0), (14, 30), (15, 0), (15, 30)]:
        clock["now"] = at(h, m + 1, 6); t.step()
    clock["now"] = at(15, 57); t.step()
    b.fill(f"noisex-{DAY}-QQQ-c", 102.0)
    clock["now"] = at(16, 6); t.step()
    days = t.db.kv_get("noise_days")
    assert days[-1]["checks_expected"] == 12 and days[-1]["checks_run"] == 12 and days[-1]["checks_missed"] == 0
    tr = t.db.kv_get("noise_trades")
    assert len(tr) == 1 and tr[0]["instrument"].startswith("QQQ") and "mnq_pnl" in tr[0] and tr[0]["exit_ref"] == 100.0
    assert (tmp_path / "noise" / "trades.csv").read_text().count("\n") == 2
    r = t.db.one("SELECT * FROM reports WHERE kind='noise_daily'")
    assert r and "daily report" in r["body"] and "DISABLED" in r["body"]


def test_missed_checks_are_counted(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker())
    t.step(); clock["now"] = at(10, 0, 6); t.step()           # bot "down" for the rest of the day
    clock["now"] = at(16, 6); t.step()
    d = t.db.kv_get("noise_days")[-1]
    assert d["checks_run"] == 1 and d["checks_missed"] == 11
    assert any("not run" in w for w in d["missed_why"])


def trades(xs):
    return [{"side": 1, "qty": 82, "entry_px": 100.0, "exit_px": 100.0 + (x + 1.24) / 82, "pnl": x,
             "exit_day": str(DAY + dt.timedelta(days=i)), "entry_ref": 100.0, "exit_ref": 100.0 + (x + 1.24) / 82}
            for i, x in enumerate(xs)]


def test_forward_milestones_use_preregistered_bands():
    B = fw.baseline()
    good = trades([300, -150, -150] * 9)                     # 27 trades, PF 1.0, win rate 33%
    days = [{"date": t["exit_day"], "checks_run": 12, "checks_expected": 12} for t in good]
    S = fw.full(good, days)
    ms = {m["name"]: m for m in S["milestones"]}
    assert ms["First 5 sessions: operational reliability"]["status"] == "pass"
    m25 = ms["20-30 trades: preliminary assessment"]
    assert m25["status"] in ("pass", "warning") and set(m25["checks"]) >= {"net_usd", "win_rate", "profit_factor"}
    bad = trades([-300] * 25)
    S2 = fw.full(bad, days[:25])
    assert {m["name"]: m for m in S2["milestones"]}["20-30 trades: preliminary assessment"]["status"] == "fail"
    assert S["live_enabled"] is False and all(not g["met"] for g in S["live_gates"])
    assert B["milestones"]["100"]["net_usd"]["p05"] < 0 < B["milestones"]["100"]["net_usd"]["p50"]


def test_weekly_report_text():
    tr = trades([100, -50])
    S = fw.full(tr, [{"date": t["exit_day"]} for t in tr])
    txt = fw.weekly_report(fw._week(tr[0]["exit_day"]), S, {"bal": 50, "status": "active", "history": []}, "mirror")
    assert "weekly report" in txt and "DISABLED" in txt


def test_owner_flatten_kill_switch(tmp_path):
    t, b, clock = mk(tmp_path, PosBroker())
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    assert t.load()["pos"]["QQQ"]["status"] == "open"
    t.db.kv_set("noise_ctl", {"suspended": True, "flatten": True})
    clock["now"] = at(10, 10); t.step()
    assert b.orders[f"noisex-{DAY}-QQQ-k"]["type"] == "market"
    assert t.db.kv_get("noise_ctl") == {"suspended": True, "flatten": False}


def test_projectx_adapter_refuses_cloud():
    from qt.core.execution import LocalOnlyError, adapter_for
    with pytest.raises(LocalOnlyError):
        adapter_for("projectx", env={"QT_DEPLOYMENT": "cloud"})
    adapter_for("projectx", env={"QT_DEPLOYMENT": "local"})          # allowed locally (still not implemented)
