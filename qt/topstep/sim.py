"""Topstep 50K evaluation + Express Funded simulator with state-dependent position sizing (Dec 6 2026 readiness study).

Driven by any closed-trade log with, per trade and per 1 contract: date, pnl, mae (worst open P&L, <= 0) and risk (stop
distance in $). Every NYSE session is a step (sessions without trades are 0-P&L sessions), so "within N days" counts
elapsed sessions, not only days with trades. Rules implemented (help.topstep.com, read 2026-12-06, see rules.py):
  * Combine: $3,000 target, $2,000 MLL trailing the end-of-day balance, locks at the start balance, breached in real time
    on realized + unrealized P&L; 55% consistency (target rises to best_day / 0.55); 2 minimum trading days.
  * Optional firm Daily Loss Limit ($1,000 on 50K): flattens and ends the day, not a violation.
  * XFA: starts at $0, MLL -$2,000 trailing EOD, locks at $0; after any payout the MLL is $0 for good.
    Standard path: 5 winning days >= $150 since the last payout, positive net since the last payout (not for the first),
    up to 50% of the balance, cap $2,000 ($4,000 with the checkout DLL). Consistency path: >= 3 trading days, largest day
    <= 40% of the net profit since the last payout, up to 50% of balance, cap $3,000 ($6,000 with DLL). Minimum $125,
    90/10 split. Our own rule on top: never withdraw below the retained cushion.
Intraday model: a trade's worst point is pnl-path minimum `mae`; the MLL / DLL / personal loss cap are checked against
day P&L + n * mae before the trade's close is booked (conservative: assumes the worst point can come before the exit).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numba import njit

# policy parameter vector indexes
(P_N, P_MODE, P_R, P_F, P_D, P_MAXN, P_SKIP0, P_DPS, P_DLC, P_FDLL, P_CL, P_CM, P_NX, P_NN, P_CC, P_HC, P_MINR, P_RF) = range(18)
NPAR = 18
MODES = {"fixed": 0, "risk": 1, "dd": 2, "target": 3}


def policy(n=1, mode="fixed", R=0.0, f=0.0, D=0.0, max_n=50, skip0=False, dps=0.0, dlc=0.0, firm_dll=0.0,
           consec_L=0, consec_mult=1.0, near_x=0.0, near_n=1, cons_c=0.0, haircut=1.0, min_room_r=0.0, room_floor1=False):
    """dps: stop new entries once the day is up >= dps $; dlc: personal intraday loss cap $ (flatten + stop);
    firm_dll: firm Daily Loss Limit $ (same mechanics); consec_L/consec_mult: after L losing days in a row multiply size
    until a winning day; near_x/near_n: when the remaining profit needed <= near_x, cap size at near_n; cons_c: stop new
    entries once the day is up >= cons_c x current target (consistency guard); haircut: multiply all trade $ (scaling
    sensitivity); min_room_r: size down while room to the MLL < min_room_r x the trade's worst loss (compliance
    engine rule); room_floor1: never below 1 MNQ (else the account freezes = counted as its end)."""
    v = np.zeros(NPAR)
    v[P_N], v[P_MODE], v[P_R], v[P_F], v[P_D], v[P_MAXN], v[P_SKIP0] = n, MODES[mode], R, f, D, max_n, float(skip0)
    v[P_DPS], v[P_DLC], v[P_FDLL], v[P_CL], v[P_CM], v[P_NX], v[P_NN] = dps, dlc, firm_dll, consec_L, consec_mult, near_x, near_n
    v[P_CC], v[P_HC], v[P_MINR], v[P_RF] = cons_c, haircut, min_room_r, float(room_floor1)
    return v


def prepare(T: pd.DataFrame, sessions) -> dict:
    """T: date, pnl, mae, risk (per 1 contract) [, entry_min]. sessions: sorted list of all session dates."""
    T = T.copy()
    T["date"] = pd.to_datetime(T["date"]).dt.date
    T = T.sort_values(["date", "entry_min"] if "entry_min" in T else ["date"])
    S = np.array(sorted(set(sessions) | set(T["date"])))
    idx = {d: i for i, d in enumerate(S)}
    cnt = np.zeros(len(S) + 1, np.int64)
    for d in T["date"]:
        cnt[idx[d] + 1] += 1
    return dict(dates=S, ptr=np.cumsum(cnt), pnl=T["pnl"].to_numpy(float), mae=np.minimum(T["mae"].to_numpy(float), 0.0),
                risk=T["risk"].to_numpy(float), ncap=np.full(len(S), -1.0))


@njit(cache=True)
def _size(p, bal, mll, remaining, risk, consec):
    m = int(p[P_MODE])
    if m == 0:
        n = p[P_N]
    elif m == 1:
        n = math.floor(p[P_R] / max(risk, 1.0))
    elif m == 2:
        n = math.floor(p[P_F] * (bal - mll) / max(risk, 1.0))
    else:
        n = math.ceil(max(remaining, 0.0) / max(p[P_D], 1.0))
        n = min(n, math.floor(0.5 * (bal - mll) / max(risk, 1.0)))   # never more than half the room on one stop
    if p[P_CL] > 0 and consec >= p[P_CL]:
        n = math.floor(n * p[P_CM])
    if p[P_NX] > 0 and remaining <= p[P_NX]:
        n = min(n, p[P_NN])
    n = min(n, p[P_MAXN])
    if n < 1:
        n = 0 if p[P_SKIP0] > 0 else 1
    return int(n)


@njit(cache=True)
def _day(p, s, ptr, pnl, mae, risk, bal, mll, target, consec, cap_firm, ncap):
    """One session. ncap[s] >= 0 caps the contracts that session (0 = stand aside), < 0 = no cap.
    Returns (day_pnl, breached, traded, contracts_max)."""
    hc = p[P_HC]
    day = 0.0
    traded = False
    nmax = 0
    for j in range(ptr[s], ptr[s + 1]):
        if p[P_DPS] > 0 and day >= p[P_DPS]:
            break
        if p[P_CC] > 0 and day >= p[P_CC] * target:
            break
        r = risk[j] * hc
        n = _size(p, bal + day, mll, target - (bal + day), r, consec)
        if ncap[s] >= 0:
            n = min(n, int(ncap[s]))
        if n == 0:
            continue
        if p[P_MINR] > 0:
            # the compliance engine's MLL-room rule (qt/topstep/compliance.py): size down until room to the MLL
            # (less a $150 buffer) covers min_room_r x the worst loss, the worst loss being bounded by the firm DLL
            room = bal + day - mll - 150.0
            while n > 0:
                eff = n * (r + 5.5)
                if cap_firm > 0:
                    eff = min(eff, cap_firm + day + n * 4.0)
                if room >= p[P_MINR] * eff and room >= eff:
                    break
                n -= 1
            if n == 0 and p[P_RF] > 0:
                n = 1                    # room_floor1: never freeze; trade 1 MNQ (Topstep's MLL liquidation caps the loss)
            if n == 0:
                # not even 1 MNQ fits: the bot freezes the account (no trade can respect the MLL-room rule). A frozen
                # Combine can only be reset and a frozen XFA cannot recover -> counted as the end of the account.
                return day, True, traded, nmax
        traded = True
        nmax = max(nmax, n)
        worst = n * mae[j] * hc
        room_mll = bal + day - mll
        room_cap = 1e18
        if cap_firm > 0:
            room_cap = cap_firm + day
        if p[P_DLC] > 0:
            room_cap = min(room_cap, p[P_DLC] + day)
        if -worst >= room_mll and room_mll <= room_cap:
            return day - room_mll, True, traded, nmax
        if -worst >= room_cap:
            day = day - room_cap - 1.0 * n       # flattened at the cap, ~2 ticks slippage per MNQ
            break
        day += n * pnl[j] * hc
    return day, False, traded, nmax


@njit(cache=True)
def eval_run(p, s0, horizon, ptr, pnl, mae, risk, target0, mdd, cons, min_days, ncap):
    """Combine from session s0. Returns (status 1 pass / 0 fail / 2 open, sessions used, trading days, max contracts)."""
    N = len(ptr) - 1
    bal, peak, best, days, consec, nmax = 0.0, 0.0, 0.0, 0, 0, 0
    target = target0
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return 2, k, days, nmax
        mll = min(peak - mdd, 0.0)
        d, br, tr, nm = _day(p, s, ptr, pnl, mae, risk, bal, mll, target, consec, p[P_FDLL], ncap)
        nmax = max(nmax, nm)
        if br:
            return 0, k + 1, days + 1, nmax
        bal += d
        if tr:
            days += 1
        if d > best:
            best = d
            target = max(target0, best / cons)
        consec = consec + 1 if d < 0 else (0 if d > 0 else consec)
        peak = max(peak, bal)
        if bal >= target and days >= min_days:
            return 1, k + 1, days, nmax
    return 2, horizon, days, nmax


@njit(cache=True)
def funded_run(p, s0, horizon, ptr, pnl, mae, risk, mdd, path, cap, cushion, out_pay, ncap):
    """XFA from session s0. path 0 = Standard, 1 = Consistency. Writes payouts (net of split) at their session offsets
    into out_pay[0:horizon]. Returns (breach offset or -1, balance at end)."""
    N = len(ptr) - 1
    bal, peak, consec = 0.0, 0.0, 0
    paid_any = False
    win5, days_c, best_c, net_c = 0, 0, 0.0, 0.0
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return -2, bal
        mll = 0.0 if paid_any else min(peak - mdd, 0.0)
        d, br, tr, nm = _day(p, s, ptr, pnl, mae, risk, bal, mll, 1e18, consec, p[P_FDLL], ncap)
        if br:
            return k, 0.0
        bal += d
        peak = max(peak, bal)
        consec = consec + 1 if d < 0 else (0 if d > 0 else consec)
        if tr:
            days_c += 1
        net_c += d
        if d >= 150.0:
            win5 += 1
        if d > best_c:
            best_c = d
        if path == 0:
            ok = win5 >= 5 and (net_c > 0.0 or not paid_any)
        else:
            ok = days_c >= 3 and net_c > 0.0 and best_c <= 0.40 * net_c
        if ok:
            amt = min(0.5 * bal, cap, bal - cushion)
            if amt >= 125.0:
                bal -= amt
                out_pay[k] = 0.9 * amt
                paid_any = True
                peak = bal
                win5, days_c, best_c, net_c = 0, 0, 0.0, 0.0
    return -1, bal
