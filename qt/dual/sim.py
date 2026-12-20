"""Topstep 50K Combine / XFA simulator for a merged two-engine trade stream with per-engine contract counts.

Same rules and intraday model as qt/topstep/sim.py (help.topstep.com, read 2026-12-06): $3,000 target, $2,000 MLL
trailing the end-of-day balance (locks at start), breached in real time on the trade's worst open P&L, 55% consistency,
2 minimum trading days, optional firm Daily Loss Limit (flatten + stop for the day, not a violation). Difference: each
trade carries its engine's base contract count (Noise n_N, ORB n_O); the size rules (half size after L losing days,
1 MNQ within near_x of the target, no entries after +dps on the day, no entries within $150 of the MLL) apply to that
base. With n_O = 0 and the pre-registered primary policy it reproduces qt.topstep.sim exactly (checked in tests)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numba import njit

TARGET, MDD, CONS, MIN_DAYS = 3000.0, 2000.0, 0.55, 2


SIZE_MODES = {'fixed': 0, 'room': 1, 'risk': 2, 'room_risk': 3}


def pol(nN=3, nO=0, dps=1350.0, firm_dll=1000.0, consec_L=2, consec_mult=0.5, near_x=1000.0, near_n=1, floor_buf=150.0,
        size='fixed', f=0.0, R=0.0, nmax=3):
    """size: 'fixed' = nN / nO contracts; 'room' = floor(f x room-to-MLL / trade risk $); 'risk' = floor(R / trade risk $);
    'room_risk' = the smaller of the two. Dynamic sizes are clamped to [1, nmax] (Noise engine; ORB keeps nO)."""
    return np.array([nN, nO, dps, firm_dll, consec_L, consec_mult, near_x, near_n, floor_buf,
                     SIZE_MODES[size], f, R, nmax], float)


PRIMARY = dict(nN=3, nO=0)          # the pre-registered Noise primary (taper) policy


def prepare(T: pd.DataFrame, sessions, scale=None) -> dict:
    """T: date, pnl, mae, risk (per 1 contract, $), entry_min, strategy ('noise'/'orb')."""
    T = T.copy()
    T['date'] = pd.to_datetime(T['date']).dt.date
    T = T.sort_values(['date', 'entry_min'])
    S = np.array(sorted(set(sessions) | set(T['date'])))
    idx = {d: i for i, d in enumerate(S)}
    cnt = np.zeros(len(S) + 1, np.int64)
    for d in T['date']:
        cnt[idx[d] + 1] += 1
    k = 1.0 if scale is None else scale
    return dict(dates=S, ptr=np.cumsum(cnt), pnl=T['pnl'].to_numpy(float) * k,
                mae=np.minimum(T['mae'].to_numpy(float), 0.0) * k, risk=T['risk'].to_numpy(float) * k,
                eng=(T['strategy'].to_numpy() == 'orb').astype(np.int64))


@njit(cache=True)
def _n(p, eng, remaining, consec, room, risk):
    n = p[0] if eng == 0 else p[1]
    if n <= 0:
        return 0
    mode = int(p[9])
    if eng == 0 and mode > 0:
        a = 1e9; b = 1e9
        if mode == 1 or mode == 3:
            a = math.floor(p[10] * room / max(risk, 1.0))
        if mode == 2 or mode == 3:
            b = math.floor(p[11] / max(risk, 1.0))
        n = max(1.0, min(p[12], min(a, b)))
    if p[4] > 0 and consec >= p[4]:
        n = max(1.0, math.floor(n * p[5]))
    if p[6] > 0 and remaining <= p[6]:
        n = min(n, p[7])
    return int(n)


@njit(cache=True)
def _day(p, s, ptr, pnl, mae, eng, risk, bal, mll, target, consec):
    day = 0.0; traded = False
    for j in range(ptr[s], ptr[s + 1]):
        if p[2] > 0 and day >= p[2]:
            break
        n = _n(p, eng[j], target - (bal + day), consec, bal + day - mll, risk[j])
        if n == 0:
            continue
        if bal + day - mll <= p[8]:
            break                                   # within the liquidation buffer: no new entries
        traded = True
        worst = n * mae[j]
        room_mll = bal + day - mll
        room_cap = 1e18
        if p[3] > 0:
            room_cap = p[3] + day
        if -worst >= room_mll and room_mll <= room_cap:
            return day - room_mll, True, traded
        if -worst >= room_cap:
            day = day - room_cap - 1.0 * n
            break
        day += n * pnl[j]
    return day, False, traded


@njit(cache=True)
def eval_run(p, s0, horizon, ptr, pnl, mae, eng, risk):
    N = len(ptr) - 1
    bal, peak, best, days, consec = 0.0, 0.0, 0.0, 0, 0
    target = TARGET
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return 2, k
        mll = min(peak - MDD, 0.0)
        d, br, tr = _day(p, s, ptr, pnl, mae, eng, risk, bal, mll, target, consec)
        if br:
            return 0, k + 1
        bal += d
        if tr:
            days += 1
        if d > best:
            best = d
            target = max(TARGET, best / CONS)
        consec = consec + 1 if d < 0 else (0 if d > 0 else consec)
        peak = max(peak, bal)
        if bal >= target and days >= MIN_DAYS:
            return 1, k + 1
    return 2, horizon


@njit(cache=True)
def funded_run(p, s0, horizon, ptr, pnl, mae, eng, risk, cap, cushion):
    """XFA Standard path. Returns (breach offset or -1 / -2 out of data, n payouts, paid net of split)."""
    N = len(ptr) - 1
    bal, peak, consec = 0.0, 0.0, 0
    paid_any = False; win5 = 0; net_c = 0.0; npay = 0; paid = 0.0
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return -2, npay, paid
        mll = 0.0 if paid_any else min(peak - MDD, 0.0)
        d, br, tr = _day(p, s, ptr, pnl, mae, eng, risk, bal, mll, 1e18, consec)
        if br:
            return k, npay, paid
        bal += d; peak = max(peak, bal)
        consec = consec + 1 if d < 0 else (0 if d > 0 else consec)
        net_c += d
        if d >= 150.0:
            win5 += 1
        if win5 >= 5 and (net_c > 0.0 or not paid_any):
            amt = min(0.5 * bal, cap, bal - cushion)
            if amt >= 125.0:
                bal -= amt; paid += 0.9 * amt; npay += 1; paid_any = True; peak = bal
                win5 = 0; net_c = 0.0
    return -1, npay, paid


def run_all(H, p, start, end, horizon=250):
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(start).date())); s1 = int(np.searchsorted(D, pd.Timestamp(end).date(), 'right'))
    st = np.empty(s1 - s0, np.int64); used = np.empty(s1 - s0, np.int64)
    for i, s in enumerate(range(s0, s1)):
        st[i], used[i] = eval_run(p, s, horizon, H['ptr'], H['pnl'], H['mae'], H['eng'], H['risk'])
    keep = ~((st == 2) & (np.arange(s0, s1) + used >= len(D)))
    return pd.DataFrame(dict(start=D[s0:s1][keep], st=st[keep], used=used[keep]))


def eval_stats(Rr, within=(2, 5, 10, 20)) -> dict:
    if not len(Rr):
        return {}
    st = Rr['st'].to_numpy(); u = Rr['used'].to_numpy()
    out = dict(n=int(len(Rr)))
    for w in within:
        out[f'pass_{w}'] = round(float(((st == 1) & (u <= w)).mean()), 4)
        out[f'fail_{w}'] = round(float(((st == 0) & (u <= w)).mean()), 4)
    out['pass_final'] = round(float((st == 1).mean()), 4)
    out['fail_final'] = round(float((st == 0).mean()), 4)
    out['median_sessions_to_pass'] = float(np.median(u[st == 1])) if (st == 1).any() else None
    return out


def funded_all(H, p, start, end, horizon=120, cap=4000.0, cushion=2500.0):
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(start).date())); s1 = int(np.searchsorted(D, pd.Timestamp(end).date(), 'right'))
    rows = []
    for s in range(s0, s1):
        b, npay, paid = funded_run(p, s, horizon, H['ptr'], H['pnl'], H['mae'], H['eng'], H['risk'], cap, cushion)
        if b == -2:
            continue
        rows.append((D[s], b, npay, paid))
    F = pd.DataFrame(rows, columns=['start', 'breach', 'npay', 'paid'])
    return dict(n=len(F), alive_120=round(float((F['breach'] < 0).mean()), 4), paid_120=round(float(F['paid'].mean()), 0),
                p_payout=round(float((F['npay'] >= 1).mean()), 4))


def boot_ci(Rr, key, n=1000, seed=3, block=21, within=(2, 5, 10)):
    """Block bootstrap over start dates (overlapping attempts are dependent): 90% CI of a pass/fail share."""
    st = Rr['st'].to_numpy(); u = Rr['used'].to_numpy()
    if key.startswith('pass_') or key.startswith('fail_'):
        typ, w = key.split('_')
        x = ((st == (1 if typ == 'pass' else 0)) & ((u <= int(w)) if w != 'final' else True)).astype(float)
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(len(x) / block))
    st0 = rng.integers(0, max(1, len(x) - block), (n, nb))
    idx = (st0[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(x)]
    m = x[idx].mean(1)
    return round(float(np.quantile(m, 0.05)), 3), round(float(np.quantile(m, 0.95)), 3)
