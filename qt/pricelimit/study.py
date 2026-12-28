"""How often would the CME price-limit check have triggered, and what would it have done to the frozen Noise trades?

Data: QQQ 1-minute SIP bars (Alpaca, free), 2016-01-04 .. 2026-12-24, regular hours, as the MNQ proxy used in every study
(1 MNQ = 82 QQQ shares; dollars also shown at today's price level). Move = price / previous session's last RTH price
- 1, the closest free stand-in for CME's 3:00 PM CT reference price. The strategy is replayed unchanged
(qt/master/champion.py rules and costs); variants only add the check:

  off     the bot as it trades today
  simple  (built in qt/topstep) no new trade at -4.5% or lower, an open trade is closed at -4.75% or lower
  strict  only the literal 2% bands above the next CME level: -5..-7, -11..-13, -18..-20 (only the last from 2:25 PM CT)

Exits fill at the next minute's open. No parameter was fitted: 7/13/20% are CME's, 2% is Topstep's, the 0.25/0.5
margins were fixed before the run. python -m qt.pricelimit.study BARS.parquet [champion_trades.csv]"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from ..core import noise_area as na

HS, TICK, USD, COMM = 0.125 / 41, 0.25 / 41, 82.0, 1.24
ENTRY, EXIT = -0.045, -0.0475
LATE = 355                                    # minute 355 = 15:25 ET = 2:25 PM CT


def in_strict(mv, low_so_far, t, pad=0.0):
    for lim in ((0.20,) if t >= LATE else (0.07, 0.13, 0.20)):
        if low_so_far > -lim:                 # first level not reached yet = the active limit
            return mv <= -(lim - 0.02) + pad
    return True


def replay(M, mode):
    o, h, l, c, v, tp, full, days = (M[k] for k in ("o", "h", "l", "c", "v", "tp", "full", "days"))
    rows, ev = [], []
    for i in range(na.LOOKBACK, len(days)):
        if not full[i]:
            continue
        ref = c[i - 1, 389]
        sig = na.sigma_curve(c[i - 14:i], o[i - 14:i, 0])
        ub, lb = na.bands(o[i, 0], ref, sig)
        vw = np.cumsum(tp[i] * v[i]) / np.maximum(np.cumsum(v[i]), 1)
        pos, ent, et, stp, tgt = 0, 0.0, 0, 0.0, 0.0

        def close(t, px, why, extra=0.0):
            nonlocal pos
            rows.append(dict(date=str(days[i]), side=pos, entry_m=et, exit_m=t, entry=ent, exit=px, why=why, ref=ref,
                             usd=(pos * (px - ent) - 2 * HS - extra) * USD - COMM))
            pos = 0
        low = 0.0
        for t in range(390):
            if t - 1 in na.CHECKS:
                d = t - 1
                ex, new = na.decide(pos, c[i, d], ub[d], lb[d], vw[d], vwap_confirm=True)
                if ex:
                    close(t, o[i, t], "signal")
                if pos == 0 and new:
                    mv = o[i, t] / ref - 1
                    bad = mv <= ENTRY if mode == "simple" else (in_strict(mv, low, t, 0.005) if mode == "strict" else False)
                    if bad:
                        ev.append(dict(date=str(days[i]), m=t, what="entry blocked", side=new, move=mv))
                    else:
                        pos, ent, et = new, o[i, t], t
                        stp, tgt = na.brackets(new, ent, sig[d])
            if pos:
                if (l[i, t] <= stp) if pos > 0 else (h[i, t] >= stp):
                    close(t, min(o[i, t], stp) if pos > 0 else max(o[i, t], stp), "stop", TICK)
                elif (h[i, t] > tgt + TICK) if pos > 0 else (l[i, t] < tgt - TICK):
                    close(t, max(o[i, t], tgt) if pos > 0 else min(o[i, t], tgt), "target", -HS)
            mv = l[i, t] / ref - 1
            if pos and mode != "off" and t < 389:
                if (mv <= EXIT) if mode == "simple" else in_strict(mv, low, t, 0.0025):
                    ev.append(dict(date=str(days[i]), m=t + 1, what="trade closed", side=pos, move=o[i, t + 1] / ref - 1))
                    close(t + 1, o[i, t + 1], "price limit")
            low = min(low, mv)
        if pos:
            close(389, c[i, 389], "close")
    return pd.DataFrame(rows), pd.DataFrame(ev)


def main():
    df = pd.read_parquet(sys.argv[1])
    days, M, full = na.minute_matrix(df)
    for k in ("h", "l"):
        et = df["t"].dt.tz_convert("America/New_York")
        P = df.assign(date=et.dt.date, m=et.dt.hour * 60 + et.dt.minute - 570).pivot_table(index="date", columns="m", values=k)
        P = P.reindex(columns=range(390)).to_numpy()
        M[k] = np.where(np.isnan(P), M["c"], P)
    M.update(days=days, full=full)
    now = float(M["c"][-1, 389])
    res, T = {"sessions": int(full[14:].sum()), "from": str(days[14]), "to": str(days[-1])}, {}
    if len(sys.argv) > 2:
        ref = pd.read_csv(sys.argv[2])
    for mode in ("off", "simple", "strict"):
        t, ev = replay(M, mode)
        t["usd_today"] = t.usd * now / t.ref
        T[mode] = t
        d = t.groupby("date").usd_today.sum()
        eq = d.cumsum()
        res[mode] = dict(trades=len(t), usd=round(t.usd.sum()), usd_today=round(t.usd_today.sum()),
                         worst_day_today=round(d.min()), max_dd_today=round((eq.cummax() - eq).max()),
                         events=len(ev), event_days=int(ev.date.nunique()) if len(ev) else 0,
                         blocked=int((ev.what == "entry blocked").sum()) if len(ev) else 0,
                         closed=int((ev.what == "trade closed").sum()) if len(ev) else 0)
        if mode != "off":
            b = T["off"].groupby("date").usd_today.sum()
            x = pd.DataFrame({"off": b, "with_check": d}).fillna(0)
            x = x[x.index.isin(ev.date)]
            x["diff"] = x.with_check - x.off
            res[mode]["by_day"] = {k: {a: round(w) for a, w in r.items()} for k, r in x.to_dict("index").items()}
            res[mode]["events_list"] = [{**r, "move": round(r["move"], 4), "side": int(r["side"])} for r in ev.to_dict("records")]
    o = T["off"]
    if len(sys.argv) > 2:
        a, b = ref[ref.date <= "2026-12-04"], o[(o.date >= ref.date.min()) & (o.date <= "2026-12-04")]
        res["check_vs_champion_csv"] = dict(csv_legs=len(a), csv_usd=round(a.pnl_usd.sum()), replay_legs=len(b), replay_usd=round(b.usd.sum()))
    # how long did today's bot (no check) hold inside Topstep's real zone (within 2% of the active limit)?
    held = []
    idx = {str(x): i for i, x in enumerate(days)}
    for r in o.itertuples():
        i = idx[r.date]
        lo = np.minimum.accumulate(np.r_[0.0, M["l"][i, :389] / r.ref - 1])
        n = sum(in_strict(M["l"][i, m] / r.ref - 1, lo[m], m) for m in range(r.entry_m, r.exit_m))
        if n:
            held.append(dict(date=r.date, side=int(r.side), minutes=int(n), usd_today=round(r.usd_today)))
    res["held_in_zone_without_check"] = held
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
