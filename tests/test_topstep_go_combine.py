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

    def snapshot(self):
        A, Mk = super().snapshot()
        A.id, A.kind, A.name = "4242", "combine", self.account
        return A, Mk


def combine_runner(tmp_path, bal=50000.0, day_pnl=0.0):
    (tmp_path / "AUTHORIZATION.json").write_text(json.dumps({"account_id": "4242", "kind": "combine", "by": "owner",
                                                             "date": DAY.isoformat(),
                                                             "statement": "I authorize the bot to trade this account"}))
    (tmp_path / "selftest_report.json").write_text(json.dumps({"all_critical_passed": True, "date": DAY.isoformat()}))
    b = load_json("topstep_bot.json")
    b.update(allowed_kinds=["practice", "combine"], account_allowlist=["4242"], required_platform=None,
             authorization_file=str(tmp_path / "AUTHORIZATION.json"), selftest_report=str(tmp_path / "selftest_report.json"))
    e = ComplianceEngine(bot=b, env={})
    e.rules["verified_on"] = DAY.isoformat()
    st = AccountState(account_id="4242", kind="combine", start_balance=50000.0, peak_eod=50000.0, expected_balance=bal)
    st.day, st.day_pnl = str(DAY), day_pnl
    fb = FakeCombine()
    fb.bal = bal
    r = build({"TOPSTEP_ORDERS": "true"}, fb, e, st, tmp_path, contracts=int(b["contracts"]["combine"]))
    r.clock = fb.clock
    return fb, r, st


def test_combine_trades_3_mnq_with_a_broker_stop(tmp_path):
    fb, r, st = combine_runner(tmp_path)
    r.step()
    assert [x[0] for x in fb.sent][:2] == ["MKT", "PROTECT"], (fb.sent, st.log[-5:])
    assert fb.sent[0][3] == 3


def test_combine_drops_to_1_mnq_near_the_target(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=52300.0)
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
    fb, r, st = combine_runner(tmp_path, bal=48100.0)              # MLL $48,000: inside the $150 buffer
    r.step()
    assert fb.sent == [] and any("mll_room" in x for _, x in st.log)


def test_combine_trade_risk_always_fits_the_room_left(tmp_path):
    fb, r, st = combine_runner(tmp_path, bal=48300.0)              # $300 above the MLL
    r.step()
    if fb.sent:
        _, cid, side, qty = fb.sent[0]
        stop = fb.sent[1][2]
        risk = abs(fb.orders[cid]["avg_price"] - stop) * 2.0 * qty
        assert risk * 1.25 <= 300 - 150 + 1e-6 or risk <= 300, (risk, fb.sent)
