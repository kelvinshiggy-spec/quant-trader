"""Topstep vs Tradeify on the SAME trade log and the same scaling (today's contract value, 1 MNQ unless stated),
ranked by funded survival and payouts (PROTOCOL addendum 2026-12-06, part 3).  Vest Markets: excluded on its rules
(no API on any account; USDC perpetuals, not CME), nothing to simulate.

python -m qt.masterbot.firms_funded [TRADES_CSV] [OUT_JSON]"""
from __future__ import annotations

import copy
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

from qt.core import propsim as ps

PLANS = [('topstep', f'combine_{k}k') for k in (50, 100, 150)] + [
    ('tradeify', f'{p}_{k}k') for k in (50, 100, 150) for p in ('select_flex', 'select_daily', 'growth', 'lightning')]
KEYS = ['pass_rate', 'funded_survival_120d', 'share_funded_with_payout', 'payout_count_mean',
        'expected_payout_per_funded_usd', 'expected_fees_per_attempt_usd', 'ev_per_attempt_usd', 'pass_rate_by_start_year']


def generic(path) -> pd.DataFrame:
    X = pd.read_csv(path, parse_dates=['date'])
    t = pd.Timestamp('2000-01-01 09:30')
    G = pd.DataFrame(dict(date=X['date'].dt.date, pnl_usd=X['usd_now'], mae_usd=X['mae_usd_now'], mfe_usd=X['mfe_usd_now'],
                          entry_time=[(t + pd.Timedelta(minutes=int(m))).strftime('%H:%M') for m in X['entry_min']],
                          exit_time=[(t + pd.Timedelta(minutes=int(m + h))).strftime('%H:%M') for m, h in zip(X['entry_min'], X['hold_min'])]))
    tmp = Path('/tmp/firms_generic.csv'); G.to_csv(tmp, index=False)
    return ps.load_trades(tmp)


def main(argv=None):
    a = (argv or sys.argv[1:]) + [None, None]
    src = a[0] or 'data/mb/trades_A_noise.csv'
    out = Path(a[1] or 'data/mb/research/firms_funded.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    T = generic(src)
    rows = []
    for firm, key in PLANS:
        for n in ((1, 2) if not key.endswith('50k') else (1,)):
            plan = copy.deepcopy(ps.load_plan(firm, key)); plan['fixed_contracts'] = n
            o = ps.evaluate(T, plan, sigma_now=None, n_random=30, n_boot=60, step=1, starts_from=dt.date(2017, 1, 1))
            r = o['result']
            rows.append(dict(firm=firm, plan=key, mnq=n, **{k: r.get(k) for k in KEYS},
                             pass_ci90=o.get('bootstrap', {}).get('pass_ci90'), survival_ci90=o.get('bootstrap', {}).get('survival_ci90'),
                             random_pass=o.get('random_baseline', {}).get('mean_pass'), gate=o['gate']['verdict'],
                             failed=','.join(o['gate']['failed'])))
            print({k: rows[-1][k] for k in ('firm', 'plan', 'mnq', 'pass_rate', 'funded_survival_120d', 'ev_per_attempt_usd', 'gate')}, flush=True)
    out.write_text(json.dumps(rows, indent=1, default=str))


if __name__ == '__main__':
    main()
