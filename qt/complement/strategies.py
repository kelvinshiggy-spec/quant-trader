"""Candidate families of qt/complement/PROTOCOL.md section 2, run in returns space on any instrument.

run(micro, fam, name, cost_mult=1, delay=0) -> trade DataFrame with $ per micro at today's contract value:
usd (net of spread and commission), risk_usd, mae_usd, mfe_usd, R, entry_min, strength, and the matched-random
replay inputs (tgt_dist, tex)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from qt.masterbot import engine as E
from . import data as CD
from . import kernels as K

VARIANTS = {
    'N': {'noise': {}},
    'O': {'orb_frozen': {}},
    'R': {f'S{s}_z{z}': dict(start=s, z=z) for s in (60, 120) for z in (0.5, 0.75)},
    'G': {f'g{a}-{b}_m{m}': dict(gmin=a, gmax=b, m=m) for (a, b) in ((0.15, 0.6), (0.6, 1.2)) for m in (5, 15)},
    'V': {'nr7': dict(nr='nr7'), 'nr4': dict(nr='nr4')},
    'P': {f'from{e // 60:02d}00': dict(e=e) for e in (240, 360, 480)},
    'A': {'late_bo': dict(vw=0), 'late_bo_vwap': dict(vw=1)},
    'C': {'turn_of_month': dict(flag='tom', eb=0, xb=389), 'pre_holiday': dict(flag='preholiday', eb=0, xb=389),
          'fomc_day': dict(flag='fomc', eb=30, xb=265)},
}
FAMILY_NAME = {'N': 'Noise (frozen rule)', 'O': 'ORB reference (frozen Dec 6)', 'R': 'Range-day fade (new)',
               'G': 'Gap fade (new)', 'P': 'Pre-open drift 04/06/08 ET -> 09:30 (phase 2)',
               'A': 'Late breakout on Noise-quiet days (phase 2)', 'V': 'Compression breakout NR4/NR7 (new)', 'C': 'Calendar long (published)'}
ORB_FROZEN = dict(m=60, entry=0, stop_mode=1, stop_k=0.25, rr=3.0, filter=E.FILTER_BITS['gap'] | E.FILTER_BITS['vwap'],
                  last_entry=150)


def families_for(micro):
    fams = [f for f in VARIANTS if f != 'C' or micro in CD.EQUITY_INDEX]
    if micro not in CD.EQUITY_INDEX and micro != 'MGC':
        fams = [f for f in fams if f != 'P']
    return fams


def _preopen(N, micro, e, hs, tk, delay):
    pm = CD.premarket(micro, entries=(e,))
    ent = pm[e]['entry']; low = pm[e]['low']; ex = pm['open930']
    mv = pd.Series(np.abs(ex / ent - 1))
    sd = 2.0 * mv.rolling(14, min_periods=10).mean().shift(1).to_numpy()
    rows = []
    for i in range(len(ent)):
        if not N['ok'][i] or not np.isfinite(ent[i]) or not np.isfinite(sd[i]) or not np.isfinite(ex[i]):
            continue
        stp = 1.0 - sd[i]
        lo = low[i] / ent[i]
        if lo <= stp:
            xp = stp; pnl = stp - 1.0 - 2 * hs - tk; why = 1; mae = lo - 1.0
        else:
            xp = ex[i] / ent[i]; pnl = xp - 1.0 - 2 * hs; why = 4; mae = min(0.0, lo - 1.0)
        rows.append([i, 1, e - 570, 0, 1.0, xp, sd[i], pnl, mae, max(0.0, xp - 1.0), why, 1.0])
    return np.array(rows, float).reshape(-1, K.NF)


def _noise_strength(N, T):
    s = T[:, 0].astype(int); eb = T[:, 2].astype(int); side = T[:, 1]
    d = np.maximum(eb - 1, 0)
    px = N['c'][s, d]; sig = N['sig'][s, d]
    op = N['o'][s, 0]; prev = N['prev_ref'][s]
    ub = np.maximum(op, prev) * (1 + sig); lb = np.minimum(op, prev) * (1 - sig)
    return np.where(side > 0, (px - ub), (lb - px)) / np.maximum(sig * op, 1e-12)


def raw(micro, fam, name, cost_mult=1.0, delay=0):
    N = CD.load(micro)
    hs = 0.5 * N['tick_ret'] * cost_mult; tk = N['tick_ret'] * cost_mult
    kw = VARIANTS[fam][name]
    L = N['o'].shape[1]
    if fam == 'N':
        P = E.noise_params(delay=delay)
        T0 = E.noise_kernel(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['sig'], N['prev_ref'], N['ok'],
                            np.full(len(N['days']), 2, np.int64), np.nan_to_num(N['atr']), np.zeros((1, 1), np.bool_),
                            P, hs, tk, 0)
        T = np.full((len(T0), K.NF), np.nan)
        T[:, :11] = T0[:, :11]
        T[:, K.F_STR] = _noise_strength(N, T0) if len(T0) else []
        extra = dict(tgt_mult=1.5, tex=10 ** 6)        # target 3 bands = 1.5 x the 2-band stop
    elif fam == 'O':
        from qt.masterbot import data as MD
        P = E.orb_params(**ORB_FROZEN)
        feat = MD.orb_features(N, int(P[E.O_M]))
        T0 = E.orb_kernel(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['prev_ref'], N['ok'],
                          np.full(len(N['days']), 2, np.int64), np.nan_to_num(N['atr']), feat, P, hs, tk, 0)
        T = np.full((len(T0), K.NF), np.nan)
        T[:, :11] = T0[:, :11]; T[:, K.F_STR] = 1.0
        extra = dict(tgt_mult=3.0, tex=10 ** 6)
    elif fam == 'R':
        T = K.range_fade(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['sig'], N['prev_ref'], N['ok'],
                         kw['start'], kw['z'], 0.25, 300, 360, delay, hs, tk, 0, 0)
        extra = dict(tgt_mult=None, tex=360)
    elif fam == 'G':
        T = K.gap_fade(N['o'], N['h'], N['l'], N['c'], N['prev_ref'], np.nan_to_num(N['atr']), N['ok'],
                       kw['gmin'], kw['gmax'], kw['m'], 150, 0.1, delay, hs, tk, 0, 0)
        extra = dict(tgt_mult=None, tex=150)
    elif fam == 'V':
        T = K.compression_breakout(N['o'], N['h'], N['l'], N['c'], N['pdh'], N['pdl'], np.nan_to_num(N['atr']),
                                   N[kw['nr']], N['ok'], 15, 270, 0.5, 2.0, delay, hs, tk, 0, 0)
        extra = dict(tgt_mult=2.0, tex=10 ** 6)
    elif fam == 'P':
        T = _preopen(N, micro, kw['e'], hs, tk, delay)
        extra = dict(tgt_mult=0.0, tex=0)
    elif fam == 'A':
        T = K.late_breakout(N['o'], N['h'], N['l'], N['c'], N['v'], N['tp'], N['sig'], N['prev_ref'], N['ok'], kw['vw'],
                            210, 330, 1.5, delay, hs, tk)
        extra = dict(tgt_mult=1.5, tex=10 ** 6)
    elif fam == 'C':
        flag = CD.calendar_flags(N)[kw['flag']]
        T = K.window_long(N['o'], N['h'], N['l'], N['c'], N['sig'], flag, N['ok'], kw['eb'], kw['xb'], 2.0, delay,
                          hs, tk, 0, 0)
        extra = dict(tgt_mult=0.0, tex=kw['xb'])
    else:
        raise KeyError(fam)
    extra['fam'] = fam
    return N, T, extra


def frame(N, T, extra, cost_mult=1.0) -> pd.DataFrame:
    if len(T) == 0:
        return pd.DataFrame(columns=['date', 'usd'])
    s = T[:, K.F_SESS].astype(int)
    nt = N['notional']; cm = N['comm'] * cost_mult
    X = pd.DataFrame(dict(sess=s, date=pd.to_datetime(pd.Series(N['days'][s])).values, side=T[:, K.F_SIDE].astype(int),
                          eb=T[:, K.F_EB].astype(int), xb=T[:, K.F_XB].astype(int), entry=T[:, K.F_EP],
                          exit=T[:, K.F_XP], risk=T[:, K.F_RISK], pnl=T[:, K.F_PNL], mae=T[:, K.F_MAE],
                          mfe=T[:, K.F_MFE], why=T[:, K.F_WHY].astype(int), strength=T[:, K.F_STR]))
    X['usd'] = X['pnl'] * nt - cm
    X['risk_usd'] = X['risk'] * nt + cm
    X['mae_usd'] = np.minimum(X['mae'], 0) * nt - cm
    X['mfe_usd'] = X['mfe'] * nt - cm
    X['R'] = X['usd'] / X['risk_usd'].where(X['risk_usd'] > cm)
    X['entry_min'] = X['eb']
    X['hold_min'] = X['xb'] - X['eb']
    X['year'] = pd.to_datetime(X['date']).dt.year
    # matched-random replay inputs
    if extra['tgt_mult'] is None:
        if extra['fam'] == 'R':      # target = VWAP at the decision: strength x band width (open = 1)
            X['tgt_dist'] = X['strength'] * N['sig'][s, np.maximum(X['eb'].to_numpy() - 1, 0)]
        else:                        # gap fade: target = prior close
            X['tgt_dist'] = np.abs(X['entry'] - N['prev_ref'][s])
    else:
        X['tgt_dist'] = X['risk'] * extra['tgt_mult']
    X['tex'] = int(extra['tex'])
    X['micro'] = N['micro']
    return X


def run(micro, fam, name, cost_mult=1.0, delay=0) -> pd.DataFrame:
    N, T, extra = raw(micro, fam, name, cost_mult, delay)
    return frame(N, T, extra, cost_mult)


def matched_random(micro, X, runs=300, seed=11):
    """(mean $ per trade for each random replay) with the same sessions, entry bars, stops, targets, time exits."""
    N = CD.load(micro)
    if len(X) == 0:
        return np.array([])
    hs = 0.5 * N['tick_ret']; tk = N['tick_ret']
    sess = X['sess'].to_numpy(np.int64); eb = X['eb'].to_numpy(np.int64)
    risk = X['risk'].to_numpy(float); tg = X['tgt_dist'].to_numpy(float); tex = X['tex'].to_numpy(np.int64)
    out = np.empty(runs)
    for r in range(runs):
        p = K.replay_random(N['o'], N['h'], N['l'], N['c'], sess, eb, risk, tg, tex, hs, tk, seed + r)
        out[r] = float(np.mean(p * N['notional'] - N['comm']))
    return out
