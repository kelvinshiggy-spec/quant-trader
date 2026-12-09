"""Build the production .env from environment variables, without printing any secret.

Reads: ALPACA_PAPER_API_KEY, ALPACA_PAPER_API_SECRET, DASHBOARD_PASSWORD (plain; only its bcrypt hash is
written), optional TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID, and the owner's execution choices.
Writes a mode-600 file and validates it with the same fail-closed loader the bot uses.

Usage: python -m deploy.make_env OUT_PATH [--overnight] [--auto-approve]
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys

import bcrypt


def _password_hash(pw: str, prev_hash: str, change: bool) -> str:
    """The dashboard password survives redeploys. A redeploy from a session whose DASHBOARD_PASSWORD is out of date
    (env settings changed after the session started) used to silently reset the owner's password and lock them
    out, so the server's current hash is kept unless the change is asked for with CHANGE_DASHBOARD_PASSWORD=1."""
    if prev_hash and bcrypt.checkpw(pw.encode(), prev_hash.encode()):
        return prev_hash
    if prev_hash and not change:
        print("NOTE: DASHBOARD_PASSWORD here differs from the server's; keeping the server's password. "
              "Set CHANGE_DASHBOARD_PASSWORD=1 to change it.", file=sys.stderr)
        return prev_hash
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode()


def _ceiling(env: dict) -> str:
    import json
    from qt.config import RiskLimits
    lim = RiskLimits()
    # Owner-approved maxima (paper only). 2026-12-01: Kelvin chose 2% risk per trade ($20 of $1000) to get results
    # faster, with position/total exposure caps raised so that risk can actually be used (a cash account can never
    # spend more than its cash). Same day Kelvin chose (decision card) daily 16%, weekly 40%, drawdown halt 50%.
    approved = {"RISK_PER_TRADE_PCT": ("risk_per_trade_pct", 2.0),
                "MAX_POSITION_ALLOC_PCT": ("max_position_alloc_pct", 100.0),
                "MAX_TOTAL_ALLOC_PCT": ("max_total_alloc_pct", 100.0),
                "MAX_DAILY_LOSS_PCT": ("max_daily_loss_pct", 16.0),
                "MAX_WEEKLY_LOSS_PCT": ("max_weekly_loss_pct", 40.0),
                "MAX_DRAWDOWN_PCT": ("max_drawdown_pct", 50.0),
                "MAX_POSITIONS": ("max_positions", 12)}
    for var, (attr, cap) in approved.items():
        if env.get(var):
            v = float(env[var])
            if not 0 < v <= cap:
                raise SystemExit(f"{var} must be above 0 and at most {cap:g} (the owner-approved maximum)")
            setattr(lim, attr, int(v) if attr == "max_positions" else v)
    if env.get("STARTING_CAPITAL"):
        # 2026-11-28: owner approved raising the virtual budget from $100 to $1000 (paper only). Percent limits scale
        # with it; the few dollar-denominated thresholds are scaled by the same factor.
        # 2026-12-01: owner chose (decision card) $50k paper capital with 0.5% risk per trade ($250).
        cap = float(env["STARTING_CAPITAL"])
        if not 0 < cap <= 50000:
            raise SystemExit("STARTING_CAPITAL must be between 0 and 50000 (the owner-approved budget)")
        k = cap / lim.starting_capital
        lim.starting_capital = cap
        lim.profit_giveback_min_peak = round(lim.profit_giveback_min_peak * k, 2)
        lim.principal_floor = round(lim.principal_floor * k, 2)
    return json.dumps(lim.to_dict(), separators=(",", ":"))


def build(env: dict, overnight: bool, auto_approve: bool, experimental: str = "", min_daily_trades: int = 0) -> str:
    key, sec, pw = env.get("ALPACA_PAPER_API_KEY", ""), env.get("ALPACA_PAPER_API_SECRET", ""), env.get("DASHBOARD_PASSWORD", "")
    missing = [n for n, v in (("ALPACA_PAPER_API_KEY", key), ("ALPACA_PAPER_API_SECRET", sec),
                              ("DASHBOARD_PASSWORD", pw)) if not v]
    if missing:
        raise SystemExit(f"missing environment variables: {', '.join(missing)}")
    if len(pw) < 10:
        raise SystemExit("DASHBOARD_PASSWORD must be at least 10 characters")
    # keep the session key and password hash of the running server when nothing changed, so a redeploy does
    # not sign the owner out of the dashboard (PREVIOUS_ENV_FILE: the .env currently in Secret Manager)
    prev = {}
    if env.get("PREVIOUS_ENV_FILE") and os.path.exists(env["PREVIOUS_ENV_FILE"]):
        prev = dict(x.split("=", 1) for x in open(env["PREVIOUS_ENV_FILE"]).read().splitlines() if "=" in x)
    prev_hash = prev.get("DASHBOARD_PASSWORD_HASH", "").strip("'")
    lines = {
        "TRADING_MODE": "paper",
        "ALPACA_PAPER_API_KEY": key,
        "ALPACA_PAPER_API_SECRET": sec,
        "ACCOUNT_TYPE": "cash",
        "ALPACA_DATA_FEED": "iex",
        "ALPACA_RESEARCH_FEED": "sip",
        "QT_DATA_DIR": "/app/data",
        # paper crypto orders, only for crypto strategies that validate or earn forward promotion (owner, 2026-11-27)
        "ALLOW_CRYPTO_EXECUTION": env.get("ALLOW_CRYPTO_EXECUTION", "false"),
        "ALLOW_OVERNIGHT_HOLDS": "true" if overnight else "false",
        "AUTO_APPROVE_VALIDATED": "true" if auto_approve else "false",
        "EXPERIMENTAL_STRATEGIES": experimental,
        # owner 2026-11-27: every strategy places real PAPER orders (ALL); options real paper orders, own $100
        "OVERRIDE_STRATEGIES": env.get("OVERRIDE_STRATEGIES", ""),
        "OPTIONS_PAPER_ORDERS": env.get("OPTIONS_PAPER_ORDERS", "false"),   # owner-approved, unvalidated, paper only
        # day-trading paper executor (qt/daytrade/live.py): owner approved BG5 paper orders at $250 risk (2026-12-01)
        "DAYTRADE_ORDERS": env.get("DAYTRADE_ORDERS", "false"),
        "DAYTRADE_BG5": env.get("DAYTRADE_BG5", "true"),
        "DAYTRADE_IBS": env.get("DAYTRADE_IBS", "true"),
        "DAYTRADE_BG5_RISK": env.get("DAYTRADE_BG5_RISK", "250"),
        "DAYTRADE_IBS_NOTIONAL": env.get("DAYTRADE_IBS_NOTIONAL", "12500"),
        "DAYTRADE_DAY_LOSS_CAP": env.get("DAYTRADE_DAY_LOSS_CAP", "1000"),
        # QQQ noise-area sleeve (experimental, qt/fastlane 2026-12-02), sized as config/accounts.json alpaca_paper_mirror
        "DAYTRADE_NOISE": env.get("DAYTRADE_NOISE", "true"),
        "DAYTRADE_NOISE_SYMBOL": env.get("DAYTRADE_NOISE_SYMBOL", "QQQ"),
        "DAYTRADE_NOISE_ACCOUNT": env.get("DAYTRADE_NOISE_ACCOUNT", "alpaca_paper_mirror"),
        "DAYTRADE_NOISE_MAX_NOTIONAL": env.get("DAYTRADE_NOISE_MAX_NOTIONAL", "100000"),
        "DAYTRADE_NOISE_MAX_ENTRIES": env.get("DAYTRADE_NOISE_MAX_ENTRIES", "12"),
        "DAYTRADE_NOISE_SUSPEND_DD": env.get("DAYTRADE_NOISE_SUSPEND_DD", "6000"),
        "DAYTRADE_MNQ_COLLECT": env.get("DAYTRADE_MNQ_COLLECT", "true"),
        "DAYTRADE_IBS_SYMS": env.get("DAYTRADE_IBS_SYMS", "SPY,IWM,DIA"),
        "DAYTRADE_CLOSE_EXIT_MIN": env.get("DAYTRADE_CLOSE_EXIT_MIN", "3"),
        "DAYTRADE_NOISE_RESUME": env.get("DAYTRADE_NOISE_RESUME", ""),
        "DAYTRADE_TEST": env.get("DAYTRADE_TEST", "false"),
        "DAYTRADE_TEST_RISK": env.get("DAYTRADE_TEST_RISK", "100"),
        "DAYTRADE_TEST_NOTIONAL": env.get("DAYTRADE_TEST_NOTIONAL", "25000"),
        "QT_DEPLOYMENT": "cloud",   # futures adapters for firms that forbid servers (Topstep) refuse to run here
        "TEST_TRADE": env.get("TEST_TRADE", ""),  # one-off owner test trade; placed once per value
        "MIN_DAILY_TRADES": str(min_daily_trades),  # paper only; ignored in live mode
        "SWING_WIDE_UNIVERSE": env.get("SWING_WIDE_UNIVERSE", "0"),
        "WATCHLIST_SIZE": env.get("WATCHLIST_SIZE", "30"),
        "CRYPTO_MIN_ADV": env.get("CRYPTO_MIN_ADV", "500000"),
        # owner-approved risk ceiling; only fields the owner changed differ from the spec defaults
        "QT_RISK_CEILING_JSON": _ceiling(env),
        "DASHBOARD_DOMAIN": "auto",  # replaced on the server with <ip-with-dashes>.sslip.io
        "DASHBOARD_USER": env.get("DASHBOARD_USER", "admin"),
        "DASHBOARD_PASSWORD_HASH": _password_hash(pw, prev_hash, env.get("CHANGE_DASHBOARD_PASSWORD") == "1"),
        "SESSION_SECRET": prev.get("SESSION_SECRET") or secrets.token_hex(32),
        "NOTIFY_LEVEL": env.get("NOTIFY_LEVEL", "important"),
        "TELEGRAM_BOT_TOKEN": env.get("TELEGRAM_BOT_TOKEN", ""),
        "TELEGRAM_CHAT_ID": env.get("TELEGRAM_CHAT_ID", ""),
        # universal signal scanner (qt/multi/scanner.py, read-only): ntfy topic is kept across redeploys; the owner
        # subscribes to it in the free ntfy phone app. Only validated signals are pushed unless SCANNER_NOTIFY_ALL.
        "NTFY_TOPIC": env.get("NTFY_TOPIC") or prev.get("NTFY_TOPIC") or ("qt-signals-" + secrets.token_hex(8)),
        "SCANNER_NOTIFY_ALL": env.get("SCANNER_NOTIFY_ALL", prev.get("SCANNER_NOTIFY_ALL", "false")),
        "SCANNER_INTERVAL_S": env.get("SCANNER_INTERVAL_S", "60"),
        "RESEARCH_WORKERS": "1",
        "RESEARCH_MEM_LIMIT": "600m",  # 2026-11-29: 900m pushed the 1 GB server into swap
    }
    for k, v in lines.items():
        if "\n" in v:
            raise SystemExit(f"{k} contains a newline")
    # the bcrypt hash contains '$': single quotes make docker compose (and dotenv) read it literally
    out = []
    for k, v in lines.items():
        out.append(f"{k}='{v}'" if k == "DASHBOARD_PASSWORD_HASH" else f"{k}={v}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--overnight", action="store_true")
    ap.add_argument("--auto-approve", action="store_true")
    ap.add_argument("--experimental", default="", help="comma list of owner-approved unvalidated strategies (paper)")
    ap.add_argument("--min-daily-trades", type=int, default=0, help="paper only: force this many trades per day")
    a = ap.parse_args()
    text = build(dict(os.environ), a.overnight, a.auto_approve, a.experimental, a.min_daily_trades)
    fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    # validate with the bot's own fail-closed loader (paper mode, key checks)
    from qt.config import load_settings
    env = dict(x.split("=", 1) for x in text.strip().splitlines())
    env["DASHBOARD_PASSWORD_HASH"] = env["DASHBOARD_PASSWORD_HASH"].strip("'")
    s = load_settings(env)
    print(f"wrote {a.out}: mode={s.mode} overnight={s.allow_overnight} auto_approve={s.auto_approve_validated} "
          f"experimental={s.experimental_strategies} min_daily_trades={s.min_daily_trades}",
          file=sys.stderr)


if __name__ == "__main__":
    main()
