"""SPY/QQQ 'noise area' intraday momentum (Zarattini, Aziz & Barbon 2024, published rules, no tuning):
sigma(t) = mean over the prior 14 sessions of |close(t)/open - 1| at minute t; UB = max(open, prev close)*(1+sigma),
LB = min(open, prev close)*(1-sigma). Decisions every 30 minutes from 10:00: long above UB, short below LB;
exit when price crosses back below max(UB, VWAP) (long) / above min(LB, VWAP) (short), or at 15:59.
Fills at the next minute's open; costs half spread + 2 bps per side. Returns per day on 1x notional."""
from __future__ import annotations
import sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.orb import load_min1, side_cost_bps
from qt.daytrade.fetch import ROOT


def run(sym='SPY', stress=1.0, days=None):
    days = days or sorted(p.stem for p in (ROOT / 'min1').glob('*.parquet'))
    mats = {}
    for d in days:
        b = load_min1(d); b = b[b['symbol'] == sym].sort_values('t')
        mins = (b['et'].dt.hour * 60 + b['et'].dt.minute - 570).to_numpy()
        s = pd.Series(b['c'].to_numpy(), index=mins).reindex(range(390)).ffill().bfill()
        o = pd.Series(b['o'].to_numpy(), index=mins).reindex(range(390)).ffill().bfill()
        v = pd.Series(b['v'].to_numpy(), index=mins).reindex(range(390)).fillna(0)
        hlc = pd.Series(((b['h'] + b['l'] + b['c']) / 3).to_numpy(), index=mins).reindex(range(390)).ffill().bfill()
        mats[d] = (s.to_numpy(), o.to_numpy(), v.to_numpy(), hlc.to_numpy())
    cb = side_cost_bps(5e10, stress) / 1e4
    out = []
    for k in range(15, len(days)):
        d = days[k]
        c, o, v, hlc = mats[d]
        prev_close = mats[days[k - 1]][0][-1]
        hist = np.array([np.abs(mats[x][0] / mats[x][1][0] - 1) for x in days[k - 14:k]])
        sig = hist.mean(0)
        op = o[0]
        ub = max(op, prev_close) * (1 + sig); lb = min(op, prev_close) * (1 - sig)
        vwap = np.cumsum(hlc * v) / np.maximum(np.cumsum(v), 1)
        pos = 0; ent = 0; pnl = 0.0; ntr = 0
        for t in range(30, 389):
            if pos == 1 and c[t] < max(ub[t], vwap[t]):
                pnl += (o[t + 1] * (1 - cb)) / ent - 1; pos = 0
            elif pos == -1 and c[t] > min(lb[t], vwap[t]):
                pnl += 1 - (o[t + 1] * (1 + cb)) / ent; pos = 0
            if pos == 0 and t % 30 == 29 and t < 389:  # decision at 10:00, 10:30, ...
                if c[t] > ub[t]:
                    pos = 1; ent = o[t + 1] * (1 + cb); ntr += 1
                elif c[t] < lb[t]:
                    pos = -1; ent = o[t + 1] * (1 - cb); ntr += 1
        if pos == 1:
            pnl += c[389] * (1 - cb) / ent - 1
        elif pos == -1:
            pnl += 1 - c[389] * (1 + cb) / ent
        out.append(dict(date=d, ret=pnl, trades=ntr))
    return pd.DataFrame(out)
