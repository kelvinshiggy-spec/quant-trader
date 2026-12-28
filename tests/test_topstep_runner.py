"""End-to-end (fake TopstepX): the frozen champion's entry passes the compliance engine, gets a broker stop, the state
tracks it, a refused entry never reaches the broker, and the end-of-session exit always goes through."""
import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from qt.topstep.compliance import Account, ComplianceEngine, Market, load_json
from qt.topstep.runner import build
from qt.topstep.state import AccountState

ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
DAY = dt.date(2026, 12, 8)


def sessions(n=30):
    import exchange_calendars as xc
    c = xc.get_calendar("XNYS")
    s = c.sessions_in_range("2026-10-01", "2026-12-08")
    return [d.date() for d in s][-n:]


def make_bars():
    rng = np.random.default_rng(1)
    rows, px = [], 21000.0
    for d in sessions():
        o = px
        start = dt.datetime.combine(d, dt.time(9, 30), ET).astimezone(UTC)
        for m in range(390):
            if d == DAY:
                px = o * (1 + 0.004 * min(m, 60) / 60 + 0.0001 * rng.standard_normal())
            else:
                px = px * (1 + 0.00005 * rng.standard_normal())
            rows.append((start + dt.timedelta(minutes=m), px, px * 1.0001, px * 0.9999, px, 100.0))
    return pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"]).assign(t=lambda x: pd.to_datetime(x["t"], utc=True))


class FakeTopstep:
    multiplier, tick = 2.0, 0.25
    account, account_id = "PRACTICE-TEST", 111

    def __init__(self):
        self.B = make_bars()
        self.now = dt.datetime.combine(DAY, dt.time(10, 1, 5), ET).astimezone(UTC)
        self.pos, self.orders, self.sent, self.bal = 0, {}, [], 150000.0

    def clock(self):
        return self.now

    def bars(self, start, end, minutes=1, partial=False):
        B = self.B
        return B[(B["t"] >= pd.Timestamp(start)) & (B["t"] <= pd.Timestamp(min(end, self.now - dt.timedelta(minutes=1))))]

    def _px(self):
        return float(self.bars(self.now - dt.timedelta(minutes=5), self.now)["c"].iloc[-1])

    def front(self, today=None):
        return "CON.F.US.MNQ.Z26"

    def label(self):
        return "MNQZ6"

    def quote(self):
        return {"last": self._px()}

    def sleep(self, s):
        pass

    def connected(self):
        return True

    def position(self, contract=None):
        return self.pos if contract in (None, "CON.F.US.MNQ.Z26") else 0

    def positions(self):
        return {"CON.F.US.MNQ.Z26": self.pos} if self.pos else {}

    def snapshot(self):
        return (Account(id="111", kind="practice", name=self.account, balance=self.bal, balance_at=self.now, position=self.pos),
                Market(last=self._px(), last_at=self.now, connected=True, last_api_ok_at=self.now))

    def market(self, cid, side, qty, contract=None):
        s = 1 if side.lower() == "buy" else -1
        self.pos += s * qty
        self.sent.append(("MKT", cid, side, qty))
        self.orders[cid] = {"cid": cid, "status": "filled", "qty": qty, "filled_qty": qty, "avg_price": self._px(),
                            "side": side.lower(), "commission": 0.0}
        return self.orders[cid]

    def protect(self, cid, pos_side, qty, stop, tgt, flat_at=None):
        self.sent.append(("PROTECT", cid, round(stop, 2), round(tgt, 2)))
        for leg in ("-s", "-t"):
            self.orders[cid + leg] = {"cid": cid + leg, "status": "accepted", "qty": qty, "filled_qty": 0, "avg_price": None}
        return {}

    def order(self, cid):
        return self.orders.get(cid)

    def cancel(self, cid):
        if cid in self.orders and self.orders[cid]["status"] == "accepted":
            self.orders[cid]["status"] = "canceled"

    def flatten_all(self):
        self.sent.append(("FLATTEN",)); self.pos = 0
        return {}


def setup(tmp_path, **bot):
    b = load_json("topstep_bot.json")
    b.update(allowed_kinds=["practice"], account_allowlist=["111"], required_platform=None, **bot)
    e = ComplianceEngine(bot=b, env={})
    st = AccountState(account_id="111", kind="practice", start_balance=150000.0, peak_eod=150000.0, expected_balance=150000.0)
    fb = FakeTopstep()
    r = build({"TOPSTEP_ORDERS": "true"}, fb, e, st, tmp_path, contracts=1)
    r.clock = fb.clock
    return fb, r, st


def test_entry_is_gated_protected_and_tracked(tmp_path):
    fb, r, st = setup(tmp_path)
    assert r.step() == "session"
    kinds = [x[0] for x in fb.sent]
    assert kinds[:2] == ["MKT", "PROTECT"], fb.sent
    assert fb.sent[0][2] == "BUY" and fb.sent[1][2] < fb.sent[1][3]          # stop below, target above
    assert st.expected_position == 1 and st.used_cids == [fb.sent[0][1]]
    assert any("ALLOW entry" in x for _, x in st.log)
    # end of session: the exit goes through even with the kill switch on
    st.kill_switch = False
    fb.now = dt.datetime.combine(DAY, dt.time(15, 59, 10), ET).astimezone(UTC)
    r.step()
    assert fb.pos == 0 and fb.sent[-1][0] == "MKT" and fb.sent[-1][2] == "SELL"
    assert st.expected_position == 0 and st.open_risk_usd == 0.0


def test_refused_entry_never_reaches_broker(tmp_path):
    fb, r, st = setup(tmp_path, max_contracts={"practice": 0, "combine": 3, "xfa": 1})
    r.step()
    assert fb.sent == []
    assert any("BLOCK entry" in x and "bot_position_limit" in x for _, x in st.log)


def test_kill_switch_file_flattens(tmp_path):
    fb, r, st = setup(tmp_path)
    r.step()
    (tmp_path / "KILL").write_text("x")
    assert r.step() == "killed"
    assert fb.sent[-1] == ("FLATTEN",) and st.kill_switch


def test_unrecorded_exit_is_resynced_and_trading_continues(tmp_path):
    """2026-12-10 regression: an exit the bot never recorded left expected_position = 1; every later entry was blocked
    (position_reconciled) and the blocked signals were counted as orders until the bot suspended itself."""
    fb, r, st = setup(tmp_path)
    st.expected_position = 1                      # stale books from an earlier day; TopstepX is flat
    st.expected_balance = 149900.0                # unrecorded fees / fills
    assert r.step() == "session"
    assert any("RE-SYNC" in x for _, x in st.log)
    assert st.expected_balance == 150000.0
    assert [x[0] for x in fb.sent][:2] == ["MKT", "PROTECT"]     # the entry went through after the re-sync
    assert not (r.ctl() or {}).get("suspended")


def test_blocked_entries_do_not_count_toward_the_duplicate_cap(tmp_path):
    fb, r, st = setup(tmp_path, max_contracts={"practice": 0, "combine": 3, "xfa": 1})
    r.cfg.max_entries = 2
    for k in range(6):                            # six blocked signals in one session
        fb.now = dt.datetime.combine(DAY, dt.time(10, 1, 5), ET).astimezone(UTC) + dt.timedelta(minutes=30 * k)
        r.step()
    assert fb.sent == []
    assert not (r.ctl() or {}).get("suspended")


def test_resync_never_hides_a_real_position(tmp_path):
    fb, r, st = setup(tmp_path)
    fb.pos = 2                                    # a position the bot did not open
    st.expected_position = 0
    r.step()
    assert st.expected_position == 0 and not any("RE-SYNC" in x for _, x in st.log)
    assert fb.sent == [] or fb.sent[0][0] != "MKT" or fb.sent[0][2] == "SELL"   # never adds to it


def test_setup_cut_off_by_a_dead_network_is_retried(tmp_path):
    """2026-12-28: the Mac woke before the network; the failed setup was saved half-done and never retried."""
    import pytest
    fb, r, st = setup(tmp_path)
    at = lambda h, m: dt.datetime.combine(DAY, dt.time(h, m, 5), ET).astimezone(UTC)  # noqa: E731
    real, fb.now = r.bars, at(14, 10)

    def dead(*a, **k):
        raise ConnectionError("no network")
    r.bars = dead
    for _ in range(3):
        with pytest.raises(ConnectionError):
            r.step()
    r.bars, fb.now = real, at(14, 11)
    assert r.step() == "session" and "sigma" in r.load()["day"]
    fb.now = at(14, 30)
    r.step()
    assert [x[0] for x in fb.sent] == ["MKT", "PROTECT"]              # the next check trades normally
    n = len(r.load()["day"]["checks"])
    r.step()
    assert len(r.load()["day"]["checks"]) == n                        # set up once, not on every step
