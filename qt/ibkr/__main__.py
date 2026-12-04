"""Service: frozen Improved Noise Area on real MNQ futures in an IBKR PAPER account.

    python -m qt.ibkr            # needs IB Gateway (or TWS) running and logged in to the PAPER account

Settings (environment / .env.local):
  IBKR_HOST=127.0.0.1  IBKR_PORT=4002 (Gateway paper; TWS paper is 7497)  IBKR_CLIENT_ID=17  IBKR_ACCOUNT=DU... (optional)
  IBKR_ORDERS=false (true = place paper orders)  IBKR_SIGNAL=qqq|mnq  IBKR_MAX_CONTRACTS=2  IBKR_DAY_LOSS_CAP=1000
  IBKR_MARKET_DATA_TYPE=3 (3 = delayed, free; 1 = real-time, needs a paid CME subscription)
QQQ signal data comes from Alpaca's free feed (ALPACA_PAPER_API_KEY / _SECRET, already used by the bot)."""
from __future__ import annotations

import datetime as dt
import logging
import os
import time

log = logging.getLogger("ibkr")


def _utc(ts):
    return ts.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def qqq_bars(start, end):
    """QQQ 1-minute bars: SIP for history (free plan: must end 15+ minutes ago), IEX for the live session."""
    import pandas as pd
    from ..daytrade.fetch import get_bars
    live = pd.Timestamp(end) > pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=16)
    return get_bars(["QQQ"], "1Min", _utc(start), _utc(end), feed="iex" if live else "sip")


def main():  # pragma: no cover - service entry point
    from ..config import load_settings
    from ..core.execution import adapter_for
    from ..core.runner import NoiseRunner, RunnerCfg
    from ..db import DB
    from ..notify import Notifier
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = load_settings()
    if not s.is_paper:
        raise SystemExit("IBKR runner is paper only")
    env = os.environ
    cfg = RunnerCfg.from_env(env)
    db = DB(s.db_path)
    ad = adapter_for("ibkr", env=env, host=env.get("IBKR_HOST", "127.0.0.1"), port=int(env.get("IBKR_PORT", 4002)),
                     client_id=int(env.get("IBKR_CLIENT_ID", 17)), account=env.get("IBKR_ACCOUNT", ""),
                     market_data_type=int(env.get("IBKR_MARKET_DATA_TYPE", 3)))
    bars = qqq_bars if cfg.signal == "qqq" else (lambda a, b: ad.minute_bars(30 if (b - a).days > 2 else 2))
    run = NoiseRunner(cfg, ad, db, bars, notify=Notifier(s, db), data_dir=str(s.data_dir))
    log.info("IBKR runner starting: orders=%s signal=%s", cfg.orders, cfg.signal)
    fails = 0
    while True:
        try:
            if not ad.connected():
                acct = ad.connect()
                db.event("info", "ibkr", f"connected to IBKR paper account {acct} ({ad.host}:{ad.port})")
            r = run.step()
            fails = 0
            db.heartbeat("ibkr", "ok", {"state": r, "orders": cfg.orders, "account": ad.account, "contract": ad.label()
                                        if ad.contract is not None else None, "last_data": run.last_data,
                                        "suspended": bool(run.ctl().get("suspended")), "live_enabled": False})
            ad.sleep(5)
        except Exception as e:  # noqa: BLE001 - gateway restarts nightly; keep retrying, never exit
            from .adapter import LiveAccountRefused
            if isinstance(e, LiveAccountRefused):
                db.event("critical", "ibkr", f"refused: {e}")
                db.heartbeat("ibkr", "error", f"refused: {e}")
                raise SystemExit(f"refused: {e}")
            fails += 1
            log.exception("IBKR step failed (%d in a row)", fails)
            db.heartbeat("ibkr", "error", str(e)[:300])
            if fails == 6:
                run.notify("connection_lost", f"IBKR runner failing ({str(e)[:160]}). Stop + target orders stay at IBKR. "
                                              f"Is IB Gateway running and logged in?")
            try:
                ad.close()
            except Exception:  # noqa: BLE001
                pass
            time.sleep(min(10 * fails, 120))


if __name__ == "__main__":
    main()
