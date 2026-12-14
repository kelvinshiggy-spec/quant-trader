"""Phase-2 descriptive checks: Noise on news days (Topstep Tier-1 windows) and clustered XFA breaches across five
copied accounts. python -m qt.complement.extras -> data/complement/extras.json"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from qt.dual import sim as S
from qt.masterbot import data as MD
from . import data as CD
from . import income as I
from . import prop as P
from .study import OUT, tstat1


def news():
    N = CD.load('MNQ')
    X = P.load_trades('MNQ', 'N', 'noise')
    ef = MD.econ_flags(N['days'])
    d = pd.Series(N['days'])
    flags = {k: set(d[v]) for k, v in ef.items()}
    dd = pd.to_datetime(X['date']).dt.date
    out = {}
    for k, s in flags.items():
        m = dd.isin(s)
        u = X.loc[m, 'usd']; t, _ = tstat1(u.to_numpy())
        out[k] = dict(trades=int(m.sum()), mean=round(float(u.mean()), 2) if len(u) else None, t=round(t, 2) if np.isfinite(t) else None)
    anyev = dd.isin(set().union(*flags.values()))
    u = X.loc[~anyev, 'usd']
    out['other_days'] = dict(trades=int((~anyev).sum()), mean=round(float(u.mean()), 2))
    # FOMC entries at the 14:00 / 14:30 ET checks (bars 270 / 300) fall in Topstep's Tier-1 windows
    f = dd.isin(flags['fomc']) & X['eb'].isin([270, 300])
    out['fomc_entries_in_tier1_window'] = dict(trades=int(f.sum()), usd=round(float(X.loc[f, 'usd'].sum()), 0),
                                               note='50K Combine micro cap in the window is 3: a 3-MNQ market entry is allowed; '
                                                    'pending orders do not fill, brackets that reduce are accepted')
    # any Noise exits at 14:00/14:30 on FOMC days (signal exits are market orders that reduce: allowed)
    return out


def clustered_breaches(slots=5, stagger=5, window=10):
    sessions = P.sessions_all()
    X = P.load_trades('MNQ', 'N', 'noise')
    H = S.prepare(P.to_stream(X, 1.0, 'MNQ Noise'), sessions)
    pe = S.pol(3, 0); pf = S.pol(1, 0, dps=0.0, consec_L=0, near_x=0.0)
    D = H['dates']; s0 = int(np.searchsorted(D, pd.Timestamp('2017-01-01').date()))
    ptr, pnl, mae, eng, risk = H['ptr'], H['pnl'], H['mae'], H['eng'], H['risk']
    res = []
    for s in range(s0, len(D) - 500, 10):
        end = s + 500
        bdays = []; xfa_starts = 0
        for k in range(slots):
            t = s + k * stagger
            while t < end:
                st, u = S.eval_run(pe, t, end - t, ptr, pnl, mae, eng, risk)
                if st != 1:
                    t += max(u, 1); continue
                f0 = t + u
                if f0 >= end:
                    break
                xfa_starts += 1
                b, npay, paid = S.funded_run(pf, f0, end - f0, ptr, pnl, mae, eng, risk, 4000.0, 2500.0)
                if b >= 0:
                    bdays.append(f0 + b); t = f0 + b + 1
                else:
                    break
        bdays = np.sort(np.array(bdays))
        mx = 0
        for i in range(len(bdays)):
            mx = max(mx, int(((bdays >= bdays[i]) & (bdays < bdays[i] + window)).sum()))
        res.append(dict(start=str(D[s]), xfa=xfa_starts, breaches=len(bdays), max_in_window=mx))
    R = pd.DataFrame(res)
    return dict(two_year_paths=int(len(R)), mean_xfa_started=round(float(R['xfa'].mean()), 2),
                mean_breaches=round(float(R['breaches'].mean()), 2),
                p_two_or_more_within_10_sessions=round(float((R['max_in_window'] >= 2).mean()), 3),
                p_three_or_more_within_10_sessions=round(float((R['max_in_window'] >= 3).mean()), 3),
                dist_max_in_window=R['max_in_window'].value_counts().sort_index().to_dict())


if __name__ == '__main__':
    out = dict(news=news(), clustered=clustered_breaches())
    (OUT / 'extras.json').write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))
