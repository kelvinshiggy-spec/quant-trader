"""Run the frozen Improved Noise Area bot on your own computer (no cloud, no Docker needed).

    python -m qt.local setup     # one time: asks for your Alpaca PAPER keys and a dashboard password
    python -m qt.local           # starts the bot + dashboard (http://127.0.0.1:8080), restarts them if they crash

Everything stays in ./data-local (database, trade history CSV, free MNQ archive). Only the NOISE sleeve runs here;
the cloud server's other experiments are not started. Paper only: the settings loader refuses live keys.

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
    procs = {"bot": [sys.executable, "-m", "qt.daytrade.live"], "dashboard": [sys.executable, "-m", "qt.api.app"]}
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
        print("Stopping. Any open position keeps its broker stop at Alpaca and its market-on-close exit.")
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


if __name__ == "__main__":
    {"setup": setup, "status": status}.get(sys.argv[1] if len(sys.argv) > 1 else "", run)()
