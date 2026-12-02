"""Choose account size + challenge f + funded policy on 2017-22 (DEV), then report 2023-26 and 2019-26 WF."""
from __future__ import annotations
import itertools, json, sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.master.engine import run
from qt.master.risk import evaluate, arrays, TOPSTEP

DEV = (pd.Timestamp('2017-01-01').date(), pd.Timestamp('2022-12-31').date())
REC = (pd.Timestamp('2023-01-01').date(), pd.Timestamp('2026-12-31').date())
SIGMA_NOW = None


def feasible(size, f, sigma_now):
    # with today's daily P&L sigma per MNQ, the rounded contract count must not exceed the target f by > 1.5x
    n = max(1, int(np.floor(f * TOPSTEP[size]['mdd'] / sigma_now + 0.5)))
    return n * sigma_now / TOPSTEP[size]['mdd'] <= 1.5 * f, n


if __name__ == '__main__':
    S = run('QQQ')
    P, W, B, U = arrays(S)
    sigma_now = float(U[-1])
    print('current daily sigma per MNQ', round(sigma_now))
    rows = []
    for size, f in itertools.product((50, 100, 150), (0.075, 0.10, 0.125, 0.15, 0.20)):
        ok, n = feasible(size, f, sigma_now)
        for ff, cush in itertools.product((None, 0.05, 0.075, 0.10), (0.0, 0.5, 1.0)):
            r = evaluate(S, size, f, False, f_fund=ff, cushion=cush * TOPSTEP[size]['mdd'], window=DEV)
            r.update(feasible_now=ok, contracts_now=n); rows.append(r)
    R = pd.DataFrame(rows); R.to_csv('data/fl/risk_select_dev.csv', index=False)
    C = R[(R['feasible_now']) & (R['pass_rate'] >= 0.60)]
    # challenge choice: best EV with funded policy = same as challenge (pre-registered order: challenge first)
    ch = C[C['f_fund'] == C['f']].sort_values('ev_per_attempt', ascending=False).iloc[0]
    fund = R[(R['size'] == ch['size']) & (R['f'] == ch['f'])]
    good = fund[fund['surv120'] >= 0.60]
    fp = (good if len(good) else fund).sort_values('ev_per_attempt', ascending=False).iloc[0]
    choice = dict(size=int(ch['size']), f=float(ch['f']), f_fund=float(fp['f_fund']), cushion=float(fp['cushion']),
                  contracts_now=int(ch['contracts_now']), sigma_now=round(sigma_now))
    print('CHOICE', choice)
    print(R[(R['size'] == ch['size']) & (R['f'] == ch['f'])][['f_fund', 'cushion', 'pass_rate', 'surv60', 'surv120', 'surv180', 'payout_per_pass', 'ev_per_attempt']].to_string(index=False))
    json.dump(choice, open('data/fl/risk_choice.json', 'w'))
