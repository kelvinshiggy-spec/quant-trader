"""One numba trade engine for both master-bot strategies on any session (RTH 1-minute or 24-hour 5-minute bars).

Session matrices (n_sessions, L bars): o h l c v tp, plus prev_ref (prior session's close or, for 24-hour markets,
the same session's close the previous day), sig (noise band per bar offset, from the prior 14 sessions only),
and per-session pre-computed features (known before the bar where they are used).

Timing conventions (identical to the frozen champion, qt/master/champion.py):
  * a decision at bar t uses only bars < t (close of t-1, VWAP to t-1) and fills at the open of bar t;
  * market fills pay half the spread (hs); stop fills pay hs + one extra tick; limit fills pay nothing extra but
    need a one-tick trade-through; stop is checked before target inside a bar (conservative);
  * break-even / trailing updates take effect from the next bar (no look-ahead inside a bar).

Output: one row per trade with entry/exit bars and prices, initial risk (|entry - stop|), net P&L per unit after
spread costs, MAE/MFE (price units, from entry), exit reason. Commission is added later per contract.
Reasons: 0 signal, 1 stop, 2 target, 3 session end, 4 time exit, 5 break-even/trailing stop."""
from __future__ import annotations

import numpy as np
from numba import njit

MAXT = 16          # max trades recorded per session
NF = 12            # trade fields
F_SESS, F_SIDE, F_EB, F_XB, F_EP, F_XP, F_RISK, F_PNL, F_MAE, F_MFE, F_WHY, F_PART = range(NF)

# ---------------------------------------------------------------------------- strategy parameter vectors
# Noise area (index into a float64 vector)
N_STOPK, N_TGTK, N_BEK, N_TRAILK, N_FIRST, N_LAST, N_TEX, N_VWAP, N_PA, N_STRUCT, N_RVOL, N_STOPMODE, \
    N_ATRK, N_PARTIAL, N_CHECK, N_MAXENT, N_RAND, N_DELAY = range(18)
NOISE_LEN = 18
# ORB
O_M, O_ENTRY, O_STOPMODE, O_STOPK, O_RR, O_FILTER, O_LASTENT, O_BEK, O_TRAILK, O_TEX, O_MAXT, O_PARTIAL, \
    O_RAND, O_RETEST_WIN, O_FIRSTONLY = range(15)
ORB_LEN = 15


@njit(cache=True)
def _vw_update(cv, ctv, v, tp, c):
    return cv + v, ctv + tp * v


@njit(cache=True)
def noise_kernel(o, h, l, c, v, tp, sig, pref, ok, allow, atr, rvol_ok, P, hs, tick, seed):
    """Noise-area engine. P: parameter vector (see N_* indices). Champion = stop 2, target 3, VWAP confirm, checks
    every 30 bars starting at bar 30 up to bar L-30, flat at the end. allow[i]: 0 skip, 1 long only, -1 short only,
    2 both. rvol_ok[i, t]: relative-volume condition at bar t (only used when P[N_RVOL] > 0)."""
    np.random.seed(seed)
    n, L = o.shape
    out = np.full((n * MAXT, NF), np.nan)
    k = 0
    K = int(P[N_CHECK])
    stop_k, tgt_k, be_k, trail_k = P[N_STOPK], P[N_TGTK], P[N_BEK], P[N_TRAILK]
    first, last, tex = int(P[N_FIRST]), int(P[N_LAST]), int(P[N_TEX])
    for i in range(n):
        if not ok[i] or allow[i] == 0:
            continue
        op = o[i, 0]; prev = pref[i]
        hi_b = max(op, prev); lo_b = min(op, prev)
        cv = 0.0; ctv = 0.0; vw_prev = op
        pos = 0; ent = 0.0; stp = 0.0; tgt = 0.0; risk = 0.0; eb = 0; mae = 0.0; mfe = 0.0; fav = 0.0
        qty = 1.0; part_px = 0.0; part_lvl = 0.0; done_part = False; nent = 0; acc = 0.0
        hh = -1e18; ll = 1e18      # session high/low before the current bar
        for t in range(L):
            if t >= K and t <= L - K and t % K == 0:
                d = t - 1; px = c[i, d]
                ub = hi_b * (1 + sig[i, d]); lb = lo_b * (1 - sig[i, d]); vw = vw_prev
                tf = min(t + int(P[N_DELAY]), L - 1)       # fill bar (execution delay stress)
                if (pos == 1 and px < max(ub, vw)) or (pos == -1 and px > min(lb, vw)):
                    pnl = acc + qty * (pos * (o[i, tf] - ent) - hs)
                    out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                    out[k, F_XP] = o[i, tf]; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
                    out[k, F_MFE] = mfe; out[k, F_WHY] = 0; out[k, F_PART] = 1.0 if done_part else 0.0
                    k += 1; pos = 0
                if pos == 0 and d >= first and d <= last and t < tex and (P[N_MAXENT] <= 0 or nent < P[N_MAXENT]) \
                        and k < (i + 1) * MAXT:
                    s = 1 if px > ub else (-1 if px < lb else 0)
                    if P[N_VWAP] > 0 and ((s == 1 and px < vw) or (s == -1 and px > vw)):
                        s = 0
                    if s != 0 and P[N_PA] > 0:       # price action: the last 30-minute block closed in the signal direction
                        if s * (c[i, d] - o[i, t - K]) <= 0:
                            s = 0
                    if s != 0 and P[N_STRUCT] > 0:   # structure: breaking the session's prior high (long) / low (short)
                        ph = -1e18; pl = 1e18
                        for u in range(0, t - K):
                            ph = max(ph, h[i, u]); pl = min(pl, l[i, u])
                        if (s == 1 and px <= ph) or (s == -1 and px >= pl):
                            s = 0
                    if s != 0 and P[N_RVOL] > 0 and not rvol_ok[i, d]:
                        s = 0
                    if s != 0 and (allow[i] == 1 or allow[i] == -1) and s != allow[i]:
                        s = 0
                    if s != 0 and P[N_RAND] > 0:
                        s = 1 if np.random.random() < 0.5 else -1
                    if s != 0:
                        pos = s; ent = o[i, tf]; eb = t; nent += 1
                        w = sig[i, d] * ent
                        mode = int(P[N_STOPMODE])
                        if mode == 0:
                            sd = stop_k * w
                        elif mode == 1:
                            sd = P[N_ATRK] * atr[i]
                        else:
                            sd = P[N_ATRK] * ent       # fixed fraction of price
                        risk = sd
                        stp = ent - s * sd if sd > 0 else 0.0
                        tgt = ent + s * tgt_k * w if tgt_k > 0 else 0.0
                        mae = 0.0; mfe = 0.0; fav = 0.0; qty = 1.0; done_part = False; acc = -hs
                        part_lvl = ent + s * P[N_PARTIAL] * sd if P[N_PARTIAL] > 0 else 0.0
            if pos != 0 and t >= tex:
                pnl = acc + qty * (pos * (o[i, t] - ent) - hs)
                out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                out[k, F_XP] = o[i, t]; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
                out[k, F_MFE] = mfe; out[k, F_WHY] = 4; out[k, F_PART] = 1.0 if done_part else 0.0
                k += 1; pos = 0
            if pos != 0:
                hit_stop = risk > 0 and ((pos == 1 and l[i, t] <= stp) or (pos == -1 and h[i, t] >= stp))
                if hit_stop:
                    fill = min(o[i, t], stp) if pos == 1 else max(o[i, t], stp)
                    pnl = acc + qty * (pos * (fill - ent) - hs - tick)
                    moved = (pos == 1 and stp > ent - risk + 1e-12) or (pos == -1 and stp < ent + risk - 1e-12)
                    out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                    out[k, F_XP] = fill; out[k, F_RISK] = risk; out[k, F_PNL] = pnl
                    out[k, F_MAE] = min(mae, pos * ((l[i, t] if pos == 1 else h[i, t]) - ent))
                    out[k, F_MFE] = mfe; out[k, F_WHY] = 5 if moved else 1; out[k, F_PART] = 1.0 if done_part else 0.0
                    k += 1; pos = 0
                else:
                    if part_lvl != 0.0 and not done_part and ((pos == 1 and h[i, t] > part_lvl + tick) or (pos == -1 and l[i, t] < part_lvl - tick)):
                        fill = max(o[i, t], part_lvl) if pos == 1 else min(o[i, t], part_lvl)
                        acc += 0.5 * pos * (fill - ent); qty = 0.5; done_part = True
                        stp = max(stp, ent) if pos == 1 else min(stp, ent)
                    if tgt_k > 0 and ((pos == 1 and h[i, t] > tgt + tick) or (pos == -1 and l[i, t] < tgt - tick)):
                        fill = max(o[i, t], tgt) if pos == 1 else min(o[i, t], tgt)
                        pnl = acc + qty * pos * (fill - ent)
                        out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                        out[k, F_XP] = fill; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
                        out[k, F_MFE] = max(mfe, pos * ((h[i, t] if pos == 1 else l[i, t]) - ent)); out[k, F_WHY] = 2
                        out[k, F_PART] = 1.0 if done_part else 0.0
                        k += 1; pos = 0
            if pos != 0:
                mae = min(mae, pos * ((l[i, t] if pos == 1 else h[i, t]) - ent))
                mfe = max(mfe, pos * ((h[i, t] if pos == 1 else l[i, t]) - ent))
                fav = max(fav, mfe)
                w = risk if risk > 0 else 1e-12
                if be_k > 0 and fav >= be_k * sig[i, eb - 1] * ent:
                    stp = max(stp, ent) if pos == 1 else min(stp, ent)
                if trail_k > 0:
                    ts = ent + pos * (fav - trail_k * sig[i, eb - 1] * ent)
                    stp = max(stp, ts) if pos == 1 else min(stp, ts)
            cv, ctv = _vw_update(cv, ctv, v[i, t], tp[i, t], c[i, t])
            vw_prev = ctv / cv if cv > 0 else c[i, t]
        if pos != 0:
            pnl = acc + qty * (pos * (c[i, L - 1] - ent) - hs)
            out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = L - 1; out[k, F_EP] = ent
            out[k, F_XP] = c[i, L - 1]; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
            out[k, F_MFE] = mfe; out[k, F_WHY] = 3; out[k, F_PART] = 1.0 if done_part else 0.0
            k += 1
    return out[:k]


@njit(cache=True)
def orb_kernel(o, h, l, c, v, tp, pref, ok, allow, atr, feat, P, hs, tick, seed):
    """Opening range breakout on session bars. P: see O_* indices.
    entry: 0 stop-order break of the range, 1 bar close beyond the range then next open, 2 close beyond then retest
           (limit at the range edge within O_RETEST_WIN bars), 3 false-break rejection (fade a break that closes back
           inside the range).
    stop mode: 0 opposite side of the range, 1 range midpoint, 2 k x daily ATR, 3 k x range width.
    filter: bitmask over feat[i, j] (j-th feature must be +1 for long / -1 for short, or 1 for 'both'):
           feat columns: 0 gap dir, 1 first-candle dir, 2 narrow range (1/0), 3 rel. volume high (1/0),
                         4 prior-day high/low level long-ok(+1)/short-ok(-1)/both(2), 5 overnight level same coding,
                         6 trend (prior close vs SMA20) dir
           bit 0 gap, 1 first candle, 2 narrow, 3 rvol, 4 PDH/PDL, 5 overnight H/L, 6 VWAP side (checked live), 7 trend.
    One position at a time, at most O_MAXT entries per session; flat at the session end or at bar O_TEX."""
    np.random.seed(seed)
    n, L = o.shape
    out = np.full((n * MAXT, NF), np.nan)
    k = 0
    m = int(P[O_M]); mode = int(P[O_ENTRY]); smode = int(P[O_STOPMODE]); flt = int(P[O_FILTER])
    lastent = int(P[O_LASTENT]); tex = int(P[O_TEX]); maxt = int(P[O_MAXT])
    for i in range(n):
        if not ok[i] or allow[i] == 0 or m >= L - 2:
            continue
        orh = -1e18; orl = 1e18
        cv = 0.0; ctv = 0.0
        for t in range(m):
            orh = max(orh, h[i, t]); orl = min(orl, l[i, t])
            cv, ctv = _vw_update(cv, ctv, v[i, t], tp[i, t], c[i, t])
        W = orh - orl
        if W <= 0:
            continue
        dirok_l = True; dirok_s = True
        for j in range(8):
            if (flt >> j) & 1 == 0 or j == 6:
                continue
            col = j if j < 6 else 6
            f = feat[i, col]
            if j in (2, 3):
                if f != 1:
                    dirok_l = False; dirok_s = False
            elif j in (4, 5):
                if f != 2:
                    if f != 1:
                        dirok_l = False
                    if f != -1:
                        dirok_s = False
            else:
                if f != 1:
                    dirok_l = False
                if f != -1:
                    dirok_s = False
        if allow[i] == 1:
            dirok_s = False
        elif allow[i] == -1:
            dirok_l = False
        if not dirok_l and not dirok_s:
            continue
        pos = 0; ent = 0.0; stp = 0.0; tgt = 0.0; risk = 0.0; eb = 0; mae = 0.0; mfe = 0.0; fav = 0.0
        ntr = 0; pend = 0; pend_t = 0; broke = 0; brk_ext = 0.0; acc = 0.0; qty = 1.0; done_part = False
        part_lvl = 0.0
        vw_prev = ctv / cv if cv > 0 else c[i, m - 1]
        for t in range(m, L):
            # ---- entries (decided from bars < t, except stop-order breaks which trigger inside bar t)
            if pos == 0 and ntr < maxt and t <= lastent and t < tex:
                s = 0; fill = 0.0; lim = False
                if mode == 0:
                    up = h[i, t] > orh + tick; dn = l[i, t] < orl - tick
                    if P[O_FIRSTONLY] > 0 and ntr == 0 and (up or dn) and ((up and dn) or (up and not dirok_l) or (dn and not dirok_s)):
                        ntr = maxt       # the first break was in a filtered direction (or both sides): no trade today
                    elif up and not dn and dirok_l:
                        s = 1; fill = max(o[i, t], orh + tick) + hs
                    elif dn and not up and dirok_s:
                        s = -1; fill = min(o[i, t], orl - tick) - hs
                elif mode == 1:
                    pc = c[i, t - 1]
                    if pc > orh and dirok_l and t - 1 >= m:
                        s = 1; fill = o[i, t] + hs
                    elif pc < orl and dirok_s and t - 1 >= m:
                        s = -1; fill = o[i, t] - hs
                elif mode == 2:
                    pc = c[i, t - 1]
                    if pend == 0 and t - 1 >= m:
                        if pc > orh and dirok_l:
                            pend = 1; pend_t = t
                        elif pc < orl and dirok_s:
                            pend = -1; pend_t = t
                    if pend != 0:
                        if t - pend_t > int(P[O_RETEST_WIN]):
                            pend = 0
                        elif pend == 1 and l[i, t] < orh - tick:
                            s = 1; fill = min(o[i, t], orh); lim = True
                        elif pend == -1 and h[i, t] > orl + tick:
                            s = -1; fill = max(o[i, t], orl); lim = True
                elif mode == 3:
                    pc = c[i, t - 1]; ph = h[i, t - 1]; pl = l[i, t - 1]
                    if t - 1 >= m:
                        if ph > orh and pc < orh and dirok_s:
                            s = -1; fill = o[i, t] - hs; brk_ext = ph
                        elif pl < orl and pc > orl and dirok_l:
                            s = 1; fill = o[i, t] + hs; brk_ext = pl
                if s != 0 and (flt >> 6) & 1 == 1:
                    if (s == 1 and c[i, t - 1] < vw_prev) or (s == -1 and c[i, t - 1] > vw_prev):
                        s = 0
                if s != 0 and P[O_RAND] > 0:
                    if np.random.random() < 0.5:
                        s = -s
                        if mode == 0:
                            fill = (min(o[i, t], orl - tick) - hs) if s == -1 else (max(o[i, t], orh + tick) + hs)
                if s != 0:
                    ent = fill
                    if smode == 0:
                        stp = orl - tick if s == 1 else orh + tick
                        if mode == 3:
                            stp = brk_ext - tick if s == 1 else brk_ext + tick
                    elif smode == 1:
                        stp = (orh + orl) / 2
                    elif smode == 2:
                        stp = ent - s * P[O_STOPK] * atr[i]
                    else:
                        stp = ent - s * P[O_STOPK] * W
                    risk = s * (ent - stp)
                    if risk <= tick:
                        s = 0
                    else:
                        pos = s; eb = t; ntr += 1; pend = 0
                        tgt = ent + s * P[O_RR] * risk if P[O_RR] > 0 else 0.0
                        mae = 0.0; mfe = 0.0; fav = 0.0; qty = 1.0; done_part = False
                        acc = 0.0      # the entry half spread is already inside 'fill' (market/stop fills only)
                        part_lvl = ent + s * P[O_PARTIAL] * risk if P[O_PARTIAL] > 0 else 0.0
            if pos != 0 and t >= tex:
                pnl = acc + qty * (pos * (o[i, t] - ent) - hs)
                out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                out[k, F_XP] = o[i, t]; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
                out[k, F_MFE] = mfe; out[k, F_WHY] = 4; out[k, F_PART] = 1.0 if done_part else 0.0
                k += 1; pos = 0
            if pos != 0:
                # a stop-order entry bar: the stop may be hit in the same bar only if the bar's range covers it
                if (pos == 1 and l[i, t] <= stp) or (pos == -1 and h[i, t] >= stp):
                    fill = stp if t == eb else (min(o[i, t], stp) if pos == 1 else max(o[i, t], stp))
                    pnl = acc + qty * (pos * (fill - ent) - hs - tick)
                    moved = (pos == 1 and stp > ent - risk + 1e-9) or (pos == -1 and stp < ent + risk - 1e-9)
                    out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                    out[k, F_XP] = fill; out[k, F_RISK] = risk; out[k, F_PNL] = pnl
                    out[k, F_MAE] = min(mae, pos * ((l[i, t] if pos == 1 else h[i, t]) - ent)); out[k, F_MFE] = mfe
                    out[k, F_WHY] = 5 if moved else 1; out[k, F_PART] = 1.0 if done_part else 0.0
                    k += 1; pos = 0
                else:
                    if part_lvl != 0.0 and not done_part and t > eb and ((pos == 1 and h[i, t] > part_lvl + tick) or (pos == -1 and l[i, t] < part_lvl - tick)):
                        fill = max(o[i, t], part_lvl) if pos == 1 else min(o[i, t], part_lvl)
                        acc += 0.5 * pos * (fill - ent); qty = 0.5; done_part = True
                        stp = max(stp, ent) if pos == 1 else min(stp, ent)
                    if tgt != 0.0 and t > eb and ((pos == 1 and h[i, t] > tgt + tick) or (pos == -1 and l[i, t] < tgt - tick)):
                        fill = max(o[i, t], tgt) if pos == 1 else min(o[i, t], tgt)
                        pnl = acc + qty * pos * (fill - ent)
                        out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = t; out[k, F_EP] = ent
                        out[k, F_XP] = fill; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
                        out[k, F_MFE] = max(mfe, pos * ((h[i, t] if pos == 1 else l[i, t]) - ent)); out[k, F_WHY] = 2
                        out[k, F_PART] = 1.0 if done_part else 0.0
                        k += 1; pos = 0
            if pos != 0:
                mae = min(mae, pos * ((l[i, t] if pos == 1 else h[i, t]) - ent))
                mfe = max(mfe, pos * ((h[i, t] if pos == 1 else l[i, t]) - ent))
                fav = max(fav, mfe)
                if P[O_BEK] > 0 and fav >= P[O_BEK] * risk:
                    stp = max(stp, ent) if pos == 1 else min(stp, ent)
                if P[O_TRAILK] > 0:
                    ts = ent + pos * (fav - P[O_TRAILK] * risk)
                    stp = max(stp, ts) if pos == 1 else min(stp, ts)
            cv, ctv = _vw_update(cv, ctv, v[i, t], tp[i, t], c[i, t])
            vw_prev = ctv / cv if cv > 0 else c[i, t]
        if pos != 0:
            pnl = acc + qty * (pos * (c[i, L - 1] - ent) - hs)
            out[k, F_SESS] = i; out[k, F_SIDE] = pos; out[k, F_EB] = eb; out[k, F_XB] = L - 1; out[k, F_EP] = ent
            out[k, F_XP] = c[i, L - 1]; out[k, F_RISK] = risk; out[k, F_PNL] = pnl; out[k, F_MAE] = mae
            out[k, F_MFE] = mfe; out[k, F_WHY] = 3; out[k, F_PART] = 1.0 if done_part else 0.0
            k += 1
    return out[:k]


def noise_params(**kw) -> np.ndarray:
    """Champion defaults for an RTH 1-minute session (L = 390)."""
    d = dict(stop_k=2.0, tgt_k=3.0, be_k=0.0, trail_k=0.0, first=29, last=359, tex=10 ** 6, vwap=1, pa=0, struct=0,
             rvol=0, stop_mode=0, atr_k=0.0, partial=0.0, check=30, max_ent=0, rand=0, delay=0)
    d.update(kw)
    keys = ['stop_k', 'tgt_k', 'be_k', 'trail_k', 'first', 'last', 'tex', 'vwap', 'pa', 'struct', 'rvol', 'stop_mode',
            'atr_k', 'partial', 'check', 'max_ent', 'rand', 'delay']
    return np.array([float(d[k]) for k in keys])


def orb_params(**kw) -> np.ndarray:
    d = dict(m=30, entry=0, stop_mode=0, stop_k=1.0, rr=2.0, filter=0, last_entry=150, be_k=0.0, trail_k=0.0,
             tex=10 ** 6, max_trades=1, partial=0.0, rand=0, retest_win=60, first_only=0)
    d.update(kw)
    keys = ['m', 'entry', 'stop_mode', 'stop_k', 'rr', 'filter', 'last_entry', 'be_k', 'trail_k', 'tex', 'max_trades',
            'partial', 'rand', 'retest_win', 'first_only']
    return np.array([float(d[k]) for k in keys])


FILTER_BITS = {'gap': 1, 'first': 2, 'narrow': 4, 'rvol': 8, 'pdhl': 16, 'onhl': 32, 'vwap': 64, 'trend': 128}
