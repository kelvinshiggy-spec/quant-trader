"""Research only: Combine pass/fail odds from the account's CURRENT state (not from a fresh $50,000 start).

Replays every historical MNQ Noise start date (same trade stream and intraday breach model as qt/complement/policy.py)
starting from a given balance, trailing-MLL peak, trading-day count and best day. Compares the pre-trade guard
variants offered in the Combine thread: none / skip if a full stop (+ fees and slippage) could reach the MLL /
skip if it could go below an internal checkpoint. Nothing here touches the production bot.

    python -m qt.complement.state_odds 48990.68 1   # balance, trading days so far
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from qt.dual import sim as S
from . import prop as P
from .study import CONF, OUT

START, TARGET, MDD, CONS, MIN_DAYS, DLL = 50000.0, 3000.0, 2000.0, 0.55, 2, 1000.0
TS_DEV = ('2017-01-01', '2022-12-31')
COST = 5.0  # $ per contract: round-trip fees + ~2 ticks extra slippage on the stop


def run_one(H, s0, horizon, n, bal, peak, days, best, guard_floor):
    """guard_floor: None = no guard; else skip a trade when bal+day - n*(risk+COST) < guard_floor (relative to START)."""
    ptr, pnl, mae, risk = H['ptr'], H['pnl'], H['mae'], H['risk']
    N = len(ptr) - 1
    target = max(TARGET, best / CONS)
    taken = skipped = 0
    for k in range(horizon):
        s = s0 + k
        if s >= N:
            return 2, k, taken, skipped
        mll = min(peak - MDD, 0.0)
        day = 0.0; traded = False; broke = False
        for j in range(ptr[s], ptr[s + 1]):
            room = bal + day - mll
            if guard_floor is not None and bal + day - n * (risk[j] + COST) < guard_floor(mll):
                skipped += 1
                continue
            taken += 1; traded = True
            if -n * mae[j] >= room and room <= DLL + day:
                broke = True; break
            if -n * mae[j] >= DLL + day:        # firm daily loss limit hit before the MLL
                day = day - (DLL + day) - n; break
            day += n * pnl[j]
        if broke:
            return 0, k + 1, taken, skipped
        bal += day
        if traded:
            days += 1
        if day > best:
            best = day; target = max(TARGET, best / CONS)
        peak = max(peak, bal)
        if bal >= target and days >= MIN_DAYS:
            return 1, k + 1, taken, skipped
    return 2, horizon, taken, skipped


def stats(H, a, b, horizon, **kw):
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(a).date())); s1 = int(np.searchsorted(D, pd.Timestamp(b).date(), 'right'))
    R = []
    for s in range(s0, s1):
        x, u, t, sk = run_one(H, s, horizon, **kw)
        if x == 2 and s + u >= len(D):
            continue
        R.append((x, u, t, sk))
    R = np.array(R, float)
    st, us = R[:, 0], R[:, 1]
    out = dict(starts=len(R), pass_final=float((st == 1).mean()), fail_final=float((st == 0).mean()),
               median_sessions_to_pass=float(np.median(us[st == 1])) if (st == 1).any() else None,
               skipped_share=float(R[:, 3].sum() / max(R[:, 2].sum() + R[:, 3].sum(), 1)))
    for w in (5, 10, 20, 40):
        out[f'pass_{w}'] = float(((st == 1) & (us <= w)).mean()); out[f'fail_{w}'] = float(((st == 0) & (us <= w)).mean())
    return out


def main(balance=48990.68, days=1, best=0.0, n=1, horizon=250):
    X = P.load_trades('MNQ', 'N', 'noise')
    H = S.prepare(P.to_stream(X, 1.0, 'MNQ Noise'), P.sessions_all())
    bal0 = balance - START
    guards = {'none': None,
              'mll': lambda mll: mll + 0.01,                   # never let a full stop reach the $48,000 limit
              'checkpoint_48400': lambda mll: -1600.0}         # never let a full stop go below $48,400
    res = dict(state=dict(balance=balance, mll=START - MDD, trading_days=days, best_day=best, contracts=n,
                          to_target=START + TARGET - balance, room=balance - (START - MDD)), results={})
    for g, f in guards.items():
        res['results'][g] = {lab: stats(H, *per, horizon, n=n, bal=bal0, peak=0.0, days=days, best=best, guard_floor=f)
                             for lab, per in (('dev_2017_22', TS_DEV), ('conf_2023_26', CONF))}
    fresh = {lab: stats(H, *per, horizon, n=n, bal=0.0, peak=0.0, days=0, best=0.0, guard_floor=None)
             for lab, per in (('dev_2017_22', TS_DEV), ('conf_2023_26', CONF))}
    res['fresh_start_same_size'] = fresh
    (OUT / 'state_odds.json').write_text(json.dumps(res, indent=1))
    return res


if __name__ == '__main__':
    a = [float(x) for x in sys.argv[1:]]
    r = main(*(a[:1] or [48990.68]), *([int(a[1])] if len(a) > 1 else []))
    print(json.dumps(r, indent=1))
