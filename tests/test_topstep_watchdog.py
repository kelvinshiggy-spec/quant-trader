import datetime as dt
import json

from qt.topstep.watchdog import Watchdog, cme_weekend, in_market_hours, parse_pmset, PT


class Fake:
    def __init__(self):
        self.ac, self.pct, self.running = True, 90, True
        self.relaunches, self.mac, self.sent = 0, [], []
        self.relaunch_ok = True

    def battery(self):
        return self.ac, self.pct

    def bot_running(self):
        return self.running

    def relaunch(self):
        self.relaunches += 1
        return self.relaunch_ok

    def mac_notify(self, title, text, loud):
        self.mac.append((title, text, loud))

    def phone(self, topic, title, text, priority):
        self.sent.append((topic, title, text, priority))
        return True


def pt(h, m, day=15):  # Tue Dec 15 2026
    return dt.datetime(2026, 12, day, h, m, tzinfo=PT).astimezone(dt.timezone.utc)


def mk(tmp_path, t):
    root = tmp_path / "data-local" / "topstep"
    root.mkdir(parents=True)
    (root / "phone.json").write_text(json.dumps({"ntfy_topic": "qt-test"}))
    f = Fake()
    clock = {"t": t}
    w = Watchdog(root, f, clock=lambda: clock["t"])
    return root, f, w, clock


def test_pmset_and_hours():
    assert parse_pmset("Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t61%; discharging; 0:58") == (False, 61)
    assert parse_pmset("Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t42%; charging") == (True, 42)
    assert in_market_hours(pt(7, 0).astimezone(PT)) and not in_market_hours(pt(13, 30).astimezone(PT))
    assert not in_market_hours(dt.datetime(2026, 12, 19, 8, 0, tzinfo=PT))          # Saturday
    assert cme_weekend(dt.datetime(2026, 12, 18, 13, 41, tzinfo=PT))                # Fri after 1:08 PM (Dec 18 fail)
    assert cme_weekend(dt.datetime(2026, 12, 16, 14, 0, tzinfo=PT))                 # weekday Topstep break
    assert not cme_weekend(dt.datetime(2026, 12, 16, 12, 0, tzinfo=PT))
    assert not cme_weekend(dt.datetime(2026, 12, 20, 15, 30, tzinfo=PT))           # Sun after 3 PM


def test_battery_alert_in_market_hours_repeats_every_15_min(tmp_path):
    root, f, w, c = mk(tmp_path, pt(11, 17))
    f.ac, f.pct = False, 61
    w.check()
    assert len(f.sent) == 1 and "battery (61%)" in f.sent[0][2] and f.sent[0][3] == "high" and f.mac[0][2]
    c["t"] += dt.timedelta(minutes=5); w.check()
    assert len(f.sent) == 1
    c["t"] += dt.timedelta(minutes=10); w.check()
    assert len(f.sent) == 2
    f.pct = 20
    c["t"] += dt.timedelta(minutes=5); w.check()
    assert len(f.sent) == 3 and f.sent[-1][3] == "urgent"


def test_battery_quiet_at_night_unless_very_low(tmp_path):
    root, f, w, c = mk(tmp_path, pt(21, 0))
    f.ac, f.pct = False, 50
    w.check()
    assert f.sent == []
    f.pct = 14
    w.check()
    assert len(f.sent) == 1 and "14%" in f.sent[0][2]


def test_bot_down_relaunch_after_two_checks_with_limits(tmp_path):
    root, f, w, c = mk(tmp_path, pt(9, 0))
    f.running = False
    w.check()
    assert f.relaunches == 0                       # one miss could be a restart in progress
    c["t"] += dt.timedelta(minutes=1); w.check()
    assert f.relaunches == 1 and "started again" in f.sent[-1][2]
    for _ in range(19):
        c["t"] += dt.timedelta(minutes=1); w.check()
    assert f.relaunches == 1                       # at most every 20 min
    for _ in range(60):
        c["t"] += dt.timedelta(minutes=1); w.check()
    assert f.relaunches == 3                       # max 3 a day
    assert any("still not running" in s[2] for s in f.sent)


def test_no_relaunch_when_owner_stopped_kill_switch_or_weekend(tmp_path):
    root, f, w, c = mk(tmp_path, pt(9, 0))
    f.running = False
    (root / "AUTOSTART_OFF").write_text("")
    for _ in range(3):
        c["t"] += dt.timedelta(minutes=1); w.check()
    assert f.relaunches == 0 and f.sent == []
    (root / "AUTOSTART_OFF").unlink()
    (root / "KILL").write_text("")
    for _ in range(3):
        c["t"] += dt.timedelta(minutes=1); w.check()
    assert f.relaunches == 0 and "kill switch" in f.sent[-1][2]
    (root / "KILL").unlink()
    c["t"] = pt(10, 0, day=19)                     # Saturday
    for _ in range(3):
        c["t"] += dt.timedelta(minutes=1); w.check()
    assert f.relaunches == 0


def test_running_bot_no_alerts_and_new_position_and_alert_forwarding(tmp_path):
    root, f, w, c = mk(tmp_path, pt(7, 1))
    (root / "bot_local.json").write_text(json.dumps({"active_account": "30532168"}))
    sp = root / "status_30532168.json"
    sp.write_text(json.dumps({"position": 0, "last": 26300.0}))
    (root / "alerts.log").write_text("2026-12-15T03:09:08+00:00 info bot started (old line)\n")
    w.check()
    assert f.sent == []                            # history is not replayed
    sp.write_text(json.dumps({"position": -1, "last": 26013.5}))
    with open(root / "alerts.log", "a") as fh:
        fh.write("2026-12-15T19:40:00+00:00 trade_close Topstep MNQ short closed (target): $+250.00\n")
        fh.write("2026-12-15T19:41:00+00:00 risk_alert Topstep MNQ: SUSPENDED: test\n")
    c["t"] += dt.timedelta(minutes=1); w.check()
    titles = [s[1] for s in f.sent]
    assert "Topstep trade opened" in titles and "short 1 MNQ" in f.sent[0][2]
    assert "Topstep trade closed" in titles and "Topstep ALERT" in titles
    assert [s for s in f.sent if s[1] == "Topstep ALERT"][0][3] == "high"
    n = len(f.sent)
    c["t"] += dt.timedelta(minutes=1); w.check()
    assert len(f.sent) == n                        # nothing sent twice


def test_stale_status_alert(tmp_path):
    import os
    import time
    root, f, w, c = mk(tmp_path, pt(8, 0))
    (root / "bot_local.json").write_text(json.dumps({"active_account": "1"}))
    sp = root / "status_1.json"
    sp.write_text(json.dumps({"position": 0}))
    old = time.time() - 15 * 60
    os.utime(sp, (old, old))
    w.check()
    assert "not updated" in f.sent[-1][2]


def test_no_phone_file_only_mac(tmp_path):
    root, f, w, c = mk(tmp_path, pt(9, 0))
    (root / "phone.json").unlink()
    f.ac, f.pct = False, 70
    w.check()
    assert f.sent == [] and len(f.mac) == 1


def test_forwarded_bot_alerts_go_to_phone_only(tmp_path):
    root, f, w, c = mk(tmp_path, pt(9, 0))
    (root / "alerts.log").write_text("")
    w.check()
    with open(root / "alerts.log", "a") as fh:
        fh.write("2026-12-15T17:00:00+00:00 disconnect 3 cycles failed in a row\n")
    w.check()
    assert f.sent[-1][3] == "high" and f.mac == []
