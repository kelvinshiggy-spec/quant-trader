"""Matched-random benchmark for ORB cells (protocol T1 stage 2) and a bracket re-simulator.

The engine's own 'rand' switch flips a stop-order breakout to the other side at a price that never traded, so it is
not a fair benchmark (Dec 6 note). Here every trade of a cell keeps its session, entry minute, entry price, stop
distance, R target and exit management; only the direction is a coin flip. The real trades are re-simulated with the
SAME bracket code (from the bar after entry; stop checked before target; session-end / time exit at the bar open),
so actual and random are scored identically."""
from __future__ import annotations

import numpy as np
from numba import njit


@njit(cache=True)
def bracket(o, h, l, c, sess, eb, ent, side, risk, rr, be_k, trail_k, tex, partial, hs, tick):
    """Returns per-trade P&L in price units (after exit half spread / stop slip; entry costs are inside ent) and MAE."""
    n = len(sess)
    L = o.shape[1]
    out = np.zeros(n); mae_o = np.zeros(n)
    for j in range(n):
        i = sess[j]; s = side[j]; e = ent[j]; r = risk[j]
        stp = e - s * r
        tgt = e + s * rr * r if rr > 0 else 0.0
        part = e + s * partial * r if partial > 0 else 0.0
        acc = 0.0; q = 1.0; done = False; fav = 0.0; mae = 0.0
        res = np.nan
        for t in range(eb[j] + 1, L):
            if t >= tex:
                res = acc + q * (s * (o[i, t] - e) - hs); break
            if (s == 1 and l[i, t] <= stp) or (s == -1 and h[i, t] >= stp):
                fill = min(o[i, t], stp) if s == 1 else max(o[i, t], stp)
                mae = min(mae, s * ((l[i, t] if s == 1 else h[i, t]) - e))
                res = acc + q * (s * (fill - e) - hs - tick); break
            if part != 0.0 and not done and ((s == 1 and h[i, t] > part + tick) or (s == -1 and l[i, t] < part - tick)):
                fill = max(o[i, t], part) if s == 1 else min(o[i, t], part)
                acc += 0.5 * s * (fill - e); q = 0.5; done = True
                stp = max(stp, e) if s == 1 else min(stp, e)
            if tgt != 0.0 and ((s == 1 and h[i, t] > tgt + tick) or (s == -1 and l[i, t] < tgt - tick)):
                fill = max(o[i, t], tgt) if s == 1 else min(o[i, t], tgt)
                res = acc + q * s * (fill - e); break
            mae = min(mae, s * ((l[i, t] if s == 1 else h[i, t]) - e))
            fav = max(fav, s * ((h[i, t] if s == 1 else l[i, t]) - e))
            if be_k > 0 and fav >= be_k * r:
                stp = max(stp, e) if s == 1 else min(stp, e)
            if trail_k > 0:
                ts = e + s * (fav - trail_k * r)
                stp = max(stp, ts) if s == 1 else min(stp, ts)
        if np.isnan(res):
            res = acc + q * (s * (c[i, L - 1] - e) - hs)
        out[j] = res; mae_o[j] = mae
    return out, mae_o


def to_R(pnl, ent, risk, usd, last, comm):
    sc = last / ent
    u = pnl * usd * sc - comm
    ru = risk * usd * sc + comm
    return u / ru, u


def matched_random(D, X, rr, exit_kw, hs, tick, usd, comm, runs=500, seed=11, mask=None):
    """X: trades (sess, eb, entry, side, risk). Returns (actual re-simulated mean R, random mean R array, p-value)."""
    if mask is not None:
        X = X[mask]
    sess = X['sess'].to_numpy(np.int64); eb = X['eb'].to_numpy(np.int64); ent = X['entry'].to_numpy(float)
    side = X['side'].to_numpy(np.int64); risk = X['risk'].to_numpy(float)
    be_k = exit_kw.get('be_k', 0.0); tr = exit_kw.get('trail_k', 0.0); tex = exit_kw.get('tex', 10 ** 6)
    pa = exit_kw.get('partial', 0.0)
    last = float(D['c'][-1, -1])
    a, _ = bracket(D['o'], D['h'], D['l'], D['c'], sess, eb, ent, side, risk, rr, be_k, tr, tex, pa, hs, tick)
    ra, _ = to_R(a, ent, risk, usd, last, comm)
    rng = np.random.default_rng(seed)
    means = np.empty(runs)
    for k in range(runs):
        sd = np.where(rng.random(len(side)) < 0.5, 1, -1).astype(np.int64)
        b, _ = bracket(D['o'], D['h'], D['l'], D['c'], sess, eb, ent, sd, risk, rr, be_k, tr, tex, pa, hs, tick)
        means[k] = np.nanmean(to_R(b, ent, risk, usd, last, comm)[0])
    act = float(np.nanmean(ra))
    return act, means, float((means >= act).mean())
