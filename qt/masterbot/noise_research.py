"""Noise RESEARCH version for funded prop accounts (PROTOCOL.md addendum 2026-12-06).  The frozen champion
(qt/master/champion.py) is NOT touched: this module calls the shared engine with explicit parameters only.

Anchored yearly walk-forward: for test year Y the strategy variant and the Topstep plan/risk setting are chosen on
sessions before Y only, then Y is traded with them.  python -m qt.masterbot.noise_research"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import challengers as CH
from . import data as MD
from . import regime as RG
from . import research as R
from . import topstep_sim as TS

OUT = Path('data/mb/research')
YEARS = list(range(2019, 2027))
PLANS = ['50K', '100K', '150K']
SIZING = [('fixed', 1), ('fixed', 2), ('fixed', 3), ('mll', 0.15), ('mll', 0.25), ('mll', 0.35)]
DLLS = [False, True]


def menu(D, L):
    G = {'champion': dict(kw={})}
    for k, v in CH.grid(D, L).items():
        if not v.get('base'):
            G[k] = v
    n = len(D['days'])
    def mask(skip):
        a = np.full(n, 2, np.int64); a[skip] = 0; return a
    for v in ('low', 'mid', 'high'):
        G[f'skip_{v}_vol'] = dict(allow=mask((L['vol'] == v).to_numpy()))
    for t in ('bull', 'bear', 'sideways'):
        G[f'skip_{t}'] = dict(allow=mask((L['trend'] == t).to_numpy()))
    return G


def sharpe(d):
    return float(d.mean() / d.std() * np.sqrt(252)) if d.std() > 0 else -9.0


def topstep_choice(X, days, y):
    """Best plan/risk on trades and start days before year y (prior data only)."""
    cut = np.datetime64(f'{y}-01-01')
    dd = days[days < cut]
    P = X[X['date'].values < cut]
    A = TS.prepare(P, dd)
    rows = []
    for size in PLANS:
        mll = TS.plan(size)['eval']['mdd']
        for sz in SIZING:
            for dl in DLLS:
                r = TS.simulate(A, size, sz, start_from='2016-03-01', step=2, dll=mll / 2 if dl else None)
                rows.append(dict(size=size, sizing=sz, dll=dl, ev=r.get('ev_per_attempt', np.nan),
                                 surv=r.get('funded_survival_120d') or 0.0, pass_rate=r.get('pass_rate', 0.0)))
    G = pd.DataFrame(rows)
    ok = G[G['surv'] >= 0.60]
    best = (ok.sort_values('ev', ascending=False) if len(ok) else G.sort_values('surv', ascending=False)).iloc[0]
    return dict(size=best['size'], sizing=tuple(best['sizing']), dll=bool(best['dll']), prior_ev=float(best['ev']),
                prior_surv=float(best['surv']), prior_pass=float(best['pass_rate']))


def run_topstep(X, days, picks):
    """Start days of year y traded with that year's plan/risk choice on the chained log; rows pooled over years."""
    A = TS.prepare(X, days)
    out = []
    for y, c in picks.items():
        mll = TS.plan(c['size'])['eval']['mdd']
        Rw = TS.simulate(A, c['size'], c['sizing'], start_from=f'{y}-01-01', start_to=f'{y + 1}-01-01',
                         dll=mll / 2 if c['dll'] else None, return_rows=True)
        if len(Rw):
            out.append(Rw.assign(year=y, size=c['size']))
    return pd.concat(out, ignore_index=True)


def pooled(Rw):
    p = Rw['status'] == 1
    F = Rw[p]
    surv = F[(F['fail_day'] > 0) | (F['observed'] >= 120)]
    paid = Rw['paid'].fillna(0.0) if 'paid' in Rw else 0.0
    net = paid - Rw['fees']
    return dict(starts=int(len(Rw)), pass_rate=round(float(p.mean()), 3),
                survival_120d=round(float(((surv['fail_day'] < 0) | (surv['fail_day'] > 120)).mean()), 3) if len(surv) else None,
                p_payout_per_attempt=round(float((Rw['payouts'].fillna(0) >= 1).mean()), 3),
                mean_payouts_funded=round(float(F['payouts'].mean()), 2) if len(F) else 0.0,
                paid_per_funded=round(float(F['paid'].mean()), 0) if len(F) else 0.0,
                fees_per_attempt=round(float(Rw['fees'].mean()), 0), ev_per_attempt=round(float(net.mean()), 0),
                p_net_positive=round(float((net > 0).mean()), 3),
                by_year={int(y): dict(pass_rate=round(float((g['status'] == 1).mean()), 3), ev=round(float((g['paid'].fillna(0) - g['fees']).mean()), 0))
                         for y, g in Rw.groupby('year')})


def boot_ci(Rw, n=500, seed=11):
    """Block bootstrap over start months (attempts in the same month are not independent)."""
    rng = np.random.default_rng(seed)
    Rw = Rw.assign(m=pd.to_datetime(Rw['start']).dt.to_period('M'))
    ms = Rw['m'].unique()
    g = {m: x for m, x in Rw.groupby('m')}
    pr, ev, sv = [], [], []
    for _ in range(n):
        B = pd.concat([g[m] for m in rng.choice(ms, len(ms))])
        p = B['status'] == 1; F = B[p]
        s = F[(F['fail_day'] > 0) | (F['observed'] >= 120)]
        pr.append(p.mean()); ev.append((B['paid'].fillna(0) - B['fees']).mean())
        sv.append(((s['fail_day'] < 0) | (s['fail_day'] > 120)).mean() if len(s) else np.nan)
    q = lambda a: [round(float(np.nanquantile(a, .05)), 3), round(float(np.nanquantile(a, .95)), 3)]
    return dict(pass_ci90=q(pr), survival_ci90=q(sv), ev_ci90=q(ev))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D = MD.rth('QQQ'); L = RG.day_labels(D)
    days = pd.to_datetime(pd.Series(D['days'])).values
    G = menu(D, L)
    T, Dly = {}, {}
    for name, g in G.items():
        X = R.run_noise(D, 'QQQ', allow=g.get('allow'), **dict(g.get('kw', {})))
        T[name] = X; Dly[name] = CH.daily(X, D['days'])
    yrs = pd.DatetimeIndex(days).year
    picks, chain, chain2x, sel = {}, [], [], []
    for y in YEARS:
        prior = yrs < y
        sc = {k: sharpe(d.to_numpy()[prior]) for k, d in Dly.items()}
        best = max(sc, key=sc.get)
        picks[y] = best
        sel.append(dict(year=y, pick=best, prior_sharpe=round(sc[best], 3), champion_prior_sharpe=round(sc['champion'], 3)))
        Xy = T[best][pd.DatetimeIndex(T[best]['date']).year == y]
        chain.append(Xy)
    C = pd.concat(chain, ignore_index=True)
    champ = T['champion'][pd.DatetimeIndex(T['champion']['date']).year >= YEARS[0]]
    cd = CH.daily(C, D['days']); bd = CH.daily(champ, D['days'])
    m = days >= np.datetime64(f'{YEARS[0]}-01-01')
    res = dict(strategy_picks=sel,
               wf_strategy=dict(R.summary(C), sharpe=round(sharpe(cd.to_numpy()[m]), 3), maxdd=R.max_dd(cd.to_numpy()[m])),
               champion_same_years=dict(R.summary(champ), sharpe=round(sharpe(bd.to_numpy()[m]), 3), maxdd=R.max_dd(bd.to_numpy()[m])),
               by_year=[dict(year=y, wf_usd=round(float(cd[pd.DatetimeIndex(cd.index).year == y].sum()), 0),
                             champion_usd=round(float(bd[pd.DatetimeIndex(bd.index).year == y].sum()), 0)) for y in YEARS])
    # 2x costs for the picked variants
    c2 = []
    for y in YEARS:
        g = G[picks[y]]
        X2 = R.run_noise(D, 'QQQ', allow=g.get('allow'), cost_mult=2, **dict(g.get('kw', {})))
        c2.append(X2[pd.DatetimeIndex(X2['date']).year == y])
    res['wf_strategy_2x_costs'] = R.summary(pd.concat(c2, ignore_index=True))
    # risk/plan walk-forward: (a) WF strategy + WF risk, (b) champion + WF risk, (c) champion + fixed 50K 1 MNQ
    systems = {}
    for label, X in (('wf_strategy_wf_risk', C), ('champion_wf_risk', T['champion'])):
        base = T['champion'] if label == 'champion_wf_risk' else None
        rp = {}
        for y in YEARS:
            src = X if base is not None else pd.concat([T[picks[y]][T[picks[y]]['date'].values < np.datetime64(f'{y}-01-01')]])
            rp[y] = topstep_choice(src, days, y)
        Rw = run_topstep(X, days, rp)
        systems[label] = dict(risk_picks={y: dict(v, sizing=list(v['sizing'])) for y, v in rp.items()}, **pooled(Rw), **boot_ci(Rw))
        Rw.to_csv(OUT / f'attempts_{label}.csv', index=False)
    fixed = {y: dict(size='50K', sizing=('fixed', 1), dll=False) for y in YEARS}
    Rw = run_topstep(T['champion'], days, fixed)
    systems['champion_fixed_50k_1mnq'] = dict(**pooled(Rw), **boot_ci(Rw))
    Rw.to_csv(OUT / 'attempts_champion_fixed_50k_1mnq.csv', index=False)
    # random-direction benchmark for the WF system's pass rate (same picks, coin-flip sides)
    rng = np.random.default_rng(21)
    rp = systems['wf_strategy_wf_risk']['risk_picks']
    rp = {int(y): dict(v, sizing=tuple(v['sizing'])) for y, v in rp.items()}
    rnd = [pooled(run_topstep(TS.flip(C, rng), days, rp))['pass_rate'] for _ in range(30)]
    systems['wf_strategy_wf_risk']['random_pass_mean'] = round(float(np.mean(rnd)), 3)
    systems['wf_strategy_wf_risk']['random_pass_p95'] = round(float(np.quantile(rnd, .95)), 3)
    res['topstep'] = systems
    C.to_csv(OUT / 'trades_wf_strategy.csv', index=False)
    (OUT / 'walkforward.json').write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str)[:6000])


if __name__ == '__main__':
    main()
