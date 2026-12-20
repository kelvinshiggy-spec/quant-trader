"""Amendment 3: deployed configuration re-run with the 3-losing-trades breaker.  python -m qt.riskadj.final"""
from __future__ import annotations

import json

import pandas as pd

from qt.noiseopt import study as ST
from qt.riskadj import sim as S
from qt.riskadj.study import CONF, DEV, OUT

RULES = {'Deployed: 1 MNQ + skip rule': S.pol(streak=3), 'Plain 1 MNQ': S.pol('fixed', 1, streak=3),
         'Old plan 3 MNQ': S.pol('fixed', 3, own_cap=0.0, streak=3)}


def main():
    D = ST.MD.rth('QQQ'); days = D['days'][D['ok']]
    H = S.prepare(ST.run(D), [pd.Timestamp(d).date() for d in days])
    rows = []
    for state in ('today', 'fresh'):
        for name, p in RULES.items():
            for per, (a, b) in (('DEV', DEV), ('CONF', CONF)):
                rows.append(dict(rule=name, state=state, period=per, **S.stats(S.run_all(H, p, a, b, state))))
            rows.append(dict(rule=name, state=state, period='MonteCarlo', **S.stats(S.monte_carlo(H, p, state=state))))
    R = pd.DataFrame(rows); R.to_csv(OUT / 'final_with_breaker.csv', index=False)
    cols = ['pass_5', 'pass_10', 'pass_20', 'pass_30', 'pass_60', 'pass_final', 'fail_10', 'fail_30', 'fail_final',
            'open_250', 'median_sessions_to_pass', 'mean_end_pnl']
    print(R.set_index(['state', 'rule', 'period'])[cols].to_string())


if __name__ == '__main__':
    main()
