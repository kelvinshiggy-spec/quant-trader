"""Phase 5 sections 7-8: Combine and funded (1-5 copied accounts) on a trade file from qt/phase5/analyze.py.

python -m qt.phase5.sims TAG ROOT     e.g.  proxy QQQ   |   real MNQ   |   real NQ
Trades are re-valued at today's contract value (points x today's price / that day's price), so old years are not
understated because the index was lower; NQ is expressed per MNQ (points x $2). Rules and fees as in
qt/phase4/topstep_rules.json (Combine $85 + $14.50 API per month, $95 reset; XFA MLL $2,000 -> $0 after first payout,
5 x $150 days per payout, 50% up to the cap, 90% split). All copied accounts take the same trades."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qt.dual import sim as DS
from qt.phase4 import funded as F
from qt.phase4 import timetopass as TT
from qt.phase5 import analyze as A

OUT = A.OUT
MONTHS = {3: 63, 6: 126, 12: 252, 24: 504}


def stream(tag, root, scen):
    T = pd.read_csv(OUT / f'{tag}_{root}_trades.csv', parse_dates=['date'])
    last_px = T.sort_values('date')['ep'].iloc[-1]
    k = last_px / T['ep']                                   # today's contract value / that day's
    pv = 2.0                                                 # per MNQ
    ex, exs, hc = A.SCEN[scen]
    cost_pts = 0.5 * A.TICK + np.where(T['why'] == 2, 0.0, 0.5 * A.TICK) + \
        np.where(T['why'] == 1, A.TICK + exs * A.TICK, 0.0) + ex * A.TICK
    pts = T['side'] * (T['xp'] - T['ep'])
    pnl = (pts * k - cost_pts) * pv - A.COMM['MNQ'] - hc
    risk = 2.0 * T['sig'] * last_px * pv + A.COMM['MNQ']
    mae = np.minimum(T['mae'], 0) * k * pv - A.COMM['MNQ']
    return pd.DataFrame(dict(date=T['date'].dt.date, pnl=pnl, mae=mae, risk=risk, entry_min=T['em'], strategy='noise'))


def sessions(tag, root):
    return [pd.Timestamp(d).date() for d in json.loads((OUT / f'{tag}_sessions_{root}.json').read_text())]


def combine(H, periods):
    out = {}
    D = H['dates']
    for lab, (a, b) in periods.items():
        R = TT.per_start(H, a, b, dict(), TT.STATE_FRESH)
        if len(R) == 0:
            continue
        s = TT.summarize(R)
        st, us = R[:, 0], R[:, 1]
        s['mean_days_pass'] = float(us[st == 1].mean()) if (st == 1).any() else None
        s['expected_resets_per_pass'] = float((1 - s['pass_']) / s['pass_']) if s['pass_'] > 0 else None
        out[lab] = s
    return out


def xfa_survival(H, starts, keep):
    res = {}
    for mo, hz in MONTHS.items():
        st = [s for s in starts if s + hz < len(H['dates'])]
        alive, paid, npay = [], [], []
        for s0 in st:
            a = F.XFA(2000.0, keep=keep); tot = 0.0
            for k in range(hz):
                got, dead = a.step(H, s0 + k); tot += got
                if dead:
                    break
            alive.append(a.alive); paid.append(tot - F.API * hz / 21.0); npay.append(a.npay)
        if st:
            res[f'{mo}m'] = dict(starts=len(st), alive=round(float(np.mean(alive)), 3),
                                 payouts_per_month=round(float(np.mean(npay) / (hz / 21)), 3),
                                 net_p10=round(float(np.percentile(paid, 10)), 0), net_p50=round(float(np.median(paid)), 0),
                                 net_p90=round(float(np.percentile(paid, 90)), 0), p_negative=round(float(np.mean(np.array(paid) < 0)), 3))
    return res


def accounts(H, starts, keep, horizon=504):
    res = {}
    st = [s for s in starts if s + horizon < len(H['dates'])][::2]
    for n in range(1, 6):
        r = F.five_accounts(H, st, horizon=horizon, cap=2000.0, mode='parallel', target=n, keep=keep)
        res[n] = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()}
    return res


def main(tag, root):
    out = {}
    periods = {'all': ('2009-01-01', '2026-12-31'), '2016-2018': ('2016-01-01', '2018-12-31'),
               '2019-2022': ('2019-01-01', '2022-12-31'), '2023-2025': ('2023-01-01', '2026-12-31')}
    for scen in ('optimistic', 'baseline', 'conservative'):
        X = stream(tag, root, scen)
        H = DS.prepare(X, sessions(tag, root))
        o = dict(combine=combine(H, periods))
        D = pd.to_datetime(pd.Series(H['dates']))
        starts = list(np.flatnonzero((D >= '2009-01-01').to_numpy())[::3])
        o['xfa_immediate'] = xfa_survival(H, starts, 0.0)
        o['xfa_keep2500'] = xfa_survival(H, starts, 2500.0)
        o['accounts_keep2500'] = accounts(H, starts[::2], 2500.0)
        if scen == 'baseline':
            o['accounts_immediate'] = accounts(H, starts[::2], 0.0)
        out[scen] = o
        print(scen, json.dumps(o['combine'].get('all', {}))[:400], flush=True)
    (OUT / f'{tag}_{root}_sims.json').write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
