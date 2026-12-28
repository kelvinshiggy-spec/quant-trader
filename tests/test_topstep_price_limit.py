"""Price-limit check (Topstep's 2% rule) on simulated limit days, through the real runner, guard and compliance engine
with a fake TopstepX. Off by default: the bot must behave exactly as before until the owner switches it on."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from qt.topstep.compliance import load_json
from tests.test_topstep_runner import DAY, ET, UTC, FakeTopstep, sessions, setup

ON = {"price_limit": {"enabled": True, "no_entry_at": -0.045, "close_at": -0.0475}}
REF = 21000.0


def bars(path, half_day=None):
    """Flat quiet history closing at REF, then DAY following path(minute) as a fraction of REF."""
    rng, rows = np.random.default_rng(3), []
    for d in sessions():
        t0 = dt.datetime.combine(d, dt.time(9, 30), ET).astimezone(UTC)
        for m in range(390):
            px = REF * (1 + path(m)) if d == DAY else REF * (1 + 0.0004 * rng.standard_normal() * (m < 389))
            rows.append((t0 + dt.timedelta(minutes=m), px, px * 1.00005, px * 0.99995, px, 100.0))
    return pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"]).assign(t=lambda x: pd.to_datetime(x["t"], utc=True))


def run(tmp_path, path, to="15:59", start="09:31", hook=None, **bot):
    fb, r, st = setup(tmp_path, **{"max_stop_points": 1e9, "max_risk_per_trade_usd_by_kind": {"practice": 1e9}, **bot})
    fb.B = bars(path)
    log = []
    at = lambda s: dt.datetime.combine(DAY, dt.time.fromisoformat(s), ET).astimezone(UTC)  # noqa: E731
    fb.now = at(start) + dt.timedelta(seconds=8)
    while fb.now <= at(to) + dt.timedelta(seconds=30):
        if hook:
            hook(fb, r)
        r.step()
        log.append((fb.now.astimezone(ET).strftime("%H:%M"), fb.pos, fb._px() / REF - 1))
        fb.now += dt.timedelta(minutes=1)
    return fb, r, st, log


def fall(m):                                   # -1% open, sliding to -6% by 13:00, flat after
    return -0.01 - 0.05 * min(m, 210) / 210


def orders(fb):
    return [(x[1].split("-", 2)[-1], x[2]) for x in fb.sent if x[0] == "MKT"]


def events(tmp_path):
    return (tmp_path / "events.log").read_text()


def test_off_by_default_and_then_nothing_changes(tmp_path):
    assert load_json("topstep_bot.json")["price_limit"]["enabled"] is False
    fb, r, st, log = run(tmp_path, fall)
    assert min(x for _, p, x in log if p) < -0.055                     # today's bot holds the short inside the zone
    assert "price limit" not in events(tmp_path)


def test_open_trade_is_closed_before_the_zone_and_not_reopened(tmp_path):
    fb, r, st, log = run(tmp_path, fall, **ON)
    held = [x for _, p, x in log if p]
    assert held and min(held) > -0.05                                  # never held inside 2% of the -7% limit
    assert [s for _, s in orders(fb)] == ["SELL", "BUY"]               # one short, one close, no re-entry
    assert "near the CME price limit: closing the trade" in events(tmp_path)
    assert "too near the CME price limit" in events(tmp_path)          # later short signals refused, with the reason
    assert fb.pos == 0 and st.expected_position == 0 and not r.ctl().get("suspended")
    assert r.load()["trades"][-1]["why"] == "price limit"
    assert all(o["status"] != "accepted" for o in fb.orders.values())  # stop and target canceled, nothing left working


def test_gap_down_day_opens_nothing(tmp_path):
    fb, r, st, log = run(tmp_path, lambda m: -0.06 - 0.02 * min(m, 120) / 120, **ON)
    assert fb.sent == [] and not r.ctl().get("suspended")


def test_long_trade_is_closed_too(tmp_path):
    # a wide-stop long caught by a crash from +1.5% to -6% inside 25 minutes, between two checks
    path = lambda m: 0.015 * min(m, 25) / 25 if m < 32 else max(0.015 - 0.003 * (m - 32), -0.06)  # noqa: E731
    fb, r, st, log = run(tmp_path, path, to="10:28", **ON)
    assert orders(fb)[0][1] == "BUY" and orders(fb)[-1][1] == "SELL" and fb.pos == 0
    assert min(x for _, p, x in log if p) > -0.05


def test_big_up_day_is_untouched(tmp_path):
    up = lambda m: 0.01 + 0.06 * min(m, 210) / 210  # noqa: E731       # no upside limit in the strategy's hours
    a = run(tmp_path / "a", up)[0].sent
    b = run(tmp_path / "b", up, **ON)[0].sent
    assert a == b and a


def test_normal_day_is_identical(tmp_path):
    d = lambda m: -0.005 - 0.02 * min(m, 300) / 300  # noqa: E731
    a = run(tmp_path / "a", d)[0].sent
    b = run(tmp_path / "b", d, **ON)[0].sent
    assert a == b and a


def test_unknown_reference_refuses_new_trades(tmp_path):
    def no_ref(fb, r):
        r._limit_reference = lambda today: None
    fb, r, st, log = run(tmp_path, fall, to="11:00", hook=no_ref, **ON)
    assert fb.sent == [] and "yesterday's close is unknown" in events(tmp_path)


def test_restart_during_a_trade_keeps_the_check(tmp_path):
    fb, r, st, log = run(tmp_path, fall, to="11:00", **ON)
    assert fb.pos == -1
    from qt.topstep.compliance import ComplianceEngine
    from qt.topstep.runner import build
    r2 = build({"TOPSTEP_ORDERS": "true"}, fb, ComplianceEngine(bot=r.ad.e.bot, env={}), st, tmp_path, contracts=1)
    r2.clock = fb.clock
    while fb.now.astimezone(ET).time() < dt.time(13, 0):
        r2.step(); fb.now += dt.timedelta(minutes=1)
        assert not (fb.pos and fb._px() / REF - 1 < -0.05)
    assert fb.pos == 0


def test_refused_close_is_retried(tmp_path):
    state = {"n": 0}

    def hook(fb, r):
        if state["n"]:
            return
        real = fb.market

        def market(cid, side, qty, contract=None):
            if "-xpl" in cid and state["n"] < 3:
                state["n"] += 1
                fb.sent.append(("REFUSED", cid))
                fb.orders[cid] = {"cid": cid, "status": "rejected", "qty": qty, "filled_qty": 0, "avg_price": None}
                return fb.orders[cid]
            return real(cid, side, qty, contract)
        if fb.market.__name__ != "market" or not hasattr(fb, "_h"):
            fb._h, fb.market = True, market
    fb, r, st, log = run(tmp_path, fall, to="13:00", hook=hook, **ON)
    assert state["n"] == 3 and fb.pos == 0
    assert len({x[1] for x in fb.sent if "-xpl" in str(x[1])}) == 4      # a new order id each time


def test_reference_is_the_previous_session_close_across_weekend_and_short_day(tmp_path):
    fb, r, st = setup(tmp_path, **ON)
    asked = []

    def b(start, end, *a, **k):
        asked.append((start, end))
        return pd.DataFrame({"t": pd.to_datetime([end - dt.timedelta(minutes=1), end], utc=True), "c": [100.0, 999.0]})
    r.bars = b
    assert r._limit_reference(dt.date(2026, 12, 28)) == 100.0            # Monday after Christmas -> Dec 24, 1 PM ET
    assert asked[-1][1].astimezone(ET).strftime("%m-%d %H:%M") == "12-24 13:00"
    r._limit_reference(dt.date(2027, 1, 4))                              # Monday after New Year -> Thu Dec 31, 4 PM ET
    assert asked[-1][1].astimezone(ET).strftime("%m-%d %H:%M") == "12-31 16:00"


@pytest.mark.parametrize("mv,ok", [(-0.044, True), (-0.0451, False), (-0.08, False), (-0.15, False), (0.08, True)])
def test_entry_threshold(mv, ok):
    from tests.test_topstep_compliance import NOW, acct, engine, entry, mkt, state
    e = engine(**ON)
    e.limit_ref = (NOW.astimezone(ET).date().isoformat(), 21000.0 / (1 + mv))
    d = e.check(entry(), acct(), mkt(), state(), NOW)
    assert ok == (not any(x.startswith("price_limit") for x in d.reasons)), d.reasons


def test_selftest_line_passes_when_switched_on():
    """The Practice self-test gates every bot start, so its extra line must pass with the check on."""
    from qt.topstep.compliance import ComplianceEngine, Market
    from tests.test_topstep_compliance import acct, bot, entry, state
    noon, px = dt.datetime(2026, 12, 8, 17, 0, tzinfo=UTC), 28000.0
    e = ComplianceEngine(bot=bot(selftest_any_time=False, **ON), env={})
    e.limit_ref = ("2026-12-08", px / 0.95)
    d = e.check(entry(), acct(), Market(px, noon, connected=True, last_api_ok_at=noon), state(), noon)
    assert any(x.startswith("price_limit:") for x in d.reasons)
    any_time = ComplianceEngine(bot=bot(selftest_any_time=True, **ON), env={})      # Sunday-evening self-test entry
    d = any_time.check(entry(), acct(), Market(px, noon, connected=True, last_api_ok_at=noon), state(), noon)
    assert not any(x.startswith("price_limit") for x in d.reasons)
