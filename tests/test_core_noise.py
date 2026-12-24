"""Broker-independent core: noise-area strategy, account rules/sizing, and the NOISE paper sleeve."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from qt.core import noise_area as na
from qt.core.risk import Guard, load_accounts, load_instruments, size
from qt.core.execution import adapter_for, PLATFORMS
from qt.daytrade.live import Cfg, DayTrader
from qt.db import DB
from tests.test_daytrade_live import FakeBroker, at, DAY


def test_decide_rules():
    assert na.decide(0, 101, 100.5, 99.5, 100) == (False, 1)        # above UB -> long
    assert na.decide(0, 99, 100.5, 99.5, 100) == (False, -1)        # below LB -> short
    assert na.decide(0, 100, 100.5, 99.5, 100) == (False, 0)
    assert na.decide(1, 100.8, 100.5, 99.5, 101) == (True, 1)       # below VWAP but still above UB: exit then re-enter
    assert na.decide(1, 100.2, 100.5, 99.5, 100) == (True, 0)       # back inside the noise area
    assert na.decide(-1, 99.2, 100.5, 99.5, 99.4) == (False, -1)    # still below min(LB, VWAP)


def test_session_legs_no_lookahead():
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 0.05, 390)); o = np.r_[c[0], c[:-1]]; v = np.ones(390)
    sig = np.full(390, 0.001)
    L = na.session_legs(c, o, v, c, sig, 100.0)
    c2 = c.copy(); c2[200:] += 5                                  # change the future only
    L2 = na.session_legs(c2, np.r_[c2[0], c2[:-1]], v, c2, sig, 100.0)
    assert [x for x in L if x[3] <= 179] == [x for x in L2 if x[3] <= 179]


def test_accounts_and_sizing():
    A = load_accounts()
    assert {"topstep_50k", "alpaca_paper_mirror", "personal_template"} <= set(A)
    t = A["topstep_50k"]
    assert size(50.0, t) == 8                 # 20% x $2,000 / $50
    assert size(1.0, t) == t.max_contracts
    assert size(float("nan"), t) == 0
    assert load_instruments()["QQQ"]["verified"] is True
    assert PLATFORMS["projectx"]["status"] == "NOT IMPLEMENTED"
    with pytest.raises(NotImplementedError):
        adapter_for("tradovate").market("x", "MNQ", "buy", 1)


def test_guard_trailing_and_consistency():
    t = load_accounts()["topstep_50k"]
    g = Guard(t)
    g.end_day(1500); assert g.floor == -500 and g.status == "active"
    g.end_day(1500); assert g.status == "passed"                   # 3,000 >= target, best 1,500 <= 50% x 3,000
    g2 = Guard(t); g2.end_day(2500); g2.end_day(600)
    assert g2.status == "active"                                   # best day 2,500 > 50% of 3,100
    g3 = Guard(t); g3.end_day(-2000); assert g3.status == "failed"
    assert not Guard(t).can_trade(-1000)                           # daily loss limit


class AutoFill(FakeBroker):
    def submit_order(self, spec):
        o = super().submit_order(spec)
        if spec.type == "market" and spec.time_in_force == "day":
            self.fill(spec.client_order_id, 101.0)
        return o


def make(tmp_path, today_path):
    hist_days = pd.bdate_range(end=DAY - dt.timedelta(days=1), periods=40)
    rng = np.random.default_rng(0)

    def bars(symbols, tf, start, end, feed="sip", adjustment="split"):
        if feed == "iex":                                         # today's bars up to `end`
            e = pd.Timestamp(end)
            return pd.DataFrame([r for r in today_path if r["t"] < e])
        rows = []
        for d in hist_days:
            base = pd.Timestamp(dt.datetime.combine(d.date(), dt.time(9, 30)), tz="America/New_York").tz_convert("UTC")
            px = 100 + np.cumsum(rng.normal(0, 0.03, 390))
            for k in range(390):
                rows.append({"symbol": "QQQ", "t": base + pd.Timedelta(minutes=k), "o": px[k], "h": px[k] + .02,
                             "l": px[k] - .02, "c": px[k], "v": 1000.0})
        return pd.DataFrame(rows)
    clock = {"now": at(9, 0)}
    b = AutoFill()
    cfg = Cfg(orders=True, bg5=False, ibs=False, mnq_collect=False)
    t = DayTrader(cfg, b, DB(tmp_path / "t.db"), bars=bars, assets=lambda: [], clock=lambda: clock["now"])
    return t, b, clock


def path_up():
    rows = []
    for k in range(390):
        px = 100.0 + 0.01 * k                                     # steady trend up -> above UB, above VWAP
        rows.append({"symbol": "QQQ", "t": pd.Timestamp(at(9, 30)) + pd.Timedelta(minutes=k), "o": px, "h": px + .01,
                     "l": px - .01, "c": px, "v": 1000.0})
    return rows


def test_noise_sleeve_day(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    t, b, clock = make(tmp_path, path_up())
    t.step()
    N = t.load()["noise"]
    assert N["qty"] > 0 and len(N["sigma"]) == 390
    clock["now"] = at(10, 0, 6); t.step()
    st = t.load()
    o = b.orders[f"noise-{DAY}-QQQ-29"]
    assert o["side"] == "buy" and o["qty"] == N["qty"]
    assert st["pos"]["QQQ"]["status"] == "open" and st["pos"]["QQQ"]["sleeve"] == "noise"
    clock["now"] = at(10, 30, 6); t.step()                        # still trending: hold, no new order
    assert f"noise-{DAY}-QQQ-59" not in b.orders and f"noisex-{DAY}-QQQ-59" not in b.orders
    clock["now"] = at(15, 57); t.step()                           # plain market exit 3 minutes before the close
    x = b.orders[f"noisex-{DAY}-QQQ-c"]
    assert x["tif"] == "day" and x["type"] == "market" and x["side"] == "sell"
    b.fill(f"noisex-{DAY}-QQQ-c", 102.0)
    clock["now"] = at(16, 6); t.step()
    st = t.load()
    assert st["pos"] == {} and st["trades"][-1]["pnl"] == pytest.approx(N["qty"] * 1.0)
    G = t.db.kv_get("noise_guard")
    tr = st["trades"][-1]                                          # challenge sim runs on MNQ-equivalent P&L
    assert tr["mnq_pnl"] == pytest.approx(1.0 * 82 * tr["mnq_contracts"] - 1.24 * tr["mnq_contracts"])
    assert G["days"] == 1 and G["bal"] == pytest.approx(tr["mnq_pnl"])


def test_champion_brackets_and_vwap_confirm():
    s, t = na.brackets(1, 100.0, 0.01)
    assert s == pytest.approx(98.0) and t == pytest.approx(103.0)
    s, t = na.brackets(-1, 100.0, 0.01)
    assert s == pytest.approx(102.0) and t == pytest.approx(97.0)
    assert na.decide(0, 101, 100.5, 99.5, 101.5, vwap_confirm=True) == (False, 0)   # above UB but below VWAP
    assert na.decide(0, 101, 100.5, 99.5, 100.0, vwap_confirm=True) == (False, 1)


def test_noise_target_exit(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    t, b, clock = make(tmp_path, path_up())
    t.step(); clock["now"] = at(10, 0, 6); t.step()
    p = t.load()["pos"]["QQQ"]
    assert p["stop_cid"] and p["tgt_px"] > p["entry_px"] > p["stop_px"]
    b.latest_quotes = lambda syms: {s: {"bid": p["tgt_px"] + 0.01, "ask": p["tgt_px"] + 0.02} for s in syms}
    clock["now"] = at(10, 5); t.step()
    assert b.orders[f"noises-{DAY}-QQQ-29"]["status"] == "canceled"
    assert f"noisex-{DAY}-QQQ-tgt" in b.orders
