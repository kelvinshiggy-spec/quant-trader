"""Research/maintenance process (separate container from the live engine).

* After each session close (+60 min): refresh history, run the full research
  pipeline (walk-forward, holdout, tournament update), rebuild nothing in the
  live engine; the engine just reads the updated strategy table.
* Owner-requested runs (dashboard "Run research") start at the next check.
* Daily SQLite backup (keeps 14) and forward-performance tracking.
Research never changes risk limits and never approves strategies.
"""
from __future__ import annotations

import datetime as dt
import logging
import os
import threading
import time
from pathlib import Path

from ..config import load_settings
from ..db import DB
from ..markettime import ET, now_utc, session

log = logging.getLogger("research-scheduler")


def backup(db: DB, data_dir: Path, keep: int = 14) -> Path:
    d = data_dir / "backups"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"qt_{now_utc().strftime('%Y%m%dT%H%M%SZ')}.db"
    db.backup(out)
    files = sorted(d.glob("qt_*.db"))
    for f in files[:-keep]:
        f.unlink()
    return out


def update_forward_metrics(db: DB) -> None:
    import json
    rows = db.query("SELECT strategy, COUNT(*) n, AVG(r_multiple) r, SUM(pnl) pnl FROM trades WHERE status='closed' "
                    "GROUP BY strategy")
    sh = {r["strategy"]: r for r in db.query("SELECT strategy, COUNT(*) n, AVG(r_multiple) r FROM shadow_trades "
                                             "WHERE status='closed' GROUP BY strategy")}
    for r in rows:
        db.execute("UPDATE strategy_status SET forward_metrics=? WHERE strategy=?",
                   (json.dumps({"paper_trades": r["n"], "paper_avg_r": r["r"], "paper_pnl": r["pnl"],
                                "shadow": sh.get(r["strategy"])}), r["strategy"]))
        # deterioration check: suspend from live selection if forward results collapse with a real sample
        if r["n"] >= 30 and (r["r"] or 0) < -0.15:
            db.execute("UPDATE strategy_status SET approved=0, status='suspended', reason=? WHERE strategy=?",
                       (f"forward paper deterioration: {r['n']} trades, avg R {r['r']:.3f}", r["strategy"]))
            db.event("warning", "strategy_suspended", f"{r['strategy']} suspended after forward deterioration")


def daytrade_forward(db: DB, data_dir: Path, today: dt.date) -> None:
    """Score the frozen day-trading rules on today's session (after the close, SIP data final). Light: ~150 API
    requests at <= 60/min (the engine shares the account's 200/min limit) and < 200 MB RAM. Never sends orders."""
    if os.environ.get("DAYTRADE_FORWARD", "true").strip().lower() in ("0", "false", "no"):
        return
    os.environ.setdefault("QT_DT_ROOT", str(data_dir / "dt"))
    os.environ.setdefault("QT_RPM", "60")
    root = Path(os.environ["QT_DT_ROOT"])
    root.mkdir(parents=True, exist_ok=True)
    ap = root / "assets.json"
    if ap.exists() and time.time() - ap.stat().st_mtime > 7 * 86400:
        ap.unlink()  # refresh the tradable list weekly
    from ..daytrade.forward import run_day
    t0 = time.time()
    res = run_day(today)
    res["seconds"] = round(time.time() - t0)
    db.kv_set("daytrade_forward_last", res)
    db.event("info", "daytrade_forward", f"day-trading forward test {res}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    s = load_settings()
    db = DB(s.db_path)
    workers = int(os.environ.get("RESEARCH_WORKERS", "1"))
    symbols = [x for x in os.environ.get("RESEARCH_SYMBOLS", "").split(",") if x] or None
    from .runner import run
    auto = os.environ.get("RESEARCH_AUTO", "false").strip().lower() in ("1", "true", "yes")
    # a new release gets fresh retries for forward-test days that failed before it (e.g. a data-request bug fixed)
    db.kv_set("daytrade_forward_days", {k: v for k, v in (db.kv_get("daytrade_forward_days") or {}).items() if v == "ok"})
    while True:
        try:
            db.heartbeat("research", "idle")
            now = now_utc()
            today = now.astimezone(ET).date()
            sess = session(today)
            last = db.kv_get("research_last_day", "")
            req = db.kv_get("research_requested")
            # WEEKLY on a non-trading day (2026-11-28): a full run takes 15+ hours on the small server and starved
            # the engine and dashboard of CPU when it ran nightly. The forward books select strategies daily.
            last_d = dt.date.fromisoformat(last) if last else dt.date(2000, 1, 1)
            # 2026-11-30: even weekly, the run swapped the 1 GB server so hard that it missed Monday's open. Scheduled
            # runs are now OFF unless RESEARCH_AUTO=true (a bigger machine); a run requested from the dashboard still runs.
            due_nightly = auto and sess is None and (today - last_d).days >= 6
            if db.kv_get("backup_last_day", "") != today.isoformat() and (sess is None or now > sess[1]):
                p = backup(db, s.data_dir)
                db.kv_set("backup_last_day", today.isoformat())
                db.event("info", "backup", f"database backup {p.name}")
            # day-trading forward test: every closed session since 2026-12-01 that has not been scored yet
            # (one per loop; catches up after a deploy or an outage). A day that errors is retried up to 3 times.
            fdone = db.kv_get("daytrade_forward_days") or {}
            d = dt.date(2026, 12, 1)
            while d <= today:
                ss = session(d)
                if ss is not None and now > ss[1] + dt.timedelta(minutes=25) and fdone.get(d.isoformat(), 0) not in ("ok",) \
                        and (not isinstance(fdone.get(d.isoformat()), int) or fdone[d.isoformat()] < 3):
                    try:
                        daytrade_forward(db, s.data_dir, d)
                        fdone[d.isoformat()] = "ok"
                    except Exception as e:  # noqa: BLE001
                        log.exception("day-trading forward test failed")
                        db.event("error", "daytrade_forward", f"{d}: {type(e).__name__}: {e}")
                        fdone[d.isoformat()] = int(fdone.get(d.isoformat()) or 0) + 1
                        db.kv_set("daytrade_forward_last", {"day": d.isoformat(), "status": f"error: {e}"[:300]})
                    db.kv_set("daytrade_forward_days", fdone)
                    break
                d += dt.timedelta(days=1)
            if due_nightly or req:
                db.heartbeat("research", "running")
                db.kv_set("research_requested", None)
                t0 = time.time()
                # a run takes hours on the small server: keep beating so the health check (6 h limit for a
                # running job) does not restart it mid-run; a run past 48 h stops beating and is restarted
                done = threading.Event()

                def beat():
                    while not done.wait(300):
                        if time.time() - t0 < 48 * 3600:
                            db.heartbeat("research", "running", {"elapsed_min": round((time.time() - t0) / 60)})
                threading.Thread(target=beat, name="research-heartbeat", daemon=True).start()
                try:
                    summ = run(workers=workers, symbols=symbols, end=today - dt.timedelta(days=1))
                finally:
                    done.set()
                update_forward_metrics(db)
                db.kv_set("research_last_day", today.isoformat())
                db.event("info", "research", f"research run {summ['run_id']} finished in {time.time() - t0:.0f}s; "
                                             f"champion: {summ['champion']}")
        except Exception as e:  # noqa: BLE001
            log.exception("research cycle failed")
            db.event("error", "research", f"{type(e).__name__}: {e}")
            db.heartbeat("research", "error", str(e)[:200])
        time.sleep(300)


if __name__ == "__main__":
    main()
