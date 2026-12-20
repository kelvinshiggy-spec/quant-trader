"""Deliberate tests of every Topstep compliance / risk safeguard (offline, fake broker). The same safeguards are then
exercised against the real Practice account by qt.topstep.selftest."""
import datetime as dt
import json
from zoneinfo import ZoneInfo

import pytest

from qt.topstep.compliance import Account, ComplianceEngine, Market, Order, load_json
from qt.topstep.guard import GuardedBroker
from qt.topstep.state import AccountState

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 8, 10, 30, tzinfo=ET).astimezone(UTC)        # Tuesday, normal session


def bot(**kw):
    b = load_json("topstep_bot.json")
    b.update(allowed_kinds=["practice", "combine"], account_allowlist=["111", "222", "333"], required_platform=None)
    b.update(kw)
    return b


def engine(tmp_path=None, **kw):
    b = bot(**kw)
    if tmp_path is not None:
        b["authorization_file"] = str(tmp_path / "AUTH.json")
        b["selftest_report"] = str(tmp_path / "selftest.json")
    return ComplianceEngine(bot=b, env={})


def state(kind="practice", start=150000.0, peak=None, **kw):
    s = AccountState(account_id="111", kind=kind, start_balance=start, peak_eod=start if peak is None else peak,
                     expected_balance=start)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def acct(kind="practice", bal=150000.0, pos=0, id_="111"):
    return Account(id=id_, kind=kind, name=f"{kind.upper()}-X", balance=bal, balance_at=NOW, position=pos)


def mkt(last=21000.0, age=5):
    return Market(last=last, last_at=NOW - dt.timedelta(seconds=age), connected=True, last_api_ok_at=NOW)


def entry(cid="e1", side=1, qty=1, stop_off=150.0, **kw):
    return Order(account_id="111", cid=cid, side=side, qty=qty, stop_px=21000.0 - side * stop_off, ref_px=21000.0, **kw)


def ok(d):
    assert d.allow, d.reasons


def blocked(d, name):
    assert not d.allow
    assert any(r.startswith(name) for r in d.reasons), d.reasons


def test_clean_entry_allowed():
    ok(engine().check(entry(), acct(), mkt(), state(), NOW))


def test_kill_switch_blocks_entries_but_not_exits():
    s = state(kill_switch=True)
    blocked(engine().check(entry(), acct(), mkt(), s, NOW), "kill_switch")
    s.expected_position = 1
    ok(engine().check(Order("111", "x1", -1, 1, purpose="exit"), acct(pos=1), mkt(age=999), s, NOW))


def test_exit_that_would_add_risk_is_blocked():
    blocked(engine().check(Order("111", "x1", 1, 1, purpose="exit"), acct(pos=1), mkt(), state(), NOW), "reduce_only")
    blocked(engine().check(Order("111", "x2", -1, 3, purpose="exit"), acct(pos=1), mkt(), state(), NOW), "reduce_only")


def test_protective_stop_mandatory_and_correct_side():
    blocked(engine().check(Order("111", "e", 1, 1, stop_px=None), acct(), mkt(), state(), NOW), "protective_stop")
    blocked(engine().check(Order("111", "e", 1, 1, stop_px=21100.0), acct(), mkt(), state(), NOW), "protective_stop")
    blocked(engine().check(entry(stop_off=1300), acct(), mkt(), state(), NOW), "stop_distance")


def test_position_and_risk_limits():
    blocked(engine().check(entry(qty=4), acct(), mkt(), state(), NOW), "bot_position_limit")
    e = engine(max_contracts={"practice": 3, "combine": 60, "xfa": 1})
    blocked(e.check(Order("222", "e", 1, 51, stop_px=20990.0), acct("combine", 50000.0, id_="222"), mkt(),
                    state("combine", 50000.0), NOW), "firm_position_limit")
    blocked(engine().check(entry(qty=3, stop_off=400), acct(), mkt(), state(), NOW), "risk_per_trade")


def test_mll_room_and_unknown_mll():
    s = state("practice", 150000.0, peak=150000.0)
    blocked(engine().check(entry(qty=3, stop_off=250), acct(bal=145600.0), mkt(), s, NOW), "mll_room")
    # default policy: a stop beyond the MLL is allowed (Topstep's liquidation caps the loss) ...
    s.expected_balance = 145900.0
    ok(engine().check(entry(qty=1, stop_off=200), acct(bal=145900.0), mkt(), s, NOW))
    # ... the strict policy refuses it
    blocked(engine(mll_room_policy="strict").check(entry(qty=1, stop_off=200), acct(bal=145900.0), mkt(), s, NOW),
            "mll_room")
    s.peak_eod = None
    blocked(engine().check(entry(), acct(), mkt(), s, NOW), "mll_known")


def test_combine_trailing_mll_locks_at_start():
    e = engine()
    s = state("combine", 50000.0)
    s.record_eod(dt.date(2026, 12, 7), 51200.0)
    assert e.mll_level("combine", s) == 49200.0
    s.record_eod(dt.date(2026, 12, 8), 50500.0)
    assert e.mll_level("combine", s) == 49200.0           # never moves down
    s.record_eod(dt.date(2026, 12, 9), 52600.0)
    assert e.mll_level("combine", s) == 50000.0           # locked at the start balance


def test_xfa_mll_zero_after_payout():
    e = engine()
    s = state("xfa", 0.0)
    s.record_eod(dt.date(2026, 12, 7), 900.0)
    assert e.mll_level("xfa", s) == -1100.0
    s.payouts = 1
    assert e.mll_level("xfa", s) == 0.0


def test_stale_data_connection_and_account():
    blocked(engine().check(entry(), acct(), mkt(age=200), state(), NOW), "market_data_fresh")
    m = mkt(); m.connected = False
    blocked(engine().check(entry(), acct(), m, state(), NOW), "connected")
    m = mkt(); m.last_api_ok_at = NOW - dt.timedelta(seconds=120)
    blocked(engine().check(entry(), acct(), m, state(), NOW), "api_fresh")
    a = acct(); a.balance_at = NOW - dt.timedelta(minutes=5)
    blocked(engine().check(entry(), a, mkt(), state(), NOW), "account_fresh")


def test_duplicate_and_working_orders():
    s = state(used_cids=["e1"])
    blocked(engine().check(entry("e1"), acct(), mkt(), s, NOW), "duplicate_cid")
    blocked(engine().check(entry("e2"), acct(), mkt(), state(pending_entry="e0"), NOW), "no_working_entry")


def test_reconciliation():
    blocked(engine().check(entry(), acct(pos=1), mkt(), state(), NOW), "position_reconciled")
    blocked(engine().check(entry(), acct(bal=149000.0), mkt(), state(), NOW), "balance_reconciled")


def test_sessions_holidays_and_news():
    e = engine()
    blocked(e.check(entry(), acct(), mkt(), state(), dt.datetime(2026, 12, 8, 9, 45, tzinfo=ET)), "session_window")
    blocked(e.check(entry(), acct(), mkt(), state(), dt.datetime(2026, 12, 12, 11, 0, tzinfo=ET)), "session_window")
    blocked(e.check(entry(), acct(), mkt(), state(), dt.datetime(2026, 12, 24, 11, 0, tzinfo=ET)), "session_window")
    fomc = dt.datetime(2026, 12, 9, 13, 58, tzinfo=ET)       # 12:58 CT, FOMC statement window
    s = state()
    d = e.check(entry(), acct(), Market(21000.0, fomc, connected=True, last_api_ok_at=fomc),
                s, fomc)
    blocked(d, "tier1_news")
    late = dt.datetime(2028, 1, 4, 10, 30, tzinfo=ET)
    d = e.check(entry(), acct(), Market(21000.0, late, connected=True, last_api_ok_at=late), s, late)
    blocked(d, "news_calendar_covers_today")


def test_rules_must_be_fresh():
    r = load_json("topstep_rules.json"); r["verified_on"] = "2026-10-01"
    e = ComplianceEngine(rules=r, bot=bot(), env={})
    blocked(e.check(entry(), acct(), mkt(), state(), NOW), "rules_fresh")


def test_cloud_and_platform_refused():
    e = ComplianceEngine(bot=bot(), env={"QT_DEPLOYMENT": "cloud"})
    blocked(e.check(entry(), acct(), mkt(), state(), NOW), "own_device")
    e = ComplianceEngine(bot=bot(), env={"CLAUDE_CODE_REMOTE": "1"})
    blocked(e.check(entry(), acct(), mkt(), state(), NOW), "own_device")
    e = ComplianceEngine(bot=bot(required_platform="Plan9"), env={})
    blocked(e.check(entry(), acct(), mkt(), state(), NOW), "own_device")


def test_unauthorized_accounts(tmp_path):
    e = engine(tmp_path)
    blocked(e.check(entry(), acct("live"), mkt(), state(), NOW), "account_authorized")
    blocked(e.check(Order("999", "e", 1, 1, stop_px=20900.0), acct(id_="999"), mkt(), state(), NOW), "account_authorized")
    c = acct("combine", 50000.0, id_="222")
    sc = state("combine", 50000.0)
    o = Order("222", "e", 1, 1, stop_px=20900.0, ref_px=21000.0)
    blocked(e.check(o, c, mkt(), sc, NOW), "account_authorized")        # no owner authorization yet
    (tmp_path / "AUTH.json").write_text(json.dumps({"account_id": "222", "kind": "combine", "by": "Kelvin",
                                                    "date": "2026-12-08",
                                                    "statement": "I authorize the bot to trade this account"}))
    blocked(e.check(o, c, mkt(), sc, NOW), "account_authorized")        # still needs a passed Practice self-test
    (tmp_path / "selftest.json").write_text(json.dumps({"date": "2026-12-07", "all_critical_passed": True}))
    ok(e.check(o, c, mkt(), sc, NOW))
    (tmp_path / "selftest.json").write_text(json.dumps({"date": "2026-11-20", "all_critical_passed": True}))
    blocked(e.check(o, c, mkt(), sc, NOW), "account_authorized")        # self-test too old


def test_daily_limits_streaks_consistency():
    e = engine()
    blocked(e.check(entry(), acct(), mkt(), state(day_pnl=-1000.0), NOW), "daily_loss_cap")
    blocked(e.check(entry(), acct(), mkt(), state(day_pnl=1400.0), NOW), "daily_profit_stop")
    blocked(e.check(entry(), acct(), mkt(), state(consec_losses=3), NOW), "loss_streak_breaker")
    sc = state("combine", 50000.0, best_day=0.0, day_pnl=1360.0, expected_balance=51360.0)
    blocked(e.check(Order("111", "e", 1, 1, stop_px=20900.0), acct("combine", 51360.0), mkt(), sc, NOW),
            "consistency_guard")
    sc = state("combine", 50000.0, best_day=1200.0, trading_days=3, expected_balance=53100.0)
    blocked(e.check(Order("111", "e", 1, 1, stop_px=20900.0), acct("combine", 53100.0), mkt(), sc, NOW),
            "target_reached")


def test_firm_dll_bounds_worst_case():
    e = engine()
    sc = state("combine", 50000.0, day_pnl=-980.0, expected_balance=49020.0)
    blocked(e.check(Order("111", "e", 1, 1, stop_px=20900.0), acct("combine", 49020.0), mkt(), sc, NOW), "firm_dll_room")


def test_hedging_and_aggregate_risk():
    e = engine()
    other = (acct(pos=-1, id_="333"), state(open_risk_usd=500.0))
    blocked(e.check(entry(), acct(), mkt(), state(), NOW, [other]), "no_hedge_vs_333")
    big = (acct(pos=1, id_="333"), state(open_risk_usd=5900.0))
    blocked(e.check(entry(), acct(), mkt(), state(), NOW, [big]), "aggregate_risk")


def test_slippage_and_pacing_and_bbo():
    e = engine()
    blocked(e.check(Order("111", "e", 1, 1, stop_px=20900.0, ref_px=20900.0), acct(), mkt(), state(), NOW), "slippage_guard")
    s = state(last_order_at=(NOW - dt.timedelta(seconds=20)).isoformat())
    blocked(e.check(entry(), acct(), mkt(), s, NOW), "pacing")
    blocked(e.check(entry(kind="LMT", limit_px=21050.0), acct(), mkt(), state(), NOW), "inside_bbo")
    blocked(e.check(entry(), acct(), mkt(), state(entries_today=6), NOW), "entries_per_day")


def test_state_persists_across_restart(tmp_path):
    s = state("combine", 50000.0)
    s.on_entry_sent("c1", NOW, 400.0)
    s.on_entry_filled(2)
    s.save(tmp_path)
    s2 = AccountState.load("111", tmp_path)
    assert s2.used_cids == ["c1"] and s2.expected_position == 2 and s2.peak_eod == 50000.0
    s2.on_close(-300.0)
    s2.roll(dt.date(2026, 12, 9)); s2.roll(dt.date(2026, 12, 10))
    assert s2.consec_loss_days >= 0 and s2.day_pnl == 0.0 and s2.trading_days == 1


class FakeBroker:
    def __init__(self):
        self.sent, self.pos, self.bal = [], 0, 150000.0
        self.multiplier = 2.0

    def clock(self):
        return NOW

    def position(self):
        return self.pos

    def snapshot(self):
        return acct(bal=self.bal, pos=self.pos), mkt()

    def market(self, cid, side, qty):
        self.sent.append(("MKT", cid, side, qty))
        return {"cid": cid, "status": "filled", "filled_qty": qty, "side": side.lower(), "avg_price": 21000.0}

    def protect(self, cid, pos_side, qty, stop, tgt, flat_at=None):
        self.sent.append(("PROTECT", cid, stop, tgt))
        return {}

    def flatten_all(self):
        self.sent.append(("FLATTEN",))
        return {"canceled": 0, "closed": []}


def test_guard_never_sends_blocked_orders(tmp_path):
    fb = FakeBroker()
    g = GuardedBroker(fb, engine(), state(), root=tmp_path)
    r = g.market("e1", "BUY", 1)                     # no registered stop -> refused, nothing sent
    assert r["status"] == "rejected" and fb.sent == []
    g.intent["e2"] = {"stop_px": 20850.0, "ref_px": 21000.0}
    g.st.kill_switch = True
    assert g.market("e2", "BUY", 1)["status"] == "rejected" and fb.sent == []
    g.st.kill_switch = False
    assert g.market("e2", "BUY", 1)["status"] == "filled" and len(fb.sent) == 1
    g.on_order("e2", {"status": "filled", "side": "buy", "filled_qty": 1})
    assert g.st.expected_position == 1
    assert g.market("e2", "BUY", 1)["status"] == "rejected"     # duplicate + already long
    fb.pos = 1
    assert g.market("x1", "SELL", 1)["status"] == "filled"     # exit always passes
    g.flatten()
    assert fb.sent[-1] == ("FLATTEN",)
    assert AccountState.load("111", tmp_path).used_cids == ["e2"]


def test_xfa_in_loss_still_allows_first_scaling_tier():
    e = engine()
    s = state("xfa", 50000.0, peak=50000.0)
    s.account_id = "111"
    b = bot(allowed_kinds=["practice", "xfa"])
    assert ComplianceEngine(bot=b, env={}).max_micros("xfa", -300.0) == 20
