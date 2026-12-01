"""Intraday setups on scanner picks, each with its own execution rules (textbook parameters, fixed before testing).

Signals use CONFIRMED 1-minute closes; entry = market order at the next minute's open (no intrabar ambiguity);
stops checked from the entry bar on (stop before target), stop fills at min(stop, open) for longs (gaps), EOD exit at
15:59 close. Costs per side: half spread + 2 bps (tiered, or measured spread when supplied) + SEC/TAF.

  orb15_or   : 15-min opening range breakout in the first candle's direction, stop at the opposite side of the
               range, target 2R, else EOD.
  hod_cont   : after 10:30 and before 15:00, first close at a new high (low) of day while above (below) VWAP and the
               day's move from open is >= 0.5 ATR in that direction; stop = VWAP -/+ 0.1 ATR; trail stop to VWAP; EOD.
  gap_fade   : |gap| >= 3%; first 30-min candle closes against the gap; enter on a close beyond the 30-min range
               in the fade direction; stop at the other side of the 30-min range; target = prior close; else EOD.
  vwap_pb    : gap >= 2% with the first 15 minutes holding the gap (close15 > open); 09:45-11:30 first touch of VWAP
               followed by a close back above it -> long; stop = day's low so far minus 0.05 ATR... capped at 0.5 ATR;
               target = HOD before entry, else EOD. Mirror for gap downs (short).
  washout    : price falls >= 1.5 ATR below the open before 12:00, then the first close back above VWAP -> long;
               stop = low of day; target 2R; else EOD. Mirror for spikes (short).
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from qt.daytrade.orb import load_min1, side_cost_bps

SETUPS = ['orb15_or', 'hod_cont', 'gap_fade', 'vwap_pb', 'washout', 'sweep']


def _arrays(b):
    mins = (b['et'].dt.hour * 60 + b['et'].dt.minute - 570).to_numpy()
    o, h, l, c, v = (b[k].to_numpy().astype(float) for k in 'ohlcv')
    tp = (h + l + c) / 3
    vwap = np.cumsum(tp * v) / np.maximum(np.cumsum(v), 1)
    return mins, o, h, l, c, vwap


def _run(o, h, l, c, vwap, i_sig, d, stop, cb, target=None, trail_vwap=False, atr=0.0):
    """Enter at next bar open after i_sig. Returns (entry, exit, entry_i, exit_i) or None."""
    n = len(c)
    i = i_sig + 1
    if i >= n - 1:
        return None
    entry_px = o[i]
    if (d == 1 and entry_px <= stop) or (d == -1 and entry_px >= stop):
        return None
    entry = entry_px * (1 + d * cb)
    for j in range(i, n):
        if trail_vwap and j > i:
            stop = max(stop, vwap[j - 1] - 0.1 * atr) if d == 1 else min(stop, vwap[j - 1] + 0.1 * atr)
        if d == 1 and l[j] <= stop:
            return entry, min(stop, o[j]) * (1 - cb), i, j, entry_px
        if d == -1 and h[j] >= stop:
            return entry, max(stop, o[j]) * (1 + cb), i, j, entry_px
        if target is not None:
            if d == 1 and h[j] >= target:
                return entry, max(target, o[j]) * (1 - cb), i, j, entry_px
            if d == -1 and l[j] <= target:
                return entry, min(target, o[j]) * (1 + cb), i, j, entry_px
    return entry, c[-1] * (1 - d * cb), i, n - 1, entry_px


def signals(setup, mins, o, h, l, c, vwap, pk, prm=None):
    prm = prm or {}
    """Yield (i_sig, d, stop, target, trail_vwap) - at most one trade per setup per symbol-day."""
    atr = pk['prev_atr14']
    op = o[0]
    if setup == 'orb15_or':
        m = mins < 15
        if m.sum() < 10:
            return
        hi, lo = h[m].max(), l[m].min()
        d = 1 if c[m][-1] > op else -1 if c[m][-1] < op else 0
        if d == 0:
            return
        for i in np.where((mins >= 15) & (mins < 360))[0]:
            if (d == 1 and c[i] > hi) or (d == -1 and c[i] < lo):
                stop = lo if d == 1 else hi
                risk = abs(c[i] - stop)
                yield i, d, stop, (c[i] + d * prm['tr'] * risk) if prm.get('tr') else None, False
                return
    elif setup == 'hod_cont':
        hod = np.maximum.accumulate(h); lod = np.minimum.accumulate(l)
        for i in np.where((mins >= 60) & (mins < 330))[0]:
            if c[i] >= hod[i - 1] and c[i] > vwap[i] and c[i] - op >= prm.get('move', 0.5) * atr:
                yield i, 1, vwap[i] - 0.1 * atr, None, True
                return
            if c[i] <= lod[i - 1] and c[i] < vwap[i] and op - c[i] >= prm.get('move', 0.5) * atr:
                yield i, -1, vwap[i] + 0.1 * atr, None, True
                return
    elif setup == 'gap_fade':
        gap = pk['gap']
        if abs(gap) < prm.get('gap', 0.03):
            return
        m = mins < 30
        if m.sum() < 20:
            return
        hi, lo, c30 = h[m].max(), l[m].min(), c[m][-1]
        pc = pk['prev_c']
        if gap > 0 and c30 < op:
            for i in np.where((mins >= 30) & (mins < 360))[0]:
                if c[i] < lo:
                    yield i, -1, hi, pc, False
                    return
        if gap < 0 and c30 > op:
            for i in np.where((mins >= 30) & (mins < 360))[0]:
                if c[i] > hi:
                    yield i, 1, lo, pc, False
                    return
    elif setup == 'vwap_pb':
        gap = pk['gap']
        m = mins < 15
        if abs(gap) < 0.02 or m.sum() < 10:
            return
        d = 1 if gap > 0 and c[m][-1] > op else -1 if gap < 0 and c[m][-1] < op else 0
        if d == 0:
            return
        touched = False
        for i in np.where((mins >= 15) & (mins < 120))[0]:
            if d == 1:
                if l[i] <= vwap[i]:
                    touched = True
                if touched and c[i] > vwap[i]:
                    lod = l[:i + 1].min()
                    stop = max(lod - 0.05 * atr, c[i] - 0.5 * atr)
                    tgt = h[:i + 1].max()
                    if tgt > c[i]:
                        yield i, 1, stop, tgt, False
                    return
            else:
                if h[i] >= vwap[i]:
                    touched = True
                if touched and c[i] < vwap[i]:
                    hod = h[:i + 1].max()
                    stop = min(hod + 0.05 * atr, c[i] + 0.5 * atr)
                    tgt = l[:i + 1].min()
                    if tgt < c[i]:
                        yield i, -1, stop, tgt, False
                    return
    elif setup == 'sweep':
        yield from _sweep(mins, o, h, l, c, vwap, pk, prm)
    elif setup == 'washout':
        armed = 0
        for i in np.where((mins >= 5) & (mins < 150))[0]:
            if armed == 0:
                if op - l[i] >= prm.get('k', 1.5) * atr:
                    armed = 1
                elif h[i] - op >= prm.get('k', 1.5) * atr:
                    armed = -1
                continue
            if armed == 1 and c[i] > vwap[i]:
                stop = l[:i + 1].min(); risk = c[i] - stop
                yield i, 1, stop, c[i] + 2 * risk, False
                return
            if armed == -1 and c[i] < vwap[i]:
                stop = h[:i + 1].max(); risk = stop - c[i]
                yield i, -1, stop, c[i] - 2 * risk, False
                return


GRID = {  # fixed before the DEV run (PROTOCOL.md); first entry = textbook default
    'orb15_or': [{'tr': 2}, {'tr': 0}],
    'hod_cont': [{'move': 0.5}, {'move': 1.0}],
    'gap_fade': [{'gap': 0.03}, {'gap': 0.05}],
    'vwap_pb': [{}],
    'washout': [{'k': 1.5}, {'k': 2.0}],
    'sweep': [{}],  # added 2026-12-01 ~14:45 UTC before any DEV/TEST run (PROTOCOL addendum 2)
}


def variants():
    for s, lst in GRID.items():
        for prm in lst:
            yield s, prm, s + ('' if not prm else '|' + ','.join(f'{k}={v}' for k, v in prm.items()))


def _sweep(mins, o, h, l, c, vwap, pk, prm):
    atr = pk['prev_atr14']; pl, ph = pk.get('prev_l', np.nan), pk.get('prev_h', np.nan)
    if not np.isfinite(pl) or not np.isfinite(ph):
        return
    swept_dn = swept_up = None
    for i in np.where((mins >= 15) & (mins < 150))[0]:
        if swept_dn is None and l[i] < pl - 0.1 * atr:
            swept_dn = i
        if swept_up is None and h[i] > ph + 0.1 * atr:
            swept_up = i
        if swept_dn is not None and i - swept_dn <= 15 and c[i] > pl:
            stop = l[swept_dn:i + 1].min() - 0.05 * atr; risk = c[i] - stop
            if risk > 0:
                yield i, 1, stop, c[i] + 2 * risk, False
            return
        if swept_up is not None and i - swept_up <= 15 and c[i] < ph:
            stop = h[swept_up:i + 1].max() + 0.05 * atr; risk = stop - c[i]
            if risk > 0:
                yield i, -1, stop, c[i] - 2 * risk, False
            return


def run_setups(P, setups=None, stress=1.0, spread_fn=None):
    rows = []
    for day, picks in P.groupby('date'):
        try:
            m = load_min1(day)
        except FileNotFoundError:
            continue
        for sym, b in m.groupby('symbol'):
            pkr = picks[picks['symbol'] == sym]
            if pkr.empty:
                continue
            pk = pkr.iloc[0]
            b = b.sort_values('t')
            if len(b) < 300:
                continue
            mins, o, h, l, c, vwap = _arrays(b)
            adv_d = pk['prev_avgv14'] * pk['prev_c']
            cb = side_cost_bps(adv_d, stress) / 1e4
            for s, prm, vname in variants():
                if setups and s not in setups:
                    continue
                for i_sig, d, stop, tgt, trail in signals(s, mins, o, h, l, c, vwap, pk, prm):
                    r = _run(o, h, l, c, vwap, i_sig, d, stop, cb, tgt, trail, pk['prev_atr14'])
                    if r is None:
                        continue
                    entry, ex, ei, xi, epx = r
                    risk = abs(epx - stop) / epx
                    if risk <= 0:
                        continue
                    ret = d * (ex - entry) / entry - 0.3e-4
                    rows.append(dict(setup=vname, date=day, symbol=sym, side=d, ret=ret, risk=risk, r=ret / risk,
                                     entry_t=b['t'].iloc[ei], exit_t=b['t'].iloc[xi], hour=int((mins[ei] + 570) // 60),
                                     hold_min=int(mins[xi] - mins[ei]), adv_d=adv_d, price=epx,
                                     src=pk['src'], gap=pk['gap'], relvol=pk['relvol']))
    return pd.DataFrame(rows)
