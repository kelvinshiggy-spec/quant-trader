"""Signals -> trades for the ICT sweep study: builds the signal table for both directions and simulates every exit
configuration on 1-minute bars (conservative fills, see PROTOCOL.md)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from . import engine as E

COMM = 1.22          # Topstep round-turn commission per MNQ ($)
STOP_SLIP, MKT_SLIP = 2, 1
TF_HTF = {15: 2, 60: 5, 240: 10}      # HTF timeframe -> FVG lifetime in trading days

# exit grid: (stop kind, target, management); stop 0 structural 1 ATR; target R multiple or -1 = liquidity, 0 = none
EXITS = []
for sk in (0, 1):
    for tg in (1.0, 1.5, 2.0, 3.0, -1.0):
        EXITS.append((sk, tg, 0))
    for tg in (1.5, 2.0, 3.0, -1.0):
        EXITS.append((sk, tg, 1))
    for tg in (1.0, 1.5, 2.0, 3.0, -1.0):
        EXITS.append((sk, tg, 2))
    EXITS.append((sk, 0.0, 3))
MGMT = {0: 'none', 1: 'BE@1R', 2: 'time60', 3: 'trail1R'}


def exit_name(x):
    sk, tg, mg = EXITS[x] if isinstance(x, (int, np.integer)) else x
    t = 'liq' if tg < 0 else ('-' if tg == 0 else f'{tg:g}R')
    return f"{'struct' if sk == 0 else 'ATR'}/{t}/{MGMT[mg]}"


def prepare(df, mode='rth', notional=None):
    B = E.base(df, mode)
    if notional is None:
        from qt.complement import data as CD
        N = CD.load('MNQ')
        notional, tickf = float(N['notional']), float(N['tick_ret'])
    else:
        notional, tickf = notional
    B['notional'], B['tickf'] = notional, tickf
    B['A'] = {tf: E.aggregate(B, tf) for tf in (1, 3, 5, 15, 60, 240)}
    B['imap'] = {tf: E.map_known(B, B['A'][tf]) for tf in (1, 3, 5, 15, 60, 240)}
    nd = B['day'][-1] + 1
    dstart = np.searchsorted(B['day'], np.arange(nd + 1))
    flat_min = 958 if mode == 'rth' else 965
    fi = np.full(nd, 0, np.int64)
    for d in range(nd):
        a, b = dstart[d], dstart[d + 1]
        k = a + np.searchsorted(B['mins'][a:b] if mode == 'rth' else _fut_order(B['mins'][a:b]),
                                flat_min if mode == 'rth' else _fut_key(flat_min))
        fi[d] = min(k, b)
    B['flat_idx'] = fi
    B['dstart'] = dstart
    return B


def _fut_key(m):
    return (m - 1080) % 1440          # minutes since 18:00 ET


def _fut_order(m):
    return _fut_key(m)


def _space(B, d):
    return B if d == 1 else E.mirror(B)


def _aggs(B, d):
    return {tf: (A if d == 1 else E.mirror(A)) for tf, A in B['A'].items()}


def build_levels(B, p=E.DEFAULT):
    out = {}
    for d in (1, -1):
        S = _space(B, d); A = _aggs(B, d)
        out[d] = E.levels_long(S, A[5], A[15], B['tickf'], p)
    return out


def signals(B, tf, levels, p=E.DEFAULT) -> pd.DataFrame:
    frames = []
    for d in (1, -1):
        S = _space(B, d); A = _aggs(B, d)
        Atf = A[tf]
        imap = B['imap'][tf]
        L = levels[d]
        sw_lvl, sw_typ = E.sweep_bars(L, Atf, len(B['o']))
        atr15 = B['A'][15]['atr'][np.clip(B['imap'][15][Atf['e']], 0, None)]
        minfvg = 0.05 * Atf['atr']
        wb = max(1, int(round(p['window_min'] / tf)))
        j, t, lvl, typ, ext, st, eb = E.setups_long(Atf['o'], Atf['h'], Atf['l'], Atf['c'], Atf['day'], atr15,
                                                    sw_lvl, sw_typ, wb, p['depth_atr'], p['disp'], p['ifvg_lb'],
                                                    minfvg)
        if not len(j):
            continue
        e1 = Atf['e'][j]                       # last 1-min bar of the signal bar
        X = pd.DataFrame(dict(dir=d, tf=tf, j=j, base=t, lvl=lvl, ltyp=typ, ext=ext, st=st, eb=eb, sig1=e1,
                              start1=Atf['s'][st], eidx=e1 + 1, close=Atf['c'][j]))
        X = X[X['eidx'] < len(B['o'])]
        X = X[B['day'][X['eidx'].to_numpy()] == B['day'][X['sig1'].to_numpy()]]
        # HTF FVG context flags (bit 1 = 15m, 2 = 1h, 4 = 4h)
        flag = np.zeros(len(X), np.int64)
        for bit, htf in ((1, 15), (2, 60), (4, 240)):
            F = E.htf_fvgs_long(S, A[htf], TF_HTF[htf])
            o_ = np.argsort(F['known'], kind='stable')
            f = E.htf_flag(X['start1'].to_numpy(), X['sig1'].to_numpy(), X['ext'].to_numpy(),
                           F['known'][o_], F['dead'][o_], F['top'][o_])
            flag |= f * bit
        X['htf'] = flag
        # ATR(5m) known at the signal close (price units, positive)
        X['atr5'] = B['A'][5]['atr'][np.clip(B['imap'][5][X['sig1'].to_numpy()], 0, None)]
        # opposing liquidity: buy-side levels for longs = levels of the other space, negated
        Lo = levels[-d]
        o_ = np.argsort(Lo['known'], kind='stable')
        tg = E.liq_targets(X['sig1'].to_numpy(), X['close'].to_numpy(), Lo['known'][o_], Lo['cons'][o_],
                           Lo['expire'][o_], -Lo['price'][o_])
        X['liq1'], X['liq2'], X['liq3'] = tg[:, 0], tg[:, 1], tg[:, 2]
        frames.append(X)
    X = pd.concat(frames, ignore_index=True)
    X['emin'] = B['mins'][X['eidx'].to_numpy()]
    X['smin'] = B['mins'][X['start1'].to_numpy()]
    X['day'] = B['day'][X['eidx'].to_numpy()]
    return X.sort_values(['eidx', 'base']).reset_index(drop=True)


@njit(cache=True)
def _sim(o, h, l, c, lep, e, stop0, tgt, mode, rr, flat, maxhold, tickf):
    n = len(e)
    out_x = np.empty(n, np.int64); out_px = np.empty(n); out_mae = np.empty(n); out_why = np.empty(n, np.int64)
    out_en = np.empty(n)
    N = len(o)
    for q in range(n):
        k0 = e[q]
        tk = abs(o[k0]) * tickf
        en = o[k0] + 1 * tk
        stop = stop0[q]
        R = rr[q]
        tg = tgt[q]
        hh = en; mae = 0.0
        xk = -1; px = 0.0; why = 0
        k = k0
        while True:
            if k >= N:
                xk = N - 1; px = c[N - 1] - tk; why = 4; break
            if k > k0 and o[k] <= stop:
                xk = k; px = o[k] - 2 * tk; why = 1; break
            if l[k] <= stop:
                mae = min(mae, stop - en)
                xk = k; px = stop - 2 * tk; why = 1; break
            if tg == tg and h[k] >= tg + tk:
                mae = min(mae, l[k] - en)
                xk = k; px = tg; why = 2; break
            mae = min(mae, l[k] - en)
            if h[k] > hh:
                hh = h[k]
            if mode[q] == 1 and hh - en >= R:
                stop = max(stop, en + tk)
            if mode[q] == 3 and hh - en >= R:
                stop = max(stop, hh - R)
            lim = maxhold[q]
            if k + 1 >= N or k + 1 >= flat[q] or lep[k + 1] - lep[k0] >= lim:
                xk = k; px = c[k] - tk; why = 3; break
            k += 1
        out_x[q] = xk; out_px[q] = px; out_mae[q] = mae; out_why[q] = why; out_en[q] = en
    return out_x, out_px, out_mae, out_why, out_en


def outcomes(B, X: pd.DataFrame, p=E.DEFAULT, exits=None) -> dict:
    """Simulate every exit config for every signal. Returns dict of (nsig x nexit) arrays: usd, mae_usd, risk_usd,
    xidx, R (net R multiple), why; plus 'ok' (trade possible: liquidity target found etc.)."""
    exits = EXITS if exits is None else exits
    ns, nx = len(X), len(exits)
    res = {k: np.full((ns, nx), np.nan) for k in ('usd', 'mae', 'risk', 'R')}
    res['xidx'] = np.full((ns, nx), -1, np.int64); res['why'] = np.zeros((ns, nx), np.int64)
    notional, tickf = B['notional'], B['tickf']
    for d in (1, -1):
        m = (X['dir'] == d).to_numpy()
        if not m.any():
            continue
        S = _space(B, d)
        Y = X[m]
        e = Y['eidx'].to_numpy()
        o0 = S['o'][e]
        tk = np.abs(o0) * tickf
        en = o0 + tk
        ext = Y['ext'].to_numpy()               # signals live in their own (mirrored for shorts) space
        flat = B['flat_idx'][B['day'][e]]
        for xi, (sk, tg, mg) in enumerate(exits):
            if sk == 0:
                stop = ext - p['stop_buf_ticks'] * tk
            else:
                stop = en - p['atr_stop'] * Y['atr5'].to_numpy()
            dist = np.maximum(en - stop, p['min_stop_ticks'] * tk)
            stop = en - dist
            if mg == 3:
                tgt = np.full(len(Y), np.nan)
            elif tg > 0:
                tgt = en + tg * dist
            else:
                L = np.stack([Y['liq1'].to_numpy(), Y['liq2'].to_numpy(), Y['liq3'].to_numpy()], 1) - tk[:, None]
                ok = (L - en[:, None]) >= dist[:, None]
                first = np.where(ok.any(1), ok.argmax(1), -1)
                tgt = np.where(first >= 0, L[np.arange(len(Y)), np.clip(first, 0, 2)], np.nan)
                tgt = np.minimum(tgt, en + 5 * dist)
            mode = np.full(len(Y), mg, np.int64)
            maxhold = np.full(len(Y), 60 if mg == 2 else 240, np.int64)
            valid = ~(np.isnan(tgt) & (mg != 3))
            idx = np.flatnonzero(valid)
            if not len(idx):
                continue
            xk, px, mae, why, en2 = _sim(S['o'], S['h'], S['l'], S['c'], B['lep'], e[idx], stop[idx], tgt[idx],
                                         mode[idx], dist[idx], flat[idx], maxhold[idx], tickf)
            base_px = np.abs(o0[idx])
            usd = (px - en2) / base_px * notional - COMM
            rows = np.flatnonzero(m)[idx]
            res['usd'][rows, xi] = usd
            res['mae'][rows, xi] = np.minimum(mae, 0) / base_px * notional - COMM
            risk = dist[idx] / base_px * notional + COMM + STOP_SLIP * 0.5
            res['risk'][rows, xi] = risk
            res['R'][rows, xi] = usd / risk
            res['xidx'][rows, xi] = xk
            res['why'][rows, xi] = why
    return res


@njit(cache=True)
def one_position(eidx, xidx, sel):
    """Greedy: take a signal only if flat (entry after the previous kept trade's exit bar)."""
    keep = np.zeros(len(eidx), np.bool_)
    last = -1
    for q in range(len(eidx)):
        if not sel[q] or xidx[q] < 0:
            continue
        if eidx[q] > last:
            keep[q] = True
            last = xidx[q]
    return keep
