"""Standalone backtests on the in-play scanner picks (1-minute SIP bars, costs, next-trigger fills).

ORB-N (Zarattini, Barbon & Aziz 2024, parameters as published, no tuning here): direction of the first N-minute
candle; buy-stop at the OR high (bullish) / sell-stop at the OR low (bearish), doji skipped; stop 10% of ATR14
from entry; exit at 15:59. Stop-entry fills at max(level, bar open) (gap-through), stop exits at min(stop, open);
if the entry bar also touches the stop we assume the stop was hit (worst case).
Costs per side: half the tiered spread + 2 bps slippage; SEC/TAF on sells (~0.3 bps).
"""
from __future__ import annotations
import sys
import numpy as np, pandas as pd
sys.path.insert(0, '.')
from qt.daytrade.fetch import ROOT
from qt.costs import CostModel

CM = CostModel()


def side_cost_bps(adv_dollar, stress=1.0):
    return (CM.spread_bps('us_equity', adv_dollar) / 2 + 2.0) * stress


def load_min1(day):
    df = pd.read_parquet(ROOT / 'min1' / f'{day}.parquet')
    df['et'] = df['t'].dt.tz_convert('America/New_York')
    return df


def orb_trades(P, n_min=5, stop_atr=0.10, stress=1.0, long_only=False, path=False, resolver=None):
    """path=True: within the entry bar assume O-L-H-C for up bars and O-H-L-C for down bars (standard OHLC path
    heuristic) instead of 'stop always hit if the entry bar touches it'."""
    rows = []
    for day, picks in P.groupby('date'):
        try:
            m = load_min1(day)
        except FileNotFoundError:
            continue
        for _, pk in picks.iterrows():
            b = m[m['symbol'] == pk['symbol']].sort_values('t')
            if len(b) < 300:
                continue
            mins = (b['et'].dt.hour * 60 + b['et'].dt.minute - 570).to_numpy()
            o, h, l, c = (b[k].to_numpy() for k in 'ohlc')
            orb = mins < n_min
            if orb.sum() < max(1, n_min - 1):
                continue
            oo, oc = o[orb][0], c[orb][-1]
            orh, orl = h[orb].max(), l[orb].min()
            if oc > oo:
                d = 1
            elif oc < oo and not long_only:
                d = -1
            else:
                continue
            atr = pk['prev_atr14']
            adv_d = pk['prev_avgv14'] * pk['prev_c']
            cb = side_cost_bps(adv_d, stress) / 1e4
            idx = np.where((mins >= n_min) & (mins < 389))[0]
            entry = None; eb = False
            for i in idx:
                if entry is None:
                    if d == 1 and h[i] >= orh:
                        px = max(orh, o[i]); entry = px * (1 + cb); stop = px - stop_atr * atr; ei = i
                        hit = l[i] <= stop and (not path or c[i] < o[i] or c[i] <= stop)
                        if l[i] <= stop and resolver is not None:
                            rr = resolver(pk['symbol'], b['t'].iloc[i], d, orh, stop)
                            hit = hit if rr is None else rr
                        if hit:
                            ex = stop * (1 - cb); eb = True; break
                    elif d == -1 and l[i] <= orl:
                        px = min(orl, o[i]); entry = px * (1 - cb); stop = px + stop_atr * atr; ei = i
                        hit = h[i] >= stop and (not path or c[i] > o[i] or c[i] >= stop)
                        if h[i] >= stop and resolver is not None:
                            rr = resolver(pk['symbol'], b['t'].iloc[i], d, orl, stop)
                            hit = hit if rr is None else rr
                        if hit:
                            ex = stop * (1 + cb); eb = True; break
                    continue
                if d == 1 and l[i] <= stop:
                    ex = min(stop, o[i]) * (1 - cb); break
                if d == -1 and h[i] >= stop:
                    ex = max(stop, o[i]) * (1 + cb); break
            else:
                if entry is None:
                    continue
                i = idx[-1] if len(idx) else len(c) - 1
                ex = c[i] * (1 - d * cb)
            ret = d * (ex - entry) / entry - (0.3e-4 if d == 1 else 0.3e-4)
            risk = stop_atr * atr / entry
            rows.append(dict(date=day, symbol=pk['symbol'], side=d, entry=entry, exit=ex, ret=ret, risk=risk,
                             r=ret / risk, entry_t=b['t'].iloc[ei], exit_t=b['t'].iloc[min(i, len(b) - 1)], hour=int(9 + (mins[ei] + 30) // 60), entry_bar_stop=eb, src=pk['src'], adv_d=adv_d, price=entry))
    return pd.DataFrame(rows)


def account_sim(T, equity0, risk_pct=0.01, lev=4.0, max_pos=20, adv_cap=0.01, compound=False):
    """Daily P&L for one account. Each trade sized at risk_pct of equity / stop distance, capped so total notional
    <= lev x equity (positions taken in order of entry time - approximated by scanner rank) and a single position's
    notional <= adv_cap x average daily dollar volume."""
    eq = equity0; out = []
    for day, g in T.groupby('date'):
        g = g.head(max_pos)
        budget = lev * eq; pnl = 0.0
        for _, t in g.iterrows():
            notional = min(eq * risk_pct / t['risk'], budget, adv_cap * t['adv_d'])
            if notional <= 0:
                break
            budget -= notional
            pnl += notional * t['ret']
        out.append(dict(date=day, pnl=pnl, equity=eq))
        if compound:
            eq += pnl
    return pd.DataFrame(out)
