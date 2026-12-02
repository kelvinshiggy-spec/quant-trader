"""Minute-level replay of the noise-area variants on QQQ bars with an MNQ cost model (see PROTOCOL.md)."""
from __future__ import annotations
import itertools, sys
import numpy as np, pandas as pd
from numba import njit
sys.path.insert(0, '.')
from qt.core import noise_area as na

HS = 0.125 / 41.0            # half an MNQ/NQ tick in QQQ dollars
TICK = 0.25 / 41.0
USD = 82.0                   # $ per 1.00 QQQ per MNQ
COMM = 1.24


def load(sym='QQQ'):
    df = pd.read_parquet(f'data/fl/{sym}.parquet')
    et = df['t'].dt.tz_convert('America/New_York')
    b = df.assign(date=et.dt.date, m=et.dt.hour * 60 + et.dt.minute - 570, tp=(df['h'] + df['l'] + df['c']) / 3)
    b = b[(b['m'] >= 0) & (b['m'] < 390)]
    P = {k: b.pivot_table(index='date', columns='m', values=k).reindex(columns=range(390)) for k in ('o', 'h', 'l', 'c', 'v', 'tp')}
    last = P['c'].notna().to_numpy()[:, ::-1].argmax(1)
    full = (389 - last) >= 385
    P['c'] = P['c'].ffill(axis=1).bfill(axis=1)
    for k in ('o', 'h', 'l', 'tp'):
        P[k] = P[k].fillna(P['c'])
    P['v'] = P['v'].fillna(0)
    days = np.array(P['c'].index)
    M = {k: v.to_numpy() for k, v in P.items()}
    n = len(days)
    sig = np.full((n, 390), np.nan)
    for i in range(14, n):
        sig[i] = na.sigma_curve(M['c'][i - 14:i], M['o'][i - 14:i, 0])
    lvl = pd.Series(sig[:, 389])
    pct = lvl.rolling(252, min_periods=120).apply(lambda x: (x[:-1] < x[-1]).mean() if len(x) > 1 else np.nan, raw=True)
    pc = np.r_[np.nan, M['c'][:-1, 389]]
    ok = full & ~np.isnan(sig[:, 0]) & ~np.isnan(pc)
    return dict(days=days, sig=sig, volpct=pct.to_numpy(), prev_close=pc, ok=ok, **M)


@njit(cache=True)
def run_days(o, h, l, c, v, tp, sig, pc, ok, volpct, stop_k, tgt_k, max_ent, volf, confirm, hs, tick, cut_k, dsig):
    n = o.shape[0]
    pnl = np.zeros(n); worst = np.zeros(n); best = np.zeros(n); legs = np.zeros(n, np.int64)
    stops = np.zeros(n, np.int64)
    for i in range(n):
        if not ok[i]:
            continue
        op = o[i, 0]; prev = pc[i]
        hi_b = max(op, prev); lo_b = min(op, prev)
        skip = volf and not (volpct[i] >= 0.33)
        cv = 0.0; ctv = 0.0
        orh = -1e18; orl = 1e18
        pos = 0; ent = 0.0; stp = 0.0; tgt = 0.0; nent = 0
        real = 0.0; wmin = 0.0; wmax = 0.0
        vw_prev = op
        for t in range(390):
            # execute decision taken at the close of t-1 (HH:00/HH:30 checks)
            if t >= 30 and t <= 360 and (t - 30) % 30 == 0:
                d = t - 1
                px = c[i, d]
                ub = hi_b * (1 + sig[i, d]); lb = lo_b * (1 - sig[i, d])
                vw = vw_prev
                if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                    real += pos * (o[i, t] - ent) - hs
                    pos = 0
                if pos == 0 and not skip and (max_ent == 0 or nent < max_ent) and not (cut_k > 0 and real <= -cut_k * dsig[i]):
                    s = 1 if px > ub else (-1 if px < lb else 0)
                    if s != 0 and confirm == 1 and ((s == 1 and px < vw) or (s == -1 and px > vw)):
                        s = 0
                    if s != 0 and confirm == 2 and ((s == 1 and px <= orh) or (s == -1 and px >= orl)):
                        s = 0
                    if s != 0:
                        pos = s; ent = o[i, t]; real -= hs; nent += 1; legs[i] += 1
                        w = sig[i, d] * ent
                        stp = ent - s * stop_k * w if stop_k > 0 else 0.0
                        tgt = ent + s * tgt_k * w if tgt_k > 0 else 0.0
            # intrabar stop / target (stop first)
            if pos != 0:
                if stop_k > 0 and ((pos == 1 and l[i, t] <= stp) or (pos == -1 and h[i, t] >= stp)):
                    fill = min(o[i, t], stp) if pos == 1 else max(o[i, t], stp)
                    real += pos * (fill - ent) - hs - tick
                    pos = 0; stops[i] += 1
                elif tgt_k > 0 and ((pos == 1 and h[i, t] > tgt + tick) or (pos == -1 and l[i, t] < tgt - tick)):
                    fill = max(o[i, t], tgt) if pos == 1 else min(o[i, t], tgt)
                    real += pos * (fill - ent)
                    pos = 0
            if pos != 0:
                adv = l[i, t] if pos == 1 else h[i, t]
                fav = h[i, t] if pos == 1 else l[i, t]
                wmin = min(wmin, real + pos * (adv - ent) - hs)
                wmax = max(wmax, real + pos * (fav - ent) - hs)
            else:
                wmin = min(wmin, real); wmax = max(wmax, real)
            cv += v[i, t]; ctv += tp[i, t] * v[i, t]
            vw_prev = ctv / cv if cv > 0 else c[i, t]
            if t < 30:
                orh = max(orh, h[i, t]); orl = min(orl, l[i, t])
        if pos != 0:
            real += pos * (c[i, 389] - ent) - hs
        pnl[i] = real; worst[i] = min(wmin, real); best[i] = max(wmax, real)
    return pnl, worst, best, legs, stops


GRID = dict(stop_k=[0.0, 1.0, 2.0], tgt_k=[0.0, 3.0], max_ent=[0, 1, 2], volf=[False, True], confirm=[0, 1, 2])


def variants():
    keys = list(GRID)
    for vals in itertools.product(*GRID.values()):
        yield dict(zip(keys, vals))


def name(p):
    return f"stop{p['stop_k']:g}_tgt{p['tgt_k']:g}_ent{p['max_ent']}_vol{int(p['volf'])}_conf{['none','vwap','orb'][p['confirm']]}"


def simulate(D, p, hs=HS, tick=TICK, cut_k=0.0):
    """cut_k > 0: no new entries once the day's realised P&L <= -cut_k x the trailing-20-traded-day std of the
    variant's own daily P&L (causal, from a first pass without the cut)."""
    dsig = np.full(len(D['days']), np.inf)
    if cut_k > 0:
        S0 = simulate(D, p, hs, tick)
        tr = S0[S0['legs'] > 0]
        sd = tr.set_index('date')['pnl'].rolling(20, min_periods=10).std().shift(1)
        m = pd.Series(sd).reindex(D['days']).ffill().to_numpy()
        dsig = np.where(np.isnan(m), np.inf, m)
    r = run_days(D['o'], D['h'], D['l'], D['c'], D['v'], D['tp'], D['sig'], D['prev_close'], D['ok'], D['volpct'],
                 p['stop_k'], p['tgt_k'], p['max_ent'], p['volf'], p['confirm'], hs, tick, cut_k, dsig)
    out = pd.DataFrame(dict(date=D['days'], pnl=r[0], worst=r[1], best=r[2], legs=r[3], stops=r[4]))
    out = out[D['ok']].reset_index(drop=True)
    return out
