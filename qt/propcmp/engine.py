"""Generic prop-firm challenge + funded replay for the frozen champion's daily P&L (qt/propcmp/daily.py).
Rules are data (qt/propcmp/firms.py); nothing here is firm specific. All $ are relative to the start balance.
Sizing = the frozen risk layer: contracts = max(1, round(0.15 x max loss / daily sigma)) -> 1 MNQ at today's sigma
for every account compared here, so P/W/B are used as-is for 1 MNQ."""
from __future__ import annotations
import numpy as np
from numba import njit

HZ = 250            # give up after 250 trading days when a plan has no time limit
FUND_HZ = 250


@njit(cache=True)
def challenge(P, W, s, end, hz, target, mdd, lock, dll, dll_hard, cons, min_days, intraday):
    """status 1 pass, 0 fail, 2 time-out/ran out; returns (status, trading days used, sessions traded)."""
    bal = 0.0; peak = 0.0; best = 0.0; nd = 0
    for k in range(hz):
        i = s + k
        if i >= end:
            return 2, k
        p = P[i]; w = W[i]
        if p == 0.0 and w == 0.0:
            continue
        floor = min(peak - mdd, lock)
        if dll > 0 and w <= -dll:
            if dll_hard:
                return 0, k + 1
            p = -dll; w = -dll
        if (intraday and bal + w <= floor) or bal + p <= floor:
            return 0, k + 1
        bal += p; nd += 1
        best = max(best, p); peak = max(peak, bal)
        need = max(target, best / cons) if cons > 0 else target
        if bal >= need and nd >= min_days:
            return 1, k + 1
    return 2, hz


@njit(cache=True)
def funded(P, W, s, end, mdd, lock, dll, dll_hard, wins_n, win_usd, pct_of, pct, cap, minp, split, post_floor,
           fcons, min_gap, cushion, max_pay, buffer_req, min_cyc, caps):
    """caps[k] = max payout for the (k+1)-th payout (last entry repeats). Returns (alive_status: 0 failed, 1 alive at horizon, 2 data ended), paid, n_pay, days to first payout
    (-1 none), day failed (-1 none). pct_of: 0 = % of balance(profit), 1 = % of profit since last payout.
    Payout policy (frozen): request as soon as eligible, take min(pct, cap, balance - post_floor - cushion)."""
    bal = 0.0; peak = 0.0; floor = -mdd; locked = False
    wins = 0; paid = 0.0; npay = 0; first = -1; famt = 0.0; cyc_best = 0.0; cyc_prof = 0.0; since = 0; ndays = 0
    for k in range(FUND_HZ):
        i = s + k
        if i >= end:
            return 2, paid, npay, first, -1, famt
        p = P[i]; w = W[i]
        since += 1
        if p == 0.0 and w == 0.0:
            continue
        if dll > 0 and w <= -dll:
            if dll_hard:
                return 0, paid, npay, first, k + 1, famt
            p = -dll; w = -dll
        if bal + w <= floor or bal + p <= floor:
            return 0, paid, npay, first, k + 1, famt
        bal += p; ndays += 1
        if p >= win_usd:
            wins += 1
        cyc_prof += p; cyc_best = max(cyc_best, p)
        peak = max(peak, bal)
        if not locked:
            floor = min(max(floor, peak - mdd), lock)
        ok = wins >= wins_n and since >= min_gap and bal > buffer_req and cyc_prof >= min_cyc
        if ok and fcons > 0:
            ok = cyc_prof > 0 and cyc_best <= fcons * cyc_prof
        if ok and (max_pay == 0 or npay < max_pay):
            base = bal if pct_of == 0 else cyc_prof
            cp = caps[min(npay, caps.shape[0] - 1)]
            amt = min(pct * base, cp, bal - post_floor - cushion)
            if amt >= minp:
                bal -= amt; paid += split * amt; npay += 1; wins = 0; since = 0
                cyc_best = 0.0; cyc_prof = 0.0
                if first < 0:
                    first = k + 1; famt = split * amt
                floor = post_floor; locked = True
    return 1, paid, npay, first, -1, famt
