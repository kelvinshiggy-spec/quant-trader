"""Numba kernels for the complementary-strategy study (qt/complement/PROTOCOL.md section 2).

All matrices are in RETURNS space: every session's o/h/l/c/tp are divided by that session's open, prev_ref and ATR
likewise, so P&L x today's contract notional = $ per micro at today's value. Timing conventions match
qt/masterbot/engine.py: a decision at bar t uses bars < t and fills at the open of bar t (+ delay bars); market fills
pay half a tick (hs); stop fills pay hs + one tick; a target needs a one-tick trade-through; stop checked before target.

Output rows (NF fields, same layout as the master engine): session, side, entry bar, exit bar, entry, exit, initial risk,
net P&L per unit (after spread costs, before commission), MAE, MFE, exit reason (0 signal, 1 stop, 2 target,
3 session end, 4 time exit), signal strength (in band widths; used by the multi-market scanner)."""
from __future__ import annotations

import numpy as np
from numba import njit

NF = 12
F_SESS, F_SIDE, F_EB, F_XB, F_EP, F_XP, F_RISK, F_PNL, F_MAE, F_MFE, F_WHY, F_STR = range(NF)


@njit(cache=True)
def _manage(o, h, l, c, i, t0, L, side, ent, stp, tgt, tex, hs, tick):
    """Hold from bar t0 (inclusive) with a stop and optional target (tgt=0: none) until bar tex (exit at its open)
    or the session end. Returns (exit bar, exit price, pnl, mae, mfe, why)."""
    mae = 0.0; mfe = 0.0
    for t in range(t0, L):
        if t >= tex:
            px = o[i, t]
            return t, px, side * (px - ent) - 2 * hs, mae, mfe, 4
        if (side == 1 and l[i, t] <= stp) or (side == -1 and h[i, t] >= stp):
            fill = min(o[i, t], stp) if side == 1 else max(o[i, t], stp)
            mae = min(mae, side * ((l[i, t] if side == 1 else h[i, t]) - ent))
            return t, fill, side * (fill - ent) - 2 * hs - tick, mae, mfe, 1
        if tgt != 0.0 and ((side == 1 and h[i, t] > tgt + tick) or (side == -1 and l[i, t] < tgt - tick)):
            fill = max(o[i, t], tgt) if side == 1 else min(o[i, t], tgt)
            mfe = max(mfe, side * ((h[i, t] if side == 1 else l[i, t]) - ent))
            return t, fill, side * (fill - ent) - hs, mae, mfe, 2
        mae = min(mae, side * ((l[i, t] if side == 1 else h[i, t]) - ent))
        mfe = max(mfe, side * ((h[i, t] if side == 1 else l[i, t]) - ent))
    px = c[i, L - 1]
    return L - 1, px, side * (px - ent) - 2 * hs, mae, mfe, 3


@njit(cache=True)
def _put(out, k, i, side, eb, xb, ent, xp, risk, pnl, mae, mfe, why, strength):
    out[k, F_SESS] = i; out[k, F_SIDE] = side; out[k, F_EB] = eb; out[k, F_XB] = xb; out[k, F_EP] = ent
    out[k, F_XP] = xp; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae; out[k, F_MFE] = mfe
    out[k, F_WHY] = why; out[k, F_STR] = strength


@njit(cache=True)
def range_fade(o, h, l, c, v, tp, sig, pref, ok, start, z, stop_x, last, tex, delay, hs, tick, rand, seed):
    """R family: fade toward VWAP while the day has stayed inside the noise area at every 30-min check so far."""
    np.random.seed(seed)
    n, L = o.shape
    out = np.full((n, NF), np.nan); k = 0
    for i in range(n):
        if not ok[i]:
            continue
        op = o[i, 0]; prev = pref[i]
        hi_b = max(op, prev); lo_b = min(op, prev)
        cv = 0.0; ctv = 0.0; vw = op; fired = False
        for t in range(L):
            if t >= 30 and t % 30 == 0:
                d = t - 1
                if c[i, d] > hi_b * (1 + sig[i, d]) or c[i, d] < lo_b * (1 - sig[i, d]):
                    fired = True
            if fired:
                break
            if t >= start and t <= last and t % 15 == 0:
                d = t - 1; px = c[i, d]
                ub = hi_b * (1 + sig[i, d]); lb = lo_b * (1 - sig[i, d])
                w = sig[i, d] * op
                s = 0
                if ub > vw and px > vw and px < ub and (px - vw) >= z * (ub - vw):
                    s = -1
                elif lb < vw and px < vw and px > lb and (vw - px) >= z * (vw - lb):
                    s = 1
                if s != 0:
                    strength = abs(px - vw) / max(w, 1e-12)
                    tf = min(t + delay, L - 1)
                    ent = o[i, tf]
                    stp = ub + stop_x * w if s == -1 else lb - stop_x * w
                    risk = abs(ent - stp)
                    tgt = vw
                    if s * (ent - stp) <= 0 or s * (tgt - ent) <= 0:
                        break
                    xb, xp, pnl, mae, mfe, why = _manage(o, h, l, c, i, tf, L, s, ent, stp, tgt, tex, hs, tick)
                    _put(out, k, i, s, tf, xb, ent, xp, risk, pnl, mae, mfe, why, strength); k += 1
                    break
            cv += v[i, t]; ctv += tp[i, t] * v[i, t]
            vw = ctv / cv if cv > 0 else c[i, t]
    return out[:k]


@njit(cache=True)
def gap_fade(o, h, l, c, pref, atr, ok, gmin, gmax, m, tex, stop_atr, delay, hs, tick, rand, seed):
    """G family: fade a moderate opening gap after m minutes if the gap did not extend; target = prior close."""
    np.random.seed(seed)
    n, L = o.shape
    out = np.full((n, NF), np.nan); k = 0
    for i in range(n):
        if not ok[i] or not (atr[i] > 0):
            continue
        op = o[i, 0]; prev = pref[i]
        g = (op - prev) / atr[i]
        if abs(g) < gmin or abs(g) >= gmax:
            continue
        gs = 1 if g > 0 else -1
        if gs * (c[i, m - 1] - op) >= 0:          # extended (or flat): no fade
            continue
        s = -gs
        tf = min(m + delay, L - 1)
        ent = o[i, tf]
        ext = -1e18 if gs == 1 else 1e18
        for u in range(0, m):
            ext = max(ext, h[i, u]) if gs == 1 else min(ext, l[i, u])
        stp = ext + gs * stop_atr * atr[i]
        tgt = prev
        if s * (tgt - ent) <= 0:
            continue
        risk = abs(ent - stp)
        if rand > 0 and np.random.random() < 0.5:
            s = -s; stp = ent - s * risk; tgt = ent + s * abs(prev - ent)
        if s * (ent - stp) <= 0:
            continue
        xb, xp, pnl, mae, mfe, why = _manage(o, h, l, c, i, tf, L, s, ent, stp, tgt, tex, hs, tick)
        _put(out, k, i, s, tf, xb, ent, xp, risk, pnl, mae, mfe, why, abs(g)); k += 1
    return out[:k]


@njit(cache=True)
def compression_breakout(o, h, l, c, pdh, pdl, atr, nr, ok, first, last, stop_atr, rr, delay, hs, tick, rand, seed):
    """V family: after an NR day, first touch of the prior day's high (long) / low (short); stop k ATR, target rr R."""
    np.random.seed(seed)
    n, L = o.shape
    out = np.full((n, NF), np.nan); k = 0
    for i in range(n):
        if not ok[i] or not nr[i] or not (atr[i] > 0) or np.isnan(pdh[i]):
            continue
        for t in range(first, last + 1):
            up = h[i, t] > pdh[i]; dn = l[i, t] < pdl[i]
            if up and dn:
                break
            if up or dn:
                s = 1 if up else -1
                strength = 1.0
                if delay > 0:
                    tf = min(t + delay, L - 1); ent = o[i, tf]; t0 = tf
                else:
                    lvl = pdh[i] if s == 1 else pdl[i]
                    ent = (max(o[i, t], lvl) + tick) if s == 1 else (min(o[i, t], lvl) - tick)
                    t0 = t
                if rand > 0:
                    s = 1 if np.random.random() < 0.5 else -1
                risk = stop_atr * atr[i]
                stp = ent - s * risk; tgt = ent + s * rr * risk
                if delay == 0 and rand == 0:
                    # entry bar: the stop may already have been hit after the fill (conservative)
                    if (s == 1 and l[i, t] <= stp) or (s == -1 and h[i, t] >= stp):
                        _put(out, k, i, s, t, t, ent, stp, risk, -risk - hs - tick, -risk, 0.0, 1, strength); k += 1
                        break
                    t0 = t + 1
                    if t0 >= L:
                        break
                xb, xp, pnl, mae, mfe, why = _manage(o, h, l, c, i, t0, L, s, ent, stp, tgt, 10 ** 6, hs, tick)
                _put(out, k, i, s, t, xb, ent, xp, risk, pnl, mae, mfe, why, strength); k += 1
                break
    return out[:k]


@njit(cache=True)
def window_long(o, h, l, c, sig, flag, ok, eb, xb, stop_k, delay, hs, tick, rand, seed):
    """C family: long from bar eb to bar xb on flagged sessions with a protective stop of stop_k noise bands (band
    measured at the planned exit bar, i.e. over the holding window; fixed 2026-12-13 before any stage-A decision:
    the first draft used the bar-0 band, a few ticks wide)."""
    np.random.seed(seed)
    n, L = o.shape
    out = np.full((n, NF), np.nan); k = 0
    for i in range(n):
        if not ok[i] or not flag[i] or np.isnan(sig[i, xb - 1]):
            continue
        s = 1
        if rand > 0 and np.random.random() < 0.5:
            s = -1
        tf = min(eb + delay, L - 1)
        ent = o[i, tf]
        risk = stop_k * sig[i, xb - 1] * o[i, 0]      # band width at the planned exit (whole holding window)
        stp = ent - s * risk
        xb_, xp, pnl, mae, mfe, why = _manage(o, h, l, c, i, tf, L, s, ent, stp, 0.0, xb, hs, tick)
        _put(out, k, i, s, tf, xb_, ent, xp, risk, pnl, mae, mfe, why, 1.0); k += 1
    return out[:k]


@njit(cache=True)
def replay_random(o, h, l, c, sess, eb, risk, tgt_dist, tex, hs, tick, seed):
    """Matched-random benchmark: same sessions, entry bars, stop and target distances, time exit; random side."""
    np.random.seed(seed)
    m = len(sess); L = o.shape[1]
    pnl = np.empty(m)
    for j in range(m):
        i = sess[j]; t = eb[j]
        s = 1 if np.random.random() < 0.5 else -1
        ent = o[i, t]
        stp = ent - s * risk[j]
        tgt = ent + s * tgt_dist[j] if tgt_dist[j] > 0 else 0.0
        _, _, p, _, _, _ = _manage(o, h, l, c, i, t, L, s, ent, stp, tgt, tex[j], hs, tick)
        pnl[j] = p
    return pnl


@njit(cache=True)
def late_breakout(o, h, l, c, v, tp, sig, pref, ok, vwap_confirm, start, last, rr, delay, hs, tick):
    """A family: only on days where no Noise signal (band + VWAP side) has fired at any 30-min check up to the entry,
    trade the first 1-min close beyond the session high/low made before `start`; stop = midpoint of that range,
    target rr R, flat at the close."""
    n, L = o.shape
    out = np.full((n, NF), np.nan); k = 0
    for i in range(n):
        if not ok[i]:
            continue
        op = o[i, 0]; prev = pref[i]
        hi_b = max(op, prev); lo_b = min(op, prev)
        cv = 0.0; ctv = 0.0; vw = op; fired = False
        H0 = -1e18; L0 = 1e18
        for t in range(L):
            if t >= 30 and t % 30 == 0:
                d = t - 1; px = c[i, d]
                if (px > hi_b * (1 + sig[i, d]) and px >= vw) or (px < lo_b * (1 - sig[i, d]) and px <= vw):
                    fired = True
            if fired:
                break
            if t >= start + 1 and t <= last:
                px = c[i, t - 1]
                s = 1 if px > H0 else (-1 if px < L0 else 0)
                if s != 0 and vwap_confirm > 0 and ((s == 1 and px < vw) or (s == -1 and px > vw)):
                    s = 0
                if s != 0:
                    tf = min(t + delay, L - 1)
                    ent = o[i, tf]
                    stp = 0.5 * (H0 + L0)
                    risk = s * (ent - stp)
                    if risk <= 0:
                        break
                    tgt = ent + s * rr * risk
                    xb, xp, pnl, mae, mfe, why = _manage(o, h, l, c, i, tf, L, s, ent, stp, tgt, 10 ** 6, hs, tick)
                    _put(out, k, i, s, tf, xb, ent, xp, risk, pnl, mae, mfe, why, abs(px - stp) / max(sig[i, t - 1] * op, 1e-12)); k += 1
                    break
            if t < start:
                H0 = max(H0, h[i, t]); L0 = min(L0, l[i, t])
            cv += v[i, t]; ctv += tp[i, t] * v[i, t]
            vw = ctv / cv if cv > 0 else c[i, t]
    return out[:k]
