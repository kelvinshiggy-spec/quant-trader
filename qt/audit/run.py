"""Run all 12 frozen variants over a list of days with a given execution model."""
from __future__ import annotations
import numpy as np
from qt.audit import strategies as S


def run_day(day, model):
    """day: dict with o,h,l,c (np arrays), atr, qb, qa (quote at the start of each minute; may be None), date, sym.
    Returns list of dict rows."""
    o, h, l, c, atr = day['o'], day['h'], day['l'], day['c'], day['atr']
    qb, qa = day.get('qb'), day.get('qa')
    if 'q' in day:            # two-sided quote candles (QuoteModel)
        qb, qa = day['q'], None
    rows = []
    for N, sr, tr in S.ORB_GRID:
        s = S.orb(o, h, l, c, atr, N, sr, tr)
        if s is None:
            continue
        f = model.run(s, o, h, l, c, atr, qb, qa)
        if f is not None:
            rows.append(_row(day, s, f))
    for H, L, tr in S.CRT_GRID:
        busy = -1
        for s in S.crt(o, h, l, c, atr, H, L, tr):
            if s.info['b_end'] < busy:
                continue
            f = model.run(s, o, h, l, c, atr, qb, qa)
            if f is None:
                continue
            rows.append(_row(day, s, f))
            busy = f.exit_m
    return rows


def _row(day, s, f):
    return dict(sym=day['sym'], date=day['date'], variant=s.variant, strat=s.strat, side=s.d,
                entry_m=f.entry_m, entry=f.entry, stop=f.stop, target=f.target, exit_m=f.exit_m, exit=f.exit,
                reason=f.reason, risk_pts=abs(f.entry - f.stop), pts=s.d * (f.exit - f.entry), info=s.info)
