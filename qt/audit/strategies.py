"""Independent re-implementation of CRT+FVG and ORB+retest, written from the rules in the docstring of
qt/daytrade/crt_orb.py (frozen 2026-12-01) without reusing its code. Parameters are NOT changed.

A "day" is a regular session 09:30-16:00 ET of 1-minute trade bars: arrays o, h, l, c indexed by minute
(0 = 09:30). The functions return SETUPS (signal facts: direction, levels, the minute each condition happened),
not P&L. Fills and exits are a separate, swappable execution model (qt/audit/execution.py), so the same setups can
be priced with the bot's original assumptions or with futures bid/ask, ticks and commissions.

Written as a minute-by-minute state machine (the bot uses vectorised k-minute aggregation) so that a coding slip in
either version shows up as a disagreement.
"""
from __future__ import annotations
from dataclasses import dataclass, field

LAST_ENTRY = 330   # 15:00
EOD = 385          # exit at the close of the 15:55 bar


@dataclass
class Setup:
    strat: str
    variant: str
    d: int                    # +1 long, -1 short
    kind: str                 # 'market' (enter at open of entry_m) or 'limit' (rest at `limit` from first_m)
    entry_m: int              # market: entry minute; limit: first minute the order can fill
    expire_m: int = -1        # limit: last minute the order can fill
    limit: float = float('nan')
    stop: float = float('nan')
    target: float | None = None
    stop_rule: str = ''       # ORB: 'retest'/'mid' (stop computed from the fill price for the min-distance rule)
    info: dict = field(default_factory=dict)


def _bar(h, l, o, c, a, b):
    """OHLC of minutes a..b inclusive."""
    return o[a], max(h[a:b + 1]), min(l[a:b + 1]), c[b]


# ------------------------------------------------------------------ ORB + retest
def orb(o, h, l, c, atr, N, stop_rule, tgt_rule):
    """Opening range = minutes [0, N). 5-minute signal bars start at N. Breakout = first 5m bar closing beyond the
    range, bar must END before 11:30. Then up to 12 further 5m bars: a close back inside cancels; else a bar whose
    low (high) comes within 0.05 ATR of the broken level = retest -> market entry at the next minute's open."""
    T = len(c)
    hi, lo = max(h[:N]), min(l[:N])
    mid = (hi + lo) / 2
    tol = 0.05 * atr
    d, n_after = 0, 0
    start = N
    while start + 4 < T:
        end = start + 4
        _, bh, bl, bc = _bar(h, l, o, c, start, end)
        if d == 0:
            if end >= 120:
                return None
            if bc > hi:
                d, brk = 1, end
            elif bc < lo:
                d, brk = -1, end
        else:
            n_after += 1
            if n_after > 12:
                return None
            inside = bc <= hi if d == 1 else bc >= lo
            if inside:
                return None
            near = bl <= hi + tol if d == 1 else bh >= lo - tol
            if near:
                em = end + 1
                if em > LAST_ENTRY or em >= T:
                    return None
                ext = bl if d == 1 else bh
                raw_stop = (ext - d * 0.02 * atr) if stop_rule == 'retest' else mid
                return Setup('orb', f"orb_retest|or={N}m|stop={stop_rule}|tgt={tgt_rule}", d, 'market', em,
                             stop=raw_stop, target=None, stop_rule=tgt_rule,
                             info=dict(or_hi=hi, or_lo=lo, breakout_end=brk, retest_end=end, atr=atr,
                                       retest_ext=ext))
        start += 5
    return None


def orb_finalize(s: Setup, fill_px: float, atr: float):
    """Apply the min stop distance (0.1 ATR from the fill) and the 2R target, which depend on the entry price."""
    stop = s.stop
    if s.d * (fill_px - stop) < 0.1 * atr:
        stop = fill_px - s.d * 0.1 * atr
    risk = abs(fill_px - stop)
    tgt = fill_px + s.d * 2 * risk if s.stop_rule == '2R' else None
    return stop, tgt


# ------------------------------------------------------------------ CRT + FVG
def crt(o, h, l, c, atr, H, L, tgt_rule):
    """Yields candidate setups in time order. Candle A = HTF candle k-1, B = candle k (HTF candles of H minutes from
    09:30). Bearish if B's high > A's high and B closes strictly inside A; bullish mirror (bearish checked first when
    B sweeps both sides). B must close by 15:00. FVG on L-minute bars: three consecutive bars x, x+1, z with x
    starting at/after B's open and z completing after B's close, within H minutes of it; first one in time.
    Bearish FVG: low[x] > high[z]; entry = sell limit at high[z]. Bullish: high[x] < low[z]; buy limit at low[z].
    Stop = B's extreme; target = A's opposite extreme ('range') or 2R from the limit; need reward/risk >= 1.
    The caller is responsible for 'one position at a time' (skip setups whose B closes before the last exit)."""
    T = len(c)
    nH = T // H
    nL = T // L
    for k in range(1, nH):
        a0, b0 = (k - 1) * H, k * H
        b_end = b0 + H - 1
        if b_end >= LAST_ENTRY:
            break
        _, Ah, Al, _ = _bar(h, l, o, c, a0, a0 + H - 1)
        _, Bh, Bl, Bc = _bar(h, l, o, c, b0, b_end)
        if not (Al < Bc < Ah):
            continue
        if Bh > Ah:
            d, stop, rng = -1, Bh, Al
        elif Bl < Al:
            d, stop, rng = 1, Bl, Ah
        else:
            continue
        fvg = None
        for x in range(b0 // L, nL - 2):
            z = x + 2
            z_end = z * L + L - 1
            if z_end <= b_end:
                continue
            if z_end > b_end + H:
                break
            xh, xl = max(h[x * L:x * L + L]), min(l[x * L:x * L + L])
            zh, zl = max(h[z * L:z * L + L]), min(l[z * L:z * L + L])
            if d == -1 and xl > zh:
                fvg = (zh, z_end, x, z); break
            if d == 1 and xh < zl:
                fvg = (zl, z_end, x, z); break
        if fvg is None:
            continue
        lim, z_end, x, z = fvg
        if d * (lim - stop) <= 0:
            continue
        risk = abs(lim - stop)
        tgt = rng if tgt_rule == 'range' else lim + d * 2 * risk
        if d * (tgt - lim) < risk:
            continue
        yield Setup('crt', f"crt_fvg|{H}m/{L}m|tgt={tgt_rule}", d, 'limit', z_end + 1,
                    expire_m=min(b_end + 2 * H, LAST_ENTRY, T - 1), limit=lim, stop=stop, target=tgt,
                    info=dict(A=(a0, Ah, Al), B=(b0, b_end, Bh, Bl, Bc), fvg_x=x, fvg_z=z, b_end=b_end))


ORB_GRID = [(n, s, t) for n in (5, 15) for s in ('retest', 'mid') for t in ('2R', 'EOD')]
CRT_GRID = [(H, L, t) for H, L in ((15, 1), (60, 5)) for t in ('range', '2R')]
