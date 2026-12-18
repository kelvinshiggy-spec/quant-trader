"""Phase 3 (PROTOCOL_PHASE3.md): sizing / guard / daily-rule candidates vs the 1 MNQ baseline, replayed from the
Combine's current state on every historical start date. Research only.

    python -m qt.complement.phase3 BALANCE TRADING_DAYS BEST_DAY
"""
from __future__ import annotations

import json
import math
import sys

import numpy as np
import pandas as pd

from qt.dual import sim as S
from . import prop as P
from .study import CONF, OUT

START, TARGET, MDD, CONS, MIN_DAYS, DLL = 50000.0, 3000.0, 2000.0, 0.55, 2, 1000.0
TS_DEV = ('2017-01-01', '2022-12-31')
COST = 5.0
FEE_MONTH = 49.0 + 14.50
HORIZON = 250

CANDS = {
    'B0 baseline 1 MNQ': dict(),
    'G1 MLL guard': dict(guard='mll'),
    'G2 $48,400 guard': dict(guard='chk'),
    'S1 2 MNQ if room>=2.5k': dict(step=2500.0),
    'S2 2 MNQ if room>=3k': dict(step=3000.0),
    'S3 risk 25% of room': dict(frac=0.25),
    'S4 risk 33% of room': dict(frac=0.33),
    'S5 2 MNQ if stop<$300': dict(eqrisk=300.0),
    'D1 stop after a loss': dict(one_loss=True),
    'S3+G1': dict(frac=0.25, guard='mll'),
    'S5+D1': dict(eqrisk=300.0, one_loss=True),
}


def size(c, room, risk):
    n = 1
    if 'step' in c:
        n = 2 if room >= c['step'] else 1
    if 'frac' in c:
        n = int(min(3, max(1, math.floor(c['frac'] * room / max(risk, 1.0)))))
    if 'eqrisk' in c:
        n = 2 if risk < c['eqrisk'] else 1
    return n


def run_one(H, s0, c, bal, peak, days, best):
    ptr, pnl, mae, risk = H['ptr'], H['pnl'], H['mae'], H['risk']
    N = len(ptr) - 1
    target = max(TARGET, best / CONS)
    taken = 0
    eq_peak = bal; maxdd = 0.0
    for k in range(HORIZON):
        s = s0 + k
        if s >= N:
            return 2, k, taken, maxdd
        mll = min(peak - MDD, 0.0)
        day = 0.0; traded = False; broke = False
        for j in range(ptr[s], ptr[s + 1]):
            room = bal + day - mll
            n = size(c, room, risk[j])
            g = c.get('guard')
            if g:
                floor_ = mll + 0.01 if g == 'mll' else -1600.0
                while n > 0 and bal + day - n * (risk[j] + COST) < floor_:
                    n -= 1
                if n == 0:
                    continue
            taken += 1; traded = True
            worst = bal + day + n * mae[j]
            maxdd = max(maxdd, eq_peak - worst)
            if -n * mae[j] >= room and room <= DLL + day:
                broke = True; break
            if -n * mae[j] >= DLL + day:
                day = -DLL - n; break
            day += n * pnl[j]
            eq_peak = max(eq_peak, bal + day)
            if c.get('one_loss') and n * pnl[j] < 0:
                break
        if broke:
            return 0, k + 1, taken, maxdd
        bal += day
        if traded:
            days += 1
        if day > best:
            best = day; target = max(TARGET, best / CONS)
        peak = max(peak, bal)
        if bal >= target and days >= MIN_DAYS:
            return 1, k + 1, taken, maxdd
    return 2, HORIZON, taken, maxdd


def per_start(H, a, b, c, st):
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(a).date())); s1 = int(np.searchsorted(D, pd.Timestamp(b).date(), 'right'))
    s1 = min(s1, len(D) - HORIZON)           # only start dates with a full horizon of data
    R = [run_one(H, s, c, **st) for s in range(s0, s1)]
    return np.array(R, float)


def summarize(R):
    st, us, tk, dd = R[:, 0], R[:, 1], R[:, 2], R[:, 3]
    out = dict(starts=len(R), pass_=(st == 1).mean(), fail=(st == 0).mean(), stall=(st == 2).mean(),
               median_days=float(np.median(us[st == 1])) if (st == 1).any() else None,
               trades_per_week=float(tk.sum() / us.sum() * 5), maxdd_median=float(np.median(dd)),
               maxdd_p90=float(np.percentile(dd, 90)), fees=float((us / 21.0 * FEE_MONTH).mean()))
    for w in (10, 20, 40, 60):
        out[f'pass_{w}'] = float(((st == 1) & (us <= w)).mean())
    return {k: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for k, v in out.items()}


def boot(Rc, Rb, n=2000, block=60, seed=7):
    """Paired block bootstrap over start dates: 90% interval of pass difference and median-days ratio."""
    rng = np.random.default_rng(seed)
    L = len(Rb); nb = int(math.ceil(L / block))
    dp, rat = [], []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + block) % L for s in rng.integers(0, L, nb)])[:L]
        c, b = Rc[idx], Rb[idx]
        dp.append((c[:, 0] == 1).mean() - (b[:, 0] == 1).mean())
        mc = np.median(c[c[:, 0] == 1, 1]) if (c[:, 0] == 1).any() else np.nan
        mb = np.median(b[b[:, 0] == 1, 1]) if (b[:, 0] == 1).any() else np.nan
        rat.append(mc / mb)
    return dict(dpass_lo=float(np.nanpercentile(dp, 5)), dpass_hi=float(np.nanpercentile(dp, 95)),
                ratio_lo=float(np.nanpercentile(rat, 5)), ratio_hi=float(np.nanpercentile(rat, 95)))


def main(balance, days, best, haircut=0.0, out_name='phase3.json', peak_balance=None):
    """haircut: $ per contract per trade taken off the QQQ-proxy P&L (real-MNQ checks: proxy overstated by $10-19/trade)."""
    X = P.load_trades('MNQ', 'N', 'noise')
    H = S.prepare(P.to_stream(X, 1.0, 'MNQ Noise'), P.sessions_all())
    H['pnl'] = H['pnl'] - haircut
    st = dict(bal=balance - START, peak=max(0.0, (peak_balance or balance) - START), days=days, best=best)
    res = dict(state=dict(balance=balance, trading_days=days, best_day=best, mll=START - MDD), haircut=haircut, periods={})
    for lab, per in (('dev', TS_DEV), ('conf', CONF)):
        raw = {k: per_start(H, *per, c, st) for k, c in CANDS.items()}
        b = raw['B0 baseline 1 MNQ']; sb = summarize(b)
        rows = {}
        for k, R in raw.items():
            s = summarize(R)
            if k != 'B0 baseline 1 MNQ':
                s.update(boot(R, b))
                crit_pass = s['pass_'] >= sb['pass_'] + 0.03 and s['fail'] <= sb['fail'] + 0.02 and s['dpass_lo'] > 0
                crit_speed = (s['median_days'] is not None and sb['median_days'] and
                              s['median_days'] <= 0.8 * sb['median_days'] and s['pass_'] >= sb['pass_'] - 0.02 and
                              s['fail'] <= sb['fail'] + 0.02 and s['ratio_hi'] < 1)
                s['meets'] = bool((crit_pass or crit_speed) and s['stall'] <= sb['stall'] + 0.05)
            rows[k] = s
        res['periods'][lab] = rows
    res['eligible'] = [k for k in CANDS if k != 'B0 baseline 1 MNQ'
                       and res['periods']['dev'][k]['meets'] and res['periods']['conf'][k]['meets']]
    (OUT / out_name).write_text(json.dumps(res, indent=1))
    return res


if __name__ == '__main__':
    a = sys.argv[1:]
    r = main(float(a[0]), int(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 0.0,
             f'phase3_h{int(float(a[3]))}.json' if len(a) > 3 else 'phase3.json')
    for lab, rows in r['periods'].items():
        print(lab)
        print(pd.DataFrame(rows).T.drop(columns=['starts'], errors='ignore').to_string())
    print('ELIGIBLE:', r['eligible'])
