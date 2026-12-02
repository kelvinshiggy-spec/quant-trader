"""VWAP-band z-score mean reversion (see PROTOCOL.md). Same per-day outputs as qt/propsys/sim.py."""
from __future__ import annotations
import itertools, sys
import numpy as np, pandas as pd
from numba import njit
sys.path.insert(0, '.')
from qt.propsys.sim import load

INST = {  # proxy -> (micro, $ per 1.00 proxy, half tick in proxy $, tick in proxy $)
    'QQQ': ('MNQ', 82.0, 0.125 / 41.0, 0.25 / 41.0),
    'SPY': ('MES', 50.0, 0.125 / 10.0, 0.25 / 10.0),
    'GLD': ('MGC', 109.0, 0.05 / 10.9, 0.10 / 10.9),
}
COMM = 1.24


@njit(cache=True)
def run_days(o, h, l, c, v, tp, sig, pc, ok, volpct, z_in, z_out, k_stop, regime, t0, t1, volf, volu, hs, tick):
    n = o.shape[0]
    pnl = np.zeros(n); worst = np.zeros(n); best = np.zeros(n); legs = np.zeros(n, np.int64); stops = np.zeros(n, np.int64)
    for i in range(n):
        if not ok[i]:
            continue
        if volf and not (volpct[i] < 0.5):
            continue
        hi_b = max(o[i, 0], pc[i]); lo_b = min(o[i, 0], pc[i])
        cv = 0.0; cpv = 0.0; cp2 = 0.0
        pos = 0; ent = 0.0; stp = 0.0; nent = 0; real = 0.0; wmin = 0.0; wmax = 0.0
        sd_e = 0.0
        pend = 0  # 0 nothing, 1 enter long, -1 enter short, 9 exit  (executed at next open)
        for t in range(386):
            if pend != 0:
                if pend == 9:
                    real += pos * (o[i, t] - ent) - hs; pos = 0
                else:
                    pos = pend; ent = o[i, t]; real -= hs; nent += 1; legs[i] += 1
                    stp = ent - pos * k_stop * sd_e
                pend = 0
            if pos != 0 and ((pos == 1 and l[i, t] <= stp) or (pos == -1 and h[i, t] >= stp)):
                fill = min(o[i, t], stp) if pos == 1 else max(o[i, t], stp)
                real += pos * (fill - ent) - hs - tick; pos = 0; stops[i] += 1
            cv += v[i, t]; cpv += tp[i, t] * v[i, t]; cp2 += tp[i, t] * tp[i, t] * v[i, t]
            if pos != 0:
                adv = l[i, t] if pos == 1 else h[i, t]
                fav = h[i, t] if pos == 1 else l[i, t]
                wmin = min(wmin, real + pos * (adv - ent) - hs); wmax = max(wmax, real + pos * (fav - ent) - hs)
            else:
                wmin = min(wmin, real); wmax = max(wmax, real)
            if t == 385:
                break
            if (t + 1) % 5 != 0 or cv <= 0:
                continue
            vw = cpv / cv
            var = cp2 / cv - vw * vw
            if var <= 0:
                continue
            sd = np.sqrt(var)
            z = (c[i, t] - vw) / sd
            if pos != 0:
                if (pos == 1 and z >= -z_out) or (pos == -1 and z <= z_out):
                    pend = 9
                continue
            if t < t0 or t > t1 or nent >= 3:
                continue
            s = 1 if z <= -z_in else (-1 if z >= z_in else 0)
            if s == 0:
                continue
            if regime:
                ub = hi_b * (1 + sig[i, t]); lb = lo_b * (1 - sig[i, t])
                if c[i, t] > ub or c[i, t] < lb:
                    continue
            if volu:
                v5 = v[i, t] + v[i, t - 1] + v[i, t - 2] + v[i, t - 3] + v[i, t - 4]
                if v5 > 2.0 * cv / (t + 1) * 5:
                    continue
            pend = s; sd_e = sd
        if pos != 0:
            real += pos * (c[i, 385] - ent) - hs
        pnl[i] = real; worst[i] = min(wmin, real); best[i] = max(wmax, real)
    return pnl, worst, best, legs, stops


GRID = dict(z_in=[2.0, 2.5, 3.0], z_out=[0.0, 0.5], k_stop=[1.0, 2.0], regime=[False, True],
            tod=[(29, 359), (59, 299)], volf=[False, True], volu=[False, True])


def variants():
    for vals in itertools.product(*GRID.values()):
        yield dict(zip(GRID, vals))


def name(p):
    return (f"z{p['z_in']:g}_out{p['z_out']:g}_stop{p['k_stop']:g}_reg{int(p['regime'])}_tod{'all' if p['tod'][0] == 29 else 'mid'}"
            f"_vol{int(p['volf'])}_volu{int(p['volu'])}")


def simulate(D, p, sym):
    _, _, hs, tick = INST[sym]
    r = run_days(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['sig'], D['prev_close'], D['ok'], D['volpct'],
                 p['z_in'], p['z_out'], p['k_stop'], p['regime'], p['tod'][0], p['tod'][1], p['volf'], p['volu'], hs, tick)
    out = pd.DataFrame(dict(date=D['days'], pnl=r[0], worst=r[1], best=r[2], legs=r[3], stops=r[4]))
    return out[D['ok']].reset_index(drop=True)
