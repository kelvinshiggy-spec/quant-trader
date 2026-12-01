"""Time-boxed optimisation sprint (owner, 2026-12-01 20:19 UTC): numba kernels over packed minute bars.
Selection uses DEV only (<= 2026-06-24); TEST (2026-06-25..11-30) is looked at once for the DEV-selected configs.
Costs per side: measured median NBBO half-spread by liquidity bucket and time (open < 10:00 / later) + 2 bps
slippage + 0.3 bps fees. Stop-entry fills at max(level, open); entry-bar stop touches count as stopped (worst case,
tick-checked 68% true); stops fill at the worse of stop and open; stop before target."""
from __future__ import annotations
import itertools, json, sys
import numpy as np, pandas as pd
from numba import njit
from .fetch import ROOT

DEV_END = pd.Timestamp('2026-06-24').date()
SPREAD = {('<50M', 0): 33.7, ('<50M', 1): 22.1, ('50-200M', 0): 16.6, ('50-200M', 1): 10.4,
          ('200M-1B', 0): 10.9, ('200M-1B', 1): 10.2, ('>1B', 0): 7.1, ('>1B', 1): 6.3}


def load(uni):
    X = np.load(ROOT / f'pack_{uni}.npy')
    M = pd.read_parquet(ROOT / f'pack_{uni}_meta.parquet')
    liq = pd.cut(M['adv_d'], [0, 5e7, 2e8, 1e9, 1e14], labels=['<50M', '50-200M', '200M-1B', '>1B']).astype(str)
    M['c_open'] = [(SPREAD[(l, 0)] / 2 + 2.0 + 0.15) / 1e4 for l in liq]
    M['c_day'] = [(SPREAD[(l, 1)] / 2 + 2.0 + 0.15) / 1e4 for l in liq]
    M['dev'] = pd.to_datetime(M['date']).dt.date <= DEV_END
    return X, M


@njit(cache=True)
def _cost(m, co, cd):
    return co if m < 30 else cd


@njit(cache=True)
def _manage(o, h, l, c, d, i, px, stop, tgt, exit_m, co, cd):
    """Position opened at minute i at raw price px (already filled). Returns (exit_px_raw, exit_minute)."""
    # entry bar: stop touch after entry counts (worst case)
    if (d == 1 and l[i] <= stop) or (d == -1 and h[i] >= stop):
        return stop, i
    for j in range(i + 1, exit_m + 1):
        if d == 1:
            if l[j] <= stop:
                return min(stop, o[j]), j
            if tgt > 0 and h[j] >= tgt:
                return max(tgt, o[j]), j
        else:
            if h[j] >= stop:
                return max(stop, o[j]), j
            if tgt > 0 and l[j] <= tgt:
                return min(tgt, o[j]), j
    return c[exit_m], exit_m


@njit(cache=True)
def _ret(d, px, ex, im, xm, co, cd):
    ce = co if im < 30 else cd
    cx = co if xm < 30 else cd
    e = px * (1 + d * ce)
    x = ex * (1 - d * cx)
    return d * (x - e) / e


@njit(cache=True)
def k_orb(X, atr, co, cd, or_n, stop_k, tgt_r, cutoff, long_only, exit_m):
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c = X[r, 0], X[r, 1], X[r, 2], X[r, 3]
        orh = h[:or_n].max(); orl = l[:or_n].min()
        d = 1 if c[or_n - 1] > o[0] else (-1 if c[or_n - 1] < o[0] else 0)
        if d == 0 or (long_only and d == -1):
            continue
        for i in range(or_n, cutoff):
            if (d == 1 and h[i] >= orh) or (d == -1 and l[i] <= orl):
                px = max(orh, o[i]) if d == 1 else min(orl, o[i])
                if stop_k > 0:
                    stop = px - d * stop_k * atr[r]
                else:
                    stop = orl if d == 1 else orh
                risk = d * (px - stop)
                if risk <= 0:
                    break
                tgt = px + d * tgt_r * risk if tgt_r > 0 else 0.0
                ex, xm = _manage(o, h, l, c, d, i, px, stop, tgt, exit_m, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = i
                break
    return out


@njit(cache=True)
def k_gapfade(X, atr, prev_c, co, cd, gap_min, conf_n, stop_k, tgt_mode, cutoff):
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c = X[r, 0], X[r, 1], X[r, 2], X[r, 3]
        gap = o[0] / prev_c[r] - 1
        if abs(gap) < gap_min:
            continue
        hi = h[:conf_n].max(); lo = l[:conf_n].min()
        if gap > 0 and c[conf_n - 1] < o[0]:
            d = -1
        elif gap < 0 and c[conf_n - 1] > o[0]:
            d = 1
        else:
            continue
        for i in range(conf_n, cutoff):
            if (d == -1 and c[i] < lo) or (d == 1 and c[i] > hi):
                if i + 1 >= 389:
                    break
                px = o[i + 1]
                stop = (hi if d == -1 else lo) if stop_k == 0 else px - d * stop_k * atr[r]
                risk = d * (px - stop)
                if risk <= 0:
                    break
                if tgt_mode == 0:
                    tgt = prev_c[r]
                elif tgt_mode == 1:
                    tgt = o[0] - (o[0] - prev_c[r]) * 0.5
                else:
                    tgt = 0.0
                if tgt > 0 and d * (tgt - px) <= 0:
                    break
                ex, xm = _manage(o, h, l, c, d, i + 1, px, stop, tgt, 389, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = i + 1
                break
    return out


@njit(cache=True)
def k_orfade(X, atr, co, cd, or_n, window, tgt_mode, cutoff):
    """Failed opening-range breakout: break beyond the range, close back inside within `window` minutes -> fade."""
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c = X[r, 0], X[r, 1], X[r, 2], X[r, 3]
        orh = h[:or_n].max(); orl = l[:or_n].min()
        bu = -1; bd = -1
        for i in range(or_n, cutoff):
            if bu < 0 and h[i] > orh:
                bu = i
            if bd < 0 and l[i] < orl:
                bd = i
            d = 0
            if bu >= 0 and i - bu <= window and c[i] < orh:
                d = -1
            elif bd >= 0 and i - bd <= window and c[i] > orl:
                d = 1
            if d != 0:
                if i + 1 >= 389:
                    break
                px = o[i + 1]
                stop = (h[bu:i + 1].max() + 0.05 * atr[r]) if d == -1 else (l[bd:i + 1].min() - 0.05 * atr[r])
                risk = d * (px - stop)
                if risk <= 0:
                    break
                if tgt_mode == 0:
                    tgt = orl if d == -1 else orh
                else:
                    tgt = px + d * 2 * risk
                if d * (tgt - px) <= 0:
                    break
                ex, xm = _manage(o, h, l, c, d, i + 1, px, stop, tgt, 389, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = i + 1
                break
    return out


@njit(cache=True)
def k_vwaprev(X, atr, co, cd, k, start, end, stop_k):
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c, v = X[r, 0], X[r, 1], X[r, 2], X[r, 3], X[r, 4]
        pv = 0.0; vv = 0.0
        for i in range(0, end):
            tp = (h[i] + l[i] + c[i]) / 3
            pv += tp * v[i]; vv += v[i]
            if i < start or vv <= 0:
                continue
            vw = pv / vv
            d = 0
            if c[i] < vw - k * atr[r]:
                d = 1
            elif c[i] > vw + k * atr[r]:
                d = -1
            if d != 0:
                px = o[i + 1]
                stop = px - d * stop_k * atr[r]
                ex, xm = _manage(o, h, l, c, d, i + 1, px, stop, vw, 385, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); out[r, 1] = stop_k * atr[r] / px; out[r, 2] = i + 1
                break
    return out


@njit(cache=True)
def k_powerhour(X, atr, co, cd, start, move_k, near_k):
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c, v = X[r, 0], X[r, 1], X[r, 2], X[r, 3], X[r, 4]
        pv = 0.0; vv = 0.0; hod = h[0]; lod = l[0]
        for i in range(0, 380):
            tp = (h[i] + l[i] + c[i]) / 3
            pv += tp * v[i]; vv += v[i]
            hod = max(hod, h[i]); lod = min(lod, l[i])
            if i < start or vv <= 0:
                continue
            vw = pv / vv
            d = 0
            if c[i] > vw and c[i] - o[0] >= move_k * atr[r] and hod - c[i] <= near_k * atr[r]:
                d = 1
            elif c[i] < vw and o[0] - c[i] >= move_k * atr[r] and c[i] - lod <= near_k * atr[r]:
                d = -1
            if d != 0:
                px = o[i + 1]
                stop = vw if d * (px - vw) > 0 else px - d * 0.25 * atr[r]
                ex, xm = _manage(o, h, l, c, d, i + 1, px, stop, 0.0, 389, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); out[r, 1] = d * (px - stop) / px; out[r, 2] = i + 1
                break
    return out


def summarise(res, M):
    ret = res[:, 0]
    ok = ~np.isnan(ret)
    rows = {}
    for name, mask in (('dev', M['dev'].to_numpy()), ('test', ~M['dev'].to_numpy())):
        x = ret[ok & mask]
        if len(x) == 0:
            rows[name] = dict(n=0)
            continue
        w, l = x[x > 0].sum(), -x[x < 0].sum()
        rows[name] = dict(n=int(len(x)), bps=float(x.mean() * 1e4), pf=float(w / l) if l > 0 else 99.0,
                          win=float((x > 0).mean()), t=float(x.mean() / (x.std() + 1e-12) * np.sqrt(len(x))))
    return rows


@njit(cache=True)
def k_gapgo(X, atr, prev_c, co, cd, gap_min, or_n, stop_k, tgt_r, cutoff):
    """Gap-and-go: |gap| >= gap_min and the first or_n-minute candle closes in the gap direction -> stop entry at
    the range extreme in that direction; stop = opposite side of the range (stop_k=0) or stop_k x ATR; EOD exit."""
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c = X[r, 0], X[r, 1], X[r, 2], X[r, 3]
        gap = o[0] / prev_c[r] - 1
        if abs(gap) < gap_min:
            continue
        d = 1 if gap > 0 else -1
        if d * (c[or_n - 1] - o[0]) <= 0:
            continue
        orh = h[:or_n].max(); orl = l[:or_n].min()
        for i in range(or_n, cutoff):
            if (d == 1 and h[i] >= orh) or (d == -1 and l[i] <= orl):
                px = max(orh, o[i]) if d == 1 else min(orl, o[i])
                stop = (orl if d == 1 else orh) if stop_k == 0 else px - d * stop_k * atr[r]
                risk = d * (px - stop)
                if risk <= 0:
                    break
                tgt = px + d * tgt_r * risk if tgt_r > 0 else 0.0
                ex, xm = _manage(o, h, l, c, d, i, px, stop, tgt, 389, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = i
                break
    return out


@njit(cache=True)
def k_midbreak(X, atr, co, cd, rng_end, start, stop_k, tgt_r):
    """Afternoon breakout of the morning range (09:30..rng_end): first close beyond it after `start` -> next open,
    stop = stop_k x ATR (0 = range midpoint), target tgt_r x R or close."""
    n = X.shape[0]
    out = np.full((n, 3), np.nan)
    for r in range(n):
        o, h, l, c = X[r, 0], X[r, 1], X[r, 2], X[r, 3]
        hi = h[:rng_end].max(); lo = l[:rng_end].min()
        for i in range(start, 370):
            d = 1 if c[i] > hi else (-1 if c[i] < lo else 0)
            if d != 0:
                px = o[i + 1]
                stop = (hi + lo) / 2 if stop_k == 0 else px - d * stop_k * atr[r]
                risk = d * (px - stop)
                if risk <= 0:
                    break
                tgt = px + d * tgt_r * risk if tgt_r > 0 else 0.0
                ex, xm = _manage(o, h, l, c, d, i + 1, px, stop, tgt, 389, co[r], cd[r])
                out[r, 0] = _ret(d, px, ex, i + 1, xm, co[r], cd[r]); out[r, 1] = risk / px; out[r, 2] = i + 1
                break
            hi = max(hi, h[i]) if i < start else hi
    return out
