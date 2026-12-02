"""Execution models for setups from qt/audit/strategies.py.

BotModel  reproduces the original research assumptions (qt/daytrade/crt_orb.py): fills at 1-minute trade prices,
          limit entries need a trade THROUGH the price (fill at the better of limit and open), targets fill on a
          TOUCH (better of target and open), stops fill at the worse of stop and open, costs added later in bps.
FutModel  CME futures, one contract: market orders cross the real bid/ask (quote at the start of the minute),
          stops are stop-market orders that trigger on a trade at the stop and fill `slip` ticks beyond it (or
          worse on a gap), limit entries AND limit targets need a trade one tick through the price and fill at
          the price (no price improvement), every price is on the contract's tick grid, commission per side.
Both share the same order of events within a bar (stop before target; target cancels an unfilled limit).
"""
from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np
from qt.audit.strategies import Setup, orb_finalize, EOD


@dataclass
class Fill:
    entry_m: int
    entry: float
    stop: float
    target: float | None
    exit_m: int
    exit: float
    reason: str        # stop / target / eod


class BotModel:
    name = 'bot'

    def __init__(self):
        pass

    def run(self, s: Setup, o, h, l, c, atr, qb=None, qa=None):
        d = s.d
        if s.kind == 'market':
            j = s.entry_m
            px = o[j]
            stop, tgt = orb_finalize(s, px, atr)
        else:
            j, px = None, None
            for m in range(s.entry_m, s.expire_m + 1):
                if (d == -1 and l[m] <= s.target) or (d == 1 and h[m] >= s.target):
                    return None
                if d == -1 and h[m] > s.limit:
                    j, px = m, max(s.limit, o[m]); break
                if d == 1 and l[m] < s.limit:
                    j, px = m, min(s.limit, o[m]); break
            if j is None:
                return None
            if d * (px - s.stop) <= 0:
                return None
            stop, tgt = s.stop, s.target
        last = min(EOD, len(c) - 1)
        for m in range(j, last + 1):
            if (d == 1 and l[m] <= stop) or (d == -1 and h[m] >= stop):
                ex = stop if m == j else (min(stop, o[m]) if d == 1 else max(stop, o[m]))
                return Fill(j, px, stop, tgt, m, ex, 'stop')
            if tgt is not None and m > j and ((d == 1 and h[m] >= tgt) or (d == -1 and l[m] <= tgt)):
                ex = max(tgt, o[m]) if d == 1 else min(tgt, o[m])
                return Fill(j, px, stop, tgt, m, ex, 'target')
        return Fill(j, px, stop, tgt, last, c[last], 'eod')


def _rt(x, tick, mode):
    """Round to tick grid: mode 'down'/'up'/'near'."""
    q = x / tick
    q = math.floor(q + 1e-9) if mode == 'down' else math.ceil(q - 1e-9) if mode == 'up' else round(q)
    return round(q * tick, 10)


class FutModel:
    def __init__(self, tick, slip_ticks=1, through_ticks=1, name='fut'):
        self.tick, self.slip, self.thr, self.name = tick, slip_ticks, through_ticks, name

    def run(self, s: Setup, o, h, l, c, atr, qb, qa):
        d, t = s.d, self.tick
        if s.kind == 'market':
            j = s.entry_m
            px = qa[j] if d == 1 else qb[j]
            stop, tgt = orb_finalize(s, px, atr)
        else:
            lim = _rt(s.limit, t, 'near')
            j, px = None, None
            for m in range(s.entry_m, s.expire_m + 1):
                if (d == -1 and l[m] <= s.target) or (d == 1 and h[m] >= s.target):
                    return None
                if (d == -1 and h[m] >= lim + self.thr * t - 1e-9) or (d == 1 and l[m] <= lim - self.thr * t + 1e-9):
                    j, px = m, lim; break
            if j is None:
                return None
            stop, tgt = s.stop, s.target
            if d * (px - stop) <= 0:
                return None
        stop = _rt(stop, t, 'down' if d == 1 else 'up')            # stop rounded away from the entry
        if tgt is not None:
            tgt = _rt(tgt, t, 'down' if d == 1 else 'up')           # target rounded toward the entry
        last = min(EOD, len(c) - 1)
        for m in range(j, last + 1):
            if (d == 1 and l[m] <= stop) or (d == -1 and h[m] >= stop):
                base = stop if m == j else (min(stop, o[m]) if d == 1 else max(stop, o[m]))
                return Fill(j, px, stop, tgt, m, base - d * self.slip * t, 'stop')
            if tgt is not None and m > j and ((d == 1 and h[m] >= tgt + self.thr * t - 1e-9) or
                                              (d == -1 and l[m] <= tgt - self.thr * t + 1e-9)):
                return Fill(j, px, stop, tgt, m, tgt, 'target')
        # flatten with a market order at the end of the 15:55 bar: cross the spread
        q = last + 1
        ex = (qb[q] if d == 1 else qa[q]) if q < len(qb) and np.isfinite(qb[q]) else c[last] - d * t
        return Fill(j, px, stop, tgt, last, ex, 'eod')


class QuoteModel:
    """Two-sided 1-minute quote candles (Dukascopy BID/ASK). Signals run on mid candles; every fill uses the side of
    the book a real order would hit: buy at the ask, sell at the bid. Stops trigger on the side they would execute
    against (long stop = sell -> bid), limits need the executable side 1 tick through, stops slip `slip` ticks.
    `q` = dict of arrays bo bh bl bc ao ah al ac."""

    def __init__(self, tick, slip_ticks=1, through_ticks=1, name='quote'):
        self.tick, self.slip, self.thr, self.name = tick, slip_ticks, through_ticks, name

    def run(self, s: Setup, o, h, l, c, atr, q, _=None):
        d, t = s.d, self.tick
        # executable side for EXITING (long sells at bid, short buys at ask) and for ENTERING (opposite)
        xo, xh, xl, xc = (q['bo'], q['bh'], q['bl'], q['bc']) if d == 1 else (q['ao'], q['ah'], q['al'], q['ac'])
        eo, eh, el = (q['ao'], q['ah'], q['al']) if d == 1 else (q['bo'], q['bh'], q['bl'])
        if s.kind == 'market':
            j = s.entry_m
            px = eo[j]
            stop, tgt = orb_finalize(s, px, atr)
        else:
            lim = _rt(s.limit, t, 'near')
            j, px = None, None
            for m in range(s.entry_m, s.expire_m + 1):
                if (d == -1 and l[m] <= s.target) or (d == 1 and h[m] >= s.target):
                    return None
                # buy limit fills when the ask trades down through it; sell limit when the bid trades up through it
                if (d == 1 and el[m] <= lim - self.thr * t + 1e-9) or (d == -1 and eh[m] >= lim + self.thr * t - 1e-9):
                    j, px = m, lim; break
            if j is None:
                return None
            stop, tgt = s.stop, s.target
            if d * (px - stop) <= 0:
                return None
        stop = _rt(stop, t, 'down' if d == 1 else 'up')
        if tgt is not None:
            tgt = _rt(tgt, t, 'down' if d == 1 else 'up')
        last = min(EOD, len(c) - 1)
        for m in range(j, last + 1):
            if (d == 1 and xl[m] <= stop) or (d == -1 and xh[m] >= stop):
                base = stop if m == j else (min(stop, xo[m]) if d == 1 else max(stop, xo[m]))
                return Fill(j, px, stop, tgt, m, base - d * self.slip * t, 'stop')
            if tgt is not None and m > j and ((d == 1 and xh[m] >= tgt + self.thr * t - 1e-9) or
                                              (d == -1 and xl[m] <= tgt - self.thr * t + 1e-9)):
                return Fill(j, px, stop, tgt, m, tgt, 'target')
        return Fill(j, px, stop, tgt, last, xc[last], 'eod')
