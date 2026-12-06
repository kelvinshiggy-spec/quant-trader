"""1-2 day pass study across Topstep and Tradeify plans (same champion trade log, today's contract value).
Daily-path model of qt/core/propsim (intraday worst point checked).  python -m qt.masterbot.speed12"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from qt.core import propsim as ps
from qt.propcmp.engine import challenge
from .firms_funded import generic

OUT = Path('data/mb/research')
PLANS = [('topstep', 'combine_50k'), ('topstep', 'combine_100k'), ('topstep', 'combine_150k'),
         ('tradeify', 'growth_50k'), ('tradeify', 'growth_100k'), ('tradeify', 'growth_150k'),
         ('tradeify', 'select_flex_50k'), ('tradeify', 'select_flex_100k'), ('tradeify', 'select_flex_150k')]
NS = [1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 30, 40]
WITHIN = (1, 2, 3, 5, 10, 20)


def daily_stop(T: pd.DataFrame, stop_usd: float) -> pd.DataFrame:
    """Daily profit stop: no new trade once the day's closed P&L (per MNQ) reached stop_usd."""
    keep = []
    for d, g in T.groupby('date', sort=False):
        cum = 0.0
        for i, p in zip(g.index, g['pnl']):
            if cum >= stop_usd:
                break
            keep.append(i); cum += p
    return T.loc[keep]


def run(T, firm, key, n, start='2017-01-01'):
    plan = ps.load_plan(firm, key)
    e = plan['eval']
    S = ps._scale(ps.daily(T), n)
    P = S['P'].to_numpy(np.float64); W = S['W'].to_numpy(np.float64); N = len(P)
    ce, _ = ps._args(plan, plan['funded']['mdd'])
    s0 = int(np.searchsorted(np.array(S['date']), pd.Timestamp(start).date()))
    st, used = [], []
    for s in range(s0, N):
        a, u = challenge(P, W, s, N, 250, *ce, True)
        if a == 2 and s + u >= N:
            continue
        st.append(a); used.append(u)
    st = np.array(st); used = np.array(used)
    p = st == 1
    months = np.ceil(np.maximum(used, 1) / 21)
    fee = float(plan.get('price_usd') or 0) + float(plan.get('monthly_usd') or 0) * months
    reset = float(plan.get('reset_usd') or plan.get('price_usd') or 0)
    pr = float(p.mean())
    o = dict(firm=firm, plan=key, mnq=n, starts=int(len(st)), pass_rate=round(pr, 3), fail_rate=round(float((st == 0).mean()), 3),
             median_sessions_to_pass=float(np.median(used[p])) if p.any() else None,
             expected_attempts=round(1 / pr, 2) if pr > 0 else None,
             eval_cost_per_attempt=round(float(fee.mean()), 0),
             cost_per_funded=round(float(fee.mean()) / pr + float(plan.get('activation_usd') or 0), 0) if pr > 0 else None,
             min_days=e['min_days'], consistency=e['consistency'], target=e['target'], mll=e['mdd'],
             reset_usd=reset)
    for k in WITHIN:
        o[f'pass_in_{k}'] = round(float((p & (used <= k)).mean()), 4)
    return o


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    T = generic('data/mb/trades_A_noise.csv')
    rows = []
    for firm, key in PLANS:
        cap = ps.load_plan(firm, key)['eval']['max_micros']
        for n in NS:
            if n <= cap:
                rows.append(run(T, firm, key, n))
    # daily profit stop variants on Topstep 50K (stop in $ per MNQ before scaling)
    for stop in (150, 300, 600):
        Ts = daily_stop(T, stop)
        for n in (1, 2, 3, 5):
            r = run(Ts, 'topstep', 'combine_50k', n); r['plan'] = f'combine_50k + daily stop ${stop}/MNQ'; rows.append(r)
    G = pd.DataFrame(rows)
    G.to_csv(OUT / 'speed12.csv', index=False)
    # theoretical: what daily P&L would a 2-day pass need?
    note = {}
    for firm, key in PLANS[:3] + PLANS[3:6]:
        e = ps.load_plan(firm, key)['eval']
        note[key] = dict(target=e['target'], min_days=e['min_days'], consistency=e['consistency'],
                         min_best_two_day_split=(f"each day <= {e['consistency']:.0%} of the profit" if e['consistency'] else 'none'))
    S = ps.daily(T); tr = S[S['n'] > 0]['P']
    note['champion_day_per_mnq'] = dict(mean=round(float(tr.mean()), 1), sd=round(float(tr.std()), 1),
                                        p95=round(float(tr.quantile(.95)), 0), p99=round(float(tr.quantile(.99)), 0),
                                        max=round(float(tr.max()), 0), share_days_ge_1500=round(float((tr >= 1500).mean()), 4))
    (OUT / 'speed12_notes.json').write_text(json.dumps(note, indent=1, default=str))
    pd.set_option('display.width', 250)
    print(G[['plan', 'mnq', 'pass_rate', 'fail_rate', 'median_sessions_to_pass'] + [f'pass_in_{k}' for k in WITHIN] + ['cost_per_funded']].to_string())
    print(json.dumps(note['champion_day_per_mnq']))


if __name__ == '__main__':
    main()
