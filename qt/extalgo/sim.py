"""Bar-by-bar position engine shared by every bar-based family (PROTOCOL.md "common mechanics").

Signals are decided at a bar's close and filled at the next bar's open (same day only). Exits: ATR trailing stop on
closes (Davey), time exit after h bars, opposite signal (reverse, or exit-only when a re-entry delay applies), and the
end-of-day flatten at the last bar's close. One position at a time."""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

COMM = 1.22        # Topstep round-turn commission per MNQ ($)
SLIP_TICKS = 1     # per side, market orders


@njit(cache=True)
def run(o, h, l, c, last, atr, sig, trail, hold, reverse, gate, delay, tickf):
    """sig[i] in {-1,0,1}: entry signal known at the close of bar i.
    trail: ATR multiple (0 = none); hold: exit after this many bars (0 = none); reverse: opposite signal reverses
    (1) / exits only (2) / is ignored (0); gate: K8 open-loss threshold as a return (<0 = off); delay: bars after an exit
    during which new entries are ignored. Returns arrays of trades (entry bar, exit bar, dir, entry px, exit px, mae
    return, reason 0 EOD 1 trail 2 time 3 signal)."""
    n = len(o)
    E = np.empty(n, np.int64); X = np.empty(n, np.int64); D = np.empty(n, np.int64)
    EP = np.empty(n); XP = np.empty(n); MAE = np.empty(n); WHY = np.empty(n, np.int64)
    k = 0
    pos = 0; ep = 0.0; ei = 0; peak = 0.0; worst = 0.0
    pend_exit = False; pend_dir = 0; pend_why = 0
    last_exit = -1000000
    for i in range(n):
        # 1) orders decided at the previous close fill at this open
        if pend_exit and pos != 0:
            px = o[i] * (1.0 - pos * SLIP_TICKS * tickf)
            E[k] = ei; X[k] = i; D[k] = pos; EP[k] = ep; XP[k] = px; MAE[k] = worst; WHY[k] = pend_why; k += 1
            pos = 0; last_exit = i
        pend_exit = False
        if pend_dir != 0 and pos == 0:
            pos = pend_dir; ep = o[i] * (1.0 + pos * SLIP_TICKS * tickf); ei = i; peak = ep; worst = 0.0
        pend_dir = 0
        if pos != 0:
            adv = (l[i] - ep) / ep if pos == 1 else (ep - h[i]) / ep
            if adv < worst:
                worst = adv
        # 2) end of day: flatten at this close
        if last[i]:
            if pos != 0:
                px = c[i] * (1.0 - pos * SLIP_TICKS * tickf)
                adv = pos * (px - ep) / ep
                if adv < worst:
                    worst = adv
                E[k] = ei; X[k] = i; D[k] = pos; EP[k] = ep; XP[k] = px; MAE[k] = worst; WHY[k] = 0; k += 1
                pos = 0; last_exit = i
            continue
        # 3) decisions at this close
        s = sig[i]
        if pos != 0:
            if pos == 1:
                peak = max(peak, c[i])
            else:
                peak = min(peak, c[i]) if peak > 0 else c[i]
            if trail > 0 and atr[i] == atr[i]:
                if pos == 1 and c[i] < peak - trail * atr[i]:
                    pend_exit = True; pend_why = 1
                if pos == -1 and c[i] > peak + trail * atr[i]:
                    pend_exit = True; pend_why = 1
            if hold > 0 and i - ei + 1 >= hold:
                pend_exit = True; pend_why = 2
            if s == -pos and reverse > 0:
                ok = True
                if gate >= 0:
                    ok = pos * (c[i] - ep) / ep < -gate
                if ok:
                    pend_exit = True; pend_why = 3
                    if reverse == 1 and delay == 0:
                        pend_dir = s
        elif s != 0 and i - last_exit >= delay:
            pend_dir = s
    return E[:k], X[:k], D[:k], EP[:k], XP[:k], MAE[:k], WHY[:k]


def trades(B: dict, sig, trail=0.0, hold=0, reverse=1, gate=-1.0, delay=0) -> pd.DataFrame:
    sig = np.nan_to_num(np.asarray(sig, float)).astype(np.int64)
    e, x, d, ep, xp, mae, why = run(B['o'], B['h'], B['l'], B['c'], B['last'], np.nan_to_num(B['atr15'], nan=np.nan),
                                    sig, float(trail), int(hold), int(reverse), float(gate), int(delay), B['tickf'])
    nt = B['notional']
    ret = d * (xp - ep) / ep
    T = pd.DataFrame(dict(day=B['day'][e], dir=d, eb=e, xb=x, usd=ret * nt - COMM, mae=np.minimum(mae, ret) * nt - COMM,
                          why=why))
    T['date'] = B['days'][T['day'].to_numpy()]
    T['emin'] = B['smin'][np.minimum(e, len(B['o']) - 1)] if 'smin' in B else 570
    T['xmin'] = B['emin'][x] if 'emin' in B else 960
    return T
