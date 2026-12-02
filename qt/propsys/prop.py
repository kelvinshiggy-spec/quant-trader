"""Stage 2/3: challenge + funded replays per firm (rules from the firms' pages / third-party summaries read 2026-12-02,
see qt/propsys/RULES.md). Per-day inputs per MNQ: net $ P&L (incl. commission), worst and best intraday $ path."""
from __future__ import annotations
import json, sys
import numpy as np, pandas as pd
from numba import njit
sys.path.insert(0, '.')
from qt.propsys.sim import load, simulate, USD, COMM

DEV = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2022-12-31').date())
HOLD = (pd.Timestamp('2023-01-01').date(), pd.Timestamp('2026-12-31').date())

# target, mdd, dll (0 none; ends the day), consistency (0 none; raises the target to best/c), min_days, max micros,
# intraday MLL check, funded: dll, payout wins needed, win $, payout pct, cap, min payout, split, floor after payout
FIRMS = {
    'Topstep50K': dict(target=3000, mdd=2000, dll=1000, cons=0.55, min_days=2, maxc=50, intraday=True,
                       f_dll=1000, f_wins=5, f_win=150, f_pct=0.5, f_cap=2000, f_min=125, f_split=0.9, f_post=0.0,
                       fee_month=49, fee_activate=149, fee_once=0),
    'Tradeify50K': dict(target=3000, mdd=2000, dll=0, cons=0.40, min_days=3, maxc=40, intraday=True,
                        f_dll=0, f_wins=5, f_win=150, f_pct=0.5, f_cap=2500, f_min=250, f_split=0.9, f_post=100.0,
                        fee_month=0, fee_activate=0, fee_once=165),
}
SIZING = [('fixed', 0.2), ('fixed', 0.3), ('fixed', 0.4), ('fixed', 0.5), ('adaptive', 0.15), ('adaptive', 0.25), ('adaptive', 0.35)]
CH_DAYS, FUND_DAYS = 60, 120


@njit(cache=True)
def _n(risk, u, maxc):
    if not (u > 0) or not np.isfinite(u):
        return 1
    n = int(np.floor(risk / u + 0.5))
    return max(1, min(n, maxc))


@njit(cache=True)
def challenge(P, W, B, U, s, end, flip, hz, target, mdd, dll, cons, min_days, maxc, intraday, adaptive, f):
    bal = 0.0; peak = 0.0; best = 0.0; nd = 0
    for k in range(hz):
        i = s + k
        if i >= end:
            return 2, k, bal
        p = P[i]; w = W[i]
        if flip[k]:
            p = -P[i]; w = -B[i]
        if p == 0.0 and w == 0.0:
            continue
        floor = min(peak - mdd, 0.0)
        risk = f * (bal - floor) if adaptive else f * mdd
        if adaptive:
            risk = min(risk, max((target - bal) / 2.0, 0.0))
        nc = _n(risk, U[i], maxc)
        dp = nc * p; dw = nc * w
        if dll > 0 and dw <= -dll:
            dp = -dll; dw = -dll
        if (intraday and bal + dw <= floor) or bal + dp <= floor:
            return 0, k + 1, bal + min(dp, dw)
        bal += dp; nd += 1
        best = max(best, dp); peak = max(peak, bal)
        need = max(target, best / cons) if cons > 0 else target
        if bal >= need and nd >= min_days:
            return 1, k + 1, bal
    return 2, hz, bal


@njit(cache=True)
def funded(P, W, B, U, s, end, flip, mdd, dll, maxc, intraday, adaptive, f, wins_n, win_usd, pct, cap, minp, split, post):
    bal = 0.0; peak = 0.0; wins = 0; paid = 0.0; npay = 0; floor = -mdd; locked = False
    for k in range(FUND_DAYS):
        i = s + k
        if i >= end:
            return 1, paid, npay, k
        p = P[i]; w = W[i]
        if flip[k]:
            p = -P[i]; w = -B[i]
        if p == 0.0 and w == 0.0:
            continue
        risk = f * (bal - floor) if adaptive else f * mdd
        nc = _n(risk, U[i], maxc)
        dp = nc * p; dw = nc * w
        if dll > 0 and dw <= -dll:
            dp = -dll; dw = -dll
        if (intraday and bal + dw <= floor) or bal + dp <= floor:
            return 0, paid, npay, k + 1
        bal += dp
        if dp >= win_usd:
            wins += 1
        peak = max(peak, bal)
        if not locked:
            floor = min(max(floor, peak - mdd), 0.0)
        if wins >= wins_n and bal > 0:
            amt = min(pct * bal, cap)
            if amt >= minp:
                bal -= amt; paid += split * amt; npay += 1; wins = 0
                floor = post; locked = True
    return 1, paid, npay, FUND_DAYS


def day_inputs(S):
    P = (S['pnl'] * USD - COMM * S['legs']).to_numpy()
    W = (np.minimum(S['worst'], S['pnl']) * USD - COMM * S['legs']).to_numpy()
    Bv = (np.maximum(S['best'], S['pnl']) * USD - COMM * S['legs']).to_numpy()
    tr = pd.Series(P)[S['legs'].to_numpy() > 0]
    sd = tr.rolling(20, min_periods=10).std().shift(1)          # known before the day starts
    U = sd.reindex(range(len(P))).ffill().to_numpy()
    return P, W, Bv, U


def replay(S, window, firm, sizing, coin=False, seed=5, with_funded=True, ch_days=None, f_sizing=None):
    R = FIRMS[firm]
    P, W, Bv, U = day_inputs(S)
    d = S['date'].to_numpy()
    idx = np.where((d >= window[0]) & (d <= window[1]))[0]
    end = idx[-1] + 1
    rng = np.random.default_rng(seed)
    ad, f = sizing[0] == 'adaptive', sizing[1]
    hz = ch_days or CH_DAYS
    fad, ff = (f_sizing[0] == 'adaptive', f_sizing[1]) if f_sizing else (ad, f)
    res = []
    for s in idx[: len(idx) - min(hz, CH_DAYS) // 2]:
        flip = rng.random(hz + FUND_DAYS) < 0.5 if coin else np.zeros(hz + FUND_DAYS, bool)
        st, nd, bal = challenge(P, W, Bv, U, s, end, flip[:hz], hz, R['target'], R['mdd'], R['dll'], R['cons'],
                                R['min_days'], R['maxc'], R['intraday'], ad, f)
        row = dict(status=int(st), days=int(nd))
        if st == 1 and with_funded:
            fs = s + nd
            alive, paid, npay, fd = funded(P, W, Bv, U, fs, end, flip[hz:], R['mdd'], R['f_dll'], R['maxc'],
                                           R['intraday'], fad, ff, R['f_wins'], R['f_win'], R['f_pct'], R['f_cap'],
                                           R['f_min'], R['f_split'], R['f_post'])
            row.update(f_alive=int(alive), f_paid=float(paid), f_npay=int(npay), f_days=int(fd), f_full=fd >= FUND_DAYS)
        res.append(row)
    X = pd.DataFrame(res)
    passed = X[X['status'] == 1]
    fee = R['fee_once'] + R['fee_month'] * np.ceil(np.maximum(X['days'], 1) / 21) + R['fee_activate'] * (X['status'] == 1)
    # survival: passes whose funded account either failed or completed 120 days (alive ones cut off by the end of the data are excluded)
    full = passed[(passed['f_alive'] == 0) | passed['f_full']] if len(passed) and 'f_alive' in passed else passed
    out = dict(firm=firm, sizing=f'{sizing[0]} {sizing[1]}', funded_sizing=f'{fad and "adaptive" or "fixed"} {ff}', coin=coin, starts=len(X),
               pass_rate=round(float((X['status'] == 1).mean()), 3), fail_rate=round(float((X['status'] == 0).mean()), 3),
               med_days=float(passed['days'].median()) if len(passed) else None)
    if with_funded and len(passed):
        out.update(funded_survive_120d=round(float(full['f_alive'].mean()), 3) if len(full) else None,
                   payouts_per_pass=round(float(passed['f_paid'].mean())),
                   got_a_payout=round(float((passed['f_npay'] > 0).mean()), 3),
                   ev_per_attempt=round(float((X['status'] == 1).mean() * passed['f_paid'].mean() - fee.mean())))
    return out
