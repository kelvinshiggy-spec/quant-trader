"""Topstep bot watchdog for the owner's Mac (reliability only: it never trades, never changes strategy or risk).

Runs in the background next to the bot (Topstep_Start.command starts it with nohup, so it keeps running if that
window is closed) and checks once a minute:

* the Mac is on BATTERY during market hours (6:00 AM - 1:15 PM Pacific, Mon-Fri)  -> phone + Mac alert
  (every 15 min; every 5 min at 25% or less). Outside market hours only at 15% or less, once an hour.
* the bot is NOT running (no `qt.topstep run` and no Topstep_Start still starting it) for 2 checks in a row
  -> reopens Topstep_AutoStart.command in Terminal (self-test first, exactly like a double-click), at most once
  every 20 min and 3 times a day; never at the weekend close, never when the kill switch is on or the owner
  stopped it with Stop_Topstep_Bot.command (file AUTOSTART_OFF).
* the bot is running but its status file has not changed for 10 min during market hours -> alert.
* new lines in alerts.log (risk alerts, disconnects, trade closes, daily summary) and a newly opened position
  -> forwarded to the phone.

Phone alerts use the free ntfy app (no account): data-local/topstep/phone.json {"ntfy_topic": "..."}; sent with the
Mac's own curl. Without that file only Mac notifications are shown. Run: python -m qt.topstep.watchdog [--once]
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")
FORWARD = {"risk_alert", "disconnect", "trade_close", "daily_summary", "entry_blocked", "info"}
URGENT = {"risk_alert", "disconnect"}
MAX_RELAUNCH_PER_DAY = 3


def in_market_hours(now_pt: dt.datetime) -> bool:
    return now_pt.weekday() < 5 and dt.time(6, 0) <= now_pt.time() <= dt.time(13, 15)


def cme_weekend(now_pt: dt.datetime) -> bool:
    """Topstep closed: weekdays 1:08-3:00 PM Pacific (flattening from 3:08 PM CT, no orders until 5 PM CT) and
    Fri 1:08 PM - Sun 3:00 PM. A restart then would only fail its Practice self-test (2026-12-18), so wait."""
    d, t = now_pt.weekday(), now_pt.time()
    if d == 5 or (d == 6 and t < dt.time(15, 0)) or (d == 4 and t >= dt.time(13, 8)):
        return True
    return d < 5 and dt.time(13, 8) <= t < dt.time(15, 0)


def parse_pmset(out: str):
    """-> (on_ac, percent or None) from `pmset -g batt`."""
    on_ac = "AC Power" in out
    m = re.search(r"(\d+)%", out)
    return on_ac, (int(m.group(1)) if m else None)


class Mac:
    """Real probes on macOS. Tests pass a fake with the same methods."""

    def __init__(self, root: Path, home: Path):
        self.root, self.home = root, home

    def battery(self):
        try:
            out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=10).stdout
        except Exception:  # noqa: BLE001
            return True, None
        if "InternalBattery" not in out and "Battery Power" not in out:
            return True, None          # desktop Mac / unknown: never claim battery
        return parse_pmset(out)

    def bot_running(self) -> bool:
        if subprocess.run(["pgrep", "-f", "--", "-m qt.topstep run"], capture_output=True).returncode == 0:
            return True
        # Topstep_Start still waiting for the market / running the self-test counts as running
        try:
            pid = int((self.root / "launcher.pid").read_text().strip())
            cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
            return "Topstep_Start" in cmd or "Topstep_AutoStart" in cmd
        except Exception:  # noqa: BLE001
            return False

    def relaunch(self) -> bool:
        p = self.root.parents[1] / "Topstep_AutoStart.command"
        if not p.exists():
            return False
        r = subprocess.run(["open", "-a", "Terminal", str(p)], capture_output=True, text=True)
        if r.returncode != 0:
            with open(self.root / "watchdog.log", "a") as f:
                f.write(f"relaunch: open failed ({r.returncode}): {(r.stderr or '').strip()[:300]}\n")
        return r.returncode == 0

    def mac_notify(self, title: str, text: str, loud: bool) -> None:
        esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')[:220]  # noqa: E731
        snd = ' sound name "Basso"' if loud else ""
        subprocess.run(["osascript", "-e", f'display notification "{esc(text)}" with title "{esc(title)}"{snd}'],
                       capture_output=True, timeout=10, check=False)

    def phone(self, topic: str, title: str, text: str, priority: str) -> bool:
        r = subprocess.run(["curl", "-s", "-m", "15", "-o", "/dev/null", "-w", "%{http_code}",
                            "-H", f"Title: {title}", "-H", f"Priority: {priority}", "--data-raw", text,
                            f"https://ntfy.sh/{topic}"], capture_output=True, text=True, timeout=25)
        return r.stdout.strip() == "200"


class Watchdog:
    def __init__(self, root, probe, clock=None):
        self.root = Path(root)
        self.p = probe
        self.clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
        self.sf = self.root / "watchdog.json"
        self.s = self._read(self.sf) or {}

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _read(p):
        try:
            return json.loads(Path(p).read_text())
        except Exception:  # noqa: BLE001
            return None

    def _save(self):
        tmp = self.sf.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.s, indent=1))
        tmp.replace(self.sf)

    def _since(self, key, now):
        t = self.s.get(key)
        return (now - dt.datetime.fromisoformat(t)).total_seconds() / 60 if t else 1e9

    def log(self, msg):
        with open(self.root / "watchdog.log", "a") as f:
            f.write(f"{self.clock().isoformat(timespec='seconds')} {msg}\n")

    def topic(self):
        return (self._read(self.root / "phone.json") or {}).get("ntfy_topic")

    def alert(self, title, text, priority="default", loud=False, mac=True):
        self.log(f"ALERT [{priority}] {title}: {text}")
        if mac:
            try:
                self.p.mac_notify(title, text, loud)
            except Exception:  # noqa: BLE001
                pass
        t = self.topic()
        if not t:
            return False
        try:
            ok = self.p.phone(t, title, text, priority)
        except Exception as ex:  # noqa: BLE001
            self.log(f"phone alert failed: {ex}")
            return False
        if not ok:
            self.log("phone alert not delivered")
        return ok

    def _active_status(self):
        loc = self._read(self.root / "bot_local.json") or {}
        aid = loc.get("active_account")
        if not aid:
            return None, None
        p = self.root / f"status_{aid}.json"
        return p, self._read(p)

    # ------------------------------------------------------------ one check
    def check(self):
        now = self.clock()
        npt = now.astimezone(PT)
        mkt = in_market_hours(npt)
        today = npt.date().isoformat()
        if self.s.get("day") != today:
            self.s.update(day=today, relaunches=0)

        # 1) power
        on_ac, pct = self.p.battery()
        if not on_ac:
            low = pct is not None and pct <= 25
            every = 5 if low else 15
            if mkt and self._since("power_alert", now) >= every:
                self.alert("Mac on battery", f"The Mac is on battery ({pct}%). Plug in the charger, or the bot "
                           f"stops when the battery runs out.", "urgent" if low else "high", True)
                self.s["power_alert"] = now.isoformat()
            elif not mkt and pct is not None and pct <= 15 and self._since("power_alert", now) >= 60:
                self.alert("Mac battery low", f"The Mac is on battery at {pct}%. Plug it in so the bot is ready "
                           f"for the morning.", "high", True)
                self.s["power_alert"] = now.isoformat()
        elif self.s.get("power_alert") and mkt and self.s.get("was_battery"):
            self.log("charger back on")
        self.s["was_battery"] = not on_ac

        # 2) bot running?
        kill = (self.root / "KILL").exists()
        off = (self.root / "AUTOSTART_OFF").exists()
        running = self.p.bot_running()
        if running:
            self.s["down"] = 0
        else:
            self.s["down"] = int(self.s.get("down", 0)) + 1
        if not running and self.s["down"] >= 2:
            if kill:
                if mkt and self._since("down_alert", now) >= 60:
                    self.alert("Topstep bot stopped", "The kill switch is ON, so the bot is not running. "
                               "Tell Claude.", "high", True)
                    self.s["down_alert"] = now.isoformat()
            elif off:
                pass                                    # owner stopped it on purpose
            elif cme_weekend(npt):
                pass
            elif self.s["relaunches"] < MAX_RELAUNCH_PER_DAY and self._since("relaunch", now) >= 20:
                ok = self.p.relaunch()
                self.s["relaunch"] = now.isoformat()
                self.s["relaunches"] += 1
                self.s["down"] = 0
                self.alert("Topstep bot restarted" if ok else "Topstep bot NOT running",
                           "The bot was not running, so it was started again (safety self-test first)."
                           if ok else "The bot is not running and could not be restarted. Double-click "
                           "Topstep_Start in Downloads.", "high", True)
            elif mkt and self._since("down_alert", now) >= 20:
                self.alert("Topstep bot NOT running", "The bot is still not running after automatic restarts. "
                           "Double-click Topstep_Start in Downloads and tell Claude.", "urgent", True)
                self.s["down_alert"] = now.isoformat()

        # 3) running but frozen?
        sp, st = self._active_status()
        if running and mkt and sp is not None and sp.exists():
            age = (time.time() - sp.stat().st_mtime) / 60
            if age >= 10 and self._since("stale_alert", now) >= 30:
                self.alert("Topstep bot not updating", f"The bot has not updated its status for {age:.0f} min. "
                           f"Check that the Mac is awake and online.", "high", True)
                self.s["stale_alert"] = now.isoformat()

        # 4) new position -> phone
        if st is not None:
            pos = int(st.get("position") or 0)
            prev = self.s.get("position")
            if prev is not None and prev == 0 and pos != 0:
                side = "long" if pos > 0 else "short"
                px = st.get("last")
                self.alert("Topstep trade opened", f"Bot opened a {side} {abs(pos)} MNQ trade"
                           + (f" near {px}" if px else "") + ".", "default")
            self.s["position"] = pos

        # 5) forward new alerts.log lines
        self._forward_alerts()
        self._save()

    def _forward_alerts(self):
        p = self.root / "alerts.log"
        if not p.exists():
            return
        size = p.stat().st_size
        off = self.s.get("alerts_offset")
        if off is None or off > size:                 # first run (don't replay history) or file rotated
            self.s["alerts_offset"] = size
            return
        with open(p, "rb") as f:
            f.seek(off)
            chunk = f.read()
        self.s["alerts_offset"] = off + len(chunk)
        for raw in chunk.decode("utf-8", "replace").splitlines():
            parts = raw.split(" ", 2)
            if len(parts) < 3 or parts[1] not in FORWARD:
                continue
            kind, text = parts[1], parts[2]
            title = {"trade_close": "Topstep trade closed", "daily_summary": "Topstep day summary",
                     "entry_blocked": "Topstep entry blocked", "info": "Topstep bot"}.get(kind, "Topstep ALERT")
            # the bot already shows these on the Mac itself: phone only
            self.alert(title, text, "high" if kind in URGENT else "default", kind in URGENT, mac=False)


def _lock(root: Path) -> bool:
    """One watchdog at a time (pid file)."""
    lp = root / "watchdog.pid"
    try:
        pid = int(lp.read_text().strip())
        os.kill(pid, 0)
        cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
        if "watchdog" in cmd:
            return False
    except Exception:  # noqa: BLE001
        pass
    lp.write_text(str(os.getpid()))
    return True


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    root = Path("data-local/topstep").resolve()
    root.mkdir(parents=True, exist_ok=True)
    w = Watchdog(root, Mac(root, Path.home()))
    if "--test-phone" in argv:
        return 0 if w.alert("Topstep bot", "Test: phone alerts are working.", "default") else 1
    if "--once" in argv:
        w.check()
        return 0
    if not _lock(root):
        print("watchdog already running")
        return 0
    w.log(f"watchdog started (pid {os.getpid()})")
    while True:
        try:
            w.check()
        except Exception as ex:  # noqa: BLE001 - the watchdog must keep going
            w.log(f"check failed: {type(ex).__name__}: {ex}")
        time.sleep(60)


if __name__ == "__main__":
    sys.exit(main())
