"""Weekend rehearsal: replays real past sessions minute by minute through the FULL live pipeline
(qt/core/runner.NoiseRunner -> risk sizing -> futures adapter) on the simulated futures broker, with the clock
moving forward one bar at a time so the runner can only see what it would have seen live.

    python -m qt.ibkr.rehearsal QQQ_1MIN.parquet [days=10]

MNQ price = QQQ price x NQ_PER_QQQ (the same ~41x ratio the backtests used); the simulated broker fills market orders
at the bar's price and triggers the OCA stop/target on each bar's high/low, the 3:59 PM ET leg on the clock.
Frozen strategy, no parameter changes. Output: per-day trades + comparison with the backtest trade log."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pandas as pd

from ..core.execution import SimFuturesAdapter
from ..core.runner import NoiseRunner, RunnerCfg, session_times, ET
from ..db import DB

NQ_PER_QQQ = 41.0


def rehearse(df: pd.DataFrame, days: list, db_path: str, orders: bool = True):
    df = df.sort_values("t").reset_index(drop=True)
    sim = SimFuturesAdapter(price=float(df["c"].iloc[0]) * NQ_PER_QQQ)
    db = DB(db_path)
    now = {"t": None}

    def bars(start, end):        # never returns a bar that had not closed by the simulated clock
        cut = min(pd.Timestamp(end), pd.Timestamp(now["t"]) - pd.Timedelta(minutes=1))
        return df[(df["t"] >= pd.Timestamp(start)) & (df["t"] < cut)]

    events = []
    r = NoiseRunner(RunnerCfg(orders=orders), sim, db, bars, clock=lambda: now["t"],
                    notify=lambda k, t: events.append((k, t)))
    for day in days:
        s = session_times(day)
        if s is None:
            continue
        o, c = s
        b = df[(df["t"] >= pd.Timestamp(o)) & (df["t"] < pd.Timestamp(c))].set_index("t")
        t = o + dt.timedelta(minutes=1)
        while t <= c + dt.timedelta(minutes=3):
            prev = pd.Timestamp(t) - pd.Timedelta(minutes=1)
            if prev in b.index:          # the bar that just closed moves the simulated MNQ price
                row = b.loc[prev]
                for px in (row["o"], row["h"], row["l"], row["c"]) if row["c"] >= row["o"] else (row["o"], row["l"], row["h"], row["c"]):
                    sim.tick_to(float(px) * NQ_PER_QQQ)
            sim.clock_to(t)
            now["t"] = t
            for sec in (5, 35):          # the live loop runs every few seconds; two steps per minute is enough here
                now["t"] = t + dt.timedelta(seconds=sec)
                r.step()
            sim.fill_pending()
            t += dt.timedelta(minutes=1)
    st = r.load()
    return db.kv_get("ibkr_noise_trades") or [], st, events, sim


def main():  # pragma: no cover
    src, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 10
    df = pd.read_parquet(src)
    df["t"] = pd.to_datetime(df["t"], utc=True)
    all_days = sorted({d for d in df["t"].dt.tz_convert(ET).dt.date.unique()})
    days = [d for d in all_days if session_times(d)][-n:]
    out = Path(src).with_suffix(".rehearsal.db")
    out.unlink(missing_ok=True)
    trades, st, ev, sim = rehearse(df, days, str(out))
    for tr in trades:
        print(tr)
    print("orders", len(sim.orders), "final position", sim.position(), "events", len(ev))


if __name__ == "__main__":
    main()
