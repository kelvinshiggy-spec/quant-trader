"""The pre-registered families and grids (PROTOCOL.md). Each config -> a trade table (one MNQ, $ net of costs)."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from . import bars as BR
from . import sim as SM

TFS = (5, 15, 30, 60)
TRAIL = (3, 6, 9)

FAMILY_NAMES = {
    'K1': 'Davey MA cross (long only, ATR trail)', 'K2': 'Davey RSI cross', 'K3': 'Davey MACD cross',
    'K4': 'Davey Bollinger re-entry', 'K5': 'Davey reverse RSI', 'K6': 'Davey 30-min ADX stop-and-reverse',
    'K7': 'Davey highest/lowest close reversal', 'K8': 'Davey Go With The Flow', 'K9': 'Davey reversed Bollinger, time exit',
    'W1': 'Robot Wealth intraday momentum (late-day)', 'W2': 'Robot Wealth time-of-day seasonality',
    'W3': 'Robot Wealth open-to-close long', 'F1': 'MatFinOg delta dislocation (proxy)',
}
SOURCE = {k: ('Kevin Davey' if k[0] == 'K' else 'Robot Wealth' if k[0] == 'W' else 'MatFinOg') for k in FAMILY_NAMES}


def configs() -> list[dict]:
    C = []
    for tf in TFS:
        for f, sm, m in itertools.product((5, 10, 20, 40), (2.5, 5), TRAIL):
            C.append(dict(fam='K1', tf=tf, f=f, s=int(round(f * sm)), m=m))
        for fam in ('K2', 'K5'):
            for n, T, m in itertools.product((5, 10, 15, 20), (15, 25, 35, 45), TRAIL):
                C.append(dict(fam=fam, tf=tf, n=n, T=T, m=m))
        for f, s, m in itertools.product((6, 10, 14, 18), (20, 28, 36, 44), TRAIL):
            C.append(dict(fam='K3', tf=tf, f=f, s=s, m=m))
        for n, k, m in itertools.product((10, 20, 30, 40), (1.5, 2.0, 2.5, 3.0), TRAIL):
            C.append(dict(fam='K4', tf=tf, n=n, k=k, m=m))
        for n, m in itertools.product((5, 10, 20, 40), (0, 3, 6)):
            C.append(dict(fam='K7', tf=tf, n=n, m=m))
        for L in (50, 100, 200, 400):
            C.append(dict(fam='K8', tf=tf, L=L))
        for n, k, hb in itertools.product((20, 30, 40), (1.0, 2.0, 3.0), (1, 5, 10, 20)):
            C.append(dict(fam='K9', tf=tf, n=n, k=k, h=hb))
    for tf, x, y, d in itertools.product((15, 30), (14, 24, 34, 44), (5, 10, 15), (0, 8)):
        C.append(dict(fam='K6', tf=tf, x=x, y=y, d=d))
    wins = (('pc-1000', -1, 600), ('0930-1000', 570, 600), ('0930-1200', 570, 720), ('0930-1400', 570, 840))
    for (wn, a, b), e in itertools.product(wins, (840, 900, 930)):
        if e >= b:
            C.append(dict(fam='W1', tf=1, win=wn, a=a, b=b, e=e))
    for w, dr in itertools.product(range(13), (1, -1)):
        C.append(dict(fam='W2', tf=1, a=570 + 30 * w, b=600 + 30 * w, dir=dr))
    C.append(dict(fam='W3', tf=1))
    for tf, n, z, hb, dr in itertools.product((5, 15), (6, 12, 24), (1.0, 2.0), (3, 6, 12, 0), ('delta', 'price')):
        C.append(dict(fam='F1', tf=tf, n=n, z=z, h=hb, dir=dr))
    for i, c in enumerate(C):
        c['id'] = i
    return C


def label(c) -> str:
    skip = {'fam', 'id', 'a', 'b'}
    if c['fam'] == 'W2':
        return f"W2 {'long' if c['dir'] > 0 else 'short'} {c['a'] // 60:02d}:{c['a'] % 60:02d}-{c['b'] // 60:02d}:{c['b'] % 60:02d}"
    if c['fam'] == 'W1':
        return f"W1 signal {c['win']} enter {c['e'] // 60:02d}:{c['e'] % 60:02d}"
    return c['fam'] + ' ' + ' '.join(f'{k}={v:g}' if isinstance(v, (int, float)) else f'{k}={v}'
                                     for k, v in c.items() if k not in skip)


# ------------------------------------------------------------------------------------------------ signals
def _sig(long_, short_):
    s = np.zeros(len(long_), np.int64)
    s[np.nan_to_num(long_).astype(bool)] = 1
    s[np.nan_to_num(short_).astype(bool)] = -1
    return s


def bar_trades(c, B=None) -> pd.DataFrame:
    fam = c['fam']
    if fam in ('W1', 'W2', 'W3'):
        return time_trades(c)
    B = B or BR.bars(c['tf'])
    cl = B['c']
    if fam == 'K1':
        f, s = BR.sma(cl, c['f']), BR.sma(cl, c['s'])
        return SM.trades(B, _sig(BR.cross_up(f, s), np.zeros(len(cl))), trail=c['m'], reverse=0)
    if fam in ('K2', 'K5'):
        r = BR.rsi(cl, c['n'])
        up, dn = BR.cross_up(r, c['T']), BR.cross_dn(r, 100 - c['T'])
        sig = _sig(up, dn) if fam == 'K2' else _sig(dn, up)
        return SM.trades(B, sig, trail=c['m'], reverse=1)
    if fam == 'K3':
        mac = BR.ema(cl, c['f']) - BR.ema(cl, c['s'])
        sg = BR.ema(np.nan_to_num(mac), 9).copy()
        sg[np.isnan(mac)] = np.nan
        return SM.trades(B, _sig(BR.cross_up(mac, sg), BR.cross_dn(mac, sg)), trail=c['m'], reverse=1)
    if fam == 'K4':
        mid, s = BR.sma(cl, c['n']), BR.sd(cl, c['n'])
        lo, hi = mid - c['k'] * s, mid + c['k'] * s
        return SM.trades(B, _sig(BR.cross_up(cl, lo), BR.cross_dn(cl, hi)), trail=c['m'], reverse=1)
    if fam == 'K6':
        a = BR.adx(B, 11)
        rising = a >= BR.lag(a, c['y'])
        hc, lc = cl >= BR.highest(cl, c['x']), cl <= BR.lowest(cl, c['x'])
        win = (B['emin'] >= 600) & (B['emin'] <= 900)
        long_ = win & ((hc & rising) | (lc & ~rising))
        short_ = win & ((lc & rising) | (hc & ~rising))
        return SM.trades(B, _sig(long_, short_), reverse=1, delay=c['d'])
    if fam == 'K7':
        n2 = int(round(1.2 * c['n']))
        return SM.trades(B, _sig(cl >= BR.highest(cl, c['n']), cl <= BR.lowest(cl, n2)), trail=c['m'], reverse=1)
    if fam == 'K8':
        pc = BR.lag(cl)
        gate = c['L'] / B['notional']
        return SM.trades(B, _sig(cl > pc, cl < pc), reverse=1, gate=gate)
    if fam == 'K9':
        mid, s = BR.sma(cl, c['n']), BR.sd(cl, c['n'])
        up, lo = mid + c['k'] * s, mid - c['k'] * s
        short_ = (BR.lag(B['h']) > BR.lag(up)) & (B['h'] < up)
        long_ = (BR.lag(B['l']) < BR.lag(lo)) & (B['l'] > lo)
        return SM.trades(B, _sig(long_, short_), hold=c['h'], reverse=0)
    if fam == 'F1':
        n = c['n']
        dp = cl - BR.lag(cl, n)
        ds = pd.Series(B['dv']).rolling(n, min_periods=n).sum().to_numpy()
        sdv = BR.lag(pd.Series(ds).rolling(100, min_periods=50).std().to_numpy())
        dis = (np.sign(dp) != np.sign(ds)) & (np.abs(ds) >= c['z'] * sdv) & (dp != 0)
        d = np.sign(ds) if c['dir'] == 'delta' else np.sign(dp)
        return SM.trades(B, _sig(dis & (d > 0), dis & (d < 0)), hold=c['h'], reverse=0)
    raise ValueError(fam)


def time_trades(c) -> pd.DataFrame:
    """W families on 1-minute data: fixed entry / exit minutes each day."""
    M = BR.minutes()
    ds = M['dstart']; nd = len(ds) - 1
    o, cl, h, l, mins = M['o'], M['c'], M['h'], M['l'], M['mins']
    tk = M['tickf']; nt = M['notional']
    rows = []
    prev_close = np.nan
    for d in range(nd):
        s0, s1 = ds[d], ds[d + 1]
        mm = mins[s0:s1]
        full = mm[-1] >= 955 and mm[0] <= 571
        if not full:
            prev_close = cl[s1 - 1]
            continue
        if c['fam'] == 'W3':
            ea, xb = 570, 960; dr = 1
        elif c['fam'] == 'W2':
            ea, xb = c['a'], c['b']; dr = c['dir']
        else:
            ea, xb = c['e'], 960
            ia = s0 + np.searchsorted(mm, c['a']) if c['a'] >= 0 else -1
            ib = s0 + np.searchsorted(mm, c['b']) - 1
            ref = prev_close if c['a'] < 0 else o[ia]
            r = cl[ib] / ref - 1.0 if ref == ref else 0.0
            dr = int(np.sign(r))
        prev_close = cl[s1 - 1]
        if dr == 0:
            continue
        ie = s0 + np.searchsorted(mm, ea)
        ix = s0 + np.searchsorted(mm, xb) - 1
        if ie >= s1 or ix < ie:
            continue
        ep = o[ie] * (1 + dr * tk); xp = cl[ix] * (1 - dr * tk)
        adv = (l[ie:ix + 1].min() - ep) / ep if dr == 1 else (ep - h[ie:ix + 1].max()) / ep
        ret = dr * (xp - ep) / ep
        rows.append((d, dr, ret * nt - SM.COMM, min(adv, ret) * nt - SM.COMM, int(mm[ie - s0]), int(mm[ix - s0]) + 1))
    T = pd.DataFrame(rows, columns=['day', 'dir', 'usd', 'mae', 'emin', 'xmin'])
    T['date'] = M['days'][T['day'].to_numpy()]
    T['why'] = 0
    return T
