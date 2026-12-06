"""Run the frozen Improved Noise Area bot on your own computer (no cloud, no Docker needed).

    python -m qt.local setup     # one time: asks for your Alpaca PAPER keys and a dashboard password
    python -m qt.local           # starts the bot + dashboard (http://127.0.0.1:8080), restarts them if they crash

Everything stays in ./data-local (database, trade history CSV, free MNQ archive). Only the NOISE sleeve runs here;
the cloud server's other experiments are not started. Paper only: the settings loader refuses live keys.

IBKR (real MNQ futures, PAPER account, 2026-12-04): start IB Gateway, log in to your paper account, then
    python -m qt.local ibkr-setup   # one time: turns on the IBKR runner (asks for the Gateway port)
    python -m qt.local              # now also runs qt.ibkr next to the dashboard; see docs/IBKR_SETUP.md

Use a SEPARATE Alpaca paper account for the local bot (Alpaca lets you open more than one paper account), or stop
the cloud bot's NOISE sleeve first. Two copies on one paper account would fight over the same QQQ position.
"""
from __future__ import annotations

import getpass
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env.local"
DATA = ROOT / "data-local"


def setup() -> None:
    import bcrypt
    print("Local bot setup. Keys are saved only in .env.local on this computer (never committed).")
    key = input("Alpaca PAPER API key ID (starts with PK): ").strip()
    sec = getpass.getpass("Alpaca PAPER API secret (hidden): ").strip()
    pw = getpass.getpass("Choose a dashboard password (hidden, 10+ characters): ").strip()
    if not key.startswith("PK") or not sec or len(pw) < 10:
        sys.exit("Setup stopped: the key must be a PAPER key (starts with PK), and the password needs 10+ characters.")
    lines = {
        "TRADING_MODE": "paper", "ALPACA_PAPER_API_KEY": key, "ALPACA_PAPER_API_SECRET": sec,
        "ALPACA_DATA_FEED": "iex", "QT_DATA_DIR": str(DATA), "QT_DB_PATH": str(DATA / "qt.db"),
        "DASHBOARD_USER": "admin", "DASHBOARD_PASSWORD_HASH": bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode(),
        "SESSION_SECRET": secrets.token_hex(32), "QT_API_HOST": "127.0.0.1", "QT_API_PORT": "8080",
        "QT_DEPLOYMENT": "local", "NOTIFY_LEVEL": "important",
        "DAYTRADE_ORDERS": "true", "DAYTRADE_BG5": "false", "DAYTRADE_IBS": "false", "DAYTRADE_NOISE": "true",
        "DAYTRADE_NOISE_SYMBOL": "QQQ", "DAYTRADE_NOISE_ACCOUNT": "alpaca_paper_mirror",
        "DAYTRADE_NOISE_MAX_NOTIONAL": "100000", "DAYTRADE_NOISE_MAX_ENTRIES": "12", "DAYTRADE_NOISE_SUSPEND_DD": "6000",
        "DAYTRADE_DAY_LOSS_CAP": "1000", "DAYTRADE_MNQ_COLLECT": "true",
    }
    ENV.write_text("".join(f"{k}={v}\n" for k, v in lines.items()))
    try:
        os.chmod(ENV, 0o600)
    except OSError:
        pass
    DATA.mkdir(exist_ok=True)
    print(f"Saved {ENV.name}. Start the bot with:  python -m qt.local")


def _set(updates: dict) -> None:
    """Adds or replaces keys in .env.local, keeping everything else."""
    lines = ENV.read_text().splitlines() if ENV.exists() else []
    keep = [ln for ln in lines if ln.split("=", 1)[0].strip() not in updates]
    ENV.write_text("\n".join(keep + [f"{k}={v}" for k, v in updates.items()]) + "\n")


def ibkr_setup() -> None:
    if not ENV.exists():
        print("First the basic setup (Alpaca PAPER keys are still needed: the strategy reads QQQ prices from Alpaca's free feed).")
        setup()
    print("IBKR setup. Start IB Gateway and log in with your PAPER username first (see docs/IBKR_SETUP.md).")
    port = input("Gateway port [4002 = IB Gateway paper, 7497 = TWS paper] (Enter = 4002): ").strip() or "4002"
    if port not in ("4002", "7497"):
        sys.exit("Setup stopped: only the paper ports 4002 or 7497 are allowed.")
    both = input("Also run the Alpaca QQQ copy of the bot on this computer? [y/N]: ").strip().lower() == "y"
    _set({"LOCAL_BOTS": "alpaca,ibkr" if both else "ibkr", "IBKR_HOST": "127.0.0.1", "IBKR_PORT": port,
          "IBKR_CLIENT_ID": "17", "IBKR_ORDERS": "true", "IBKR_SIGNAL": "qqq", "IBKR_MARKET_DATA_TYPE": "3",
          "IBKR_MAX_CONTRACTS": "2", "IBKR_DAY_LOSS_CAP": "1000"})
    print("Saved. Start everything with:  python -m qt.local")


def _env() -> dict:
    if not ENV.exists():
        sys.exit("No .env.local yet. Run:  python -m qt.local setup")
    env = dict(os.environ)
    for line in ENV.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def run() -> None:
    env = _env()
    DATA.mkdir(exist_ok=True)
    sys.path.insert(0, str(ROOT))
    os.environ.update(env)
    from qt.config import load_settings
    from qt.db import DB
    s = load_settings()                      # fails closed on anything but a paper configuration
    if not s.is_paper:
        sys.exit("Local bot is paper only.")
    DB(s.db_path)                            # create the schema before both processes start
    bots = {b.strip() for b in env.get("LOCAL_BOTS", "alpaca").split(",")}
    procs = {"dashboard": [sys.executable, "-m", "qt.api.app"]}
    if "alpaca" in bots:
        procs["bot"] = [sys.executable, "-m", "qt.daytrade.live"]
    if "ibkr" in bots:
        procs["ibkr"] = [sys.executable, "-m", "qt.ibkr"]
    if "master" in bots:                     # master-bot forward virtual portfolios (no orders)
        procs["master"] = [sys.executable, "-m", "qt.masterbot.forward", "loop"]
    running: dict[str, subprocess.Popen] = {}
    restarts = {k: 0 for k in procs}
    print(f"Bot and dashboard starting. Dashboard: http://127.0.0.1:{env.get('QT_API_PORT', '8080')} (user admin). Ctrl+C stops both.")
    print("Leave this window open and the computer awake during US market hours (6:30 AM-1:00 PM Pacific).")
    try:
        while True:
            for name, cmd in procs.items():
                p = running.get(name)
                if p is None or p.poll() is not None:
                    if p is not None:
                        restarts[name] += 1
                        print(f"{name} stopped (exit {p.returncode}); restarting ({restarts[name]})", flush=True)
                        time.sleep(min(60, 5 * restarts[name]))
                    running[name] = subprocess.Popen(cmd, cwd=str(ROOT), env=env)
            time.sleep(5)
    except KeyboardInterrupt:
        print("Stopping. Open positions keep their broker-side stops (Alpaca stop + market-on-close; IBKR stop + "
              "target). An IBKR MNQ position is NOT closed at 4 PM while the bot is stopped: close it in the IBKR app.")
        for p in running.values():
            p.terminate()


def status() -> None:
    os.environ.update(_env())
    sys.path.insert(0, str(ROOT))
    from qt.config import load_settings
    from qt.core import forward as fw
    from qt.db import DB
    db = DB(load_settings().db_path)
    hb = db.one("SELECT * FROM heartbeats WHERE component='daytrade'") or {}
    S = fw.full(db.kv_get("noise_trades") or [], db.kv_get("noise_days") or [])
    print(f"heartbeat {hb.get('ts')} {hb.get('status')}; trades {S['trades']}; MNQ-eq net {S['mnq']['net']}; "
          f"suspended {bool((db.kv_get('noise_ctl') or {}).get('suspended'))}")
    ib = db.one("SELECT * FROM heartbeats WHERE component='ibkr'")
    if ib:
        tr = db.kv_get("ibkr_noise_trades") or []
        print(f"IBKR heartbeat {ib.get('ts')} {ib.get('status')}; MNQ trades {len(tr)}; net "
              f"${sum(t['pnl_usd'] for t in tr if not t.get('dry_run')):+.2f}; "
              f"suspended {bool((db.kv_get('ibkr_ctl') or {}).get('suspended'))}")


def ibkr_ctl(suspend: bool) -> None:
    """Kill switch for the IBKR runner: pause stops NEW entries (an open position keeps its stop, target and 3:59 PM exit)."""
    import datetime as dt
    os.environ.update(_env())
    sys.path.insert(0, str(ROOT))
    from qt.config import load_settings
    from qt.db import DB
    db = DB(load_settings().db_path)
    db.kv_set("ibkr_ctl", {"suspended": suspend, "reason": "owner" if suspend else "", "by": "owner",
                           "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    print("IBKR bot paused: no new entries." if suspend else "IBKR bot resumed.")


if __name__ == "__main__":
    {"setup": setup, "status": status, "ibkr-setup": ibkr_setup,
     "ibkr-pause": lambda: ibkr_ctl(True), "ibkr-resume": lambda: ibkr_ctl(False)}.get(sys.argv[1] if len(sys.argv) > 1 else "", run)()
