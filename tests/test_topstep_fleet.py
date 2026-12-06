"""Five-account fleet: peer reports, fail-closed cross-account checks, the independent monitor, per-account kill."""
import datetime as dt
import json

from qt.topstep import fleet
from qt.topstep.compliance import Account, ComplianceEngine, load_json
from qt.topstep.state import AccountState
from tests.test_topstep_compliance import NOW, acct, blocked, engine, entry, mkt, ok, state


def _setup(tmp_path, accounts):
    fleet.save_fleet({"accounts": [{"id": i, "kind": k} for i, k in accounts]}, tmp_path)
    for i, k in accounts:
        s = AccountState(account_id=i, kind=k, start_balance=50000.0, peak_eod=50000.0, expected_balance=50000.0)
        s.save(tmp_path)


def test_peer_reports_and_fail_closed(tmp_path):
    _setup(tmp_path, [("111", "practice"), ("222", "practice"), ("333", "practice")])
    e = engine()
    # no reports yet -> peers are not fresh -> entries blocked
    P = fleet.peers(tmp_path, "111", NOW)
    assert len(P) == 2 and not any(a.fresh for a, _ in P)
    blocked(e.check(entry(), acct(), mkt(), state(), NOW, P), "peer_fresh_222")
    # fresh flat reports -> allowed
    for i in ("222", "333"):
        (tmp_path / f"peer_{i}.json").write_text(json.dumps({"id": i, "kind": "practice", "position": 0,
                                                             "open_risk_usd": 0, "at": NOW.isoformat()}))
    ok(e.check(entry(), acct(), mkt(), state(), NOW, fleet.peers(tmp_path, "111", NOW)))
    # a peer short -> a long entry here is a cross-account hedge
    (tmp_path / "peer_333.json").write_text(json.dumps({"id": "333", "kind": "practice", "position": -1,
                                                        "open_risk_usd": 400, "at": NOW.isoformat()}))
    blocked(e.check(entry(), acct(), mkt(), state(), NOW, fleet.peers(tmp_path, "111", NOW)), "no_hedge_vs_333")
    # stale report (60 s old) -> blocked again
    later = NOW + dt.timedelta(seconds=60)
    assert not all(a.fresh for a, _ in fleet.peers(tmp_path, "111", later))


def test_aggregate_risk_across_fleet(tmp_path):
    _setup(tmp_path, [("111", "practice"), ("222", "practice")])
    (tmp_path / "peer_222.json").write_text(json.dumps({"id": "222", "kind": "practice", "position": 3,
                                                        "open_risk_usd": 5900, "at": NOW.isoformat()}))
    blocked(engine().check(entry(), acct(), mkt(), state(), NOW, fleet.peers(tmp_path, "111", NOW)), "aggregate_risk")


def test_monitor_audit_rules():
    e = ComplianceEngine(bot=dict(load_json("topstep_bot.json"), required_platform=None), env={})
    st = {i: AccountState(account_id=i, kind="combine", start_balance=50000.0, peak_eod=50000.0) for i in "abc"}
    hb = {i: NOW for i in "abc"}
    A = lambda i, pos, kind="combine", bal=50000.0: Account(id=i, kind=kind, balance=bal, position=pos)
    r = fleet.audit({"a": A("a", 1), "b": A("b", 2), "c": A("c", 0)}, st, e, NOW, hb)
    assert not r["kill"] and not r["kill_all"], r
    r = fleet.audit({"a": A("a", 1), "b": A("b", -1), "c": A("c", 0)}, st, e, NOW, hb)
    assert r["kill_all"] and "HEDGE" in r["findings"][0]
    r = fleet.audit({"a": A("a", 4), "b": A("b", 0), "c": A("c", 0, kind="live")}, st, e, NOW, hb)
    assert r["kill"] == ["a", "c"]
    r = fleet.audit({"a": A("a", 1, bal=48100.0), "b": A("b", 0), "c": A("c", 0)}, st, e, NOW, hb)
    assert r["kill"] == ["a"]                                  # $100 above the $48,000 MLL
    r = fleet.audit({"a": A("a", 1), "b": A("b", 0), "c": A("c", 0)}, st, e, NOW + dt.timedelta(minutes=5), hb)
    assert r["kill"] == ["a"]                                  # position held, bot silent > 120 s


class FakeB:
    def __init__(self, a):
        self.a, self.flat = a, 0

    def snapshot(self):
        return self.a, None

    def flatten_all(self):
        self.flat += 1
        self.a.position = 0
        return {}


def test_monitor_writes_kill_and_flattens(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_TOPSTEP_DIR", str(tmp_path))
    _setup(tmp_path, [("a", "practice"), ("b", "practice")])
    for i in "ab":
        (tmp_path / f"peer_{i}.json").write_text(json.dumps({"id": i, "position": 0, "at": fleet._now().isoformat()}))
    B = {"a": FakeB(Account(id="a", kind="practice", balance=150000.0, position=1)),
         "b": FakeB(Account(id="b", kind="practice", balance=150000.0, position=-1))}
    r = fleet.monitor(once=True, root=tmp_path, brokers=B)
    assert r["kill_all"]
    assert (tmp_path / "KILL_a").exists() and (tmp_path / "KILL_b").exists()
    assert B["a"].flat == 1 and B["b"].flat == 1
    assert json.loads((tmp_path / "fleet_monitor.json").read_text())["kill_all"]


def test_add_requires_authorization(tmp_path):
    import pytest
    fleet.add("p1", "practice", tmp_path)
    with pytest.raises(SystemExit):
        fleet.add("c1", "combine", tmp_path)
    (tmp_path / "AUTHORIZATION_c1.json").write_text("{}")
    assert len(fleet.add("c1", "combine", tmp_path)["accounts"]) == 2
    with pytest.raises(SystemExit):
        fleet.add("x", "live", tmp_path)
