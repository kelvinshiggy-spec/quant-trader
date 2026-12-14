"""Runs the pre-registered Dec 14 risk-adjustment study (qt/riskadj/PROTOCOL.md, incl. Amendment 1).
python -m qt.riskadj.study   -> data/riskadj/{results.csv, audit.csv, montecarlo.csv, selection.json}"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from qt.dual import sim as DS
from qt.noiseopt import study as ST
from qt.riskadj import sim as S

OUT = Path('data/riskadj')
DEV = ('2016-03-01', '2022-12-31')
CONF = ('2023-01-01', '2026-11-30')
N = S.NEVER


def _nm(x):
    return 'never' if x == N else int(x)


def grid_v1():
    G = {'B3 old plan 3 MNQ': S.pol('fixed', 3, own_cap=0.0), 'B1 1 MNQ fixed': S.pol('fixed', 1, own_cap=0.0),
         'A1 1 MNQ + allowance': S.pol()}
    for f in (1.0, 0.6):
        for P2 in (N, -500.0, 0.0, 500.0, 1000.0):
            for P3 in (N, 500.0, 1000.0, 1500.0, 2000.0):
                if (P3 != N and P2 != N and P3 <= P2) or (P2 == N and P3 != N):
                    continue
                G[f"allow f{f} 2@{_nm(P2)} 3@{_nm(P3)}"] = S.pol(f=f, P2=P2, P3=P3)
    return G


def grid_audit():
    G = {'P0 production at 1 MNQ': S.pol('fixed', 1),
         'A_dll skip if > daily room': S.pol(use_mll=0), 'A_mll skip if > MLL cushion': S.pol(use_day=0),
         'A_both (literal rule)': S.pol(),
         'CAP700 internal daily limit $700': S.pol('fixed', 1, own_cap=700.0),
         'CAP500 internal daily limit $500': S.pol('fixed', 1, own_cap=500.0),
         'STOP1 stop after 1 losing trade': S.pol('fixed', 1, stop_k=1),
         'STOP2 stop after 2 losing trades': S.pol('fixed', 1, stop_k=2),
         'COOL60 60-min cooldown after a loss': S.pol('fixed', 1, cool=60.0),
         'WHIP no reversal after a loss': S.pol('fixed', 1, whip=1)}
    for P2 in (-500.0, 0.0, 500.0, 1000.0):
        for P3 in (N, 500.0, 1000.0, 1500.0, 2000.0):
            if P3 != N and P3 <= P2:
                continue
            G[f"T fit 2@{_nm(P2)} 3@{_nm(P3)}"] = S.pol('fit', P2=P2, P3=P3)
    return G


def adopt(c, b, k=1.0):
    dp, df = c['pass_final'] - b['pass_final'], c['fail_final'] - b['fail_final']
    return bool((dp >= 0.02 * k and df <= 0.01 * k) or (df <= -0.02 * k and dp >= -0.01 * k))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    D = ST.MD.rth('QQQ'); days = D['days'][D['ok']]
    sessions = [pd.Timestamp(d).date() for d in days]
    X0 = ST.run(D)
    H = S.prepare(X0, sessions)
    ref = DS.eval_stats(DS.run_all(ST.stream(X0, sessions), DS.pol(3, 0), *CONF))
    mine = S.stats(S.run_all(H, S.pol('fixed', 3, own_cap=0.0), *CONF, state='fresh'))
    res = {'check_vs_dual_sim_conf_fresh_3mnq': {'dual': ref['pass_final'], 'riskadj': mine['pass_final']}}

    def table(G, states=('today', 'fresh')):
        rows = []
        for state in states:
            for name, p in G.items():
                for per, (a, b) in (('DEV', DEV), ('CONF', CONF)):
                    rows.append(dict(rule=name, state=state, period=per, **S.stats(S.run_all(H, p, a, b, state))))
        return pd.DataFrame(rows)

    R1 = table(grid_v1()); R1.to_csv(OUT / 'results.csv', index=False)
    G = grid_audit()
    R2 = table(G); R2.to_csv(OUT / 'audit.csv', index=False)
    dv = R2[(R2.state == 'today') & (R2.period == 'DEV')].set_index('rule')
    cf = R2[(R2.state == 'today') & (R2.period == 'CONF')].set_index('rule')
    b, bc = dv.loc['P0 production at 1 MNQ'], cf.loc['P0 production at 1 MNQ']
    verdict = {}
    for r in dv.index:
        if r.startswith('P0') or r.startswith('T '):
            continue
        verdict[r] = dict(dev=adopt(dv.loc[r], b), conf=adopt(cf.loc[r], bc, 0.5))
    tiers = [r for r in dv.index if r.startswith('T ') and adopt(dv.loc[r], b)]
    tpick = max(tiers, key=lambda r: dv.loc[r].pass_final) if tiers else None
    res.update(single_rules=verdict, tiers_eligible_dev=tiers, tier_pick_dev=tpick,
               tier_confirmed=bool(tpick and adopt(cf.loc[tpick], bc, 0.5)))
    # Monte Carlo from today's state, sessions 2016-2026 in 20-session blocks
    mc = []
    keep = ['P0 production at 1 MNQ', 'A_dll skip if > daily room', 'A_mll skip if > MLL cushion', 'A_both (literal rule)',
            'CAP700 internal daily limit $700', 'STOP2 stop after 2 losing trades', 'COOL60 60-min cooldown after a loss',
            'WHIP no reversal after a loss'] + ([tpick] if tpick else [])
    G1 = grid_v1()
    for name, p in [(k, G[k]) for k in keep] + [('B3 old plan 3 MNQ', G1['B3 old plan 3 MNQ'])]:
        mc.append(dict(rule=name, **S.stats(S.monte_carlo(H, p))))
    MC = pd.DataFrame(mc); MC.to_csv(OUT / 'montecarlo.csv', index=False)
    (OUT / 'selection.json').write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    cols = ['pass_20', 'pass_60', 'pass_final', 'fail_20', 'fail_final', 'open_250', 'median_sessions_to_pass',
            'skipped_per_attempt', 'mean_end_pnl', 'p10_low_bal']
    for state in ('today', 'fresh'):
        for per in ('DEV', 'CONF'):
            print(f'\n== {state} {per}')
            print(R2[(R2.state == state) & (R2.period == per)].set_index('rule')[cols].to_string())
    print('\n== Monte Carlo (today)'); print(MC.set_index('rule')[cols].to_string())


if __name__ == '__main__':
    main()
