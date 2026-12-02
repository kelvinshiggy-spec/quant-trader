"""Frozen champion (2026-12-02): Improved Noise Area = published noise-area rules + 2-sigma stop + 3-sigma target +
VWAP-side entries, MNQ cost model (qt/propsys/sim.py). trade_log() replays it leg by leg in plain Python and must
match qt.propsys.sim.run_days exactly (checked in __main__)."""
from __future__ import annotations
import sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate, HS, TICK, USD, COMM

CHAMPION = dict(stop_k=2.0, tgt_k=3.0, max_ent=0, volf=False, confirm=1)


def trade_log(D, p=CHAMPION, hs=HS, tick=TICK):
    o, h, l, c, v, tp, sig = D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['sig']
    rows = []
    for i in np.where(D['ok'])[0]:
        op, prev = o[i, 0], D['prev_close'][i]
        hi_b, lo_b = max(op, prev), min(op, prev)
        cv = ctv = 0.0; vw_prev = op; orh, orl = -1e18, 1e18
        pos = 0; ent = stp = tgt = 0.0; et = 0; mae = mfe = 0.0; sig_e = 0.0
        def close(t, px, why, extra):
            nonlocal pos
            rows.append(dict(date=D['days'][i], side=pos, entry_m=et, exit_m=t, entry=ent, exit=px,
                             pnl=pos * (px - ent) - 2 * hs - extra, why=why, mae=mae, mfe=mfe, sigma=sig_e))
            pos = 0
        for t in range(390):
            if 30 <= t <= 360 and (t - 30) % 30 == 0:
                d = t - 1; px = c[i, d]
                ub = hi_b * (1 + sig[i, d]); lb = lo_b * (1 - sig[i, d]); vw = vw_prev
                if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                    close(t, o[i, t], 'signal', 0.0)
                if pos == 0:
                    s = 1 if px > ub else (-1 if px < lb else 0)
                    if s and p['confirm'] == 1 and ((s == 1 and px < vw) or (s == -1 and px > vw)):
                        s = 0
                    if s:
                        pos = s; ent = o[i, t]; et = t; mae = mfe = 0.0; sig_e = sig[i, d]
                        w = sig[i, d] * ent
                        stp = ent - s * p['stop_k'] * w if p['stop_k'] > 0 else 0.0
                        tgt = ent + s * p['tgt_k'] * w if p['tgt_k'] > 0 else 0.0
            if pos:
                if p['stop_k'] > 0 and ((pos == 1 and l[i, t] <= stp) or (pos == -1 and h[i, t] >= stp)):
                    fill = min(o[i, t], stp) if pos == 1 else max(o[i, t], stp)
                    close(t, fill, 'stop', tick)
                elif p['tgt_k'] > 0 and ((pos == 1 and h[i, t] > tgt + tick) or (pos == -1 and l[i, t] < tgt - tick)):
                    fill = max(o[i, t], tgt) if pos == 1 else min(o[i, t], tgt)
                    close(t, fill, 'target', -hs)       # limit fill: no half spread on the exit
            if pos:
                mae = min(mae, pos * ((l[i, t] if pos == 1 else h[i, t]) - ent))
                mfe = max(mfe, pos * ((h[i, t] if pos == 1 else l[i, t]) - ent))
            cv += v[i, t]; ctv += tp[i, t] * v[i, t]
            vw_prev = ctv / cv if cv > 0 else c[i, t]
            if t < 30:
                orh = max(orh, h[i, t]); orl = min(orl, l[i, t])
        if pos:
            close(389, c[i, 389], 'close', 0.0)
    T = pd.DataFrame(rows)
    T['usd'] = T['pnl'] * USD - COMM
    return T


if __name__ == '__main__':
    D = load('QQQ')
    T = trade_log(D)
    S = simulate(D, CHAMPION)
    a = T.groupby('date')['pnl'].sum()
    b = S.set_index('date')['pnl']; b = b[b != 0]
    print('legs', len(T), 'days', len(a), 'max diff', float((a - b.reindex(a.index)).abs().max()))
    T.to_parquet('data/fl/champion_trades.parquet')
