"""Regular-session QQQ bars (MNQ proxy) and causal indicators for the external-algorithm study (PROTOCOL.md).

Bars of 5/15/30/60 minutes are aligned to 09:30 ET; indicators run continuously over regular-session bars, as on a
session-only TradeStation chart. A value at bar i uses bars <= i only."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

SRC = Path('data/ict/min1/QQQ.parquet')
OUT = Path('data/extalgo')
TZ = 'America/New_York'
_C: dict = {}


def minutes() -> dict:
    """1-minute regular-session arrays (09:30-15:59 ET)."""
    if 'm1' in _C:
        return _C['m1']
    df = pd.read_parquet(SRC, columns=['t', 'o', 'h', 'l', 'c', 'v'])
    et = df['t'].dt.tz_convert(TZ)
    m = (et.dt.hour * 60 + et.dt.minute).to_numpy(np.int64)
    keep = (m >= 570) & (m < 960)
    df, m, et = df[keep].reset_index(drop=True), m[keep], et[keep]
    d = et.dt.tz_localize(None).dt.normalize().to_numpy()
    days, day = np.unique(d, return_inverse=True)
    from qt.complement import data as CD
    N = CD.load('MNQ')
    out = dict(o=df['o'].to_numpy(float), h=df['h'].to_numpy(float), l=df['l'].to_numpy(float),
               c=df['c'].to_numpy(float), v=df['v'].to_numpy(float), mins=m, day=day.astype(np.int64),
               days=pd.to_datetime(days), notional=float(N['notional']), tickf=float(N['tick_ret']))
    out['dstart'] = np.searchsorted(out['day'], np.arange(len(days) + 1))
    _C['m1'] = out
    return out


def bars(tf: int) -> dict:
    """tf-minute bars. Adds a close-location volume 'delta' proxy per bar (sum of 1-minute proxies)."""
    if ('b', tf) in _C:
        return _C[('b', tf)]
    M = minutes()
    rng = np.where(M['h'] > M['l'], M['h'] - M['l'], np.nan)
    clv = np.nan_to_num((2.0 * (M['c'] - M['l']) / rng) - 1.0)
    dv1 = M['v'] * clv
    key = M['day'] * 1000 + (M['mins'] - 570) // tf
    brk = np.flatnonzero(np.diff(key) != 0) + 1
    s = np.concatenate([[0], brk]); e = np.concatenate([brk - 1, [len(key) - 1]])
    B = dict(o=M['o'][s], c=M['c'][e], h=np.maximum.reduceat(M['h'], s), l=np.minimum.reduceat(M['l'], s),
             v=np.add.reduceat(M['v'], s), dv=np.add.reduceat(dv1, s), day=M['day'][s],
             smin=570 + ((M['mins'][s] - 570) // tf) * tf, s1=s, e1=e, tf=tf)
    B['emin'] = np.minimum(B['smin'] + tf, 960)          # bar close time (minutes after midnight ET)
    nxt = np.concatenate([B['day'][1:], [-1]])
    B['last'] = (nxt != B['day'])
    B['atr15'] = atr(B, 15)
    B['days'] = M['days']; B['notional'] = M['notional']; B['tickf'] = M['tickf']
    _C[('b', tf)] = B
    return B


def daily() -> dict:
    """Regular-session daily bars (for the published-form appendix)."""
    if 'd' in _C:
        return _C['d']
    M = minutes()
    s = M['dstart'][:-1]; e = M['dstart'][1:] - 1
    B = dict(o=M['o'][s], c=M['c'][e], h=np.maximum.reduceat(M['h'], s), l=np.minimum.reduceat(M['l'], s),
             day=np.arange(len(s)), days=M['days'], notional=M['notional'], tickf=M['tickf'])
    B['atr15'] = atr(B, 15)
    _C['d'] = B
    return B


# ------------------------------------------------------------------------------------------------ indicators
def atr(B, n):
    c = B['c']; pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(B['h'] - B['l'], np.maximum(np.abs(B['h'] - pc), np.abs(B['l'] - pc)))
    return pd.Series(tr).rolling(n, min_periods=n).mean().to_numpy()


def sma(x, n):
    return pd.Series(x).rolling(n, min_periods=n).mean().to_numpy()


def sd(x, n):
    return pd.Series(x).rolling(n, min_periods=n).std(ddof=0).to_numpy()


def ema(x, n):
    return pd.Series(x).ewm(span=n, adjust=False, min_periods=n).mean().to_numpy()


def wilder(x, n):
    return pd.Series(x).ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean().to_numpy()


def rsi(c, n):
    d = np.diff(c, prepend=c[0])
    up = wilder(np.maximum(d, 0), n); dn = wilder(np.maximum(-d, 0), n)
    with np.errstate(divide='ignore', invalid='ignore'):
        rs = up / dn
    return np.where(dn == 0, 100.0, 100.0 - 100.0 / (1.0 + rs))


def adx(B, n=11):
    h, l, c = B['h'], B['l'], B['c']
    up = np.diff(h, prepend=h[0]); dn = -np.diff(l, prepend=l[0])
    pdm = np.where((up > dn) & (up > 0), up, 0.0); ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    atr_ = wilder(tr, n)
    with np.errstate(divide='ignore', invalid='ignore'):
        pdi = 100 * wilder(pdm, n) / atr_; ndi = 100 * wilder(ndm, n) / atr_
        dx = 100 * np.abs(pdi - ndi) / (pdi + ndi)
    return wilder(np.nan_to_num(dx), n)


def highest(x, n):
    return pd.Series(x).rolling(n, min_periods=n).max().to_numpy()


def lowest(x, n):
    return pd.Series(x).rolling(n, min_periods=n).min().to_numpy()


def lag(x, k=1):
    y = np.empty_like(x, dtype=float); y[:k] = np.nan; y[k:] = x[:-k]
    return y


def _lb(b):
    return lag(b) if np.ndim(b) else b


def cross_up(a, b):
    return (a > b) & (lag(a) <= _lb(b))


def cross_dn(a, b):
    return (a < b) & (lag(a) >= _lb(b))
