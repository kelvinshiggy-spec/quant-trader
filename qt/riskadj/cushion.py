"""Amendment 2 (research only): '2 MNQ once the cushion is rebuilt'.  python -m qt.riskadj.cushion"""
from __future__ import annotations

import json

import pandas as pd

from qt.noiseopt import study as ST
from qt.riskadj import sim as S
from qt.riskadj.study import CONF, DEV, OUT, adopt

N = S.NEVER


def grid():
    G = {'P0 1 MNQ': S.pol('fixed', 1), 'A_both skip rule 1 MNQ': S.pol()}
    for skip in (False, True):
        for C2 in (1500.0, 1800.0, 2000.0, 2500.0, 3000.0):
            for C3 in (N, 3000.0):
                if C3 != N and C3 <= C2:
                    continue
                tag = f"{'skip ' if skip else ''}2@cushion{int(C2)} 3@{'never' if C3 == N else int(C3)}"
                G[tag] = S.pol('allow' if skip else 'fit', C2=C2, C3=C3)
    return G


def main():
    D = ST.MD.rth('QQQ'); days = D['days'][D['ok']]
    sessions = [pd.Timestamp(d).date() for d in days]
    H = S.prepare(ST.run(D), sessions)
    rows = []
    for state in ('today', 'fresh'):
        for name, p in grid().items():
            for per, (a, b) in (('DEV', DEV), ('CONF', CONF)):
                rows.append(dict(rule=name, state=state, period=per, **S.stats(S.run_all(H, p, a, b, state))))
    R = pd.DataFrame(rows); R.to_csv(OUT / 'cushion.csv', index=False)
    dv = R[(R.state == 'today') & (R.period == 'DEV')].set_index('rule')
    cf = R[(R.state == 'today') & (R.period == 'CONF')].set_index('rule')
    res = {}
    for skip, base in ((False, 'P0 1 MNQ'), (True, 'A_both skip rule 1 MNQ')):
        cand = [r for r in dv.index if r.startswith('2@' if not skip else 'skip 2@')]
        ok = [r for r in cand if adopt(dv.loc[r], dv.loc[base])]
        pick = max(ok, key=lambda r: dv.loc[r].pass_final) if ok else None
        res['skip' if skip else 'no_skip'] = dict(base=base, adoptable_dev=ok, pick=pick,
                                                  confirmed=bool(pick and adopt(cf.loc[pick], cf.loc[base], 0.5)))
    mc = {}
    for r in ['P0 1 MNQ', 'A_both skip rule 1 MNQ'] + [v['pick'] for v in res.values() if v['pick']]:
        mc[r] = S.stats(S.monte_carlo(H, grid()[r]))
    res['monte_carlo'] = mc
    (OUT / 'cushion_selection.json').write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    cols = ['pass_20', 'pass_60', 'pass_final', 'fail_20', 'fail_final', 'open_250', 'median_sessions_to_pass', 'mean_end_pnl']
    for state in ('today', 'fresh'):
        for per in ('DEV', 'CONF'):
            print(f'\n== {state} {per}')
            print(R[(R.state == state) & (R.period == per)].set_index('rule')[cols].to_string())


if __name__ == '__main__':
    main()
