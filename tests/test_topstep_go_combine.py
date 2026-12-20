"""Owner's one-step Combine switch-on (python -m qt.topstep go-combine) and the bot's sizing on the Combine:
3 MNQ by default, 1 MNQ near the target, nothing past the daily profit stop; every order still through the guard."""
import datetime as dt
import json

import pytest

from qt.topstep import __main__ as M
from qt.topstep.compliance import Account, ComplianceEngine, load_json
from qt.topstep.runner import build
from qt.topstep.state import AccountState
from tests.test_topstep_runner import DAY, ET, UTC, FakeTopstep

ACCTS = [{"id": 30532196, "name": "PRAC-V2-767400-71248185", "balance": 149944.06, "canTrade": True},
         {"id": 4242, "name": "50KTC-V2-767400-12345678", "balance": 50000.0, "canTrade": True}]


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "ROOT", tmp_path)
    (tmp_path / "bot_local.json").write_text(json.dumps({"active_account": "30532196", "active_kind": "practice",
                                                         "allowed_kinds": ["practice"], "account_allowlist": ["30532196"]}))
    (tmp_path / "selftest_report.json").write_text(json.dumps({"all_critical_passed": True, "date": dt.date.today().isoformat()}))
    from qt.topstep import broker as B
    monkeypatch.setattr(B.TopstepBroker, "_post", lambda self, path, body, auth=True: {"accounts": ACCTS})
    return tmp_path


def test_go_combine_finds_and_authorizes_the_combine(root, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "YES")
    assert M.go_combine() == 0
    loc = json.loads((root / "bot_local.json").read_text())
    assert loc["active_account"] == "4242" and loc["kinds"]["4242"] == "combine" and "combine" in loc["allowed_kinds"]
    a = json.loads((root / "AUTHORIZATION_4242.json").read_text())
    assert a["statement"] == "I authorize the bot to trade this account" and a["kind"] == "combine" and a["by"]
    st = AccountState.load("4242", root)
    assert st.start_balance == 50000.0 and st.peak_eod == 50000.0
    assert M.practice_id() == "30532196"            # the self-test still runs on Practice


def test_go_combine_needs_a_typed_yes(root, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "yes please")
    with pytest.raises(SystemExit) as e:
        M.go_combine()
    assert e.value.code == 2 and not (root / "AUTHORIZATION_4242.json").exists()


def test_go_combine_refused_without_a_passed_selftest(root, monkeypatch):
    (root / "selftest_report.json").write_text(json.dumps({"all_critical_passed": False, "date": "2026-12-13"}))
    monkeypatch.setattr("builtins.input", lambda *_: "YES")
    with pytest.raises(SystemExit) as e:
        M.go_combine()
    assert e.value.code == 2


class FakeCombine(FakeTopstep):
    account, account_id = "50KTC-V2-767400-12345678", 4242

    def __init__(self):
        super().__init__()
        self.bal = 50000.0
        self.can_trade = True

    def snapshot(self):
        A, Mk = super().snapshot()
        A.id, A.kind, A.name, A.can_trade = "4242", "combine", self.account, self.can_trade
        return A, Mk


def combine_runner(tmp_path, bal=50000.0, day_pnl=0.0, contracts=None, **bot):
    (tmp_path / "AUTHORIZATION.json").write_text(json.dumps({"account_id": "4242", "kind": "combine", "by": "owner",
                                                             "date": DAY.isoformat(),
                                                             "statement": "I authorize the bot to trade this account"}))
    (tmp_path / "selftest_report.json").write_text(json.dumps({"all_critical_passed": True, "date": DAY.isoformat()}))
    b = load_json("topstep_bot.json")
    b.update(allowed_kinds=["practice", "combine"], account_allowlist=["4242"], required_platform=None,
             authorization_file=str(tmp_path / "AUTHORIZATION.json"), selftest_report=str(tmp_path / "selftest_report.json"),
             **bot)
    e = ComplianceEngine(bot=b, env={})
    e.rules["verified_on"] = DAY.isoformat()
    st = AccountState(account_id="4242", kind="combine", start_balance=50000.0, peak_eod=50000.0, expected_balance=bal)
    st.day, st.day_pnl = str(DAY), day_pnl
    fb = FakeCombine()
    fb.bal = bal
    r = build({"TOPSTEP_ORDERS": "true"}, fb, e, st, tmp_path, contracts=int(contracts or b["contracts"]["combine"]))
    r.clock = fb.clock
    return fb, r, st


def test_combine_trades_1_mnq_with_a_broker_stop(tmp_path):
    fb, r, st = combine_runner(tmp_path)                  # owner 2026-12-14: Combine at 1 MNQ
    r.step()
    assert [x[0] for x in fb.sent][:2] == ["MKT", "PROTECT"], (fb.sent, st.log[-5:])
    assert fb.sent[0][3] == 1


def test_combine_can_still_trade_3_mnq_when_configured(tmp_path):
    fb, r, st = combine_runner(tmp_path, contracts=3, risk_allowance={})
    r.step()
    assert fb.sent and fb.sent[0][3] == 3, (fb.sent, st.log[-5:])


def test_combine_drops_to_1_mnq_near_the_target(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=52300.0, contracts=3)
    r.step()
    assert fb.sent and fb.sent[0][0] == "MKT" and fb.sent[0][3] == 1, (fb.sent, st.log[-5:])


def test_combine_stops_for_the_day_after_the_profit_lock(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=51400.0, day_pnl=1400.0)
    r.step()
    assert fb.sent == [], fb.sent
    assert any("BLOCK entry" in x for _, x in st.log)


def test_combine_stops_at_the_daily_loss_cap(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=49040.0, day_pnl=-960.0)
    r.step()
    assert fb.sent == [] and any("daily_loss_cap" in x for _, x in st.log)


def test_combine_keeps_away_from_the_maximum_loss_limit(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48100.0, pause_below_balance_usd={})              # MLL $48,000: inside the $150 buffer
    r.step()
    assert fb.sent == [] and any("mll_room" in x for _, x in st.log)


def test_combine_trade_risk_always_fits_the_room_left(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48300.0, risk_allowance={}, pause_below_balance_usd={})   # $300 above the MLL
    r.step()
    if fb.sent:
        _, cid, side, qty = fb.sent[0]
        stop = fb.sent[1][2]
        risk = abs(fb.orders[cid]["avg_price"] - stop) * 2.0 * qty
        assert risk * 1.25 <= 300 - 150 + 1e-6 or risk <= 300, (risk, fb.sent)


# ---------------------------------------------------------------- 2026-12-14 owner-approved fixes
ON = {"combine": {"daily_room": True, "mll_cushion": True}}


def test_shipped_config_is_1_mnq_skip_off():
    b = load_json("topstep_bot.json")
    assert b["contracts"]["combine"] == 1
    assert b["risk_allowance"]["combine"] == {"daily_room": False, "mll_cushion": False}   # owner choice Dec 14
    assert load_json("topstep_rules.json")["verified_on"] >= "2026-12-15"

def _worst(fb, qty):
    cid = fb.sent[0][1]
    stop = fb.sent[1][2]
    return qty * ((abs(fb.orders[cid]["avg_price"] - stop) + 2.0) * 2.0 + 1.5)


def test_allowance_sizes_down_to_what_fits(tmp_path):
    # $50 of daily room left (day -$900: firm DLL 1,000 - 900 - 50 buffer; own cap 950 - 900): 3 MNQ planned (the test
    # bars give a ~$24 worst loss per contract), only the size whose full worst loss fits goes out
    fb, r, st = combine_runner(tmp_path, bal=49100.0, day_pnl=-900.0, contracts=3, risk_allowance=ON)
    r.step()
    assert fb.sent, st.log[-6:]
    q = fb.sent[0][3]
    assert 1 <= q < 3 and _worst(fb, q) <= 50 + 1e-6 < _worst(fb, q + 1), (q, _worst(fb, q))


def test_allowance_skips_a_trade_bigger_than_the_cushion(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48160.0, risk_allowance=ON, pause_below_balance_usd={})   # cushion 160 - 150 = $10 < 1 MNQ
    r.step()
    assert fb.sent == [], fb.sent
    assert any("risk_allowance" in x for _, x in st.log), st.log[-5:]
    assert not (r.db.kv_get("topstep_ctl") or {}).get("suspended")


def test_allowance_switched_off_trades_the_signal(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48160.0, risk_allowance={}, pause_below_balance_usd={})
    r.step()
    assert fb.sent and fb.sent[0][3] == 1, (fb.sent, st.log[-5:])


def _open_trade(tmp_path, bal=49381.28, **kw):
    fb, r, st = combine_runner(tmp_path, bal=bal, risk_allowance={}, **kw)
    r.step()
    assert fb.sent[:2] and fb.sent[0][0] == "MKT", st.log[-5:]
    return fb, r, st, fb.sent[0][1]


def test_daily_limit_liquidation_is_booked_from_the_balance(tmp_path):
    fb, r, st, cid = _open_trade(tmp_path)
    side = 1 if fb.sent[0][2].lower() == "buy" else -1
    entry = fb.orders[cid]["avg_price"]
    # Topstep's DLL flattens the account, cancels our stop, locks the account for the day
    fb.orders[cid + "-s"]["status"] = "canceled"
    fb.pos, fb.bal, fb.can_trade = 0, 49381.28 - 391.40, False
    fb.now += dt.timedelta(minutes=1)
    r.step()
    rec = r.load()["trades"][-1]
    assert abs(rec["pnl_usd"] - (-391.40)) < 0.02, rec
    assert rec["exit_px"] is not None and side * (rec["exit_px"] - entry) < 0 and not rec["price_unknown"]
    assert "daily loss limit" in rec["why"]
    assert abs(st.day_pnl - (-391.40)) < 0.02 and st.expected_position == 0
    assert not (r.db.kv_get("topstep_ctl") or {}).get("suspended"), "a DLL lock is not a reason to suspend"
    assert "daily loss limit" in (r.load()["day"].get("skip") or "")


def test_mll_liquidation_suspends(tmp_path):
    fb, r, st, cid = _open_trade(tmp_path, bal=48600.0)
    fb.orders[cid + "-s"]["status"] = "canceled"
    fb.pos, fb.bal, fb.can_trade = 0, 48000.0, False
    fb.now += dt.timedelta(minutes=1)
    r.step()
    assert "maximum loss" in r.load()["trades"][-1]["why"]
    assert (r.db.kv_get("topstep_ctl") or {}).get("suspended")


def test_stop_canceled_with_position_still_open_closes_and_suspends(tmp_path):
    fb, r, st, cid = _open_trade(tmp_path)
    fb.orders[cid + "-s"]["status"] = "canceled"            # position still held at the broker
    fb.now += dt.timedelta(minutes=1)
    r.step()
    assert fb.pos == 0 and (r.db.kv_get("topstep_ctl") or {}).get("suspended")


def test_booked_pnl_follows_topstep_balance(tmp_path):
    fb, r, st, cid = _open_trade(tmp_path)
    fb.orders[cid + "-s"].update(status="filled", avg_price=fb.orders[cid]["avg_price"] - 50.0, filled_qty=1)
    fb.pos = 0
    fb.bal = 49381.28 - 160.0                                # Topstep says -$160 (bot will compute about -$101)
    fb.now += dt.timedelta(minutes=1)
    r.step()
    rec = r.load()["trades"][-1]
    assert rec["pnl_usd"] == min(rec["pnl_bot_usd"], -160.0) and abs(st.day_pnl - rec["pnl_usd"]) < 0.01, rec


def test_day_pnl_resyncs_from_topstep_when_flat(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48990.68 - 300.0, risk_allowance={})
    st.eod = [("2026-12-07", 48990.68)]                       # previous weekday's close (DAY is Tue 2026-12-08)
    st.expected_balance, st.day_pnl = 48990.68 - 300.0, 0.0  # books say flat day, Topstep says -$300
    fb.now = fb.now.replace(minute=0, second=30)              # before the first check
    r.step()
    assert abs(st.day_pnl - (-300.0)) < 0.01, st.log[-5:]


def test_set_size_and_set_skip_write_bot_local(root):
    M.set_size(1)
    M.set_skip("off")
    b = M.bot_config()
    assert b["contracts"]["combine"] == 1 and b["contracts"]["practice"] == 1
    assert b["risk_allowance"]["combine"] == {"daily_room": False, "mll_cushion": False}
    M.set_skip("on")
    assert M.bot_config()["risk_allowance"]["combine"]["mll_cushion"] is True
    with pytest.raises(SystemExit):
        M.set_size(9)


def test_set_size_rerun_when_size_already_saved(root):
    # Dec 15 06:04 PT: re-running the update crashed with "dict() got multiple
    # values for keyword argument 'combine'" once bot_local had a combine size.
    M.set_size(1)
    M.set_size(1)
    M.set_size(2)
    assert M.bot_config()["contracts"]["combine"] == 2


def test_alerts_log_and_mac_notification(tmp_path):
    from qt.topstep.alerts import make_notify
    calls = []
    n = make_notify(tmp_path, run=lambda a, **k: calls.append(a), system=lambda: "Darwin")
    n("risk_alert", 'Topstep daily loss limit "hit"')
    n("trade_close", "closed")
    assert "risk_alert" in (tmp_path / "alerts.log").read_text()
    assert 'sound name "Basso"' in calls[0][2] and "sound" not in calls[1][2] and '\\"hit\\"' in calls[0][2]
    make_notify(tmp_path, run=lambda a, **k: calls.append(a), system=lambda: "Linux")("risk_alert", "x")
    assert len(calls) == 2


def test_repair_day_fills_the_dec14_liquidation_from_balances(root):
    from qt.topstep.runner import FileDB
    st = AccountState(account_id="30532196", kind="combine", start_balance=50000.0, peak_eod=50000.0)
    st.eod = [("2026-12-14", 48990.68)]
    st.save(root)
    t1 = dict(day="2026-12-14", side="long", qty=3, entry_time="2026-12-14T10:30:05-05:00", entry_px=26911.75,
              exit_px=26809.25, why="signal exit 60", points=-102.5, fees=3.72, pnl_usd=-618.72, price_unknown=False)
    t2 = dict(day="2026-12-14", side="short", qty=3, entry_time="2026-12-14T12:30:05-05:00", entry_px=26358.75,
              exit_px=None, why="stop lost", points=0.0, fees=3.72, pnl_usd=-3.72, price_unknown=True)
    db = FileDB(root)
    db.kv_set("topstep_noise_trades", [t1, dict(t2)])
    db.kv_set("topstep_noise_state", {"trades": [t1, dict(t2)], "pos": None})
    (root / "topstep").mkdir()
    import pandas as pd
    pd.DataFrame([t1, t2]).to_csv(root / "topstep" / "trades.csv", index=False)
    assert M.repair_day("2026-12-14") == 1
    fixed = db.kv_get("topstep_noise_trades")[1]
    assert fixed["pnl_usd"] == -390.60 and not fixed["price_unknown"]
    assert abs(fixed["exit_px"] - (26358.75 + (390.60 - 3.72) / 6)) < 0.01        # short lost: exit above entry
    assert sum(t["pnl_usd"] for t in db.kv_get("topstep_noise_trades")) == -1009.32
    assert db.kv_get("topstep_noise_state")["trades"][1]["pnl_usd"] == -390.60
    assert pd.read_csv(root / "topstep" / "trades.csv")["pnl_usd"].sum().round(2) == -1009.32
    assert M.repair_day("2026-12-14") == 0                                         # second run: nothing to do


def test_daily_report_and_decision_log_after_the_close(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=49381.28, risk_allowance={})
    r.step()                                                  # 10:01 check -> entry
    fb.now = dt.datetime.combine(DAY, dt.time(16, 1), ET).astimezone(UTC)
    r.step(); r.step()                                        # end-of-day close + report
    rep = (tmp_path / "reports" / f"daily_{DAY}.md").read_text()
    assert "daily report" in rep and "Trades: 1" in rep and "cushion" in rep and "still needed" in rep
    dec = (tmp_path / "decisions.csv").read_text().splitlines()
    assert dec[0].startswith("date,check_min") and any("ENTERED" in x for x in dec[1:])


def test_balance_checkpoint_pauses_before_the_next_trade_and_resume_acknowledges(tmp_path, monkeypatch):
    fb, r, st = combine_runner(tmp_path, bal=48350.0, risk_allowance={})
    r.step()
    assert fb.sent == [] and "checkpoint" in (r.db.kv_get("topstep_ctl") or {}).get("reason", "")
    monkeypatch.setattr(M, "ROOT", tmp_path)
    M.resume()
    assert r.db.kv_get("topstep_floor_ack")
    fb.now += dt.timedelta(minutes=30)
    r.step()
    assert not (r.db.kv_get("topstep_ctl") or {}).get("suspended") and fb.sent and fb.sent[0][3] == 1


def test_balance_checkpoint_quiet_above_the_level(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48990.68, risk_allowance={})
    r.step()
    assert fb.sent and not (r.db.kv_get("topstep_ctl") or {}).get("suspended")


def test_checkpoint_guard_skips_a_stop_that_could_break_the_floor(tmp_path):
    # floor $48,400: $15 of room < the ~$24 full worst loss of 1 MNQ on the test bars -> skipped, not suspended
    g = {"combine": {"daily_room": False, "mll_cushion": True, "floor_usd": 48400.0}}
    fb, r, st = combine_runner(tmp_path, bal=48415.0, risk_allowance=g)
    r.step()
    assert fb.sent == [], fb.sent
    assert any("floor $48,400" in x for _, x in st.log), st.log[-5:]
    assert not (r.db.kv_get("topstep_ctl") or {}).get("suspended")


def test_checkpoint_guard_lets_a_trade_that_fits_through(tmp_path):
    g = {"combine": {"daily_room": False, "mll_cushion": True, "floor_usd": 48400.0}}
    fb, r, st = combine_runner(tmp_path, bal=48440.0, risk_allowance=g)
    r.step()
    assert fb.sent and fb.sent[0][3] == 1, (fb.sent, st.log[-5:])


def test_mll_guard_alone_trades_when_the_cushion_fits(tmp_path):
    g = {"combine": {"daily_room": False, "mll_cushion": True}}
    fb, r, st = combine_runner(tmp_path, bal=48990.68, risk_allowance=g)
    r.step()
    assert fb.sent and fb.sent[0][3] == 1, (fb.sent, st.log[-5:])


def test_set_guard_writes_bot_local(root):
    M.set_guard("mll")
    assert M.bot_config()["risk_allowance"]["combine"] == {"daily_room": False, "mll_cushion": True}
    M.set_guard("checkpoint")
    assert M.bot_config()["risk_allowance"]["combine"]["floor_usd"] == 48400.0
    M.set_guard("off")
    assert M.bot_config()["risk_allowance"]["combine"] == {"daily_room": False, "mll_cushion": False}
    with pytest.raises(SystemExit):
        M.set_guard("maybe")
