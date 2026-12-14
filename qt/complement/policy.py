"""Phase-2 Combine policy search and funded-stage grid (PROTOCOL_PHASE2.md). MNQ Noise entries/exits unchanged.

Same rules and intraday model as qt/dual/sim.py (copied so the shared simulator is not modified), plus two step-sizing
modes: 'cushion' = n_lo until the MLL cushion (balance - MLL) exceeds a threshold, then n_hi; 'profit' = n_hi until the
balance is up by a threshold, then n_lo. Funded: daily loss stop, cushion kept, payout only above cushion + buffer."""
from __future__ import annotations

import itertools
import json
import math

import numpy as np
import pandas as pd
from numba import njit

from qt.dual import sim as S
from . import prop as P
from .study import CONF, OUT

TARGET, MDD, CONS, MIN_DAYS = 3000.0, 2000.0, 0.55, 2
TS_DEV = ('2017-01-01', '2022-12-31')


def pol(n=3, dps=1350.0, dll=1000.0, taper=True, step='off', n_lo=2, n_hi=3, thr=0.0):
    mode = {'off': 0, 'cushion': 1, 'profit': 2}[step]
    return np.array([n, dps, dll, 2.0 if taper else 0.0, 0.5, 1000.0 if taper else 0.0, 1.0, 150.0, mode, n_lo, n_hi, thr])


@njit(cache=True)
def _n(p, bal_day, room, remaining, consec):
    n = p[0]
    mode = int(p[8])
    if mode == 1:
        n = p[10] if room >= p[11] else p[9]
    elif mode == 2:
        n = p[9] if bal_day >= p[11] else p[10]
    if p[3] > 0 and consec >= p[3]:
        n = max(1.0, math.floor(n * p[4]))
    if p[5] > 0 and remaining <= p[5]:
        n = min(n, p[6])
    return n


@njit(cache=True)
def _day(p, s, ptr, pnl, mae, bal, mll, target, consec):
    day = 0.0; traded = False
    for j in range(ptr[s], ptr[s + 1]):
        if p[1] > 0 and day >= p[1]:
            break
        room = bal + day - mll
        n = _n(p, bal + day, room, target - (bal + day), consec)
        if room <= p[7]:
            break
        traded = True
        worst = n * mae[j]
        room_cap = 1e18
        if p[2] > 0:
            room_cap = p[2] + day
        if -worst >= room and room <= room_cap:
            return day - room, True, traded
        if -worst >= room_cap:
            day = day - room_cap - 1.0 * n
            break
        day += n * pnl[j]
    return day, False, traded


@njit(cache=True)
def eval_run(p, s0, horizon, ptr, pnl, mae):
    N = len(ptr) - 1
    bal, peak, best, days, consec = 0.0, 0.0, 0.0, 0, 0
    target = TARGET
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return 2, k
        mll = min(peak - MDD, 0.0)
        d, br, tr = _day(p, s, ptr, pnl, mae, bal, mll, target, consec)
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
def funded_run(n, dll, cushion, buffer, cap, s0, horizon, ptr, pnl, mae):
    """XFA Standard: n contracts, firm daily loss stop dll (0 = none), payout (50% of balance, <= cap, keep cushion)
    requested once 5 winning days >= $150 AND balance >= cushion + buffer. Returns (breach offset | -1 | -2, payouts, paid)."""
    p = np.array([n, 0.0, dll, 0.0, 0.5, 0.0, 1.0, 0.0, 0.0, n, n, 0.0])
    N = len(ptr) - 1
    bal, peak, consec = 0.0, 0.0, 0
    paid_any = False; win5 = 0; net_c = 0.0; npay = 0; paid = 0.0
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return -2, npay, paid
        mll = 0.0 if paid_any else min(peak - MDD, 0.0)
        d, br, tr = _day(p, s, ptr, pnl, mae, bal, mll, 1e18, consec)
        if br:
            return k, npay, paid
        bal += d; peak = max(peak, bal)
        consec = consec + 1 if d < 0 else (0 if d > 0 else consec)
        net_c += d
        if d >= 150.0:
            win5 += 1
        if win5 >= 5 and (net_c > 0.0 or not paid_any) and bal >= cushion + buffer:
            amt = min(0.5 * bal, cap, bal - cushion)
            if amt >= 125.0:
                bal -= amt; paid += 0.9 * amt; npay += 1; paid_any = True; peak = bal
                win5 = 0; net_c = 0.0
    return -1, npay, paid


def _range(H, a, b):
    D = H['dates']
    return int(np.searchsorted(D, pd.Timestamp(a).date())), int(np.searchsorted(D, pd.Timestamp(b).date(), 'right'))


def eval_stats(H, p, a, b, horizon=250):
    s0, s1 = _range(H, a, b)
    st = []; us = []
    for s in range(s0, s1):
        x, u = eval_run(p, s, horizon, H['ptr'], H['pnl'], H['mae'])
        if x == 2 and s + u >= len(H['dates']):
            continue
        st.append(x); us.append(u)
    st = np.array(st); us = np.array(us)
    out = dict(n=int(len(st)), pass_final=float((st == 1).mean()), fail_final=float((st == 0).mean()),
               median=float(np.median(us[st == 1])) if (st == 1).any() else None)
    for w in (2, 5, 10, 20):
        out[f'pass_{w}'] = float(((st == 1) & (us <= w)).mean()); out[f'fail_{w}'] = float(((st == 0) & (us <= w)).mean())
    return out


def funded_stats(H, cfg, a, b, horizon=250):
    s0, s1 = _range(H, a, b)
    rows = []
    for s in range(s0, s1):
        br, npay, paid = funded_run(cfg['n'], cfg['dll'], cfg['cushion'], cfg['buffer'], 4000.0, s, horizon,
                                    H['ptr'], H['pnl'], H['mae'])
        if br == -2:
            continue
        rows.append((br, npay, paid))
    R = np.array(rows, float)
    return dict(n=len(R), alive=float((R[:, 0] < 0).mean()), alive120=float(((R[:, 0] < 0) | (R[:, 0] >= 120)).mean()),
                paid_mean=float(R[:, 2].mean()), p_payout=float((R[:, 1] >= 1).mean()))


def main():
    sessions = P.sessions_all()
    X = P.load_trades('MNQ', 'N', 'noise')
    H = S.prepare(P.to_stream(X, 1.0, 'MNQ Noise'), sessions)
    rows = []
    grid = []
    for n, dps, dll, taper in itertools.product((2, 3), (0.0, 900.0, 1350.0), (600.0, 1000.0), (True, False)):
        grid.append(dict(n=n, dps=dps, dll=dll, taper=taper, step='off'))
    for dps, dll, taper in itertools.product((0.0, 900.0, 1350.0), (600.0, 1000.0), (True, False)):
        grid.append(dict(n=3, dps=dps, dll=dll, taper=taper, step='cushion', n_lo=2, n_hi=3, thr=2500.0))
        grid.append(dict(n=3, dps=dps, dll=dll, taper=taper, step='profit', n_lo=2, n_hi=3, thr=1500.0))
    for g in grid:
        p = pol(**g)
        d = eval_stats(H, p, *TS_DEV); c = eval_stats(H, p, *CONF)
        rows.append({**{f'cfg_{k}': v for k, v in g.items()}, **{f'dev_{k}': v for k, v in d.items()},
                     **{f'conf_{k}': v for k, v in c.items()}})
    G = pd.DataFrame(rows)
    appr = G[(G.cfg_n == 3) & (G.cfg_dps == 1350) & (G.cfg_dll == 1000) & G.cfg_taper & (G.cfg_step == 'off')].iloc[0]
    G['dev_meets'] = (G.dev_pass_final >= 0.65) & (G.dev_median <= appr.dev_median + 5) & (G.dev_fail_20 <= appr.dev_fail_20)
    G['conf_meets'] = (G.conf_pass_final >= 0.65) & (G.conf_median <= appr.conf_median + 5) & (G.conf_fail_20 <= appr.conf_fail_20)
    G.to_csv(OUT / 'policy_grid.csv', index=False)
    # funded grid
    fr = []
    for n, dll, cush, buf in itertools.product((1, 2), (0.0, 500.0, 750.0), (1500.0, 2500.0, 3500.0), (0.0, 1000.0)):
        cfg = dict(n=float(n), dll=dll, cushion=cush, buffer=buf)
        d = funded_stats(H, cfg, *TS_DEV); c = funded_stats(H, cfg, '2023-01-01', '2025-11-30')
        fr.append({**{f'cfg_{k}': v for k, v in cfg.items()}, **{f'dev_{k}': v for k, v in d.items()},
                   **{f'conf_{k}': v for k, v in c.items()}})
    F = pd.DataFrame(fr)
    F.to_csv(OUT / 'funded_grid.csv', index=False)
    ok = F[F.dev_alive >= 0.80]
    pick = ok.sort_values('dev_paid_mean', ascending=False).iloc[0].to_dict() if len(ok) else None
    res = dict(approved=appr.to_dict(), meets_dev=G[G.dev_meets].to_dict('records'),
               meets_both=G[G.dev_meets & G.conf_meets].to_dict('records'),
               best_dev_score=G.assign(sc=G.dev_pass_final + G.dev_pass_20 - G.dev_fail_20).sort_values('sc', ascending=False).head(5).to_dict('records'),
               funded_pick=pick,
               funded_current=F[(F.cfg_n == 1) & (F.cfg_dll == 0) & (F.cfg_cushion == 2500) & (F.cfg_buffer == 0)].iloc[0].to_dict())
    (OUT / 'policy.json').write_text(json.dumps(res, indent=1, default=str))
    return G, F, res


if __name__ == '__main__':
    G, F, res = main()
    pd.set_option('display.width', 250)
    print(G.sort_values('conf_pass_final', ascending=False)[['cfg_n', 'cfg_dps', 'cfg_dll', 'cfg_taper', 'cfg_step', 'dev_pass_final', 'dev_median', 'dev_fail_20', 'conf_pass_final', 'conf_median', 'conf_pass_20', 'conf_fail_20', 'dev_meets', 'conf_meets']].head(20).to_string())
    print(json.dumps({k: res[k] for k in ('approved', 'funded_pick', 'funded_current')}, indent=1, default=str))
    print('meets dev:', len(res['meets_dev']), 'meets both:', len(res['meets_both']))
