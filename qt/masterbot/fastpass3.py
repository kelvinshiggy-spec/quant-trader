"""Robustness of the five-account routes: 20-session block bootstrap of the trade history, 2x costs, dollars of
the day.  python -m qt.masterbot.fastpass3"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as MD
from . import research as R
from . import topstep_sim as TS
from .fastpass2 import daily_stop, five

OUT = Path('data/mb/research')
ROUTES = [('A baseline: 50K eval 1 / funded 1, five at once', 0, '50K', 1, 1, 'five_at_once'),
          ('B 50K eval 2 + daily stop / funded 1, rolling replace', 450, '50K', 2, 1, 'replace'),
          ('C 50K eval 3 + daily stop / funded 1, five at once', 450, '50K', 3, 1, 'five_at_once'),
          ('D 50K eval 2 + daily stop / funded 1, staggered', 450, '50K', 2, 1, 'staggered')]
KEYS = ('median_sessions_to_five', 'p_five_funded_in_120', 'p_lost_every_funded_account', 'median_sessions_to_first_payout',
        'mean_fees_year', 'mean_paid_year', 'mean_net_year', 'median_net_year', 'p_net_positive', 'p_monthly_net_ge_1000',
        'p_monthly_net_ge_2500', 'p_monthly_net_ge_5000')


def dotd(X):
    return X.assign(usd_now=X['usd'], risk_usd_now=X['risk_usd'], mae_usd_now=X['mae_usd'], mfe_usd_now=X['mfe_usd'])


def main():
    D = MD.rth('QQQ'); days = pd.to_datetime(pd.Series(D['days'])).values
    X = pd.read_csv('data/mb/trades_A_noise.csv', parse_dates=['date'])
    X2 = R.run_noise(D, 'QQQ', cost_mult=2)
    rng = np.random.default_rng(31)
    out = []
    for name, stop, size, en, fn, pol in ROUTES:
        mll = TS.plan(size)['funded']['mdd']
        row = dict(route=name)
        base = five(daily_stop(X, stop), X, days, size, en, fn, mll, pol, step=5)
        row['base'] = {k: base[k] for k in KEYS}
        c2 = five(daily_stop(X2, stop), X2, days, size, en, fn, mll, pol, step=5)
        row['costs_2x'] = {k: c2[k] for k in KEYS}
        dd = dotd(X)
        c3 = five(daily_stop(dd.assign(usd_now=dd['usd_now']), stop) if stop else dd, dd, days, size, en, fn, mll, pol, step=5)
        row['dollars_of_the_day'] = {k: c3[k] for k in KEYS}
        bs = []
        for b in range(30):
            B = TS.block_boot(X, days, rng)
            r = five(daily_stop(B, stop), B, days, size, en, fn, mll, pol, step=10)
            bs.append(r)
        q = lambda k: [round(float(np.nanquantile([x[k] if x[k] is not None else np.nan for x in bs], a)), 3) for a in (.05, .5, .95)]
        row['bootstrap_5_50_95'] = {k: q(k) for k in ('mean_net_year', 'p_net_positive', 'p_lost_every_funded_account', 'median_sessions_to_five', 'p_monthly_net_ge_1000')}
        out.append(row); print(json.dumps(row, default=str), flush=True)
    (OUT / 'fastpass3.json').write_text(json.dumps(out, indent=1, default=str))


if __name__ == '__main__':
    main()
