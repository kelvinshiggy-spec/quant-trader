"""Signal engine for the ICT liquidity-sweep study (PROTOCOL.md). Everything is causal: a value is used only from the
first 1-minute bar after the bar that creates it has closed.

Shorts are handled by mirroring prices (x -> -x, high <-> low), so every kernel is written for longs only."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

TZ = 'America/New_York'
QQQ_EXT = Path('data/ictsweep/QQQ_ext.parquet')

# level type bits
PD, PRE, NYAM, EQ, SWING, ASIA, LONDON = 1, 2, 4, 8, 16, 32, 64
LEVEL_NAMES = {PD: 'prev day', PRE: 'pre-market', NYAM: 'NY AM', EQ: 'equal H/L', SWING: 'swing', ASIA: 'Asia',
               LONDON: 'London'}
BASE_TYPES = ['FVG', 'IFVG', 'CISD', 'MSS', 'FULL']      # FULL = MSS and (IFVG or CISD)
DEFAULT = dict(window_min=45, depth_atr=0.5, eq_tol_atr=0.1, disp=1.5, ifvg_lb=30, piv_entry=2, piv_eq=2, piv_swing=3,
               stop_buf_ticks=2, min_stop_ticks=8, atr_stop=1.5)


# ------------------------------------------------------------------------------------------------ base data
def load_qqq(path=QQQ_EXT) -> pd.DataFrame:
    df = pd.read_parquet(path, columns=['t', 'o', 'h', 'l', 'c'])
    et = df['t'].dt.tz_convert(TZ)
    m = (et.dt.hour * 60 + et.dt.minute).to_numpy()
    df = df[(m >= 240) & (m < 960)].reset_index(drop=True)
    return df


def base(df: pd.DataFrame, mode: str = 'rth') -> dict:
    """mode 'rth': QQQ 04:00-16:00, trading day = ET date. mode '24h': futures day 18:00-17:00 ET."""
    et = df['t'].dt.tz_convert(TZ)
    mins = (et.dt.hour * 60 + et.dt.minute).to_numpy(np.int64)
    local = et.dt.tz_localize(None)
    lep = (local.astype('datetime64[s]').astype(np.int64) // 60).to_numpy(np.int64)   # ET-clock epoch minutes
    if mode == '24h':
        dkey = (local + pd.Timedelta(hours=6)).dt.normalize()
        wd = dkey.dt.weekday.to_numpy()
        keep = wd < 5
        df, mins, lep, dkey = df[keep].reset_index(drop=True), mins[keep], lep[keep], dkey[keep].reset_index(drop=True)
    else:
        dkey = local.dt.normalize()
    days, day = np.unique(dkey.to_numpy(), return_inverse=True)
    return dict(o=df['o'].to_numpy(float), h=df['h'].to_numpy(float), l=df['l'].to_numpy(float),
                c=df['c'].to_numpy(float), mins=mins, lep=lep, day=day.astype(np.int64),
                days=pd.to_datetime(days).date, mode=mode, t=df['t'].to_numpy())


def aggregate(B: dict, tf: int) -> dict:
    key = B['lep'] // tf
    brk = np.flatnonzero(np.diff(key) != 0) + 1
    s = np.concatenate([[0], brk]); e = np.concatenate([brk - 1, [len(key) - 1]])
    o = B['o'][s]; c = B['c'][e]
    h = np.maximum.reduceat(B['h'], s); l = np.minimum.reduceat(B['l'], s)
    return dict(o=o, h=h, l=l, c=c, s=s, e=e, day=B['day'][s], mins=(key[s] * tf) % 1440, tf=tf,
                atr=atr14(o, h, l, c))


def atr14(o, h, l, c):
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    return pd.Series(tr).rolling(14, min_periods=5).mean().bfill().to_numpy()


def map_known(B: dict, A: dict) -> np.ndarray:
    """For each 1-minute bar i: index of the last aggregated bar whose close is at or before i (-1 if none)."""
    n = len(B['o'])
    idx = np.full(n, -1, np.int64)
    idx[A['e']] = np.arange(len(A['e']))
    return pd.Series(idx).replace(-1, np.nan).ffill().fillna(-1).to_numpy(np.int64)


def contain_map(A: dict, idx: np.ndarray) -> np.ndarray:
    """Aggregated bar that contains each 1-minute index."""
    return np.searchsorted(A['s'], idx, side='right') - 1


def mirror(X: dict) -> dict:
    Y = dict(X)
    Y['o'], Y['c'], Y['h'], Y['l'] = -X['o'], -X['c'], -X['l'], -X['h']
    return Y


# ------------------------------------------------------------------------------------------------ levels
def _pivots_low(l, k):
    n = len(l)
    ok = np.zeros(n, bool)
    for i in range(k, n - k):
        v = l[i]
        if (l[i - k:i] > v).all() and (l[i + 1:i + k + 1] > v).all():
            ok[i] = True
    return np.flatnonzero(ok)


@njit(cache=True)
def _consume(l, start, prices, ticks):
    """First 1-minute index >= start where low < price - tick (sell-side levels in long space)."""
    n = len(l); out = np.full(len(prices), n, np.int64)
    for q in range(len(prices)):
        p = prices[q] - ticks[q]
        for i in range(start[q], n):
            if l[i] < p:
                out[q] = i
                break
    return out


def session_windows(mode):
    if mode == 'rth':
        return {PRE: (240, 570), NYAM: (570, 720)}
    return {ASIA: (1200, 1440), LONDON: (120, 300), NYAM: (570, 720)}


def levels_long(B: dict, A5: dict, A15: dict, tickf: float, p=DEFAULT) -> dict:
    """Sell-side levels (in the space of B; call with mirrored data for buy-side). Returns arrays sorted by known."""
    o, h, l, c, day, mins = B['o'], B['h'], B['l'], B['c'], B['day'], B['mins']
    n = len(l); nd = day[-1] + 1
    dstart = np.searchsorted(day, np.arange(nd + 1))                 # first 1-min idx of each day (and n)
    rows = []                                                          # (price, type, known, expire)
    # previous-day low (RTH low for QQQ, full futures day for 24h)
    if B['mode'] == 'rth':
        rth = mins >= 570
        dl = pd.Series(np.where(rth, l, np.inf)).groupby(day).min().to_numpy()
    else:
        dl = pd.Series(l).groupby(day).min().to_numpy()
    for d in range(1, nd):
        if np.isfinite(dl[d - 1]) and dstart[d] < dstart[d + 1]:
            rows.append((dl[d - 1], PD, dstart[d], dstart[d + 1]))
    # session lows of the same day
    for typ, (a, b) in session_windows(B['mode']).items():
        if a >= 1200:      # Asia: evening before the futures day's midnight, belongs to the same futures day
            inwin = (mins >= a) & (mins < b)
        else:
            inwin = (mins >= a) & (mins < b)
        sl = pd.Series(np.where(inwin, l, np.inf)).groupby(day).min()
        last_in = pd.Series(np.where(inwin, np.arange(n), -1)).groupby(day).max()
        for d in range(nd):
            if np.isfinite(sl.iloc[d]) and last_in.iloc[d] >= 0:
                k = int(last_in.iloc[d]) + 1
                if k < dstart[d + 1]:
                    rows.append((float(sl.iloc[d]), typ, k, dstart[d + 1]))
    # equal lows from 5-minute pivots
    pv = _pivots_low(A5['l'], p['piv_eq'])
    atr15_at5 = A15['atr'][np.clip(map_known(B, A15)[A5['e']], 0, None)]
    for q in range(1, len(pv)):
        k2 = pv[q]; known = A5['e'][k2 + p['piv_eq']] + 1 if k2 + p['piv_eq'] < len(A5['e']) else n
        tol = p['eq_tol_atr'] * atr15_at5[k2]
        d2 = A5['day'][k2]
        for r in range(q - 1, max(-1, q - 40), -1):
            k1 = pv[r]
            if A5['day'][k1] < d2 - 1:
                break
            if abs(A5['l'][k1] - A5['l'][k2]) <= tol:
                between = A5['l'][k1 + 1:k2]
                if len(between) and between.min() > max(A5['l'][k1], A5['l'][k2]):
                    if known < n:
                        exp_ = dstart[min(d2 + 2, nd)]
                        rows.append((min(A5['l'][k1], A5['l'][k2]), EQ, known, exp_))
                    break
    # swing lows from 15-minute pivots
    pv = _pivots_low(A15['l'], p['piv_swing'])
    for k in pv:
        if k + p['piv_swing'] >= len(A15['e']):
            continue
        known = A15['e'][k + p['piv_swing']] + 1
        d = A15['day'][k]
        if known < n:
            rows.append((A15['l'][k], SWING, known, dstart[min(d + 2, nd)]))
    R = np.array(rows, float)
    R = R[np.argsort(R[:, 2], kind='stable')]
    price = R[:, 0]; known = R[:, 2].astype(np.int64)
    ticks = np.abs(price) * tickf
    cons = _consume(l, known, price, ticks)
    return dict(price=price, typ=R[:, 1].astype(np.int64), known=known, expire=R[:, 3].astype(np.int64), cons=cons)


def sweep_bars(L: dict, A: dict, n1: int) -> tuple:
    """Per entry-timeframe bar: deepest sell-side level consumed in that bar while the previous bar closed above it,
    and the OR of the types of all such levels."""
    nA = len(A['o'])
    lvl = np.full(nA, np.nan); typ = np.zeros(nA, np.int64)
    ok = (L['cons'] < L['expire']) & (L['cons'] < n1)
    j = contain_map(A, L['cons'][ok])
    pr = L['price'][ok]; ty = L['typ'][ok]
    good = (j >= 1)
    j, pr, ty = j[good], pr[good], ty[good]
    prev_c = A['c'][j - 1]
    same = A['day'][j - 1] == A['day'][j]
    good = (prev_c > pr) & same
    j, pr, ty = j[good], pr[good], ty[good]
    if len(j):
        df = pd.DataFrame(dict(j=j, p=pr, t=ty))
        g = df.groupby('j')
        mn = g['p'].min(); tt = g['t'].agg(lambda s: int(np.bitwise_or.reduce(s.to_numpy())))
        lvl[mn.index.to_numpy()] = mn.to_numpy()
        typ[tt.index.to_numpy()] = tt.to_numpy()
    return lvl, typ


# ------------------------------------------------------------------------------------------------ HTF FVG
def htf_fvgs_long(B: dict, A: dict, max_days: int) -> dict:
    """Bullish FVGs of an HTF series (in the space of B): top, bottom, known 1-min idx, dead 1-min idx."""
    h, l, e, day = A['h'], A['l'], A['e'], A['day']
    k = np.arange(2, len(h))
    gap = l[k] - h[k - 2]
    ok = gap >= 0.05 * A['atr'][k]
    k = k[ok]
    top = l[k]; bot = h[k - 2]; known = e[k] + 1
    n = len(B['c']); nd = B['day'][-1] + 1
    dstart = np.searchsorted(B['day'], np.arange(nd + 1))
    expire = dstart[np.minimum(day[k] + max_days + 1, nd)]
    dead = _first_close_below(B['c'], known, bot, expire)
    keep = known < n
    return dict(top=top[keep], bot=bot[keep], known=known[keep], dead=dead[keep])


@njit(cache=True)
def _first_close_below(c, start, lvl, expire):
    n = len(c); out = np.empty(len(start), np.int64)
    for q in range(len(start)):
        out[q] = min(expire[q], n)
        for i in range(start[q], min(expire[q], n)):
            if c[i] < lvl[q]:
                out[q] = i
                break
    return out


@njit(cache=True)
def htf_flag(sig_start1, sig_end1, sig_ext, known, dead, top):
    """1 if a bullish FVG known at/before the sweep bar start, alive through the signal bar close, was traded into."""
    out = np.zeros(len(sig_start1), np.int64)
    m = len(known)
    for q in range(len(sig_start1)):
        hi = np.searchsorted(known, sig_start1[q], side='right')
        for r in range(hi - 1, -1, -1):
            if known[r] < sig_start1[q] - 20000:
                break
            if dead[r] > sig_end1[q] and sig_ext[q] <= top[r]:
                out[q] = 1
                break
    return out


# ------------------------------------------------------------------------------------------------ setups
@njit(cache=True)
def setups_long(o, h, l, c, day, atr15, sw_lvl, sw_typ, wbars, depth, disp, ifvg_lb, minfvg):
    """State machine over entry-timeframe bars. Emits (bar, base type, level, level type, ext, start, ext_bar)."""
    n = len(o)
    cap = n
    out_j = np.empty(cap, np.int64); out_t = np.empty(cap, np.int64); out_lvl = np.empty(cap)
    out_typ = np.empty(cap, np.int64); out_ext = np.empty(cap); out_st = np.empty(cap, np.int64)
    out_eb = np.empty(cap, np.int64)
    ns = 0
    # pivot-high ring buffer
    ph_idx = np.full(64, -1, np.int64); ph_px = np.zeros(64); ph_n = 0
    bf_top = np.nan; bf_k = -10**9; bf_inv = True
    body = np.abs(c - o)
    pend = False; lvl = 0.0; typ = 0; st = 0; ext = 0.0; eb = 0
    cisd = np.inf; mss = np.inf
    tr = np.zeros(5, np.bool_); fired = np.zeros(5, np.bool_)
    for j in range(n):
        # confirmed pivot high at j-2 (2 bars each side)
        if j >= 4:
            k = j - 2
            if h[k] > h[k - 1] and h[k] > h[k - 2] and h[k] > h[k + 1] and h[k] > h[k + 2]:
                ph_idx[ph_n % 64] = k; ph_px[ph_n % 64] = h[k]; ph_n += 1
        # bearish FVG tracking (for IFVG)
        if j >= 2 and h[j] < l[j - 2] and (l[j - 2] - h[j]) >= minfvg[j]:
            bf_top = l[j - 2]; bf_k = j; bf_inv = False
        if pend and day[j] != day[st]:
            pend = False
        newext = False
        if not np.isnan(sw_lvl[j]):
            pend = True; lvl = sw_lvl[j]; typ = sw_typ[j]; st = j; ext = l[j]; eb = j; newext = True
            fired[:] = False
        elif pend and l[j] < ext:
            ext = l[j]; eb = j; newext = True
        if newext:
            tr[:] = False
            # CISD level: open of the first candle of the down-close run ending at the extreme bar
            m = eb
            if c[m] >= o[m] and m > 0:
                m -= 1
            if c[m] < o[m]:
                while m - 1 >= 0 and m - 1 >= st - 60 and c[m - 1] < o[m - 1]:
                    m -= 1
                cisd = o[m]
            else:
                cisd = h[eb]
            # MSS level: most recent confirmed pivot high before the extreme bar (within 60 bars)
            mss = np.inf
            for q in range(min(ph_n, 64)):
                r = (ph_n - 1 - q) % 64
                if ph_idx[r] < eb and ph_idx[r] + 2 <= j:
                    if ph_idx[r] >= eb - 60:
                        mss = ph_px[r]
                    break
        if pend:
            if lvl - ext > depth * atr15[j] or j - st > wbars:
                pend = False
        if pend:
            if bf_k < j and not bf_inv and c[j] > bf_top:
                bf_inv = True
                if bf_k >= st - ifvg_lb:
                    tr[1] = True
            if c[j] > cisd:
                tr[2] = True
            if j >= 20:
                mb = 0.0
                for q in range(j - 20, j):
                    mb += body[q]
                mb /= 20.0
            else:
                mb = np.inf
            rng = h[j] - l[j]
            if c[j] > mss and (c[j] - o[j]) >= disp * mb and rng > 0 and (c[j] - l[j]) >= 0.7 * rng:
                tr[3] = True
            if j - 2 >= eb and l[j] > h[j - 2] and (l[j] - h[j - 2]) >= minfvg[j]:
                tr[0] = True
            tr[4] = tr[3] and (tr[1] or tr[2])
            if c[j] > lvl:
                for t in range(5):
                    if tr[t] and not fired[t]:
                        fired[t] = True
                        out_j[ns] = j; out_t[ns] = t; out_lvl[ns] = lvl; out_typ[ns] = typ; out_ext[ns] = ext
                        out_st[ns] = st; out_eb[ns] = eb; ns += 1
        elif not pend:
            pass
        else:
            pass
        # an IFVG can only be inverted once (also outside setups)
        if not pend and bf_k < j and not bf_inv and c[j] > bf_top:
            bf_inv = True
    return out_j[:ns], out_t[:ns], out_lvl[:ns], out_typ[:ns], out_ext[:ns], out_st[:ns], out_eb[:ns]


# ------------------------------------------------------------------------------------------------ liquidity target
@njit(cache=True)
def liq_targets(t1, cmin, known, cons, expire, price, k=3):
    """For each signal (1-min index t1 = signal bar close, minimum price cmin): the k nearest unconsumed levels above
    cmin that are known by t1 (levels given in the long-target space, i.e. buy-side levels as positive prices)."""
    out = np.full((len(t1), k), np.nan)
    for q in range(len(t1)):
        hi = np.searchsorted(known, t1[q], side='right')
        best = np.full(k, np.inf)
        for r in range(hi - 1, -1, -1):
            if known[r] < t1[q] - 20000:
                break
            if cons[r] > t1[q] and expire[r] > t1[q] and price[r] > cmin[q]:
                p = price[r]
                # insert into sorted best
                for a in range(k):
                    if p < best[a]:
                        for b in range(k - 1, a, -1):
                            best[b] = best[b - 1]
                        best[a] = p
                        break
        for a in range(k):
            if best[a] < np.inf:
                out[q, a] = best[a]
    return out
