"""Phase 4 section 6: time-to-pass alternatives (simulation only, Noise signals unchanged). PROTOCOL.md section 6.

python -m qt.phase4.timetopass   -> data/phase4/timetopass.json

Combine 50K: +$3,000 target (or best day / 0.55 when larger), MLL $2,000 trailing on end-of-day balance locked at the
start balance, DLL $1,000, 2 trading days, horizon 250 sessions. Fees on Kelvin's path: $85/month No-Activation-Fee
subscription + $14.50/month API, $95 per reset after a failure. Every start date in a period is replayed."""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from qt.complement import phase3 as P3
from qt.complement import prop as P
from qt.dual import sim as S
from qt.masterbot import data as MD

OUT = __import__('pathlib').Path('data/phase4')
DEV = ('2016-03-01', '2021-12-31'); VAL = ('2022-01-01', '2023-12-31'); TEST = ('2024-01-01', '2026-12-18')
MONTH_FEE = 85.0 + 14.50; RESET = 95.0
WINDOWS = (5, 10, 20, 30, 60, 90)
STATE_FRESH = dict(bal=0.0, peak=0.0, days=0, best=0.0)
STATE_NOW = dict(bal=18.02, peak=18.02, days=4, best=829.76)       # Combine after Fri Dec 18 2026


def run_one(H, s0, c, bal, peak, days, best):
    ptr, pnl, mae, risk = H['ptr'], H['pnl'], H['mae'], H['risk']
    N = len(ptr) - 1
    target = max(P3.TARGET, best / P3.CONS)
    taken = 0; eq_peak = bal; maxdd = 0.0
    for k in range(P3.HORIZON):
        s = s0 + k
        if s >= N:
            return 2, k, taken, maxdd
        mll = min(peak - P3.MDD, 0.0)
        day = 0.0; traded = False; broke = False
        for j in range(ptr[s], ptr[s + 1]):
            room = bal + day - mll
            n = c.get('n', 1)
            if 'cush' in c:
                n = 2 if bal >= c['cush'] else 1
            if 'pstop' in c and day >= c['pstop'] * n:
                break
            taken += 1; traded = True
            worst = bal + day + n * mae[j]
            maxdd = max(maxdd, eq_peak - worst)
            if -n * mae[j] >= room and room <= P3.DLL + day:
                broke = True; break
            if -n * mae[j] >= P3.DLL + day:
                day = -P3.DLL - n; break
            day += n * pnl[j]
            eq_peak = max(eq_peak, bal + day)
        if broke:
            return 0, k + 1, taken, maxdd
        bal += day
        if traded:
            days += 1
        if day > best:
            best = day; target = max(P3.TARGET, best / P3.CONS)
        peak = max(peak, bal)
        if bal >= target and days >= P3.MIN_DAYS:
            return 1, k + 1, taken, maxdd
    return 2, P3.HORIZON, taken, maxdd


def per_start(H, a, b, c, st):
    D = H['dates']
    s0 = int(np.searchsorted(D, pd.Timestamp(a).date())); s1 = int(np.searchsorted(D, pd.Timestamp(b).date(), 'right'))
    s1 = min(s1, len(D) - P3.HORIZON)
    return np.array([run_one(H, s, c, **st) for s in range(s0, s1)], float)


def summarize(R):
    st, us, tk, dd = R[:, 0], R[:, 1], R[:, 2], R[:, 3]
    p = (st == 1).mean(); f = (st == 0).mean()
    out = dict(starts=len(R), pass_=p, fail=f, stall=(st == 2).mean(),
               median_days=float(np.median(us[st == 1])) if (st == 1).any() else None,
               trades_per_week=float(tk.sum() / us.sum() * 5), maxdd_median=float(np.median(dd)),
               maxdd_p90=float(np.percentile(dd, 90)),
               fees_per_attempt=float((np.ceil(us / 21.0) * MONTH_FEE).mean() + f * RESET))
    # expected cost per pass if failures are reset and retried (geometric): attempts = 1 / P(pass before fail or stall)
    out['cost_per_pass'] = float(out['fees_per_attempt'] / p) if p > 0 else None
    for w in WINDOWS:
        out[f'pass_{w}'] = float(((st == 1) & (us <= w)).mean())
        out[f'fail_{w}'] = float(((st == 0) & (us <= w)).mean())
    return {k: (round(float(v), 4) if isinstance(v, (float, np.floating)) else v) for k, v in out.items()}


def streams():
    X = P.load_trades('MNQ', 'N', 'noise')
    d = pd.to_datetime(X['date'])
    dev = X[(d >= DEV[0]) & (d <= DEV[1])]
    by_check = dev.groupby('eb')['usd'].mean()
    neg = sorted(int(t) for t in by_check[by_check < 0].index)
    raw = MD.rth('QQQ')
    cl = raw['c'][:, -1]
    rv = pd.Series(cl).pct_change().rolling(20).std().shift(1)
    days = pd.to_datetime(pd.Series(raw['days']))
    cut = float(np.nanpercentile(rv[(days >= DEV[0]) & (days <= DEV[1])], 90))
    hot = set(days[(rv > cut).to_numpy()].dt.date)
    sx = {'base': X, 'skip_checks': X[~X['eb'].isin(neg)],
          'vol_filter': X[~pd.to_datetime(X['date']).dt.date.isin(hot)]}
    info = dict(dev_negative_checks=[f'{(570 + t) // 60:02d}:{(570 + t) % 60:02d}' for t in neg],
                vol_cut_daily_std=round(cut, 5), vol_filtered_days=len(hot))
    return sx, info


ALTS = {
    'B0 baseline 1 MNQ': ('base', dict()),
    '(a) 2 MNQ': ('base', dict(n=2)),
    '(b1) 2 MNQ once +$1,000': ('base', dict(cush=1000.0)),
    '(b2) 2 MNQ once +$1,500': ('base', dict(cush=1500.0)),
    '(c) daily profit stop +$600/MNQ': ('base', dict(pstop=600.0)),
    '(d) skip DEV-negative check times': ('skip_checks', dict()),
    '(e) skip top-decile volatility days': ('vol_filter', dict()),
}


def main(haircut=0.0):
    sx, info = streams()
    H = {k: S.prepare(P.to_stream(v, 1.0, k), P.sessions_all()) for k, v in sx.items()}
    for h in H.values():
        h['pnl'] = h['pnl'] - haircut
    res = dict(info=info, haircut=haircut, fees=dict(month=MONTH_FEE, reset=RESET), states={})
    for sname, st in (('fresh', STATE_FRESH), ('now', STATE_NOW)):
        res['states'][sname] = {}
        for lab, per in (('dev', DEV), ('val', VAL), ('test', TEST)):
            raw = {k: per_start(H[src], *per, c, st) for k, (src, c) in ALTS.items()}
            b = raw['B0 baseline 1 MNQ']; sb = summarize(b)
            rows = {}
            for k, R in raw.items():
                s = summarize(R)
                if k != 'B0 baseline 1 MNQ':
                    s.update(P3.boot(R, b))
                    better_pass = s['pass_'] >= sb['pass_'] + 0.03 and s['fail'] <= sb['fail'] + 0.02 and s['dpass_lo'] > 0
                    faster = (s['median_days'] is not None and sb['median_days'] and
                              s['median_days'] <= 0.8 * sb['median_days'] and s['pass_'] >= sb['pass_'] - 0.02 and
                              s['fail'] <= sb['fail'] + 0.02 and s['ratio_hi'] < 1)
                    s['meets'] = bool((better_pass or faster) and s['stall'] <= sb['stall'] + 0.05)
                rows[k] = s
            res['states'][sname][lab] = rows
            print(sname, lab, flush=True)
            print(pd.DataFrame(rows).T[['pass_', 'fail', 'stall', 'median_days', 'pass_10', 'pass_30', 'pass_90',
                                        'fail_30', 'cost_per_pass'] + (['meets'] if len(rows) > 1 else [])].to_string())
    res['eligible'] = [k for k in ALTS if k != 'B0 baseline 1 MNQ' and
                       all(res['states']['fresh'][p][k]['meets'] for p in ('dev', 'val', 'test'))]
    name = 'timetopass.json' if haircut == 0 else f'timetopass_h{int(haircut)}.json'
    (OUT / name).write_text(json.dumps(res, indent=1, default=float))
    print('ELIGIBLE (DEV+VAL+TEST, fresh):', res['eligible'])
    return res


if __name__ == '__main__':
    import sys
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 0.0)
