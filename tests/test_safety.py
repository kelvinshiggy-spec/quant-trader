"""Execution and safety (owner request 2026-12-01, section 5): duplicate orders, audit, loss limits, emergency
shutdown, broker outage and automatic recovery. Synthetic broker and data; nothing here is a trading result."""
import datetime as dt

from qt.broker.base import OrderSpec
from tests.test_experimental import make


def _open_trade(tmp_path, monkeypatch):
    e, db = make(tmp_path, monkeypatch, EXPERIMENTAL_STRATEGIES="Z_test")
    e.startup()
    e.cycle()
    t = db.one("SELECT * FROM trades")
    assert t and t["status"] == "open"
    return e, db, t


def _check(a, name):
    return next(c for c in a["checks"] if c["name"] == name)


def test_audit_clean_after_normal_trade(tmp_path, monkeypatch):
    e, db, t = _open_trade(tmp_path, monkeypatch)
    a = e.audit(e.clock())
    for name in ("duplicate_orders", "ledger_vs_broker", "protective_stops"):
        assert _check(a, name)["status"] == "ok", _check(a, name)
    assert db.kv_get("audit")["checks"]


def test_restart_does_not_duplicate_entry(tmp_path, monkeypatch):
    e, db, t = _open_trade(tmp_path, monkeypatch)
    n_broker = len(e.broker.orders)
    # resubmitting the same entry (e.g. after a crash mid-submit) is suppressed locally and refused by the broker
    spec = OrderSpec(f"qt-{t['trade_id']}-entry", t["symbol"], "buy", "limit", qty=1.0, limit_price=t["entry_price"])
    e.tm.om.submit(spec, t["trade_id"], "entry", t["entry_price"])
    assert len(e.broker.orders) == n_broker
    e.cycle()  # another cycle on the same signal bar must not open a second trade on the symbol
    assert db.one("SELECT COUNT(*) c FROM trades WHERE symbol=?", (t["symbol"],))["c"] == 1


def test_audit_flags_duplicates_and_unknown_broker_orders(tmp_path, monkeypatch):
    e, db, t = _open_trade(tmp_path, monkeypatch)
    db.insert("orders", {"client_order_id": "qt-%s-entryB" % t["trade_id"], "trade_id": t["trade_id"],
                         "symbol": t["symbol"], "side": "buy", "kind": "entry", "status": "filled"})
    e.broker.submit_order(OrderSpec("qt-ghost123-entry", "SPY", "buy", "market", qty=0.01))
    c = _check(e.audit(e.clock()), "duplicate_orders")
    assert c["status"] == "fail" and "2 entry orders" in c["detail"] and "no known trade" in c["detail"]
    ev = db.query("SELECT * FROM events WHERE kind='audit'")
    assert ev and ev[0]["level"] == "critical"
    e.audit(e.clock())  # the same failure is not notified twice
    assert len(db.query("SELECT * FROM events WHERE kind='audit'")) == 1


def test_audit_flags_missing_stop(tmp_path, monkeypatch):
    e, db, t = _open_trade(tmp_path, monkeypatch)
    db.execute("UPDATE orders SET status='canceled' WHERE trade_id=? AND kind='stop'", (t["trade_id"],))
    db.execute("UPDATE trades SET entry_time=? WHERE trade_id=?",
               ((e.clock() - dt.timedelta(minutes=10)).isoformat(), t["trade_id"]))
    c = _check(e.audit(e.clock()), "protective_stops")
    assert c["status"] == "fail" and t["symbol"] in c["detail"]


def test_daily_loss_limit_blocks_new_entries(tmp_path, monkeypatch):
    e, db = make(tmp_path, monkeypatch, EXPERIMENTAL_STRATEGIES="Z_test")
    e.startup()
    eq = e.equity()
    e.marks.update(day=e.clock().astimezone(dt.timezone(dt.timedelta(hours=-5))).date().isoformat(),
                   day_start=eq / (1 - e.limits.max_daily_loss_pct / 100) + 0.01, session_peak=eq)
    e.db.kv_set("marks", e.marks)
    ok, reasons, _ = e.guardian.account_gates(e.account_state(e.clock()))
    assert not ok and any("daily" in r for r in reasons)
    e.cycle()
    assert db.one("SELECT COUNT(*) c FROM trades")["c"] == 0


def test_emergency_shutdown_blocks_all_new_entries_including_options(tmp_path, monkeypatch):
    e, db = make(tmp_path, monkeypatch, EXPERIMENTAL_STRATEGIES="Z_test")
    e.startup()
    db.insert("commands", {"ts": "x", "command": "emergency_shutdown", "args": {}, "requested_by": "t"})
    e.cycle()
    assert db.one("SELECT COUNT(*) c FROM trades")["c"] == 0
    assert "emergency" in e.entries_blocked_by()   # options and crypto use the same gate
    db.insert("commands", {"ts": "x", "command": "clear_emergency", "args": {}, "requested_by": "t"})
    e.process_commands()
    assert not e.entries_blocked_by() and e.guardian.account_gates(e.account_state(e.clock()))[0]


def test_broker_outage_blocks_then_recovers_automatically(tmp_path, monkeypatch):
    e, db = make(tmp_path, monkeypatch, EXPERIMENTAL_STRATEGIES="Z_test")
    e.startup()
    e.broker.offline = True
    for _ in range(3):
        e.reconcile()
    assert "broker" in e.integrity and "broker" in e.entries_blocked_by()
    e.broker.offline = False
    e.last_recon = -1e9
    e.cycle()   # reconnects by itself: integrity clears and the pending signal trades
    assert "broker" not in e.integrity
    assert db.one("SELECT COUNT(*) c FROM trades")["c"] == 1
    assert db.query("SELECT * FROM events WHERE kind='integrity' AND message='integrity restored'")


def test_shortlist_strategies_registered_for_daily_paper_test(tmp_path, monkeypatch):
    """2026-12-01 owner choice: T15 (sprint params, daily) and R with ibs 0.1 are forward-tested on paper."""
    from qt.engine import OWNER_PARAMS
    from qt.strategies.library import BY_NAME
    e, db = make(tmp_path, monkeypatch, ALLOW_OVERNIGHT_HOLDS="true", OVERRIDE_STRATEGIES="R_ibs_reversion,T15_demand_zone")
    assert BY_NAME["T15_demand_zone"]().timeframe == "1Day"
    assert db.one("SELECT status FROM strategy_status WHERE strategy='T15_demand_zone'")["status"] == "shadow"
    db.upsert("strategy_status", {"strategy": "R_ibs_reversion", "version": "1", "params": '{"ibs": 0.2}',
                                  "status": "rejected", "approved": 0, "oos_metrics": "{}"}, "strategy")
    active, _ = e.active_strategies("1Day")
    got = {r["strategy"]: r for r in active}
    assert got["T15_demand_zone"]["status"] == "override" and got["R_ibs_reversion"]["status"] == "override"
    assert got["R_ibs_reversion"]["_inst"].p("ibs") == OWNER_PARAMS["R_ibs_reversion"]["ibs"]
    assert got["T15_demand_zone"]["_inst"].exit_plan().target_r == 3.0
    assert not [r for r in e.active_strategies("5Min")[0] if r["status"] == "override"]  # intraday paused
