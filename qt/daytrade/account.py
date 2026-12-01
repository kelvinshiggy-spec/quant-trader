"""Account-size simulation for intraday strategies with US retail rules.

* equity < $25,000: CASH account (no pattern-day-trader limit, no shorting, 1x buying power; same-day round trips
  use settled cash, which is fully available again the next day because every position is closed intraday).
  (A margin account under $25k is limited to 3 day trades per 5 days - useless for this objective.)
* equity >= $25,000: margin account, 4x intraday buying power, shorts allowed if the stock is shortable (Alpaca
  asset flag as of today - a limitation).
Sizing: risk_pct of equity per trade over the stop distance; per-position notional <= pos_cap x equity and
<= part_cap x average daily dollar volume; open notional never exceeds buying power (trades processed in entry
time order, a trade that doesn't fit is skipped); new entries stop for the day after a daily loss of day_stop x equity.
No compounding by default (fixed account size) so daily dollar figures are comparable over time.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from qt.daytrade.fetch import ROOT


def shortable():
    try:
        return {a['symbol'] for a in json.loads((ROOT / 'assets.json').read_text()) if a.get('shortable') and a.get('easy_to_borrow')}
    except Exception:
        return set()


def simulate(T, equity, risk_pct=0.005, pos_cap=1.0, part_cap=0.002, day_stop=0.02, max_pos=10, short_ok=None):
    margin = equity >= 25000
    bp = equity * (4.0 if margin else 1.0)
    short_ok = shortable() if short_ok is None else short_ok
    T = T.sort_values('entry_t')
    out, taken = [], []
    for day, g in T.groupby('date'):
        open_pos = []  # (exit_t, notional, pnl)
        realised = 0.0; n = 0; pnl = 0.0
        for _, t in g.iterrows():
            if t['side'] == -1 and (not margin or t['symbol'] not in short_ok):
                continue
            still = []
            for x, nn, p in open_pos:
                if x <= t['entry_t']:
                    realised += p
                else:
                    still.append((x, nn, p))
            open_pos = still
            if realised <= -day_stop * equity or len(open_pos) >= max_pos:
                continue
            used = sum(nn for _, nn, _ in open_pos)
            notional = min(equity * risk_pct / t['risk'], pos_cap * bp, part_cap * t['adv_d'], bp - used)
            if notional < 100:
                continue
            p = notional * t['ret']
            open_pos.append((t['exit_t'], notional, p))
            pnl += p; n += 1
            taken.append(t.name)
        out.append(dict(date=day, pnl=pnl, trades=n))
    return pd.DataFrame(out), T.loc[taken]


def stats(D, label=''):
    p = D['pnl']
    eq = p.cumsum()
    wk = D.assign(w=pd.to_datetime(D['date']).dt.to_period('W')).groupby('w')['pnl'].sum()
    wins, losses = p[p > 0], p[p < 0]
    return dict(label=label, days=len(p), avg_day=p.mean(), avg_week=wk.mean(), pct_profit_days=(p > 0).mean(),
                pct_100_days=(p >= 100).mean(), avg_win_day=wins.mean() if len(wins) else 0,
                avg_loss_day=losses.mean() if len(losses) else 0,
                day_pf=wins.sum() / -losses.sum() if len(losses) else np.inf, max_dd=(eq - eq.cummax()).min(),
                trades_day=D['trades'].mean() if 'trades' in D else np.nan, pct_profit_weeks=(wk > 0).mean())
