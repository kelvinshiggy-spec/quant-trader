"""Topstep 50K Combine simulator for the Dec 14 risk adjustments (protocol: qt/riskadj/PROTOCOL.md).

Same rules and intraday model as qt/dual/sim.py (checked: fixed 3 MNQ from a fresh account reproduces it). Adds
(1) the risk-allowance rule: contracts = the most that fit the chosen allowance (own daily room and/or MLL cushion) at
the trade's full worst loss (stop + 8 ticks slippage + fees); 'allow' skips when none fits, 'fit' never goes below 1;
(2) balance tiers for the maximum size (1 -> 2 -> 3 MNQ); (3) loss-streak stop, re-entry cooldown and whipsaw filters;
(4) starts from any account state (today's real Combine balance) and session sequences (Monte Carlo)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from numba import njit

TARGET, MDD, CONS, MIN_DAYS = 3000.0, 2000.0, 0.55, 2
NEVER = 1e9
MODES = {'fixed': 0, 'allow': 1, 'fit': 2}


def pol(mode='allow', n=1, P2=NEVER, P3=NEVER, f=1.0, dps=1350.0, firm_dll=1000.0, own_cap=950.0, near_x=1000.0,
        near_n=1, consec_L=2, consec_mult=0.5, floor_buf=150.0, dll_buf=50.0, slipfee=4.0 + 0.26, stop_k=0, cool=0.0,
        whip=0, use_day=1, use_mll=1, C2=NEVER, C3=NEVER, streak=0):
    """mode 'fixed' = n contracts; 'allow' = allowance sizing, skip when 0 fit; 'fit' = allowance sizing, at least 1.
    n_max = 1 below balance P2, 2 below P3, else 3 (and never above n in 'fixed').
    use_day / use_mll: which allowance terms apply (daily room = min(firm DLL room - buffer, own cap room);
    MLL = f x cushion - floor_buf). stop_k: no entries after k losing trades today. cool: minutes after a losing exit
    with no new entry. whip: no entry against the direction of a losing trade the same day.
    C2 / C3: n_max by start-of-day cushion (balance - MLL) instead of balance (Amendment 2).
    streak: no entries after this many losing trades IN A ROW in the session (production: 3; 0 = off, as in the
    Dec 13-14 studies)."""
    return np.array([MODES[mode], n, P2, P3, f, dps, firm_dll, own_cap, near_x, near_n, consec_L, consec_mult, floor_buf,
                     dll_buf, slipfee, stop_k, cool, whip, use_day, use_mll, C2, C3, streak], float)


@njit(cache=True)
def _day(p, s, ptr, pnl, mae, risk, side, eb, xb, bal, mll, target, consec):
    """Returns (day P&L, breached, traded, skipped trades)."""
    day = 0.0; traded = False; skipped = 0; losers = 0; run = 0
    last_loss_x = -1.0; last_loss_side = 0
    nmax = 1.0 if bal < p[2] else (2.0 if bal < p[3] else 3.0)
    if p[20] < NEVER:
        cush = bal - mll
        nmax = 1.0 if cush < p[20] else (2.0 if cush < p[21] else 3.0)
    if p[0] == 0:
        nmax = min(nmax, p[1]) if p[2] < NEVER or p[3] < NEVER else p[1]
    for j in range(ptr[s], ptr[s + 1]):
        if p[5] > 0 and day >= p[5]:
            break
        room_mll = bal + day - mll
        if room_mll <= p[12]:
            break                                       # within the liquidation buffer: no new entries
        if p[7] > 0 and day <= -p[7]:
            break                                       # own (internal) daily loss limit
        if p[15] > 0 and losers >= p[15]:
            break                                       # loss-streak stop for the day
        if p[22] > 0 and run >= p[22]:
            break                                       # production breaker: N losing trades in a row
        if p[16] > 0 and last_loss_x >= 0 and eb[j] - last_loss_x < p[16]:
            skipped += 1
            continue                                    # re-entry cooldown
        if p[17] > 0 and last_loss_side != 0 and side[j] == -last_loss_side:
            skipped += 1
            continue                                    # whipsaw filter
        if p[0] >= 1:
            w = risk[j] + p[14]
            allow = 1e18
            if p[18] > 0:
                allow = min(allow, p[6] + day - p[13])
                if p[7] > 0:
                    allow = min(allow, p[7] + day)
            if p[19] > 0:
                allow = min(allow, p[4] * room_mll - p[12])
            n = min(nmax, math.floor(allow / w)) if allow > 0 else 0.0
            if p[0] == 2:
                n = max(1.0, n)
        else:
            n = nmax
        if n > 0 and p[10] > 0 and consec >= p[10]:
            n = max(1.0, math.floor(n * p[11]))
        if n > 0 and p[8] > 0 and target - (bal + day) <= p[8]:
            n = min(n, p[9])
        if n <= 0:
            skipped += 1
            continue
        traded = True
        worst = n * mae[j]
        room_cap = p[6] + day if p[6] > 0 else 1e18
        if -worst >= room_mll and room_mll <= room_cap:
            return day - room_mll, True, traded, skipped
        if -worst >= room_cap:
            day = day - room_cap - 1.0 * n
            break
        r = n * pnl[j]
        day += r
        if r < 0:
            losers += 1; run += 1; last_loss_x = xb[j]; last_loss_side = side[j]
        else:
            run = 0
    return day, False, traded, skipped


@njit(cache=True)
def eval_seq(p, seq, ptr, pnl, mae, risk, side, eb, xb, bal0, peak0, best0, days0, consec0):
    """Runs the Combine over the sessions in seq. Returns (status 1 pass / 0 fail / 2 open, sessions used, trades
    skipped, final balance, lowest end-of-day balance)."""
    bal, peak, best, days, consec = bal0, peak0, best0, days0, consec0
    target = max(TARGET, best / CONS)
    sk = 0; low = bal0
    for k in range(len(seq)):
        mll = min(peak - MDD, 0.0)
        d, br, tr, ns = _day(p, seq[k], ptr, pnl, mae, risk, side, eb, xb, bal, mll, target, consec)
        sk += ns
        if br:
            return 0, k + 1, sk, mll, mll
        bal += d
        low = min(low, bal)
        if tr:
            days += 1
        if d > best:
            best = d
            target = max(TARGET, best / CONS)
        consec = consec + 1 if d < 0 else (0 if d > 0 else consec)
        peak = max(peak, bal)
        if bal >= target and days >= MIN_DAYS:
            return 1, k + 1, sk, bal, low
    return 2, len(seq), sk, bal, low


STATES = {'today': dict(bal0=-1009.32, peak0=0.0, best0=0.0, days0=1, consec0=1),
          'fresh': dict(bal0=0.0, peak0=0.0, best0=0.0, days0=0, consec0=0)}


def _args(H, state):
    z = STATES[state]
    return (H['ptr'], H['pnl'], H['mae'], H['risk'], H['side'], H['eb'], H['xb'], z['bal0'], z['peak0'], z['best0'],
            z['days0'], z['consec0'])


def run_all(H, p, start, end, state='today', horizon=250):
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(start).date())); s1 = int(np.searchsorted(D, pd.Timestamp(end).date(), 'right'))
    rows = []
    a = _args(H, state)
    for s in range(s0, s1):
        if s + horizon > len(D):
            seq = np.arange(s, len(D))
        else:
            seq = np.arange(s, s + horizon)
        st, u, sk, bal, low = eval_seq(p, seq, *a)
        if st == 2 and len(seq) < horizon:
            continue                                    # ran out of data: not counted
        rows.append((D[s], st, u, sk, bal, low))
    return pd.DataFrame(rows, columns=['start', 'st', 'used', 'skipped', 'bal', 'low'])


def monte_carlo(H, p, state='today', n=5000, horizon=250, block=20, seed=11, lo=0, hi=None):
    """Sessions resampled in blocks of `block` consecutive sessions from [lo, hi)."""
    hi = len(H['dates']) if hi is None else hi
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(horizon / block))
    st0 = rng.integers(lo, hi - block, (n, nb))
    seqs = (st0[:, :, None] + np.arange(block)).reshape(n, -1)[:, :horizon]
    a = _args(H, state)
    rows = [eval_seq(p, seqs[i].astype(np.int64), *a) for i in range(n)]
    return pd.DataFrame(rows, columns=['st', 'used', 'skipped', 'bal', 'low'])


def stats(Rr, within=(5, 10, 20, 30, 60)) -> dict:
    st = Rr['st'].to_numpy(); u = Rr['used'].to_numpy()
    out = dict(n=int(len(Rr)))
    for w in within:
        out[f'pass_{w}'] = round(float(((st == 1) & (u <= w)).mean()), 4)
        out[f'fail_{w}'] = round(float(((st == 0) & (u <= w)).mean()), 4)
    out['pass_final'] = round(float((st == 1).mean()), 4)
    out['fail_final'] = round(float((st == 0).mean()), 4)
    out['open_250'] = round(float((st == 2).mean()), 4)
    out['median_sessions_to_pass'] = float(np.median(u[st == 1])) if (st == 1).any() else None
    out['skipped_per_attempt'] = round(float(Rr['skipped'].mean()), 2)
    out['mean_end_pnl'] = round(float(Rr['bal'].mean()), 0)
    out['p10_end_pnl'] = round(float(Rr['bal'].quantile(0.1)), 0)
    out['p10_low_bal'] = round(float(Rr['low'].quantile(0.1)), 0)
    return out


def prepare(X: pd.DataFrame, sessions) -> dict:
    """Per-contract stream with side and entry/exit minute (for the cooldown and whipsaw rules)."""
    T = X.copy()
    T['date'] = pd.to_datetime(T['date']).dt.date
    T = T.sort_values(['date', 'eb'])
    S = np.array(sorted(set(sessions) | set(T['date'])))
    idx = {d: i for i, d in enumerate(S)}
    cnt = np.zeros(len(S) + 1, np.int64)
    for d in T['date']:
        cnt[idx[d] + 1] += 1
    return dict(dates=S, ptr=np.cumsum(cnt), pnl=T['usd_now'].to_numpy(float),
                mae=np.minimum(T['mae_usd_now'].to_numpy(float), 0.0), risk=T['risk_usd_now'].to_numpy(float),
                side=T['side'].to_numpy(np.int64), eb=T['eb'].to_numpy(float), xb=T['xb'].to_numpy(float))
