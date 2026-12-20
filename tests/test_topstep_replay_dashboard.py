import datetime as dt

import pandas as pd

from qt.topstep import replay
from qt.topstep.dashboard import virtual_combine
from qt.topstep.compliance import load_json


def _T(rows):
    return pd.DataFrame([dict(date=d, entry_m=30, exit_m=60, usd=u, mae_usd=m) for d, u, m in rows])


def test_replay_fails_on_intraday_mll_and_ignores_later_profits():
    d = [dt.date(2026, 1, 5) + dt.timedelta(days=i) for i in range(4)]
    T = _T([(d[0], -100, -700), (d[1], 5000, 0)])
    r = replay.run_eval(T, d, 0, 3)
    assert r["status"] == "FAILED" and r["net_profit"] == -2000 and r["trading_days"] == 1


def test_replay_passes_with_consistency_and_min_days():
    d = [dt.date(2026, 1, 5) + dt.timedelta(days=i) for i in range(5)]
    T = _T([(d[0], 1000, 0), (d[1], 1000, 0), (d[2], 1100, 0)])
    r = replay.run_eval(T, d, 0, 1)
    assert r["status"] == "PASSED" and r["trading_days"] == 3
    T2 = _T([(d[0], 3000, 0), (d[1], 10, 0)])          # one big day: target rises to 3000/0.55
    assert replay.run_eval(T2, d, 0, 1)["status"] == "incomplete"


def test_dll_stops_day_without_failing():
    d = [dt.date(2026, 1, 5) + dt.timedelta(days=i) for i in range(3)]
    T = _T([(d[0], -300, -400), (d[1], 100, 0)])
    r = replay.run_eval(T, d, 0, 3)
    assert r["status"] == "incomplete" and r["net_profit"] == -1000 + 300


def test_virtual_combine_taper():
    plan = load_json("topstep_rules.json")["plans"]["50K"]
    bot = load_json("topstep_bot.json")
    bot["contracts"] = dict(bot["contracts"], combine=3)          # taper logic at the original 3-MNQ plan
    T = [dict(day=f"2026-12-{7 + i:02d}", qty="1", pnl_usd=str(p), dry_run="False", exit_time="x")
         for i, p in enumerate([400, 400, 100, -100])]
    v = virtual_combine(T, plan, bot)
    assert v["profit"] == 1200 + 1200 + 100 - 100 and v["status"] == "in progress"
