"""Execution and data audit for the live paper bot (owner request 2026-12-01, section 5 "Execution and safety").

Runs inside the engine every 30 minutes and on demand. It only READS: it never places, changes or cancels orders.
Each check returns ok / warn / fail with a plain-language detail; any fail is logged as an event and notified once.

Checks
1. duplicate_orders   - no trade has two entry orders; no symbol has two active trades; no two entries for the same
                        symbol and strategy within 2 minutes; every broker order with our "qt-" id belongs to a known trade.
2. ledger_vs_broker   - the virtual ledger's positions match Alpaca's (from the engine's reconciliation).
3. protective_stops   - every open stock trade has a live broker stop during market hours; every crypto trade always.
4. fill_quality       - entry fills vs the price the bot expected (slippage in bps, last 7 days).
5. data_accuracy      - the live IEX bars the engine trades on vs Alpaca's consolidated SIP bars for the same minutes
                        (SIP is only available 15+ minutes late on the free plan, so bars 20-120 minutes old are used).
6. loss_limits        - daily / weekly / drawdown budgets left, emergency / pause / halt flags.
"""
from __future__ import annotations

import datetime as dt
import logging

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

ACTIVE = ("pending_entry", "open", "exiting")
LIVE_STOP = ("new", "accepted", "pending_new", "held", "partially_filled", "pending_replace", "submitted",
             "pending_submit", "uncertain")
SLIP_WARN_BPS, SLIP_FAIL_BPS = 25.0, 75.0      # worst entry slippage vs expected price
DATA_WARN_BPS, DATA_FAIL_BPS = 10.0, 40.0      # median |IEX close - SIP close| per symbol


def _c(name: str, status: str, detail: str, **data) -> dict:
    return {"name": name, "status": status, "detail": detail, **({"data": data} if data else {})}


def _trade_id_of(cid: str | None) -> str | None:
    if not cid or not cid.startswith("qt-") or "-" not in cid[3:]:
        return None
    return cid[3:].rsplit("-", 1)[0]


def check_duplicates(e, now: dt.datetime) -> dict:
    db = e.db
    probs = []
    for r in db.query("SELECT trade_id, COUNT(*) n FROM orders WHERE kind='entry' GROUP BY trade_id HAVING n > 1"):
        probs.append(f"trade {r['trade_id']} has {r['n']} entry orders")
    for r in db.query(f"SELECT symbol, COUNT(*) n FROM trades WHERE status IN {ACTIVE} GROUP BY symbol HAVING n > 1"):
        probs.append(f"{r['symbol']} has {r['n']} active trades")
    rows = db.query("SELECT symbol, strategy, entry_time FROM trades WHERE entry_time >= ? AND entry_time IS NOT NULL "
                    "ORDER BY symbol, strategy, entry_time", ((now - dt.timedelta(days=2)).isoformat(),))
    for a, b in zip(rows, rows[1:]):
        if a["symbol"] == b["symbol"] and a["strategy"] == b["strategy"]:
            gap = (dt.datetime.fromisoformat(b["entry_time"]) - dt.datetime.fromisoformat(a["entry_time"])).total_seconds()
            if gap < 120:
                probs.append(f"{a['symbol']} {a['strategy']}: two entries {gap:.0f}s apart")
    checked = None
    if hasattr(e.broker, "recent_orders"):
        try:
            bo = e.broker.recent_orders(now - dt.timedelta(days=2))
            known = {r["trade_id"] for r in db.query("SELECT trade_id FROM trades")}
            try:
                known |= {r["trade_id"] for r in db.query("SELECT trade_id FROM options_trades")}
            except Exception:  # noqa: BLE001
                pass
            checked = len(bo)
            for o in bo:
                tid = _trade_id_of(o.get("client_order_id"))
                if tid and tid not in known:
                    probs.append(f"broker order {o['client_order_id']} ({o.get('symbol')}) belongs to no known trade")
        except Exception as ex:  # noqa: BLE001
            return _c("duplicate_orders", "warn", f"could not read broker orders: {ex}")
    if probs:
        return _c("duplicate_orders", "fail", "; ".join(probs[:5]))
    return _c("duplicate_orders", "ok", f"no duplicates ({checked if checked is not None else 'local'} broker orders "
                                        "checked over 2 days)")


def check_ledger(e, now) -> dict:
    bad = {k: v for k, v in (e.integrity or {}).items() if k.startswith(("pos:", "unexpected:", "ledger"))}
    if bad:
        return _c("ledger_vs_broker", "fail", "; ".join(list(bad.values())[:5]))
    if "broker" in (e.integrity or {}):
        return _c("ledger_vs_broker", "warn", "broker unreachable at the last reconciliation")
    n = len(e.tm.ledger.positions)
    return _c("ledger_vs_broker", "ok", f"{n} position(s); ledger and Alpaca agree")


def check_stops(e, now, market_open: bool) -> dict:
    missing, soft = [], []
    for t in e.tm.active_trades():
        if t["status"] != "open":
            continue
        if t["asset_class"] != "crypto" and not market_open:
            continue  # stock stops are DAY orders: re-placed at each open
        so = e.tm.current_stop_order(t["trade_id"])
        if so is None or so["status"] not in LIVE_STOP:
            age = (now - dt.datetime.fromisoformat(t["entry_time"])).total_seconds() if t["entry_time"] else 1e9
            (soft if age < 180 else missing).append(t["symbol"])
    if missing:
        return _c("protective_stops", "fail", "no live broker stop (software stop only) for " + ", ".join(missing))
    if soft:
        return _c("protective_stops", "warn", "stop being placed for " + ", ".join(soft))
    return _c("protective_stops", "ok", "every open trade has a live broker stop" if market_open
              else "crypto trades protected; stock stops are re-placed at the open")


def check_fills(e, now) -> dict:
    rows = e.db.query("SELECT symbol, slippage_bps, expected_price, filled_avg_price FROM orders WHERE kind='entry' "
                      "AND status='filled' AND submitted_at >= ? AND expected_price > 0",
                      ((now - dt.timedelta(days=7)).isoformat(),))
    s = []
    for r in rows:
        v = r["slippage_bps"]
        if v is None and r["filled_avg_price"]:
            v = (r["filled_avg_price"] / r["expected_price"] - 1) * 1e4
        if v is not None:
            s.append((float(v), r["symbol"]))
    if not s:
        return _c("fill_quality", "ok", "no filled entries in the last 7 days")
    vals = np.array([v for v, _ in s])
    worst_v, worst_sym = max(s)
    st = "fail" if worst_v > SLIP_FAIL_BPS else "warn" if worst_v > SLIP_WARN_BPS else "ok"
    return _c("fill_quality", st, f"{len(s)} entries: median slippage {np.median(vals):+.1f} bps, worst {worst_v:+.1f} "
                                  f"bps ({worst_sym}); positive = paid more than expected",
              n=len(s), median_bps=round(float(np.median(vals)), 2), worst_bps=round(worst_v, 2))


def check_data(e, now, market_open: bool, max_symbols: int = 8) -> dict:
    if not market_open or not getattr(e, "bars", None):
        return _c("data_accuracy", "ok", "market closed: checked during trading hours")
    syms = [s for s in e.watchlist if s in e.bars][:max_symbols]
    if not syms:
        return _c("data_accuracy", "ok", "no live bars yet")
    a, b = now - dt.timedelta(minutes=120), now - dt.timedelta(minutes=20)
    try:
        sip = e.hist._fetch(syms, "5Min", a.date(), b.date(), "us_equity", "sip")
    except Exception as ex:  # noqa: BLE001
        return _c("data_accuracy", "warn", f"SIP comparison bars unavailable: {ex}")
    per = {}
    for s in syms:
        x, y = e.bars.get(s), sip.get(s)
        if x is None or y is None or x.empty or y.empty:
            continue
        x = x[(x.index >= pd.Timestamp(a)) & (x.index <= pd.Timestamp(b))]["close"]
        j = pd.concat([x, y["close"]], axis=1, join="inner").dropna()
        if len(j) >= 3:
            per[s] = float(np.median(np.abs(j.iloc[:, 0] / j.iloc[:, 1] - 1)) * 1e4)
    if not per:
        return _c("data_accuracy", "ok", "not enough overlapping bars yet")
    worst = max(per, key=per.get)
    st = "fail" if per[worst] > DATA_FAIL_BPS else "warn" if per[worst] > DATA_WARN_BPS else "ok"
    return _c("data_accuracy", st, f"live IEX vs consolidated SIP closes on {len(per)} symbols: median gap "
                                   f"{np.median(list(per.values())):.1f} bps, worst {per[worst]:.1f} bps ({worst})",
              per_symbol={k: round(v, 2) for k, v in per.items()})


def check_limits(e, now) -> dict:
    g = e.db.kv_get("guardian_status") or {}
    f = e.flags()
    on = [k for k in ("emergency", "paused", "drawdown_halt") if f.get(k)]
    L = e.limits
    detail = (f"daily loss limit {L.max_daily_loss_pct:g}% (${g.get('daily_budget_left', 0):.2f} left), weekly "
              f"{L.max_weekly_loss_pct:g}% (${g.get('weekly_budget_left', 0):.2f} left), drawdown halt "
              f"{L.max_drawdown_pct:g}% (${g.get('drawdown_budget_left', 0):.2f} left); risk per trade "
              f"{L.risk_per_trade_pct:g}%")
    if on:
        return _c("loss_limits", "warn", "new entries stopped by: " + ", ".join(on) + ". " + detail)
    return _c("loss_limits", "ok", detail)


def run_audit(e, now: dt.datetime, market_open: bool) -> dict:
    checks = []
    for fn, args in ((check_duplicates, ()), (check_ledger, ()), (check_stops, (market_open,)), (check_fills, ()),
                     (check_data, (market_open,)), (check_limits, ())):
        try:
            checks.append(fn(e, now, *args))
        except Exception as ex:  # noqa: BLE001  an audit bug must never stop trading
            log.exception("audit check %s failed", fn.__name__)
            checks.append(_c(fn.__name__.replace("check_", ""), "warn", f"check could not run: {ex}"))
    worst = "fail" if any(c["status"] == "fail" for c in checks) else \
        "warn" if any(c["status"] == "warn" for c in checks) else "ok"
    return {"at": now.isoformat(), "status": worst, "checks": checks}
