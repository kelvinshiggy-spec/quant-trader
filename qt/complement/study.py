"""Stage A-C screen of qt/complement/PROTOCOL.md: every family x variant x instrument on DEV, the chosen variant once
on CONF, yearly walk-forward, 2x costs, 1-minute delay, matched-random benchmark.

python -m qt.complement.study [MICRO ...]   -> data/complement/screen.csv, picks.json, trades/<micro>_<fam>_<name>.parquet"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from qt.masterbot import research as R
from . import data as CD
from . import strategies as ST

OUT = Path('data/complement')
DEV = ('2016-01-01', '2022-12-31')
CONF = ('2023-01-01', '2026-11-30')
FWD = ('2026-12-01', '2026-12-31')


def per(X, a, b):
    if len(X) == 0:
        return X
    d = pd.to_datetime(X['date'])
    return X[(d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b))]


def tstat1(u):
    u = np.asarray(u, float)
    if len(u) < 3 or u.std(ddof=1) == 0:
        return float('nan'), float('nan')
    t = u.mean() / (u.std(ddof=1) / math.sqrt(len(u)))
    return float(t), float(stats.t.sf(t, len(u) - 1))       # one-sided (mean > 0)


def daily(X, days):
    s = pd.Series(0.0, index=pd.to_datetime(pd.Series(days)))
    if len(X):
        g = X.groupby(pd.to_datetime(X['date']))['usd'].sum()
        s = s.add(g, fill_value=0.0)
    return s


def summ(X, days, a, b):
    Xp = per(X, a, b)
    dd = daily(Xp, days); dd = dd[(dd.index >= pd.Timestamp(a)) & (dd.index <= pd.Timestamp(b))]
    if len(Xp) == 0:
        return dict(n=0)
    u = Xp['usd'].to_numpy(float)
    t, p = tstat1(u)
    yrs = Xp.groupby('year')['usd'].mean()
    weeks = max(len(dd) / 5.0, 1.0)
    pos, neg = u[u > 0].sum(), -u[u < 0].sum()
    return dict(n=int(len(u)), per_week=round(len(u) / weeks, 2), win=round(float((u > 0).mean()), 3),
                mean=round(float(u.mean()), 2), t=round(t, 2), p=p, pf=round(float(pos / neg), 3) if neg > 0 else None,
                net=round(float(u.sum()), 0), maxdd=round(R.max_dd(dd.to_numpy()), 0),
                sharpe=round(float(dd.mean() / dd.std() * math.sqrt(252)), 2) if dd.std() > 0 else None,
                yrs_pos=int((yrs > 0).sum()), yrs=int(len(yrs)), meanR=round(float(np.nanmean(Xp['R'])), 4),
                med_risk=round(float(Xp['risk_usd'].median()), 1))


def main(micros=None):
    OUT.mkdir(parents=True, exist_ok=True); (OUT / 'trades').mkdir(exist_ok=True)
    micros = micros or [m for m in CD.PRIMARY + CD.SECOND if m in CD.available()]
    rows = []
    for m in micros:
        N = CD.load(m)
        days = N['days'][N['ok']]
        for fam in ST.families_for(m):
            for name in ST.VARIANTS[fam]:
                X = ST.run(m, fam, name)
                X2 = ST.run(m, fam, name, cost_mult=2.0)
                Xd = ST.run(m, fam, name, delay=1)
                X.to_parquet(OUT / 'trades' / f'{m}_{fam}_{name}.parquet')
                r = dict(micro=m, fam=fam, name=name)
                for lab, (a, b) in (('dev', DEV), ('conf', CONF), ('fwd', FWD)):
                    for k, v in summ(X, days, a, b).items():
                        r[f'{lab}_{k}'] = v
                    r[f'{lab}_mean2x'] = summ(X2, days, a, b).get('mean')
                    r[f'{lab}_meandelay'] = summ(Xd, days, a, b).get('mean')
                Xdev = per(X, *DEV)
                rnd = ST.matched_random(m, Xdev, runs=300) if len(Xdev) >= 30 else np.array([])
                r['dev_rand_mean'] = round(float(rnd.mean()), 2) if len(rnd) else None
                r['dev_rand_p'] = float((rnd >= Xdev['usd'].mean()).mean()) if len(rnd) else None
                Xc = per(X, *CONF)
                rc = ST.matched_random(m, Xc, runs=300, seed=99) if len(Xc) >= 30 else np.array([])
                r['conf_rand_mean'] = round(float(rc.mean()), 2) if len(rc) else None
                r['conf_rand_p'] = float((rc >= Xc['usd'].mean()).mean()) if len(rc) else None
                rows.append(r)
                print(m, fam, name, r.get('dev_n'), r.get('dev_mean'), r.get('dev_t'), '| conf', r.get('conf_n'),
                      r.get('conf_mean'), r.get('conf_t'), flush=True)
    T = pd.DataFrame(rows)
    T['dev_q'] = R.bh(T['dev_p'].fillna(1.0).to_numpy())
    T['A'] = ((T['dev_n'] >= 60) & (T['dev_mean'] > 0) & (T['dev_t'] >= 2.0) & (T['dev_q'] <= 0.10)
              & (T['dev_rand_p'].fillna(1) <= 0.05) & (T['dev_mean2x'] > 0) & (T['dev_yrs_pos'] >= 4))
    T['B'] = ((T['conf_mean'] > 0) & (T['conf_t'] >= 1.5) & (T['conf_pf'].fillna(0) >= 1.10) & (T['conf_mean2x'] > 0)
              & (T['conf_meandelay'] > 0) & (T['conf_yrs_pos'] >= 2))
    # pick per family x instrument = best DEV t among A-passers (protocol 3A); for reporting also the best DEV t overall
    picks = {}
    for (m, fam), g in T.groupby(['micro', 'fam']):
        ga = g[g['A']]
        best = (ga if len(ga) else g).sort_values('dev_t', ascending=False).iloc[0]
        picks[f'{m}|{fam}'] = dict(name=best['name'], passed_A=bool(len(ga) > 0))
    # walk-forward per family x instrument
    wf = {}
    for key, pk in picks.items():
        m, fam = key.split('|')
        frames = {nm: pd.read_parquet(OUT / 'trades' / f'{m}_{fam}_{nm}.parquet') for nm in ST.VARIANTS[fam]}
        oos = []
        detail = {}
        for Y in range(2019, 2027):
            best, bt = None, 0.0
            for nm, X in frames.items():
                if len(X) == 0:
                    continue
                u = X.loc[pd.to_datetime(X['date']) < pd.Timestamp(f'{Y}-01-01'), 'usd'].to_numpy(float)
                t, _ = tstat1(u)
                if np.isfinite(t) and t > bt:
                    best, bt = nm, t
            if best is None:
                detail[Y] = 'none'; continue
            X = frames[best]
            yy = per(X, f'{Y}-01-01', min(f'{Y}-12-31', CONF[1]))
            oos.append(yy['usd']); detail[Y] = best
        allo = pd.concat(oos) if oos else pd.Series(dtype=float)
        t, _ = tstat1(allo.to_numpy()) if len(allo) > 2 else (float('nan'), None)
        wf[key] = dict(picks=detail, n=int(len(allo)), mean=round(float(allo.mean()), 2) if len(allo) else None,
                       t=round(t, 2) if np.isfinite(t) else None)
    T['C'] = [bool((wf[f'{r.micro}|{r.fam}']['mean'] or -1) > 0) for r in T.itertuples()]
    T.to_csv(OUT / 'screen.csv', index=False)
    (OUT / 'picks.json').write_text(json.dumps(dict(picks=picks, walk_forward=wf), indent=1, default=str))
    return T, picks, wf


if __name__ == '__main__':
    main(sys.argv[1:] or None)
