"""Frozen champion with QQQ signals and ACTUAL MNQ execution prices (item 3), the way the IBKR bot trades:
decisions at HH:00/HH:30 from QQQ 1-minute bars (Alpaca SIP), market fills at the next minute's MNQ open, stop and
target as the same band percentages applied to the MNQ fill and watched on MNQ highs/lows, signal exits at the MNQ
open, flat at 15:59 ET on the MNQ close. Costs: half a tick on market orders, one more tick on stops, $1.24 round
trip commission, $2 per MNQ point. Rules are the frozen CHAMPION (unchanged).

  python -m qt.weekend.hybrid <mnq_1m.parquet> [label]

MNQ source today: Yahoo MNQ=F 1-minute (unofficial, ~30 days). Swap in IBKR MNQ bars when they are retrievable.
"""
from __future__ import annotations
import glob, json, sys
import numpy as np
import pandas as pd
from qt.core import noise_area as na
from qt.weekend.replay import day_arrays, champion

TICK, PT, COMM = 0.25, 2.0, 1.24


def hybrid_day(Aq, vq, sig, prev_close, Am):
    o, h, l, c = Aq[:, 0], Aq[:, 1], Aq[:, 2], Aq[:, 3]
    mo, mh, ml, mc = Am[:, 0], Am[:, 1], Am[:, 2], Am[:, 3]
    tp = (h + l + c) / 3
    P = na.CHAMPION
    hi_b, lo_b = max(o[0], prev_close), min(o[0], prev_close)
    cv = ctv = 0.0
    vw_prev = o[0]
    pos, ent, et, stp, tgt = 0, 0.0, 0, 0.0, 0.0
    out = []

    def close(t, px, how):
        out.append(dict(side=pos, entry_m=et, exit_m=t, entry=ent, exit=px, how=how,
                        usd=(pos * (px - ent) - (TICK if how == "stop" else 0.0) - (0.0 if how == "target" else TICK / 2)
                             - TICK / 2) * PT - COMM))

    for t in range(390):
        if 30 <= t <= 360 and (t - 30) % 30 == 0:
            d = t - 1
            px = c[d]
            ub, lb = hi_b * (1 + sig[d]), lo_b * (1 - sig[d])
            vw = vw_prev
            if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                close(t, mo[t], "signal"); pos = 0
            if pos == 0:
                s = 1 if px > ub else (-1 if px < lb else 0)
                if s and ((s == 1 and px < vw) or (s == -1 and px > vw)):
                    s = 0
                if s:
                    pos, ent, et = s, mo[t], t
                    w = sig[d] * ent
                    stp = round((ent - s * P["stop_k"] * w) / TICK) * TICK
                    tgt = round((ent + s * P["tgt_k"] * w) / TICK) * TICK
        if pos:
            if (pos == 1 and ml[t] <= stp) or (pos == -1 and mh[t] >= stp):
                close(t, min(mo[t], stp) if pos == 1 else max(mo[t], stp), "stop"); pos = 0
            elif (pos == 1 and mh[t] > tgt) or (pos == -1 and ml[t] < tgt):
                close(t, max(mo[t], tgt) if pos == 1 else min(mo[t], tgt), "target"); pos = 0
        cv += vq[t]; ctv += tp[t] * vq[t]
        vw_prev = ctv / cv if cv > 0 else c[t]
    if pos:
        close(389, mc[389], "eod")
    return out


def main(mnq_path, label="yahoo"):
    q = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob("data-local/weekend/bars/alpaca/QQQ/1m_*.parquet"))])
    dq, _ = day_arrays(q, 570)
    m = pd.read_parquet(mnq_path).dropna(subset=["o", "h", "l", "c"])
    m["v"] = m["v"].fillna(0)
    dm, _ = day_arrays(m, 570, min_bars=380)
    M = {d: A for d, A, _ in dm}
    C = np.array([x[1][:, 3] for x in dq]); O0 = np.array([x[1][0, 0] for x in dq])
    rows, comp = [], []
    for i, (d, Aq, vq) in enumerate(dq):
        if d not in M or i < na.LOOKBACK:
            continue
        sig = na.sigma_curve(C[i - na.LOOKBACK:i], O0[i - na.LOOKBACK:i])
        prev = dq[i - 1][1][-1, 3]
        H = hybrid_day(Aq, vq, sig, prev, M[d])
        Q = champion(Aq, vq, sig, prev, True)
        hs, tick = 0.125 / 41, 0.25 / 41
        q_usd = sum((s * (x - e) - 2 * hs - (tick if how == "stop" else 0) + (hs if how == "target" else 0)) * 82 - 1.24
                    for s, e, x, r, j, xj, how in Q)
        for r in H:
            r["date"] = d
        rows += H
        comp.append(dict(date=str(d), qqq_proxy_trades=len(Q), mnq_trades=len(H),
                         same_entries=sorted((j, s) for s, e, x, r, j, xj, how in Q) == sorted((r["entry_m"], r["side"]) for r in H),
                         qqq_proxy_usd=round(q_usd, 2), mnq_actual_usd=round(sum(r["usd"] for r in H), 2)))
    T, Cmp = pd.DataFrame(rows), pd.DataFrame(comp)
    T.to_csv(f"data-local/weekend/results/hybrid_{label}_trades.csv", index=False)
    Cmp.to_csv(f"data-local/weekend/results/hybrid_{label}_vs_proxy.csv", index=False)
    s = dict(source=label, sessions=len(Cmp), first=Cmp.date.min() if len(Cmp) else None, last=Cmp.date.max() if len(Cmp) else None,
             mnq_trades=len(T), mnq_net_usd=round(float(T.usd.sum()), 0) if len(T) else 0,
             mnq_win_rate=round(float((T.usd > 0).mean()), 3) if len(T) else None,
             proxy_trades=int(Cmp.qqq_proxy_trades.sum()), proxy_net_usd=round(float(Cmp.qqq_proxy_usd.sum()), 0),
             days_same_entries=int(Cmp.same_entries.sum()),
             daily_corr=round(float(Cmp[["qqq_proxy_usd", "mnq_actual_usd"]].corr().iloc[0, 1]), 3) if len(Cmp) > 3 else None)
    print(json.dumps(s))
    print(Cmp.to_string())
    return s


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "yahoo")
